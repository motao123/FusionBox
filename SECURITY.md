# 安全策略（Security Policy）

## 支持的版本

仅最新 GitHub Release 接收安全修复；请先升级到最新正式版再复现问题。

## 私下报告漏洞

请**不要**在公开 Issue / PR / 讨论中披露漏洞细节、利用代码或个人敏感数据。

请在 GitHub 仓库使用 **Security → Advisories → Report a vulnerability**（私密漏洞报告）提交，尽量包含：

- 受影响版本与模块（`fusionbox version`、脱敏后的 `fusionbox doctor --json`）
- 复现步骤、最小配置或 PoC
- 影响评估与（如方便）修复建议

若该入口暂不可用，请开一个**不含细节**的 Issue，请维护者通过私密渠道联系你。
确认后我们会尽快回复，并在修复发布时致谢（如你愿意）。

## 范围

- 本仓库源码与发布资产：`install.sh`、`fusion.sh`、`FusionBox-v*.tar.gz`、`SHA256SUMS`
- 不包含：用户自行安装的第三方服务、官方脚本应用（不受管）、或你自行修改的配置与机器环境

## 使用时请留意

- FusionBox 的管理命令需要 root，请只在可信主机与可信 SSH 通道上运行，并妥善保管登录凭据。
- 告警凭据（`/etc/fusionbox/notify.conf`，含 Telegram / Webhook）与受管应用机密 env 文件均为 0600，
  请勿提交、截图或公开；`fusionbox system notify webhook show` 只显示主机，不打印完整 URL。
- `fusionbox report --html` 生成的体检报告包含主机名与系统信息，对外分享前请自行脱敏。
- 建议开启 SSH 密钥登录、最小权限与定期 `fusionbox doctor` / 备份。
