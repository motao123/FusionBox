#!/usr/bin/env python3
"""Proxy multi-user management, Xray stats usage, quota enforcement and cron runner."""
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

import ops_notify
import qr_code

NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$')
SUPPORTED = ('vless', 'vmess', 'trojan')
STATS_API = '127.0.0.1:10085'
USAGE = ('Usage: fusionbox proxy user <list|add|del|link|usage|quota|enable|disable|reset|enforce|schedule> '
         '[args] [--json]')


class UserError(RuntimeError):
    pass


def _root():
    return Path(os.environ.get('FUSION_PROXY_ROOT', '/'))


def _paths():
    root = _root()
    base = root / 'etc/fusionbox/proxy'
    return {
        'root': root,
        'base': base,
        'conf': base / 'conf',
        'meta': base / 'users.json',
        'backend': base / 'current_backend',
        'bin': base / 'bin' / 'xray',
        'script': root / 'usr/local/bin/fusionbox-proxy-quota',
        'cron': root / 'etc/cron.d/fusionbox-proxy-quota',
        'log': root / 'var/log/fusionbox-proxy-quota.log',
        'lock': root / 'var/lib/fusionbox/proxy-quota.lock',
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


def _validate_name(name):
    name = str(name or '')
    if name == 'default':
        raise ValueError('reserved user name: default')
    if not NAME_RE.fullmatch(name):
        raise ValueError('invalid user name (allowed: letters, digits, _ -, 1-32 chars)')
    return name


def _parse_quota(value):
    raw = str(value or '').strip().lower()
    if raw in ('off', 'none', '0', '0.0'):
        return None
    try:
        number = float(raw)
    except ValueError:
        raise ValueError('quota must be a positive number of GB or "off"')
    if not 0 < number <= 102400:
        raise ValueError('quota must be between 0 and 102400 GB')
    return int(round(number * 1024 ** 3))


def _load_meta(paths):
    try:
        data = json.loads(paths['meta'].read_text(encoding='utf-8'))
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict) or not isinstance(data.get('nodes'), dict):
        data = {'schema_version': 1, 'nodes': {}}
    return data


def _save_meta(paths, meta):
    _atomic_write(paths['meta'], json.dumps(meta, ensure_ascii=False, sort_keys=True) + '\n', 0o600)


def _resolve_node(paths, node):
    if not paths['conf'].is_dir():
        raise UserError('proxy configuration directory not found; add a node first')
    text = str(node or '').strip()
    if not text or '/' in text or text in ('.', '..'):
        raise ValueError('invalid node name')
    candidates = []
    path = paths['conf'] / (text if text.endswith('.json') else text + '.json')
    if path.name != 'config.json' and path.is_file():
        candidates = [path]
    if not candidates:
        for item in sorted(paths['conf'].glob('*.json')):
            if item.name == 'config.json' or not item.is_file():
                continue
            if text in item.name:
                candidates.append(item)
    if not candidates:
        raise UserError('proxy node not found: ' + text)
    return candidates[0]


def _load_node(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise UserError('invalid node configuration: ' + path.name)
    inbounds = data.get('inbounds') if isinstance(data, dict) else None
    if not isinstance(inbounds, list):
        raise UserError('node configuration has no inbounds: ' + path.name)
    for inbound in inbounds:
        if isinstance(inbound, dict) and inbound.get('protocol') in SUPPORTED:
            settings = inbound.get('settings')
            if not isinstance(settings, dict) or not isinstance(settings.get('clients'), list):
                raise UserError('node has no client list: ' + path.name)
            return data, inbound
    raise UserError('node protocol does not support multi-user management (only vless/vmess/trojan)')


def _write_node(path, data):
    _atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2) + '\n', 0o600)


def _email(stem, name):
    return '%s:%s' % (stem, name)


def _derive_name(stem, email):
    if not email:
        return 'default'
    if email.startswith(stem + ':'):
        return email[len(stem) + 1:]
    return email


