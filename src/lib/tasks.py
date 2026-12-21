#!/usr/bin/env python3
"""Read-only overview of FusionBox scheduled tasks: install state, schedule, last result and log tails."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import time

USAGE = 'Usage: fusionbox system tasks [--json] [--lines N]'
MAX_LINES = 200
FAIL_RE = re.compile(r'(failed|failure|fatal|error|失败|异常|无法|denied|refused|not executable)', re.I)
TASKS = (
    {'id': 'health-check', 'name': 'Health check (doctor)',
     'script': 'usr/local/bin/fusionbox-health-check', 'cron': 'etc/cron.d/fusionbox-health',
     'log': 'var/log/fusionbox-health.log', 'state': 'var/lib/fusionbox/health-check.state'},
    {'id': 'resource-alerts', 'name': 'Resource alerts (CPU/mem/disk)',
     'script': 'usr/local/bin/fusionbox-notify-check', 'cron': 'etc/cron.d/fusionbox-notify',
     'log': 'var/log/fusionbox-notify.log', 'state': 'var/lib/fusionbox/notify.state'},
    {'id': 'traffic-guard', 'name': 'Traffic guard',
     'script': 'usr/local/bin/fusionbox-traffic-guard', 'cron': 'etc/cron.d/fusionbox-traffic-guard',
     'log': 'var/log/fusionbox-traffic-guard.log', 'state': 'var/lib/fusionbox/traffic-guard.state'},
    {'id': 'cloud-backup', 'name': 'Cloud backup schedule',
     'script': 'usr/local/bin/fusionbox-cloud-backup', 'cron': 'etc/cron.d/fusionbox-cloud-backup',
     'log': 'var/log/fusionbox-cloud-backup.log', 'state': 'var/lib/fusionbox/cloud-backup-schedule.json'},
    {'id': 'proxy-quota', 'name': 'Proxy quota enforcement',
     'script': 'usr/local/bin/fusionbox-proxy-quota', 'cron': 'etc/cron.d/fusionbox-proxy-quota',
     'log': 'var/log/fusionbox-proxy-quota.log'},
    {'id': 'docker-autoupdate', 'name': 'Docker image auto-update',
     'script': 'usr/local/bin/fusionbox-docker-autoupdate', 'cron': 'etc/cron.d/fusionbox-docker-autoupdate',
     'log': 'var/log/fusionbox-docker-autoupdate.log', 'state': 'var/lib/fusionbox/docker-autoupdate-schedule.json',
     'last': 'var/lib/fusionbox/docker-autoupdate/last.json'},
    {'id': 'ddns', 'name': 'Cloudflare DDNS',
     'script': 'usr/local/bin/fusionbox-ddns-run', 'cron': 'etc/cron.d/fusionbox-ddns',
     'log': 'var/log/fusionbox-ddns.log', 'state': 'var/lib/fusionbox/ddns-state.json'},
    {'id': 'cf-guard', 'name': 'Cloudflare WAF guard',
     'script': 'usr/local/bin/fusionbox-cf-guard', 'cron': 'etc/cron.d/fusionbox-cf-guard',
     'log': None, 'state': 'var/lib/fusionbox/cf-guard.state'},
    {'id': 'self-update', 'name': 'FusionBox self-update',
     'script': None, 'cron': 'etc/cron.d/fusionbox-update', 'log': None},
    {'id': 'rsync', 'name': 'Local rsync backup',
     'script': None, 'cron': 'etc/cron.d/fusionbox-rsync', 'log': None},
)
KNOWN_CRON_NAMES = {
    'fusionbox-health', 'fusionbox-notify', 'fusionbox-traffic-guard', 'fusionbox-cloud-backup',
    'fusionbox-proxy-quota', 'fusionbox-docker-autoupdate', 'fusionbox-ddns', 'fusionbox-cf-guard',
    'fusionbox-update', 'fusionbox-rsync',
}


def _root():
    return Path(os.environ.get('FUSION_TASKS_ROOT', '/'))


def _resolve(root, rel):
    return root / rel if rel else None


def _parse_cron(path):
    try:
        lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
    except OSError:
        return None, None
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith('#') or re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', line):
            continue
        parts = line.split()
        if parts[0].startswith('@') and len(parts) >= 2:
            return parts[0], ' '.join(parts[1:])
        if len(parts) >= 6:
            return ' '.join(parts[:5]), ' '.join(parts[5:])
    return None, None


def _log_from_command(command):
    if not command:
        return None
    match = re.search(r'>>\s*([^\s;&|]+)', command)
    if not match:
        return None
    target = match.group(1)
    if not target.startswith('/') or target == '/dev/null':
        return None
    return target


def _tail(path, lines):
    if path is None or lines <= 0:
        return []
    try:
        content = Path(path).read_text(encoding='utf-8', errors='replace')
    except OSError:
        return []
    rows = [row.rstrip('\r') for row in content.splitlines() if row.strip()]
    return rows[-lines:]


def _last_line(path):
    tail = _tail(path, 1)
    return tail[0] if tail else ''


def _mtime_iso(path):
    try:
        stamp = Path(path).stat().st_mtime
    except OSError:
        return None
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(stamp))


def _classify(line):
    if not line:
        return 'unknown'
    return 'failed' if FAIL_RE.search(line) else 'ok'


def _clip(text, limit=240):
    text = str(text or '').replace('\r', ' ').strip()
    return text if len(text) <= limit else text[:limit - 3] + '...'


def _json_line(path, lines):
    for line in reversed(_tail(path, lines)):
        line = line.strip()
        if not line.startswith('{'):
            continue
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return None


def _docker_state(last_path, log_path):
    settings = None
    generated = None
    if last_path is not None and last_path.is_file():
        try:
            settings = json.loads(last_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            settings = None
        if isinstance(settings, dict):
            generated = settings.get('generated_at')
    if not isinstance(settings, dict) or not isinstance(settings.get('summary'), dict):
        parsed = _json_line(log_path, 5) if log_path else None
        if parsed and isinstance(parsed.get('summary'), dict):
            settings = parsed
            generated = parsed.get('generated_at')
    if isinstance(settings, dict) and isinstance(settings.get('summary'), dict):
        summary = settings['summary']
        failed = int(summary.get('failed', 0) or 0)
        rolled = int(summary.get('rolled_back', 0) or 0)
        detail = 'updated=%s rolled_back=%s failed=%s skipped=%s' % (
            summary.get('updated', 0), rolled, failed, summary.get('skipped', 0))
        return ('failed' if failed or rolled else 'ok'), detail, generated
    line = _last_line(log_path)
    return _classify(line), _clip(line), None


def _health_state(log_path):
    line = _last_line(log_path)
    if not line:
        return 'unknown', '', None
    match = re.search(r'fail=(\d+)', line)
    if match:
        failed = int(match.group(1))
        return ('failed' if failed > 0 else 'ok'), _clip(line), None
    if '无法解析' in line or 'could not parse' in line.lower():
        return 'failed', _clip(line), None
    return _classify(line), _clip(line), None


def _ddns_state(state_path, log_path):
    state = None
    if state_path is not None and state_path.is_file():
        try:
            state = json.loads(state_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            state = None
    line = _last_line(log_path)
    if line and not line.lstrip().startswith('{') and _classify(line) == 'failed':
        return 'failed', _clip(line), _mtime_iso(log_path)
    if isinstance(state, dict) and state.get('status'):
        status_value = str(state.get('status'))
        if status_value in ('failed', 'error'):
            detail = 'failed: ' + (state.get('error') or 'unknown error')
            return 'failed', _clip(detail), state.get('time')
        detail = '%s %s %s' % (status_value, state.get('record') or '', state.get('ip') or '')
        return 'ok', _clip(detail), state.get('time')
    return _classify(line), _clip(line), None


def _cloud_backup_state(log_path):
    tail = _tail(log_path, 200)
    last_rc_index = None
    last_rc_line = ''
    last_rc = None
    for idx, line in enumerate(tail):
        match = re.search(r'run finished rc=(\d+)', line)
        if match:
            last_rc_index = idx
            last_rc_line = line
            last_rc = int(match.group(1))
    if last_rc_index is not None:
        newer = tail[last_rc_index + 1:]
        if newer:
            last_line = newer[-1]
            status = _classify(last_line)
            return ('failed' if status == 'failed' else 'unknown'), _clip(last_line), None
        if last_rc != 0:
            failure = ''
            for earlier in reversed(tail[:last_rc_index]):
                if re.search(r'(backup failed|include backup failed|prune failed|not executable)', earlier):
                    failure = earlier
                    break
            return 'failed', _clip(failure or last_rc_line), None
        for earlier in reversed(tail[:last_rc_index]):
            if re.search(r'(backup ok|include backup ok|no registered compose projects)', earlier):
                return 'ok', _clip(earlier), None
        return 'ok', _clip(last_rc_line), None
    for line in reversed(tail):
        if re.search(r'(backup ok|backup failed|include backup ok|include backup failed|prune failed|'
                     r'no registered compose projects)', line):
            return _classify(line), _clip(line), None
    line = tail[-1] if tail else ''
    return _classify(line), _clip(line), None


def _proxy_quota_state(log_path):
    line = _last_line(log_path)
    if not line:
        return 'unknown', '', None
    parsed = None
    if line.lstrip().startswith('{'):
        try:
            candidate = json.loads(line)
            parsed = candidate if isinstance(candidate, dict) else None
        except ValueError:
            parsed = None
    if isinstance(parsed, dict) and parsed.get('subaction') == 'enforce':
        disabled = parsed.get('disabled') if isinstance(parsed.get('disabled'), list) else []
        detail = 'disabled=%d checked=%s' % (len(disabled), parsed.get('checked', 0))
        if disabled:
            detail += ' (' + ', '.join('%s/%s' % (item.get('node', '?'), item.get('user', '?'))
                                       for item in disabled[:3] if isinstance(item, dict)) + ')'
        return 'ok', _clip(detail), None
    return _classify(line), _clip(line), None


def _task_report(definition, root, lines):
    cron_path = _resolve(root, definition.get('cron'))
    script_path = _resolve(root, definition.get('script'))
    log_path = _resolve(root, definition.get('log'))
    state_path = _resolve(root, definition.get('state'))
    last_path = _resolve(root, definition.get('last'))
    cron_exists = bool(cron_path and cron_path.is_file())
    script_exists = bool(script_path and script_path.is_file())
    schedule, command = _parse_cron(cron_path) if cron_exists else (None, None)
    if log_path is None:
        extracted = _log_from_command(command)
        if extracted:
            log_path = Path(extracted)
    installed = bool(cron_exists and schedule)
    report = {
        'id': definition['id'], 'name': definition.get('name') or definition['id'],
        'installed': installed, 'cron_exists': cron_exists, 'script_exists': script_exists,
        'script': str(script_path) if script_path else None,
        'cron': str(cron_path) if cron_path else None,
        'schedule': schedule,
        'log': str(log_path) if log_path else None,
        'log_exists': bool(log_path and log_path.is_file()),
        'last_run': None, 'last_status': 'not-installed', 'detail': '', 'log_tail': [],
    }
    if not installed:
        return report
    task_id = definition['id']
    explicit_time = None
    if task_id == 'health-check':
        status, detail, explicit_time = _health_state(log_path)
    elif task_id == 'cloud-backup':
        status, detail, explicit_time = _cloud_backup_state(log_path)
    elif task_id == 'docker-autoupdate':
        status, detail, explicit_time = _docker_state(last_path, log_path)
    elif task_id == 'ddns':
        status, detail, explicit_time = _ddns_state(state_path, log_path)
    elif task_id == 'proxy-quota':
        status, detail, explicit_time = _proxy_quota_state(log_path)
    else:
        line = _last_line(log_path)
        if task_id == 'cf-guard' and not line and state_path is not None:
            line = _last_line(state_path)
        status, detail = _classify(line), _clip(line)
    if explicit_time:
        report['last_run'] = str(explicit_time)
    else:
        candidates = [p for p in (log_path, state_path, last_path) if p and p.is_file()]
        if candidates:
            newest = max(candidates, key=lambda item: item.stat().st_mtime)
            report['last_run'] = _mtime_iso(newest)
    report['last_status'] = status
    report['detail'] = detail
    report['log_tail'] = _tail(log_path, lines) if log_path else []
    return report


def _extra_tasks(root, known_crons, lines):
    extras = []
    cron_dir = root / 'etc/cron.d'
    if not cron_dir.is_dir():
        return extras
    for path in sorted(cron_dir.glob('fusionbox-*')):
        name = path.name
        if name in known_crons:
            continue
        if not path.is_file():
            continue
        suffix = name[len('fusionbox-'):]
        schedule, command = _parse_cron(path)
        if not schedule:
            continue
        log_path = None
        extracted = _log_from_command(command)
        if extracted:
            log_path = Path(extracted)
        line = _last_line(log_path)
        extras.append({
            'id': 'extra:' + suffix, 'name': 'Backup job ' + suffix if name.startswith('fusionbox-backup-')
            else 'Cron task ' + suffix,
            'installed': True, 'cron_exists': True, 'script_exists': False,
            'script': None, 'cron': str(path), 'schedule': schedule,
            'log': str(log_path) if log_path else None,
            'log_exists': bool(log_path and log_path.is_file()),
            'last_run': _mtime_iso(log_path) if log_path and log_path.is_file() else None,
            'last_status': _classify(line), 'detail': _clip(line),
            'log_tail': _tail(log_path, lines) if log_path else [],
        })
    return extras


def collect(lines=5):
    root = _root()
    known_crons = {os.path.basename(item['cron']) for item in TASKS if item.get('cron')}
    tasks = [_task_report(item, root, lines) for item in TASKS]
    tasks.extend(_extra_tasks(root, known_crons, lines))
    summary = {'total': len(tasks), 'installed': 0, 'ok': 0, 'failed': 0, 'unknown': 0, 'not_installed': 0}
    for task in tasks:
        if not task['installed']:
            summary['not_installed'] += 1
            continue
        summary['installed'] += 1
        status = task['last_status']
        summary[status if status in ('ok', 'failed', 'unknown') else 'unknown'] += 1
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'tasks', 'root': str(root),
            'lines': lines, 'tasks': tasks, 'summary': summary}


def _print_text(report):
    tasks = report['tasks']
    rows = []
    for task in tasks:
        rows.append((task['id'], task['last_status'], task['schedule'] or '-',
                     task['last_run'] or '-', task['detail'] or ''))
    widths = [max([len('ID')] + [len(row[0]) for row in rows]),
              max([len('STATUS')] + [len(row[1]) for row in rows]),
              max([len('SCHEDULE')] + [len(row[2]) for row in rows]),
              max([len('LAST RUN')] + [len(row[3]) for row in rows])]
    print('%-*s  %-*s  %-*s  %-*s  %s' % (widths[0], 'ID', widths[1], 'STATUS', widths[2], 'SCHEDULE',
                                          widths[3], 'LAST RUN', 'DETAIL'))
    for row in rows:
        print('%-*s  %-*s  %-*s  %-*s  %s' % (widths[0], row[0], widths[1], row[1], widths[2], row[2],
                                              widths[3], row[3], row[4]))
    summary = report['summary']
    print('summary: total=%d installed=%d ok=%d failed=%d unknown=%d not_installed=%d' % (
        summary['total'], summary['installed'], summary['ok'], summary['failed'],
        summary['unknown'], summary['not_installed']))
    for task in tasks:
        if task['installed'] and task['log_tail']:
            print('')
            print('--- %s log tail (last %d) ---' % (task['id'], len(task['log_tail'])))
            for line in task['log_tail']:
                print(line)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='fusionbox system tasks')
    parser.add_argument('--json', action='store_true', help='Machine-readable JSON output')
    parser.add_argument('--lines', type=int, default=5, help='Log tail lines per task (0-200, default 5)')
    args = parser.parse_args(argv)
    if args.lines < 0 or args.lines > MAX_LINES:
        print('Invalid --lines value (0-%d)' % MAX_LINES, file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    report = collect(args.lines)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    else:
        _print_text(report)
    return 0


if __name__ == '__main__':
    sys.exit(main())
