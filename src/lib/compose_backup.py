"""Opt-in local Compose snapshots. Private metadata may contain secrets; never print it."""
import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import remote_backup as rb
from backup_jobs import atomic
from safe_archive import legacy_member_kind, validate_legacy_member_name

BASE = Path('/var/lib/fusionbox/compose-projects')
OWNER = 'fusionbox-compose-v1'


def docker_preflight():
    """Chinese explanation for missing Docker/Compose, before any docker call.

    Must precede the secret-withholding wrapper: at this point no docker output
    exists yet, so naming the missing dependency cannot leak anything.
    """
    if shutil.which('docker') is None:
        raise ValueError('需要 Docker：未检测到 docker 命令。安装: curl -fsSL https://get.docker.com | sh')
    probe = subprocess.run(['docker', '--host', 'unix:///var/run/docker.sock', 'info'],
                           capture_output=True)
    if probe.returncode:
        raise ValueError('Docker 守护进程不可用。请检查: systemctl status docker')
    probe = subprocess.run(['docker', '--host', 'unix:///var/run/docker.sock', 'compose', 'version'],
                           capture_output=True)
    if probe.returncode:
        raise ValueError('需要 Docker Compose v2。安装: apt-get install -y docker-compose-plugin')


def docker(*args):
    # Never accept an environment-selected remote daemon or alternate socket.
    if os.environ.get('DOCKER_HOST') or os.environ.get('DOCKER_CONTEXT'):
        raise ValueError('Remote/alternate Docker endpoints unsupported')
    result = subprocess.run(['docker', '--host', 'unix:///var/run/docker.sock', *args],
                            capture_output=True)
    if result.returncode:
        raise RuntimeError('Docker operation failed (output withheld to protect secrets)')
    return result.stdout


def js(*args):
    return json.loads(docker(*args))


def docker_input(payload, *args):
    """Run a docker command with stdin (used by database restore); same endpoint refusal as docker()."""
    if os.environ.get('DOCKER_HOST') or os.environ.get('DOCKER_CONTEXT'):
        raise ValueError('Remote/alternate Docker endpoints unsupported')
    result = subprocess.run(['docker', '--host', 'unix:///var/run/docker.sock', *args],
                            input=payload, capture_output=True)
    if result.returncode:
        raise RuntimeError('Docker operation failed (output withheld to protect secrets)')
    return result.stdout


def no_links(path):
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('Symlink path unsupported')