def _ensure_emails(stem, clients):
    for index, client in enumerate(clients):
        if not isinstance(client, dict):
            raise UserError('invalid client entry in node configuration')
        if not client.get('email'):
            if index == 0:
                client['email'] = _email(stem, 'default')
            else:
                raise UserError('client entry %d has no email' % index)
    seen = set()
    for client in clients:
        if client['email'] in seen:
            raise UserError('duplicate client email in node: ' + client['email'])
        seen.add(client['email'])


def _client_for(protocol, client):
    kind = 'password' if protocol == 'trojan' else 'id'
    credential = client.get('password') if kind == 'password' else client.get('id')
    if not credential:
        raise UserError('client missing credential')
    return {'email': client.get('email'), 'kind': kind, 'credential': credential}


def _find_client(stem, clients, name):
    email = _email(stem, name)
    for client in clients:
        if client.get('email') == email:
            return client
    return None


def _sync_node_meta(meta, stem, clients, protocol):
    node = meta['nodes'].setdefault(stem, {})
    users = node.setdefault('users', {})
    for client in clients:
        info = _client_for(protocol, client)
        name = _derive_name(stem, info['email'])
        entry = users.get(name)
        if entry is None:
            users[name] = {'email': info['email'], 'kind': info['kind'], 'credential': info['credential'],
                           'quota_bytes': None, 'base_bytes': 0, 'disabled': False}
        else:
            entry['email'] = info['email']
            entry['kind'] = info['kind']
            entry['credential'] = info['credential']
            if entry.get('disabled'):
                entry['disabled'] = False
            entry.setdefault('quota_bytes', None)
            entry.setdefault('base_bytes', 0)
    return users


def _iter_nodes(paths, selected=None):
    if selected:
        path = _resolve_node(paths, selected)
        result = [path]
    else:
        result = []
        if paths['conf'].is_dir():
            for item in sorted(paths['conf'].glob('*.json')):
                if item.name != 'config.json' and item.is_file():
                    result.append(item)
    for path in result:
        try:
            data, inbound = _load_node(path)
        except UserError:
            if selected:
                raise
            continue
        yield path.stem, path, data, inbound


def _quota_gb(quota_bytes):
    if quota_bytes is None:
        return None
    return round(quota_bytes / float(1024 ** 3), 3)


def _detect_ip():
    value = os.environ.get('F_IP', '').strip()
    if value:
        return value
    binary = shutil.which('curl')
    if binary:
        try:
            proc = subprocess.run([binary, '-s4', '--connect-timeout', '5', 'ip.sb'],
                                  capture_output=True, text=True, timeout=8)
            candidate = (proc.stdout or '').strip()
            if proc.returncode == 0 and candidate and ' ' not in candidate and len(candidate) <= 64:
                return candidate
        except (OSError, subprocess.TimeoutExpired):
            pass
    return 'YOUR_IP'


def _user_uri(protocol, inbound, client, ip):
    port = inbound.get('port')
    if port is None:
        raise UserError('node has no port')
    if protocol == 'vless':
        network = 'tcp'
        stream = inbound.get('streamSettings')
        if isinstance(stream, dict) and isinstance(stream.get('network'), str) and stream['network']:
            network = stream['network']
        return 'vless://%s@%s:%s?type=%s' % (client.get('id'), ip, port, network)
    if protocol == 'vmess':
        payload = json.dumps({'v': '2', 'add': ip, 'port': str(port), 'id': client.get('id')},
                             separators=(',', ':'))
        import base64
        return 'vmess://' + base64.b64encode(payload.encode('utf-8')).decode('ascii')
    return 'trojan://%s@%s:%s' % (client.get('password'), ip, port)


