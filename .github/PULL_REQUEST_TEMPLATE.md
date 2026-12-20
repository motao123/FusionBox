## 改动说明

<!-- 这个 PR 解决什么问题 / 新增什么能力；关联 Issue（如有）：Fixes # -->

## 自检清单

- [ ] 已关联 Issue（如适用），一个 PR 只做一个主题
- [ ] 中英 README 的命令 / 内联代码 / 链接保持一致（`python3 scripts/docs_readme_gate.py`）
- [ ] 界面文案未改动，或已同步 `src/i18n/zh_CN.sh` 与 `src/i18n/en.sh` 并通过 `python3 scripts/i18n_audit.py`
- [ ] 语言键数变化后已执行 `python3 scripts/site_facts.py --write`
- [ ] 涉及版本发版时，版本相关文件已同步
- [ ] 没有提交内部台账、测试资产、临时文件（`.gitignore` 已覆盖）
- [ ] `bash -n` 与 `python3 -m py_compile` 通过；如需发布包，未修改 `.gitattributes` 的排除规则

## 验证记录

<!-- 本地/服务器上实际执行的命令与结果（脱敏） -->