@contextlib.contextmanager
def lock(project):
    import fcntl
    if not re.fullmatch('[a-z0-9][a-z0-9_-]{0,47}', project):
        raise ValueError('Invalid project identity')
    no_links(BASE)
    BASE.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(BASE, 0o700)
    # Global registry lock also prevents two registered projects operating concurrently.
    fd = os.open(BASE / '.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'w') as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('Another Compose operation is active')
        yield BASE / (project + '.json')


def config(record):
    path = Path(record['compose'])
    no_links(path)
    if not path.is_file() or str(path.resolve()) != record['compose']:
        raise ValueError('Compose source moved or unavailable')
    data = js('compose', '-p', record['project'], '-f', str(path), 'config', '--format', 'json')
    services = data.get('services', {})
    if not services:
        raise ValueError('No services')
    for service in services.values():
        if service.get('volumes_from') or service.get('devices') or service.get('privileged') or service.get('configs') or service.get('secrets') or service.get('tmpfs'):
            raise ValueError('Unsupported service storage or privileges')
        for mount in service.get('volumes', []):
            if mount.get('type') != 'volume' or not mount.get('source') or mount.get('volume', {}).get('subpath'):
                raise ValueError('Only named volume mounts supported')
    for volume in data.get('volumes', {}).values():
        if volume.get('external') or volume.get('driver', 'local') != 'local' or volume.get('driver_opts'):
            raise ValueError('External or nonlocal volume unsupported')
    return data


def inspect(record):
    data = config(record)
    project = record['project']
    ids = docker('ps', '-aq', '--filter', 'label=com.docker.compose.project=' + project).decode().split()
    if not ids:
        raise ValueError('Project must already be created')
    containers = js('inspect', *ids)
    root = Path(js('info', '--format', '{{json .DockerRootDir}}'))
    paths = {}
    for logical, definition in data.get('volumes', {}).items():
        name = definition.get('name')
        if not name or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]+', name):
            raise ValueError('Invalid actual volume identity')
        volume = js('volume', 'inspect', name)[0]
        labels = volume.get('Labels') or {}
        if (volume['Driver'] != 'local' or volume.get('Options') or
                labels.get('com.docker.compose.project') != project or
                labels.get('com.docker.compose.volume') != logical):
            raise ValueError('Volume ownership/driver mismatch')
        path = Path(volume['Mountpoint'])
        if path != root / 'volumes' / name / '_data':
            raise ValueError('Unsupported volume mountpoint')
        no_links(path)
        if not path.is_dir():
            raise ValueError('Volume data unavailable locally')
        users = docker('ps', '-aq', '--filter', 'volume=' + name).decode().split()
        if set(users) - set(ids):
            raise ValueError('Volume shared outside registered project')
        paths[name] = path
    for container in containers:
        labels = container['Config'].get('Labels') or {}
        if (labels.get('com.docker.compose.service') not in data['services'] or
                labels.get('com.docker.compose.project.config_files') != record['compose'] or
                labels.get('com.docker.compose.oneoff', 'False').lower() == 'true'):
            raise ValueError('Container Compose identity mismatch')
        if container['HostConfig'].get('AutoRemove'):
            raise ValueError('Auto-remove container unsupported')
        if container['State'].get('Paused') or container['State'].get('Restarting'):
            raise ValueError('Paused/restarting containers unsupported')
        for mount in container.get('Mounts', []):
            if mount['Type'] != 'volume' or mount.get('Name') not in paths:
                raise ValueError('Bind/anonymous/unregistered mount unsupported')
    if not paths:
        raise ValueError('Project has no named data volumes')
    source = Path(record['compose'])
    if any(source == p or p in source.parents or BASE == p or p in BASE.parents for p in paths.values()):
        raise ValueError('Compose source/registry cannot reside inside managed volumes')
    return data, containers, paths


DB_OWNER = 'fusionbox-compose-db-v1'
DB_KINDS = {'postgres': 'postgres', 'postgresql': 'postgres', 'mysql': 'mysql', 'mariadb': 'mysql'}
DB_ITEM_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,62}$')


def db_services(data):
    found = {}
    for name, spec in (data.get('services') or {}).items():
        image = (spec.get('image') or '').split('@')[0]
        base = image.rsplit('/', 1)[-1].split(':')[0].lower()
        kind = DB_KINDS.get(base)
        if kind:
            found[name] = kind
    if not found:
        raise ValueError('No supported database service (postgres / mysql / mariadb) in this project')
    return found


def db_container(project, service):
    ids = docker('ps', '-q',
                 '--filter', 'label=com.docker.compose.project=' + project,
                 '--filter', 'label=com.docker.compose.service=' + service).decode().split()
    if len(ids) != 1:
        raise ValueError('Expected exactly one running container for database service: ' + service)
    info = js('inspect', ids[0])[0]
    labels = info.get('Config', {}).get('Labels') or {}
    state = info.get('State', {})
    if labels.get('com.docker.compose.project') != project or labels.get('com.docker.compose.service') != service:
        raise ValueError('Database container Compose identity mismatch')
    if not state.get('Running') or state.get('Paused') or state.get('Restarting'):
        raise ValueError('Database service must be running: ' + service)
    return ids[0]


def _pg_list_databases(container):
    out = docker('exec', container, 'sh', '-c',
                 'PGPASSWORD="${POSTGRES_PASSWORD:-}" psql -U "${POSTGRES_USER:-postgres}" '
                 '-d postgres -At -c "SELECT datname FROM pg_database WHERE datistemplate = false"')
    names = [line.strip() for line in out.decode().splitlines() if line.strip()]
    # 只排除模板库；`postgres` 库保留（没设 POSTGRES_DB 时应用默认用它存数据）
    return [name for name in names if name not in ('template0', 'template1')]


