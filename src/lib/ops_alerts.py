#!/usr/bin/env python3
"""Ops reminders: root disk usage trend (hourly state) + certificate expiry scan."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import time

STATE_DEFAULT = '/var/lib/fusionbox/ops-alerts.json'
MAX_AGE_DAYS = 14
SAMPLE_BUCKET = 3600
BASELINE_TOLERANCE = 7200
USAGE = ('Usage: fusionbox system alerts [--json] [--cert-days N] '
         '[--growth-24h POINTS] [--growth-7d POINTS]')


class AlertError(RuntimeError):
    pass


def _state_path():
    return Path(os.environ.get('FUSION_ALERTS_STATE', STATE_DEFAULT))


def _le_dir():
    return Path(os.environ.get('FUSION_ALERTS_LE_DIR', '/etc/letsencrypt'))


def _nginx_dir():
    return Path(os.environ.get('FUSION_ALERTS_NGINX_DIR', '/etc/nginx'))


def _atomic_write(path, text, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.fbtmp-', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(text)
        os.chmod(temp, mode)
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def _clean(value):
    return str(value).replace('"', "'").replace('\\', '/').replace('\r', ' ').replace('\n', ' ')


def disk_snapshot():
    if hasattr(os, 'statvfs'):
        st = os.statvfs('/')
        block = st.f_frsize or st.f_bsize
        total = st.f_blocks * block
        used = (st.f_blocks - st.f_bfree) * block
        avail = st.f_bavail * block
    else:
        usage = shutil.disk_usage('/')
        total, used, avail = usage.total, usage.used, usage.free
    denom = used + avail
    percent = round(used * 100.0 / denom, 1) if denom > 0 else 0.0
    return {'mount': '/', 'total_bytes': total, 'used_bytes': used, 'avail_bytes': avail,
            'used_percent': percent}


def _load_state(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    samples = data.get('samples') if isinstance(data, dict) else None
    if not isinstance(samples, list):
        return []
    clean = []
    for item in samples:
        if not isinstance(item, dict):
            continue
        ts = item.get('ts')
        pct = item.get('used_percent')
        avail = item.get('avail_bytes')
        if isinstance(ts, (int, float)) and isinstance(pct, (int, float)) and isinstance(avail, (int, float)):
            clean.append({'ts': int(ts), 'used_percent': float(pct), 'avail_bytes': int(avail)})
    clean.sort(key=lambda item: item['ts'])
    return clean


def _save_state(path, samples):
    _atomic_write(path, json.dumps({'schema_version': 1, 'samples': samples}, sort_keys=True) + '\n', 0o600)


def _delta_since(samples, now, seconds, current_percent):
    target = now - seconds
    candidates = [item for item in samples
                  if target - BASELINE_TOLERANCE <= item['ts'] <= target]
    if not candidates:
        return None
    reference = max(candidates, key=lambda item: item['ts'])
    return round(current_percent - reference['used_percent'], 1)


def _record_sample(samples, now, snapshot):
    horizon = now - MAX_AGE_DAYS * 86400
    window = [item for item in samples if item['ts'] >= horizon]
    bucket = int(now // SAMPLE_BUCKET * SAMPLE_BUCKET)
    current = {'ts': bucket, 'used_percent': snapshot['used_percent'],
               'avail_bytes': snapshot['avail_bytes']}
    if window and window[-1]['ts'] // SAMPLE_BUCKET == bucket // SAMPLE_BUCKET:
        window[-1] = current
    elif window and window[-1]['ts'] >= bucket:
        pass
    else:
        window.append(current)
    cap = MAX_AGE_DAYS * 24 + 24
    if len(window) > cap:
        window = window[-cap:]
    return window


def parse_not_after(value, now=None):
    now = time.time() if now is None else now
    try:
        end = ssl.cert_time_to_seconds(' '.join(str(value).split()))
    except (ValueError, TypeError):
        return None
    return int(math.floor((end - now) / 86400.0))


def cert_days(path, now=None):
    try:
        proc = subprocess.run(['openssl', 'x509', '-enddate', '-noout', '-in', str(path)],
                              capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    line = ''
    for row in proc.stdout.splitlines():
        if row.startswith('notAfter='):
            line = row.split('=', 1)[1]
            break
    if not line:
        return None
    return parse_not_after(line, now)


def discover_certs(le_dir=None, nginx_dir=None):
    le_root = Path(le_dir) if le_dir is not None else _le_dir()
    nginx_root = Path(nginx_dir) if nginx_dir is not None else _nginx_dir()
    seen = set()
    certs = []

    def add(path, label=None):
        raw = str(path).strip().strip('"').strip("'")
        if not raw or '$' in raw:
            return
        candidate = Path(raw)
        if not candidate.is_absolute():
            return
        try:
            real = str(candidate.resolve())
        except OSError:
            real = str(candidate)
        if real in seen or not candidate.is_file():
            return
        seen.add(real)
        name = label
        if not name:
            name = candidate.parent.name if candidate.parent.name not in ('live', '') else candidate.stem
        certs.append({'name': name, 'path': str(candidate)})

    live = le_root / 'live'
    if live.is_dir():
        for cert in sorted(live.glob('*/fullchain.pem')):
            add(cert, cert.parent.name)
    if nginx_root.is_dir():
        for conf in sorted(nginx_root.rglob('*.conf')):
            try:
                text = conf.read_text(encoding='utf-8', errors='replace')
            except OSError:
                continue
            for line in text.splitlines():
                match = re.match(r'^\s*ssl_certificate\s+(.+?);\s*$', line)
                if not match:
                    continue
                value = match.group(1).strip().strip('"').strip("'")
                if value.startswith('/'):
                    add(value)
    return certs


def run_check(now=None, cert_days_limit=15, growth_24h=5.0, growth_7d=10.0,
              state_path=None, le_dir=None, nginx_dir=None):
    now = time.time() if now is None else now
    state_path = Path(state_path) if state_path is not None else _state_path()
    snapshot = disk_snapshot()
    samples = _load_state(state_path)
    delta_24h = _delta_since(samples, now, 86400, snapshot['used_percent'])
    delta_7d = _delta_since(samples, now, 7 * 86400, snapshot['used_percent'])
    try:
        _save_state(state_path, _record_sample(samples, now, snapshot))
    except OSError:
        pass
    alerts = []
    if (delta_24h is not None and delta_24h >= growth_24h) or \
            (delta_7d is not None and delta_7d >= growth_7d):
        parts = ['root disk used %.1f%%' % snapshot['used_percent']]
        if delta_24h is not None:
            parts.append('%+.1f pts/24h' % delta_24h)
        if delta_7d is not None:
            parts.append('%+.1f pts/7d' % delta_7d)
        alerts.append({'type': 'disk_trend', 'level': 'warn', 'message': ', '.join(parts)})
    certificates = []
    for item in discover_certs(le_dir, nginx_dir):
        days = cert_days(item['path'], now)
        certificates.append({'name': item['name'], 'path': item['path'], 'days': days})
        if days is None:
            continue
        if days <= cert_days_limit:
            if days < 0:
                message = 'certificate %s expired %d day(s) ago (%s)' % (
                    _clean(item['name']), -days, _clean(item['path']))
                level = 'fail'
            else:
                message = 'certificate %s expires in %d day(s) (%s)' % (
                    _clean(item['name']), days, _clean(item['path']))
                level = 'warn'
            alerts.append({'type': 'cert_expiry', 'level': level, 'message': message})
    summary = _clean('; '.join(item['message'] for item in alerts))
    return {'schema_version': 1, 'tool': 'fusionbox', 'generated_at': int(now),
            'disk': {'mount': snapshot['mount'], 'total_bytes': snapshot['total_bytes'],
                     'used_bytes': snapshot['used_bytes'], 'avail_bytes': snapshot['avail_bytes'],
                     'used_percent': snapshot['used_percent'],
                     'delta_24h': delta_24h, 'delta_7d': delta_7d},
            'certificates': certificates, 'alerts': alerts,
            'alert_count': len(alerts), 'summary': summary}


def _usage_error(message):
    print('Error: ' + message, file=sys.stderr)
    print(USAGE, file=sys.stderr)
    return 2


def main(argv=None):
    parser = argparse.ArgumentParser(prog='fusionbox system alerts')
    parser.add_argument('--json', action='store_true', help='Machine-readable JSON output')
    parser.add_argument('--cert-days', type=int, default=15, help='Warn when a certificate has at most N days left (default 15)')
    parser.add_argument('--growth-24h', type=float, default=5.0, help='Warn when root disk usage grew by N points in 24h (default 5)')
    parser.add_argument('--growth-7d', type=float, default=10.0, help='Warn when root disk usage grew by N points in 7d (default 10)')
    args = parser.parse_args(argv)
    if args.cert_days < 0 or args.cert_days > 3650:
        return _usage_error('--cert-days must be between 0 and 3650')
    if args.growth_24h < 0 or args.growth_24h > 100 or args.growth_7d < 0 or args.growth_7d > 100:
        return _usage_error('growth thresholds must be between 0 and 100')
    try:
        report = run_check(cert_days_limit=args.cert_days, growth_24h=args.growth_24h,
                           growth_7d=args.growth_7d)
    except OSError as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
        return 0
    disk = report['disk']
    d24 = 'n/a' if disk['delta_24h'] is None else '%+.1f' % disk['delta_24h']
    d7 = 'n/a' if disk['delta_7d'] is None else '%+.1f' % disk['delta_7d']
    print('root disk: %.1f%% used (24h: %s pts, 7d: %s pts)' % (disk['used_percent'], d24, d7))
    if not report['certificates']:
        print('certificates: none found')
    else:
        for item in report['certificates']:
            days = 'unreadable' if item['days'] is None else '%d day(s)' % item['days']
            print('certificate %s: %s (%s)' % (item['name'], days, item['path']))
    for alert in report['alerts']:
        print('ALERT  ' + alert['message'])
    print('summary: alerts=%d' % report['alert_count'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
