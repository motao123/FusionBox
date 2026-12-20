#!/usr/bin/env python3
"""Read-only Docker image update check (local repo digest vs registry via buildx imagetools)."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys

NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,254}$')
USAGE = 'Usage: fusionbox panels docker update-check [CONTAINER ...] [--json] [--timeout SECONDS]'


class CheckError(RuntimeError):
    pass


class UsageError(ValueError):
    pass


def _docker(args, timeout=60):
    binary = shutil.which('docker')
    if not binary:
        raise CheckError('Docker unavailable: CLI not installed')
    try:
        return subprocess.run([binary, *args], capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None


def _normalize_repo(repo):
    repo = repo.lower()
    for prefix in ('docker.io/', 'index.docker.io/'):
        if repo.startswith(prefix):
            repo = repo[len(prefix):]
            break
    if repo.startswith('library/'):
        repo = repo[len('library/'):]
    return repo


def _split_repo(ref):
    last_slash = ref.rfind('/')
    last_colon = ref.rfind(':')
    if last_colon > last_slash:
        return ref[:last_colon]
    return ref


def _resolve_targets(targets):
    if not targets:
        proc = _docker(['ps', '-q'], timeout=60)
        if proc is None or proc.returncode != 0:
            raise CheckError('Docker query failed: check daemon connectivity and permissions')
        return [line.strip() for line in proc.stdout.decode('utf-8', 'replace').splitlines() if line.strip()]
    ids = []
    for name in targets:
        if not NAME_RE.fullmatch(name) or name.startswith('-'):
            raise UsageError('Invalid container name: ' + str(name))
        proc = _docker(['container', 'inspect', '--format', '{{.Id}}', '--', name], timeout=30)
        if proc is None:
            raise CheckError('Container lookup timed out: ' + name)
        if proc.returncode != 0:
            raise CheckError('Container not found or not accessible: ' + name)
        identifier = proc.stdout.decode('utf-8', 'replace').strip()
        if not identifier:
            raise CheckError('Container not found or not accessible: ' + name)
        ids.append(identifier)
    return ids


def _container_meta(ids):
    proc = _docker(['inspect', *ids], timeout=60)
    if proc is None:
        raise CheckError('Docker inspect timed out')
    if proc.returncode != 0:
        raise CheckError('Docker inspect failed: check daemon connectivity and permissions')
    try:
        data = json.loads(proc.stdout.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        raise CheckError('Docker inspect returned invalid JSON')
    if not isinstance(data, list):
        raise CheckError('Docker inspect returned unexpected output')
    return [item for item in data if isinstance(item, dict)]


def _local_repo_digests(image_id):
    if not image_id:
        return []
    proc = _docker(['image', 'inspect', '--format', '{{json .RepoDigests}}', '--', image_id], timeout=30)
    if proc is None or proc.returncode != 0:
        return []
    try:
        data = json.loads(proc.stdout.decode('utf-8') or 'null')
    except (UnicodeDecodeError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [item for item in data if isinstance(item, str)]


def _digest_for_repo(repo_digests, repo_norm):
    for item in repo_digests:
        if '@' not in item:
            continue
        repo, digest = item.split('@', 1)
        if _normalize_repo(repo) == repo_norm and digest.startswith('sha256:'):
            return digest
    return None


def _buildx_available():
    proc = _docker(['buildx', 'version'], timeout=20)
    return proc is not None and proc.returncode == 0


def _remote_digest(ref, timeout):
    proc = _docker(['buildx', 'imagetools', 'inspect', '--raw', ref], timeout=timeout)
    if proc is None:
        return None, 'registry query timed out'
    if proc.returncode != 0:
        return None, 'registry query failed (offline, auth required or image unavailable)'
    if not proc.stdout:
        return None, 'registry returned empty manifest'
    return 'sha256:' + hashlib.sha256(proc.stdout).hexdigest(), None


def check(targets=(), timeout=30):
    ids = _resolve_targets(list(targets))
    summary = {'total': 0, 'current': 0, 'outdated': 0, 'pinned': 0, 'uncheckable': 0}
    if not ids:
        return {'schema_version': 1, 'tool': 'fusionbox', 'results': [], 'summary': summary}
    metas = _container_meta(ids)
    buildx_ok = None
    cache = {}
    results = []
    for meta in metas:
        name = str(meta.get('Name') or '').lstrip('/') or '?'
        image = str((meta.get('Config') or {}).get('Image') or '')
        image_id = str(meta.get('Image') or '')
        entry = {'container': name, 'image': image, 'status': 'uncheckable',
                 'local_digest': None, 'remote_digest': None, 'reason': None}
        if '@' in image:
            _, pinned = image.split('@', 1)
            entry['status'] = 'pinned'
            entry['local_digest'] = pinned if pinned.startswith('sha256:') else None
            entry['reason'] = 'image reference pinned by digest'
        else:
            repo_norm = _normalize_repo(_split_repo(image))
            local = _digest_for_repo(_local_repo_digests(image_id), repo_norm)
            if not local:
                entry['reason'] = 'no local repository digest (locally built or loaded image)'
            else:
                entry['local_digest'] = local
                if buildx_ok is None:
                    buildx_ok = _buildx_available()
                if not buildx_ok:
                    entry['reason'] = 'docker buildx not available'
                else:
                    if image not in cache:
                        cache[image] = _remote_digest(image, timeout)
                    remote, error = cache[image]
                    if error:
                        entry['reason'] = error
                    else:
                        entry['remote_digest'] = remote
                        if remote == local:
                            entry['status'] = 'current'
                            entry['reason'] = 'up to date'
                        else:
                            entry['status'] = 'outdated'
                            entry['reason'] = 'registry digest differs'
        results.append(entry)
    results.sort(key=lambda item: item['container'])
    for item in results:
        summary[item['status']] += 1
    summary['total'] = len(results)
    return {'schema_version': 1, 'tool': 'fusionbox', 'results': results, 'summary': summary}


def _detail(item):
    if item['status'] == 'current':
        return 'up to date'
    if item['status'] == 'outdated':
        return 'local %s -> remote %s' % ((item['local_digest'] or '?')[:19], (item['remote_digest'] or '?')[:19])
    if item['status'] == 'pinned':
        return 'digest-pinned'
    return item['reason'] or 'uncheckable'


def main(argv=None):
    parser = argparse.ArgumentParser(prog='fusionbox panels docker update-check')
    parser.add_argument('containers', nargs='*')
    parser.add_argument('--json', action='store_true', help='Machine-readable JSON output')
    parser.add_argument('--timeout', type=int, default=30, help='Registry query timeout in seconds (default: 30)')
    args = parser.parse_args(argv)
    if args.timeout < 1 or args.timeout > 600:
        print('Invalid --timeout value (1-600)', file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    try:
        report = check(args.containers, timeout=args.timeout)
    except UsageError as error:
        print('Error: ' + str(error), file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    except CheckError as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
        return 0
    results = report['results']
    if not results:
        print('No running containers found.')
        return 0
    widths = [max([len('CONTAINER')] + [len(item['container']) for item in results]),
              max([len('IMAGE')] + [len(item['image']) for item in results])]
    print('%-*s  %-*s  %-11s %s' % (widths[0], 'CONTAINER', widths[1], 'IMAGE', 'STATUS', 'DETAIL'))
    for item in results:
        print('%-*s  %-*s  %-11s %s' % (widths[0], item['container'], widths[1], item['image'],
                                         item['status'], _detail(item)))
    print('summary: total=%d current=%d outdated=%d pinned=%d uncheckable=%d' % (
        report['summary']['total'], report['summary']['current'], report['summary']['outdated'],
        report['summary']['pinned'], report['summary']['uncheckable']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
