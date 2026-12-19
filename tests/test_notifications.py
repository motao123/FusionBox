"""Generated cron execution with redirected paths and mocked external actions."""
import os
from pathlib import Path
import subprocess
import unittest
from test_safety import Safety

ROOT = Path(__file__).resolve().parents[1]


class Notifications(Safety):
    def _run_generated_clean(self, rel):
        """模拟 cron 干净环境执行生成脚本：不继承外层 L/函数，只给最小变量。

        fake curl 在 PATH 最前，吞掉 stdin（--config - 传参）并回 ok=true。
        返回 run_shell 的输出（含 rc=...）。
        """
        bindir = self.root / 'cronbin'
        bindir.mkdir(exist_ok=True)
        curl = bindir / 'curl'
        curl.write_text('#!/bin/sh\ncat >/dev/null\nprintf \'{"ok": true}\'\n')
        curl.chmod(0o755)
        body = (
            'env -i PATH="%s:%s" HOME="%s" FUSION_SRC="%s" FUSION_LANG=zh_CN '
            'bash "%s" >/dev/null 2>&1; echo rc=$?' % (
                self.posix + '/cronbin', os.environ.get('PATH', '/usr/bin:/bin'),
                self.posix, (ROOT / 'src').as_posix(), self.posix + '/' + rel))
        return self.run_shell('system', body, 0)

    def test_cron_scripts_load_i18n_in_clean_environment(self):
        """回归：生成脚本曾被 cron 执行时没有 L（`L: command not found`，告警正文为空）。"""
        self.prepare('system', '_notify_install_check')
        self.notify_config()
        (self.root / 'proc/stat').write_text('cpu 1 1 1 1 1 1 1\n')
        (self.root / 'proc/meminfo').write_text('MemTotal: 100\nMemAvailable: 1\n')
        out = self._run_generated_clean('usr/local/bin/fusionbox-notify-check')
        self.assertIn('rc=0', out)
        log = (self.root / 'var/log/fusionbox-notify.log').read_text(encoding='utf-8')
        self.assertIn('资源告警', log, 'cron 干净环境里语言包没加载，告警正文为空')
        self.assertIn('CPU', log)

        self.prepare('system', '_traffic_guard_install_bin')
        (self.root / 'proc/net/dev').write_text('eth0: 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n')
        (self.root / 'etc/fusionbox/traffic-guard.conf').write_text(
            'LIMIT_GB=1\nACTION=warn\nIFACE=eth0\nCHECK_INTERVAL_MIN=5\n')
        import datetime
        month = datetime.datetime.now().strftime('%Y-%m')
        state = self.root / 'var/lib/fusionbox/traffic-guard.state'
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text('MONTH=%s\nLAST_RUN=0\nBASE_RX=0\nBASE_TX=0\nTOTAL=2147483648\n' % month)
        out = self._run_generated_clean('usr/local/bin/fusionbox-traffic-guard')
        self.assertIn('rc=0', out)
        tlog = (self.root / 'var/log/fusionbox-traffic-guard.log').read_text(encoding='utf-8')
        self.assertIn('流量告警', tlog, 'cron 干净环境里语言包没加载，流量告警正文为空')

    def prepare(self, name, installer):
        for directory in ('etc/cron.d', 'var/lib/fusionbox', 'var/log', 'proc/net'):
            (self.root / directory).mkdir(parents=True, exist_ok=True)
        module = self.root / (name + '.sh')
        module.write_text(module.read_text(encoding='utf-8').replace('/proc/', self.posix + '/proc/'), encoding='utf-8')
        self.run_shell(name, installer)

    def execute(self, name, mock, expected=0):
        body = 'flock() { return 0; }; sleep() { :; }; wall() { :; }; shutdown() { return 99; };\n'
        body += mock + '\nsource "$T/usr/local/bin/' + name + '"'
        return self.run_shell('system', body, expected)

    def notify_config(self):
        (self.root / 'etc/fusionbox/notify.conf').write_text('TG_BOT_TOKEN=123:dummy\nTG_CHAT_ID=123\nALERT_CPU=0\nALERT_MEM=0\nALERT_DISK=0\nCOOLDOWN_MIN=30\n')

    def test_transport_semantics_and_no_token_argv(self):
        for response, expected in (('{"ok": true}', 0), ('{"ok":false,"description":"ok:true"}', 1), ('not-json', 1), ('{"ok":"true"}', 1)):
            self.run_shell('system', '''curl() {
[[ "$*" != *123:dummy* ]] || exit 88
read -r config
[[ "$config" == *123:dummy* ]] || exit 89
printf '%s' ''' + "'" + response + "'" + '''
}
_fb_telegram_send 123:dummy 123 message''', expected)

    def test_notify_failed_send_retries_then_cooldown(self):
        self.prepare('system', '_notify_install_check')
        self.notify_config()
        (self.root / 'proc/stat').write_text('cpu 1 1 1 1 1 1 1\n')
        (self.root / 'proc/meminfo').write_text('MemTotal: 100\nMemAvailable: 1\n')
        state = self.root / 'var/lib/fusionbox/notify.state'
        self.execute('fusionbox-notify-check', 'curl() { printf \'{"ok":false}\'; }', 1)
        self.assertFalse(state.exists())
        self.execute('fusionbox-notify-check', 'curl() { [[ "$*" != *123:dummy* ]] || return 88; printf \'{"ok": true}\'; }')
        before = state.read_text()
        self.execute('fusionbox-notify-check', 'curl() { touch "$T/unexpected"; return 1; }')
        self.assertFalse((self.root / 'unexpected').exists())
        self.assertEqual(state.read_text(), before)

    def test_traffic_failure_retry_and_shutdown_mock(self):
        self.prepare('system', '_traffic_guard_install_bin')
        self.notify_config()
        (self.root / 'proc/net/dev').write_text('eth0: 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n')
        (self.root / 'etc/fusionbox/traffic-guard.conf').write_text('LIMIT_GB=1\nACTION=shutdown\n')
        state = self.root / 'var/lib/fusionbox/traffic-guard.state'
        import datetime
        month = datetime.datetime.now().strftime('%Y-%m')
        def reset():
            state.write_text(f'MONTH={month}\nLAST_RUN=0\nBASE_RX=0\nBASE_TX=0\nTOTAL=2147483648\n')
        flag = self.root / 'var/lib/fusionbox/traffic-guard.shutdown'
        reset()
        self.execute('fusionbox-traffic-guard', 'curl() { printf \'{"ok":false}\'; }; shutdown() { touch "$T/unexpected"; }', 1)
        self.assertFalse(flag.exists()); self.assertFalse((self.root / 'unexpected').exists())
        reset()
        self.execute('fusionbox-traffic-guard', 'curl() { printf \'{"ok":true}\'; }; shutdown() { return 23; }', 1)
        self.assertFalse(flag.exists())
        reset()
        self.execute('fusionbox-traffic-guard', 'curl() { printf \'{"ok":true}\'; }; shutdown() { touch "$T/mock-shutdown"; }')
        self.assertTrue(flag.exists()); self.assertTrue((self.root / 'mock-shutdown').exists())

    def test_cf_zone_switch_and_failure(self):
        self.prepare('web', '_web_guard_cf_adaptive <<< 1')
        (self.root / 'proc/loadavg').write_text('9 0 0\n')
        config = self.root / 'etc/fusionbox/cloudflare.conf'
        def zone(value):
            config.write_text(f'CF_API_TOKEN=dummy_token\nCF_ZONE_ID={value * 32}\nLOAD_THRESHOLD=5\n')
        mock = '''curl() { if [[ "$*" == *PATCH* ]]; then printf '{"success": true}'; else printf '{"success":true,"result":{"value":"medium"}}'; fi; }'''
        zone('a'); self.execute('fusionbox-cf-guard', mock)
        zone('b'); self.execute('fusionbox-cf-guard', mock)
        for value in ('a', 'b'):
            state = self.root / ('var/lib/fusionbox/cf-guard.' + value * 32 + '.state')
            self.assertEqual(state.read_text().strip(), 'under_attack')
            self.assertEqual(Path(str(state) + '.original').read_text().strip(), 'medium')
        zone('c')
        self.execute('fusionbox-cf-guard', mock.replace('{"success": true}', '{"success": false}'), 1)
        self.assertFalse((self.root / ('var/lib/fusionbox/cf-guard.' + 'c' * 32 + '.state')).exists())
        self.run_shell('web', '_web_guard_cf_adaptive <<< 2')
        self.assertTrue((self.root / ('var/lib/fusionbox/cf-guard.' + 'a' * 32 + '.state.original')).exists())

    def _deploy_cf_ban(self):
        conf = self.root / 'etc/fusionbox/cloudflare.conf'
        conf.write_text('CF_API_TOKEN=dummy_token\nCF_ZONE_ID=' + 'a' * 32 + '\n')
        self.run_shell('web', '_web_guard_cf_config <<< 2')
        self.assertTrue((self.root / 'usr/local/bin/fusionbox-cf-ban').exists())
        return self.posix + '/usr/local/bin/fusionbox-cf-ban'

    def test_cf_ban_json_format_tolerant(self):
        """真机回归（v1.41.0）：CF API 返回 pretty JSON（冒号带空格）时 cf-ban 不得误判。"""
        ban = self._deploy_cf_ban()
        rid = '0123456789abcdef0123456789abcdef'
        pretty_ok = '{\n  "result": {"id": "' + rid + '"},\n  "success": true\n}'
        pretty_no = '{\n  "success": false,\n  "errors": [{"code": 10009}]\n}'
        pretty_rule = ('{\n  "result": [\n    {\n      "id": "' + rid + '",\n      "mode": "block"\n    }\n  ],\n  "success": true\n}')
        compact_rule = '{"success":true,"result":[{"id":"' + rid + '","mode":"block"}]}'
        flag = self.root / 'post-called'
        def run(get, post, delete, args, expected, post_expected):
            body = ('curl() { case "$*" in\n'
                    '  *" -X GET "*) printf \'%s\' \'' + get + '\';;\n'
                    '  *" -X POST "*) touch "$T/post-called"; printf \'%s\' \'' + post + '\';;\n'
                    '  *" -X DELETE "*) printf \'%s\' \'' + delete + '\';;\n'
                    '  *) return 9;;\nesac; }\n'
                    'source "' + ban + '" ' + args)
            if flag.exists():
                flag.unlink()
            self.run_shell('web', body, expected)
            self.assertEqual(flag.exists(), post_expected, args + '/' + str(expected))
        run('{"result": [], "success": true}', pretty_ok, '', 'ban 1.2.3.4', 0, True)
        run('{"result": [], "success": true}', pretty_no, '', 'ban 1.2.3.4', 1, True)
        run(pretty_rule, pretty_ok, '', 'ban 1.2.3.4', 0, False)      # 幂等：已有规则不再 POST
        run(pretty_rule, pretty_ok, pretty_ok, 'unban 1.2.3.4', 0, False)
        run('{"result": [], "success": true}', pretty_ok, '', 'unban 1.2.3.4', 0, False)
        run(compact_rule, pretty_ok, '', 'ban 1.2.3.4', 0, False)     # 紧凑格式兼容（旧行为）
        run('not-json', pretty_ok, '', 'ban 1.2.3.4', 0, True)        # GET 失败视为无规则，照常尝试 POST

    def test_cf_global_key_mints_scoped_token(self):
        """Global API Key 不能直接当 Bearer 用：菜单应现场铸造仅限所选 Zone 的最小权限 Token。"""
        fake_key = 'a' * 37
        zone_id = 'b' * 32
        zones_json = '{"success": true, "result": [{"id": "' + zone_id + '", "name": "example.test", "status": "active"}]}'
        mint_json = '{"success": true, "result": {"value": "minted-token-value"}}'
        mint_fail = '{"success": false, "errors": [{"code": 9109}]}' 
        def run(mint, expected):
            body = ('read_input() { local v; read -r v; printf \'%s\' "$v"; }\n'
                    'curl() { case "$*" in\n'
                    '  *"/zones?"*) printf \'%s\' \'' + zones_json + '\';;\n'
                    '  *"/user/tokens"*) printf \'%s\' \'' + mint + '\';;\n'
                    '  *) return 9;;\nesac; }\n'
                    '_web_guard_cf_config <<\'FBEOF\'\n'
                    '1\n' + fake_key + '\nuser@example.test\n1\n\nFBEOF')
            self.run_shell('web', body, expected)
        conf = self.root / 'etc/fusionbox/cloudflare.conf'
        run(mint_json, 0)
        text = conf.read_text()
        self.assertIn('CF_API_TOKEN=minted-token-value', text)
        self.assertIn('CF_ZONE_ID=' + zone_id, text)
        self.assertIn('LOAD_THRESHOLD=5.0', text)
        conf.unlink()
        run(mint_fail, 1)  # 铸造失败必须显式报错，不能把 Global Key 写进配置
        self.assertFalse(conf.exists())


if __name__ == '__main__':
    names = [n for n in Notifications.__dict__ if n.startswith('test_')]
    result = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(Notifications(n) for n in names))
    raise SystemExit(not result.wasSuccessful())
