#!/usr/bin/env python3
"""Aggregate `doctor --json` across registered cluster nodes (read-only)."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cluster_nodes  # noqa: E402


def node_list(directory):
    path = Path(directory) / 'nodes.conf'
    if not path.parent.is_dir():
        return []  # fresh install before any `cluster add`: treat as no nodes
    return cluster_nodes.legacy(path)


def _parse_doctor(text):
    for line in reversed((text or '').splitlines()):
        line = line.strip()
        if line.startswith('{'):
            try:
                data = json.loads(line)
            except ValueError:
                return None
            return data if isinstance(data, dict) else None
    return None


def probe(directory, node, identity=None, timeout=25):
    """Run `fusionbox doctor --json` remotely via cluster_session; never raises."""
    script = Path(__file__).with_name('cluster_session.py')
    argv = [sys.executable, str(script), '--directory', str(directory), 'exec', node['id']]
    if identity:
        argv += ['--identity', str(identity)]
    argv += ['--', 'fusionbox', 'doctor', '--json']
    target = '%s@%s:%s' % (node.get('user', ''), node.get('host', ''), node.get('port', ''))
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {'node': node['id'], 'target': target, 'status': 'unreachable', 'error': 'timeout'}
    except OSError:
        return {'node': node['id'], 'target': target, 'status': 'unreachable', 'error': 'exec-failed'}
    data = _parse_doctor(proc.stdout) if proc.returncode == 0 else None
    if data is None:
        return {'node': node['id'], 'target': target, 'status': 'unreachable',
                'error': 'ssh-failed' if proc.returncode else 'invalid-json'}
    summary = data.get('summary') if isinstance(data.get('summary'), dict) else {}
    status = 'fail' if summary.get('fail') else ('warn' if summary.get('warn') else 'ok')
    return {'node': node['id'], 'target': target, 'status': status,
            'ok': summary.get('ok', 0), 'warn': summary.get('warn', 0), 'fail': summary.get('fail', 0),
            'version': data.get('version')}


def summarize(results):
    summary = {'total': len(results), 'ok': 0, 'warn': 0, 'fail': 0, 'unreachable': 0}
    for item in results:
        key = item.get('status')
        if key in summary:
            summary[key] += 1
    if summary['fail'] or summary['unreachable']:
        overall = 'fail'
    elif summary['warn']:
        overall = 'warn'
    else:
        overall = 'ok'
    return {'schema_version': 1, 'tool': 'fusionbox', 'overall': overall,
            'summary': summary, 'nodes': results}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', default='/etc/fusionbox/cluster')
    parser.add_argument('--identity')
    parser.add_argument('--timeout', type=int, default=25)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    try:
        nodes = node_list(args.directory)
    except Exception as exc:  # noqa: BLE001
        print('cluster health failed: ' + str(exc), file=sys.stderr)
        return 1
    results = [probe(args.directory, node, args.identity, max(1, args.timeout)) for node in nodes]
    report = summarize(results)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    else:
        print('cluster health: %d node(s)' % report['summary']['total'])
        for item in results:
            extra = ''
            if item['status'] in ('ok', 'warn', 'fail'):
                extra = ' ok=%s warn=%s fail=%s' % (item.get('ok'), item.get('warn'), item.get('fail'))
            elif item.get('error'):
                extra = ' (%s)' % item['error']
            print('  %-16s %-24s %-11s%s' % (item['node'], item['target'], item['status'], extra))
        print('overall: %s (ok=%d warn=%d fail=%d unreachable=%d)' % (
            report['overall'], report['summary']['ok'], report['summary']['warn'],
            report['summary']['fail'], report['summary']['unreachable']))
    return 0 if report['overall'] in ('ok', 'warn') else 1


if __name__ == '__main__':
    sys.exit(main())