def _query_stats(paths, pattern='user>>>', reset=False):
    try:
        backend = paths['backend'].read_text(encoding='utf-8').strip()
    except OSError:
        raise UserError('proxy backend not configured')
    if backend != 'xray':
        raise UserError('traffic statistics require the xray backend')
    binary = paths['bin']
    if not binary.is_file() or not os.access(str(binary), os.X_OK):
        raise UserError('xray binary not found: ' + str(binary))
    args = [str(binary), 'api', 'statsquery', '--server=' + STATS_API, '-pattern', pattern]
    if reset:
        args.append('-reset')
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        raise UserError('failed to query Xray stats API')
    if proc.returncode != 0:
        raise UserError('failed to query Xray stats API (is the proxy service running?)')
    text = (proc.stdout or '').strip() or '{}'
    try:
        data = json.loads(text)
    except ValueError:
        raise UserError('invalid Xray stats output')
    live = {}
    for item in data.get('stat') or []:
        if not isinstance(item, dict):
            continue
        match = re.match(r'^user>>>(.+)>>>traffic>>>(uplink|downlink)$', str(item.get('name') or ''))
        if not match:
            continue
        try:
            value = int(item.get('value') or 0)
        except (TypeError, ValueError):
            value = 0
        row = live.setdefault(match.group(1), {'uplink': 0, 'downlink': 0})
        row[match.group(2)] = value
    return live


def _rows(paths, meta, selected=None):
    rows = []
    for stem, path, data, inbound in _iter_nodes(paths, selected):
        protocol = inbound.get('protocol')
        clients = inbound.get('settings').get('clients') or []
        node_users = ((meta.get('nodes') or {}).get(stem) or {}).get('users') or {}
        active_emails = set()
        for client in clients:
            if not isinstance(client, dict):
                continue
            email = client.get('email') or _email(stem, _derive_name(stem, ''))
            active_emails.add(email)
            name = _derive_name(stem, email)
            entry = node_users.get(name)
            if not isinstance(entry, dict):
                try:
                    info = _client_for(protocol, client)
                except UserError:
                    info = {'kind': '', 'credential': ''}
                entry = {'email': email, 'kind': info['kind'], 'credential': info['credential'],
                         'quota_bytes': None, 'base_bytes': 0, 'disabled': False}
            rows.append({'node': stem, 'user': name, 'email': email, 'protocol': protocol,
                         'active': True, 'disabled': False,
                         'quota_bytes': entry.get('quota_bytes'), 'quota_gb': _quota_gb(entry.get('quota_bytes')),
                         'base_bytes': int(entry.get('base_bytes') or 0)})
        for name, entry in sorted(node_users.items()):
            if not isinstance(entry, dict):
                continue
            email = entry.get('email')
            if email and email not in active_emails:
                rows.append({'node': stem, 'user': name, 'email': email, 'protocol': protocol,
                             'active': False, 'disabled': bool(entry.get('disabled')),
                             'quota_bytes': entry.get('quota_bytes'), 'quota_gb': _quota_gb(entry.get('quota_bytes')),
                             'base_bytes': int(entry.get('base_bytes') or 0)})
    rows.sort(key=lambda item: (item['node'], item['user']))
    return rows


def cmd_list(paths, args, json_output):
    node = args[0] if args else None
    if len(args) > 1:
        raise ValueError('list accepts at most one node name')
    rows = _rows(paths, _load_meta(paths), node)
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users', 'subaction': 'list',
              'users': rows, 'count': len(rows)}
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    elif not rows:
        print('No proxy users found.')
    else:
        for row in rows:
            quota = 'unlimited' if row['quota_bytes'] is None else '%.3fGB' % row['quota_gb']
            state = 'active' if row['active'] else ('disabled' if row['disabled'] else 'inactive')
            print('%s/%s %s protocol=%s quota=%s state=%s' % (
                row['node'], row['user'], row['email'], row['protocol'], quota, state))
    return 0


