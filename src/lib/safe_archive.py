#!/usr/bin/env python3
"""Shared safety kernel for FusionBox backup archives.

This module owns the common rules for validating archive member names and
types, resolving symlink chains safely, bounding gzip/tar reads, reading and
verifying archive manifests, and extracting members into a private staging
directory.  Cloud backup (verify/restore/push-path) and system archive
inspection both use these rules so they cannot drift apart.
"""
import gzip
import hashlib
import json
import math
import os
import re
import stat
import tarfile
import time
import zlib
from collections import deque
from pathlib import Path, PurePosixPath

ARCHIVE_UNSAFE_LIMIT = 50
DEFAULT_MAX_BYTES = 256 * 1024 * 1024 * 1024
DEFAULT_MAX_MEMBERS = 500000
MAX_MEMBER_PATH = 3072
MAX_MEMBER_COMPONENT = 255
MAX_LINK_TARGET = 4096
MAX_PATH_DEPTH = 64
MAX_SYMLINK_EXPANSIONS = 40
MAX_SINGLE_READ = 64 * 1024 * 1024
MAX_MANIFEST_BYTES = 128 * 1024 * 1024
MANIFEST_MEMBER = '.fusionbox-path-manifest.json'
MANIFEST_SCHEMA = 'fusionbox.path-backup'
MANIFEST_VERSION = 2
DRIVE_PREFIX_RE = re.compile(r'^[A-Za-z]:')
SHA256_RE = re.compile(r'^[0-9a-f]{64}$')


class ArchiveInvalid(RuntimeError):
    pass


class ExtractFailure(RuntimeError):
    pass


def clean_error_text(error):
    text = str(error).strip() or error.__class__.__name__
    text = ''.join(ch if ord(ch) >= 32 and ord(ch) != 127 and not 0x80 <= ord(ch) <= 0x9F
                   and not 0xD800 <= ord(ch) <= 0xDFFF else '?' for ch in text)
    return text[:240]


def safe_label(value):
    text = str(value)
    text = ''.join(ch if ord(ch) >= 32 and ord(ch) != 127 and not 0x80 <= ord(ch) <= 0x9F
                   and not 0xD800 <= ord(ch) <= 0xDFFF else '?'
                   for ch in text)
    return text[:240]


def has_bad_name_chars(text):
    return any(ord(ch) < 32 or ord(ch) == 127 or 0x80 <= ord(ch) <= 0x9F
               or 0xD800 <= ord(ch) <= 0xDFFF for ch in text)


def sanitize_member_name(raw, kind):
    if not isinstance(raw, str) or not raw:
        return None, 'invalid member name'
    if has_bad_name_chars(raw):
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


def link_text_ok(target):
    if not isinstance(target, str) or not target:
        return 'invalid symlink target'
    if has_bad_name_chars(target):
        return 'invalid symlink target'
    if len(target.encode('utf-8')) > MAX_LINK_TARGET:
        return 'symlink target is too long'
    if '\\' in target or DRIVE_PREFIX_RE.match(target):
        return 'unsupported path separator or drive prefix in symlink target'
    if target.startswith('/'):
        return 'absolute symlink target'
    return None


def resolve_symlink_target(name, target, link_targets):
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
            problem = link_text_ok(nested)
            if problem:
                return None, 'symlink target chain is unsafe: ' + problem
            expansions += 1
            if expansions > MAX_SYMLINK_EXPANSIONS:
                return None, 'symlink target chain is too deep or cyclic'
            pending = deque(part for part in nested.split('/') if part) + pending
            continue
        stack.append(part)
    return '/'.join(stack), None


def symlink_problem(name, target, link_targets):
    problem = link_text_ok(target)
    if problem:
        return problem
    _, reason = resolve_symlink_target(name, target, link_targets)
    return reason


def member_kind(member):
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


def legacy_member_kind(member):
    """Compatibility classifier for older system/Compose backup archives.

    Those formats predate the cloud-backup hardening policy and used
    member.isfile()/isdir(), which accept GNU sparse/CONTTYPE regular files.
    """
    if member.isdir():
        return 'directory'
    if member.isfile():
        return 'file'
    return 'special'