def _db_dump_items(container, kind):
    if kind == 'postgres':
        names = _pg_list_databases(container)
        if not names:
            raise ValueError('No user databases found in postgres service')
        dumps = {}
        for name in names:
            if not DB_ITEM_RE.fullmatch(name):
                raise ValueError('Unsupported database name: ' + name)
            payload = docker('exec', container, 'sh', '-c',
                             'PGPASSWORD="${POSTGRES_PASSWORD:-}" pg_dump --clean --if-exists '
                             '-U "${POSTGRES_USER:-postgres}" -d ' + name)
            if not payload or not payload.strip():
                raise RuntimeError('Database dump was empty for database: ' + name)
            dumps[name] = payload
        return dumps
    payload = docker('exec', container, 'sh', '-c',
                     'export MYSQL_PWD="${MYSQL_ROOT_PASSWORD:-${MARIADB_ROOT_PASSWORD:-}}"; '
                     'bin="$(command -v mysqldump || command -v mariadb-dump)" || exit 1; '
                     '"$bin" -uroot --all-databases --single-transaction --routines --triggers --events --skip-lock-tables')
    if not payload or not payload.strip():
        raise RuntimeError('Database dump was empty for mysql service')
    return {'all': payload}


def db_dump(project, services):
    return {service: _db_dump_items(db_container(project, service), kind)
            for service, kind in services.items()}


def db_package(destination, record, services, dumps):
    destination = Path(destination)
    no_links(destination)
    if destination.exists():
        raise ValueError('Backup destination exists')
    if set(dumps) != set(services):
        raise ValueError('Dump set does not match project services')
    files = {}
    for service in services:
        for item, payload in (dumps.get(service) or {}).items():
            if not DB_ITEM_RE.fullmatch(item):
                raise ValueError('Invalid database dump item name: ' + str(item))
            files['dumps/' + service + '/' + item + '.sql'] = payload
    if not files:
        raise ValueError('No database dumps to package')
    destination.parent.mkdir(parents=True, exist_ok=True)
    hashes = {name: hashlib.sha256(payload).hexdigest() for name, payload in files.items()}
    manifest = json.dumps({'owner': DB_OWNER, 'project': record['project'], 'services': services,
                           'files': sorted(files), 'sha256': hashes}, sort_keys=True).encode()
    with tempfile.TemporaryDirectory(prefix='.compose-db-', dir=destination.parent) as stage:
        final = Path(stage) / 'archive.tar.gz'
        members = [('manifest.json', manifest)] + sorted(files.items())
        with tarfile.open(final, 'w:gz') as out:
            for member, payload in members:
                info = tarfile.TarInfo(member)
                info.size, info.mode = len(payload), 0o600
                out.addfile(info, io.BytesIO(payload))
        os.chmod(final, 0o600)
        db_verify(final, record, services)
        os.link(final, destination)


def db_verify(source, record, services):
    import gzip
    with gzip.open(source, 'rb') as stream:
        while stream.read(1024 * 1024):
            pass
    with tarfile.open(source, 'r:gz') as archive:
        names = set()
        for member in archive.getmembers():
            kind = legacy_member_kind(member)
            clean, problem = validate_legacy_member_name(member.name, kind)
            if kind != 'file' or problem or clean != member.name or member.name in names:
                raise ValueError('Unsafe database dump archive member')
            names.add(member.name)
        if 'manifest.json' not in names:
            raise ValueError('Missing database dump manifest')
        manifest = json.loads(archive.extractfile('manifest.json').read())
        if manifest.get('owner') != DB_OWNER or manifest.get('project') != record['project']:
            raise ValueError('Unknown database dump manifest')
        if manifest.get('services') != services:
            raise ValueError('Database dump services do not match current project')
        files = manifest.get('files')
        hashes = manifest.get('sha256')
        if not isinstance(files, list) or not isinstance(hashes, dict) or set(files) != set(hashes):
            raise ValueError('Invalid database dump manifest')
        if names != {'manifest.json', *files}:
            raise ValueError('Unexpected database dump archive members')
        for name in files:
            m = re.fullmatch(r'dumps/([a-z0-9_-]+)/([A-Za-z0-9_]+)\.sql', name)
            if not m or m.group(1) not in services:
                raise ValueError('Unexpected database dump file: ' + name)
        actual = {name: hashlib.sha256(archive.extractfile(name).read()).hexdigest() for name in files}
        if actual != hashes:
            raise ValueError('Database dump checksum mismatch')
    return True


