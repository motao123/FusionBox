#!/usr/bin/env python3
"""Read-only security baseline audit (CIS-lite) with text/JSON output."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time


def _run(argv, timeout=10):
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except Exception:  # noqa: BLE001
        return None


def _sshd(snapshot):
    proc = _run(['sshd', '-T'])
    values = {}
    if proc is not None and proc.returncode == 0:
        for line in (proc.stdout or '').splitlines():
            parts = line.strip().split()
            if len(parts) >= 2:
                values[parts[0].lower()] = parts[1].lower()
    return {'root_login': values.get('permitrootlogin'),
            'password_auth': values.get('passwordauthentication')}


def _firewall():
    if shutil.which('ufw'):
        proc = _run(['ufw', 'status'])
        text = (proc.stdout or '') if proc is not None else ''
        if 'Status: active' in text:
            return 'active'
        if 'Status: inactive' in text:
            return 'inactive'
    if shutil.which('nft'):
        proc = _run(['nft', 'list', 'ruleset'])
        if proc is not None and proc.returncode == 0:
            rules = [l for l in (proc.stdout or '').splitlines() if l.strip() and not l.strip().startswith('#')]
            if len(rules) > 3:
                return 'active'
    if shutil.which('iptables'):
        proc = _run(['iptables', '-S'])
        if proc is not None and proc.returncode == 0:
            rules = [l for l in (proc.stdout or '').splitlines()
                     if l.strip() and not l.startswith('-P ') and not l.startswith('#')]
            if rules:
                return 'active'
            return 'inactive'
    return 'unknown'


def _fail2ban():
    if shutil.which('systemctl'):
        proc = _run(['systemctl', 'is-active', 'fail2ban'])
        if proc is not None and (proc.stdout or '').strip() == 'active':
            return True
    if shutil.which('fail2ban-client'):
        proc = _run(['fail2ban-client', 'status'])
        if proc is not None and proc.returncode == 0:
            return True
    return False


def _read_int(path):
    try:
        with open(path, 'r', encoding='utf-8') as stream:
            return int(stream.read().strip())
    except (OSError, ValueError):
        return None


def _mode_uid(path):
    try:
        info = os.lstat(path)
    except OSError:
        return {'mode': None, 'uid': None}
    return {'mode': stat.S_IMODE(info.st_mode), 'uid': info.st_uid}


def gather():
    """Collect a snapshot of local security-relevant facts (read-only)."""
    ssh = _sshd({})
    return {
        'ssh': ssh,
        'firewall': _firewall(),
        'fail2ban': _fail2ban(),
        'sysctl': {
            'randomize_va_space': _read_int('/proc/sys/kernel/randomize_va_space'),
            'tcp_syncookies': _read_int('/proc/sys/net/ipv4/tcp_syncookies'),
        },
        'perms': {
            'shadow': _mode_uid('/etc/shadow'),
            'passwd': _mode_uid('/etc/passwd'),
        },
    }


def evaluate(snapshot):
    """Turn a snapshot into a deterministic report (pure function for tests)."""
    snapshot = snapshot if isinstance(snapshot, dict) else {}
    ssh = snapshot.get('ssh') if isinstance(snapshot.get('ssh'), dict) else {}
    sysctl = snapshot.get('sysctl') if isinstance(snapshot.get('sysctl'), dict) else {}
    perms = snapshot.get('perms') if isinstance(snapshot.get('perms'), dict) else {}
    checks = []

    def add(check_id, status, detail):
        checks.append({'id': check_id, 'status': status, 'detail': detail})

    root_login = ssh.get('root_login')
    if root_login is None:
        add('ssh_root_login', 'warn', 'sshd -T unavailable; cannot verify PermitRootLogin')
    elif str(root_login).lower() == 'no':
        add('ssh_root_login', 'ok', 'PermitRootLogin=no')
    elif str(root_login).lower() == 'prohibit-password':
        add('ssh_root_login', 'warn', 'PermitRootLogin=prohibit-password (key-only root login; prefer no)')
    else:
        add('ssh_root_login', 'fail', 'PermitRootLogin=%s' % root_login)

    pw_auth = ssh.get('password_auth')
    if pw_auth is None:
        add('ssh_password_auth', 'warn', 'sshd -T unavailable; cannot verify PasswordAuthentication')
    elif str(pw_auth).lower() == 'no':
        add('ssh_password_auth', 'ok', 'PasswordAuthentication=no')
    else:
        add('ssh_password_auth', 'fail', 'PasswordAuthentication=%s' % pw_auth)

    firewall = snapshot.get('firewall')
    if firewall == 'active':
        add('firewall', 'ok', 'host firewall active')
    elif firewall == 'inactive':
        add('firewall', 'fail', 'host firewall inactive')
    else:
        add('firewall', 'warn', 'host firewall state unknown (no ufw/nft/iptables rules found)')

    if snapshot.get('fail2ban') is True:
        add('fail2ban', 'ok', 'fail2ban active')
    else:
        add('fail2ban', 'warn', 'fail2ban not active (optional hardening)')

    aslr = sysctl.get('randomize_va_space')
    if aslr == 2:
        add('sysctl_aslr', 'ok', 'kernel.randomize_va_space=2')
    elif aslr is None:
        add('sysctl_aslr', 'warn', 'kernel.randomize_va_space unavailable')
    else:
        add('sysctl_aslr', 'warn', 'kernel.randomize_va_space=%s (expected 2)' % aslr)

    syncookies = sysctl.get('tcp_syncookies')
    if syncookies == 1:
        add('sysctl_syncookies', 'ok', 'net.ipv4.tcp_syncookies=1')
    elif syncookies is None:
        add('sysctl_syncookies', 'warn', 'net.ipv4.tcp_syncookies unavailable')
    else:
        add('sysctl_syncookies', 'warn', 'net.ipv4.tcp_syncookies=%s (expected 1)' % syncookies)

    shadow = perms.get('shadow') if isinstance(perms.get('shadow'), dict) else {}
    if shadow.get('mode') is None:
        add('shadow_perms', 'warn', '/etc/shadow not found or unreadable')
    elif shadow.get('mode') in (0o640, 0o600) and shadow.get('uid') == 0:
        add('shadow_perms', 'ok', '/etc/shadow mode=%04o uid=0' % shadow['mode'])
    else:
        add('shadow_perms', 'fail', '/etc/shadow mode=%04o uid=%s (expected 0640/0600 root)' % (
            shadow.get('mode', 0), shadow.get('uid')))

    passwd = perms.get('passwd') if isinstance(perms.get('passwd'), dict) else {}
    if passwd.get('mode') is None:
        add('passwd_perms', 'warn', '/etc/passwd not found or unreadable')
    elif passwd.get('mode') == 0o644 and passwd.get('uid') == 0:
        add('passwd_perms', 'ok', '/etc/passwd mode=0644 uid=0')
    else:
        add('passwd_perms', 'warn', '/etc/passwd mode=%04o uid=%s (expected 0644 root)' % (
            passwd.get('mode', 0), passwd.get('uid')))

    summary = {'total': len(checks), 'ok': 0, 'warn': 0, 'fail': 0}
    for item in checks:
        summary[item['status']] += 1
    overall = 'fail' if summary['fail'] else ('warn' if summary['warn'] else 'ok')
    return {'schema_version': 1, 'tool': 'fusionbox', 'overall': overall,
            'summary': summary, 'checks': checks}


def save_report(report, directory=None, keep=30):
    directory = Path(directory or os.environ.get('FUSION_AUDIT_DIR', '/var/lib/fusionbox/audit'))
    directory.mkdir(parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    stamp = time.strftime('%Y%m%d-%H%M%S', time.gmtime())
    path = directory / ('audit-%s.json' % stamp)
    counter = 1
    while path.exists():
        path = directory / ('audit-%s-%d.json' % (stamp, counter))
        counter += 1
    payload = json.dumps(report, ensure_ascii=False, sort_keys=True) + '\n'
    fd, temp = tempfile.mkstemp(prefix='.fbtmp-', dir=str(directory))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(payload)
        os.chmod(temp, 0o600)
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise
    files = sorted(directory.glob('audit-*.json'), key=_order)
    if keep > 0 and len(files) > keep:
        for old in files[:-keep]:
            try:
                old.unlink()
            except OSError:
                pass
    return str(path)


def _order(item):
    match = re.fullmatch(r'audit-(\d{8}-\d{6})(?:-(\d+))?\.json', item.name)
    if match:
        return (match.group(1), int(match.group(2) or 0))
    return (item.name, 0)


def _saved_at(name):
    match = re.match(r'^audit-(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})(?:-\d+)?\.json$', name)
    if not match:
        return ''
    return '%s-%s-%sT%s:%s:%sZ' % match.groups()[:6]


def load_history(directory=None, limit=10):
    directory = Path(directory or os.environ.get('FUSION_AUDIT_DIR', '/var/lib/fusionbox/audit'))
    entries = []
    if directory.is_dir():
        files = sorted(directory.glob('audit-*.json'), key=_order, reverse=True)
        for path in files:
            if len(entries) >= limit:
                break
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict):
                continue
            entries.append({'name': path.name, 'path': str(path), 'saved_at': _saved_at(path.name),
                            'overall': data.get('overall'), 'summary': data.get('summary')})
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'history',
            'directory': str(directory), 'count': len(entries), 'entries': entries}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true', help='Machine-readable JSON output')
    parser.add_argument('--save', action='store_true',
                        help='Save a timestamped 0600 JSON report under /var/lib/fusionbox/audit (keep newest 30)')
    parser.add_argument('--history', nargs='?', const=10, type=int, metavar='N',
                        help='List the newest N saved reports (default 10)')
    args = parser.parse_args(argv)
    if args.history is not None:
        if args.save:
            print('Error: --history and --save cannot be combined', file=sys.stderr)
            return 2
        if args.history < 1 or args.history > 1000:
            print('Error: --history N must be between 1 and 1000', file=sys.stderr)
            return 2
        history = load_history(limit=args.history)
        if args.json:
            print(json.dumps(history, ensure_ascii=False, sort_keys=True))
        elif not history['entries']:
            print('No saved audit reports.')
        else:
            for entry in history['entries']:
                summary = entry.get('summary') or {}
                print('%s %-4s ok=%s warn=%s fail=%s %s' % (
                    entry.get('saved_at') or '-', entry.get('overall') or '-',
                    summary.get('ok', '?'), summary.get('warn', '?'), summary.get('fail', '?'),
                    entry.get('path')))
        return 0
    report = evaluate(gather())
    saved = None
    if args.save:
        try:
            saved = save_report(report)
        except OSError as error:
            print('Error: failed to save audit report: ' + str(error), file=sys.stderr)
            return 1
        report['saved_to'] = saved
    if args.json:
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    else:
        for item in report['checks']:
            print('%-20s %-5s %s' % (item['id'], item['status'], item['detail']))
        print('summary: ok=%d warn=%d fail=%d overall=%s' % (
            report['summary']['ok'], report['summary']['warn'], report['summary']['fail'],
            report['overall']))
        if saved:
            print('saved: ' + saved)
    return 0 if report['overall'] in ('ok', 'warn') else 1


if __name__ == '__main__':
    sys.exit(main())