def cmd_add(paths, args, quota_raw, json_output):
    if len(args) != 2:
        raise ValueError('add expects <node> <name>')
    node, name = args
    name = _validate_name(name)
    quota_bytes = _parse_quota(quota_raw) if quota_raw is not None else None
    path = _resolve_node(paths, node)
    data, inbound = _load_node(path)
    protocol = inbound['protocol']
    clients = inbound['settings']['clients']
    _ensure_emails(path.stem, clients)
    meta = _load_meta(paths)
    users = _sync_node_meta(meta, path.stem, clients, protocol)
    if _find_client(path.stem, clients, name) is not None or name in users:
        raise UserError('user already exists: ' + name)
    email = _email(path.stem, name)
    if protocol == 'trojan':
        credential = secrets.token_hex(16)
        client = {'password': credential, 'email': email}
        kind = 'password'
    else:
        credential = str(uuid.uuid4())
        client = {'id': credential, 'email': email}
        if protocol == 'vmess':
            client['alterId'] = 0
        kind = 'id'
    clients.append(client)
    _write_node(path, data)
    users[name] = {'email': email, 'kind': kind, 'credential': credential, 'quota_bytes': quota_bytes,
                   'base_bytes': 0, 'disabled': False}
    _save_meta(paths, meta)
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users', 'subaction': 'add',
              'node': path.stem, 'user': name, 'email': email, 'protocol': protocol,
              'quota_bytes': quota_bytes, 'quota_gb': _quota_gb(quota_bytes)}
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print('Added user %s to %s (%s)' % (name, path.stem, email))
    return 0


def cmd_del(paths, args, json_output):
    if len(args) != 2:
        raise ValueError('del expects <node> <name>')
    name = _validate_name(args[1])
    path = _resolve_node(paths, args[0])
    data, inbound = _load_node(path)
    clients = inbound['settings']['clients']
    _ensure_emails(path.stem, clients)
    meta = _load_meta(paths)
    users = _sync_node_meta(meta, path.stem, clients, inbound['protocol'])
    client = _find_client(path.stem, clients, name)
    if client is None:
        if name in users and users[name].get('disabled'):
            del users[name]
            _save_meta(paths, meta)
            result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users', 'subaction': 'del',
                      'node': path.stem, 'user': name, 'removed': True}
            if json_output:
                print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            else:
                print('Removed disabled user %s from %s' % (name, path.stem))
            return 0
        raise UserError('user not found: ' + name)
    clients.remove(client)
    _write_node(path, data)
    users.pop(name, None)
    _save_meta(paths, meta)
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users', 'subaction': 'del',
              'node': path.stem, 'user': name, 'removed': True}
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print('Deleted user %s from %s' % (name, path.stem))
    return 0


def cmd_link(paths, args, json_output, qr_active=False, ascii_mode=False, png=None):
    if len(args) != 2:
        raise ValueError('link expects <node> <name>')
    name = args[1]
    if name != 'default':
        name = _validate_name(name)
    path = _resolve_node(paths, args[0])
    data, inbound = _load_node(path)
    clients = inbound['settings']['clients']
    _ensure_emails(path.stem, clients)
    client = _find_client(path.stem, clients, name)
    if client is None:
        raise UserError('user not active: ' + name)
    uri = _user_uri(inbound['protocol'], inbound, client, _detect_ip())
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users', 'subaction': 'link',
              'node': path.stem, 'user': name, 'link': uri}
    qr_result = None
    if qr_active:
        try:
            qr_result, qr_data = qr_code.build_qr(uri, ascii_mode=ascii_mode, png=png)
        except qr_code.QrTooLongError as error:
            raise UserError(str(error))
        except (OSError, ValueError) as error:
            raise UserError('failed to write PNG: ' + str(error))
        result['qr'] = qr_data
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print(uri)
        if qr_result is not None:
            print(qr_code.render_terminal(qr_result['matrix'], ascii_mode=ascii_mode))
            if png:
                print('QR PNG saved: ' + png)
    return 0


