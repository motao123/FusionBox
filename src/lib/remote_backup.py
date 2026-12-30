#!/usr/bin/env python3
"""rclone-backed off-site copy helpers for FusionBox backups (read/write single files)."""
import argparse
from collections import deque
import gzip
import hashlib
import json
import math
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
import zlib

REMOTE_RE = re.compile(r'^([A-Za-z0-9][A-Za-z0-9_.-]{0,63}):([^\x00-\x1f\x7f\s]{1,1024})$')
SHA256_RE = re.compile(r'^[0-9a-f]{64}$')
DRIVE_PREFIX_RE = re.compile(r'^[A-Za-z]:')
ARCHIVE_UNSAFE_LIMIT = 50
DEFAULT_MAX_BYTES = 256 * 1024 * 1024 * 1024
DEFAULT_MAX_MEMBERS = 500000
MAX_MEMBER_PATH = 3072
MAX_MEMBER_COMPONENT = 255
MAX_LINK_TARGET = 4096
MAX_PATH_DEPTH = 64
MAX_SYMLINK_EXPANSIONS = 40
MAX_SINGLE_READ = 64 * 1024 * 1024
STAGING_PREFIX = '.fb-restore-'
USAGE = ('Usage: fusionbox panels cloud-backup <status|push|pull|list|prune|push-path|verify|restore|schedule> [args] [--json]\n'
         '  status                              Show rclone availability and configured remotes\n'
         '  push <local-file> <remote:path>     Upload one file via temp name, verify size, rename\n'
         '  pull <remote:path> <local-file>     Download to temp file, verify size, atomic replace (0600)\n'
         '  list <remote:path>                  List a remote directory (names / sizes / times)\n'
         '  prune <remote:dir> --keep N         Keep the newest N files, delete older ones\n'
         '  push-path <local-file|dir> <remote:dir>  Archive a file/directory as tar.gz and upload\n'
         '  verify <remote:file> [--sha256 HEX] Download and verify checksum, tar.gz integrity and member safety\n'
         '  restore <remote:file> <target-dir> --confirm [--sha256 HEX] [--preserve-owner]  Safely extract a push-path archive into a new or empty directory\n'
         '  limits: --max-bytes N (default 256 GiB), --max-members N (default 500000) apply to verify/restore\n'
         '  schedule install <remote:dir> [--hour H] [--keep N] [--include PATH]...  Daily backup of registered Compose projects and extra paths\n'
         '  schedule status|run|uninstall       Show / run now / remove the scheduled backup job')

class RemoteBackupError(RuntimeError):
    pass


class ArchiveInvalid(RuntimeError):
    pass


class _ExtractFailure(RuntimeError):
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


def pull_file(remote, local, timeout=3600, max_size=None):
    spec = validate_remote(remote)
    if spec.endswith('/'):
        raise RemoteBackupError('pull requires a remote file path, not a directory')
    if max_size is not None:
        if type(max_size) is not int or max_size < 1:
            raise ValueError('max_size must be a positive integer')
    stat = remote_stat(spec)
    if stat.get('IsDir'):
        raise RemoteBackupError('remote path is a directory; pass a file path')
    try:
        expected = int(stat.get('Size', -1))
    except (TypeError, ValueError):
        expected = -1
    if expected < 0:
        raise RemoteBackupError('cannot determine remote file size')
    if max_size is not None and expected > max_size:
        raise RemoteBackupError('remote file exceeds download safety limit (%d bytes)' % max_size)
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
        actual = os.path.getsize(temp)
        if actual != expected:
            raise RemoteBackupError('downloaded size verification failed')
        if max_size is not None and actual > max_size:
            raise RemoteBackupError('remote file exceeds download safety limit (%d bytes)' % max_size)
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


def _collect_backup_entries(source):
    entries = []
    skipped = {'special': 0, 'links': 0, 'names': 0}
    links = []
    link_targets = {}

    def visit(path, arcname, root=False):
        try:
            info = os.lstat(path)
        except OSError as error:
            raise RemoteBackupError('failed to read backup source %s: %s' % (
                path, _clean_error_text(error))) from None
        if stat.S_ISLNK(info.st_mode):
            kind = 'symlink'
        elif stat.S_ISREG(info.st_mode):
            kind = 'file'
        elif stat.S_ISDIR(info.st_mode):
            kind = 'directory'
        else:
            skipped['special'] += 1
            return
        clean, problem = _sanitize_member_name(arcname, kind)
        if problem:
            if root:
                raise RemoteBackupError('cannot archive source with an unsupported name: ' + problem)
            skipped['names'] += 1
            return
        entry = {'path': path, 'name': clean, 'kind': kind, 'stat': info,
                 'size': info.st_size if kind == 'file' else 0, 'linkname': ''}
        if kind == 'symlink':
            try:
                target = os.readlink(path)
            except OSError as error:
                raise RemoteBackupError('failed to read symbolic link %s: %s' % (
                    path, _clean_error_text(error))) from None
            entry['linkname'] = target
            links.append(entry)
            link_targets[clean] = target
        entries.append(entry)
        if kind == 'directory':
            try:
                if os.name == 'nt':
                    with os.scandir(path) as iterator:
                        children = sorted(iterator, key=lambda item: item.name)
                else:
                    descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0)
                                         | getattr(os, 'O_NOFOLLOW', 0))
                    try:
                        current = os.fstat(descriptor)
                        if not stat.S_ISDIR(current.st_mode) or (current.st_dev, current.st_ino) != (
                                info.st_dev, info.st_ino):
                            raise RemoteBackupError('backup directory changed during scan: ' + path)
                        with os.scandir(descriptor) as iterator:
                            children = sorted(iterator, key=lambda item: item.name)
                    finally:
                        os.close(descriptor)
            except OSError as error:
                raise RemoteBackupError('failed to read backup directory %s: %s' % (
                    path, _clean_error_text(error))) from None
            for child in children:
                visit(os.path.join(path, child.name), clean + '/' + child.name)

    visit(source, os.path.basename(source), root=True)
    rejected = set()
    for entry in links:
        if _symlink_problem(entry['name'], entry['linkname'], link_targets):
            skipped['links'] += 1
            rejected.add(id(entry))
    return [entry for entry in entries if id(entry) not in rejected], skipped


