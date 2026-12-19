#!/usr/bin/env python3
"""v1.50.0 回归：status --json / market managed catalog --json / 官方脚本安装登记。

纯静态（不碰 Docker / 网络），隔离 HOME，走真实 CLI 子进程。
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FUSION = ROOT / 'fusion.sh'
MARKET_APPS = ROOT / 'src' / 'lib' / 'market_apps.py'
VERSION = (ROOT / 'version.txt').read_text(encoding='utf-8').strip()

PASS = FAIL = 0


def ok(name):
    global PASS
    PASS += 1
    print('PASS  ' + name)


def bad(name, detail=''):
    global FAIL
    FAIL += 1
    print('FAIL  ' + name + (('  <- ' + detail) if detail else ''))


def run_cli(args, home, lang='zh_CN', timeout=90):
    env = dict(os.environ)
    env.update({'HOME': str(home), 'FUSION_LANG': lang, 'PYTHONDONTWRITEBYTECODE': '1'})
    return subprocess.run(['bash', str(FUSION)] + args, capture_output=True,
                          text=True, env=env, timeout=timeout)


with tempfile.TemporaryDirectory() as td:
    # ---------------- status --json ----------------
    p = run_cli(['status', '--json'], td)
    try:
        data = json.loads(p.stdout.strip())
    except Exception as exc:  # noqa: BLE001
        data = None
        bad('status --json 可解析', repr(exc) + ' out=' + p.stdout[:200])
    if data is not None:
        ok('status --json 可解析')
        if p.returncode == 0:
            ok('status --json 退出码 0')
        else:
            bad('status --json 退出码', str(p.returncode))
        if data.get('schema_version') == 1 and data.get('tool') == 'fusionbox' \
                and data.get('version') == VERSION:
            ok('status --json schema_version/tool/version')
        else:
            bad('status --json 头部', str({k: data.get(k) for k in ('schema_version', 'tool', 'version')}))
        os_d = data.get('os') or {}
        if all(isinstance(os_d.get(k), str) for k in ('name', 'version', 'kernel', 'arch')):
            ok('status --json os 字段齐全')
        else:
            bad('status --json os', str(os_d))
        cpu = data.get('cpu') or {}
        if (cpu.get('cores') is None or isinstance(cpu.get('cores'), int)) \
                and isinstance(cpu.get('load1'), str):
            ok('status --json cpu 形状')
        else:
            bad('status --json cpu', str(cpu))
        mem = data.get('memory') or {}
        if (mem.get('total_mb') is None or isinstance(mem.get('total_mb'), int)) \
                and (mem.get('available_mb') is None or isinstance(mem.get('available_mb'), int)):
            ok('status --json memory 形状')
        else:
            bad('status --json memory', str(mem))
        disk = data.get('disk') or {}
        if (disk.get('root_used_pct') is None or isinstance(disk.get('root_used_pct'), int)) \
                and isinstance(disk.get('root_total'), str):
            ok('status --json disk 形状')
        else:
            bad('status --json disk', str(disk))
        deps = data.get('dependencies') or {}
        dep_keys = {'python3', 'docker', 'docker_compose_v2', 'curl'}
        if set(deps) == dep_keys and all(isinstance(v, bool) for v in deps.values()):
            ok('status --json dependencies 为固定布尔集')
        else:
            bad('status --json dependencies', str(deps))
        mods = data.get('modules') or {}
        want_mods = {'proxy', 'singbox', 'bbr', 'docker', 'nginx', 'warp'}
        if set(mods) == want_mods:
            ok('status --json modules 固定 6 项')
        else:
            bad('status --json modules', str(sorted(mods)))
        proxy = mods.get('proxy') or {}
        if isinstance(proxy.get('installed'), bool) and isinstance(proxy.get('active'), bool) \
                and (proxy.get('backend') is None or isinstance(proxy.get('backend'), str)):
            ok('status --json modules.proxy 形状')
        else:
            bad('status --json proxy', str(proxy))
        dk = mods.get('docker') or {}
        if isinstance(dk.get('installed'), bool) and isinstance(dk.get('responsive'), bool) \
                and (dk.get('version') is None or isinstance(dk.get('version'), str)):
            ok('status --json modules.docker 形状')
        else:
            bad('status --json docker', str(dk))

    ph = run_cli(['status', '--help'], td)
    if ph.returncode == 0 and 'fusionbox status [--json]' in ph.stdout:
        ok('status --help 输出用法')
    else:
        bad('status --help', ph.stdout[:160])

    # ---------------- market managed catalog --json ----------------
    env = dict(os.environ)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    pc = subprocess.run([sys.executable, str(MARKET_APPS), 'catalog', '--json'],
                        capture_output=True, text=True, env=env, timeout=90)
    try:
        cat = json.loads(pc.stdout)
    except Exception as exc:  # noqa: BLE001
        cat = None
        bad('catalog --json 可解析', repr(exc) + ' out=' + pc.stdout[:200] + ' err=' + pc.stderr[:200])
    if cat is not None:
        ok('catalog --json 可解析')
        if cat.get('schema_version') == 1 and cat.get('tool') == 'fusionbox':
            ok('catalog --json 头部')
        else:
            bad('catalog --json 头部', str({k: cat.get(k) for k in ('schema_version', 'tool')}))
        cinfo = cat.get('catalog') or {}
        if all(k in cinfo for k in ('schema_version', 'catalog_id', 'revision', 'source')):
            ok('catalog --json catalog 元信息齐全')
        else:
            bad('catalog --json catalog 元信息', str(cinfo))
        apps = cat.get('apps') or {}
        if len(apps) >= 8 and all(set(v) == {'kind', 'spec'} for v in apps.values()):
            ok('catalog --json apps 结构（kind + spec）')
        else:
            bad('catalog --json apps', f'n={len(apps)} sample={str(list(apps.items())[:1])[:160]}')
        umami = apps.get('umami') or {}
        if umami.get('kind') == 'declarative' and 'services' in (umami.get('spec') or {}):
            ok('catalog --json 声明式条目（umami）')
        else:
            bad('catalog --json umami', str(umami)[:200])
        nginx = apps.get('nginx') or {}
        if nginx.get('kind') == 'legacy' and 'port' in (nginx.get('spec') or {}):
            ok('catalog --json legacy 条目（nginx）')
        else:
            bad('catalog --json nginx', str(nginx)[:200])

    pbad = subprocess.run([sys.executable, str(MARKET_APPS), 'install', 'nginx', '--json'],
                          capture_output=True, text=True, env=env, timeout=90)
    if pbad.returncode != 0 and '--json' in pbad.stderr:
        ok('catalog --json 仅限 catalog 动作（其它动作拒绝）')
    else:
        bad('catalog --json 动作限制', f'rc={pbad.returncode} err={pbad.stderr[:160]}')

    # ---------------- 官方脚本安装登记（函数层，隔离状态文件） ----------------
    state = Path(td) / 'market-official-installed.tsv'
    harness = f'''
set -e
export FUSION_BASE="{ROOT}"
export FUSION_SRC="{ROOT}/src"
export FUSION_MARKET_OFFICIAL_STATE="{state}"
source "$FUSION_SRC/lib/common.sh"
F_LANG=zh_CN; _i18n_init
source "$FUSION_SRC/modules/market.sh"
_market_official_record jumpserver "JumpServer" "https://example.test/js.sh" "aaaa1111"
_market_official_record jumpserver "JumpServer" "https://example.test/js2.sh" "bbbb2222"
_market_official_record safeline "SafeLine" "https://example.test/sl.sh" "cccc3333"
echo "ROWS=$(wc -l < "$FUSION_MARKET_OFFICIAL_STATE")"
echo "TIME=$(_market_official_installed_time jumpserver)"
market_official_list
market_official_installed
# 不可写目录（路径被普通文件占用）必须失败返回 1，而不是崩
touch "{td}/blocker"
_MARKET_OFFICIAL_STATE="{td}/blocker/state.tsv"
if _market_official_record x X u s >/dev/null 2>&1; then
  echo "BLOCKED_RC=0"
else
  echo "BLOCKED_RC=$?"
fi
'''
    env2 = dict(os.environ)
    env2.update({'HOME': td, 'PYTHONDONTWRITEBYTECODE': '1'})
    pr = subprocess.run(['bash', '-c', harness], capture_output=True, text=True, env=env2, timeout=90)
    out = pr.stdout
    if pr.returncode == 0 and 'ROWS=2' in out:
        ok('官方登记：同 id 覆盖写（2 条记录）')
    else:
        bad('官方登记 rows', f'rc={pr.returncode} out={out[:200]} err={pr.stderr[:200]}')
    if 'TIME=' in out and any(ch.isdigit() for ch in out.split('TIME=', 1)[1].splitlines()[0]):
        ok('官方登记：_market_official_installed_time 返回 epoch')
    else:
        bad('官方登记 time', out[:200])
    if 'jumpserver' in out and ('通过上游脚本安装' in out or 'installed via upstream' in out):
        ok('官方登记：market_official_list 标出已安装')
    else:
        bad('官方登记 list 标记', out[:300])
    if 'https://example.test/js2.sh' in out and 'bbbb2222' in out:
        ok('官方登记：latest url/sha 可查（覆盖旧值）')
    else:
        bad('官方登记 内容', out[:300])
    if 'https://example.test/js.sh' not in out:
        ok('官方登记：旧 url 已被覆盖')
    else:
        bad('官方登记 旧值残留', '')
    if 'BLOCKED_RC=1' in out:
        ok('官方登记：不可写时失败返回 1（不中断安装流程）')
    else:
        bad('官方登记 写入失败路径', out[-200:])

print()
print('RESULT pass=%d fail=%d' % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
