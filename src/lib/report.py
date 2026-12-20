#!/usr/bin/env python3
"""Render a self-contained read-only HTML health report from status/doctor JSON."""
import argparse
import datetime
import html
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FUSION = ROOT / 'fusion.sh'


def run_json(args, timeout=60):
    env = dict(os.environ)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    proc = subprocess.run(['bash', str(FUSION)] + args, capture_output=True, text=True,
                          timeout=timeout, env=env)
    for line in reversed((proc.stdout or '').splitlines()):
        line = line.strip()
        if line.startswith('{'):
            try:
                data = json.loads(line)
            except ValueError:
                continue
            if isinstance(data, dict):
                return data
    raise ValueError('invalid or empty JSON from: ' + ' '.join(args))


def esc(value):
    return html.escape(str(value if value is not None else ''), quote=True)


def _num(value, default=0):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else default


def _pct(part, whole):
    part, whole = _num(part), _num(whole)
    if whole <= 0:
        return 'n/a'
    return '%.1f%%' % (part * 100.0 / whole)


def render_html(status, doctor, generated_at=None):
    """Build the complete HTML document from parsed status/doctor payloads."""
    status = status if isinstance(status, dict) else {}
    doctor = doctor if isinstance(doctor, dict) else {}
    now = generated_at or datetime.datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %z')
    hostname = status.get('hostname') or doctor.get('hostname') or 'unknown'
    version = status.get('version') or doctor.get('version') or 'unknown'
    os_info = status.get('os') if isinstance(status.get('os'), dict) else {}
    cpu = status.get('cpu') if isinstance(status.get('cpu'), dict) else {}
    mem = status.get('memory') if isinstance(status.get('memory'), dict) else {}
    disk = status.get('disk') if isinstance(status.get('disk'), dict) else {}
    deps = status.get('dependencies') if isinstance(status.get('dependencies'), dict) else {}
    modules = status.get('modules') if isinstance(status.get('modules'), dict) else {}
    checks = doctor.get('checks') if isinstance(doctor.get('checks'), list) else []
    summary = doctor.get('summary') if isinstance(doctor.get('summary'), dict) else {}
    os_line = ' / '.join(x for x in [os_info.get('name'), os_info.get('version'),
                                     os_info.get('kernel'), os_info.get('arch')] if x) or 'n/a'
    mem_used = None
    if isinstance(mem.get('total_mb'), (int, float)) and isinstance(mem.get('available_mb'), (int, float)):
        mem_used = max(0, mem['total_mb'] - mem['available_mb'])

    cards = [
        ('主机', hostname),
        ('FusionBox 版本', 'v' + str(version)),
        ('系统', os_line),
        ('CPU', '%s 核 / 负载 %s' % (_num(cpu.get('cores')), cpu.get('load1', 'n/a'))),
        ('内存', '%s MiB 可用 / %s MiB 总量 (%s 已用)' % (
            _num(mem.get('available_mb')), _num(mem.get('total_mb')), _pct(mem_used, mem.get('total_mb')))),
        ('根分区', '%s 已用 / %s 总量（%s%%）' % (
            disk.get('root_used', 'n/a'), disk.get('root_total', 'n/a'), _num(disk.get('root_used_pct')))),
    ]
    parts = []
    parts.append('<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="UTF-8">\n'
                 '<meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
                 '<title>FusionBox 体检报告 - __HOST__</title>\n'
                 '<style>\n'
                 ':root{color-scheme:light dark;--bg:#f7f8fa;--card:#fff;--line:#e6e9ee;--ink:#101521;'
                 '--dim:#4d5563;--mut:#8b93a3;--acc:#d94d0c;--ok:#1a7d36;--warn:#a15c00;--bad:#b42318;'
                 '--soft:#f2f4f7}\n'
                 '@media(prefers-color-scheme:dark){:root{--bg:#0c0e12;--card:#14181f;--line:#232a35;'
                 '--ink:#e6eaf2;--dim:#98a2b3;--mut:#6b7688;--acc:#ff7a45;--ok:#5dd39e;--warn:#f3b14b;'
                 '--bad:#ff7a70;--soft:#1a1f28}}\n'
                 '*{box-sizing:border-box;margin:0;padding:0}body{background:var(--bg);color:var(--ink);'
                 'font:15px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;'
                 'padding:32px 18px}\n'
                 '.wrap{max-width:980px;margin:0 auto}\n'
                 'header{display:flex;justify-content:space-between;gap:16px;align-items:flex-end;'
                 'border-bottom:1px solid var(--line);padding-bottom:16px;margin-bottom:20px;flex-wrap:wrap}\n'
                 'h1{font-size:1.5em;letter-spacing:-.4px}header p{color:var(--mut);font-size:.86em}\n'
                 'code{font-family:"SF Mono",Consolas,monospace;font-size:.92em}\n'
                 '.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px;margin-bottom:20px}\n'
                 '.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}\n'
                 '.card b{display:block;font-size:.76em;letter-spacing:.5px;color:var(--mut);font-weight:700;margin-bottom:4px}\n'
                 '.card span{word-break:break-word}\n'
                 'section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 18px;margin-bottom:18px}\n'
                 'h2{font-size:1.08em;margin-bottom:10px}\n'
                 'table{width:100%;border-collapse:collapse;font-size:.9em}th,td{text-align:left;padding:8px 10px;'
                 'border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--mut);font-size:.82em}'
                 'tr:last-child td{border-bottom:0}\n'
                 '.badge{display:inline-block;font-family:"SF Mono",Consolas,monospace;font-size:.78em;'
                 'padding:2px 8px;border-radius:999px;border:1px solid var(--line);background:var(--soft)}\n'
                 '.b-ok{color:var(--ok)}.b-warn{color:var(--warn)}.b-fail{color:var(--bad)}\n'
                 '.chips{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px}\n'
                 'footer{color:var(--mut);font-size:.8em;margin-top:18px;line-height:1.7}\n'
                 '</style>\n</head>\n<body><div class="wrap">\n'.replace('__HOST__', esc(hostname)))
    parts.append('<header><div><h1>FusionBox 体检报告</h1>'
                 '<p>只读快照 · 生成时间 %s</p></div>'
                 '<p>%s · v%s</p></header>\n' % (esc(now), esc(hostname), esc(version)))
    parts.append('<div class="cards">\n')
    for label, value in cards:
        parts.append('<div class="card"><b>%s</b><span>%s</span></div>\n' % (esc(label), esc(value)))
    parts.append('</div>\n')

    ok_n, warn_n, fail_n = (_num(summary.get('ok')), _num(summary.get('warn')), _num(summary.get('fail')))
    parts.append('<section><h2>环境自检（doctor）</h2><div class="chips">'
                 '<span class="badge b-ok">OK %s</span><span class="badge b-warn">WARN %s</span>'
                 '<span class="badge b-fail">FAIL %s</span>'
                 '<span class="badge">依赖：%s</span></div>\n' % (
                     esc(ok_n), esc(warn_n), esc(fail_n),
                     esc(', '.join('%s=%s' % (k, 'yes' if v else 'no') for k, v in sorted(deps.items())) or 'n/a')))
    parts.append('<table><thead><tr><th>检查项</th><th>状态</th><th>说明</th></tr></thead><tbody>\n')
    for item in checks:
        if not isinstance(item, dict):
            continue
        state = str(item.get('status', ''))
        cls = 'b-ok' if state == 'ok' else ('b-warn' if state == 'warn' else ('b-fail' if state == 'fail' else ''))
        parts.append('<tr><td><code>%s</code></td><td><span class="badge %s">%s</span></td><td>%s</td></tr>\n' % (
            esc(item.get('id')), cls, esc(state), esc(item.get('detail'))))
    parts.append('</tbody></table></section>\n')

    parts.append('<section><h2>模块状态</h2><table><thead><tr><th>模块</th><th>详情</th></tr></thead><tbody>\n')
    for name in sorted(modules):
        detail = modules[name]
        if isinstance(detail, dict):
            text = ', '.join('%s=%s' % (k, detail[k]) for k in sorted(detail))
        else:
            text = str(detail)
        parts.append('<tr><td><code>%s</code></td><td>%s</td></tr>\n' % (esc(name), esc(text)))
    parts.append('</tbody></table></section>\n')

    parts.append('<footer>本报告由 <code>fusionbox report --html</code> 在本地只读生成（数据来源：'
                 '<code>status --json</code> 与 <code>doctor --json</code>），不包含应用密码/令牌等凭据；'
                 '报告含主机名与系统信息，对外分享前请自行脱敏。</footer>\n')
    parts.append('</div></body></html>\n')
    return ''.join(parts)


def write_report(target, content):
    if target == '-':
        sys.stdout.write(content)
        return
    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.fusionbox-report-', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as stream:
            stream.write(content)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--html', required=True, metavar='FILE', help='Output path, or - for stdout')
    args = parser.parse_args(argv)
    try:
        status = run_json(['status', '--json'])
        doctor = run_json(['doctor', '--json'])
    except Exception as exc:  # noqa: BLE001
        print('report failed: ' + str(exc), file=sys.stderr)
        return 1
    try:
        write_report(args.html, render_html(status, doctor))
    except Exception as exc:  # noqa: BLE001
        print('report write failed: ' + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
