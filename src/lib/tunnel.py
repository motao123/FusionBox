#!/usr/bin/env python3
"""Cloudflare Tunnel (cloudflared) installer: token via stdin/env, digest-verified binary, systemd unit."""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

TOKEN_RE = re.compile(r'^[A-Za-z0-9+/=_-]{20,4096}$')
RELEASE_API = 'https://api.github.com/repos/cloudflare/cloudflared/releases/latest'
UNIT_NAME = 'fusionbox-cloudflared.service'
USAGE = ('Usage: fusionbox network tunnel [cloudflared] <install|status|uninstall> '
         '[--token-stdin] [--binary PATH] [--json]')


class TunnelError(RuntimeError):
    pass


def _root():
    return Path(os.environ.get('FUSION_TUNNEL_ROOT', '/'))


def _isolated():
    return _root() != Path('/')


def _paths():
    root = _root()
    directory = root / 'etc/cloudflared'
    return {
        'root': root,
        'dir': directory,
        'token_env': directory / 'token.env',
        'state': directory / 'state.json',
        'binary': root / 'usr/local/bin/cloudflared',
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


def _token_mask(token):
    return ('****' + token[-4:]) if len(token) >= 4 else '****'


def _load_state(paths):
    try:
        data = json.loads(paths['state'].read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _systemctl(*args, check=False):
    if _isolated():
        return None
    binary = shutil.which('systemctl')
    if not binary:
        if check:
            raise TunnelError('systemctl not found; systemd is required for Cloudflare Tunnel service')
        return None
    try:
        proc = subprocess.run([binary, *args], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        if check:
            raise TunnelError('systemctl %s failed' % ' '.join(args))
        return None
    if check and proc.returncode != 0:
        raise TunnelError('systemctl %s failed; check systemctl status %s' % (' '.join(args), UNIT_NAME))
    return proc


def _active():
    proc = _systemctl('is-active', UNIT_NAME)
    if proc is None:
        return None
    return (proc.stdout or '').strip() == 'active'


def _binary_version(binary):
    try:
        proc = subprocess.run([str(binary), '--version'], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    lines = (proc.stdout or '').strip().splitlines()
    if not lines:
        lines = (proc.stderr or '').strip().splitlines()
    return lines[0].strip() if lines else None


def _arch():
    machine = platform.machine().lower()
    if machine in ('x86_64', 'amd64'):
        return 'amd64'
    if machine in ('aarch64', 'arm64'):
        return 'arm64'
    raise TunnelError('unsupported CPU architecture for cloudflared: ' + machine)


def _download_binary(target):
    arch = _arch()
    asset_name = 'cloudflared-linux-' + arch
    try:
        with urllib.request.urlopen(RELEASE_API, timeout=25) as response:
            release = json.loads(response.read(2 * 1024 * 1024).decode('utf-8'))
    except Exception:  # noqa: BLE001
        raise TunnelError('failed to query cloudflared release metadata')
    if not isinstance(release, dict):
        raise TunnelError('invalid cloudflared release metadata')
    asset = None
    for item in release.get('assets') or []:
        if isinstance(item, dict) and item.get('name') == asset_name:
            asset = item
            break
    if asset is None or not asset.get('browser_download_url'):
        raise TunnelError('cloudflared asset not found: ' + asset_name)
    digest = str(asset.get('digest') or '')
    if not digest.startswith('sha256:'):
        raise TunnelError('cloudflared release asset has no SHA-256 digest; refusing unverified download')
    expected = digest.split(':', 1)[1].lower()
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.fbtmp-', dir=str(target.parent))
    os.close(fd)
    hasher = hashlib.sha256()
    try:
        with urllib.request.urlopen(asset['browser_download_url'], timeout=180) as response, \
                open(temp, 'wb') as stream:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                hasher.update(chunk)
                stream.write(chunk)
        if hasher.hexdigest().lower() != expected:
            raise TunnelError('cloudflared download SHA-256 mismatch')
        os.chmod(temp, 0o755)
        os.replace(temp, target)
    except TunnelError:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise
    except Exception:  # noqa: BLE001
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise TunnelError('cloudflared download failed')
    return {'binary_source': 'official', 'tag': str(release.get('tag_name') or ''),
            'digest': expected, 'version': _binary_version(target)}


def _install_binary(paths, binary_path):
    target = paths['binary']
    if target.is_file() and os.access(str(target), os.X_OK) and binary_path is None:
        return {'binary_source': 'existing', 'tag': None, 'digest': None,
                'version': _binary_version(target)}
    if binary_path is not None:
        source = Path(binary_path)
        if source.is_symlink():
            raise ValueError('--binary must not be a symlink')
        if not source.is_file():
            raise ValueError('--binary not found or not a regular file')
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix='.fbtmp-', dir=str(target.parent))
        os.close(fd)
        try:
            shutil.copyfile(str(source), temp)
            os.chmod(temp, 0o755)
            os.replace(temp, target)
        except BaseException:
            try:
                os.unlink(temp)
            except OSError:
                pass
            raise
        return {'binary_source': 'custom', 'tag': None, 'digest': None,
                'version': _binary_version(target)}
    return _download_binary(target)


def _unit_text(paths):
    return ('[Unit]\n'
            'Description=FusionBox Cloudflare Tunnel\n'
            'After=network-online.target\n'
            'Wants=network-online.target\n'
            '\n'
            '[Service]\n'
            'Type=simple\n'
            'EnvironmentFile=' + str(paths['token_env']) + '\n'
            'ExecStart=' + str(paths['binary']) + ' tunnel --no-autoupdate run\n'
            'Restart=on-failure\n'
            'RestartSec=5\n'
            'NoNewPrivileges=true\n'
            'PrivateTmp=true\n'
            'ProtectSystem=full\n'
            'ProtectHome=true\n'
            '\n'
            '[Install]\n'
            'WantedBy=multi-user.target\n')


def cmd_install(token_stdin, binary_path, json_output):
    token = ''
    if token_stdin:
        token = sys.stdin.readline().strip()
    elif os.environ.get('CLOUDFLARED_TOKEN'):
        token = os.environ['CLOUDFLARED_TOKEN'].strip()
    elif sys.stdin.isatty():
        token = getpass.getpass('Cloudflare Tunnel token: ').strip()
    else:
        raise ValueError('provide tunnel token via --token-stdin or CLOUDFLARED_TOKEN')
    if not TOKEN_RE.fullmatch(token):
        raise ValueError('invalid Cloudflare Tunnel token')
    if not _isolated() and shutil.which('systemctl') is None:
        raise TunnelError('systemd/systemctl is required to install Cloudflare Tunnel')
    paths = _paths()
    paths['dir'].mkdir(parents=True, exist_ok=True)
    os.chmod(paths['dir'], 0o700)
    old_state = _load_state(paths)
    info = _install_binary(paths, binary_path)
    managed = info['binary_source'] != 'existing'
    if info['binary_source'] == 'existing' and old_state.get('binary_managed') \
            and old_state.get('binary') == str(paths['binary']):
        managed = True
    _atomic_write(paths['token_env'], 'TUNNEL_TOKEN=' + token + '\n', 0o600)
    _atomic_write(paths['unit'], _unit_text(paths), 0o644)
    state = {'schema_version': 1, 'tool': 'fusionbox', 'binary': str(paths['binary']),
             'token_env': str(paths['token_env']), 'unit': str(paths['unit']),
             'binary_source': info['binary_source'], 'tag': info['tag'],
             'digest': info['digest'], 'version': info['version'],
             'binary_managed': managed,
             'installed_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    _atomic_write(paths['state'], json.dumps(state, sort_keys=True) + '\n', 0o600)
    if not _isolated():
        _systemctl('daemon-reload', check=True)
        _systemctl('enable', UNIT_NAME, check=True)
        _systemctl('restart', UNIT_NAME, check=True)
    active = _active()
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'tunnel', 'subaction': 'install',
              'installed': True, 'active': active, 'unit': str(paths['unit']),
              'token_env': str(paths['token_env']), 'binary': str(paths['binary']),
              'binary_source': info['binary_source'], 'binary_version': info['version'],
              'token_masked': _token_mask(token)}
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print('Cloudflare Tunnel installed; unit: %s; binary: %s (%s); token %s' % (
            paths['unit'], paths['binary'], info['version'] or info['binary_source'], _token_mask(token)))
    return 0


def cmd_status(json_output):
    paths = _paths()
    state = _load_state(paths)
    installed = paths['unit'].is_file()
    token = ''
    try:
        for line in paths['token_env'].read_text(encoding='utf-8').splitlines():
            if line.startswith('TUNNEL_TOKEN='):
                token = line.split('=', 1)[1].strip()
                break
    except OSError:
        pass
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'tunnel', 'subaction': 'status',
              'installed': installed, 'active': _active() if installed else None,
              'unit': str(paths['unit']), 'token_env': str(paths['token_env']),
              'binary': str(paths['binary']), 'binary_exists': paths['binary'].is_file(),
              'binary_source': state.get('binary_source'),
              'binary_version': state.get('version') or (_binary_version(paths['binary']) if paths['binary'].is_file() else None),
              'has_token': bool(token), 'token_masked': _token_mask(token) if token else None}
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    elif not installed:
        print('Cloudflare Tunnel not installed.')
    else:
        state_text = 'active' if result.get('active') else ('inactive' if result.get('active') is False else 'unknown')
        print('Cloudflare Tunnel: installed (%s); binary=%s; token=%s; unit=%s' % (
            state_text, result['binary_version'] or result['binary_source'] or 'missing',
            result['token_masked'] or 'missing', result['unit']))
    return 0


def cmd_uninstall(json_output):
    paths = _paths()
    state = _load_state(paths)
    if not _isolated() and paths['unit'].is_file():
        _systemctl('disable', '--now', UNIT_NAME)
    removed = []
    targets = [paths['unit'], paths['token_env'], paths['state']]
    if state.get('binary_managed', False):
        targets.append(paths['binary'])
    for target in targets:
        if target.exists():
            try:
                target.unlink()
                removed.append(str(target))
            except OSError:
                raise TunnelError('failed to remove ' + str(target))
    if not _isolated():
        _systemctl('daemon-reload')
    result = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'tunnel', 'subaction': 'uninstall',
              'installed': False, 'removed': removed}
    if json_output:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print('Cloudflare Tunnel uninstalled' + (' (' + ', '.join(removed) + ')' if removed else ''))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='fusionbox network tunnel')
    parser.add_argument('action', choices=('install', 'status', 'uninstall'))
    parser.add_argument('--token-stdin', action='store_true', help='Read Cloudflare Tunnel token from stdin')
    parser.add_argument('--binary', default=None, help='Install from an existing cloudflared binary')
    parser.add_argument('--json', action='store_true', help='Machine-readable JSON output')
    args = parser.parse_args(argv)
    try:
        if args.action == 'install':
            return cmd_install(args.token_stdin, args.binary, args.json)
        if args.binary is not None or args.token_stdin:
            raise ValueError('--token-stdin/--binary apply only to install')
        if args.action == 'status':
            return cmd_status(args.json)
        return cmd_uninstall(args.json)
    except ValueError as error:
        print('Error: ' + str(error), file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    except TunnelError as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
