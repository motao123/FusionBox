#!/usr/bin/env python3
"""Aggregate `doctor --json` across registered cluster nodes (read-only)."""
import argparse
import json
import os
from pathlib import Path
import signal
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


def _run_session(argv, timeout):
    """Run cluster_session in its own process group; kill the whole group on timeout."""
    if os.name != 'nt':
        proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, start_new_session=True)
    else:
        proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        if os.name != 'nt':
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except OSError:
                pass
        else:
            proc.kill()
        try:
            proc.communicate(timeout=5)
        except Exception:  # noqa: BLE001
            pass
        return None, '', 'timeout'
    return proc.returncode, out or '', err or ''


def parse_result(node, target, returncode, stdout):
    """Turn one remote `doctor --json` invocation into a node result.

    `fusionbox doctor --json` exits 1 when checks FAIL, so JSON must be parsed
    regardless of returncode; rc!=0 without valid JSON is reported unreachable.
    """
    data = _parse_doctor(stdout)
    summary = data.get('summary') if isinstance(data, dict) else None
    if not isinstance(summary, dict) or not all(isinstance(summary.get(k), int) for k in ('ok', 'warn', 'fail')):
        return {'node': node['id'], 'target': target, 'status': 'unreachable',
                'error': 'ssh-failed' if returncode else 'invalid-json'}
    status = 'fail' if summary['fail'] else ('warn' if summary['warn'] else 'ok')
    return {'node': node['id'], 'target': target, 'status': status,
            'ok': summary['ok'], 'warn': summary['warn'], 'fail': summary['fail'],
            'version': data.get('version')}


def probe(directory, node, identity=None, timeout=25):
    """Run `fusionbox doctor --json` remotely via cluster_session; never raises."""
    script = Path(__file__).with_name('cluster_session.py')
    argv = [sys.executable, str(script), '--directory', str(directory), 'exec', node['id']]
    if identity:
        argv += ['--identity', str(identity)]
    argv += ['--', 'fusionbox', 'doctor', '--json']
    target = '%s@%s:%s' % (node.get('user', ''), node.get('host', ''), node.get('port', ''))
    try:
        returncode, out, _err = _run_session(argv, timeout)
    except OSError:
        return {'node': node['id'], 'target': target, 'status': 'unreachable', 'error': 'exec-failed'}
    if returncode is None:
        return {'node': node['id'], 'target': target, 'status': 'unreachable', 'error': 'timeout'}
    return parse_result(node, target, returncode, out)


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