def _db_restore_apply(kind, item, payload, container):
    if kind == 'postgres':
        cmd = ('PGPASSWORD="${POSTGRES_PASSWORD:-}" psql -U "${POSTGRES_USER:-postgres}" '
               '-d postgres -At -c "SELECT 1 FROM pg_database WHERE datname=\'' + item + '\'" | grep -q 1 || '
               'PGPASSWORD="${POSTGRES_PASSWORD:-}" createdb -U "${POSTGRES_USER:-postgres}" "' + item + '"; '
               'PGPASSWORD="${POSTGRES_PASSWORD:-}" psql -U "${POSTGRES_USER:-postgres}" '
               '-d "' + item + '" -v ON_ERROR_STOP=1 -q')
    else:
        cmd = ('export MYSQL_PWD="${MYSQL_ROOT_PASSWORD:-${MARIADB_ROOT_PASSWORD:-}}"; '
               'bin="$(command -v mysql || command -v mariadb)" || exit 1; "$bin" -uroot')
    docker_input(payload, 'exec', '-i', container, 'sh', '-c', cmd)


def _remote_upload(local_path, remote_dir):
    target = rb.remote_in_dir(remote_dir, local_path)
    try:
        info = rb.push_file(local_path, target)
    except rb.RemoteBackupError as error:
        raise ValueError('Remote upload failed (local archive kept at %s): %s' % (
            Path(local_path).absolute(), error)) from None
    print('Remote copy verified:', info['remote'], '(%d bytes)' % info['size'])


def operate_db(project, action, filename, accepted, remote=None):
    if not accepted:
        raise ValueError('Explicit online-dump or database-restore confirmation required')
    if action == 'dbdump':
        with lock(project) as registry:
            record = load(registry, project)
            services = db_services(config(record))
            db_package(filename, record, services, db_dump(project, services))
        print('Database dump completed; services kept running')
        if remote is not None:
            _remote_upload(filename, remote)
        return
    with lock(project) as registry:
        record = load(registry, project)
        services = db_services(config(record))
        with tempfile.TemporaryDirectory(prefix='.db-restore-', dir=BASE) as stage:
            source = Path(stage) / 'input.tar.gz'
            shutil.copyfile(filename, source)
            db_verify(source, record, services)
            with tarfile.open(source, 'r:gz') as archive:
                manifest = json.loads(archive.extractfile('manifest.json').read())
                for service, kind in services.items():
                    container = db_container(project, service)
                    for name in manifest['files']:
                        m = re.fullmatch(r'dumps/([a-z0-9_-]+)/([A-Za-z0-9_]+)\.sql', name)
                        if not m or m.group(1) != service:
                            continue
                        _db_restore_apply(kind, m.group(2), archive.extractfile(name).read(), container)
    print('Database restore completed; services kept running')


def register(project, compose, accepted):
    if not accepted:
        raise ValueError('Explicit project ownership/import confirmation required')
    path = Path(compose).absolute()
    no_links(path)
    record = {'owner': OWNER, 'project': project, 'compose': str(path.resolve())}
    with lock(project) as destination:
        if destination.exists() or destination.is_symlink():
            raise ValueError('Project already registered')
        inspect(record)
        atomic(destination, json.dumps(record) + '\n')
    print('Registered project:', project)