def _verify_collected_sources(entries):
    for entry in entries:
        if entry['kind'] == 'file':
            continue
        try:
            current = os.lstat(entry['path'])
            if entry['kind'] == 'directory':
                type_ok = stat.S_ISDIR(current.st_mode)
            else:
                type_ok = stat.S_ISLNK(current.st_mode)
            if not type_ok or (current.st_dev, current.st_ino) != (
                    entry['stat'].st_dev, entry['stat'].st_ino):
                raise RemoteBackupError('backup source changed before archiving: ' + entry['path'])
            if entry['kind'] == 'symlink' and os.readlink(entry['path']) != entry['linkname']:
                raise RemoteBackupError('backup symlink changed before archiving: ' + entry['path'])
        except RemoteBackupError:
            raise
        except OSError as error:
            raise RemoteBackupError('backup source changed before archiving: %s (%s)' % (
                entry['path'], _clean_error_text(error))) from None


def _add_verified_file(archive, info, entry):
    descriptor = os.open(entry['path'], os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
                         | getattr(os, 'O_NONBLOCK', 0))
    try:
        opened = os.fstat(descriptor)
        expected = entry['stat']
        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino, opened.st_size,
                                                 opened.st_mtime_ns) != (
                expected.st_dev, expected.st_ino, entry['size'], expected.st_mtime_ns):
            raise RemoteBackupError('backup source changed during archiving: ' + entry['path'])
        with os.fdopen(descriptor, 'rb') as stream:
            descriptor = -1
            archive.addfile(info, stream)
            after = os.fstat(stream.fileno())
            if (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns) != (
                    expected.st_dev, expected.st_ino, entry['size'], expected.st_mtime_ns):
                raise RemoteBackupError('backup source changed while archiving: ' + entry['path'])
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def _tarinfo_for_entry(entry):
    info = tarfile.TarInfo(entry['name'])
    source = entry['stat']
    info.mode = stat.S_IMODE(source.st_mode)
    info.uid = source.st_uid
    info.gid = source.st_gid
    info.mtime = int(source.st_mtime)
    if entry['kind'] == 'directory':
        info.type = tarfile.DIRTYPE
        info.size = 0
    elif entry['kind'] == 'file':
        info.type = tarfile.REGTYPE
        info.size = entry['size']
    else:
        info.type = tarfile.SYMTYPE
        info.linkname = entry['linkname']
        info.size = 0
    return info


def push_path(local_path, remote_dir, timeout=3600):
    source = validate_backup_path(local_path)
    spec = validate_remote(remote_dir, directory=True)
    label = path_label(source)
    archive_name = '%s-%s.tar.gz' % (label, time.strftime('%Y%m%d-%H%M%S'))
    with tempfile.TemporaryDirectory(prefix='fb-path-', dir=_trusted_tempdir()) as tmpdir:
        archive_path = os.path.join(tmpdir, archive_name)
        fd = os.open(archive_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)
        try:
            collected, skipped = _collect_backup_entries(source)
            _verify_collected_sources(collected)
            with tarfile.open(archive_path, 'w:gz') as archive:
                for entry in collected:
                    info = _tarinfo_for_entry(entry)
                    if entry['kind'] == 'file':
                        _add_verified_file(archive, info, entry)
                    else:
                        archive.addfile(info)
            checked = _verify_tar_gzip(archive_path)
            if not checked.get('valid') or not checked.get('restorable'):
                detail = checked.get('error') or _unsafe_summary(checked)
                raise RemoteBackupError('created archive is not restorable: ' + detail)
        except RemoteBackupError:
            raise
        except (tarfile.TarError, OSError, ValueError) as error:
            raise RemoteBackupError('failed to create backup archive: %s' % _clean_error_text(error)) from None
        digest = _file_sha256(archive_path)
        size = os.path.getsize(archive_path)
        target = _join_remote(spec, archive_name)
        push_file(archive_path, target, timeout=timeout)
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'push-path',
            'source': source, 'label': label, 'archive': archive_name, 'remote': target,
            'size': size, 'sha256': digest, 'files': checked['files'], 'entries': checked['entries'],
            'directories': checked['directories'], 'symlinks': checked['symlinks'],
            'skipped': sum(skipped.values()), 'skipped_special': skipped['special'],
            'skipped_links': skipped['links'], 'skipped_names': skipped['names'],
            'restorable': True, 'verified': True}


def validate_sha256(value):
    if not isinstance(value, str):
        raise ValueError('--sha256 must be 64 hexadecimal characters')
    cleaned = value.strip().lower()
    if cleaned.startswith('sha256:'):
        cleaned = cleaned[7:].strip()
    if not SHA256_RE.fullmatch(cleaned):
        raise ValueError('--sha256 must be 64 hexadecimal characters')
    return cleaned


def validate_limit(value, name, default):
    if value is None:
        return default
    if type(value) is not int or value < 1 or value > 10 ** 15:
        raise ValueError('%s must be a positive integer' % name)
    return value


def _is_root():
    return hasattr(os, 'geteuid') and os.geteuid() == 0


def _root_controlled_path_chain(directory):
    if not _is_root():
        return True
    path = Path(directory)
    if not path.is_absolute():
        return False
    try:
        info = os.lstat(path)
        while True:
            if not stat.S_ISDIR(info.st_mode):
                return False
            if info.st_uid != 0:
                return False
            if (info.st_mode & 0o022) and not (info.st_mode & stat.S_ISVTX):
                return False
            parent = path.parent
            if parent == path:
                return True
            path = parent
            info = os.lstat(path)
    except OSError:
        return False


def _trusted_tempdir():
    base = tempfile.gettempdir()
    if _is_root():
        real = os.path.realpath(base)
        if not _root_controlled_path_chain(real):
            raise RemoteBackupError('unsafe temporary directory for root: %s; set TMPDIR to a '
                                    'root-owned private directory' % base)
        return real
    return base


def _clean_error_text(error):
    text = str(error).strip() or error.__class__.__name__
    text = ''.join(ch if ord(ch) >= 32 and ord(ch) != 127 and not 0x80 <= ord(ch) <= 0x9F
                   and not 0xD800 <= ord(ch) <= 0xDFFF else '?' for ch in text)
    return text[:240]


