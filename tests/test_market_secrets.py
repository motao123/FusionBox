#!/usr/bin/env python3
"""安装时机密机制：合法/非法矩阵 + 生成/落盘/按服务隔离/compose 接线。

纯静态（不碰 Docker）：直接调用 market_catalog.parse / market_apps 内部函数。
"""
import base64
import io
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src' / 'lib'))
import market_catalog as mc  # noqa: E402
import market_apps as ma  # noqa: E402

PASS = FAIL = 0


def ok(name):
    global PASS
    PASS += 1
    print('PASS  ' + name)


def bad(name, detail=''):
    global FAIL
    FAIL += 1
    print('FAIL  ' + name + (('  <- ' + detail) if detail else ''))


def svc(sid='app', **over):
    base = dict(id=sid, image='nginx@sha256:' + '0' * 64, ports=[], volumes=[], binds=[],
                devices=[], network_mode='bridge', docker_socket=False, memory='64m',
                cpus='0.50', pids_limit=64, health=['CMD', 'true'], health_retries=5)
    base.update(over)
    return base


def app(services=None, **over):
    entry = dict(id='demo', name='Demo', description='demo', revoked=False, high_privilege=False,
                 domain=False, bytes=1024, nas_path=False,
                 services=services if services is not None else [svc()])
    entry.update(over)
    return dict(schema_version=1, catalog_id='builtin-v2', revision='a' * 7, apps=[entry])


def parse_ok(name, doc):
    try:
        out = mc.parse(json.dumps(doc))
        ok(name)
        return out['apps']['demo']
    except Exception as exc:  # noqa: BLE001
        bad(name, repr(exc))
        return None


def parse_reject(name, doc):
    try:
        mc.parse(json.dumps(doc))
        bad(name, 'accepted but should be rejected')
    except ValueError:
        ok(name)


SEC = {'name': 'MASTER_KEY', 'bytes': 32}
DBPW = {'name': 'DB_PASSWORD', 'bytes': 32, 'template': 'postgresql://u:{MASTER_KEY}@db:5432/x'}

# ---------- 合法形态 ----------
parse_ok('合法：secrets + secret_env=true', app(secrets=[SEC], services=[svc(secret_env=True)]))
parse_ok('合法：secret_env 为名单（只给部分机密）',
         app(secrets=[SEC, DBPW], services=[svc(secret_env=['DB_PASSWORD'])]))
parse_ok('合法：两个服务各自标记（互不影响）',
         app(secrets=[SEC, DBPW], services=[svc('db', secret_env=['DB_PASSWORD']),
                                            svc('app', secret_env=True)]))
parse_ok('合法：bytes 边界 16', app(secrets=[{'name': 'A', 'bytes': 16}], services=[svc(secret_env=True)]))
parse_ok('合法：bytes 边界 64', app(secrets=[{'name': 'A', 'bytes': 64}], services=[svc(secret_env=True)]))
parse_ok('合法：带 prefix', app(secrets=[{'name': 'A', 'bytes': 16, 'prefix': 'sk-'}],
                             services=[svc(secret_env=True)]))
parse_ok('合法：encoding=base64', app(secrets=[{'name': 'A', 'bytes': 32, 'encoding': 'base64'}],
                                 services=[svc(secret_env=True)]))
parse_ok('合法：encoding=hex', app(secrets=[{'name': 'A', 'bytes': 32, 'encoding': 'hex'}],
                              services=[svc(secret_env=True)]))
parse_ok('合法：prefix 含冒号（base64: 这类格式标记）',
         app(secrets=[{'name': 'A', 'bytes': 32, 'encoding': 'base64', 'prefix': 'base64:'}],
             services=[svc(secret_env=True)]))

# ---------- 非法形态 ----------
parse_reject('拒绝：template 引用未知名',
             app(secrets=[{'name': 'A', 'bytes': 32, 'template': 'x{NOPE}'}], services=[svc(secret_env=True)]))
parse_reject('拒绝：template 引用另一 template（环/顺序歧义）',
             app(secrets=[{'name': 'A', 'bytes': 32, 'template': 'x{B}'},
                          {'name': 'B', 'bytes': 32, 'template': 'y{A}'}], services=[svc(secret_env=True)]))
parse_reject('拒绝：template 无引用',
             app(secrets=[{'name': 'A', 'bytes': 32, 'template': 'static'}], services=[svc(secret_env=True)]))
parse_reject('拒绝：bytes 15', app(secrets=[{'name': 'A', 'bytes': 15}], services=[svc(secret_env=True)]))
parse_reject('拒绝：bytes 65', app(secrets=[{'name': 'A', 'bytes': 65}], services=[svc(secret_env=True)]))
parse_reject('拒绝：重名', app(secrets=[{'name': 'A', 'bytes': 32}, {'name': 'A', 'bytes': 32}],
                            services=[svc(secret_env=True)]))