def load(path, project):
    no_links(path)
    record = json.loads(path.read_text())
    if record.get('owner') != OWNER or record.get('project') != project:
        raise ValueError('Unknown registry ownership')
    return record


@contextlib.contextmanager
def stopped(containers):
    running = [c['Id'] for c in containers if c['State']['Running']]
    recovery = {'restart_safe': True}
    try:
        # finally also covers partially successful stop commands.
        for identity in running:
            docker('stop', identity)
        # A successful stop command alone is insufficient if another actor restarts it.
        if running and any(c['State']['Running'] for c in js('inspect', *running)):
            raise RuntimeError('Project writers did not remain stopped')
        yield recovery
    finally:
        failures = []
        for identity in running if recovery['restart_safe'] else []:
            try:
                docker('start', identity)
            except Exception:
                failures.append(identity)
        if failures:
            raise RuntimeError(f'Original container restart failed for {len(failures)} of {len(running)} containers; project may be partially running; manual intervention required; inspect registry safety archives after restore')


def sha(stream):
    result = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b''):
        result.update(block)
    return result.hexdigest()


def package(destination, record, data, containers, paths):
    destination = Path(destination)
    no_links(destination)
    if destination.exists():
        raise ValueError('Backup destination exists')
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.compose-', dir=destination.parent)
    os.close(fd)
    try:
        with tarfile.open(name, 'w:gz', dereference=False) as out:
            payloads = {'compose.yaml': Path(record['compose']).read_bytes(),
                        'metadata.json': json.dumps({'record': record, 'resolved': data, 'containers': containers}).encode()}
            for member, payload in payloads.items():
                info = tarfile.TarInfo(member)
                info.size, info.mode = len(payload), 0o600
                out.addfile(info, io.BytesIO(payload))
            for volume, path in paths.items():
                out.add(path, arcname='volumes/' + volume)
        with tarfile.open(name, 'r:gz') as source:
            hashes = {m.name: sha(source.extractfile(m)) for m in source.getmembers() if m.isfile()}
        # Repack with manifest; only private temporary paths are used.
        with tempfile.TemporaryDirectory(prefix='.compose-manifest-', dir=destination.parent) as stage:
            final = Path(stage) / 'archive'
            with tarfile.open(name, 'r:gz') as source, tarfile.open(final, 'w:gz') as out:
                for member in source.getmembers():
                    out.addfile(member, source.extractfile(member) if member.isfile() else None)
                payload = json.dumps({'owner': OWNER, 'sha256': hashes}).encode()
                info = tarfile.TarInfo('manifest.json')
                info.size, info.mode = len(payload), 0o600
                out.addfile(info, io.BytesIO(payload))
            os.chmod(final, 0o600)
            verify(final, record, data, paths)
            os.link(final, destination)
    finally:
        os.unlink(name)


def verify(source, record, data, paths):
    import gzip
    with gzip.open(source, 'rb') as stream:
        while stream.read(1024 * 1024):
            pass
    with tarfile.open(source, 'r:gz') as archive:
        names = set()
        for member in archive.getmembers():
            kind = legacy_member_kind(member)
            clean, problem = validate_legacy_member_name(member.name, kind)
            if kind not in ('file', 'directory') or problem or clean != member.name or member.name in names:
                raise ValueError('Unsafe archive member')
            names.add(member.name)
            if member.name not in ('compose.yaml', 'metadata.json', 'manifest.json'):
                if not any(member.name == 'volumes/' + n or member.name.startswith('volumes/' + n + '/') for n in paths):
                    raise ValueError('Unknown archive volume')
        manifest = json.load(archive.extractfile('manifest.json'))
        if manifest.get('owner') != OWNER:
            raise ValueError('Unknown manifest')
        actual = {m.name: sha(archive.extractfile(m)) for m in archive.getmembers() if m.isfile() and m.name != 'manifest.json'}
        if actual != manifest.get('sha256'):
            raise ValueError('Archive checksum mismatch')
        metadata = json.load(archive.extractfile('metadata.json'))
        if metadata['record'] != record or metadata['resolved'] != data:
            raise ValueError('Restore requires unchanged registered project/configuration')
        if archive.extractfile('compose.yaml').read() != Path(record['compose']).read_bytes():
            raise ValueError('Compose source changed since backup')
        for name in paths:
            if not archive.getmember('volumes/' + name).isdir():
                raise ValueError('Missing volume root')
    return True


