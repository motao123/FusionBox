#!/usr/bin/env python3
"""v1.49.0 新增命令回归：doctor / search / completion。

纯静态（不碰 Docker / 网络），隔离 HOME，全部走真实 CLI 子进程。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FUSION = ROOT / 'fusion.sh'
VERSION = (ROOT / 'version.txt').read_text(encoding='utf-8').strip()
DOCTOR_IDS = {'platform', 'privilege', 'installation', 'download', 'python3',
              'config', 'service-manager', 'docker', 'disk', 'memory'}

PASS = FAIL = 0


def ok(name):
    global PASS
    PASS += 1
    print('PASS  ' + name)


def bad(name, detail=''):
    global FAIL
    FAIL += 1
    print('FAIL  ' + name + (('  <- ' + detail) if detail else ''))


def run(args, home, lang='zh_CN', fuse=FUSION, timeout=60):
    env = dict(os.environ)
    env.update({
        'HOME': str(home),
        'FUSION_LANG': lang,
        'PYTHONDONTWRITEBYTECODE': '1',
    })
    return subprocess.run(['bash', str(fuse)] + args, capture_output=True,
                          text=True, env=env, timeout=timeout)


with tempfile.TemporaryDirectory() as td:
    # ---------------- doctor --json ----------------
    p = run(['doctor', '--json'], td, lang='zh_CN')
    try:
        data = json.loads(p.stdout.strip())
    except Exception as exc:  # noqa: BLE001
        data = None
        bad('doctor --json 可解析', repr(exc) + ' out=' + p.stdout[:160])
    if data is not None:
        ok('doctor --json 可解析')
        if data.get('schema_version') == 1 and data.get('tool') == 'fusionbox':
            ok('doctor --json schema_version/tool')
        else:
            bad('doctor --json schema_version/tool', str({k: data.get(k) for k in ('schema_version', 'tool')}))
        if data.get('version') == VERSION:
            ok('doctor --json 版本取自 version.txt')
        else:
            bad('doctor --json 版本', repr(data.get('version')))
        ids = {c.get('id') for c in data.get('checks', [])}
        if ids == DOCTOR_IDS:
            ok('doctor --json 固定 10 项检查 id')
        else:
            bad('doctor --json 检查 id', str(sorted(ids)))
        states = [c.get('status') for c in data.get('checks', [])]
        if all(s in ('ok', 'warn', 'fail', 'skip') for s in states):
            ok('doctor --json status 枚举合法')
        else:
            bad('doctor --json status', str(states))
        if all(isinstance(c.get('detail'), str) and c.get('detail').strip()
               for c in data.get('checks', [])):
            ok('doctor --json 每项都有 detail')
        else:
            bad('doctor --json detail 为空')
        summ = data.get('summary', {})
        if summ.get('ok') == states.count('ok') and summ.get('warn') == states.count('warn') \
                and summ.get('fail') == states.count('fail'):
            ok('doctor --json summary 计数与 checks 一致')
        else:
            bad('doctor --json summary', str(summ))
        want_rc = 1 if summ.get('fail', 0) else 0
        if p.returncode == want_rc:
            ok('doctor --json 退出码跟随 FAIL 数')
        else:
            bad('doctor --json 退出码', f'rc={p.returncode} want={want_rc}')
        inst = next((c for c in data.get('checks', []) if c.get('id') == 'installation'), {})
        if VERSION in (inst.get('detail') or ''):
            ok('doctor installation detail 带版本号')
        else:
            bad('doctor installation detail', str(inst))

    # ---------------- doctor 文本输出 ----------------
    pz = run(['doctor'], td, lang='zh_CN')
    if pz.returncode == 0 and '环境自检' in pz.stdout and 'OK:' in pz.stdout:
        ok('doctor 中文文本输出')
    else:
        bad('doctor 中文文本输出', pz.stdout[:200])
    pe = run(['doctor'], td, lang='en')
    if pe.returncode == 0 and 'environment self-check' in pe.stdout and 'OK:' in pe.stdout:
        ok('doctor 英文文本输出')
    else:
        bad('doctor 英文文本输出', pe.stdout[:200])
    # 英文路径不得混入中文（i18n 已保证，这里守 doctor 是否绕过语言包）
    if all(ord(ch) < 127 or ch in '·' for ch in pe.stdout):
        ok('doctor 英文输出无中文')
    else:
        bad('doctor 英文输出混入中文', pe.stdout[:200])

    # ---------------- doctor 参数与帮助 ----------------
    p = run(['doctor', '--nope'], td)
    if p.returncode == 2:
        ok('doctor 未知参数退出码 2')
    else:
        bad('doctor 未知参数退出码', str(p.returncode))
    p = run(['doctor', '--help'], td)
    if p.returncode == 0 and 'fusionbox doctor' in p.stdout:
        ok('doctor --help 输出用法')
    else:
        bad('doctor --help', p.stdout[:120])

    # ---------------- general.color=false 时输出不得含 ANSI ----------------
    # 颜色必须走 F_* 变量（common.sh 在 color=false 时清空），不能硬编码 \033[...。
    color_home = Path(td) / 'color-off'
    (color_home / '.config' / 'fusionbox').mkdir(parents=True)
    (color_home / '.config' / 'fusionbox' / 'config.yaml').write_bytes(
        ('general:' + chr(10) + '  color: false' + chr(10)).encode('utf-8'))
    pc_off = run(['doctor'], color_home, lang='zh_CN')
    if pc_off.returncode == 0 and chr(27) not in pc_off.stdout:
        ok('doctor 在 general.color=false 时不输出 ANSI')
    else:
        bad('doctor color=false 仍含 ANSI', repr(pc_off.stdout[:120]))

    # ---------------- doctor fail 路径（缺 version.txt 的副本） ----------------
    app = Path(td) / 'broken'
    app.mkdir()
    shutil.copy2(FUSION, app / 'fusion.sh')
    shutil.copytree(ROOT / 'src', app / 'src', ignore=shutil.ignore_patterns('__pycache__'))
    pf = run(['doctor', '--json'], td, fuse=app / 'fusion.sh')
    try:
        fdata = json.loads(pf.stdout.strip())
        inst = next(c for c in fdata['checks'] if c['id'] == 'installation')
        if pf.returncode == 1 and inst['status'] == 'fail' and fdata['summary']['fail'] >= 1:
            ok('doctor 缺 version.txt 时 fail 且退出码 1')
        else:
            bad('doctor fail 路径', f'rc={pf.returncode} inst={inst}')
    except Exception as exc:  # noqa: BLE001
        bad('doctor fail 路径 JSON', repr(exc) + ' out=' + pf.stdout[:160])

    # ---------------- search ----------------
    ps = run(['search', 'ssh'], td, lang='zh_CN')
    if ps.returncode == 0 and 'fusionbox system sshkey' in ps.stdout and 'ssh' in ps.stdout:
        ok('search 命中（ssh → system help 行）')
    else:
        bad('search 命中', f'rc={ps.returncode} out={ps.stdout[:200]}')
    pn = run(['search', 'zzzz-no-such-keyword'], td, lang='zh_CN')
    if pn.returncode == 1:
        ok('search 无匹配退出码 1')
    else:
        bad('search 无匹配退出码', str(pn.returncode))
    pm = run(['search'], td, lang='zh_CN')
    if pm.returncode == 2:
        ok('search 非交互缺参退出码 2')
    else:
        bad('search 非交互缺参退出码', str(pm.returncode))

    # ---------------- completion ----------------
    pc = run(['completion', 'bash'], td)
    if pc.returncode == 0 and 'complete -F _fusionbox_completion fusionbox' in pc.stdout:
        ok('completion bash 输出补全脚本')
    else:
        bad('completion bash 输出', f'rc={pc.returncode} out={pc.stdout[:200]}')
    comp_file = Path(td) / 'comp.sh'
    comp_file.write_text(pc.stdout, encoding='utf-8')
    syn = subprocess.run(['bash', '-n', str(comp_file)], capture_output=True, text=True)
    if syn.returncode == 0:
        ok('completion 脚本 bash -n 通过')
    else:
        bad('completion 脚本语法', syn.stderr[:200])

    fake = Path(td) / 'fakebase'
    (fake / 'src').mkdir(parents=True)
    shutil.copy2(FUSION, fake / 'fusionbox')
    shutil.copytree(ROOT / 'src' / 'modules', fake / 'src' / 'modules')
    driver = f'''
source "{comp_file}"
cd "{fake}" || exit 1
fake_posix="$(pwd)"
cd - >/dev/null 2>&1 || true
export PATH="$fake_posix:$PATH"
COMP_WORDS=(fusionbox ""); COMP_CWORD=1; COMPREPLY=()
_fusionbox_completion
printf 'TOP:%s\\n' "${{COMPREPLY[*]}}"
COMP_WORDS=(fusionbox system ""); COMP_CWORD=2; COMPREPLY=()
_fusionbox_completion
printf 'SYS:%s\\n' "${{COMPREPLY[*]}}"
COMP_WORDS=(fusionbox help ""); COMP_CWORD=2; COMPREPLY=()
_fusionbox_completion
printf 'HELP:%s\\n' "${{COMPREPLY[*]}}"
COMP_WORDS=(fusionbox doctor ""); COMP_CWORD=2; COMPREPLY=()
_fusionbox_completion
printf 'DOC:%s\\n' "${{COMPREPLY[*]}}"
'''
    pd = subprocess.run(['bash', '-c', driver], capture_output=True, text=True, timeout=60)
    lines = {ln.split(':', 1)[0]: ln.split(':', 1)[1] for ln in pd.stdout.splitlines() if ':' in ln}
    if 'doctor' in lines.get('TOP', '') and 'search' in lines.get('TOP', '') \
            and 'completion' in lines.get('TOP', ''):
        ok('补全一级包含 doctor / search / completion')
    else:
        bad('补全一级', lines.get('TOP', '')[:160])
    if 'sshkey' in lines.get('SYS', '') and 'bbr' in lines.get('SYS', ''):
        ok('补全二级解析 system 子命令')
    else:
        bad('补全二级 system', lines.get('SYS', '')[:160])
    if 'system' in lines.get('HELP', '') and 'cluster' in lines.get('HELP', ''):
        ok('补全 help <模块>')
    else:
        bad('补全 help', lines.get('HELP', '')[:160])
    if '--json' in lines.get('DOC', ''):
        ok('补全 doctor 选项')
    else:
        bad('补全 doctor 选项', lines.get('DOC', '')[:160])

    # ---------------- 帮助里能发现新命令 ----------------
    ph = run(['help'], td, lang='zh_CN')
    if all(tok in ph.stdout for tok in ('doctor', 'search', 'completion')):
        ok('总帮助列出 doctor / search / completion')
    else:
        bad('总帮助缺失新命令', ph.stdout[-300:])

print()
print('RESULT pass=%d fail=%d' % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