def _safe_label(value):
    text = str(value)
    text = ''.join(ch if ord(ch) >= 32 and ord(ch) != 127 and not 0x80 <= ord(ch) <= 0x9F
                   and not 0xD800 <= ord(ch) <= 0xDFFF else '?'
                   for ch in text)
    return text[:240]


def _has_bad_name_chars(text):
    return any(ord(ch) < 32 or ord(ch) == 127 or 0x80 <= ord(ch) <= 0x9F
               or 0xD800 <= ord(ch) <= 0xDFFF for ch in text)


def _sanitize_member_name(raw, kind):
    if not isinstance(raw, str) or not raw:
        return None, 'invalid member name'
    if _has_bad_name_chars(raw):
        return None, 'invalid member name'
    if '\\' in raw or DRIVE_PREFIX_RE.match(raw):
        return None, 'unsupported path separator or drive prefix'
    name = raw[:-1] if kind == 'directory' and raw.endswith('/') else raw
    if not name or name.startswith('/'):
        return None, 'unsafe member path'
    parts = name.split('/')
    if any(part in ('', '.', '..') for part in parts):
        return None, 'unsafe member path'
    if any(len(part.encode('utf-8')) > MAX_MEMBER_COMPONENT for part in parts):
        return None, 'member path component is too long'
    if len(name.encode('utf-8')) > MAX_MEMBER_PATH:
        return None, 'member path is too long'
    if len(parts) > MAX_PATH_DEPTH:
        return None, 'member path is too deep'
    return name, None


def _link_text_ok(target):
    if not isinstance(target, str) or not target:
        return 'invalid symlink target'
    if _has_bad_name_chars(target):
        return 'invalid symlink target'
    if len(target.encode('utf-8')) > MAX_LINK_TARGET:
        return 'symlink target is too long'
    if '\\' in target or DRIVE_PREFIX_RE.match(target):
        return 'unsupported path separator or drive prefix in symlink target'
    if target.startswith('/'):
        return 'absolute symlink target'
    return None


def _resolve_symlink_target(name, target, link_targets):
    base = name.rsplit('/', 1)[0] if '/' in name else ''
    stack = [part for part in base.split('/') if part] if base else []
    pending = deque(part for part in target.split('/') if part)
    expansions = 0
    steps = 0
    while pending:
        steps += 1
        if steps > 10000:
            return None, 'symlink target chain is too deep or cyclic'
        part = pending.popleft()
        if part == '.':
            continue
        if part == '..':
            if not stack:
                return None, 'symlink target escapes the restore root'
            stack.pop()
            continue
        candidate = '/'.join(stack + [part])
        if candidate in link_targets:
            nested = link_targets[candidate]
            problem = _link_text_ok(nested)
            if problem:
                return None, 'symlink target chain is unsafe: ' + problem
            expansions += 1
            if expansions > MAX_SYMLINK_EXPANSIONS:
                return None, 'symlink target chain is too deep or cyclic'
            pending = deque(part for part in nested.split('/') if part) + pending
            continue
        stack.append(part)
    return '/'.join(stack), None


def _symlink_problem(name, target, link_targets):
    problem = _link_text_ok(target)
    if problem:
        return problem
    _, reason = _resolve_symlink_target(name, target, link_targets)
    return reason


def _member_kind(member):
    if getattr(member, 'issparse', lambda: False)():
        return 'special'
    member_type = getattr(member, 'type', None)
    if member_type in (tarfile.REGTYPE, tarfile.AREGTYPE):
        return 'file'
    if member_type == tarfile.DIRTYPE:
        return 'directory'
    if member_type == tarfile.SYMTYPE:
        return 'symlink'
    return 'special'


def _file_sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _looks_tar_gzip(remote_name, local_path):
    if remote_name.lower().endswith(('.tar.gz', '.tgz')):
        return True
    try:
        with open(local_path, 'rb') as stream:
            return stream.read(2) == b'\x1f\x8b'
    except OSError:
        return False


def _empty_archive_info():
    return {'format': 'tar.gz', 'valid': True, 'restorable': False,
            'entries': 0, 'files': 0, 'directories': 0, 'symlinks': 0, 'special': 0,
            'bytes': 0, 'unsafe': [], 'unsafe_total': 0}


