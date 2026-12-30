<div align="center">

<img src="docs/generated/logo.svg" alt="FusionBox terminal icon" width="92">

# FusionBox

**一条命令，接管整台 Linux 服务器**

9 大模块 · 75 款软件市场 · 22 个受管条目 · 双语 3486 键 · 关键变更可回滚

[![version](https://img.shields.io/badge/version-1.75.0-blue)](https://github.com/motao123/FusionBox/releases)
[![CI](https://github.com/motao123/FusionBox/actions/workflows/release.yml/badge.svg)](https://github.com/motao123/FusionBox/actions/workflows/release.yml)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![platform](https://img.shields.io/badge/Linux-Debian%20%7C%20Ubuntu%20%7C%20CentOS%20%7C%20Alpine-orange)](#附录)
[![GitHub 主包下载量](https://img.shields.io/endpoint?url=https%3A%2F%2Fmotao123.github.io%2FFusionBox%2Fgenerated%2Fgithub-downloads-shield.json)](https://github.com/motao123/FusionBox/releases)
[![GitHub Stars](https://img.shields.io/github/stars/motao123/FusionBox)](https://github.com/motao123/FusionBox/stargazers)
[![Docs](https://img.shields.io/badge/docs-online-2ea44f)](https://motao123.github.io/FusionBox/guide.html)
[![Discussions](https://img.shields.io/badge/discussions-open-1f883d)](https://github.com/motao123/FusionBox/discussions)

[简体中文](README.md) | [English](README.en.md) | [在线文档](https://motao123.github.io/FusionBox/guide.html) | [路线图](ROADMAP.md) | [发布记录](https://github.com/motao123/FusionBox/releases) | [参与贡献](CONTRIBUTING.md)

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/motao123/FusionBox/main/install.sh)
```

<sub>Debian · Ubuntu · CentOS · RHEL · Fedora · Alpine　｜　amd64 / arm64　｜　需要 root　｜　Bash 为主，受控 Python 辅助</sub>

</div>

---

## 目录

| 了解项目 | 使用与参考 |
|---|---|
| [FusionBox 是什么](#fusionbox-是什么) | [能力地图](#能力地图) |
| [核心能力](#核心能力) | [受管应用市场](#受管应用市场) |
| [演示](#演示) | [质量与验证](#质量与验证) |
| [快速开始](#快速开始) | [最近更新](#最近更新) |
| [参与贡献](#参与贡献) | [命令参考](#命令参考) |
| [诚实边界](#诚实边界) | [附录](#附录) |
| [鸣谢](#鸣谢) | [开源协议](#开源协议) |

---

## FusionBox 是什么

**FusionBox 是面向 Debian / Ubuntu / CentOS / RHEL / Fedora / Alpine 的 SSH 友好 Linux 服务器运维工具箱。** 它把系统管理、网络诊断、建站与证书、Docker 与受管应用、代理、WARP、工作区和集群收进一条命令与一套重视备份、回滚和可验证性的操作模型。目标不是替代 Web 面板，而是成为「在 SSH 里把服务器管明白」的那张工作台。

它适合希望用脚本和终端掌控服务器、又不愿牺牲安全边界的个人开发者、站长与运维团队。相比把命令粘来粘去，FusionBox 把高风险动作做成可预检、可确认、可 JSON 机读的流程，并标明哪些步骤可回滚、哪些破坏性操作不可逆，以及验证到了哪一层。

**设计取舍：**

- **关键变更可回滚。** 改配置先暂存、再备份、写后校验，失败自动回滚——不留下「改了一半」的机器；整盘重装、清理、卸载等破坏性操作会显式确认并标注不可逆范围。
- **拼错子命令会得到明确提示。** 模块内未知子命令给出可执行的下一步并以退出码 2 结束，不会静默进入菜单；顶层未知命令以退出码 1 结束。无参数打开模块菜单时请使用交互终端。
- **受管应用数据驱动。** 声明式目录加内置模板，镜像 digest 固定、只暴露 localhost、内存/CPU/PID 限额、真实健康检查、磁盘预检；安装、更新、备份、卸载、重装全生命周期可测。
- **只声明会被读取的配置。** `config.yaml` 里每个键都对应真实读取点，避免「改了开关却没生效」。
- **验证结论分档记录。** 本地 mock / 隔离夹具 / 真机实测 / 未验证四档分开标注，不做「应该能行」的承诺。

| 更适合 | 不太适合 |
|---|---|
| 习惯 SSH 与命令行，希望服务器从初始化到长期运维都有章法的个人、站长和小团队 | 希望所有操作都在浏览器里点选完成、不接受命令行的用户 |
| 需要可回滚更新、备份恢复、受控应用部署和可脚本化接入的 VPS / 独立服务器场景 | 需要多租户、计费、企业级 RBAC 的商业托管平台 |
| 想把 JSON、Prometheus、MCP、Webhook 接进自动化流水线的运维工作流 | 依赖 Docker socket 管理面板、host 网络或 privileged 容器的应用 |

> 更完整的取舍与当前未验证项见 [ROADMAP.md](ROADMAP.md) 与[诚实边界](#诚实边界)。

---

## 核心能力

- **备份与恢复闭环**：`push-path` 归档附带 manifest v2，记录逐文件 SHA-256 与元数据；`cloud-backup verify` 校验完整性与成员安全；`restore --dry-run` 先做恢复演练，再安全恢复到新目录；Compose 事务化恢复、数据库逻辑备份、系统备份和 Docker 自动更新失败回滚同样覆盖。
- **受管应用生命周期**：`market managed install/status/update/backup/uninstall` 数据驱动，固定镜像 digest、仅 localhost 发布、资源限额、真实健康检查与磁盘预检；多容器应用支持依赖顺序、换镜像与回滚。
- **自动化与通知**：Docker 镜像自动更新、定时健康巡检、证书/磁盘提醒、代理配额执行、云备份调度统一接入 Webhook / Telegram；`system tasks` 汇总定时任务状态与日志末尾，`system notify send` 可从脚本手动发送通知。
- **网络、代理与建站**：Xray / v2ray / sing-box 多后端，VLESS / VMess / Trojan / Hysteria2 / TUIC / Shadowsocks；DDNS、Cloudflare Tunnel、测速与解锁检测；LNMP / LAMP、SSL 签发续期、反向代理、L4 转发与站点备份。
- **SSH 友好、可脚本化**：帮助体系只读可查；模块内未知子命令返回稳定退出码 2（顶层未知命令为 1）；`--json` 覆盖主要命令；bash 补全实时读取模块；中英双语环境（3486 键对等）；Prometheus 指标、只读 MCP 与集群健康汇总。
- **诚实验证与供应链**：同步 CI 静态门禁、真实服务器与真机验收、四档验证标注；发布附带 SHA-256 校验和与 CycloneDX SBOM，测试资产不随包发布。

---

## 演示

以下为真实命令输出的结构示意，实际数值随机器而变。

<p align="center"><img src="docs/generated/demo-cli.svg" alt="FusionBox CLI doctor, backup push, update-check and alerts" width="720"></p>
<p align="center"><sub>doctor · cloud-backup push · docker update-check · system alerts</sub></p>

<p align="center"><img src="docs/generated/demo-market.svg" alt="FusionBox managed applications and cloud backup demo" width="720"></p>
<p align="center"><sub>managed app install/status · cloud-backup push-path · proxy subscription QR</sub></p>

<p align="center"><img src="docs/generated/demo-backup.svg" alt="FusionBox manifest v2 verification and restore rehearsal demo" width="720"></p>
<p align="center"><sub>manifest v2 逐文件校验 · verify · restore --dry-run 演练</sub></p>

---

## 快速开始

**一键安装（推荐）**

```bash
# 安装最新版本（自动补齐缺失依赖；命令本身需要系统已带 curl 或 wget）
bash <(curl -fsSL https://raw.githubusercontent.com/motao123/FusionBox/main/install.sh)

# 安装 / 回滚到指定版本（校验该 tag 的 SHA256SUMS；失败不会回退到其他版本）
bash <(curl -fsSL https://raw.githubusercontent.com/motao123/FusionBox/main/install.sh) --version v1.75.0

# 常用入口（安装同时创建快捷命令 fb / FB）
fusionbox                         # 进入交互主菜单
fusionbox doctor                  # 只读环境自检（--json 机读）
fusionbox update                  # 更新到最新 Release
fusionbox uninstall               # 卸载 FusionBox 本体（不删除已安装服务）
```

> [!WARNING]
> FusionBox 需要 root 权限并会修改系统服务、配置与容器。请先在可回滚环境或测试机评估，并阅读[诚实边界](#诚实边界)与 [SECURITY.md](SECURITY.md)；生产环境请先做好备份。

> [!NOTE]
> `help` 与 `doctor` 等只读命令不要求 root，适合先探查环境。完整命令可按[命令参考](#命令参考)或[在线文档](https://motao123.github.io/FusionBox/guide.html)展开。

| 项目 | 要求 |
|---|---|
| 支持系统 | Debian / Ubuntu / CentOS / RHEL / Fedora / Alpine |
| CPU 架构 | amd64 / arm64 |
| 运行权限 | root（只读帮助与自检非 root 可用） |
| 基础依赖 | bash、curl 或 wget；其余依赖由安装器补齐 |
| 可选组件 | Docker + Compose v2（受管应用、Compose 备份与迁移） |

装好后可以从这些入口开始：

```bash
fusionbox system tools                # 系统工具箱（SSH/防火墙/磁盘/用户管理/加固向导）
fusionbox market managed catalog      # 受管应用市场（模板动态读取，一键部署/备份/卸载）
fusionbox network bench               # VPS 评测矩阵（YABS/Bench/回程路由等）
fusionbox doctor                      # 环境自检（只读，--json 可机读）
fusionbox search ssh                  # 在 9 个模块帮助里按关键词搜索
```

<details>
<summary><strong>GitHub 访问受限时的备用安装（CNB 镜像，资产与 GitHub 逐字节一致）</strong></summary>

安装器在 GitHub 不可达时会自动改走 CNB 镜像（最新 tag 由 CNB 的 `-/releases/latest` 重定向发现，仍过 SHA256 校验）。也可以手动下载：

```bash
tag="$(curl -fsSI https://cnb.cool/code_free/FusionBox/-/releases/latest | sed -n 's#.*-/releases/tag/##p' | tr -d '\r')"
curl -fsSL "https://cnb.cool/code_free/FusionBox/-/releases/download/$tag/FusionBox-$tag.tar.gz" -o /tmp/fb.tar.gz
curl -fsSL "https://cnb.cool/code_free/FusionBox/-/releases/download/$tag/SHA256SUMS" -o /tmp/SHA256SUMS
(cd /tmp && sha256sum -c SHA256SUMS) && tar xzf /tmp/fb.tar.gz -C /tmp && bash /tmp/FusionBox/install.sh
```

</details>

<details>
<summary><strong>帮助、补全与多语言</strong></summary>

```bash
fusionbox lang en                     # 切换界面语言（zh_CN / en / auto）
fusionbox help                        # 总帮助：9 大模块 + 全局命令
fusionbox help system                 # 模块详细帮助（含命令清单 + 本机实时状态行）
fusionbox system help                 # 等价写法，正文相同
fusionbox help sys                    # 别名同样可用（p/net/w/tools/m/ws/cl ...）
fusionbox panels docker help          # 子分发也能取帮助
fusionbox completion bash             # 输出 bash 补全脚本
```

帮助体系只读，非 root 也能查；补全脚本可用 `eval "$(fusionbox completion bash)"` 启用（候选子命令在补全时实时读取已安装的 `src/modules/*.sh`，新增子命令无需改补全表）。

> 模块帮助末行「本机状态」是对宿主机的实时只读探测（Docker 是否响应、装了哪些组件），探测上限 3 秒；同一台机器两次调用可能合法地不同，帮助正文不会。

</details>

---

## 能力地图

| 模块 | 命令 | 一句话 |
|------|------|------|
| 代理管理 | `fusionbox proxy` | 多后端代理（Xray / v2ray / 233boy sing-box） |
| 系统管理 | `fusionbox system` | BBR、基准测试、备份、SSH、防火墙、定时任务、磁盘、时区、回收站、救援指引 |
| 网络工具 | `fusionbox network` | IP 查询、流媒体检测、测速、DNS、路由追踪、端口检测 |
| 网站部署 | `fusionbox web` | LNMP、SSL、17 种应用部署、反向代理、L4 转发、站点备份 |
| 面板工具 | `fusionbox panels` | Docker 完整管理、宝塔 / 1Panel / FRP / Aria2 / 哪吒 |
| 应用市场 | `fusionbox market` | 75 款软件一键安装（10 个分类）+ 受管模板生命周期 |
| WARP 管理 | `fusionbox warp` | Cloudflare WARP 安装、Proxy 模式、流媒体解锁 |
| 后台工作区 | `fusionbox workspace` | 编号工作区 w1–w10（tmux / screen 自动选择） |
| 集群控制 | `fusionbox cluster` | 多机批量管理、游戏服务端、OCI 只读识别、k 命令、中文速查表 |

<details>
<summary><strong>展开：各模块的详细能力</strong></summary>

| 模块 | 详细能力 |
|---|---|
| `proxy` | Xray-core / v2ray-core / **233boy sing-box（推荐）**；协议 VLESS（含 Reality）、VMess、Trojan、Hysteria2、TUIC、Shadowsocks、SOCKS5；传输 TCP / WebSocket / gRPC / HTTPUpgrade；多配置自动合并、分享链接生成、按后端校验协议组合 |
| `system` | 系统信息、BBR（含 BBR2 / BBRplus / 魔改 / Lotserver / xanmod）、CPU 与磁盘基准、网络测速、实时监控、备份恢复、系统清理；工具箱含 SSH 密钥、防火墙（UFW/iptables/Fail2Ban）、cron、磁盘分区与挂载、29 城市时区一键切换 + IANA 自定义 + NTP、回收站、文件管理器、rsync 同步任务 |
| `network` | IPv4/IPv6 与 ISP 信息、Netflix/YouTube/ChatGPT/TikTok/Disney+/Bilibili 解锁检测、上下行测速、多 DNS 解析对比、Traceroute、端口探测、网卡管理 |
| `web` | LNMP / LAMP 一键安装、站点创建与 Nginx 虚拟主机、certbot 自动签发（支持本地 Pebble 与 LE staging 两条验证路线）、数据库与用户权限、17 种应用内置部署、反代与负载均衡、Stream L4 转发、站点克隆、站点数据备份、调优档位与 brotli |
| `panels` | Docker 安装与完整管理（容器/镜像/Compose/网络/卷/清理/备份迁移/daemon.json）、容器端口封禁（DOCKER-USER）、宝塔 / 1Panel / X-UI、Aria2 / Rclone / FRP / 哪吒监控；rclone 云备份 `push-path` / `verify` / `restore`（manifest v2 逐文件校验、`--dry-run` 演练） |
| `market` | 75 款软件、10 个分类；`managed` 子命令为数据驱动 Compose 生命周期（见下节） |
| `warp` | WARP 安装卸载、Proxy 模式（不断 SSH）、IP 与解锁状态检测、出站配置示例 |
| `workspace` | 编号工作区 w1–w10，tmux / screen 自动选择，支持命令注入 |
| `cluster` | 节点增删、批量执行、文件同步、SSH 出站收藏；游戏服务端（Minecraft Java/Bedrock、Terraria、Palworld）；OCI 只读识别与保活状态；`k` 命令快捷方式 |

</details>

---

## 受管应用市场

`fusionbox market managed` 是一套数据驱动的 Compose 生命周期：digest 固定镜像、localhost 发布、内存/CPU/PID 限额、真实健康检查、磁盘预检，提供安装、状态、更新、备份、卸载与重装等操作入口；已有覆盖单容器、多容器与声明式条目的真机验收，各条目的具体验证范围以模板说明与[诚实边界](#诚实边界)为准。

当前目录共 **22 个条目**：10 个内置模板 + 12 个声明式条目（含声明式示例 ntfy-v1 与不可安装的安全夹具 docker-admin-example）。模板、镜像 digest、端口与健康检查以 `fusionbox market managed catalog --json` 的实际输出为准；声明式条目的来源与权限边界由目录 JSON 显式声明，不靠隐藏约定。

| 模板 | 来源 | localhost 端口 | 一句话 |
|---|---|---|---|
| nginx | 内置 | 8080 | 静态站点（只读内容卷，支持域名映射） |
| ntfy | 内置 | 8081 | 本机通知（24h SQLite 缓存，无认证、无附件） |
| uptime-kuma | 内置 | 8082 | 拨测 / 状态页 |
| ddns-go | 内置 | 8083 | 动态域名解析 Web UI |
| new-api | 内置 | 8084 | LLM API 网关与计费（首启无认证，先设管理员） |
| lobe-chat | 内置 | 8085 | 聚合 ChatGPT / Claude / Gemini / Ollama |
| open-webui | 内置 | 8086 | Ollama / OpenAI 自托管对话前端 |
| n8n | 内置 | 8087 | 工作流自动化（SQLite 具名卷） |
| openlist | 内置 | 8088 | 多存储文件列表 / WebDAV（Alist 分支） |
| navidrome | 内置 | 8089 | 音乐流媒体（data + music 双卷，music 只读） |
| vocechat | 声明式 | 3009 | 自托管团队即时通讯 |
| umami | 声明式 | 8090 | 隐私友好的网站分析（PostgreSQL；首次默认 admin / umami，生产前改密码与 APP_SECRET） |
| rocketchat | 声明式 | 8091 | 开源团队聊天与协作（MongoDB；首访网页向导创建管理员；单机 Mongo 模式） |
| docker-admin-example | 声明式（不可安装） | 8092（夹具） | 安全夹具：显式 Docker socket 高权限分类示例，不可安装 |
| ntfy-v1 | 声明式（示例） | 8095 | 声明式目录示例：固定摘要的本地 ntfy 通知服务 |
| litellm | 声明式 | 8097 | 100+ LLM API 模型网关（+PostgreSQL；密钥安装时生成并写入 0600 文件） |
| twofauth | 声明式 | 8098 | 自托管 2FA（TOTP / HOTP / Steam Guard；Laravel + SQLite） |
| nexterm | 声明式 | 8099 | 自托管 SSH / VNC / RDP / SFTP 远程管理台（不挂 Docker socket） |
| vaultwarden | 声明式 | 8100 | Bitwarden 兼容的开源密码管理器（首个账号注册后关闭注册；ADMIN_TOKEN 可选） |
| memos | 声明式 | 8101 | 自托管轻量笔记 / 微博（Go + SQLite，默认 private，首位用户为管理员） |
| actual-budget | 声明式 | 8102 | 本地优先的记账 / 家庭预算（1001:1001，cap_drop ALL） |
| changedetection | 声明式 | 8103 | 网页变更监控（默认 HTTP 抓取；Playwright 抓取可选） |

> 上表是人工维护的目录快照；新增、撤销或换镜像后，请以 `fusionbox market managed catalog --json` 与受管应用帮助为准。标注「不可安装」的夹具只用于验证高权限分类与拒绝路径。

---

## 质量与验证

> 当前代码与 v1.74.0 功能相同；本节数据来自 v1.74.0 最终提交的本地/服务器回归，以及 1.75.0 文档改版的静态门禁。历史真机验收基线单独标注，不冒充当前结论。

| 验证层 | 当前结论 |
|---|---|
| 快速回归 | `bash tests/run_checks.sh`：**257 / 257**（Linux 静态门禁） |
| 完整回归 | `bash tests/comprehensive_test.sh`：**bash 3 项 + Python 57 模块，RC=0** |
| 备份恢复专项 | manifest **31 / 31**、restore **144 / 144**、hardening **9 / 9**、paths **17 / 17**、cloud-backup **48 / 48** |
| 真实环境 | Debian 13 验证服务器：部署 v1.74.0 + 真实 rclone v1.76.1 端到端 **59 / 59**；v1.73 POSIX 安全探针 **27 / 27**；`doctor` OK 10 / WARN 0 / FAIL 0 |
| 真机验收脚本 | 历史基线 v1.43.10（Ubuntu 22.04 全新环境）**9 / 9**；`two_host.sh` 于 2026-12-19 在 Debian 13 复跑 **36 / 36** |

> `tests/` 测试资产不入库：只存本地与验证服务器（`.gitignore` 标记 + `.gitattributes` 的 `export-ignore` 双保险），发布包不含测试；完整回归在本地与验证服务器执行。

CI 只做静态检查（GitHub / CNB 同一口径）：脚本语法、Python 字节码、i18n 双语契约、README 双语闸门、版本一致性、上游 URL 存活巡检等；tag 触发 Release 构建、SBOM 与 SHA256SUMS。

<details>
<summary><strong>历史真机验收基线（v1.43.10，Ubuntu 22.04 全新环境，Docker CE 29.8.1 + Compose v5.5.1）</strong></summary>

| 真机验收脚本 | 覆盖 | 计数 |
|---|---|---|
| `container_lifecycle.sh` | 容器完整生命周期 | 17 / 17 |
| `market_app_expansion.sh` | 受管模板安装 → HTTP → 卸载保留卷 → 数据复用重装 | 11 / 11 |
| `market_multicontainer.sh` | 多容器（umami + PostgreSQL）：依赖顺序、换镜像、回滚、数据复用 | 34 / 34 |
| `two_host.sh` | 两主机编排、sshout connect、rsync 远端、灾备传输（第二台主机由容器扮演） | 36 / 36 |
| `openssh_switch.sh` | OpenSSH 候选切换与回滚（容器扮演生产，断言宿主配置未变） | 32 / 32 |
| `acme_pebble.sh` | 本地 Pebble：签发 → 受管 TLS 装配 → 真实续期 → 失败回滚 | 25 / 25 |
| `acme_staging.sh` | Let's Encrypt staging：真实 DNS + 真实 HTTP-01 签发 | 16 / 16 |
| `netopt_sysctl.sh` | 内核网络参数真实改值 + 快照恢复零漂移 | 11 / 11 |
| `cloudflare_guard.sh` | CF 负载自适应开盾 + API 封 IP（最小权限 Token） | 21 / 21 |

</details>

---

## 最近更新

> 当前版本 **v1.75.0**

<!-- 发布槽位：下一版本发布时，将本节替换为新版本 3-5 行摘要；完整历史段落归档到维护者变更记录（保持时间倒序）。 -->

- **README 全面改版**：参考 Coolify、Nezha Monitoring、Komari、1Panel、Uptime Kuma 等开源项目的信息架构，新增「FusionBox 是什么」「核心能力」「演示」「质量与验证」「参与贡献」等分区，重排徽章、目录、快速开始、升级与卸载入口，让新读者在第一屏看懂定位、适用人群和下一步
- **事实与口径校正**：受管应用清单补全为 22 个条目（10 个内置 + 12 个声明式，含声明式示例与不可安装安全夹具）；质量数据更新为 `run_checks` 257/257、comprehensive bash 3 + Python 57、manifest/restore 等专项与真实 rclone 端到端 59/59；i18n 3486 键；历史 v1.43.10 数据单独标注为历史基线
- **品牌视觉与文档入口**：新增终端图标 `docs/generated/logo.svg` 与备份校验/恢复演练演示图 `docs/generated/demo-backup.svg`；统一文档、路线图、发布记录、Discussions、Issues、贡献指南与安全策略入口；功能与 v1.74.0 相同，无破坏性变更

---

## 命令参考

以下按模块折叠，全部命令与说明逐字保留（展开查看）：

<details>
<summary><strong>跨模块常用命令速查</strong></summary>

```bash
fusionbox system users           # 用户管理 (list/add/del/sudo/unsudo/passwd)
fusionbox system hardening       # SSH 加固：新建密钥用户并收紧 root 登录
fusionbox system fail2ban        # Fail2Ban 面板 (状态/解封/日志/参数/卸载)
fusionbox system env             # 环境变量管理 (list/show/check/edit)
fusionbox system rsync           # rsync 同步任务 (add/list/run/cron)
fusionbox system file            # 文件管理器 (ls/cat/cp/mv/del/tar/send)
fusionbox panels docker port-block  # 容器端口封禁 (DOCKER-USER, list/add/del)
fusionbox panels docker uninstall   # Docker 一键卸载 (YES 门禁)
fusionbox workspace work            # 编号工作区 (tmux w1-w10, 命令注入)
fusionbox cluster sshout            # SSH 出站收藏 (add/list/rm/connect)
fusionbox market managed install uptime-kuma / ddns-go   # 受管模板扩容
fusionbox market managed install new-api                 # LLM API 网关受管模板
fusionbox market managed install lobe-chat/open-webui/n8n/openlist/navidrome  # 五款新模板
fusionbox market managed install vaultwarden/memos  # 受管应用（密码管理 / 轻量笔记）
fusionbox market managed install actual-budget/changedetection  # 受管应用（记账 / 网页变更监控）
fusionbox web tune                  # 调优档位 (standard/high/restore)
fusionbox web brotli                # brotli 压缩开关
fusionbox web clone                 # 站点克隆 (目录+配置+可选 WP 库)
fusionbox web uninstall-lnmp        # 卸载 LNMP (YES 门禁+配置备份)
fusionbox update --cron on|off      # 自动更新开关 (每周)
fusionbox doctor                   # 环境自检（只读；--json 机读）
fusionbox search <关键词>           # 跨模块搜索帮助
fusionbox completion bash          # 输出 bash 补全脚本
fusionbox status --json             # 机器可读状态快照（非 root 可用）
fusionbox market managed catalog --json  # 机器可读受管目录
fusionbox market official installed # 官方脚本应用安装登记
fusionbox metrics                  # Prometheus 文本指标（--textfile 写文件）
fusionbox mcp                      # 只读 MCP stdio 服务器（供 AI Agent）
fusionbox cluster health --json    # 多机健康巡检汇总
fusionbox panels docker logs <NAME> --tail 200  # 容器日志（末尾 200 行）
fusionbox panels docker stats [NAME] [--json]  # 容器资源快照（--json 为 NDJSON）
fusionbox panels docker update-check [--json]  # 镜像 digest 对比远程仓库，检测可更新
fusionbox panels docker auto-update [--dry-run] [--json]  # 自动更新过期镜像（健康检查失败自动回滚，schedule 定时）
fusionbox panels cloud-backup push <FILE> <remote:path>  # rclone 云备份目标（status/push/pull/list）
fusionbox panels cloud-backup schedule install <remote:dir>  # 每日定时备份已注册项目并上传（--hour / --keep / --include）
fusionbox panels cloud-backup push-path /etc/fusionbox r2:mybucket/fusionbox  # 任意文件/目录打包 tar.gz 上传
fusionbox panels cloud-backup verify <REMOTE:FILE> [--sha256 <HEX>]  # 下载校验 SHA-256/tar.gz 完整性与成员安全
fusionbox panels cloud-backup restore <REMOTE:FILE> /root/restore --confirm  # 安全恢复到新建或空目录（拒绝覆盖）
fusionbox panels cloud-backup restore <REMOTE:FILE> /root/restore --confirm --dry-run  # 恢复演练：校验 manifest/目标/空间，不创建目标、不留暂存
fusionbox network ddns run --json  # Cloudflare DDNS 更新（set/show/install/status/off）
fusionbox network tunnel cloudflared install --token-stdin  # Cloudflare Tunnel 一键安装（systemd）
fusionbox market managed outdated [--json]  # 检查受管应用目录更新
fusionbox report --html <FILE>     # 生成自包含 HTML 体检报告（- 输出到 stdout）
```

</details>

<details>
<summary><strong>1. 代理管理 (<code>fusionbox proxy</code>)</strong></summary>

多后端通用代理管理，支持一键安装和配置：

- **支持后端**：Xray-core、v2ray-core、**233boy/sing-box（推荐）**（Clash.Meta 的配置 schema 与本模块生成的 Xray JSON 不兼容，本模块不安装、不管理）
- **支持协议**：VLESS(含 Reality)、VMess、Trojan、Hysteria2、TUIC、Shadowsocks、SOCKS5
- **传输方式**：TCP、WebSocket、gRPC、HTTPUpgrade
- **配置管理**：自动合并多配置、分享链接生成
- **协议适配**：FusionBox 自带配置生成针对 Xray/v2ray 内核；sing-box 后端由社区最佳实践的 [233boy/sing-box](https://github.com/233boy/sing-box) 脚本接管（安装时自动创建 REALITY 配置，支持 TUIC/Hysteria2 等全协议）；添加配置时自动校验拒绝后端不支持的协议组合

```bash
fusionbox proxy install          # 安装代理核心（3选1，sing-box 走 233boy 脚本）
fusionbox proxy add              # 添加代理配置（按后端自动校验协议）
fusionbox proxy sb               # 进入 233boy sing-box 交互主菜单
fusionbox proxy sb add           # 透传：添加 sing-box 配置（同 sing-box add）
fusionbox proxy sb url           # 透传：生成分享链接
fusionbox proxy list             # 列出所有配置
fusionbox proxy start            # 启动代理服务
fusionbox proxy stop             # 停止代理服务
fusionbox proxy restart          # 重启代理服务
fusionbox proxy status           # 查看代理状态（含 233boy sing-box 实例）
fusionbox proxy url <名称>       # 生成分享链接（--qr 终端二维码 / --png 0600 图片）
fusionbox proxy sub              # 导出订阅（默认 base64；--links 明文；-o 写 0600 文件）
fusionbox proxy sub server install  # 本地订阅 HTTP 服务（令牌鉴权，systemd）
fusionbox proxy user add <NODE> <USER> --quota-gb 10  # 多用户与流量配额（usage/enforce/schedule）
fusionbox proxy del <名称>       # 删除配置
fusionbox proxy bbr              # 启用 BBR 加速
```

</details>

<details>
<summary><strong>2. 系统管理 (<code>fusionbox system</code>)</strong></summary>

全面的系统运维工具：

**基础功能：**
- **系统信息**：CPU、内存、磁盘、网络、内核、虚拟化等详细信息
- **BBR 管理**：完整 BBR/BBR2/BBRplus/魔改版/Lotserver/xanmod 管理
- **性能测试**：CPU 基准测试、磁盘 I/O 测试、网络测速
- **实时监控**：CPU/内存/磁盘/网络实时监控面板
- **备份恢复**：系统配置一键备份与恢复
- **系统清理**：包缓存、日志、临时文件、Docker 垃圾清理

**系统工具 (`fusionbox system tools`)：**
- **SSH 密钥管理**：添加/生成/删除密钥、禁用密码登录
- **防火墙管理**：UFW/iptables、端口开关、IP 封禁、Fail2Ban
- **定时任务管理**：添加/删除/编辑 cron、自动备份/清理
- **磁盘管理**：分区/格式化/挂载/扩展/大文件扫描/目录大小
- **时区管理**：29 个常用城市分区一键切换（亚洲/欧洲/美洲/大洋洲/非洲）+ 自定义 IANA 时区 + NTP 同步
- **回收站管理**：安全删除/恢复/清空
- **系统一键重装**：调用上游 [bin456789/reinstall](https://github.com/bin456789/reinstall)（GPL-3.0），仅限 KVM/独立服务器、仅限交互终端、双重 YES 门禁、执行前展示脚本 SHA256 指纹；**整盘数据销毁且不可回滚**，重装目标支持 Debian/Ubuntu/Alpine 与自定义 DD 镜像

```bash
fusionbox system info            # 查看系统信息
fusionbox system bbr             # BBR 管理
fusionbox system benchmark       # 运行性能测试
fusionbox system monitor         # 实时系统监控
fusionbox system backup          # 备份系统配置
fusionbox system update          # 更新系统软件包
fusionbox system clean           # 系统清理
fusionbox system tools           # 系统工具子菜单
fusionbox system reinstall       # 系统一键重装（仅 TTY，YES 门禁，不可回滚）
fusionbox system health-check    # 定时健康巡检（install/uninstall/status/run）
fusionbox system audit            # 安全基线只读审计（--json；--save/--history 审计历史）
fusionbox system alerts           # 证书到期与磁盘趋势提醒（--json 机读）
fusionbox system tasks --json     # 定时任务状态与日志概览（--lines N 显示日志末尾）
fusionbox system sshkey          # SSH 密钥管理
fusionbox system firewall        # 防火墙管理
fusionbox system cron            # 定时任务管理
fusionbox system disk            # 磁盘管理
fusionbox system timezone        # 时区管理
fusionbox system trash           # 回收站管理
```

</details>

<details>
<summary><strong>3. 网络工具 (<code>fusionbox network</code>)</strong></summary>

实用的网络诊断和测试工具：

- **IP 查询**：IPv4/IPv6 地址、地理位置、ISP 信息
- **流媒体检测**：Netflix、YouTube、ChatGPT、TikTok、Disney+、Bilibili 等
- **网速测试**：下载/上传速度测试
- **DNS 测试**：多 DNS 服务器解析速度对比
- **路由追踪**：Traceroute 路径分析
- **端口检测**：远程端口开放状态检查
- **Ping 测试**：网络连通性测试

```bash
fusionbox network ip             # 查询 IP 地址
fusionbox network streaming      # 流媒体解锁检测
fusionbox network speedtest      # 网速测试
fusionbox network nic            # 网卡管理 (list/info/up/down)
fusionbox network dns            # DNS 解析测试
fusionbox network trace <host>   # 路由追踪
fusionbox network ping <host>    # Ping 测试
fusionbox network port <ip> <端口> # 端口检测
```

</details>

<details>
<summary><strong>4. 网站部署 (<code>fusionbox web</code>)</strong></summary>

一键搭建 Web 运行环境和应用部署：

**基础环境：**
- **LNMP/LAMP**：Nginx/Apache + MySQL/MariaDB + PHP 一键安装
- **网站管理**：快速创建网站、配置 Nginx 虚拟主机
- **SSL 证书**：Certbot 自动申请 Let's Encrypt 证书
- **数据库管理**：MySQL/MariaDB 建库、建用户、权限管理

**LDNMP 应用一键部署 (`fusionbox web deploy`)：**

| 分类 | 应用 |
|------|------|
| 内容管理 | WordPress、Typecho、Halo、Discuz! Q |
| 网盘文件 | 可道云、Nextcloud、Alist |
| 影视媒体 | 苹果CMS、Emby、Jellyfin |
| 论坛社区 | Flarum、LinkStack |
| 工具服务 | Bitwarden、Uptime Kuma、IT-Tools、Memos、Vaultwarden |

**反向代理 (`fusionbox web proxy`)：**
- HTTP 反向代理
- HTTPS 反向代理 (自动 SSL)
- 负载均衡 (多后端)

**Stream L4 代理 (`fusionbox web stream`)：**
- TCP/UDP 端口转发

**站点数据管理 (`fusionbox web sitedata`)：**
- 一键备份/恢复站点数据
- 本地配置定时归档；旧远程全量任务新建入口禁用，现有任务需人工审查

```bash
fusionbox web lnmp               # 安装 LNMP 环境
fusionbox web site               # 创建网站
fusionbox web ssl                # 申请 SSL 证书
fusionbox web deploy             # LDNMP 应用部署
fusionbox web wordpress          # 快速部署 WordPress
fusionbox web proxy              # 反向代理管理
fusionbox web stream             # Stream L4 端口转发
fusionbox web sitedata           # 站点数据管理
```

</details>

<details>
<summary><strong>5. 面板与工具 (<code>fusionbox panels</code>)</strong></summary>

服务器面板和常用工具管理：

**Docker 完整管理 (`fusionbox panels docker`)：**
- Docker 一键安装；`fusionbox panels docker uninstall` 一键完整卸载（容器/镜像/卷/网络/软件包，数据可选保留，YES 门禁）
- 容器管理 (启动/停止/重启/删除/日志/终端/资源占用)
- 镜像管理、Docker Compose 项目管理
- 旧容器端口开关已禁用（DNAT 映射缺失）；IPv6 网络配置入口保留
- daemon.json 编辑 (镜像加速/日志限制/DNS)
- 备份/迁移/恢复 (容器/镜像/Compose项目)
- 网络管理/卷管理/垃圾清理

**服务器面板：** 宝塔、1Panel、X-UI 一键安装

**实用工具：** Aria2、Rclone、FRP 内网穿透、哪吒监控

```bash
fusionbox panels docker          # Docker 完整管理
fusionbox panels bt              # 安装宝塔面板
fusionbox panels frp             # 安装 FRP 内网穿透
fusionbox panels aria2           # 安装 Aria2
fusionbox panels rclone          # 配置 Rclone
fusionbox panels nezha           # 安装哪吒监控
```

</details>

<details>
<summary><strong>6. 应用市场 (<code>fusionbox market</code>)</strong></summary>

75 款常用软件一键安装，覆盖十大分类（数量以 `fusionbox market list` 实际输出为准）：

| 分类 | 应用 |
|------|------|
| 开发工具 | Git、Python3、Node.js、Go、Rust、Redis、Memcached、SQLite |
| 网络工具 | Wget、Curl、Netcat、Socat、MTR、Iperf3、Nmap、Speedtest、FRP、Rclone |
| 系统工具 | Htop、Btop、Glances、Nano、Vim、Unzip、Zip、Fail2Ban、UFW、Certbot、rsync、cron、supervisor、Prometheus |
| Web 服务 | Nginx、Apache、Caddy、PHP、MySQL、PostgreSQL、phpMyAdmin、WordPress |
| 代理工具 | Shadowsocks、V2ray、Xray、HAProxy |
| 媒体工具 | FFmpeg、ImageMagick、ExifTool |
| 容器相关 | Docker CE、Docker Compose、Portainer、cAdvisor |
| 监控工具 | Netdata、Glances、Bashtop、Neofetch、Fastfetch |
| 安全工具 | ClamAV、Rkhunter、Lynis、Unattended-upgrades |
| 实用工具 | Aria2、FileBrowser、Gost、Warp、7zip、Tmux、JQ、yq、Tree、Lsof、Strace、Tcpdump |

```bash
fusionbox market list            # 列出所有应用
fusionbox market search <关键词> # 搜索应用
fusionbox market install <应用>  # 安装应用
fusionbox market remove <应用>   # 移除应用
fusionbox market category        # 按分类浏览
```

</details>

<details>
<summary><strong>7. WARP 管理 (<code>fusionbox warp</code>)</strong></summary>

Cloudflare WARP 管理，用于代理出站流量解锁流媒体：

- **安全模式**：默认使用 Proxy 模式 (SOCKS5 代理)，不会断开 SSH
- **安装/卸载**：一键安装 Cloudflare WARP 客户端
- **IP 检测**：查看原始 IP 和 WARP IP
- **流媒体解锁**：检测 WARP 解锁状态
- **代理配置**：Xray/sing-box 出站配置示例

```bash
fusionbox warp install           # 安装 WARP
fusionbox warp on                # 开启 WARP (Proxy模式)
fusionbox warp off               # 关闭 WARP
fusionbox warp status            # 查看 WARP 状态
fusionbox warp ip                # 查看 IP / 流媒体解锁
fusionbox warp proxy             # 代理配置说明
```

</details>

<details>
<summary><strong>8. 后台工作区 (<code>fusionbox workspace</code>)</strong></summary>

终端会话管理：

- **Screen 管理**：创建/列出/进入/终止 screen 会话
- **Tmux 管理**：创建/列出/进入/终止 tmux 会话

```bash
fusionbox workspace screen       # Screen 管理
fusionbox workspace tmux         # Tmux 管理
fusionbox workspace list         # 列出所有后台会话
```

</details>

<details>
<summary><strong>9. 集群控制与工具 (<code>fusionbox cluster</code>)</strong></summary>

多服务器管理和实用工具：

**集群管理：** 添加/删除节点、批量执行命令、同步文件

**游戏服务端 (`fusionbox cluster game`)：**
- Minecraft Java 版 (Paper)、Minecraft Bedrock 版
- Terraria、Palworld (幻兽帕鲁)

**Oracle Cloud (`fusionbox cluster oracle`)：** OCI 只读识别、受管/旧保活状态检查；lookbusy 负载安装待固定镜像与隔离验收

**k 命令快捷方式 (`fusionbox cluster kcmd`)：**
```bash
k=fusionbox  ks=system  kb=bbr  kn=network
kw=web  kp=proxy  kd=docker  km=market
```

```bash
fusionbox cluster add            # 添加集群节点
fusionbox cluster exec <cmd>     # 批量执行命令
fusionbox cluster sync           # 同步文件到集群
fusionbox cluster game           # 游戏服务端部署
fusionbox cluster oracle detect  # OCI 只读识别
fusionbox cluster oracle status  # 受管/旧保活状态
fusionbox cluster kcmd           # 配置 k 命令快捷方式
```

</details>

---

## 诚实边界

- **验证结论严格区分四档**：本地 mock / 隔离夹具 / 真机实测 / 未验证；当前数据与历史基线见[质量与验证](#质量与验证)，不把历史结果冒充当前结论
- **已收口的凭据依赖项**：Cloudflare 联动（v1.41.0，最小权限 Token 真机验证）、ACME 签发两条路线（v1.39.0，本地 Pebble + Let's Encrypt staging 真实 HTTP-01）
- **仍需真实条件才能验证**：Telegram 送达（需要 bot token）、真实 OCI 实例（Oracle 三件套）、真机关机分支、真实模型 API 对话；OCI G32 仅完成只读识别，lookbusy 负载、oci-helper（G33）与 root/IPv6（G34）尚未实现
- **备份边界**：manifest v2 校验内容哈希与元数据一致性；如需防止远端归档被整体替换，请使用 `--sha256` 固定归档摘要；`restore --dry-run` 会下载到私有临时目录并在退出时清理，不创建目标或 staging；它是预检，不验证目标实际可写、rename/chown 等运行期条件
- **受管应用逐项验证范围**以各模板说明为准；声明式示例与不可安装夹具不参与生命周期计数，也不把未覆盖项说成已验证
- **匿名使用统计默认关闭**，首次交互安装可明确选择；只发送随机安装标识、版本、粗粒度系统/架构和固定事件
- 统计 Worker 已部署并使用 Cloudflare D1 聚合；Pages 显示的是去重后的累计匿名装机数
- **双语口径**：核心层与 9 个模块层均已走语言包（zh_CN / en 各 3486 键，逐键对等），英文模式零中文；全仓未抽取文案 0 条（由 `scripts/i18n_audit.py` 逐键强制）
- 第三方工具（docker/certbot/apt）的原始输出与品牌专有名词不做翻译
- 商业广告系统、联盟推广及私有 KPanel/.kpb 协议不纳入能力范围

---

## 参与贡献

欢迎通过以下方式参与，具体流程见 [CONTRIBUTING.md](CONTRIBUTING.md)：

- **问答 / 想法 / 经验分享**：到 [GitHub Discussions](https://github.com/motao123/FusionBox/discussions) 发起讨论
- **可复现 Bug / 功能请求**：到 [GitHub Issues](https://github.com/motao123/FusionBox/issues) 按模板提交；敏感信息请先脱敏
- **代码与文档贡献**：先搜索已有 Issue 与 Discussion，按 [CONTRIBUTING.md](CONTRIBUTING.md) 提交，确保 CI 静态门禁通过；完整测试由维护者在本地与验证环境运行
- **安全漏洞**：不要公开披露，按 [SECURITY.md](SECURITY.md) 私密报告
- **路线图反馈**：到 [ROADMAP.md](ROADMAP.md) 对应讨论或 Issue 补充使用场景
- 如果 FusionBox 对你有帮助，欢迎点一个 Star，或把它分享给需要的朋友。

---

## 附录

<details>
<summary><strong>系统要求</strong></summary>

- **操作系统**：Debian / Ubuntu / CentOS / RHEL / Fedora / Alpine
- **架构**：amd64 (x86_64) / arm64 (aarch64)
- **权限**：需要 root 权限运行
- **依赖**：bash、curl 或 wget（安装脚本会自动补齐缺失依赖；受管应用市场与 Compose 备份/迁移需要 Docker + `docker compose` v2）

</details>

<details>
<summary><strong>使用方法与退出码</strong></summary>

```bash
# 主菜单（无参数运行）
fusionbox

# 模块命令
fusionbox proxy       # 代理管理
fusionbox system      # 系统管理
fusionbox network     # 网络工具
fusionbox web         # 网站部署
fusionbox panels      # 面板与工具
fusionbox market      # 应用市场
fusionbox warp        # WARP 管理
fusionbox workspace   # 后台工作区
fusionbox cluster     # 集群控制

# 系统命令
fusionbox status      # 系统状态概览
fusionbox version     # 查看版本
fusionbox update      # 更新 FusionBox
fusionbox privacy status|on|off|reset-id  # 匿名统计（默认关闭）
fusionbox lang zh_CN|en|auto             # 界面语言（可随时切换，非 root 可查看）
fusionbox uninstall   # 卸载 FusionBox 本体（不动各模块安装的服务）
```

未知命令的退出码约定：

```bash
fusionbox network bogus
# [ERROR] 未知子命令: bogus
# [INFO]  用法: fusionbox network help      查看该模块全部命令
# [INFO]        fusionbox help network      查看该模块详细帮助
# [INFO]        fusionbox network           进入交互菜单
# 退出码 2（成功为 0，未知模块为 1）
```

设计意图：拼错命令时给出可执行的下一步，并且**不进入交互菜单**——菜单在脚本/CI 里会阻塞。

</details>

<details>
<summary><strong>配置文件</strong></summary>

`~/.config/fusionbox/config.yaml` 只声明**会被实际读取**的键，避免「改了开关却没生效」：

| 键 | 作用 |
|---|---|
| `general.lang` | 输出语言 `auto` / `zh_CN` / `en` |
| `general.stats` | 匿名统计（默认关闭，等同 `fusionbox privacy`） |
| `general.color` | `false` 关闭全部 ANSI 颜色（适合日志重定向） |
| `system.monitor_interval` | `fusionbox system monitor` 刷新间隔（秒） |
| `system.backup_dir` | `fusionbox system backup\|restore` 默认目录 |
| `network.speedtest_server` | 测速节点：`auto` 或数值节点 ID |
| `panels.bt_install_code` | 宝塔装机渠道码（上报 bt.cn 安装统计做装机归属，非凭据）；留空则不带码安装 |

自动更新等不在此文件的设置，请在文件末尾的说明中找到它们的真实归属。

</details>

<details>
<summary><strong>项目结构</strong></summary>

```
FusionBox/
├── fusion.sh / install.sh / version.txt   # 入口、安装器与版本锚点
├── configs/config.yaml                    # 只声明会被读取的配置
├── src/
│   ├── init.sh                            # 初始化脚本
│   ├── modules/                           # 9 个模块：proxy/system/network/web/panels/market/warp/workspace/cluster
│   ├── lib/                               # 共享库：safe_archive、remote_backup、archive、compose_backup、market_apps、tasks 等
│   └── i18n/                              # zh_CN.sh / en.sh 双语语言包
├── templates/                             # Nginx / Docker 模板
├── docs/                                  # Pages 源（index.html / guide.html / generated/*）与 release-notes.md
├── scripts/                               # CI 静态门禁、文档事实校验、i18n 审计与 SBOM 辅助
├── .github/workflows/                     # GitHub Actions；.cnb.yml 为 CNB 流水线
└── tests/                                 # 本地与验证服务器测试资产（不入库、不进发布包）
```

> 回归检查与行为测试（tests，含真机验收脚本）**不随仓库发布**：只存本地与验证服务器，完整回归在本地与真机执行；发布包通过 export-ignore 排除 tests。

</details>

<details>
<summary><strong>文档索引</strong></summary>

- [项目主页（Pages）](https://motao123.github.io/FusionBox/)
- [用户指南（Pages）](https://motao123.github.io/FusionBox/guide.html)
- [发布说明（Release Notes）](docs/release-notes.md)
- [公开路线图（ROADMAP.md）](ROADMAP.md)
- [贡献指南（CONTRIBUTING.md）](CONTRIBUTING.md)
- [安全策略（SECURITY.md）](SECURITY.md)
- [行为准则（CODE_OF_CONDUCT.md）](CODE_OF_CONDUCT.md)
- [GitHub Discussions（问答 / 想法 / 经验分享）](https://github.com/motao123/FusionBox/discussions)
- [GitHub Issues（Bug / 功能请求）](https://github.com/motao123/FusionBox/issues)
- [GitHub Releases（历史版本、校验和与 SBOM）](https://github.com/motao123/FusionBox/releases)

</details>

---

## 鸣谢

感谢 **棉花云** 为项目提供支持：优质网络提供商，[www.88sup.com](https://www.88sup.com)。

README 的信息架构参考了 [Coolify](https://github.com/coollabsio/coolify)、[Nezha Monitoring](https://github.com/nezhahq/nezha)、[Komari](https://github.com/komari-monitor/komari)、[1Panel](https://github.com/1Panel-dev/1Panel)、[Uptime Kuma](https://github.com/louislam/uptime-kuma) 等优秀开源项目的展示方式，在此致谢。

## 开源协议

MIT License（见仓库根目录 [LICENSE](LICENSE) 文件）