def cmd_usage(paths, args, json_output):
    node = args[0] if args else None
    if len(args) > 1:
        raise ValueError('usage accepts at most one node name')
    meta = _load_meta(paths)
    rows = _rows(paths, meta, node)
    live = _query_stats(paths) if rows else {}
    output = []
    exceeded = 0
    for row in rows:
        counters = live.get(row['email']) or {'uplink': 0, 'downlink': 0}
        used = row['base_bytes'] + counters['uplink'] + counters['downlink']
        is_over = row['quota_bytes'] is not None and used > row['quota_bytes']
        if is_over:
            exceeded += 1
        item = dict(row)
        item.update({'uplink_bytes': counters['uplink'], 'downlink_bytes': counters['downlink'],
                     'used_bytes': used, 'exceeded': bool(is_over)})
        output.append(item)
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users', 'subaction': 'usage',
              'users': output, 'summary': {'total': len(output), 'exceeded': exceeded}}
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    elif not output:
        print('No proxy users found.')
    else:
        for item in output:
            quota = 'unlimited' if item['quota_bytes'] is None else '%.3fGB' % item['quota_gb']
            print('%s/%s used=%d quota=%s exceeded=%s active=%s' % (
                item['node'], item['user'], item['used_bytes'], quota,
                'yes' if item['exceeded'] else 'no', 'yes' if item['active'] else 'no'))
    return 0


def cmd_quota(paths, args, json_output):
    if len(args) != 3:
        raise ValueError('quota expects <node> <name> <GB|off>')
    name = _validate_name(args[1])
    quota_bytes = _parse_quota(args[2])
    path = _resolve_node(paths, args[0])
    data, inbound = _load_node(path)
    clients = inbound['settings']['clients']
    _ensure_emails(path.stem, clients)
    meta = _load_meta(paths)
    users = _sync_node_meta(meta, path.stem, clients, inbound['protocol'])
    if name not in users and _find_client(path.stem, clients, name) is None:
        raise UserError('user not found: ' + name)
    users.setdefault(name, {'email': _email(path.stem, name), 'kind': 'id', 'credential': '',
                            'base_bytes': 0, 'disabled': False})['quota_bytes'] = quota_bytes
    _save_meta(paths, meta)
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users', 'subaction': 'quota',
              'node': path.stem, 'user': name, 'quota_bytes': quota_bytes, 'quota_gb': _quota_gb(quota_bytes)}
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print('Quota for %s/%s: %s' % (path.stem, name, 'off' if quota_bytes is None else '%.3f GB' % _quota_gb(quota_bytes)))
    return 0


def _ensure_node_meta_for_user(paths, node_arg, name):
    path = _resolve_node(paths, node_arg)
    data, inbound = _load_node(path)
    clients = inbound['settings']['clients']
    _ensure_emails(path.stem, clients)
    meta = _load_meta(paths)
    users = _sync_node_meta(meta, path.stem, clients, inbound['protocol'])
    if name not in users and _find_client(path.stem, clients, name) is None:
        raise UserError('user not found: ' + name)
    return path, data, inbound, clients, meta, users


def cmd_disable(paths, args, json_output):
    if len(args) != 2:
        raise ValueError('disable expects <node> <name>')
    name = _validate_name(args[1])
    path, data, inbound, clients, meta, users = _ensure_node_meta_for_user(paths, args[0], name)
    client = _find_client(path.stem, clients, name)
    if client is None:
        raise UserError('user is not active: ' + name)
    clients.remove(client)
    _write_node(path, data)
    entry = users.setdefault(name, {'email': _email(path.stem, name), 'kind': 'id', 'credential': '',
                                    'quota_bytes': None, 'base_bytes': 0})
    entry['disabled'] = True
    _save_meta(paths, meta)
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users', 'subaction': 'disable',
              'node': path.stem, 'user': name, 'disabled': True}
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print('Disabled user %s on %s' % (name, path.stem))
    return 0