def _inspect_archive_members(members, max_bytes=DEFAULT_MAX_BYTES, max_members=DEFAULT_MAX_MEMBERS):
    counts = {'entries': 0, 'files': 0, 'directories': 0, 'symlinks': 0, 'special': 0, 'bytes': 0}
    entries = []
    kind_by_name = {}
    link_targets = {}
    unsafe = []
    unsafe_total = 0
    if len(members) > max_members:
        raise ArchiveInvalid('archive exceeds maximum member count (%d)' % max_members)

    def flag(name, reason):
        nonlocal unsafe_total
        unsafe_total += 1
        if len(unsafe) < ARCHIVE_UNSAFE_LIMIT:
            unsafe.append({'name': _safe_label(name), 'reason': reason})

    for member in members:
        counts['entries'] += 1
        raw_name = member.name if isinstance(member.name, str) else ''
        kind = _member_kind(member)
        if kind == 'file':
            counts['files'] += 1
            size = getattr(member, 'size', None)
            if not isinstance(size, int) or size < 0:
                flag(raw_name or '<unnamed>', 'invalid file size')
                size = 0
            else:
                if size > max_bytes:
                    raise ArchiveInvalid('archive member exceeds maximum size (%d bytes): %s' % (
                        max_bytes, _safe_label(raw_name)))
                counts['bytes'] += size
                if counts['bytes'] > max_bytes:
                    raise ArchiveInvalid('archive exceeds maximum uncompressed size (%d bytes)' % max_bytes)
        elif kind == 'directory':
            counts['directories'] += 1
        elif kind == 'symlink':
            counts['symlinks'] += 1
        else:
            counts['special'] += 1
            is_link = getattr(member, 'islnk', lambda: False)()
            flag(raw_name or '<unnamed>', 'hard links are not supported' if is_link
                 else 'special files are not supported')
            continue

        name, problem = _sanitize_member_name(raw_name, kind)
        if problem:
            flag(raw_name or '<unnamed>', problem)
            continue

        mode = getattr(member, 'mode', None)
        uid = getattr(member, 'uid', None)
        gid = getattr(member, 'gid', None)
        mtime = getattr(member, 'mtime', None)
        if not isinstance(mode, int) or not 0 <= mode <= 0o7777:
            flag(name, 'invalid permission bits')
        if not isinstance(uid, int) or not isinstance(gid, int) \
                or not 0 <= uid <= 0xFFFFFFFF or not 0 <= gid <= 0xFFFFFFFF:
            flag(name, 'invalid owner id')
        if not isinstance(mtime, (int, float)) or not math.isfinite(mtime):
            flag(name, 'invalid modification time')

        if name in kind_by_name:
            flag(name, 'duplicate archive member')
            continue
        kind_by_name[name] = kind
        entry = {
            'name': name,
            'kind': kind,
            'mode': mode & 0o1777 if isinstance(mode, int) else 0,
            'uid': uid if isinstance(uid, int) else 0,
            'gid': gid if isinstance(gid, int) else 0,
            'mtime': mtime if isinstance(mtime, (int, float)) and math.isfinite(mtime) else None,
            'size': member.size if kind == 'file' and isinstance(member.size, int)
                    and member.size >= 0 else 0,
            'linkname': '',
            'member': member,
        }
        if kind == 'symlink':
            target = getattr(member, 'linkname', '')
            entry['linkname'] = target if isinstance(target, str) else ''
            if isinstance(target, str):
                link_targets[name] = target
        entries.append(entry)

    for entry in entries:
        parts = entry['name'].split('/')
        for index in range(1, len(parts)):
            parent = '/'.join(parts[:index])
            parent_kind = kind_by_name.get(parent)
            if parent_kind is not None and parent_kind != 'directory':
                flag(entry['name'], 'path traverses a non-directory member: ' + parent)
                break
    for entry in entries:
        if entry['kind'] != 'symlink':
            continue
        problem = _symlink_problem(entry['name'], entry['linkname'], link_targets)
        if problem:
            flag(entry['name'], problem)
            entry['linkname'] = ''
    return {'entries': entries, 'counts': counts, 'unsafe': unsafe, 'unsafe_total': unsafe_total}


def _apply_inspection(info, inspected):
    info.update(inspected['counts'])
    info['unsafe'] = inspected['unsafe']
    info['unsafe_total'] = inspected['unsafe_total']
    info['restorable'] = info['unsafe_total'] == 0


class _BoundedGzip:
    def __init__(self, gz, limit):
        self._gz = gz
        self._limit = limit

    def _check(self):
        position = self._gz.tell()
        if position > self._limit:
            raise ArchiveInvalid('archive expands beyond the safety limit (%d bytes)' % self._limit)

    def read(self, size=-1):
        if size is None or size < 0:
            chunks = []
            total = 0
            while True:
                chunk = self._gz.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_SINGLE_READ:
                    raise ArchiveInvalid('archive read request exceeds the per-call safety limit')
                chunks.append(chunk)
                self._check()
            return b''.join(chunks)
        if size > MAX_SINGLE_READ:
            raise ArchiveInvalid('archive read request exceeds the per-call safety limit')
        data = self._gz.read(size)
        self._check()
        return data

    def readinto(self, buffer):
        count = self._gz.readinto(buffer)
        self._check()
        return count

    def seek(self, offset, whence=0):
        if whence == os.SEEK_SET and offset > self._limit:
            raise ArchiveInvalid('archive expands beyond the safety limit (%d bytes)' % self._limit)
        if whence == os.SEEK_CUR and self._gz.tell() + offset > self._limit:
            raise ArchiveInvalid('archive expands beyond the safety limit (%d bytes)' % self._limit)
        result = self._gz.seek(offset, whence)
        self._check()
        return result

    def tell(self):
        return self._gz.tell()

    def __getattr__(self, name):
        return getattr(self._gz, name)


def _read_tar_gzip(path, callback, max_bytes=DEFAULT_MAX_BYTES, max_members=DEFAULT_MAX_MEMBERS):
    read_limit = max_bytes + max(32 * 1024 * 1024, max_members * 4096 + 1024 * 1024)
    try:
        with gzip.open(path, 'rb') as gz:
            bounded = _BoundedGzip(gz, read_limit)
            with tarfile.open(fileobj=bounded, mode='r:') as archive:
                members = []
                total = 0
                for member in archive:
                    if len(members) >= max_members:
                        raise ArchiveInvalid('archive exceeds maximum member count (%d)' % max_members)
                    if _member_kind(member) == 'file':
                        size = getattr(member, 'size', 0)
                        if isinstance(size, int) and size > 0:
                            total += size
                            if total > max_bytes:
                                raise ArchiveInvalid('archive exceeds maximum uncompressed size (%d bytes)' % max_bytes)
                    members.append(member)
                result = callback(archive, members)
            while bounded.read(1024 * 1024):
                pass
            return result
    except (ArchiveInvalid, _ExtractFailure):
        raise
    except (tarfile.TarError, EOFError, OSError, ValueError, OverflowError, zlib.error) as error:
        raise ArchiveInvalid(_clean_error_text(error)) from None


def _consume_member(stream, expected, name):
    remaining = expected
    while remaining > 0:
        chunk = stream.read(min(1024 * 1024, remaining))
        if not chunk:
            raise ArchiveInvalid('truncated archive member: ' + name)
        remaining -= len(chunk)


def _verify_tar_gzip(path, max_bytes=DEFAULT_MAX_BYTES, max_members=DEFAULT_MAX_MEMBERS):
    info = _empty_archive_info()

    def callback(archive, members):
        inspected = _inspect_archive_members(members, max_bytes=max_bytes, max_members=max_members)
        _apply_inspection(info, inspected)
        if info['unsafe_total'] == 0:
            for entry in inspected['entries']:
                if entry['kind'] != 'file':
                    continue
                stream = archive.extractfile(entry['member'])
                if stream is None:
                    raise ArchiveInvalid('cannot read archive member: ' + entry['name'])
                try:
                    _consume_member(stream, entry['size'], entry['name'])
                finally:
                    stream.close()
        return info

    try:
        _read_tar_gzip(path, callback, max_bytes=max_bytes, max_members=max_members)
    except ArchiveInvalid as error:
        info = _empty_archive_info()
        info['valid'] = False
        info['error'] = _clean_error_text(error)
    return info


