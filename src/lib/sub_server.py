#!/usr/bin/env python3
"""FusionBox proxy subscription HTTP server (token-protected, read-only, systemd-managed)."""
import argparse
import base64
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
import urllib.request

import qr_code

UNIT_NAME = 'fusionbox-sub.service'
DEFAULT_BIND = '127.0.0.1'
DEFAULT_PORT = 18080


class SubServerError(RuntimeError):
    pass


def _root():
    return Path(os.environ.get('FUSION_SUB_ROOT', '/'))


def _paths():
    root = _root()
    base = root / 'etc/fusionbox/proxy'
    return {
        'root': root,
        'conf_dir': base / 'conf',
        'token': base / 'sub-token',
        'state': base / 'sub-server.json',
        'unit': root / 'etc/systemd/system' / UNIT_NAME,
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


def _check_bind(value):
    try:
        ipaddress.ip_address(value)
    except ValueError:
        raise ValueError('--bind must be a literal IP address (IPv4 or IPv6)')
    return value


def _check_port(value, allow_zero=False):
    if type(value) is not int or (not allow_zero and value < 1) or not 0 <= value <= 65535:
        raise ValueError('--port must be an integer between 1 and 65535')
    return value


def _systemctl(*args):
    if _root() != Path('/'):
        return None
    binary = shutil.which('systemctl')
    if not binary:
        return None
    try:
        return subprocess.run([binary, *args], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None


def _find_first(value, key):
    if isinstance(value, dict):
        for name, item in value.items():
            if name == key and isinstance(item, str):
                return item
            found = _find_first(item, key)
            if found is not None:
                return found
    elif isinstance(value, list):
        for item in value:
            found = _find_first(item, key)
            if found is not None:
                return found
    return None


def share_uri(inbound, ip):
    if not isinstance(inbound, dict):
        return None
    try:
        port = int(inbound.get('port'))
    except (TypeError, ValueError):
        return None
    protocol = str(inbound.get('protocol') or '')
    uid = _find_first(inbound, 'id') or _find_first(inbound, 'uuid') or ''
    password = _find_first(inbound, 'password') or ''
    network = ''
    stream = inbound.get('streamSettings')
    if isinstance(stream, dict) and isinstance(stream.get('network'), str):
        network = stream.get('network') or 'tcp'
    if protocol == 'vless' and uid:
        return 'vless://%s@%s:%d?type=%s' % (uid, ip, port, network or 'tcp')
    if protocol == 'vmess' and uid:
        payload = json.dumps({'v': '2', 'add': ip, 'port': str(port), 'id': uid},
                             separators=(',', ':'))
        return 'vmess://' + base64.b64encode(payload.encode('utf-8')).decode('ascii')
    if protocol == 'trojan' and password:
        return 'trojan://%s@%s:%d' % (password, ip, port)
    if protocol == 'hysteria2' and password:
        return 'hysteria2://%s@%s:%d' % (password, ip, port)
    if protocol == 'tuic' and uid and password:
        return 'tuic://%s:%s@%s:%d' % (uid, password, ip, port)
    if protocol == 'shadowsocks' and password:
        token = base64.b64encode(('aes-256-gcm:' + password).encode('utf-8')).decode('ascii')
        return 'ss://%s@%s:%d' % (token, ip, port)
    return None


def links_from_conf_dir(conf_dir, ip):
    links = []
    directory = Path(conf_dir)
    if not directory.is_dir():
        return links
    try:
        files = sorted(directory.glob('*.json'))
    except OSError:
        return links
    for path in files:
        if path.name == 'config.json' or not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError, UnicodeDecodeError):
            continue
        inbounds = data.get('inbounds') if isinstance(data, dict) else None
        if not isinstance(inbounds, list):
            continue
        for inbound in inbounds:
            uri = share_uri(inbound, ip)
            if uri:
                links.append(uri)
    return links


_IP_CACHE = {'ts': 0.0, 'value': ''}
_IP_LOCK = threading.Lock()
IP_CACHE_TTL = 600


def _probe_ip():
    binary = shutil.which('curl')
    if binary:
        try:
            proc = subprocess.run([binary, '-s4', '--connect-timeout', '3', 'ip.sb'],
                                  capture_output=True, text=True, timeout=6)
            value = (proc.stdout or '').strip()
            if proc.returncode == 0 and value and len(value) <= 64 and ' ' not in value:
                return value
        except (OSError, subprocess.TimeoutExpired):
            pass
    try:
        with urllib.request.urlopen('https://api.ipify.org', timeout=4) as response:
            value = response.read(64).decode('ascii', 'ignore').strip()
            if value:
                return value
    except Exception:  # noqa: BLE001
        pass
    return 'YOUR_IP'


def _detect_ip():
    now = time.time()
    with _IP_LOCK:
        cached = _IP_CACHE.get('value') or ''
        if cached and now - _IP_CACHE.get('ts', 0.0) < IP_CACHE_TTL:
            return cached
        value = _probe_ip()
        _IP_CACHE['value'] = value
        _IP_CACHE['ts'] = now
        return value


class _Handler(BaseHTTPRequestHandler):
    server_version = 'FusionBoxSub/1'
    sys_version = ''

    def log_message(self, fmt, *args):
        message = fmt % args
        token = getattr(self.server, 'token', '')
        if token:
            message = message.replace(token, '<redacted>')
        sys.stderr.write('[%s] %s\n' % (self.log_date_time_string(), message))

    def _route(self):
        try:
            path = urlsplit(self.path).path
        except ValueError:
            return None
        parts = [part for part in path.split('/') if part]
        if len(parts) < 2 or parts[0] != 'sub':
            return None
        token = parts[1]
        try:
            valid = hmac.compare_digest(token.encode('utf-8', 'ignore'), self.server.token.encode('utf-8'))
        except (TypeError, UnicodeError):
            valid = False
        if not valid:
            return None
        if len(parts) == 2:
            return 'b64'
        if len(parts) == 3 and parts[2] in ('links', 'raw', 'plain'):
            return 'links'
        return None

    def _send(self, status, body, extra=None):
        self.send_response(status)
        self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def _serve(self):
        mode = self._route()
        if mode is None:
            self._send(404, b'Not Found\n')
            return
        ip = self.server.external_ip or _detect_ip()
        links = links_from_conf_dir(self.server.conf_dir, ip)
        if not links:
            self._send(404, b'No nodes configured\n')
            return
        payload = ('\n'.join(links) + '\n').encode('utf-8')
        if mode == 'b64':
            payload = base64.b64encode(payload)
        self._send(200, payload)

    def do_GET(self):
        self._serve()

    def do_HEAD(self):
        self._serve()

    def _method_not_allowed(self):
        self._send(405, b'Method Not Allowed\n', {'Allow': 'GET, HEAD'})

    do_POST = _method_not_allowed
    do_PUT = _method_not_allowed
    do_DELETE = _method_not_allowed
    do_PATCH = _method_not_allowed


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class _Server6(_Server):
    address_family = socket.AF_INET6


def make_server(bind, port, conf_dir, token, external_ip=None):
    _check_bind(bind)
    _check_port(port, allow_zero=True)
    if not token:
        raise SubServerError('empty subscription token')
    klass = _Server6 if ':' in bind else _Server
    httpd = klass((bind, port), _Handler)
    httpd.token = token
    httpd.conf_dir = Path(conf_dir)
    httpd.external_ip = external_ip
    return httpd


def _unit_text(paths, bind, port, python_bin):
    script = str(Path(__file__).resolve())
    exec_start = ' '.join([python_bin, '-B', script, 'serve',
                           '--bind', bind, '--port', str(port),
                           '--conf-dir', str(paths['conf_dir']),
                           '--token-file', str(paths['token'])])
    return ('[Unit]\n'
            'Description=FusionBox proxy subscription HTTP server\n'
            'After=network-online.target\n'
            'Wants=network-online.target\n'
            '\n'
            '[Service]\n'
            'Type=simple\n'
            'ExecStart=' + exec_start + '\n'
            'Restart=on-failure\n'
            'RestartSec=3\n'
            'NoNewPrivileges=true\n'
            'PrivateTmp=true\n'
            'ProtectSystem=full\n'
            'ProtectHome=true\n'
            '\n'
            '[Install]\n'
            'WantedBy=multi-user.target\n')


def _read_state(paths):
    try:
        data = json.loads(paths['state'].read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_token(paths, required=True):
    try:
        value = paths['token'].read_text(encoding='utf-8').strip()
    except OSError:
        value = ''
    if not value and required:
        raise SubServerError('subscription token missing; run: fusionbox proxy sub server install')
    return value


def _active():
    proc = _systemctl('is-active', UNIT_NAME)
    if proc is None:
        return None
    return (proc.stdout or '').strip() == 'active'


def server_install(bind, port):
    bind = _check_bind(bind)
    port = _check_port(port)
    paths = _paths()
    paths['conf_dir'].mkdir(parents=True, exist_ok=True)
    os.chmod(paths['conf_dir'], 0o700)
    os.chmod(paths['token'].parent, 0o700)
    token = _read_token(paths, required=False)
    if not token:
        token = secrets.token_urlsafe(24)
        _atomic_write(paths['token'], token + '\n', 0o600)
    python_bin = '/usr/bin/python3' if Path('/usr/bin/python3').exists() else (shutil.which('python3') or sys.executable)
    _atomic_write(paths['unit'], _unit_text(paths, bind, port, python_bin), 0o644)
    state = {'schema_version': 1, 'tool': 'fusionbox', 'bind': bind, 'port': port,
             'token_file': str(paths['token']), 'conf_dir': str(paths['conf_dir']),
             'unit': str(paths['unit'])}
    _atomic_write(paths['state'], json.dumps(state, sort_keys=True) + '\n', 0o600)
    if _root() == Path('/'):
        _systemctl('daemon-reload')
        proc = _systemctl('enable', UNIT_NAME)
        if proc is not None and proc.returncode != 0:
            raise SubServerError('systemctl enable %s failed; check systemctl status %s' % (UNIT_NAME, UNIT_NAME))
        proc = _systemctl('restart', UNIT_NAME)
        if proc is not None and proc.returncode != 0:
            raise SubServerError('systemctl restart %s failed; check systemctl status %s' % (UNIT_NAME, UNIT_NAME))
    active = _active()
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'server', 'subaction': 'install',
            'installed': True, 'active': active, 'bind': bind, 'port': port,
            'unit': str(paths['unit']), 'token_file': str(paths['token']), 'conf_dir': str(paths['conf_dir']),
            'has_token': True}


def server_status():
    paths = _paths()
    installed = paths['unit'].is_file()
    state = _read_state(paths)
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'server', 'subaction': 'status',
            'installed': installed, 'active': _active() if installed else None,
            'bind': state.get('bind') if installed else None,
            'port': state.get('port') if installed else None,
            'unit': str(paths['unit']), 'token_file': str(paths['token']),
            'conf_dir': state.get('conf_dir', str(paths['conf_dir'])),
            'has_token': paths['token'].is_file()}