def validate_legacy_member_name(raw, kind):
    """Name safety used by system/Compose archives before the cloud policy.

    Keeps their historical acceptance of legal Linux names (backslashes,
    controls, long names, etc.) while still rejecting absolute, '..' and
    non-normalised member paths.  Cloud backups use sanitize_member_name().
    """
    if kind not in ('file', 'directory') or not isinstance(raw, str) or not raw:
        return None, 'unsupported member'
    path = PurePosixPath(raw)
    if path.is_absolute() or '..' in path.parts or str(path) != raw:
        return None, 'unsafe member path'
    return raw, None


def manifest_default():
    return {'present': False, 'version': None, 'valid': None, 'entries': 0, 'hashes_verified': False}


def empty_archive_info():
    return {'format': 'tar.gz', 'valid': True, 'restorable': False,
            'entries': 0, 'files': 0, 'directories': 0, 'symlinks': 0, 'special': 0,
            'bytes': 0, 'unsafe': [], 'unsafe_total': 0, 'manifest': manifest_default()}


def manifest_integrity(info):
    manifest = info.get('manifest') or {}
    return bool(manifest.get('present') and manifest.get('valid') and manifest.get('hashes_verified'))


def apply_inspection(info, inspected):
    info.update(inspected['counts'])
    info['unsafe'] = inspected['unsafe']
    info['unsafe_total'] = inspected['unsafe_total']
    info['restorable'] = info['unsafe_total'] == 0


def inspect_archive_members(members, max_bytes=DEFAULT_MAX_BYTES, max_members=DEFAULT_MAX_MEMBERS):
    counts = {'entries': 0, 'files': 0, 'directories': 0, 'symlinks': 0, 'special': 0, 'bytes': 0}
    entries = []
    kind_by_name = {}
    link_targets = {}
    unsafe = []
    unsafe_total = 0
    manifest_member = None

    def flag(name, reason):
        nonlocal unsafe_total
        unsafe_total += 1
        if len(unsafe) < ARCHIVE_UNSAFE_LIMIT:
            unsafe.append({'name': safe_label(name), 'reason': reason})

    for member in members:
        raw_name = member.name if isinstance(member.name, str) else ''
        if raw_name == MANIFEST_MEMBER:
            if manifest_member is not None:
                flag(raw_name, 'duplicate archive manifest')
                continue
            kind = member_kind(member)
            size = getattr(member, 'size', None)
            if kind != 'file' or not isinstance(size, int) or size < 0 or size > MAX_MANIFEST_BYTES:
                flag(raw_name, 'invalid manifest member')
                continue
            manifest_member = member
            continue
        if counts['entries'] >= max_members:
            raise ArchiveInvalid('archive exceeds maximum member count (%d)' % max_members)
        counts['entries'] += 1
        kind = member_kind(member)
        if kind == 'file':
            counts['files'] += 1
            size = getattr(member, 'size', None)
            if not isinstance(size, int) or size < 0:
                flag(raw_name or '<unnamed>', 'invalid file size')
                size = 0
            else:
                if size > max_bytes:
                    raise ArchiveInvalid('archive member exceeds maximum size (%d bytes): %s' % (
                        max_bytes, safe_label(raw_name)))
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

        name, problem = sanitize_member_name(raw_name, kind)
        if problem:
            flag(raw_name or '<unnamed>', problem)
            continue
        if name == MANIFEST_MEMBER:
            flag(name, 'reserved archive manifest name')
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
        problem = symlink_problem(entry['name'], entry['linkname'], link_targets)
        if problem:
            flag(entry['name'], problem)
            entry['linkname'] = ''
    return {'entries': entries, 'counts': counts, 'unsafe': unsafe,
            'unsafe_total': unsafe_total, 'manifest_member': manifest_member}


class BoundedGzip:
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