def apply(source, paths):
    # Called only with a verified, private copy and stopped registered writers.
    with tarfile.open(source, 'r:gz') as archive:
        for name, target in paths.items():
            for child in target.iterdir():
                if child.is_dir() and not child.is_symlink():
                    shutil.rmtree(child)
                else:
                    child.unlink()
            prefix = 'volumes/' + name
            directories = []
            for member in archive.getmembers():
                if member.name != prefix and not member.name.startswith(prefix + '/'):
                    continue
                path = target / str(PurePosixPath(member.name).relative_to(prefix))
                if member.isdir():
                    path.mkdir(parents=True, exist_ok=True)
                    directories.append((path, member))
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with archive.extractfile(member) as src, path.open('xb') as dst:
                        shutil.copyfileobj(src, dst)
                    os.chown(path, member.uid, member.gid)
                    os.chmod(path, member.mode & 0o777)
            for path, member in reversed(directories):
                os.chown(path, member.uid, member.gid)
                os.chmod(path, member.mode & 0o777)


def operate(project, action, filename, accepted, remote=None):
    if not accepted:
        raise ValueError('Explicit downtime and stopped external writers confirmation required')
    with lock(project) as registry:
        record = load(registry, project)
        data, containers, paths = inspect(record)
        destination = Path(filename).absolute()
        no_links(destination)
        if any(destination == p or p in destination.parents for p in paths.values()):
            raise ValueError('Archive cannot reside inside managed volume')
        if action == 'backup':
            with stopped(containers):
                package(filename, record, data, containers, paths)
        else:
            # Freeze the input before verification to prevent changing an archive mid-restore.
            with tempfile.TemporaryDirectory(prefix='.restore-', dir=BASE) as stage:
                source = Path(stage) / 'input.tar.gz'
                shutil.copyfile(filename, source)
                verify(source, record, data, paths)
                safety = BASE / (project + '-safety-' + Path(stage).name + '.tar.gz')
                with stopped(containers) as recovery:
                    package(safety, record, data, containers, paths)
                    print('Safety archive retained:', safety)
                    recovery['restart_safe'] = False
                    try:
                        apply(source, paths)
                    except BaseException:
                        try:
                            apply(safety, paths)
                        except BaseException:
                            raise RuntimeError('Restore AND rollback failed; project left stopped; manual intervention required; safety archive retained: ' + str(safety)) from None
                        recovery['restart_safe'] = True
                        raise RuntimeError('Restore failed; original data rolled back; safety archive retained: ' + str(safety)) from None
                    recovery['restart_safe'] = True
    print(action.capitalize() + ' completed; original running state restored')
    if action == 'backup' and remote is not None:
        _remote_upload(filename, remote)


HELP_TEXT = """受管 Compose 备份 / 恢复

用法: fusionbox panels compose-backup <操作> <项目名> <路径> [选项]

操作:
  register <项目名> <compose 文件>   注册受管项目（需 --confirm-owned-import）
  backup   <项目名> <归档路径>        备份（需 --confirm-stop-writers）
  restore  <项目名> <归档路径>        恢复（需 --confirm-stop-writers）
  dbdump   <项目名> <归档路径>        数据库逻辑转储（postgres/mysql/mariadb，需 --confirm-online-dump）
  dbrestore <项目名> <归档路径>       从逻辑转储恢复（需 --confirm-db-restore）
  选项: --remote <remote:目录>       backup/dbdump 完成后上传到 rclone remote 目录并校验大小；
                                     上传失败时本地归档保留并返回非零（远端用 cloud-backup 管理）
        --from-remote <remote:文件>   restore/dbrestore 直接从 rclone remote 拉取归档（与本地路径二选一）

说明: 私有元数据可能包含密钥，错误输出不会打印 Docker 原始内容。
      dbdump 使用数据库原生在线转储（PostgreSQL 快照 / MySQL single-transaction），不停止写入；
      dbrestore 会覆盖同名对象，要求数据库服务运行中。
示例: fusionbox panels compose-backup register myapp /opt/myapp/compose.yml --confirm-owned-import
"""