def _archive_path(root, name):
    parts = name.split('/')
    if not parts or '\\' in name or any(part in ('', '.', '..') or _has_bad_name_chars(part) for part in parts):
        raise _ExtractFailure('unsafe archive member path: ' + name)
    candidate = Path(root).joinpath(*parts)
    if candidate == Path(root) or Path(root) not in candidate.parents:
        raise _ExtractFailure('unsafe archive member path: ' + name)
    return candidate


def _apply_metadata(path, entry, preserve_owner, symlink):
    try:
        if preserve_owner:
            if symlink:
                os.chown(path, entry['uid'], entry['gid'], follow_symlinks=False)
            else:
                os.chown(path, entry['uid'], entry['gid'])
        if not symlink:
            os.chmod(path, entry['mode'])
        if entry['mtime'] is not None:
            if symlink:
                try:
                    os.utime(path, (entry['mtime'], entry['mtime']), follow_symlinks=False)
                except (OSError, NotImplementedError, OverflowError):
                    pass
            else:
                os.utime(path, (entry['mtime'], entry['mtime']))
    except (OSError, OverflowError, ValueError) as error:
        raise _ExtractFailure('failed to apply metadata for %s: %s' % (
            entry['name'], _clean_error_text(error))) from None


def _copy_member(stream, output, expected, name):
    remaining = expected
    while remaining > 0:
        chunk = stream.read(min(1024 * 1024, remaining))
        if not chunk:
            raise ArchiveInvalid('truncated archive member: ' + name)
        output.write(chunk)
        remaining -= len(chunk)
    output.flush()
    try:
        os.fsync(output.fileno())
    except OSError:
        pass


def _fsync_dir(path):
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
    except OSError:
        return
    try:
        os.fsync(descriptor)
    except OSError:
        pass
    finally:
        os.close(descriptor)


def _extract_members(archive, entries, staging, preserve_owner):
    directories = [entry for entry in entries if entry['kind'] == 'directory']
    files = [entry for entry in entries if entry['kind'] == 'file']
    symlinks = [entry for entry in entries if entry['kind'] == 'symlink']
    current = '<archive>'
    previous_umask = os.umask(0o077)
    try:
        for entry in directories:
            current = entry['name']
            _archive_path(staging, entry['name']).mkdir(mode=0o700, parents=True, exist_ok=True)
        for entry in files:
            current = entry['name']
            path = _archive_path(staging, entry['name'])
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            stream = archive.extractfile(entry['member'])
            if stream is None:
                raise ArchiveInvalid('cannot read archive member: ' + entry['name'])
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0)
            descriptor = os.open(path, flags, 0o600)
            try:
                with os.fdopen(descriptor, 'wb') as output:
                    _copy_member(stream, output, entry['size'], entry['name'])
            finally:
                stream.close()
            _apply_metadata(path, entry, preserve_owner, False)
        for entry in symlinks:
            current = entry['name']
            path = _archive_path(staging, entry['name'])
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.symlink(entry['linkname'], path)
            _apply_metadata(path, entry, preserve_owner, True)
        for entry in sorted(directories, key=lambda item: item['name'].count('/'), reverse=True):
            current = entry['name']
            _apply_metadata(_archive_path(staging, entry['name']), entry, preserve_owner, False)
        _fsync_dir(staging)
    except (ArchiveInvalid, _ExtractFailure):
        raise
    except (OSError, OverflowError, ValueError) as error:
        raise _ExtractFailure('failed to restore %s: %s' % (current, _clean_error_text(error))) from None
    finally:
        os.umask(previous_umask)


def _extract_tar_gzip(path, staging, preserve_owner, max_bytes=DEFAULT_MAX_BYTES,
                      max_members=DEFAULT_MAX_MEMBERS, before_extract=None):
    info = _empty_archive_info()

    def callback(archive, members):
        inspected = _inspect_archive_members(members, max_bytes=max_bytes, max_members=max_members)
        _apply_inspection(info, inspected)
        if info['unsafe_total'] == 0:
            if before_extract is not None:
                before_extract(info)
            _extract_members(archive, inspected['entries'], staging, preserve_owner)
        return info

    _read_tar_gzip(path, callback, max_bytes=max_bytes, max_members=max_members)
    return info


def _unsafe_summary(info):
    unsafe = info.get('unsafe') or []
    parts = ['%s (%s)' % (item['name'], item['reason']) for item in unsafe[:3]]
    return '%d unsafe member(s): %s%s' % (
        info.get('unsafe_total', len(unsafe)), '; '.join(parts),
        ' ...' if info.get('unsafe_total', len(unsafe)) > len(parts) else '')


def _cleanup_staging(path):
    if not path or not os.path.lexists(path):
        return True
    try:
        if os.path.islink(path) or not os.path.isdir(path):
            os.unlink(path)
            return True
        os.chmod(path, 0o700)
        for current, directories, files in os.walk(path, topdown=True, followlinks=False):
            for name in directories:
                item = os.path.join(current, name)
                if not os.path.islink(item):
                    try:
                        os.chmod(item, 0o700)
                    except OSError:
                        pass
            for name in files:
                item = os.path.join(current, name)
                if not os.path.islink(item):
                    try:
                        os.chmod(item, 0o600)
                    except OSError:
                        pass
        shutil.rmtree(path)
        return True
    except OSError:
        return not os.path.lexists(path)


