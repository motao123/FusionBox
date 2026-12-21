#!/usr/bin/env python3
"""Cloudflare DDNS: token-protected config (0600), curl via stdin config, cron runner."""
import argparse
import getpass
import ipaddress
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

RECORD_RE = re.compile(r'^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)(\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$')
ZONE_RE = re.compile(r'^[0-9a-fA-F]{32}$')
TOKEN_RE = re.compile(r'^[A-Za-z0-9._-]{8,256}$')
IPV4_URL = 'https://api.ipify.org'
IPV6_URL = 'https://api6.ipify.org'
API_BASE = 'https://api.cloudflare.com/client/v4'
DEFAULT_PORT = None


class DdnsError(RuntimeError):
    pass


def _root():
    return Path(os.environ.get('FUSION_DDNS_ROOT', '/'))


def _paths():
    root = _root()
    return {
        'root': root,
        'config': root / 'etc/fusionbox/ddns.json',
        'script': root / 'usr/local/bin/fusionbox-ddns-run',
        'cron': root / 'etc/cron.d/fusionbox-ddns',
        'state': root / 'var/lib/fusionbox/ddns-state.json',
        'log': root / 'var/log/fusionbox-ddns.log',
        'lock': root / 'var/lib/fusionbox/ddns.lock',
    }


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


def validate_record(value):
    record = str(value or '').strip().lower().rstrip('.')
    if not RECORD_RE.fullmatch(record):
        raise ValueError('invalid DNS record name')
    return record


def validate_zone(value):
    zone = str(value or '').strip()
    if not ZONE_RE.fullmatch(zone):
        raise ValueError('invalid Cloudflare zone id (expected 32 hex characters)')
    return zone.lower()


def validate_type(value):
    kind = str(value or 'A').upper()
    if kind not in ('A', 'AAAA'):
        raise ValueError('--type must be A or AAAA')
    return kind


def validate_token(value):
    token = str(value or '').strip()
    if not TOKEN_RE.fullmatch(token):
        raise ValueError('invalid API token (allowed: letters, digits, . _ -, 8-256 chars)')
    return token


def _read_config(paths=None, required=True):
    paths = paths or _paths()
    try:
        data = json.loads(paths['config'].read_text(encoding='utf-8'))
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict):
        if required:
            raise DdnsError('DDNS not configured; run: fusionbox network ddns set <record> <zone_id> --token-stdin')
        return None
    if data.get('provider') != 'cloudflare':
        raise DdnsError('unsupported DDNS provider in config')
    return data


def config_mask(config):
    token = str(config.get('token') or '')
    masked = ('****' + token[-4:]) if len(token) >= 4 else '****'
    return {'configured': True, 'provider': config.get('provider', 'cloudflare'),
            'record': config.get('record'), 'zone_id': config.get('zone_id'),
            'type': config.get('type', 'A'), 'proxied': bool(config.get('proxied')),
            'token_masked': masked}


def cmd_show(json_output=False):
    paths = _paths()
    config = _read_config(paths, required=False)
    if config is None:
        result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'ddns', 'subaction': 'show',
                  'configured': False}
    else:
        result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'ddns', 'subaction': 'show'}
        result.update(config_mask(config))
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    elif result['configured']:
        print('Cloudflare DDNS: %s %s (zone %s, proxied=%s, token %s)' % (
            result['record'], result['type'], result['zone_id'],
            'true' if result['proxied'] else 'false', result['token_masked']))
    else:
        print('Cloudflare DDNS not configured.')
    return 0


def cmd_set(record, zone_id, kind, proxied, token_stdin=False, json_output=False):
    record = validate_record(record)
    zone = validate_zone(zone_id)
    kind = validate_type(kind)
    paths = _paths()
    token = ''
    if token_stdin:
        token = sys.stdin.readline().strip()
    elif os.environ.get('CF_API_TOKEN'):
        token = os.environ['CF_API_TOKEN'].strip()
    elif sys.stdin.isatty():
        token = getpass.getpass('Cloudflare API Token: ').strip()
    else:
        raise ValueError('provide API token via --token-stdin or CF_API_TOKEN')
    token = validate_token(token)
    config = {'schema_version': 1, 'provider': 'cloudflare', 'record': record, 'zone_id': zone,
              'type': kind, 'proxied': bool(proxied), 'token': token}
    _atomic_write(paths['config'], json.dumps(config, sort_keys=True) + '\n', 0o600)
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'ddns', 'subaction': 'set'}
    result.update(config_mask(config))
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print('Cloudflare DDNS saved: %s %s -> zone %s (proxied=%s)' % (
            record, kind, zone, 'true' if proxied else 'false'))
    return 0