class _ChineseArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print('参数有误: ' + message, file=sys.stderr)
        print(HELP_TEXT, file=sys.stderr)
        raise SystemExit(2)


def main(argv=None):
    os.umask(0o077)
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ('help', '--help', '-h'):
        print(HELP_TEXT)
        return
    parser = _ChineseArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('register', 'backup', 'restore', 'dbdump', 'dbrestore'))
    parser.add_argument('project')
    parser.add_argument('path', nargs='?', help='Compose file for register; archive path otherwise')
    parser.add_argument('--confirm-owned-import', action='store_true')
    parser.add_argument('--confirm-stop-writers', action='store_true')
    parser.add_argument('--confirm-online-dump', action='store_true')
    parser.add_argument('--confirm-db-restore', action='store_true')
    parser.add_argument('--remote', metavar='remote:path', help='Upload backup/dbdump archive to an rclone remote directory')
    parser.add_argument('--from-remote', metavar='remote:path', help='Restore/dbrestore directly from an rclone remote archive')
    args = parser.parse_args(argv)

    def fail(message):
        print('参数有误: ' + message, file=sys.stderr)
        print(HELP_TEXT, file=sys.stderr)
        raise SystemExit(2)

    if args.action in ('register', 'backup', 'dbdump'):
        if not args.path:
            fail('%s 需要路径参数' % args.action)
        if args.from_remote is not None:
            fail('--from-remote 仅支持 restore / dbrestore')
    else:
        if args.path is None and args.from_remote is None:
            fail('restore/dbrestore 需要本地归档路径或 --from-remote <remote:文件>')
        if args.path is not None and args.from_remote is not None:
            fail('本地归档路径与 --from-remote 不能同时使用')
        if args.from_remote is not None:
            try:
                rb.validate_remote(args.from_remote)
            except ValueError as error:
                fail('--from-remote %s' % error)
    if args.remote is not None:
        if args.action not in ('backup', 'dbdump'):
            fail('--remote 仅支持 backup / dbdump')
        try:
            rb.validate_remote(args.remote, directory=True)
        except ValueError as error:
            fail('--remote %s' % error)
    docker_preflight()
    if args.from_remote is not None:
        with tempfile.TemporaryDirectory(prefix='.remote-restore-') as stage:
            local_archive = Path(stage) / 'remote-archive.tar.gz'
            try:
                rb.pull_file(args.from_remote, str(local_archive))
            except rb.RemoteBackupError as error:
                raise ValueError('Remote download failed: %s' % error) from None
            print('Remote archive downloaded:', args.from_remote)
            if args.action == 'restore':
                operate(args.project, 'restore', str(local_archive), args.confirm_stop_writers)
            else:
                operate_db(args.project, 'dbrestore', str(local_archive), args.confirm_db_restore)
        return
    if args.action == 'register':
        register(args.project, args.path, args.confirm_owned_import)
    elif args.action == 'dbdump':
        operate_db(args.project, args.action, args.path, args.confirm_online_dump, remote=args.remote)
    elif args.action == 'dbrestore':
        operate_db(args.project, args.action, args.path, args.confirm_db_restore)
    else:
        operate(args.project, args.action, args.path, args.confirm_stop_writers, remote=args.remote)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print('Compose operation failed:', error, file=sys.stderr)
        sys.exit(1)
