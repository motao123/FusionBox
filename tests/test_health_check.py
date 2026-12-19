#!/usr/bin/env python3
"""v1.51.0 回归：system health-check（安装/状态/卸载 + 生成脚本解析、日志、告警、冷却）。"""
import os
import subprocess
import sys
import unittest
from pathlib import Path

from test_safety import Safety

ROOT = Path(__file__).resolve().parents[1]


class HealthCheck(Safety):
    def _body(self, inner):
        """在 Safety 沙箱里调用 system 模块函数；让 msg* 可见，并固定中文。"""
        pre = (
            "F_LANG=zh_CN; _i18n_init >/dev/null 2>&1\n"
            "msg() { printf '%s\\n' \"$*\"; }\n"
            "msg_ok() { printf '%s\\n' \"$*\"; }\n"
            "msg_info() { printf '%s\\n' \"$*\"; }\n"
            "msg_err() { printf '%s\\n' \"$*\"; }\n"
            "msg_warn() { printf '%s\\n' \"$*\"; }\n"
            "msg_title() { printf '%s\\n' \"$*\"; }\n"
        )
        return self.run_shell('system', pre + inner, 0)

    def test_install_status_uninstall(self):
        out = self._body('system_health_check install; echo rc=$?')
        self.assertIn('rc=0', out)
        self.assertIn('安装', out)
        script = self.root / 'usr/local/bin/fusionbox-health-check'
        cron = self.root / 'etc/cron.d/fusionbox-health'
        self.assertTrue(script.exists(), '应安装健康巡检脚本')
        self.assertTrue(cron.exists(), '应安装 cron 文件')
        text = script.read_text(encoding='utf-8')
        self.assertIn('_fb_cron_i18n_init', text)
        self.assertIn('doctor --json', text)
        self.assertIn('*/15', cron.read_text(encoding='utf-8'))

        out = self._body('system_health_check status')
        self.assertIn('已安装', out)
        self.assertIn('fusionbox-health.log', out)

        out = self._body('system_health_check uninstall')
        self.assertIn('卸载', out)
        self.assertFalse(script.exists())
        self.assertFalse(cron.exists())
        out = self._body('system_health_check status')
        self.assertIn('未安装', out)

    def test_generated_script_logs_and_alerts_in_clean_env(self):
        self._body('system_health_check install')
        fakebin = self.root / 'fakebin'
        fakebin.mkdir(exist_ok=True)
        fb = fakebin / 'fusionbox'
        fb.write_text(
            '#!/bin/bash\n'
            'printf \'%s\\n\' \'{"schema_version":1,"tool":"fusionbox","version":"1.51.0",'
            '"checks":[{"id":"platform","status":"ok","detail":"x"},'
            '{"id":"docker","status":"fail","detail":"bad"}],'
            '"summary":{"ok":1,"warn":0,"fail":1}}\'\n'
            'exit 1\n')
        fb.chmod(0o755)

        cronbin = self.root / 'cronbin'
        cronbin.mkdir(exist_ok=True)
        marker = self.root / 'curl-called'
        curl = cronbin / 'curl'
        curl.write_text('#!/bin/sh\ncat >/dev/null\necho called >> "%s"\nprintf \'{"ok": true}\'\n'
                        % marker.as_posix())
        curl.chmod(0o755)

        conf = self.root / 'etc/fusionbox/notify.conf'
        conf.write_text('TG_BOT_TOKEN=123:dummy\nTG_CHAT_ID=123\n')
        conf.chmod(0o600)

        body = (
            'env -i PATH="%s:%s" HOME="%s" FUSION_SRC="%s" FUSION_LANG=zh_CN FUSION_BIN="%s" '
            'bash "%s" >/dev/null 2>&1; echo rc=$?' % (
                cronbin.as_posix(), os.environ.get('PATH', '/usr/bin:/bin'), self.posix,
                (ROOT / 'src').as_posix(), fb.as_posix(),
                self.posix + '/usr/local/bin/fusionbox-health-check'))
        out = self.run_shell('system', body, 0)
        self.assertIn('rc=0', out)

        log = self.root / 'var/log/fusionbox-health.log'
        self.assertTrue(log.exists(), '健康巡检脚本应写日志')
        text = log.read_text(encoding='utf-8')
        self.assertIn('健康巡检', text, 'cron 干净环境里语言包没加载，日志为空')
        self.assertIn('ok=1', text)
        self.assertIn('fail=1', text)
        self.assertIn('docker', text)
        self.assertTrue(marker.exists(), 'fail>0 且有 notify.conf 时应尝试告警')
        state = self.root / 'var/lib/fusionbox/health-check.state'
        self.assertTrue(state.exists(), '告警后应写冷却状态')
        first = marker.read_text()
        self.assertEqual(len(first.strip().splitlines()), 1)

        # 冷却期内再跑一次：日志追加、告警不重发
        out = self.run_shell('system', body, 0)
        self.assertIn('rc=0', out)
        self.assertEqual(len(marker.read_text().strip().splitlines()), 1, '冷却期内不应重复告警')
        self.assertEqual(len(log.read_text(encoding='utf-8').strip().splitlines()), 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