def cmd_enable(paths, args, json_output):
    if len(args) != 2:
        raise ValueError('enable expects <node> <name>')
    name = _validate_name(args[1])
    path, data, inbound, clients, meta, users = _ensure_node_meta_for_user(paths, args[0], name)
    if _find_client(path.stem, clients, name) is not None:
        raise UserError('user is already active: ' + name)
    entry = users.get(name)
    if not isinstance(entry, dict) or not entry.get('credential'):
        raise UserError('disabled user metadata missing: ' + name)
    email = entry.get('email') or _email(path.stem, name)
    if any(client.get('email') == email for client in clients):
        raise UserError('email already active: ' + email)
    if entry.get('kind') == 'password':
        clients.append({'password': entry['credential'], 'email': email})
    else:
        client = {'id': entry['credential'], 'email': email}
        if inbound['protocol'] == 'vmess':
            client['alterId'] = 0
        clients.append(client)
    entry['disabled'] = False
    _write_node(path, data)
    _save_meta(paths, meta)
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users', 'subaction': 'enable',
              'node': path.stem, 'user': name, 'disabled': False}
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print('Enabled user %s on %s' % (name, path.stem))
    return 0


def cmd_reset(paths, args, json_output):
    if len(args) != 2:
        raise ValueError('reset expects <node> <name>')
    name = _validate_name(args[1])
    path, data, inbound, clients, meta, users = _ensure_node_meta_for_user(paths, args[0], name)
    entry = users.get(name)
    if not isinstance(entry, dict):
        raise UserError('user not found: ' + name)
    entry['base_bytes'] = 0
    _save_meta(paths, meta)
    email = entry.get('email') or _email(path.stem, name)
    reset_live = False
    try:
        _query_stats(paths, pattern='user>>>%s>>>' % email, reset=True)
        reset_live = True
    except UserError:
        pass
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users', 'subaction': 'reset',
              'node': path.stem, 'user': name, 'base_bytes': 0, 'live_reset': reset_live}
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print('Reset usage for %s/%s (live_reset=%s)' % (path.stem, name, 'yes' if reset_live else 'no'))
    return 0


def _add_live_to_base(meta, live):
    changed = False
    for stem, node in meta['nodes'].items():
        for entry in ((node or {}).get('users') or {}).values():
            if not isinstance(entry, dict):
                continue
            counter = live.get(entry.get('email'))
            if counter:
                entry['base_bytes'] = int(entry.get('base_bytes') or 0) + counter['uplink'] + counter['downlink']
                changed = True
    return changed


def cmd_snapshot(paths, args, json_output):
    if args:
        raise ValueError('snapshot takes no arguments')
    meta = _load_meta(paths)
    if not meta.get('nodes'):
        return 0
    try:
        live = _query_stats(paths, reset=True)
    except UserError:
        return 0
    changed = _add_live_to_base(meta, live)
    if changed:
        _save_meta(paths, meta)
    if json_output:
        print(json.dumps({'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users',
                          'subaction': 'snapshot', 'changed': changed}, ensure_ascii=False, sort_keys=True))
    return 0