parse_reject('拒绝：非法名（数字开头）', app(secrets=[{'name': '1BAD', 'bytes': 32}], services=[svc(secret_env=True)]))
parse_reject('拒绝：非法名（含短横线）', app(secrets=[{'name': 'BAD-N', 'bytes': 32}], services=[svc(secret_env=True)]))
parse_reject('拒绝：prefix 含空格', app(secrets=[{'name': 'A', 'bytes': 32, 'prefix': 'a b'}],
                                     services=[svc(secret_env=True)]))
parse_reject('拒绝：未知字段', app(secrets=[{'name': 'A', 'bytes': 32, 'x': 1}], services=[svc(secret_env=True)]))
parse_reject('拒绝：有 secrets 但无服务标记', app(secrets=[SEC]))
parse_reject('拒绝：服务标记但无 secrets', app(services=[svc(secret_env=True)]))
parse_reject('拒绝：secret_env 非法类型', app(secrets=[SEC], services=[svc(secret_env='yes')]))
parse_reject('拒绝：secret_env 空名单', app(secrets=[SEC], services=[svc(secret_env=[])]))
parse_reject('拒绝：secret_env 名单引用未声明的机密',
             app(secrets=[SEC], services=[svc(secret_env=['NOPE'])]))
parse_reject('拒绝：secret_env 名单重名', app(secrets=[SEC], services=[svc(secret_env=['MASTER_KEY', 'MASTER_KEY'])]))
parse_reject('拒绝：secrets 空列表', app(secrets=[], services=[svc(secret_env=True)]))
parse_reject('拒绝：secrets 非列表', app(secrets={}, services=[svc(secret_env=True)]))
parse_reject('拒绝：未知 encoding', app(secrets=[{'name': 'A', 'bytes': 32, 'encoding': 'rot13'}],
                                    services=[svc(secret_env=True)]))
parse_reject('拒绝：encoding 非字符串', app(secrets=[{'name': 'A', 'bytes': 32, 'encoding': 64}],
                                         services=[svc(secret_env=True)]))

# ---------- 生成与 template ----------
spec = {'secrets': [{'name': 'A', 'bytes': 8, 'prefix': 'sk-'},
                    {'name': 'DB_PASSWORD', 'bytes': 8, 'template': 'postgresql://u:{A}@db:5432/x'}]}
vals = ma._secret_values(spec, generate=lambda n: 'FIXED' + str(n))
if vals['A'] == 'sk-FIXED8' and vals['DB_PASSWORD'] == 'postgresql://u:sk-FIXED8@db:5432/x':
    ok('生成 + template 渲染（DB 口令=主密钥派生）')
else:
    bad('生成/template', str(vals))
if ma._secret_values(spec)['A'] != ma._secret_values(spec)['A']:
    ok('未注入时每次不同（真随机）')
else:
    bad('不随机')
try:
    ma._secret_values({'secrets': [SEC]}, generate=lambda n: '')
    bad('空生成值应被拒')
except ValueError:
    ok('空生成值被拒')

# ---------- encoding：三种编码的产物形态 ----------
# 这不是排版差异。2FAuth（Laravel）对 APP_KEY 做 base64_decode，PHP 的解码器在非严格
# 模式下会静默丢弃 `-` / `_`，urlsafe 值一旦含这两个字符就解不出 32 字节，应用启动即
# HTTP 500。真机对照：urlsafe → 500，标准 base64 → 200。
ENC_SPEC = {'secrets': [{'name': 'B64', 'bytes': 32, 'encoding': 'base64'},
                        {'name': 'HEX', 'bytes': 32, 'encoding': 'hex'},
                        {'name': 'KEY', 'bytes': 32, 'encoding': 'base64', 'prefix': 'base64:'},
                        {'name': 'DEF', 'bytes': 32}]}
enc = ma._secret_values(ENC_SPEC)
if re.fullmatch(r'[A-Za-z0-9+/]+={0,2}', enc['B64']) and len(base64.b64decode(enc['B64'])) == 32:
    ok('encoding=base64 产出标准 base64，可解码回 32 字节')
else:
    bad('encoding=base64', enc['B64'])
if '-' not in enc['B64'] and '_' not in enc['B64']:
    ok('encoding=base64 不含 urlsafe 专属字符（正是 Laravel 会丢弃的那两个）')
else:
    bad('base64 含 -/_', enc['B64'])
if re.fullmatch(r'[0-9a-f]{64}', enc['HEX']):
    ok('encoding=hex 产出 64 位十六进制（等同 openssl rand -hex 32）')
else:
    bad('encoding=hex', enc['HEX'])
if enc['KEY'].startswith('base64:') and len(base64.b64decode(enc['KEY'][len('base64:'):])) == 32:
    ok('prefix 与 encoding 可组合：base64: + 32 字节标准 base64')
else:
    bad('prefix+encoding', enc['KEY'])
if '=' not in enc['DEF'] and re.fullmatch(r'[A-Za-z0-9_-]+', enc['DEF']):
    ok('默认编码保持向后兼容：无填充的 urlsafe 字符集')
else:
    bad('默认 urlsafe', enc['DEF'])

