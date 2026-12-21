# 参与贡献（Contributing）

感谢愿意改进 FusionBox！请先读下面几件事。

## 报告问题

- 使用 Issue 模板（**Bug 反馈** / **功能建议**），一个 Issue 只谈一件事。
- Bug 反馈请附上 `fusionbox version`、`fusionbox doctor --json` 的关键信息、复现步骤与期望/实际。
  **提交前请去掉主机名、IP、域名、令牌等敏感信息**。
- 使用问答、想法与经验分享欢迎到 [GitHub Discussions](https://github.com/motao123/FusionBox/discussions)；
  未来方向与明确不做见公开 [ROADMAP.md](ROADMAP.md)。
- 安全漏洞请不要公开开 Issue 或 Discussion，按 [SECURITY.md](SECURITY.md) 私密报告。

## 提交改动

- 建议先开 Issue 对齐范围，再发 Pull Request（PR 模板带自检清单）。
- 从 `main` 切出分支；提交信息使用 `<type>: <中文摘要>`（如 `feat` / `fix` / `docs` / `chore` / `refactor` / `test`）。
- 仓库门面与本地约束（CI 会校验其中大部分）：
  - 中英 README 由 `scripts/docs_readme_gate.py` 强制对齐（命令、内联代码、链接一致）；改文案两份一起改，
    英文 README 避免中文标点与 em dash / 弯引号等非 ASCII 排版字符。
  - 界面文案走语言包 `src/i18n/zh_CN.sh` 与 `src/i18n/en.sh`（键与占位符一一对应），并跑
    `python3 scripts/i18n_audit.py`；键数变化后跑 `python3 scripts/site_facts.py --write`。
  - 版本相关：`version.txt`、`src/init.sh`、两份 README 徽章与当前版本行、`docs/index.html`、
    `docs/release-notes.md` 顶部小节需一致。
  - 不要提交内部台账文档、测试资产与临时文件（`.gitignore` 已覆盖）。
  - 新增/调整站点事实数字请更新 `docs/index.html` 的 `data-fact`（`scripts/site_facts.py` 会校验）。
- 发 PR 前本地可跑：

```bash
bash -n fusion.sh install.sh src/init.sh src/lib/common.sh src/lib/deploy.sh src/lib/completion.sh src/modules/*.sh src/i18n/*.sh
python3 -m py_compile src/lib/*.py scripts/*.py
python3 scripts/i18n_audit.py
python3 scripts/docs_readme_gate.py
python3 scripts/site_facts.py
python3 scripts/deploy_exposure_audit.py
```

## 行为准则

参与本项目的讨论与贡献即视为同意遵守 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。
