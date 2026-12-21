#!/usr/bin/env python3
"""rclone-backed off-site copy helpers for FusionBox backups (read/write single files)."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time

REMOTE_RE = re.compile(r'^([A-Za-z0-9][A-Za-z0-9_.-]{0,63}):([^\x00-\x1f\x7f\s]{1,1024})$')
USAGE = ('Usage: fusionbox panels cloud-backup <status|push|pull|list|prune|push-path|schedule> [args] [--json]\n'
         '  status                              Show rclone availability and configured remotes\n'
         '  push <local-file> <remote:path>     Upload one file via temp name, verify size, rename\n'
         '  pull <remote:path> <local-file>     Download to temp file, verify size, atomic replace (0600)\n'
         '  list <remote:path>                  List a remote directory (names / sizes / times)\n'
         '  prune <remote:dir> --keep N         Keep the newest N files, delete older ones\n'
         '  push-path <local-file|dir> <remote:dir>  Archive a file/directory as tar.gz and upload\n'
         '  schedule install <remote:dir> [--hour H] [--keep N] [--include PATH]...  Daily backup of registered Compose projects and extra paths\n'
         '  schedule status|run|uninstall       Show / run now / remove the scheduled backup job')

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


def _join_remote(directory, name):
    base = directory.rstrip('/')
    if name in ('', '.', '..') or '/' in name:
        raise ValueError('invalid remote entry name')
    return validate_remote(base + '/' + name)


def prune_remote(remote, keep, timeout=120):
    spec = validate_remote(remote)
    if type(keep) is not int or not 1 <= keep <= 1000:
        raise ValueError('--keep must be an integer between 1 and 1000')
    data = _json_output(_run(['lsjson', spec], timeout),
                        'rclone list failed; check remote name, path and rclone config')
    if not isinstance(data, list):
        raise RemoteBackupError('unexpected rclone listing output')
    files = []
    for item in data:
        if not isinstance(item, dict) or item.get('IsDir'):
            continue
        name = str(item.get('Name') or '')
        if not name or name in ('.', '..') or '/' in name:
            continue
        files.append((str(item.get('ModTime') or ''), name))
    files.sort(key=lambda pair: (pair[0], pair[1]), reverse=True)
    kept = [name for _, name in files[:keep]]
    deleted = []
    for _, name in files[keep:]:
        target = _join_remote(spec, name)
        proc = _run(['deletefile', target], timeout=timeout)
        if proc.returncode != 0:
            raise RemoteBackupError('rclone delete failed for %s; remaining old backups kept' % name)
        deleted.append(name)
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'prune', 'remote': spec,
            'keep': keep, 'kept': kept, 'deleted': deleted}


LABEL_RE = re.compile(r'^[a-z0-9][a-z0-9._-]{0,63}$')


def path_label(path):
    name = Path(path).name
    label = re.sub(r'[^a-z0-9._-]+', '-', name.lower()).lstrip('.-')
    label = label[:48].rstrip('.-')
    if not label:
        label = 'path'
    if not label[0].isalnum():
        label = 'p-' + label
    if not LABEL_RE.fullmatch(label):
        raise ValueError('cannot derive a safe backup label from path: ' + str(path))
    return label


def validate_backup_path(path):
    if not isinstance(path, str) or not path:
        raise ValueError('backup path is required')
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in path):
        raise ValueError('backup path must not contain control characters')
    if not os.path.isabs(path):
        raise ValueError('backup path must be absolute: ' + path)
    norm = os.path.normpath(path)
    while len(norm) > 1 and norm.startswith('//'):
        norm = norm[1:]
    if norm == '/':
        raise ValueError('refusing to archive the filesystem root')
    if os.path.islink(norm):
        raise ValueError('backup path must not be a symlink: ' + norm)
    if not os.path.exists(norm):
        raise RemoteBackupError('backup path not found: ' + norm)
    resolved = os.path.realpath(norm)
    if resolved == '/' or os.path.dirname(resolved) == resolved:
        raise ValueError('refusing to archive the filesystem root')
    if not (os.path.isfile(norm) or os.path.isdir(norm)):
        raise ValueError('backup path must be a regular file or directory: ' + norm)
    return norm


def _add_tree(archive, path, arcname, counters):
    if os.path.islink(path) or not os.path.isdir(path):
        archive.add(path, arcname=arcname, recursive=False)
        return
    archive.add(path, arcname=arcname, recursive=False)
    with os.scandir(path) as iterator:
        entries = sorted(iterator, key=lambda entry: entry.name)
    for entry in entries:
        child_arc = arcname + '/' + entry.name
        mode = entry.stat(follow_symlinks=False).st_mode
        if stat.S_ISSOCK(mode):
            counters['skipped'] += 1
            continue
        if entry.is_dir(follow_symlinks=False):
            _add_tree(archive, entry.path, child_arc, counters)
        else:
            archive.add(entry.path, arcname=child_arc, recursive=False)


def push_path(local_path, remote_dir, timeout=3600):
    source = validate_backup_path(local_path)
    spec = validate_remote(remote_dir, directory=True)
    label = path_label(source)
    base = os.path.basename(source)
    archive_name = '%s-%s.tar.gz' % (label, time.strftime('%Y%m%d-%H%M%S'))
    with tempfile.TemporaryDirectory(prefix='fb-path-') as tmpdir:
        archive_path = os.path.join(tmpdir, archive_name)
        fd = os.open(archive_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.close(fd)
        counters = {'skipped': 0}
        try:
            with tarfile.open(archive_path, 'w:gz') as archive:
                _add_tree(archive, source, base, counters)
            entries = 0
            files = 0
            with tarfile.open(archive_path, 'r:gz') as archive:
                for member in archive.getmembers():
                    entries += 1
                    if member.isfile():
                        files += 1
        except (tarfile.TarError, OSError, ValueError) as error:
            raise RemoteBackupError('failed to create backup archive: %s' % error)
        digest = hashlib.sha256()
        with open(archive_path, 'rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(chunk)
        size = os.path.getsize(archive_path)
        target = _join_remote(spec, archive_name)
        push_file(archive_path, target, timeout=timeout)
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'push-path',
            'source': source, 'label': label, 'archive': archive_name, 'remote': target,
            'size': size, 'sha256': digest.hexdigest(), 'files': files, 'entries': entries,
            'skipped': counters['skipped'], 'verified': True}


def _normalize_includes(includes):
    entries = []
    seen_paths = set()
    seen_labels = {}
    for raw in includes or []:
        source = validate_backup_path(raw)
        if source in seen_paths:
            continue
        label = path_label(source)
        if label in seen_labels:
            raise ValueError('duplicate include label %r for different paths (%s and %s)' % (
                label, seen_labels[label], source))
        seen_paths.add(source)
        seen_labels[label] = source
        entries.append({'path': source, 'label': label})
    return entries


def _schedule_root():
    return Path(os.environ.get('FUSION_CLOUD_BACKUP_ROOT', '/'))


def _schedule_paths():
    root = _schedule_root()
    return {
        'root': root,
        'script': root / 'usr/local/bin/fusionbox-cloud-backup',
        'cron': root / 'etc/cron.d/fusionbox-cloud-backup',
        'state': root / 'var/lib/fusionbox/cloud-backup-schedule.json',
        'work': root / 'var/lib/fusionbox/cloud-backup-work',
        'log': root / 'var/log/fusionbox-cloud-backup.log',
        'lock': root / 'var/lib/fusionbox/cloud-backup.lock',
        'registry': root / 'var/lib/fusionbox/compose-projects',
    }


def _atomic_write(path, content, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.fbtmp-', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(content)
        os.chmod(temp, mode)
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def _schedule_script(remote, keep, paths, includes=None):
    header = '\n'.join([
        '#!/bin/bash',
        'set +x',
        'REMOTE_DIR=' + shlex.quote(remote),
        'KEEP=%d' % keep,
        'WORK_DIR=' + shlex.quote(str(paths['work'])),
        'LOG=' + shlex.quote(str(paths['log'])),
        'LOCK=' + shlex.quote(str(paths['lock'])),
        'REG_DIR=' + shlex.quote(str(paths['registry'])),
        'FUSION_BIN="${FUSION_BIN:-/usr/local/bin/fusionbox}"',
        '',
    ])
    body = r"""umask 077