def cmd_enforce(paths, args, json_output, notify=True):
    if args:
        raise ValueError('enforce takes no arguments')
    meta = _load_meta(paths)
    rows = _rows(paths, meta)
    if not any(row['quota_bytes'] is not None for row in rows):
        result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users', 'subaction': 'enforce',
                  'changed': False, 'checked': len(rows), 'disabled': []}
        if json_output:
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    live = _query_stats(paths, reset=True)
    exceeded = []
    for row in rows:
        if not row['active'] or row['quota_bytes'] is None:
            continue
        counter = live.get(row['email']) or {'uplink': 0, 'downlink': 0}
        used = row['base_bytes'] + counter['uplink'] + counter['downlink']
        if used > row['quota_bytes']:
            exceeded.append((row, used))
    # Persist the snapshot immediately after the counters were reset: any later
    # failure (node config write, rebuild, restart) must never drop this epoch's usage.
    if _add_live_to_base(meta, live):
        _save_meta(paths, meta)
    if not exceeded:
        result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users', 'subaction': 'enforce',
                  'changed': False, 'checked': len(rows), 'disabled': []}
        if json_output:
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        else:
            print('No over-quota users.')
        return 0
    changed_nodes = {}
    disabled = []
    for row, used in exceeded:
        path = paths['conf'] / (row['node'] + '.json')
        if path not in changed_nodes:
            data, inbound = _load_node(path)
            clients = inbound['settings']['clients']
            _ensure_emails(row['node'], clients)
            changed_nodes[path] = (data, clients)
        data, clients = changed_nodes[path]
        client = _find_client(row['node'], clients, row['user'])
        if client is not None:
            clients.remove(client)
        users = meta['nodes'][row['node']]['users']
        if row['user'] in users:
            users[row['user']]['disabled'] = True
            users[row['user']]['base_bytes'] = used
        disabled.append({'node': row['node'], 'user': row['user'], 'used_bytes': used,
                         'quota_bytes': row['quota_bytes']})
    for path, (data, _clients) in changed_nodes.items():
        _write_node(path, data)
    _save_meta(paths, meta)
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users', 'subaction': 'enforce',
              'changed': True, 'checked': len(rows), 'disabled': disabled}
    if notify:
        try:
            names = ', '.join('%s/%s' % (item['node'], item['user']) for item in disabled[:10])
            if len(disabled) > 10:
                names += ' ...'
            result['notify'] = ops_notify.notify_event(
                'Proxy quota exceeded',
                'disabled %d over-quota user(s): %s' % (len(disabled), names))
        except Exception:  # noqa: BLE001
            result['notify'] = None
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print('Disabled %d over-quota user(s): %s' % (
            len(disabled), ', '.join('%s/%s' % (item['node'], item['user']) for item in disabled)))
    return 3


def cmd_reconcile(paths, args, json_output):
    if args:
        raise ValueError('reconcile takes no arguments')
    meta = _load_meta(paths)
    changed = False
    if meta.get('nodes'):
        for stem, _path, _data, inbound in _iter_nodes(paths):
            clients = inbound.get('settings', {}).get('clients') or []
            active = {client.get('email') for client in clients if isinstance(client, dict)}
            users = ((meta.get('nodes') or {}).get(stem) or {}).get('users') or {}
            for name, entry in users.items():
                if not isinstance(entry, dict):
                    continue
                email = entry.get('email') or _email(stem, name)
                if email in active and entry.get('disabled'):
                    entry['disabled'] = False
                    changed = True
        if changed:
            _save_meta(paths, meta)
    if json_output:
        print(json.dumps({'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users',
                          'subaction': 'reconcile', 'changed': changed}, ensure_ascii=False, sort_keys=True))
    return 0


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
        '"$FUSION_BIN" proxy user enforce --json >> "$LOG" 2>&1',
        '',
    ])


