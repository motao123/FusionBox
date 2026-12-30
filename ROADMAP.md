# FusionBox 路线图（Roadmap）

> 本文件是面向使用者的公开路线图，说明**接下来优先做什么、什么不做、以及如何参与**。
> 路线图不是交付承诺，不含日期；优先级会根据 Issue 👍、Discussions 讨论与真实使用反馈调整。
> 已发布版本的逐版变化见 [docs/release-notes.md](docs/release-notes.md)。

## 设计原则

决定一个想法是否进入路线图的，是下面几条固定取舍：

- **安全模型优先**：受管应用默认无特权、不挂载 Docker socket、不默认使用 host 网络；需要 privileged、宿主机配置注入或 Docker socket 才能运行的应用不进入受管目录。
- **关键变更可回滚**：涉及写入、重建、切换的操作应可预检、可验证，失败不留下半成品；整盘重装、清理、卸载等破坏性操作必须显式确认并说明不可逆范围。
- **只做可验证的能力**：无法在真实环境验证的能力保持明确的边界说明，不夸大覆盖范围。
- **数据留在本机**：匿名统计默认关闭；凭据只通过受保护文件或标准输入传递，不出现在命令行参数。

## 已交付（摘要）

- **9 大模块**：代理管理、系统运维、网络诊断、建站与证书、Docker 与受管应用市场、工作区、集群等，详见 [用户指南](https://motao123.github.io/FusionBox/guide.html)。
- **受管应用市场**：声明式目录 + 内置模板，覆盖安装、状态、健康检查、事务化更新/回滚、备份恢复、卸载与域名/TLS 映射；目录持续按安全模型扩容。
- **运维自动化**：云备份（rclone 任意文件/目录与定时 `--include`；`push-path` 附带逐文件 SHA-256 清单、`verify` 校验完整性与成员安全、`restore` 安全恢复到新目录并支持 `--dry-run` 演练）、Docker 镜像自动更新与失败回滚、安全基线只读审计、资源与证书到期提醒、Webhook 通知、定时健康巡检、Prometheus 指标与只读 MCP。
- **代理增强**：分享链接与订阅导出、本地订阅 HTTP 服务、分享/订阅二维码、多用户与流量配额、Cloudflare DDNS 与 Tunnel 一键安装。
- **公开文档**：双语 README、[用户指南](https://motao123.github.io/FusionBox/guide.html)、[发布说明](docs/release-notes.md)与真实终端演示图。

## 近期优先（Next up）

1. **受管应用目录继续扩充**：优先收录单容器、可降权运行、无需宿主机配置注入的应用；多容器应用会在不突破安全模型的前提下评估（依赖 Docker socket、privileged、宿主机 sysctl 或外部配置文件注入的应用会明确标注为不支持）。
2. **备份与恢复体验**：任意路径云备份已支持手动/定时上传、逐文件完整性清单、`verify` 校验、`restore --dry-run` 演练与安全恢复到新目录；继续补齐原地恢复、保留策略与跨机迁移演练体验。
3. **告警与通知联动**：把更多自动化任务的结果（更新回滚、备份失败、证书/磁盘趋势等）统一接入 Webhook / 通知渠道。
4. **自动化任务的可观测性**：统一定时任务的状态、日志与最近结果查看方式，降低排障成本。
5. **文档与演示**：补充真实终端演示图、场景化指南与常见问题；持续维护中英双语文档与公开的[诚实边界](README.md#诚实边界)。

## 明确不做（安全边界与取舍）

- **不做完整 Web 管理面板**：FusionBox 保持 SSH 友好的命令行工具定位，避免引入长期运行的 Web 控制面与额外攻击面。
- **不把需要 Docker socket、privileged 或宿主网络的面板/应用纳入受管目录**（例如依赖 Docker socket 的容器管理面板）。
- **不自动替用户决定内存策略**（如自动补 Swap），不重造完整时序监控/状态页（可对接现有 Prometheus / Webhook）。
- **不内置商业推广、联盟链接**；不收集或上传用户数据。
- **不把测试资产与内部台账随仓库发布**（发布包不含 `tests/`）；回归测试只在本地与验证环境执行。

## 如何参与

- **使用问答、想法、经验分享**：GitHub Discussions → https://github.com/motao123/FusionBox/discussions
- **可复现 Bug 与明确的功能请求**：GitHub Issues（按模板提交，敏感信息请先脱敏）→ https://github.com/motao123/FusionBox/issues
- **安全漏洞**：请勿公开披露，按 [SECURITY.md](SECURITY.md) 私密报告。
- **贡献代码或文档**：见 [CONTRIBUTING.md](CONTRIBUTING.md)；提交前请通过仓库门禁检查。
- 给路线图相关 Issue / Discussion 点 👍、补充你的使用场景，会直接帮助我们判断优先级。

## English summary

FusionBox is an SSH-friendly Linux server management toolkit. This public roadmap lists near-term priorities (expanding
the managed app catalog within the security model, backup/restore UX including per-file integrity manifests,
verification, restore rehearsal and safe restore, notification integration, observability of scheduled tasks,
documentation and demos), explicit non-goals (no full web panel, no Docker-socket/privileged managed apps, no automatic
swap tuning, no bundled tests), and how to participate via GitHub Discussions, Issues, security advisories and pull
requests. It is not a delivery commitment and carries no dates; priorities follow community feedback.