def read_tar_gzip(path, callback, max_bytes=DEFAULT_MAX_BYTES, max_members=DEFAULT_MAX_MEMBERS):
    read_limit = max_bytes + max(32 * 1024 * 1024, max_members * 4096 + 1024 * 1024)
    try:
        with gzip.open(path, 'rb') as gz:
            bounded = BoundedGzip(gz, read_limit)
            with tarfile.open(fileobj=bounded, mode='r:') as archive:
                members = []
                total = 0
                manifest_seen = False
                user_count = 0
                for member in archive:
                    is_manifest = isinstance(member.name, str) and member.name == MANIFEST_MEMBER
                    if is_manifest:
                        if manifest_seen:
                            raise ArchiveInvalid('duplicate archive manifest')
                        manifest_seen = True
                        size = getattr(member, 'size', None)
                        if member_kind(member) != 'file' or not isinstance(size, int) \
                                or size < 0 or size > MAX_MANIFEST_BYTES:
                            raise ArchiveInvalid('invalid manifest member')
                    else:
                        if user_count >= max_members:
                            raise ArchiveInvalid('archive exceeds maximum member count (%d)' % max_members)
                        user_count += 1
                        if member_kind(member) == 'file':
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
    except (ArchiveInvalid, ExtractFailure):
        raise
    except (tarfile.TarError, EOFError, OSError, ValueError, OverflowError, zlib.error) as error:
        raise ArchiveInvalid(clean_error_text(error)) from None


def consume_member(stream, expected, name, hash_data=False):
    digest = hashlib.sha256() if hash_data else None
    remaining = expected
    while remaining > 0:
        chunk = stream.read(min(1024 * 1024, remaining))
        if not chunk:
            raise ArchiveInvalid('truncated archive member: ' + name)
        if digest is not None:
            digest.update(chunk)
        remaining -= len(chunk)
    return digest.hexdigest() if digest is not None else None


def read_manifest(archive, member):
    try:
        stream = archive.extractfile(member)
    except (tarfile.TarError, KeyError, OSError) as error:
        raise ArchiveInvalid('failed to read backup manifest: ' + clean_error_text(error)) from None
    if stream is None:
        raise ArchiveInvalid('backup manifest is not a readable file')
    data = bytearray()
    try:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            data.extend(chunk)
            if len(data) > MAX_MANIFEST_BYTES:
                raise ArchiveInvalid('backup manifest exceeds size limit')
    except ArchiveInvalid:
        raise
    except (OSError, EOFError, zlib.error) as error:
        raise ArchiveInvalid('failed to read backup manifest: ' + clean_error_text(error)) from None
    finally:
        stream.close()
    try:
        payload = json.loads(bytes(data).decode('utf-8'))
    except (UnicodeDecodeError, ValueError, RecursionError) as error:
        raise ArchiveInvalid('invalid backup manifest JSON: ' + clean_error_text(error)) from None
    except MemoryError:
        raise ArchiveInvalid('backup manifest is too large or complex') from None
    if not isinstance(payload, dict):
        raise ArchiveInvalid('backup manifest must be a JSON object')
    return payload


def validate_manifest(payload, entries):
    if payload.get('schema') != MANIFEST_SCHEMA or payload.get('version') != MANIFEST_VERSION:
        raise ArchiveInvalid('unsupported or invalid backup manifest')
    raw_entries = payload.get('entries')
    if not isinstance(raw_entries, list) or len(raw_entries) != len(entries):
        raise ArchiveInvalid('backup manifest entry count mismatch')
    by_name = {entry['name']: entry for entry in entries}
    result = {}
    for raw in raw_entries:
        if not isinstance(raw, dict):
            raise ArchiveInvalid('invalid backup manifest entry')
        name = raw.get('name')
        kind = raw.get('type')
        if not isinstance(name, str) or name in result or name not in by_name:
            raise ArchiveInvalid('backup manifest member mismatch')
        entry = by_name[name]
        if kind != entry['kind']:
            raise ArchiveInvalid('backup manifest type mismatch: ' + safe_label(name))
        entry_mtime = entry.get('mtime')
        raw_mtime = raw.get('mtime')
        if (raw.get('mode') != entry.get('mode') or raw.get('uid') != entry.get('uid')
                or raw.get('gid') != entry.get('gid') or not isinstance(raw_mtime, (int, float))
                or entry_mtime is None or int(raw_mtime) != int(entry_mtime)):
            raise ArchiveInvalid('backup manifest metadata mismatch: ' + safe_label(name))
        if kind == 'file':
            size = raw.get('size')
            digest = raw.get('sha256')
            if size != entry['size'] or not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
                raise ArchiveInvalid('backup manifest hash mismatch for: ' + safe_label(name))
            result[name] = {'type': 'file', 'size': size, 'sha256': digest}
        elif kind == 'symlink':
            target = raw.get('target')
            if not isinstance(target, str) or target != entry['linkname']:
                raise ArchiveInvalid('backup manifest symlink mismatch: ' + safe_label(name))
            result[name] = {'type': 'symlink', 'target': target}
        else:
            result[name] = {'type': 'directory'}
    if len(result) != len(entries):
        raise ArchiveInvalid('backup manifest entry set mismatch')
    return result