mkdir -p "$WORK_DIR" "$(dirname "$LOG")" "$(dirname "$LOCK")" "$REG_DIR" 2>/dev/null || true
touch "$LOG" 2>/dev/null
log_line() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" >> "$LOG" 2>/dev/null; }
log_size=$(stat -c%s "$LOG" 2>/dev/null || echo 0)
if [[ "$log_size" =~ ^[0-9]+$ ]] && [[ "$log_size" -gt 1048576 ]]; then
  tail -n 500 "$LOG" > "$LOG.tmp" 2>/dev/null && mv "$LOG.tmp" "$LOG" 2>/dev/null
fi
exec 9>"$LOCK"
flock -n 9 || exit 0
[[ -x "$FUSION_BIN" ]] || { log_line "fusionbox binary not executable: $FUSION_BIN"; log_line "run finished rc=1"; exit 1; }
shopt -s nullglob
found=0
found_include=0
rc=0
run_dir=$(mktemp -d "$WORK_DIR/run.XXXXXX") || { log_line "failed to create work directory"; log_line "run finished rc=1"; exit 1; }
trap 'rm -rf "$run_dir"' EXIT
ts=$(date +%Y%m%d-%H%M%S)
for reg in "$REG_DIR"/*.json; do
  [[ -f "$reg" ]] || continue
  project=$(basename "$reg" .json)
  [[ "$project" =~ ^[a-z0-9][a-z0-9_-]{0,47}$ ]] || continue
  found=1
  archive="$run_dir/$project-$ts.tar.gz"
  log_line "backup start: $project -> $REMOTE_DIR/$project"
  if "$FUSION_BIN" panels compose-backup backup "$project" "$archive" --confirm-stop-writers --remote "$REMOTE_DIR/$project" >>"$LOG" 2>&1; then
    if "$FUSION_BIN" panels cloud-backup prune "$REMOTE_DIR/$project" --keep "$KEEP" --json >>"$LOG" 2>&1; then
      log_line "backup ok: $project"
    else
      log_line "prune failed: $project"
      rc=1
    fi
  else
    log_line "backup failed: $project"
    rc=1
  fi
  rm -f "$archive"
done
__INCLUDE_BLOCK__(( found || found_include )) || log_line "no registered compose projects"
if [[ "$rc" -ne 0 ]]; then
  "$FUSION_BIN" system notify send --title "FusionBox backup schedule failed" "One or more backup tasks failed; see $LOG" >/dev/null 2>&1 || true
fi
log_line "run finished rc=$rc"
exit "$rc"
"""
    include_block = ''
    if includes:
        lines = [
            'push_include() {',
            '  local src="$1" label="$2"',
            '  found_include=1',
            '  log_line "include backup start: $label"',
            '  if "$FUSION_BIN" panels cloud-backup push-path "$src" "$REMOTE_DIR/_includes/$label" --json >>"$LOG" 2>&1; then',
            '    if "$FUSION_BIN" panels cloud-backup prune "$REMOTE_DIR/_includes/$label" --keep "$KEEP" --json >>"$LOG" 2>&1; then',
            '      log_line "include backup ok: $label"',
            '    else',
            '      log_line "prune failed: $label"',
            '      rc=1',
            '    fi',
            '  else',
            '    log_line "include backup failed: $label"',
            '    rc=1',
            '  fi',
            '}',
        ]
        for item in includes:
            lines.append('push_include %s %s' % (shlex.quote(item['path']), shlex.quote(item['label'])))
        include_block = '\n'.join(lines) + '\n'
    return header + body.replace('__INCLUDE_BLOCK__', include_block)


def schedule_install(remote, hour, keep, includes=None):
    spec = validate_remote(remote, directory=True)
    if type(hour) is not int or not 0 <= hour <= 23:
        raise ValueError('--hour must be an integer between 0 and 23')
    if type(keep) is not int or not 1 <= keep <= 1000:
        raise ValueError('--keep must be an integer between 1 and 1000')
    include_entries = _normalize_includes(includes)
    paths = _schedule_paths()
    script = _schedule_script(spec, keep, paths, include_entries)
    _atomic_write(paths['script'], script, 0o755)
    cron = ('# FusionBox scheduled off-site backup (daily backup of registered Compose projects and included paths)\n'
            'SHELL=/bin/bash\n'
            'PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin\n'
            '0 %d * * * root %s >/dev/null 2>&1\n' % (hour, paths['script']))
    _atomic_write(paths['cron'], cron, 0o644)
    state = {'schema_version': 1, 'tool': 'fusionbox', 'remote': spec, 'hour': hour, 'keep': keep,
             'includes': include_entries,
             'script': str(paths['script']), 'cron': str(paths['cron'])}
    _atomic_write(paths['state'], json.dumps(state, ensure_ascii=False, sort_keys=True) + '\n', 0o600)
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'schedule', 'subaction': 'install',
              'installed': True, 'remote': spec, 'hour': hour, 'keep': keep,
              'includes': include_entries,
              'script': str(paths['script']), 'cron': str(paths['cron'])}
    return result


def schedule_status():
    paths = _schedule_paths()
    installed = False
    state = {}
    try:
        if paths['state'].is_file():
            state = json.loads(paths['state'].read_text(encoding='utf-8'))
            installed = bool(paths['script'].is_file() and paths['cron'].is_file())
    except (OSError, ValueError):
        state = {}
        installed = False
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'schedule', 'subaction': 'status',
            'installed': installed,
            'remote': state.get('remote') if installed else None,
            'hour': state.get('hour') if installed else None,
            'keep': state.get('keep') if installed else None,
            'includes': state.get('includes', []) if installed else [],
            'script': str(paths['script']), 'cron': str(paths['cron'])}


def schedule_uninstall():
    paths = _schedule_paths()
    removed = []
    for key in ('script', 'cron', 'state'):
        target = paths[key]
        if target.exists():
            try:
                target.unlink()
                removed.append(str(target))
            except OSError:
                raise RemoteBackupError('failed to remove ' + str(target))
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'schedule', 'subaction': 'uninstall',
            'installed': False, 'removed': removed}


def schedule_run():
    paths = _schedule_paths()
    if not paths['script'].is_file():
        raise RemoteBackupError('schedule not installed; run: fusionbox panels cloud-backup schedule install <remote:dir>')
    proc = subprocess.run(['bash', str(paths['script'])], capture_output=True, text=True)
    if proc.stdout:
        sys.stdout.write(proc.stdout)
    if proc.stderr:
        sys.stderr.write(proc.stderr)
    return proc.returncode


def _usage_error(message):
    print('Error: ' + message, file=sys.stderr)
    print(USAGE, file=sys.stderr)
    return 2


def main(argv=None):
    parser = argparse.ArgumentParser(prog='fusionbox panels cloud-backup', add_help=True)
    parser.add_argument('action', choices=('status', 'push', 'pull', 'list', 'prune', 'push-path', 'schedule'))
    parser.add_argument('args', nargs='*')
    parser.add_argument('--json', action='store_true', help='Machine-readable JSON output')
    parser.add_argument('--keep', type=int, help='Number of newest files to keep (prune; default 7 for schedule)')
    parser.add_argument('--hour', type=int, help='Daily hour 0-23 for scheduled backup (default 3)')
    parser.add_argument('--include', action='append', default=None, metavar='PATH',
                        help='Extra absolute file/directory to archive during scheduled backup (repeatable)')
    parsed = parser.parse_args(argv)
    try:
        if parsed.include and not (parsed.action == 'schedule' and parsed.args and parsed.args[0] == 'install'):
            return _usage_error('--include is only valid with schedule install')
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
        if parsed.action == 'schedule':
            sub = parsed.args[0] if parsed.args else ''
            if sub == 'install':
                if len(parsed.args) != 2:
                    return _usage_error('schedule install expects <remote:dir>')
                hour = 3 if parsed.hour is None else parsed.hour
                keep = 7 if parsed.keep is None else parsed.keep
                validate_remote(parsed.args[1], directory=True)
                result = schedule_install(parsed.args[1], hour, keep, parsed.include)
                if parsed.json:
                    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
                else:
                    print('Schedule installed: daily at %02d:00 -> %s (keep %d); cron: %s' % (
                        result['hour'], result['remote'], result['keep'], result['cron']))
                return 0
            if len(parsed.args) != 1:
                return _usage_error('schedule requires exactly one of install|status|run|uninstall')
            if sub == 'status':
                result = schedule_status()
                if parsed.json:
                    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
                elif result['installed']:
                    print('Schedule installed: daily at %02d:00 -> %s (keep %d); script: %s' % (
                        result['hour'], result['remote'], result['keep'], result['script']))
                else:
                    print('Schedule not installed.')
                return 0
            if sub == 'uninstall':
                result = schedule_uninstall()
                if parsed.json:
                    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
                else:
                    print('Schedule uninstalled' + (' (' + ', '.join(result['removed']) + ')' if result['removed'] else ''))
                return 0
            if sub == 'run':
                return schedule_run()
            return _usage_error('schedule subaction must be install|status|run|uninstall')
        if parsed.action == 'push-path':
            if len(parsed.args) != 2:
                return _usage_error('push-path expects <local-file|dir> <remote:dir>')
            validate_remote(parsed.args[1], directory=True)
            result = push_path(parsed.args[0], parsed.args[1])
            if parsed.json:
                print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            else:
                print('Archived and uploaded: %s -> %s (%d bytes, %d entries, sha256 %s)' % (
                    result['source'], result['remote'], result['size'], result['entries'], result['sha256']))
            return 0
        if parsed.action in ('push', 'pull', 'list'):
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
        if parsed.action == 'prune':
            if len(parsed.args) != 1:
                return _usage_error('prune expects <remote:dir> --keep N')
            if parsed.keep is None:
                return _usage_error('prune requires --keep N')
            validate_remote(parsed.args[0])
            result = prune_remote(parsed.args[0], parsed.keep)
            if parsed.json:
                print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            else:
                print('Prune ok: kept %d, deleted %d under %s' % (
                    len(result['kept']), len(result['deleted']), result['remote']))
            return 0
        return _usage_error('unsupported action')
    except ValueError as error:
        return _usage_error(str(error))
    except RemoteBackupError as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
