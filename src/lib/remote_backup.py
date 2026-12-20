#!/usr/bin/env python3
"""rclone-backed off-site copy helpers for FusionBox backups (read/write single files)."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile

REMOTE_RE = re.compile(r'^([A-Za-z0-9][A-Za-z0-9_.-]{0,63}):([^\x00-\x1f\x7f\s]{1,1024})$')
USAGE = ('Usage: fusionbox panels cloud-backup <status|push|pull|list> [args] [--json]\n'
         '  status                              Show rclone availability and configured remotes\n'
         '  push <local-file> <remote:path>     Upload one file via temp name, verify size, rename\n'
         '  pull <remote:path> <local-file>     Download to temp file, verify size, atomic replace (0600)\n'
         '  list <remote:path>                  List a remote directory (names / sizes / times)')


class RemoteBackupError(RuntimeError):
    pass


def rclone_bin():
    path = shutil.which('rclone')
    if not path:
        raise RemoteBackupError('rclone not installed; configure or install via: fusionbox panels rclone')
    return path


def validate_remote(spec, directory=False):
    if not isinstance(spec, str) or not spec:
        raise ValueError('remote path is required')
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in spec):
        raise ValueError('remote path must not contain whitespace or control characters')
    match = REMOTE_RE.fullmatch(spec)
    if not match:
        raise ValueError('remote path must look like remote:path')
    path = match.group(2)
    if path.startswith('-'):
        raise ValueError('remote path must not start with -')
    if '//' in path:
        raise ValueError('remote path must not contain empty segments')
    parts = path.split('/')
    if any(part in ('.', '..') for part in parts if part):
        raise ValueError('remote path must not contain . or .. segments')
    if directory:
        trimmed = spec.rstrip('/')
        if trimmed.endswith(':'):
            raise ValueError('remote directory must include a path after the colon')
        return trimmed
    return spec


def remote_in_dir(directory_spec, local_path):
    directory = validate_remote(directory_spec, directory=True)
    name = Path(local_path).name
    if not name or name in ('.', '..') or any(ch.isspace() or ord(ch) < 32 for ch in name):
        raise ValueError('local file name cannot be used as a remote file name')
    return validate_remote(directory + '/' + name)


def _run(args, timeout=3600):
    try:
        return subprocess.run([rclone_bin(), *args], capture_output=True, timeout=timeout)
    except FileNotFoundError:
        raise RemoteBackupError('rclone not installed; configure or install via: fusionbox panels rclone')
    except subprocess.TimeoutExpired:
        raise RemoteBackupError('rclone command timed out')


def _json_output(proc, message):
    if proc.returncode != 0:
        raise RemoteBackupError(message)
    try:
        return json.loads(proc.stdout.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        raise RemoteBackupError('rclone returned invalid JSON')


def remote_stat(spec, timeout=60):
    data = _json_output(_run(['lsjson', '--stat', spec], timeout),
                        'remote object not found or unreachable')
    if isinstance(data, list):
        if not data:
            raise RemoteBackupError('remote object not found')
        data = data[0]
    if not isinstance(data, dict):
        raise RemoteBackupError('unexpected rclone stat output')
    return data


def status():
    installed = shutil.which('rclone') is not None
    version = None
    remotes = []
    if installed:
        proc = _run(['version'], timeout=60)
        if proc.returncode == 0:
            lines = proc.stdout.decode('utf-8', 'replace').splitlines()
            version = lines[0].strip() if lines else None
        proc = _run(['listremotes'], timeout=60)
        if proc.returncode == 0:
            remotes = [line.strip().rstrip(':') for line in proc.stdout.decode('utf-8', 'replace').splitlines()
                       if line.strip()]
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'status', 'installed': installed,
            'version': version, 'remotes': remotes}


def push_file(local, remote, timeout=3600):
    local_path = Path(local).absolute()
    if local_path.is_symlink() or not local_path.is_file():
        raise RemoteBackupError('local backup file not found or not a regular file: ' + str(local))
    spec = validate_remote(remote)
    if spec.endswith('/'):
        spec = validate_remote(spec + local_path.name)
    size = local_path.stat().st_size
    temp = spec + '.fbtmp.' + secrets.token_hex(6)
    moved = False
    try:
        proc = _run(['copyto', str(local_path), temp], timeout)
        if proc.returncode != 0:
            raise RemoteBackupError('rclone upload failed; check remote name, network and rclone config')
        stat = remote_stat(temp)
        if stat.get('IsDir') or int(stat.get('Size', -1)) != size:
            raise RemoteBackupError('remote size verification failed after upload')
        proc = _run(['moveto', temp, spec], timeout)
        if proc.returncode != 0:
            raise RemoteBackupError('rclone finalize (moveto) failed')
        moved = True
        final = remote_stat(spec)
        if final.get('IsDir') or int(final.get('Size', -1)) != size:
            raise RemoteBackupError('remote size verification failed after finalize')
    except BaseException:
        try:
            _run(['deletefile', spec if moved else temp], timeout=60)
        except Exception:  # noqa: BLE001
            pass
        raise
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'push', 'local': str(local_path),
            'remote': spec, 'size': size, 'verified': True}


def pull_file(remote, local, timeout=3600):
    spec = validate_remote(remote)
    if spec.endswith('/'):
        raise RemoteBackupError('pull requires a remote file path, not a directory')
    stat = remote_stat(spec)
    if stat.get('IsDir'):
        raise RemoteBackupError('remote path is a directory; pass a file path')
    try:
        expected = int(stat.get('Size', -1))
    except (TypeError, ValueError):
        expected = -1
    if expected < 0:
        raise RemoteBackupError('cannot determine remote file size')
    dest = Path(local).absolute()
    if dest.exists() and dest.is_dir():
        raise RemoteBackupError('local destination is a directory')
    if dest.parent.exists():
        if not dest.parent.is_dir():
            raise RemoteBackupError('local destination parent is not a directory')
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink():
        raise RemoteBackupError('local destination must not be a symlink')
    fd, temp = tempfile.mkstemp(prefix='.fbtmp-', dir=str(dest.parent))
    os.close(fd)
    try:
        proc = _run(['copyto', spec, temp], timeout)
        if proc.returncode != 0:
            raise RemoteBackupError('rclone download failed; check remote name and network')
        if os.path.getsize(temp) != expected:
            raise RemoteBackupError('downloaded size verification failed')
        os.chmod(temp, 0o600)
        os.replace(temp, dest)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'pull', 'local': str(dest),
            'remote': spec, 'size': expected, 'verified': True}


def list_remote(remote, timeout=120):
    spec = validate_remote(remote)
    data = _json_output(_run(['lsjson', spec], timeout),
                        'rclone list failed; check remote name, path and rclone config')
    if not isinstance(data, list):
        raise RemoteBackupError('unexpected rclone listing output')
    entries = []
    for item in data:
        if not isinstance(item, dict):
            continue
        try:
            size = int(item.get('Size', 0) or 0)
        except (TypeError, ValueError):
            size = 0
        entries.append({'name': str(item.get('Name', '')), 'size': size,
                        'modtime': str(item.get('ModTime', '')), 'isdir': bool(item.get('IsDir', False))})
    entries.sort(key=lambda entry: entry['name'])
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'list', 'remote': spec,
            'entries': entries}


def _usage_error(message):
    print('Error: ' + message, file=sys.stderr)
    print(USAGE, file=sys.stderr)
    return 2


def main(argv=None):
    parser = argparse.ArgumentParser(prog='fusionbox panels cloud-backup', add_help=True)
    parser.add_argument('action', choices=('status', 'push', 'pull', 'list'))
    parser.add_argument('args', nargs='*')
    parser.add_argument('--json', action='store_true', help='Machine-readable JSON output')
    parsed = parser.parse_args(argv)
    try:
        if parsed.action == 'status':
            if parsed.args:
                return _usage_error('status takes no arguments')
            result = status()
            if parsed.json:
                print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            elif result['installed']:
                print('rclone: ' + (result['version'] or 'installed'))
                print('remotes: ' + (', '.join(result['remotes']) if result['remotes'] else '(none configured)'))
            else:
                print('rclone: not installed (configure or install via: fusionbox panels rclone)')
            return 0
        expected = {'push': 2, 'pull': 2, 'list': 1}[parsed.action]
        if len(parsed.args) != expected:
            return _usage_error('%s expects %d argument(s)' % (parsed.action, expected))
        if parsed.action == 'push':
            validate_remote(parsed.args[1])
            result = push_file(parsed.args[0], parsed.args[1])
            if parsed.json:
                print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            else:
                print('Uploaded and verified: %s -> %s (%d bytes)' % (result['local'], result['remote'], result['size']))
            return 0
        if parsed.action == 'pull':
            validate_remote(parsed.args[0])
            result = pull_file(parsed.args[0], parsed.args[1])
            if parsed.json:
                print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            else:
                print('Downloaded and verified: %s -> %s (%d bytes)' % (result['remote'], result['local'], result['size']))
            return 0
        validate_remote(parsed.args[0])
        result = list_remote(parsed.args[0])
        if parsed.json:
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        elif not result['entries']:
            print('No entries under ' + result['remote'])
        else:
            print('%-12s %-24s %s' % ('SIZE', 'MODIFIED', 'NAME'))
            for entry in result['entries']:
                print('%-12d %-24s %s%s' % (entry['size'], entry['modtime'], entry['name'],
                                             '/' if entry['isdir'] else ''))
        return 0
    except ValueError as error:
        return _usage_error(str(error))
    except RemoteBackupError as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