def _cron_line(paths, hour=None):
    return '*/5 * * * * root %s >/dev/null 2>&1\n' % paths['script']


def _schedule_script(paths):
    return '\n'.join([
        '#!/bin/bash',
        'set +x',
        'FUSION_BIN="${FUSION_BIN:-/usr/local/bin/fusionbox}"',
        'LOG=' + shlex.quote(str(paths['log'])),
        'LOCK=' + shlex.quote(str(paths['lock'])),
        'mkdir -p "$(dirname "$LOG")" "$(dirname "$LOCK")" 2>/dev/null || true',
        'touch "$LOG" 2>/dev/null',
        'log_size=$(stat -c%s "$LOG" 2>/dev/null || echo 0)',
        'if [[ "$log_size" =~ ^[0-9]+$ ]] && [[ "$log_size" -gt 1048576 ]]; then',
        '  tail -n 500 "$LOG" > "$LOG.tmp" 2>/dev/null && mv "$LOG.tmp" "$LOG" 2>/dev/null',
        'fi',
        'exec 9>"$LOCK"',
        'flock -n 9 || exit 0',
        '"$FUSION_BIN" network ddns run --json >> "$LOG" 2>&1',
        '',
    ])


def cmd_install(json_output=False):
    paths = _paths()
    if _read_config(paths, required=False) is None:
        raise DdnsError('DDNS not configured; run: fusionbox network ddns set ... first')
    _atomic_write(paths['script'], _schedule_script(paths), 0o755)
    cron = ('# FusionBox Cloudflare DDNS (every 5 minutes)\n'
            'SHELL=/bin/bash\n'
            'PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin\n' + _cron_line(paths))
    _atomic_write(paths['cron'], cron, 0o644)
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'ddns', 'subaction': 'install',
              'installed': True, 'script': str(paths['script']), 'cron': str(paths['cron']), 'interval': '*/5'}
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print('DDNS cron installed: every 5 minutes (%s)' % paths['script'])
    return 0


def cmd_uninstall(json_output=False):
    paths = _paths()
    removed = []
    for key in ('script', 'cron'):
        target = paths[key]
        if target.exists():
            try:
                target.unlink()
                removed.append(str(target))
            except OSError:
                raise DdnsError('failed to remove ' + str(target))
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'ddns', 'subaction': 'uninstall',
              'installed': False, 'removed': removed}
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print('DDNS cron uninstalled' + (' (' + ', '.join(removed) + ')' if removed else ''))
    return 0


def cmd_off(json_output=False):
    paths = _paths()
    removed = []
    for key in ('script', 'cron', 'config', 'state'):
        target = paths[key]
        if target.exists():
            try:
                target.unlink()
                removed.append(str(target))
            except OSError:
                raise DdnsError('failed to remove ' + str(target))
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'ddns', 'subaction': 'off',
              'configured': False, 'installed': False, 'removed': removed}
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print('Cloudflare DDNS disabled' + (' (' + ', '.join(removed) + ')' if removed else ''))
    return 0


def _read_state(paths):
    try:
        data = json.loads(paths['state'].read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def cmd_status(json_output=False):
    paths = _paths()
    config = _read_config(paths, required=False)
    installed = paths['script'].is_file() and paths['cron'].is_file()
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'ddns', 'subaction': 'status',
              'configured': config is not None, 'installed': installed,
              'script': str(paths['script']), 'cron': str(paths['cron']),
              'config': str(paths['config']), 'last': _read_state(paths)}
    if config is not None:
        result.update(config_mask(config))
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        if config is None:
            print('Cloudflare DDNS: not configured')
        else:
            print('Cloudflare DDNS: %s %s zone=%s proxied=%s' % (
                config.get('record'), config.get('type'), config.get('zone_id'),
                'true' if config.get('proxied') else 'false'))
        print('cron: %s' % ('installed (every 5 minutes)' if installed else 'not installed'))
        last = result.get('last')
        if last:
            print('last run: %s %s %s' % (last.get('time'), last.get('status'), last.get('ip', '')))
    return 0