def _open_staging(path, expected=None):
    if os.name == 'nt':
        try:
            if os.path.islink(path):
                raise RemoteBackupError('restore staging directory is missing or unsafe: symlink')
            info = os.stat(path)
        except RemoteBackupError:
            raise
        except OSError as error:
            raise RemoteBackupError('restore staging directory is missing or unsafe: ' + _clean_error_text(error)) from None
        if not stat.S_ISDIR(info.st_mode):
            raise RemoteBackupError('restore staging path is not a directory')
        if expected is not None and (info.st_dev, info.st_ino) != (expected.st_dev, expected.st_ino):
            raise RemoteBackupError('restore staging directory was replaced')
        return None, info
    flags = os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as error:
        raise RemoteBackupError('restore staging directory is missing or unsafe: ' + _clean_error_text(error)) from None
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISDIR(info.st_mode):
            raise RemoteBackupError('restore staging path is not a directory')
        if hasattr(os, 'geteuid') and info.st_uid != os.geteuid():
            raise RemoteBackupError('restore staging directory has an unexpected owner')
        if os.name != 'nt' and stat.S_IMODE(info.st_mode) != 0o700:
            raise RemoteBackupError('restore staging directory permissions changed')
        if expected is not None and (info.st_dev, info.st_ino) != (expected.st_dev, expected.st_ino):
            raise RemoteBackupError('restore staging directory was replaced')
        return descriptor, info
    except BaseException:
        os.close(descriptor)
        raise


def _existing_target_mode(final_target):
    try:
        info = os.lstat(final_target)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise RemoteBackupError('cannot inspect restore target: ' + _clean_error_text(error)) from None
    if stat.S_ISLNK(info.st_mode):
        raise RemoteBackupError('restore target must not be a symlink: ' + final_target)
    if not stat.S_ISDIR(info.st_mode):
        raise RemoteBackupError('restore target exists and is not a directory: ' + final_target)
    if _is_root() and (info.st_uid != 0 or (info.st_mode & 0o022)):
        raise RemoteBackupError('existing restore target directory must be root-owned and not group/other writable: ' + final_target)
    try:
        if os.listdir(final_target):
            raise RemoteBackupError('restore target directory is not empty; refusing to overwrite: ' + final_target)
    except RemoteBackupError:
        raise
    except OSError as error:
        raise RemoteBackupError('cannot inspect restore target: ' + _clean_error_text(error)) from None
    return stat.S_IMODE(info.st_mode)


def _check_remote_download_size(spec, max_bytes):
    info = remote_stat(spec)
    if info.get('IsDir'):
        raise RemoteBackupError('remote path is a directory; pass a file path')
    try:
        size = int(info.get('Size', -1))
    except (TypeError, ValueError):
        size = -1
    if size < 0:
        raise RemoteBackupError('cannot determine remote file size')
    if size > max_bytes + 1024 * 1024:
        raise RemoteBackupError('remote backup exceeds download safety limit (%d bytes)' % max_bytes)
    return size


def _prepare_restore_target(target):
    if not isinstance(target, str) or not target:
        raise RemoteBackupError('restore target directory is required')
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in target):
        raise RemoteBackupError('restore target must not contain control characters')
    if not os.path.isabs(target):
        raise RemoteBackupError('restore target must be an absolute path: ' + target)
    stripped = target.rstrip('/')
    if not stripped:
        raise RemoteBackupError('refusing to restore into the filesystem root')
    if os.path.basename(stripped) in ('.', '..'):
        raise RemoteBackupError('invalid restore target: ' + target)
    absolute = os.path.abspath(target)
    while len(absolute) > 1 and absolute.startswith('//'):
        absolute = absolute[1:]
    if os.path.dirname(absolute) == absolute:
        raise RemoteBackupError('refusing to restore into the filesystem root')
    parent = os.path.dirname(absolute)
    base = os.path.basename(absolute)
    if not base or base in ('.', '..'):
        raise RemoteBackupError('invalid restore target: ' + target)
    try:
        parent_ok = os.path.isdir(parent)
        parent_exists = os.path.exists(parent)
        if not parent_ok:
            if parent_exists:
                raise RemoteBackupError('restore target parent is not a directory: ' + parent)
            raise RemoteBackupError('restore target parent directory does not exist: ' + parent)
        real_parent = os.path.realpath(parent)
        if _is_root() and not _root_controlled_path_chain(real_parent):
            raise RemoteBackupError('restore target parent directory must be root-owned and not group/other '
                                    'writable (root-owned sticky directories are allowed): ' + real_parent)
        parent_stat = os.stat(real_parent)
        final_target = os.path.join(real_parent, base)
        if os.path.dirname(final_target) == final_target:
            raise RemoteBackupError('refusing to restore into the filesystem root')
    except RemoteBackupError:
        raise
    except OSError as error:
        raise RemoteBackupError('cannot inspect restore target parent: ' + _clean_error_text(error)) from None
    existing_mode = _existing_target_mode(final_target)
    return final_target, (0o700 if existing_mode is None else existing_mode), parent_stat


def verify_remote(remote, expected_sha256=None, timeout=3600,
                  max_bytes=DEFAULT_MAX_BYTES, max_members=DEFAULT_MAX_MEMBERS):
    spec = validate_remote(remote)
    expected = validate_sha256(expected_sha256) if expected_sha256 is not None else None
    max_bytes = validate_limit(max_bytes, '--max-bytes', DEFAULT_MAX_BYTES)
    max_members = validate_limit(max_members, '--max-members', DEFAULT_MAX_MEMBERS)
    _check_remote_download_size(spec, max_bytes)
    with tempfile.TemporaryDirectory(prefix='fb-verify-', dir=_trusted_tempdir()) as tempdir:
        local = os.path.join(tempdir, 'download.bin')
        pull_file(spec, local, timeout=timeout, max_size=max_bytes + 1024 * 1024)
        size = os.path.getsize(local)
        digest = _file_sha256(local)
        match = None if expected is None else digest == expected
        is_archive = _looks_tar_gzip(spec, local)
        if not is_archive and size > max_bytes:
            return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'verify', 'remote': spec,
                    'size': size, 'sha256': digest, 'expected_sha256': expected, 'sha256_match': match,
                    'archive': None, 'restorable': False, 'ok': False,
                    'error': 'backup exceeds maximum size (%d bytes)' % max_bytes}
        archive = _verify_tar_gzip(local, max_bytes=max_bytes, max_members=max_members) if is_archive else None
        restorable = bool(archive and archive.get('valid') and archive.get('restorable'))
        if archive is None:
            ok = match is True
        else:
            ok = (match is not False) and restorable
        result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'verify', 'remote': spec,
                  'size': size, 'sha256': digest, 'expected_sha256': expected, 'sha256_match': match,
                  'archive': archive, 'restorable': restorable, 'ok': ok}
        if archive is None and expected is None:
            result['error'] = 'non-archive file requires --sha256 to verify'
        return result