def cmd_schedule(paths, args, json_output):
    if not args or len(args) != 1 or args[0] not in ('install', 'status', 'uninstall'):
        raise ValueError('schedule expects install|status|uninstall')
    action = args[0]
    if action == 'install':
        if not paths['conf'].is_dir():
            raise UserError('proxy configuration directory not found; add a node first')
        _atomic_write(paths['script'], _schedule_script(paths), 0o755)
        cron = ('# FusionBox proxy user quota enforcement (every 5 minutes)\n'
                'SHELL=/bin/bash\n'
                'PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin\n'
                '*/5 * * * * root %s >/dev/null 2>&1\n' % paths['script'])
        _atomic_write(paths['cron'], cron, 0o644)
        result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users', 'subaction': 'schedule',
                  'installed': True, 'script': str(paths['script']), 'cron': str(paths['cron']), 'interval': '*/5'}
    elif action == 'uninstall':
        removed = []
        for key in ('script', 'cron'):
            target = paths[key]
            if target.exists():
                try:
                    target.unlink()
                    removed.append(str(target))
                except OSError:
                    raise UserError('failed to remove ' + str(target))
        result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users', 'subaction': 'schedule',
                  'installed': False, 'removed': removed}
    else:
        result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'proxy-users', 'subaction': 'schedule',
                  'installed': paths['script'].is_file() and paths['cron'].is_file(),
                  'script': str(paths['script']), 'cron': str(paths['cron']), 'interval': '*/5'}
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    elif action == 'install':
        print('Quota cron installed: every 5 minutes (%s)' % paths['script'])
    elif action == 'uninstall':
        print('Quota cron uninstalled' + (' (' + ', '.join(result['removed']) + ')' if result['removed'] else ''))
    else:
        print('Quota cron: %s' % ('installed (every 5 minutes)' if result['installed'] else 'not installed'))
    return 0


def main(argv=None):
    parser = __import__('argparse').ArgumentParser(prog='fusionbox proxy user')
    parser.add_argument('action', choices=('list', 'add', 'del', 'link', 'usage', 'quota',
                                           'disable', 'enable', 'reset', 'enforce', 'snapshot', 'reconcile',
                                           'schedule'))
    parser.add_argument('args', nargs='*')
    parser.add_argument('--quota-gb', default=None, help='Quota in GB for add')
    parser.add_argument('--qr', action='store_true', help='Render the link as a QR code (link)')
    parser.add_argument('--ascii', action='store_true', help='Render QR with ASCII characters (implies --qr)')
    parser.add_argument('--png', default=None, help='Also save QR PNG to FILE (0600, implies --qr)')
    parser.add_argument('--no-notify', action='store_true',
                        help='Do not send Webhook/Telegram notifications when enforce disables users')
    parser.add_argument('--json', action='store_true', help='Machine-readable JSON output')
    parsed = parser.parse_args(argv)
    paths = _paths()
    qr_active = parsed.qr or parsed.ascii or parsed.png is not None
    try:
        if parsed.action != 'link' and qr_active:
            raise ValueError('--qr/--ascii/--png apply only to link')
        if parsed.action == 'list':
            return cmd_list(paths, parsed.args, parsed.json)
        if parsed.action == 'add':
            return cmd_add(paths, parsed.args, parsed.quota_gb, parsed.json)
        if parsed.action == 'del':
            return cmd_del(paths, parsed.args, parsed.json)
        if parsed.action == 'link':
            return cmd_link(paths, parsed.args, parsed.json, qr_active, parsed.ascii, parsed.png)
        if parsed.action == 'usage':
            return cmd_usage(paths, parsed.args, parsed.json)
        if parsed.action == 'quota':
            return cmd_quota(paths, parsed.args, parsed.json)
        if parsed.action == 'disable':
            return cmd_disable(paths, parsed.args, parsed.json)
        if parsed.action == 'enable':
            return cmd_enable(paths, parsed.args, parsed.json)
        if parsed.action == 'reset':
            return cmd_reset(paths, parsed.args, parsed.json)
        if parsed.action == 'enforce':
            return cmd_enforce(paths, parsed.args, parsed.json, notify=not parsed.no_notify)
        if parsed.action == 'snapshot':
            return cmd_snapshot(paths, parsed.args, parsed.json)
        if parsed.action == 'reconcile':
            return cmd_reconcile(paths, parsed.args, parsed.json)
        if parsed.action == 'schedule':
            if parsed.quota_gb is not None:
                raise ValueError('--quota-gb applies only to add')
            return cmd_schedule(paths, parsed.args, parsed.json)
        raise ValueError('unsupported action')
    except ValueError as error:
        print('Error: ' + str(error), file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    except UserError as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
