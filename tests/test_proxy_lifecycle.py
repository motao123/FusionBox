"""Isolated proxy lifecycle tests; downloads, services and installers are mocked."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ProxyLifecycle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="fusionbox-proxy-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.posix = self.root.as_posix()
        if os.name == "nt":
            self.posix = "/" + self.posix[0].lower() + self.posix[2:]
        source = (ROOT / "src/modules/proxy.sh").read_text(encoding="utf-8")
        for prefix in ("/etc/", "/usr/local/", "/var/"):
            source = source.replace(prefix, self.posix + prefix)
        (self.root / "proxy.sh").write_text(source, encoding="utf-8")

    def run_shell(self, body, expected=0, real_links=False):
        # 模块文案已走语言包（v1.43.0）：先初始化 i18n，否则 $(L KEY) 取空；
        # 这些用例用 confirm 的提示语内容决定回答（*233boy*），空提示会把行为带偏。
        i18n_prelude = ('FUSION_I18N_DIR="%s/src/i18n"\n'
                        'source "%s/src/lib/i18n.sh"\n'
                        '_i18n_init >/dev/null 2>&1 || true\n') % (ROOT.as_posix(), ROOT.as_posix())
        script = i18n_prelude + '''source "$T/proxy.sh"
for name in msg msg_info msg_warn msg_err msg_title msg_ok _log_write pause _require_root; do
  eval "$name() { :; }"
done
confirm() { printf '%s\n' "$*" >> "$T/prompts"; return 0; }
systemctl() { printf '%s\n' "$*" >> "$T/services"; return 0; }
_download() { touch "$T/download"; return 99; }
curl() { return 98; }
wget() { return 98; }
mkdir -p "$(dirname "$SB_SH_BIN")" "$P_SERVICE_DIR"
native() {
  mkdir -p "$P_BIN_DIR" "$P_CONF_DIR"
  printf 'sing-box\n' > "$P_BASE_DIR/current_backend"
  printf '#!/bin/bash\nexit 88\n' > "$P_BIN_DIR/sing-box"
  chmod +x "$P_BIN_DIR/sing-box"
  printf 'ExecStart=%s/sing-box run -c %s/config.json\n' "$P_BIN_DIR" "$P_CONF_DIR" > "$P_SERVICE_DIR/fusionbox-proxy.service"
}
upstream() {
  mkdir -p "$SB_CORE_DIR/sh" "$SB_CORE_DIR/conf"
  printf '#!/bin/bash\nprintf "%%s\n" "$*" >> "$T/upstream"\nexit "${UPSTREAM_RC:-0}"\n' > "$SB_CORE_DIR/sh/sing-box.sh"
  chmod +x "$SB_CORE_DIR/sh/sing-box.sh"
  link "$SB_CORE_DIR/sh/sing-box.sh" "$SB_SH_BIN"
}
link() {
  ln -s "$1" "$2" || exit 77
  [[ -L "$2" ]] || exit 77
}
'''
        if os.name == "nt" and not real_links:
            # Mock only link identity when Windows lacks symlink privileges.
            script += '''
declare -A mock_links=()
link() {
  cp "$1" "$2" || exit 76
  mock_links["$2"]="$1"
}
_proxy_link_points_to() {
  [[ -n "${mock_links[$1]:-}" && "${mock_links[$1]}" == "$2" ]]
}
'''
        script += body
        env = os.environ.copy()
        env["T"] = self.posix
        # Git Bash otherwise silently copies instead of creating symlinks.
        env["MSYS"] = env.get("MSYS", "") + " winsymlinks:nativestrict"
        result = subprocess.run(["bash"], input=script, text=True,
                                capture_output=True, env=env, timeout=20)
        if result.returncode == 77:
            self.skipTest("Native symlink privilege unavailable; run these cases on Linux")
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

    def exists(self, path):
        return (self.root / path).exists()

    def test_upstream_only_uninstall(self):
        self.run_shell('upstream; proxy_uninstall')
        self.assertEqual((self.root / "upstream").read_text().strip(), "uninstall")
        self.assertFalse(self.exists("services"))
        self.assertEqual(len((self.root / "prompts").read_text().splitlines()), 1)

    def test_native_only_removes_owned_link(self):
        self.run_shell('native; link "$P_BIN_DIR/sing-box" "$SB_SH_BIN"; proxy_uninstall')
        self.assertFalse(self.exists("etc/fusionbox/proxy"))
        self.assertFalse((self.root / "usr/local/bin/sing-box").is_symlink())
        self.assertFalse(self.exists("upstream"))

    def test_coexistence_preserves_upstream_when_declined(self):
        self.run_shell('''native; upstream
confirm() { [[ "$*" != *233boy* ]]; }
proxy_uninstall
_singbox_233_installed''')
        self.assertFalse(self.exists("etc/fusionbox/proxy"))
        self.assertFalse(self.exists("upstream"))

    def test_coexistence_uninstalls_both(self):
        self.run_shell('native; upstream; proxy_uninstall')
        self.assertTrue(self.exists("upstream"))
        self.assertFalse(self.exists("etc/fusionbox/proxy"))

    def test_declining_native_can_still_uninstall_upstream(self):
        self.run_shell('''native; upstream
confirm() { [[ "$*" == *233boy* ]]; }
proxy_uninstall''')
        self.assertTrue(self.exists("etc/fusionbox/proxy"))
        self.assertTrue(self.exists("upstream"))
        self.assertFalse(self.exists("services"))

    def test_legacy_link_with_upstream_directory_not_executed(self):
        self.run_shell('''native; mkdir -p "$SB_CORE_DIR/sh"
link "$P_BIN_DIR/sing-box" "$SB_SH_BIN"
proxy_uninstall''')
        self.assertFalse(self.exists("upstream"))
        self.assertTrue(self.exists("etc/sing-box/sh"))

    def test_unknown_command_and_service_preserved(self):
        self.run_shell('''native; mkdir -p "$SB_CORE_DIR/sh"
printf '#!/bin/bash\nexit 88\n' > "$SB_SH_BIN"
chmod +x "$SB_SH_BIN"
printf 'unrelated\n' > "$P_SERVICE_DIR/fusionbox-proxy.service"
proxy_uninstall''')
        self.assertTrue(self.exists("usr/local/bin/sing-box"))
        self.assertTrue(self.exists("etc/systemd/system/fusionbox-proxy.service"))
        self.assertTrue(self.exists("etc/sing-box/sh"))
        self.assertFalse(self.exists("services"))

    def test_install_refuses_occupied_namespaces(self):
        for path in ("usr/local/bin/sing-box", "usr/local/bin/sb",
                     "etc/sing-box", "etc/systemd/system/sing-box.service",
                     "var/log/sing-box"):
            with self.subTest(path=path):
                target = self.root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("unrelated")
                self.run_shell('proxy_sb', 1)
                self.assertEqual(target.read_text(), "unrelated")
                self.assertFalse(self.exists("download"))
                target.unlink()

    def test_install_refuses_legacy_native_link(self):
        self.run_shell('native; link "$P_BIN_DIR/sing-box" "$SB_SH_BIN"; proxy_sb', 1)
        self.assertFalse(self.exists("download"))
        self.assertTrue(self.exists("etc/fusionbox/proxy/bin/sing-box"))

    def test_no_confirmation_no_install(self):
        self.run_shell('confirm() { return 1; }; proxy_sb', 1)
        self.assertFalse(self.exists("download"))

    def test_download_failure_code(self):
        self.run_shell('proxy_sb', 99)

    def test_installer_failure_code(self):
        self.run_shell('_download() { printf "exit 37\n" > "$2"; }; proxy_sb', 37)

    def test_installer_success_without_manager_fails(self):
        self.run_shell('_download() { printf "exit 0\n" > "$2"; }; proxy_sb', 1)

    def test_manager_failure_code(self):
        self.run_shell('upstream; export UPSTREAM_RC=42; proxy_sb status', 42)

    def test_uninstaller_failure_code(self):
        self.run_shell('upstream; export UPSTREAM_RC=43; proxy_uninstall', 43)

    def test_native_service_failure_keeps_files(self):
        self.run_shell('native; systemctl() { return 44; }; proxy_uninstall', 44)
        self.assertTrue(self.exists("etc/fusionbox/proxy/bin/sing-box"))

    def test_native_declined(self):
        self.run_shell('native; confirm() { return 1; }; proxy_uninstall')
        self.assertTrue(self.exists("etc/fusionbox/proxy/bin/sing-box"))
        self.assertFalse(self.exists("services"))

    def test_native_install_preserves_unknown_command(self):
        self.run_shell('''printf unrelated > "$(dirname "$SB_SH_BIN")/xray"
proxy_install <<< 1''', 1)
        self.assertEqual((self.root / "usr/local/bin/xray").read_text(), "unrelated")
        self.assertFalse(self.exists("download"))
        self.assertFalse(self.exists("etc/fusionbox/proxy"))


    def test_real_link_ownership(self):
        self.run_shell('''native
link "$P_BIN_DIR/sing-box" "$SB_SH_BIN"
_proxy_link_points_to "$SB_SH_BIN" "$P_BIN_DIR/sing-box" || exit 2
_singbox_233_installed && exit 3
rm "$P_BIN_DIR/sing-box"
_proxy_link_points_to "$SB_SH_BIN" "$P_BIN_DIR/sing-box"''', real_links=True)

    def test_real_upstream_link(self):
        self.run_shell('upstream; _singbox_233_installed', real_links=True)

    def test_upstream_declined(self):
        self.run_shell('upstream; confirm() { return 1; }; proxy_uninstall')
        self.assertFalse(self.exists("upstream"))
        self.assertFalse(self.exists("services"))

    def test_unknown_command_without_native_not_executed(self):
        self.run_shell('''mkdir -p "$SB_CORE_DIR/sh"
printf '#!/bin/bash\nexit 88\n' > "$SB_SH_BIN"
chmod +x "$SB_SH_BIN"
proxy_uninstall''')
        self.assertTrue(self.exists("usr/local/bin/sing-box"))
        self.assertFalse(self.exists("prompts"))

    def test_install_menu_preserves_failure_code(self):
        self.run_shell('_download() { printf "exit 38\n" > "$2"; }; proxy_install <<< 3', 38)

    def test_mock_install_success(self):
        self.run_shell('''_download() { printf 'exit 0\n' > "$2"; }
bash() { upstream; }
proxy_sb
_singbox_233_installed''')
        self.assertFalse(self.exists("etc/fusionbox/proxy"))
        self.assertFalse(self.exists("upstream"))



class ConfigValidationGuard(unittest.TestCase):
    """_proxy_rebuild_config 的内核校验守卫（v1.44.1 引入，本轮修复）。

    回归覆盖四个缺陷：
      1. 备份时机错误——备份发生在写入之后，"回滚"等于把坏配置还原成坏配置，
         旧的好配置在写入时就已永久丢失；
      2. 校验用磁盘上第一个存在的内核，而不是 current_backend 记录的活动后端；
      3. 三处 i18n 键名写错（0121b/0121c/0210 实为 0208/0209/0207），
         L 对未知键原样返回键名且 rc=0，用户只会看到乱码；
      4. 调用点忽略 return 1，校验失败仍 restart 服务，把坏配置加载进运行中的代理。
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="fusionbox-proxy-guard-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.posix = self.root.as_posix()
        if os.name == "nt":
            self.posix = "/" + self.posix[0].lower() + self.posix[2:]
        source = (ROOT / "src/modules/proxy.sh").read_text(encoding="utf-8")
        for prefix in ("/etc/", "/usr/local/", "/var/"):
            source = source.replace(prefix, self.posix + prefix)
        (self.root / "proxy.sh").write_text(source, encoding="utf-8")
        self.conf = self.root / "etc/fusionbox/proxy/conf"
        self.base = self.root / "etc/fusionbox/proxy"

    def run_guard(self, body, expected=0):
        i18n = ('FUSION_I18N_DIR="%s/src/i18n"\n'
                'source "%s/src/lib/i18n.sh"\n'
                '_i18n_init >/dev/null 2>&1 || true\n') % (ROOT.as_posix(), ROOT.as_posix())
        harness = """
for name in msg msg_info msg_warn msg_title msg_ok _log_write pause _require_root; do
  eval "$name() { :; }"
done
# msg_err 不吞掉：键名乱码类回归必须能被断言看见
msg_err() { echo "ERR $*" >> "$T/errors"; }
confirm() { return 0; }
# 记录 systemctl / proxy_service 调用：用来断言"校验失败后不得 restart"
systemctl() { echo "systemctl $*" >> "$T/services"; return 0; }
# proxy_service restart 内含 sleep 1 与 is-active 探测，测试里直接短路
proxy_service() { echo "svc:$1" >> "$T/services"; return 0; }
# stdin 被脚本本身占用，交互式 read 一律由桩喂值
read() { local __n="${!#}"; eval "$__n=\\${STUB_READ:-}"; return 0; }
ss() { return 1; }
mkdir -p "$P_BIN_DIR" "$P_CONF_DIR" "$P_BASE_DIR"
# 活动后端用 v2ray：_proxy_proto_supported 只对 xray/v2ray 放行协议，
# 用 sing-box 的话 proxy_add 会在协议校验阶段就返回 1，根本走不到内核校验守卫。
# 特意不选 xray——旧实现按 `for be in xray v2ray ...` 取磁盘上第一个存在的内核，
# 活动后端排在诱饵之后时才能区分出"用了错的内核"。
printf 'v2ray\\n' > "$P_BASE_DIR/current_backend"
printf '{"inbounds":[{"tag":"good","port":10000,"protocol":"dokodemo-door"}]}\\n' > "$P_CONF_DIR/good-10000.json"
"""
        script = i18n + 'source "$T/proxy.sh"\n' + harness + body + '\n'
        env = os.environ.copy()
        env["T"] = self.posix
        # 语言必须锁定：本类要断言"提示渲染成真实文案"，而开发机的 LANG 可能是
        # en_US.UTF-8（渲染英文）也可能未设置。锁 zh_CN 后断言才与运行环境无关。
        # 注意 FUSION_LANG 是在 common.sh::_load_config / fusion.sh 里接线的，
        # 这里只 source i18n.sh，所以直接给 LANG。
        env["LANG"] = "zh_CN.UTF-8"
        env.pop("LC_ALL", None)
        r = subprocess.run(["bash"], input=script, text=True,
                           capture_output=True, env=env, timeout=40)
        self.assertEqual(r.returncode, expected, r.stdout + r.stderr)
        return r.stdout

    def kernel(self, rc, name="v2ray"):
        """放一个可控返回值的内核桩，调用时把自己的名字写进 $T/kernel-calls。

        桩里必须显式写名字：bash 的 `$*` 不含 argv[0]，只记参数无法区分是哪个内核
        被调用（xray 是 `run -test -c`、v2ray 是 `test -c`、sing-box 是 `check -c`）。
        """
        return ('printf \'#!/bin/bash\\necho "KERNEL:%s $*" >> "$T/kernel-calls"\\nexit %d\\n\' '
                '> "$P_BIN_DIR/%s"; chmod +x "$P_BIN_DIR/%s";\n' % (name, rc, name, name))

    def text(self, name):
        p = self.root / name
        return p.read_text(encoding="utf-8") if p.exists() else ""

    def seed_old_config(self):
        return 'printf \'{"old":"good"}\\n\' > "$P_CONF_DIR/config.json"\n'

    def test_rollback_restores_previous_good_config(self):
        """缺陷1：校验失败必须回滚到旧的好配置，而不是把坏配置写回去。"""
        self.run_guard(self.kernel(1) + self.seed_old_config() + '_proxy_rebuild_config',
                       expected=1)
        self.assertEqual((self.conf / "config.json").read_text(encoding="utf-8"),
                         '{"old":"good"}\n',
                         '校验失败后必须恢复旧的好配置（备份时机不能晚于写入）')
        self.assertFalse((self.conf / ".config.json.prev").exists(),
                         '回滚后不应残留备份文件')

    def test_first_install_failure_leaves_no_broken_config(self):
        """无旧配置可回滚时，宁可不留配置，也不能把坏配置留给服务加载。"""
        self.run_guard(self.kernel(1) + '_proxy_rebuild_config', expected=1)
        self.assertFalse((self.conf / "config.json").exists(),
                         '首次安装校验失败时不得留下坏配置')
        self.assertIn("配置校验失败", self.text("errors"))

    def test_validation_uses_active_backend_not_first_binary(self):
        """缺陷2：必须用 current_backend 记录的内核校验，而不是磁盘上第一个存在的。

        活动后端是 v2ray，但磁盘上还有 xray（旧实现按 `for be in xray v2ray ...`
        取第一个存在的内核，会错选 xray 去校验一份 v2ray 配置）。
        """
        decoy = ('printf \'#!/bin/bash\\necho "WRONG-KERNEL:xray" >> "$T/kernel-calls"\\nexit 1\\n\' '
                 '> "$P_BIN_DIR/xray"; chmod +x "$P_BIN_DIR/xray";\n')
        self.run_guard(self.kernel(0) + decoy + '_proxy_rebuild_config')
        calls = self.text("kernel-calls")
        self.assertNotIn("WRONG-KERNEL", calls,
                         '不得用非活动内核校验：会拿 xray 去 test 一份 v2ray 配置')
        self.assertIn("KERNEL:v2ray", calls,
                      '必须用 current_backend 记录的 v2ray 校验，实际调用: ' + calls.strip())
        self.assertIn('"inbounds"', (self.conf / "config.json").read_text(encoding="utf-8"),
                      '活动内核校验通过，新配置应保留')

    def test_error_message_renders_real_text_not_key_names(self):
        """缺陷3：提示必须渲染成真实文案，不能出现键名乱码。"""
        self.run_guard(self.kernel(1) + self.seed_old_config() + '_proxy_rebuild_config',
                       expected=1)
        errs = self.text("errors")
        self.assertIn("配置校验失败", errs, "MSG_PROXY_0207 应渲染为真实文案")
        self.assertNotRegex(errs, r"MSG_[A-Z]+_[0-9A-Za-z]+",
                            "用户可见输出里出现未解析的键名: " + errs.strip())

    def test_add_does_not_restart_service_when_validation_fails(self):
        """缺陷4：校验失败时绝不能 restart 服务（否则坏配置照样进运行中的代理）。"""
        self.run_guard(self.kernel(1) + self.seed_old_config() + 'STUB_READ=1 proxy_add',
                       expected=1)
        calls = self.text("services")
        self.assertNotIn("restart", calls,
                         "校验失败后不得 restart 服务: " + calls.strip())
        self.assertEqual((self.conf / "config.json").read_text(encoding="utf-8"),
                         '{"old":"good"}\n', '主配置应回滚为旧的好配置')
        self.assertEqual(sorted(p.name for p in self.conf.glob("vless-*.json")), [],
                         '校验失败时新增的子配置应被清理，不留半成品')

    def test_add_restarts_service_when_validation_passes(self):
        """对照组：校验通过时正常 restart，证明上面的断言不是因为流程被短路。"""
        self.run_guard(self.kernel(0) + 'STUB_READ=1 proxy_add')
        calls = self.text("services")
        self.assertIn("restart", calls, "校验通过应正常重启服务: " + calls.strip())
        self.assertEqual(len(list(self.conf.glob("vless-*.json"))), 1)

    def test_del_restores_subconfig_when_rebuild_fails(self):
        """删除路径：重建校验失败时子配置必须还原，避免状态不一致。"""
        self.run_guard(self.kernel(1) + self.seed_old_config() + 'proxy_del "good-10000"',
                       expected=1)
        self.assertTrue((self.conf / "good-10000.json").exists(),
                        '校验失败时子配置应还原，否则出现「子配置已删、主配置回滚」的不一致')
        self.assertFalse((self.conf / "good-10000.json.fb-del-bak").exists(),
                         '不应残留删除备份文件')

    def test_del_removes_subconfig_when_rebuild_passes(self):
        """对照组：校验通过时子配置正常删除、不留备份。"""
        self.run_guard(self.kernel(0) + 'proxy_del "good-10000"')
        self.assertFalse((self.conf / "good-10000.json").exists())
        self.assertFalse((self.conf / "good-10000.json.fb-del-bak").exists())
        self.assertIn("restart", self.text("services"))

if __name__ == "__main__":
    unittest.main(verbosity=2)