# ---------- 落盘：0600 + 按服务隔离 + 幂等 ----------
SVC_SPEC = {'secrets': [SEC, DBPW],
            'services': [svc('db', secret_env=['DB_PASSWORD']), svc('app', secret_env=True)]}
with tempfile.TemporaryDirectory() as tmp:
    ma.cb.BASE = Path(tmp)
    rec = {'project': 'fb-market-demo', 'compose': str(Path(tmp) / 'c.json')}
    written = ma.write_secrets(rec, SVC_SPEC)
    if set(written) == {'db', 'app'}:
        ok('每个声明 secret_env 的服务各得一个文件')
    else:
        bad('文件集合', str(sorted(written)))
    db_body = Path(written['db']).read_text()
    app_body = Path(written['app']).read_text()
    mode = stat.S_IMODE(os.stat(written['app']).st_mode)
    if os.name == 'nt':
        print('SKIP  0600 权限（Windows 无 POSIX 位；Linux 侧断言）  got=' + oct(mode))
    elif mode == 0o600:
        ok('落盘权限 0600')
    else:
        bad('落盘权限', oct(mode))
    if 'DB_PASSWORD=' in db_body and 'MASTER_KEY=' not in db_body:
        ok('隔离生效：db 只拿到 DB_PASSWORD，拿不到 MASTER_KEY')
    else:
        bad('隔离失败', db_body[:80])
    if 'MASTER_KEY=' in app_body and 'DB_PASSWORD=' in app_body:
        ok('app 拿到全部（secret_env=true）')
    else:
        bad('app 未拿到全部', app_body[:80])
    if 'postgresql://u:' in db_body:
        ok('template 已渲染（模板可引用本服务未收到的值）')
    else:
        bad('template 未渲染', db_body[:80])
    first = app_body
    ma.write_secrets(rec, SVC_SPEC)
    if Path(written['app']).read_text() == first:
        ok('幂等：已存在不重新生成')
    else:
        bad('幂等失败')
    if ma.write_secrets({'project': 'x', 'compose': 'y'}, {'services': []}) == {}:
        ok('无 secrets 的应用不产生文件')
    else:
        bad('无 secrets 仍写了文件')

# ---------- compose 接线 ----------
with tempfile.TemporaryDirectory() as tmp:
    ma.cb.BASE = Path(tmp)
    spec2 = mc.parse(json.dumps(app(secrets=[SEC, DBPW],
                                   services=[svc('db', secret_env=['DB_PASSWORD']),
                                             svc('app', secret_env=True)])))['apps']['demo']
    rec = {'project': 'fb-market-demo', 'compose': str(Path(tmp) / 'c.json'),
           'market': {'app': 'demo', 'catalog_app': spec2, 'token': 't'}}
    orig = ma.record_spec
    ma.record_spec = lambda r: spec2
    try:
        doc = ma.manifest_document(rec)
    finally:
        ma.record_spec = orig
    if doc['services']['app'].get('env_file') == [ma.secrets_path(rec, 'app')]:
        ok('app 的 env_file 指向自己的文件')
    else:
        bad('app env_file', str(doc['services']['app'].get('env_file')))
    if doc['services']['db'].get('env_file') == [ma.secrets_path(rec, 'db')]:
        ok('db 的 env_file 指向自己的文件（不是同一个）')
    else:
        bad('db env_file', str(doc['services']['db'].get('env_file')))
    blob = json.dumps(doc)
    if 'MASTER_KEY' not in blob and 'DB_PASSWORD' not in blob:
        ok('compose 文档内不含任何机密名')
    else:
        bad('compose 泄露机密名')
    if '.secrets.db.env' in blob and '.secrets.app.env' in blob:
        ok('两个文件路径不同（隔离在 compose 层可见）')
    else:
        bad('文件路径未分化', blob[:160])

# ---------- 内置目录：两个真实使用者（防止 encoding 字段被静默改回默认） ----------
_builtin_path = Path(__file__).resolve().parent.parent / 'src' / 'lib' / 'market-catalog.v1.json'
_builtin = mc.parse(io.open(str(_builtin_path), encoding='utf-8').read())['apps']
_2fa = _builtin.get('twofauth', {}).get('secrets', [])
if any(s.get('name') == 'APP_KEY' and s.get('encoding') == 'base64' and s.get('prefix') == 'base64:'
       for s in _2fa):
    ok('内置目录 twofauth：APP_KEY 为标准 base64（urlsafe 会启动成 500）')
else:
    bad('twofauth APP_KEY 编码', str(_2fa))
_nx = _builtin.get('nexterm', {}).get('secrets', [])
if any(s.get('name') == 'ENCRYPTION_KEY' and s.get('encoding') == 'hex' for s in _nx):
    ok('内置目录 nexterm：ENCRYPTION_KEY 为 hex')
else:
    bad('nexterm ENCRYPTION_KEY 编码', str(_nx))

print()
print('RESULT pass=%d fail=%d' % (PASS, FAIL))
sys.exit(1 if FAIL else 0)