def restore_remote(remote, target, confirm=False, expected_sha256=None, preserve_owner=False,
                   timeout=3600, max_bytes=DEFAULT_MAX_BYTES, max_members=DEFAULT_MAX_MEMBERS):
    if confirm is not True:
        raise ValueError('restore requires --confirm')
    spec = validate_remote(remote)
    expected = validate_sha256(expected_sha256) if expected_sha256 is not None else None
    max_bytes = validate_limit(max_bytes, '--max-bytes', DEFAULT_MAX_BYTES)
    max_members = validate_limit(max_members, '--max-members', DEFAULT_MAX_MEMBERS)
    if preserve_owner and (not _is_root() or not hasattr(os, 'chown')):
        raise RemoteBackupError('--preserve-owner requires root')
    final_target, initial_mode, parent_stat = _prepare_restore_target(target)
    parent = os.path.dirname(final_target)
    _check_remote_download_size(spec, max_bytes)
    with tempfile.TemporaryDirectory(prefix='fb-restore-download-', dir=_trusted_tempdir()) as tempdir:
        local = os.path.join(tempdir, 'download.bin')
        pull_file(spec, local, timeout=timeout, max_size=max_bytes + 1024 * 1024)
        size = os.path.getsize(local)
        digest = _file_sha256(local)
        if expected is not None and digest != expected:
            raise RemoteBackupError('sha256 mismatch; refusing to restore (expected %s, got %s)' % (
                expected, digest))
        if not _looks_tar_gzip(spec, local):
            raise RemoteBackupError('restore requires a tar.gz archive created by push-path')
        try:
            staging = tempfile.mkdtemp(prefix=STAGING_PREFIX, dir=parent)
        except OSError as error:
            raise RemoteBackupError('cannot create restore staging directory: ' + _clean_error_text(error)) from None
        staging_fd = None
        staging_info = None
        activated = False

        def ensure_unchanged():
            try:
                parent_now = os.stat(parent)
            except OSError as error:
                raise RemoteBackupError('cannot inspect restore target parent: ' + _clean_error_text(error)) from None
            if (parent_now.st_dev, parent_now.st_ino) != (parent_stat.st_dev, parent_stat.st_ino):
                raise RemoteBackupError('restore target parent directory changed during restore: ' + parent)
            if _is_root() and not _root_controlled_path_chain(parent):
                raise RemoteBackupError('restore target parent directory is no longer safe: ' + parent)
            descriptor, _ = _open_staging(staging, staging_info)
            if descriptor is not None:
                os.close(descriptor)

        def before_extract(info):
            ensure_unchanged()
            required = info['bytes'] + max(16 * 1024 * 1024, info['bytes'] // 20) + info['entries'] * 512
            try:
                free = shutil.disk_usage(parent).free
            except OSError as error:
                raise RemoteBackupError('cannot determine free space for restore target: ' + _clean_error_text(error)) from None
            if required > free:
                raise RemoteBackupError('not enough free space for restore: need %d bytes, available %d' % (
                    required, free))
            if hasattr(os, 'statvfs'):
                try:
                    stats = os.statvfs(parent)
                except OSError:
                    stats = None
                if stats is not None and stats.f_files > 0 and info['entries'] > stats.f_ffree:
                    raise RemoteBackupError('not enough free inodes for restore: need %d, available %d' % (
                        info['entries'], stats.f_ffree))

        try:
            try:
                os.chmod(staging, 0o700)
                staging_fd, staging_info = _open_staging(staging)
            except RemoteBackupError:
                raise
            except OSError as error:
                raise RemoteBackupError('cannot prepare restore staging directory: ' + _clean_error_text(error)) from None
            try:
                info = _extract_tar_gzip(local, staging, preserve_owner, max_bytes=max_bytes,
                                         max_members=max_members, before_extract=before_extract)
            except ArchiveInvalid as error:
                raise RemoteBackupError('cannot restore archive: ' + str(error)) from None
            except _ExtractFailure as error:
                raise RemoteBackupError(str(error)) from None
            if info.get('unsafe_total'):
                raise RemoteBackupError('refusing to restore unsafe archive: ' + _unsafe_summary(info))
            try:
                ensure_unchanged()
                mode = _existing_target_mode(final_target)
                if mode is None:
                    mode = initial_mode
                if staging_fd is not None:
                    try:
                        os.fsync(staging_fd)
                    except OSError:
                        pass
                    if hasattr(os, 'fchmod'):
                        os.fchmod(staging_fd, mode)
                    else:
                        os.chmod(staging, mode)
                    try:
                        os.fsync(staging_fd)
                    except OSError:
                        pass
                else:
                    os.chmod(staging, mode)
                os.replace(staging, final_target)
            except RemoteBackupError:
                raise
            except OSError as error:
                raise RemoteBackupError('failed to activate restored directory: ' + _clean_error_text(error)) from None
            activated = True
            _fsync_dir(parent)
            return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'restore', 'remote': spec,
                    'target': final_target, 'size': size, 'sha256': digest,
                    'entries': info['entries'], 'files': info['files'],
                    'directories': info['directories'], 'symlinks': info['symlinks'],
                    'bytes': info['bytes'], 'owner_preserved': bool(preserve_owner), 'verified': True}
        except Exception as error:
            if not activated and not _cleanup_staging(staging):
                message = str(error) + '; staging directory retained: ' + staging
                if isinstance(error, RemoteBackupError):
                    raise RemoteBackupError(message) from None
                raise RemoteBackupError(message) from error
            raise
        finally:
            if staging_fd is not None:
                try:
                    os.close(staging_fd)
                except OSError:
                    pass
            if not activated:
                _cleanup_staging(staging)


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