def _detect_ip(kind):
    binary = shutil.which('curl')
    if not binary:
        raise DdnsError('curl not installed; cannot detect public IP')
    flag = '-s4' if kind == 'A' else '-s6'
    url = IPV4_URL if kind == 'A' else IPV6_URL
    try:
        proc = subprocess.run([binary, flag, '--connect-timeout', '5', '--max-time', '8', url],
                              capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        raise DdnsError('failed to detect public IP')
    value = (proc.stdout or '').strip()
    if proc.returncode != 0 or not value:
        raise DdnsError('failed to detect public IP')
    try:
        ipaddress.ip_address(value)
    except ValueError:
        raise DdnsError('public IP probe returned an invalid address')
    return value


def _curl_quote(value):
    return '"' + str(value).replace('\\', '\\\\').replace('"', '\\"') + '"'


def _curl_request(url, token, method='GET', body_file=None, timeout=25):
    binary = shutil.which('curl')
    if not binary:
        raise DdnsError('curl not installed')
    config = 'url = %s\nheader = %s\n' % (
        _curl_quote(url), _curl_quote('Authorization: Bearer ' + token))
    args = [binary, '--silent', '--show-error', '--max-time', '20',
            '--write-out', '\n%{http_code}', '--config', '-']
    if method == 'PUT':
        args = [binary, '--silent', '--show-error', '--max-time', '20',
                '--write-out', '\n%{http_code}', '--request', 'PUT',
                '--header', 'Content-Type: application/json']
        if body_file:
            args += ['--data-binary', '@' + body_file]
        args += ['--config', '-']
    try:
        proc = subprocess.run(args, input=config, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        raise DdnsError('Cloudflare API request failed (curl error or timeout)')
    output = (proc.stdout or '').rstrip('\r\n')
    body, sep, code = output.rpartition('\n')
    if not sep:
        raise DdnsError('Cloudflare API returned an invalid response')
    try:
        status_code = int(code.strip())
    except ValueError:
        raise DdnsError('Cloudflare API returned an invalid HTTP status')
    try:
        payload = json.loads(body)
    except ValueError:
        raise DdnsError('Cloudflare API returned non-JSON response (HTTP %d)' % status_code)
    if proc.returncode != 0 and not isinstance(payload, dict):
        raise DdnsError('Cloudflare API request failed')
    if not isinstance(payload, dict) or not payload.get('success') or not 200 <= status_code < 300:
        messages = []
        if isinstance(payload, dict):
            for item in payload.get('errors') or []:
                if isinstance(item, dict) and item.get('message'):
                    messages.append(_clean(item['message'])[:160])
        detail = '; '.join(messages[:3]) or ('HTTP %d' % status_code)
        raise DdnsError('Cloudflare API error: ' + detail)
    return payload


def _same_ip(left, right):
    try:
        return ipaddress.ip_address(str(left)) == ipaddress.ip_address(str(right))
    except ValueError:
        return str(left).strip().lower() == str(right).strip().lower()


def _write_state(paths, record):
    state = dict(record)
    state['time'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    state['schema_version'] = 1
    _atomic_write(paths['state'], json.dumps(state, sort_keys=True) + '\n', 0o600)


def cmd_run(ip_override=None, json_output=False):
    paths = _paths()
    try:
        return _cmd_run_once(paths, ip_override, json_output)
    except (DdnsError, ValueError, OSError) as error:
        try:
            _write_state(paths, {'schema_version': 1, 'tool': 'fusionbox', 'action': 'ddns',
                                 'subaction': 'run', 'provider': 'cloudflare', 'status': 'failed',
                                 'error': str(error)[:200]})
        except OSError:
            pass
        raise


def _cmd_run_once(paths, ip_override, json_output):
    config = _read_config(paths)
    try:
        record = validate_record(config.get('record'))
        zone = validate_zone(config.get('zone_id'))
        kind = validate_type(config.get('type'))
        token = validate_token(config.get('token'))
        proxied = bool(config.get('proxied'))
    except ValueError as error:
        raise DdnsError('invalid DDNS config: ' + str(error))
    if ip_override:
        try:
            parsed = ipaddress.ip_address(ip_override)
        except ValueError:
            raise ValueError('--ip must be a literal IP address')
        if (kind == 'A' and parsed.version != 4) or (kind == 'AAAA' and parsed.version != 6):
            raise ValueError('--ip address family does not match record type ' + kind)
        ip = str(parsed)
    else:
        ip = _detect_ip(kind)
    from urllib.parse import urlencode
    query = urlencode({'type': kind, 'name': record})
    listing = _curl_request('%s/zones/%s/dns_records?%s' % (API_BASE, zone, query), token)
    results = listing.get('result') or []
    match = None
    for item in results:
        if isinstance(item, dict) and str(item.get('name', '')).lower() == record \
                and str(item.get('type', '')).upper() == kind:
            match = item
            break
    if match is None:
        raise DdnsError('DNS record not found in Cloudflare zone (create it first): ' + record)
    record_id = str(match.get('id') or '')
    previous = match.get('content')
    previous_proxied = bool(match.get('proxied'))
    if not record_id:
        raise DdnsError('Cloudflare DNS record id missing')
    content_changed = not _same_ip(previous, ip)
    proxy_changed = previous_proxied != proxied
    if not content_changed and not proxy_changed:
        status = 'unchanged'
        result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'ddns', 'subaction': 'run',
                  'provider': 'cloudflare', 'status': status, 'record': record, 'type': kind,
                  'ip': ip, 'previous_ip': previous, 'proxied': proxied,
                  'previous_proxied': previous_proxied, 'record_id': record_id}
    else:
        ttl = 1 if proxied else (match.get('ttl') if type(match.get('ttl')) is int and match.get('ttl') > 0 else 1)
        body = {'type': kind, 'name': record, 'content': ip, 'ttl': ttl, 'proxied': proxied}
        fd, temp = tempfile.mkstemp(prefix='fb-ddns-', suffix='.json')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                stream.write(json.dumps(body))
            os.chmod(temp, 0o600)
            updated = _curl_request('%s/zones/%s/dns_records/%s' % (API_BASE, zone, record_id),
                                    token, method='PUT', body_file=temp)
        finally:
            try:
                os.unlink(temp)
            except OSError:
                pass
        updated_result = updated.get('result')
        if not isinstance(updated_result, dict) or not _same_ip(updated_result.get('content'), ip) \
                or bool(updated_result.get('proxied')) != proxied:
            raise DdnsError('Cloudflare update response did not confirm the new IP/proxy settings')
        status = 'updated'
        result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'ddns', 'subaction': 'run',
                  'provider': 'cloudflare', 'status': status, 'record': record, 'type': kind,
                  'ip': ip, 'previous_ip': previous, 'proxied': proxied,
                  'previous_proxied': previous_proxied, 'record_id': record_id}
    try:
        _write_state(paths, result)
    except OSError:
        pass
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print('Cloudflare DDNS %s: %s %s -> %s' % (status, record, kind, ip))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='fusionbox network ddns')
    parser.add_argument('action', choices=('set', 'show', 'off', 'run', 'install', 'uninstall', 'status'))
    parser.add_argument('targets', nargs='*')
    parser.add_argument('--token-stdin', action='store_true', help='Read Cloudflare API token from stdin')
    parser.add_argument('--type', default='A', help='DNS record type: A (default) or AAAA')
    parser.add_argument('--proxied', action='store_true', help='Enable Cloudflare proxy for the record')
    parser.add_argument('--no-proxied', action='store_true', help='Disable Cloudflare proxy for the record')
    parser.add_argument('--ip', default=None, help='Override detected public IP (for run)')
    parser.add_argument('--json', action='store_true', help='Machine-readable JSON output')
    args = parser.parse_args(argv)
    try:
        if args.action == 'set':
            if len(args.targets) != 2:
                raise ValueError('set expects <record> <zone_id>')
            if args.proxied and args.no_proxied:
                raise ValueError('--proxied and --no-proxied cannot be combined')
            return cmd_set(args.targets[0], args.targets[1], args.type,
                           args.proxied and not args.no_proxied,
                           token_stdin=args.token_stdin, json_output=args.json)
        if args.targets:
            raise ValueError('%s takes no positional arguments' % args.action)
        if args.action == 'show':
            return cmd_show(args.json)
        if args.action == 'off':
            return cmd_off(args.json)
        if args.action == 'install':
            return cmd_install(args.json)
        if args.action == 'uninstall':
            return cmd_uninstall(args.json)
        if args.action == 'status':
            return cmd_status(args.json)
        return cmd_run(ip_override=args.ip, json_output=args.json)
    except ValueError as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 2
    except DdnsError as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
