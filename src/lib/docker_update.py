#!/usr/bin/env python3
"""Read-only Docker image update check (local repo digest vs registry via buildx imagetools)."""
import argparse
import hashlib
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from decimal import Decimal
from pathlib import Path

import ops_notify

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


USAGE_AUTO = ('Usage: fusionbox panels docker auto-update [CONTAINER ...] [--dry-run] [--json] '
              '[--timeout SECONDS] [--health-timeout SECONDS] [--no-notify]')
USAGE_SCHEDULE = 'Usage: fusionbox panels docker auto-update schedule <install|status|uninstall> [--hour H] [--json]'


class SkipError(RuntimeError):
    pass


def _state_root():
    return Path(os.environ.get('FUSION_DOCKER_AUTOUPDATE_ROOT', '/'))


def _paths():
    root = _state_root()
    return {
        'root': root,
        'dir': root / 'var/lib/fusionbox/docker-autoupdate',
        'script': root / 'usr/local/bin/fusionbox-docker-autoupdate',
        'cron': root / 'etc/cron.d/fusionbox-docker-autoupdate',
        'state': root / 'var/lib/fusionbox/docker-autoupdate-schedule.json',
        'log': root / 'var/log/fusionbox-docker-autoupdate.log',
        'schedule_lock': root / 'var/lib/fusionbox/docker-autoupdate-schedule.lock',
    }