def _print_verify_text(result):
    print('Remote: %s (%d bytes, sha256 %s)' % (result['remote'], result['size'], result['sha256']))
    if result['expected_sha256'] is None:
        print('Checksum: not checked')
    elif result['sha256_match']:
        print('Checksum: OK')
    else:
        print('Checksum: MISMATCH (expected %s)' % result['expected_sha256'])
    archive = result['archive']
    if archive is None:
        if result['expected_sha256'] is None:
            print('Archive: not a tar.gz file (non-archive verification requires --sha256)')
        else:
            print('Archive: not a tar.gz file (checksum-only verification)')
    elif not archive.get('valid'):
        print('Archive: INVALID (%s)' % archive.get('error', 'unknown archive error'))
    else:
        print('Archive: tar.gz valid (%d entries, %d files, %d directories, %d symlinks, %d bytes)' % (
            archive['entries'], archive['files'], archive['directories'],
            archive['symlinks'], archive['bytes']))
        if archive.get('unsafe_total'):
            print('Unsafe members: ' + _unsafe_summary(archive))
        else:
            print('Restorable: yes')
    print('Verification OK.' if result['ok'] else 'Verification FAILED.')


def _print_restore_text(result):
    print('Restored: %s -> %s (%d entries, %d files, %d directories, %d symlinks, %d bytes; sha256 %s; '
          'owner preserved: %s)' % (
              result['remote'], result['target'], result['entries'], result['files'],
              result['directories'], result['symlinks'], result['bytes'], result['sha256'],
              'yes' if result['owner_preserved'] else 'no'))


def _print_usage_error(message):
    print('Error: ' + message, file=sys.stderr)
    print(USAGE, file=sys.stderr)
    return 2


def main(argv=None):
    parser = argparse.ArgumentParser(prog='fusionbox panels cloud-backup', add_help=True)
    parser.add_argument('action', choices=('status', 'push', 'pull', 'list', 'prune', 'push-path',
                                            'verify', 'restore', 'schedule'))
    parser.add_argument('args', nargs='*')
    parser.add_argument('--json', action='store_true', help='Machine-readable JSON output')
    parser.add_argument('--keep', type=int, help='Number of newest files to keep (prune; default 7 for schedule)')
    parser.add_argument('--hour', type=int, help='Daily hour 0-23 for scheduled backup (default 3)')
    parser.add_argument('--include', action='append', default=None, metavar='PATH',
                        help='Extra absolute file/directory to archive during scheduled backup (repeatable)')
    parser.add_argument('--sha256', metavar='HEX', help='Expected SHA-256 for verify or restore')
    parser.add_argument('--confirm', action='store_true', help='Confirm restore into the target directory')
    parser.add_argument('--preserve-owner', action='store_true',
                        help='Preserve numeric uid/gid during restore (requires root)')
    parser.add_argument('--max-bytes', type=int,
                        help='Maximum uncompressed backup bytes for verify/restore (default %d)' % DEFAULT_MAX_BYTES)
    parser.add_argument('--max-members', type=int,
                        help='Maximum archive member count for verify/restore (default %d)' % DEFAULT_MAX_MEMBERS)
    parsed = parser.parse_args(argv)
    action = parsed.action

    def _usage_error(message):
        if parsed.json and action in ('verify', 'restore'):
            print(json.dumps({'schema_version': 1, 'tool': 'fusionbox', 'action': action,
                              'ok': False, 'error': _clean_error_text(message)},
                             ensure_ascii=False, sort_keys=True))
            return 2
        return _print_usage_error(message)

    def _json_failure(message):
        return json.dumps({'schema_version': 1, 'tool': 'fusionbox', 'action': action,
                           'ok': False, 'error': _clean_error_text(message)},
                          ensure_ascii=False, sort_keys=True)

    try:
        if parsed.include and not (parsed.action == 'schedule' and parsed.args and parsed.args[0] == 'install'):
            return _usage_error('--include is only valid with schedule install')
        if parsed.confirm and parsed.action != 'restore':
            return _usage_error('--confirm is only valid with restore')
        if parsed.preserve_owner and parsed.action != 'restore':
            return _usage_error('--preserve-owner is only valid with restore')
        if parsed.sha256 is not None and parsed.action not in ('verify', 'restore'):
            return _usage_error('--sha256 is only valid with verify or restore')
        if parsed.max_bytes is not None and action not in ('verify', 'restore'):
            return _usage_error('--max-bytes is only valid with verify or restore')
        if parsed.max_members is not None and action not in ('verify', 'restore'):
            return _usage_error('--max-members is only valid with verify or restore')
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
                skipped_text = ''
                if result.get('skipped'):
                    skipped_text = '; skipped %d (special %d, links %d, names %d)' % (
                        result['skipped'], result['skipped_special'],
                        result['skipped_links'], result['skipped_names'])
                print('Archived and uploaded: %s -> %s (%d bytes, %d entries, sha256 %s%s)' % (
                    result['source'], result['remote'], result['size'], result['entries'],
                    result['sha256'], skipped_text))
            return 0
        if parsed.action == 'verify':
            if len(parsed.args) != 1:
                return _usage_error('verify expects <remote:file>')
            validate_remote(parsed.args[0])
            if parsed.sha256 is not None:
                validate_sha256(parsed.sha256)
            result = verify_remote(parsed.args[0], parsed.sha256,
                                   max_bytes=parsed.max_bytes, max_members=parsed.max_members)
            if parsed.json:
                print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            else:
                _print_verify_text(result)
            return 0 if result['ok'] else 1
        if parsed.action == 'restore':
            if len(parsed.args) != 2:
                return _usage_error('restore expects <remote:file> <target-dir>')
            validate_remote(parsed.args[0])
            if not parsed.confirm:
                return _usage_error('restore requires --confirm')
            if parsed.sha256 is not None:
                validate_sha256(parsed.sha256)
            result = restore_remote(parsed.args[0], parsed.args[1], confirm=parsed.confirm,
                                    expected_sha256=parsed.sha256, preserve_owner=parsed.preserve_owner,
                                    max_bytes=parsed.max_bytes, max_members=parsed.max_members)
            if parsed.json:
                print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            else:
                _print_restore_text(result)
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
        if parsed.json and action in ('verify', 'restore'):
            print(_json_failure(error))
            return 1
        print('Error: ' + _clean_error_text(error), file=sys.stderr)
        return 1
    except OSError as error:
        if parsed.json and action in ('verify', 'restore'):
            print(_json_failure(error))
            return 1
        print('Error: ' + _clean_error_text(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