def build_manifest(label, entries, skipped, created_at=None):
    payload = {
        'schema': MANIFEST_SCHEMA,
        'version': MANIFEST_VERSION,
        'tool': 'fusionbox',
        'label': label,
        'created_at': created_at or time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'entries': [],
        'counts': {
            'entries': len(entries),
            'files': sum(1 for entry in entries if entry['kind'] == 'file'),
            'directories': sum(1 for entry in entries if entry['kind'] == 'directory'),
            'symlinks': sum(1 for entry in entries if entry['kind'] == 'symlink'),
            'bytes': sum(entry.get('size', 0) for entry in entries if entry['kind'] == 'file'),
        },
        'skipped': {
            'total': sum(skipped.values()),
            'special': skipped.get('special', 0),
            'links': skipped.get('links', 0),
            'names': skipped.get('names', 0),
        },
    }
    for entry in entries:
        item = {'name': entry['name'], 'type': entry['kind'],
                'mode': entry.get('mode', 0), 'uid': entry.get('uid', 0),
                'gid': entry.get('gid', 0), 'mtime': int(entry.get('mtime') or 0)}
        if entry['kind'] == 'file':
            digest = entry.get('sha256')
            if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
                raise ValueError('missing file hash for backup manifest: ' + entry['name'])
            item['size'] = entry['size']
            item['sha256'] = digest
        elif entry['kind'] == 'symlink':
            item['target'] = entry['linkname']
        payload['entries'].append(item)
    return payload


def verify_tar_gzip(path, max_bytes=DEFAULT_MAX_BYTES, max_members=DEFAULT_MAX_MEMBERS):
    info = empty_archive_info()
    state = {'manifest_present': False}

    def callback(archive, members):
        inspected = inspect_archive_members(members, max_bytes=max_bytes, max_members=max_members)
        apply_inspection(info, inspected)
        manifest_map = None
        manifest_member = inspected.get('manifest_member')
        if manifest_member is not None:
            state['manifest_present'] = True
            payload = read_manifest(archive, manifest_member)
            manifest_map = validate_manifest(payload, inspected['entries'])
            info['manifest'] = {'present': True, 'version': MANIFEST_VERSION, 'valid': True,
                                'entries': len(manifest_map), 'hashes_verified': False}
        else:
            info['manifest'] = manifest_default()
        if info['unsafe_total'] == 0:
            for entry in inspected['entries']:
                if entry['kind'] != 'file':
                    continue
                stream = archive.extractfile(entry['member'])
                if stream is None:
                    raise ArchiveInvalid('cannot read archive member: ' + entry['name'])
                try:
                    if manifest_map is not None:
                        digest = consume_member(stream, entry['size'], entry['name'], hash_data=True)
                        if digest != manifest_map[entry['name']]['sha256']:
                            raise ArchiveInvalid('backup manifest hash mismatch: ' + entry['name'])
                    else:
                        consume_member(stream, entry['size'], entry['name'])
                finally:
                    stream.close()
            if manifest_map is not None:
                info['manifest']['hashes_verified'] = True
        return info

    try:
        read_tar_gzip(path, callback, max_bytes=max_bytes, max_members=max_members)
    except ArchiveInvalid as error:
        info = empty_archive_info()
        info['valid'] = False
        info['error'] = clean_error_text(error)
        if state['manifest_present']:
            info['manifest'] = {'present': True, 'version': MANIFEST_VERSION, 'valid': False,
                                'entries': 0, 'hashes_verified': False, 'error': info['error']}
    return info