def _atomic_write(path, content, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.fbtmp-', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(content)
        os.chmod(temp, mode)
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def _acquire_lock(path):
    try:
        import fcntl
    except ImportError:
        return None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(path, 'a+')
    except OSError:
        return None
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise CheckError('another auto-update run is in progress')
    return handle


def _first_line(data):
    if not data:
        return ''
    if isinstance(data, bytes):
        data = data.decode('utf-8', 'replace')
    for line in str(data).splitlines():
        line = line.strip()
        if line:
            return line[:200]
    return ''


def _duration(ns):
    if not isinstance(ns, int) or isinstance(ns, bool) or ns <= 0:
        return None
    if ns % 1000000000 == 0:
        return '%ds' % (ns // 1000000000)
    return '%gs' % (ns / 1000000000)


def _custom_aliases(aliases, old_id, container):
    result = []
    skip = {container, '/' + container}
    if old_id:
        skip.add(old_id)
        skip.add(old_id[:12])
    for alias in aliases or []:
        if not isinstance(alias, str):
            continue
        alias = alias.strip()
        if not alias or alias in skip or alias.startswith('/'):
            continue
        if alias not in result:
            result.append(alias)
    return sorted(result)


def _inspect_container(name):
    proc = _docker(['inspect', name], timeout=60)
    if proc is None:
        raise CheckError('Docker inspect timed out for ' + name)
    if proc.returncode != 0:
        raise CheckError('Docker inspect failed for ' + name)
    try:
        data = json.loads(proc.stdout.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        raise CheckError('Docker inspect returned invalid JSON for ' + name)
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        raise CheckError('Docker inspect returned unexpected output for ' + name)
    return data[0]


def _normalize_health(health):
    if not isinstance(health, dict):
        return None
    test = health.get('Test')
    if not isinstance(test, list) or not test:
        return None

    def _int(key):
        value = health.get(key)
        return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0

    return (tuple(str(item) for item in test), _int('Interval'), _int('Timeout'),
            _int('StartPeriod'), _int('StartInterval'), _int('Retries'))


def _image_healthcheck(image_id):
    if not image_id:
        return None
    proc = _docker(['image', 'inspect', '--format', '{{json .Config.Healthcheck}}', '--', image_id], timeout=30)
    if proc is None or proc.returncode != 0:
        return None
    try:
        data = json.loads(proc.stdout.decode('utf-8') or 'null')
    except (UnicodeDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _build_plan(meta, image_healthcheck=None):
    """Build `docker create` arguments from a container inspect payload (raises SkipError)."""
    container = str(meta.get('Name') or '').lstrip('/')
    if not container:
        raise SkipError('container has no name')
    state = meta.get('State') or {}
    if not state.get('Running'):
        raise SkipError('container is not running')
    config = meta.get('Config') or {}
    host = meta.get('HostConfig') or {}
    mode = str(host.get('NetworkMode') or '')
    if mode.startswith('container:'):
        raise SkipError('shares another container network namespace')
    if host.get('AutoRemove'):
        raise SkipError('auto-remove containers are not supported')
    if host.get('DeviceRequests'):
        raise SkipError('device requests (GPU/devices) are not supported')
    if host.get('Binds') and not meta.get('Mounts'):
        raise SkipError('bind mounts could not be reconstructed')
    args = []

    def add(*items):
        args.extend(str(item) for item in items)

    env = [str(item) for item in (config.get('Env') or []) if isinstance(item, str) and item]
    for item in env:
        if '\n' in item or '\r' in item:
            raise SkipError('environment contains a newline (env-file transfer not possible)')
    old_id = str(meta.get('Id') or '')
    if host.get('Runtime'):
        add('--runtime', host['Runtime'])
    if host.get('CgroupnsMode'):
        add('--cgroupns', host['CgroupnsMode'])
    if host.get('Init') is True:
        add('--init')
    if host.get('Privileged') is True:
        add('--privileged')
    if host.get('ReadonlyRootfs') is True:
        add('--read-only')
    if config.get('Tty'):
        add('--tty')
    if config.get('OpenStdin'):
        add('--interactive')
    if host.get('OomKillDisable') is True:
        add('--oom-kill-disable')
    oom = host.get('OomScoreAdj')
    if isinstance(oom, int) and not isinstance(oom, bool) and oom != 0:
        add('--oom-score-adj', oom)
    user = str(config.get('User') or '')
    if user:
        add('--user', user)
    workdir = str(config.get('WorkingDir') or '')
    if workdir:
        add('--workdir', workdir)
    hostname = str(config.get('Hostname') or '')
    if hostname and hostname != old_id[:12] and mode != 'host':
        add('--hostname', hostname)
    domainname = str(config.get('Domainname') or '')
    if domainname:
        add('--domainname', domainname)
    entrypoint = config.get('Entrypoint')
    cmd = [str(item) for item in (config.get('Cmd') or [])]
    if entrypoint:
        ep = [str(item) for item in entrypoint]
        add('--entrypoint', ep[0])
        command = ep[1:] + cmd
    else:
        command = cmd
    health = config.get('Healthcheck') or {}
    htest = health.get('Test') if isinstance(health, dict) else None
    if isinstance(htest, list) and htest:
        inherited = image_healthcheck is not None and \
            _normalize_health(health) == _normalize_health(image_healthcheck)
        if not inherited:
            if htest[0] == 'NONE':
                add('--no-healthcheck')
            elif htest[0] == 'CMD-SHELL' and len(htest) > 1:
                add('--health-cmd', str(htest[1]))
                for key, flag in (('Interval', '--health-interval'), ('Timeout', '--health-timeout'),
                                  ('StartPeriod', '--health-start-period'),
                                  ('StartInterval', '--health-start-interval')):
                    value = _duration(health.get(key))
                    if value:
                        add(flag, value)
                retries = health.get('Retries')
                if isinstance(retries, int) and not isinstance(retries, bool) and retries > 0:
                    add('--health-retries', retries)
            elif htest[0] == 'CMD' and len(htest) > 1:
                raise SkipError('exec-form healthcheck override cannot be preserved via docker create')
    labels = config.get('Labels') or {}
    for key in sorted(labels):
        add('--label', '%s=%s' % (key, labels[key]))
    restart = host.get('RestartPolicy') or {}
    restart_name = str(restart.get('Name') or '')
    if restart_name and restart_name != 'no':
        retry = restart.get('MaximumRetryCount')
        if restart_name == 'on-failure' and isinstance(retry, int) and retry > 0:
            add('--restart', 'on-failure:%d' % retry)
        else:
            add('--restart', restart_name)
    networks = (meta.get('NetworkSettings') or {}).get('Networks') or {}
    if mode and mode != 'default':
        add('--network', mode)
    if mode and mode not in ('default', 'host', 'none'):
        info = networks.get(mode) or {}
        if mode not in ('bridge',):
            for alias in _custom_aliases(info.get('Aliases'), old_id, container):
                add('--network-alias', alias)
        ipam = info.get('IPAMConfig') if isinstance(info.get('IPAMConfig'), dict) else {}
        if ipam.get('IPv4Address'):
            add('--ip', str(ipam['IPv4Address']))
        if ipam.get('IPv6Address'):
            add('--ip6', str(ipam['IPv6Address']))
        for item in ipam.get('LinkLocalIPs') or []:
            if item:
                add('--link-local-ip', str(item))
    if mode not in ('host', 'none'):
        mac = str(config.get('MacAddress') or '')
        if mac:
            add('--mac-address', mac)
    extra_networks = []
    if not mode.startswith('container:') and mode not in ('host', 'none'):
        for net_name in sorted(networks):
            if net_name == mode:
                continue
            if mode in ('', 'default') and net_name == 'bridge':
                continue
            if net_name in ('host', 'none'):
                continue
            info = networks.get(net_name) or {}
            ipam = info.get('IPAMConfig') if isinstance(info.get('IPAMConfig'), dict) else {}
            extra_networks.append({
                'name': net_name,
                'aliases': _custom_aliases(info.get('Aliases'), old_id, container),
                'ipv4': str(ipam.get('IPv4Address') or ''),
                'ipv6': str(ipam.get('IPv6Address') or ''),
                'link_local': [str(item) for item in (ipam.get('LinkLocalIPs') or []) if item],
            })
    ports = host.get('PortBindings') or {}
    exposed = config.get('ExposedPorts') or {}
    published_ports = set()
    for cport in sorted(ports):
        bindings = ports.get(cport) or []
        if '/' in cport:
            cnum, proto = cport.split('/', 1)
        else:
            cnum, proto = cport, 'tcp'
        suffix = '' if proto == 'tcp' else '/' + proto
        for binding in bindings:
            if not isinstance(binding, dict):
                continue
            hip = str(binding.get('HostIp') or '')
            hport = str(binding.get('HostPort') or '')
            published_ports.add(cnum)
            if not hip and not hport:
                add('--publish', cnum + suffix)
                continue
            if hip:
                host_part = '[%s]' % hip if ':' in hip else hip
                spec = '%s:%s:%s%s' % (host_part, hport, cnum, suffix)
            else:
                spec = '%s:%s%s' % (hport, cnum, suffix)
            add('--publish', spec)
    for cport in sorted(exposed):
        cnum = cport.split('/', 1)[0]
        if cnum not in published_ports:
            add('--expose', cport)
    if host.get('PublishAllPorts') is True:
        add('--publish-all')
    for link in host.get('Links') or []:
        text = str(link)
        if ':' not in text:
            continue
        left, right = text.split(':', 1)
        target = left.strip('/')
        alias = right.rstrip('/').rsplit('/', 1)[-1] if right else target
        if target and alias:
            add('--link', '%s:%s' % (target, alias))
    for item in host.get('VolumesFrom') or []:
        add('--volumes-from', item)
    tmpfs = host.get('Tmpfs') or {}
    mounts_seen = set()
    for mount in meta.get('Mounts') or []:
        if not isinstance(mount, dict):
            continue
        mtype = str(mount.get('Type') or '')
        dest = str(mount.get('Destination') or '')
        if not dest or dest in mounts_seen:
            continue
        rw = mount.get('RW', True)
        if mtype == 'bind':
            src = str(mount.get('Source') or '')
            if not src:
                raise SkipError('bind mount has no source for ' + dest)
            spec = '%s:%s' % (src, dest)
            opts = []
            if not rw:
                opts.append('ro')
            prop = str(mount.get('Propagation') or '')
            if prop and prop not in ('private', 'rprivate'):
                opts.append(prop)
            if opts:
                spec += ':' + ','.join(opts)
            add('--volume', spec)
            mounts_seen.add(dest)
        elif mtype == 'volume':
            name = str(mount.get('Name') or '')
            if not name:
                raise SkipError('volume mount has no name for ' + dest)
            spec = '%s:%s' % (name, dest)
            if not rw:
                spec += ':ro'
            add('--volume', spec)
            mounts_seen.add(dest)
        elif mtype == 'tmpfs':
            if dest not in tmpfs:
                add('--tmpfs', dest)
            mounts_seen.add(dest)
        else:
            raise SkipError('unsupported mount type: ' + (mtype or 'unknown'))
    for dest in sorted(tmpfs):
        opts = tmpfs.get(dest)
        add('--tmpfs', '%s:%s' % (dest, opts) if opts else dest)
    for item in host.get('CapAdd') or []:
        add('--cap-add', item)
    for item in host.get('CapDrop') or []:
        add('--cap-drop', item)
    for item in host.get('SecurityOpt') or []:
        add('--security-opt', item)
    sysctls = host.get('Sysctls') or {}
    for key in sorted(sysctls):
        add('--sysctl', '%s=%s' % (key, sysctls[key]))
    for item in host.get('Ulimits') or []:
        if not isinstance(item, dict) or not item.get('Name'):
            continue
        soft = item.get('Soft')
        hard = item.get('Hard')
        if isinstance(soft, int) and isinstance(hard, int):
            add('--ulimit', '%s=%d:%d' % (item['Name'], soft, hard))
    for item in host.get('Devices') or []:
        if not isinstance(item, dict) or not item.get('PathOnHost'):
            continue
        spec = str(item['PathOnHost'])
        if item.get('PathInContainer'):
            spec += ':' + str(item['PathInContainer'])
        if item.get('CgroupPermissions'):
            spec += ':' + str(item['CgroupPermissions'])
        add('--device', spec)
    for item in host.get('ExtraHosts') or []:
        add('--add-host', item)
    for item in host.get('Dns') or []:
        add('--dns', item)
    for item in host.get('DnsOptions') or []:
        add('--dns-option', item)
    for item in host.get('DnsSearch') or []:
        add('--dns-search', item)
    for item in host.get('GroupAdd') or []:
        add('--group-add', item)
    shm = host.get('ShmSize')
    if isinstance(shm, int) and shm > 0:
        add('--shm-size', shm)
    memory = host.get('Memory')
    if isinstance(memory, int) and memory > 0:
        add('--memory', memory)
    swap = host.get('MemorySwap')
    if isinstance(swap, int) and (swap > 0 or swap == -1):
        add('--memory-swap', swap)
    reservation = host.get('MemoryReservation')
    if isinstance(reservation, int) and reservation > 0:
        add('--memory-reservation', reservation)
    nano = host.get('NanoCpus')
    if isinstance(nano, int) and nano > 0:
        cpus = format(Decimal(nano) / Decimal(1000000000), 'f').rstrip('0').rstrip('.')
        add('--cpus', cpus or '0')
    pids = host.get('PidsLimit')
    if isinstance(pids, int) and pids > 0:
        add('--pids-limit', pids)
    for key, flag in (('CpuShares', '--cpu-shares'), ('CpuQuota', '--cpu-quota'), ('CpuPeriod', '--cpu-period')):
        value = host.get(key)
        if isinstance(value, int) and value > 0:
            add(flag, value)
    for key, flag in (('CpusetCpus', '--cpuset-cpus'), ('CpusetMems', '--cpuset-mems')):
        value = str(host.get(key) or '')
        if value:
            add(flag, value)
    for key, flag in (('PidMode', '--pid'), ('IpcMode', '--ipc'), ('UTSMode', '--uts'),
                      ('UsernsMode', '--userns'), ('CgroupParent', '--cgroup-parent')):
        value = str(host.get(key) or '')
        if value:
            add(flag, value)
    log_config = host.get('LogConfig') or {}
    log_type = str(log_config.get('Type') or '')
    if log_type:
        add('--log-driver', log_type)
        log_opts = log_config.get('Config') or {}
        for key in sorted(log_opts):
            add('--log-opt', '%s=%s' % (key, log_opts[key]))
    stop_signal = str(config.get('StopSignal') or host.get('StopSignal') or '')
    if stop_signal:
        add('--stop-signal', stop_signal)
    stop_timeout = config.get('StopTimeout')
    if isinstance(stop_timeout, bool) or not isinstance(stop_timeout, int):
        stop_timeout = host.get('StopTimeout')
    if isinstance(stop_timeout, int) and not isinstance(stop_timeout, bool) and stop_timeout > 0:
        add('--stop-timeout', stop_timeout)
    return {'container': container, 'args': args, 'command': command, 'env': env,
            'extra_networks': extra_networks}


def _inspect_state(name):
    proc = _docker(['inspect', '--format', '{{json .State}}', '--', name], timeout=15)
    if proc is None or proc.returncode != 0:
        return None
    try:
        data = json.loads(proc.stdout.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _settle_seconds():
    raw = os.environ.get('FUSION_DOCKER_AUTOUPDATE_SETTLE')
    if raw is None:
        return 3.0
    try:
        value = float(raw)
    except ValueError:
        return 3.0
    return max(0.0, min(60.0, value))


def _wait_healthy(name, timeout):
    deadline = time.monotonic() + timeout
    settle = min(_settle_seconds(), float(timeout))
    running_since = None
    last = 'container state unavailable'
    while True:
        state = _inspect_state(name)
        if state is None:
            last = 'container state unavailable'
        else:
            status = str(state.get('Status') or '')
            health = state.get('Health')
            if status in ('exited', 'dead'):
                return False, 'container exited with code %s' % state.get('ExitCode')
            if isinstance(health, dict):
                hstatus = str(health.get('Status') or '')
                if hstatus == 'unhealthy':
                    return False, 'healthcheck reported unhealthy'
                if hstatus == 'healthy':
                    return True, 'healthcheck healthy'
                last = 'healthcheck %s' % (hstatus or 'pending')
            elif status == 'running':
                now = time.monotonic()
                if running_since is None:
                    running_since = now
                if now - running_since >= settle:
                    return True, 'container running stably'
                last = 'waiting for container to stabilize'
            else:
                running_since = None
                last = 'container state %s' % (status or 'unknown')
        if time.monotonic() >= deadline:
            return False, last
        time.sleep(0.2)


def _replace_container(name, plan, image):
    args = ['create', '--name', name]
    with tempfile.TemporaryDirectory(prefix='fb-autoupdate-') as tmp:
        if plan['env']:
            env_path = os.path.join(tmp, 'env')
            fd = os.open(env_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                for line in plan['env']:
                    stream.write(line + '\n')
            args.extend(['--env-file', env_path])
        args.extend(plan['args'])
        args.append(image)
        args.extend(plan['command'])
        proc = _docker(args, timeout=120)
        if proc is None:
            return 'docker create timed out'
        if proc.returncode != 0:
            return 'docker create failed: ' + (_first_line(proc.stderr) or ('exit code %d' % proc.returncode))
    for net in plan['extra_networks']:
        net_name = net['name']
        connect = ['network', 'connect']
        if net.get('ipv4'):
            connect.extend(['--ip', net['ipv4']])
        if net.get('ipv6'):
            connect.extend(['--ip6', net['ipv6']])
        for item in net.get('link_local') or []:
            connect.extend(['--link-local-ip', item])
        for alias in net.get('aliases') or []:
            connect.extend(['--alias', alias])
        connect.extend([net_name, name])
        proc = _docker(connect, timeout=60)
        if proc is None:
            return 'docker network connect timed out for ' + net_name
        if proc.returncode != 0:
            return 'docker network connect failed for ' + net_name
    proc = _docker(['start', name], timeout=120)
    if proc is None:
        return 'docker start timed out'
    if proc.returncode != 0:
        return 'docker start failed: ' + (_first_line(proc.stderr) or ('exit code %d' % proc.returncode))
    return None


def _rollback(name, old_name):
    errors = []
    proc = _docker(['rm', '-f', name], timeout=120)
    if proc is None:
        errors.append('timed out removing failed container')
    proc = _docker(['rename', old_name, name], timeout=60)
    if proc is None or proc.returncode != 0:
        errors.append('could not rename previous container back')
        return errors
    proc = _docker(['start', name], timeout=120)
    if proc is None or proc.returncode != 0:
        errors.append('could not restart previous container')
    return errors


def _entry_base(entry):
    return {'container': entry['container'], 'image': entry['image'], 'status': 'skipped', 'reason': '',
            'old_digest': entry.get('local_digest'), 'new_digest': entry.get('remote_digest'),
            'old_image_id': None, 'new_image_id': None, 'old_container': None}


def _process_entry(entry, base, dry_run, health_timeout):
    name = entry['container']
    image = entry['image']
    meta = _inspect_container(name)
    old_image_id = str(meta.get('Image') or '')
    base['old_image_id'] = old_image_id or None
    try:
        plan = _build_plan(meta, _image_healthcheck(old_image_id))
    except SkipError as error:
        return dict(base, status='skipped', reason=str(error))
    if dry_run:
        return dict(base, status='planned', reason='would pull and recreate from ' + image)
    pull = _docker(['pull', image], timeout=300)
    if pull is None:
        return dict(base, status='failed', reason='docker pull timed out')
    if pull.returncode != 0:
        detail = _first_line(pull.stderr) or _first_line(pull.stdout) or ('exit code %d' % pull.returncode)
        return dict(base, status='failed', reason='docker pull failed: ' + detail)
    proc = _docker(['image', 'inspect', '--format', '{{.Id}}', '--', image], timeout=30)
    new_image_id = ''
    if proc is not None and proc.returncode == 0:
        new_image_id = proc.stdout.decode('utf-8', 'replace').strip()
    if not new_image_id:
        return dict(base, status='failed', reason='could not verify pulled image')
    base['new_image_id'] = new_image_id
    if new_image_id == base['old_image_id']:
        return dict(base, status='skipped', reason='image unchanged after pull')
    old_name = '%s-fb-old-%s-%s' % (name, time.strftime('%Y%m%d%H%M%S'), secrets.token_hex(3))
    base['old_container'] = old_name
    proc = _docker(['stop', name], timeout=120)
    if proc is None or proc.returncode != 0:
        _docker(['start', name], timeout=60)
        return dict(base, status='failed', reason='failed to stop container; original left in place')
    proc = _docker(['rename', name, old_name], timeout=60)
    if proc is None or proc.returncode != 0:
        _docker(['start', name], timeout=60)
        return dict(base, status='failed', reason='failed to rename container; original restarted')
    failure = None
    detail = ''
    try:
        failure = _replace_container(name, plan, image)
        if failure is None:
            ok, detail = _wait_healthy(name, health_timeout)
            if not ok:
                failure = detail
    except Exception as error:  # noqa: BLE001 - any failure after rename must roll back
        failure = 'unexpected error: %s' % error
    if failure is None:
        cleaned = _docker(['rm', '-f', old_name], timeout=120)
        reason = 'recreated; ' + detail
        if cleaned is None or cleaned.returncode != 0:
            reason += '; warning: previous container %s not removed' % old_name
        return dict(base, status='updated', reason=reason)
    try:
        errors = _rollback(name, old_name)
    except Exception as error:  # noqa: BLE001
        errors = ['rollback error: %s' % error]
    if errors:
        return dict(base, status='failed', reason='%s; rollback failed: %s' % (failure, '; '.join(errors)))
    return dict(base, status='rolled_back', reason=failure)


def auto_update(targets=(), dry_run=False, timeout=30, health_timeout=60, notify=True):
    lock = None
    try:
        if not dry_run:
            lock = _acquire_lock(_paths()['dir'] / 'lock')
        report = check(targets, timeout=timeout)
        summary = {'total': 0, 'updated': 0, 'rolled_back': 0, 'skipped': 0, 'failed': 0, 'planned': 0}
        results = []
        for entry in report['results']:
            base = _entry_base(entry)
            if entry['status'] != 'outdated':
                if entry['status'] == 'current':
                    base['reason'] = 'image is up to date'
                elif entry['status'] == 'pinned':
                    base['reason'] = 'image reference pinned by digest'
                else:
                    base['reason'] = entry.get('reason') or 'uncheckable'
                outcome = base
            else:
                try:
                    outcome = _process_entry(entry, base, dry_run, health_timeout)
                except CheckError as error:
                    outcome = dict(base, status='failed', reason=str(error))
                except Exception as error:  # noqa: BLE001
                    outcome = dict(base, status='failed', reason='unexpected error: %s' % error)
            results.append(outcome)
            summary[outcome['status']] += 1
        summary['total'] = len(results)
        payload = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'auto-update',
                   'dry_run': bool(dry_run), 'generated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                   'results': results, 'summary': summary, 'notify': None}
        if notify and not dry_run and (summary['failed'] or summary['rolled_back']):
            try:
                bad = [item for item in results if item['status'] in ('rolled_back', 'failed')]
                lines = []
                for item in bad[:10]:
                    reason = str(item.get('reason') or '')
                    if len(reason) > 160:
                        reason = reason[:157] + '...'
                    lines.append('%s [%s]: %s' % (item['container'], item['status'], reason))
                if len(bad) > 10:
                    lines.append('... and %d more' % (len(bad) - 10))
                body = ('summary: updated=%d rolled_back=%d failed=%d skipped=%d\n' % (
                    summary['updated'], summary['rolled_back'], summary['failed'], summary['skipped'])
                ) + '\n'.join(lines)
                payload['notify'] = ops_notify.notify_event('Docker auto-update needs attention', body)
            except Exception:  # noqa: BLE001 - notification failure never aborts the update report
                payload['notify'] = None
        state_file = None
        if not dry_run:
            try:
                target = _paths()['dir'] / 'last.json'
                _atomic_write(target, json.dumps(payload, ensure_ascii=False, sort_keys=True) + '\n', 0o600)
                state_file = str(target)
            except OSError:
                state_file = None
        payload['state_file'] = state_file
        return payload
    finally:
        if lock is not None:
            lock.close()


def _auto_detail(item):
    if item['status'] == 'updated':
        return item.get('reason') or 'recreated'
    if item['status'] == 'rolled_back':
        return 'rolled back: ' + (item.get('reason') or 'health check failed')
    return item.get('reason') or ''


def _print_auto_report(report):
    results = report['results']
    if not results:
        print('No running containers found.')
        return
    widths = [max([len('CONTAINER')] + [len(item['container']) for item in results]),
              max([len('IMAGE')] + [len(item['image']) for item in results])]
    print('%-*s  %-*s  %-11s %s' % (widths[0], 'CONTAINER', widths[1], 'IMAGE', 'STATUS', 'DETAIL'))
    for item in results:
        print('%-*s  %-*s  %-11s %s' % (widths[0], item['container'], widths[1], item['image'],
                                         item['status'], _auto_detail(item)))
    summary = report['summary']
    print('summary: total=%d updated=%d rolled_back=%d skipped=%d failed=%d planned=%d' % (
        summary['total'], summary['updated'], summary['rolled_back'], summary['skipped'],
        summary['failed'], summary['planned']))
    if report.get('dry_run'):
        print('dry run: no changes applied')


def _schedule_script(paths):
    return '\n'.join([
        '#!/bin/bash',
        'set +x',
        'FUSION_BIN="${FUSION_BIN:-/usr/local/bin/fusionbox}"',
        'LOG=' + shlex.quote(str(paths['log'])),
        'LOCK=' + shlex.quote(str(paths['schedule_lock'])),
        'mkdir -p "$(dirname "$LOG")" "$(dirname "$LOCK")" 2>/dev/null || true',
        'touch "$LOG" 2>/dev/null',
        'log_size=$(stat -c%s "$LOG" 2>/dev/null || echo 0)',
        'if [[ "$log_size" =~ ^[0-9]+$ ]] && [[ "$log_size" -gt 1048576 ]]; then',
        '  tail -n 500 "$LOG" > "$LOG.tmp" 2>/dev/null && mv "$LOG.tmp" "$LOG" 2>/dev/null',
        'fi',
        'exec 9>"$LOCK"',
        'flock -n 9 || exit 0',
        "[[ -x \"$FUSION_BIN\" ]] || { echo \"[$(date '+%Y-%m-%d %H:%M:%S')] fusionbox binary not executable: $FUSION_BIN\" >> \"$LOG\"; exit 1; }",
        '"$FUSION_BIN" panels docker auto-update --json >> "$LOG" 2>&1',
        '',
    ])


def _schedule_install(hour):
    if not isinstance(hour, int) or isinstance(hour, bool) or not 0 <= hour <= 23:
        raise CheckError('invalid --hour value')
    paths = _paths()
    try:
        _atomic_write(paths['script'], _schedule_script(paths), 0o755)
        cron = ('# FusionBox scheduled Docker auto-update (daily pull/recreate with automatic rollback)\n'
                'SHELL=/bin/bash\n'
                'PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin\n'
                '0 %d * * * root %s >/dev/null 2>&1\n' % (hour, paths['script']))
        _atomic_write(paths['cron'], cron, 0o644)
        state = {'schema_version': 1, 'tool': 'fusionbox', 'hour': hour,
                 'script': str(paths['script']), 'cron': str(paths['cron']), 'log': str(paths['log'])}
        _atomic_write(paths['state'], json.dumps(state, ensure_ascii=False, sort_keys=True) + '\n', 0o600)
    except OSError as error:
        raise CheckError('failed to write schedule files: %s' % error)
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'auto-update', 'subaction': 'install',
            'installed': True, 'hour': hour, 'script': str(paths['script']), 'cron': str(paths['cron']),
            'log': str(paths['log'])}


def _schedule_status():
    paths = _paths()
    installed = False
    state = {}
    try:
        if paths['state'].is_file():
            state = json.loads(paths['state'].read_text(encoding='utf-8'))
            installed = bool(paths['script'].is_file() and paths['cron'].is_file())
    except (OSError, ValueError):
        state = {}
        installed = False
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'auto-update', 'subaction': 'status',
            'installed': installed, 'hour': state.get('hour') if installed else None,
            'script': str(paths['script']), 'script_exists': paths['script'].is_file(),
            'cron': str(paths['cron']), 'cron_exists': paths['cron'].is_file(),
            'log': str(paths['log'])}


def _schedule_uninstall():
    paths = _paths()
    removed = []
    for key in ('script', 'cron', 'state'):
        target = paths[key]
        if target.exists():
            try:
                target.unlink()
                removed.append(str(target))
            except OSError:
                raise CheckError('failed to remove ' + str(target))
    return {'schema_version': 1, 'tool': 'fusionbox', 'action': 'auto-update', 'subaction': 'uninstall',
            'installed': False, 'removed': removed}


def _schedule_main(argv):
    parser = argparse.ArgumentParser(prog='fusionbox panels docker auto-update schedule')
    parser.add_argument('action', choices=('install', 'status', 'uninstall'))
    parser.add_argument('--hour', type=int, default=None, help='Daily hour 0-23 (default: 4)')
    parser.add_argument('--json', action='store_true', help='Machine-readable JSON output')
    args = parser.parse_args(argv)
    if args.action != 'install' and args.hour is not None:
        print('--hour applies only to schedule install', file=sys.stderr)
        print(USAGE_SCHEDULE, file=sys.stderr)
        return 2
    if args.hour is not None and not 0 <= args.hour <= 23:
        print('Invalid --hour value (0-23)', file=sys.stderr)
        print(USAGE_SCHEDULE, file=sys.stderr)
        return 2
    try:
        if args.action == 'install':
            result = _schedule_install(4 if args.hour is None else args.hour)
        elif args.action == 'uninstall':
            result = _schedule_uninstall()
        else:
            result = _schedule_status()
    except CheckError as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    elif args.action == 'install':
        print('Docker auto-update cron installed: daily at %02d:00 (%s)' % (result['hour'], result['script']))
    elif args.action == 'uninstall':
        print('Docker auto-update cron uninstalled' + (
            ' (' + ', '.join(result['removed']) + ')' if result['removed'] else ''))
    elif result['installed']:
        print('Docker auto-update cron: installed (daily at %02d:00, script=%s)' % (result['hour'], result['script']))
    else:
        print('Docker auto-update cron: not installed')
    return 0


def _auto_main(argv):
    if argv and argv[0] == 'schedule':
        return _schedule_main(argv[1:])
    parser = argparse.ArgumentParser(prog='fusionbox panels docker auto-update')
    parser.add_argument('containers', nargs='*')
    parser.add_argument('--dry-run', action='store_true',
                        help='List containers that would be updated without changing anything')
    parser.add_argument('--json', action='store_true', help='Machine-readable JSON output')
    parser.add_argument('--timeout', type=int, default=30, help='Registry query timeout in seconds (default: 30)')
    parser.add_argument('--health-timeout', type=int, default=60,
                        help='Health check timeout in seconds (default: 60)')
    parser.add_argument('--no-notify', action='store_true',
                        help='Do not send Webhook/Telegram notifications on rollback/failure')
    args = parser.parse_args(argv)
    if args.timeout < 1 or args.timeout > 600:
        print('Invalid --timeout value (1-600)', file=sys.stderr)
        print(USAGE_AUTO, file=sys.stderr)
        return 2
    if args.health_timeout < 1 or args.health_timeout > 600:
        print('Invalid --health-timeout value (1-600)', file=sys.stderr)
        print(USAGE_AUTO, file=sys.stderr)
        return 2
    try:
        report = auto_update(args.containers, dry_run=args.dry_run, timeout=args.timeout,
                             health_timeout=args.health_timeout, notify=not args.no_notify)
    except UsageError as error:
        print('Error: ' + str(error), file=sys.stderr)
        print(USAGE_AUTO, file=sys.stderr)
        return 2
    except CheckError as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    else:
        _print_auto_report(report)
    summary = report['summary']
    if summary['failed'] or summary['rolled_back']:
        return 1
    return 0


def _check_main(argv=None):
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


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ('auto-update', 'autoupdate', 'update-all'):
        return _auto_main(args[1:])
    return _check_main(args)


if __name__ == '__main__':
    sys.exit(main())