def server_uninstall():
    paths = _paths()
    if _root() == Path('/') and paths['unit'].is_file():
        _systemctl('disable', '--now', UNIT_NAME)
    removed = []
    for key in ('unit', 'state', 'token'):
        target = paths[key]
        if target.exists():
            try:
                target.unlink()
                removed.append(str(target))
            except OSError:
                raise SubServerError('failed to remove ' + str(target))
    if _root() == Path('/'):
        _systemctl('daemon-reload')
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'server', 'subaction': 'uninstall',
            'installed': False, 'removed': removed}


def server_url():
    paths = _paths()
    token = _read_token(paths)
    state = _read_state(paths)
    port = state.get('port', DEFAULT_PORT)
    bind = state.get('bind', DEFAULT_BIND)
    host = '127.0.0.1' if bind in ('0.0.0.0', '::', '::0') else bind
    if ':' in host and not host.startswith('['):
        host = '[' + host + ']'
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'server', 'subaction': 'url',
            'url': 'http://%s:%d/sub/%s' % (host, port, token),
            'links_url': 'http://%s:%d/sub/%s/links' % (host, port, token),
            'token_file': str(paths['token']), 'bind': bind, 'port': port}


def serve_forever(bind, port, conf_dir, token_file, external_ip=None):
    bind = _check_bind(bind)
    port = _check_port(port)
    try:
        token = Path(token_file).read_text(encoding='utf-8').strip()
    except OSError:
        raise SubServerError('token file missing; run: fusionbox proxy sub server install')
    if not token:
        raise SubServerError('empty subscription token')
    httpd = make_server(bind, port, conf_dir, token, external_ip)
    print('Subscription server listening on %s:%d' % (bind, port), flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


def _usage_error(message):
    print('Error: ' + message, file=sys.stderr)
    return 2


def main(argv=None):
    parser = argparse.ArgumentParser(prog='fusionbox proxy sub server')
    parser.add_argument('action', choices=('serve', 'install', 'status', 'uninstall', 'url'))
    parser.add_argument('--bind', default=None)
    parser.add_argument('--port', type=int, default=None)
    parser.add_argument('--conf-dir', default=None)
    parser.add_argument('--token-file', default=None)
    parser.add_argument('--external-ip', default=None)
    parser.add_argument('--qr', action='store_true', help='Render the URL as a QR code (url)')
    parser.add_argument('--ascii', action='store_true', help='Render QR with ASCII characters (implies --qr)')
    parser.add_argument('--png', default=None, help='Also save QR PNG to FILE (0600, implies --qr)')
    parser.add_argument('--links', action='store_true', help='Use the plain-links URL (url)')
    parser.add_argument('--json', action='store_true', help='Machine-readable JSON output')
    args = parser.parse_args(argv)
    paths = _paths()
    qr_active = args.qr or args.ascii or args.png is not None
    try:
        if args.action != 'url' and (qr_active or args.links):
            raise ValueError('--qr/--ascii/--png/--links apply only to url')
        if args.action == 'serve':
            bind = args.bind if args.bind is not None else DEFAULT_BIND
            port = args.port if args.port is not None else DEFAULT_PORT
            conf_dir = args.conf_dir if args.conf_dir is not None else str(paths['conf_dir'])
            token_file = args.token_file if args.token_file is not None else str(paths['token'])
            external = args.external_ip
            if external:
                try:
                    ipaddress.ip_address(external)
                except ValueError:
                    raise ValueError('--external-ip must be a literal IP address')
            return serve_forever(bind, port, conf_dir, token_file, external)
        if args.action == 'install':
            bind = args.bind if args.bind is not None else DEFAULT_BIND
            port = args.port if args.port is not None else DEFAULT_PORT
            result = server_install(bind, port)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            else:
                print('Installed %s; listen %s:%d; local URL: fusionbox proxy sub server url' % (
                    result['unit'], result['bind'], result['port']))
            return 0
        if args.action == 'status':
            result = server_status()
            if args.json:
                print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            elif result['installed']:
                state = 'active' if result.get('active') else ('inactive' if result.get('active') is False else 'unknown')
                print('installed: %s (%s); listen %s:%s; unit: %s' % (
                    result['installed'], state, result['bind'], result['port'], result['unit']))
            else:
                print('Subscription server not installed.')
            return 0
        if args.action == 'uninstall':
            result = server_uninstall()
            if args.json:
                print(json.dumps(result, ensure_ascii=False, sort_keys=True))
            else:
                print('Uninstalled subscription server' + (' (' + ', '.join(result['removed']) + ')' if result['removed'] else ''))
            return 0
        result = server_url()
        target = result['links_url'] if args.links else result['url']
        qr_result = None
        if qr_active:
            try:
                qr_result, qr_data = qr_code.build_qr(target, ascii_mode=args.ascii, png=args.png)
            except qr_code.QrTooLongError as error:
                raise SubServerError(str(error))
            except (OSError, ValueError) as error:
                raise SubServerError('failed to write PNG: ' + str(error))
            result['qr'] = qr_data
            if args.links:
                result['selected_url'] = target
        if args.json:
            print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        elif qr_result is not None:
            print(target)
            print(qr_code.render_terminal(qr_result['matrix'], ascii_mode=args.ascii))
            if args.png:
                print('QR PNG saved: ' + args.png)
        else:
            print(target)
        return 0
    except ValueError as error:
        return _usage_error(str(error))
    except SubServerError as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