def archive_path(root, name):
    parts = name.split('/')
    if not parts or '\\' in name or any(part in ('', '.', '..') or has_bad_name_chars(part) for part in parts):
        raise ExtractFailure('unsafe archive member path: ' + name)
    candidate = Path(root).joinpath(*parts)
    if candidate == Path(root) or Path(root) not in candidate.parents:
        raise ExtractFailure('unsafe archive member path: ' + name)
    return candidate


def apply_metadata(path, entry, preserve_owner, symlink):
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
        raise ExtractFailure('failed to apply metadata for %s: %s' % (
            entry['name'], clean_error_text(error))) from None


def fsync_dir(path):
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


def copy_member(stream, output, expected, name, expected_hash=None):
    digest = hashlib.sha256() if expected_hash is not None else None
    remaining = expected
    while remaining > 0:
        chunk = stream.read(min(1024 * 1024, remaining))
        if not chunk:
            raise ArchiveInvalid('truncated archive member: ' + name)
        output.write(chunk)
        if digest is not None:
            digest.update(chunk)
        remaining -= len(chunk)
    output.flush()
    try:
        os.fsync(output.fileno())
    except OSError:
        pass
    if digest is not None:
        actual = digest.hexdigest()
        if actual != expected_hash:
            raise ArchiveInvalid('backup manifest hash mismatch: ' + name)
        return actual
    return None


def extract_members(archive, entries, staging, preserve_owner, manifest_map=None):
    directories = [entry for entry in entries if entry['kind'] == 'directory']
    files = [entry for entry in entries if entry['kind'] == 'file']
    symlinks = [entry for entry in entries if entry['kind'] == 'symlink']
    current = '<archive>'
    previous_umask = os.umask(0o077)
    try:
        for entry in directories:
            current = entry['name']
            archive_path(staging, entry['name']).mkdir(mode=0o700, parents=True, exist_ok=True)
        for entry in files:
            current = entry['name']
            path = archive_path(staging, entry['name'])
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            stream = archive.extractfile(entry['member'])
            if stream is None:
                raise ArchiveInvalid('cannot read archive member: ' + entry['name'])
            expected_hash = None
            if manifest_map is not None:
                expected_hash = manifest_map[entry['name']]['sha256']
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0)
            descriptor = os.open(path, flags, 0o600)
            try:
                with os.fdopen(descriptor, 'wb') as output:
                    copy_member(stream, output, entry['size'], entry['name'], expected_hash)
            finally:
                stream.close()
            apply_metadata(path, entry, preserve_owner, False)
        for entry in symlinks:
            current = entry['name']
            path = archive_path(staging, entry['name'])
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.symlink(entry['linkname'], path)
            apply_metadata(path, entry, preserve_owner, True)
        for entry in sorted(directories, key=lambda item: item['name'].count('/'), reverse=True):
            current = entry['name']
            apply_metadata(archive_path(staging, entry['name']), entry, preserve_owner, False)
        fsync_dir(staging)
    except (ArchiveInvalid, ExtractFailure):
        raise
    except (OSError, OverflowError, ValueError) as error:
        raise ExtractFailure('failed to restore %s: %s' % (current, clean_error_text(error))) from None
    finally:
        os.umask(previous_umask)


def extract_tar_gzip(path, staging, preserve_owner, max_bytes=DEFAULT_MAX_BYTES,
                     max_members=DEFAULT_MAX_MEMBERS, before_extract=None):
    info = empty_archive_info()

    def callback(archive, members):
        inspected = inspect_archive_members(members, max_bytes=max_bytes, max_members=max_members)
        apply_inspection(info, inspected)
        manifest_map = None
        manifest_member = inspected.get('manifest_member')
        if manifest_member is not None:
            payload = read_manifest(archive, manifest_member)
            manifest_map = validate_manifest(payload, inspected['entries'])
            info['manifest'] = {'present': True, 'version': MANIFEST_VERSION, 'valid': True,
                                'entries': len(manifest_map), 'hashes_verified': False}
        else:
            info['manifest'] = manifest_default()
        if info['unsafe_total'] == 0:
            if before_extract is not None:
                before_extract(info)
            extract_members(archive, inspected['entries'], staging, preserve_owner, manifest_map)
            if manifest_map is not None:
                info['manifest']['hashes_verified'] = True
        return info

    read_tar_gzip(path, callback, max_bytes=max_bytes, max_members=max_members)
    return info
