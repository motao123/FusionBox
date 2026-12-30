# 版本说明（面向使用者）

> 本文件是 `fusionbox update` 升级完成后打印的"本次更新内容"，也是 CNB Release 的说明正文。
> 写作约定：只写使用者能感知到的变化与需要做的动作，用书面语；不写审计过程、判级、
> 扫描器结论、验证口径这类维护者内部信息——那些记在 [CHANGELOG.md](CHANGELOG.md)。
> 每个版本一节，节标题必须是 `## vX.Y.Z`（升级提示按版本号截取当前版本那一节）；
> 版本号与 `version.txt` 的一致性由 CI 的"Release version consistency"检查强制。

## v1.75.1

本次为帮助与文档文案补丁，功能与 v1.74.0 相同，无行为变更，无需迁移或额外操作。

- **统一恢复演练 `--dry-run` 的帮助与文档口径**：`--help`、用户指南、中英语言包与发布说明不再使用“不写文件 /
  writes nothing”的简写，统一说明：不创建目标或暂存；归档会下载到私有临时目录并在退出时清理；这是预检，
  不验证目标实际可写、rename/chown 等运行期条件。
- **无行为变更**：`restore --dry-run` 的校验、目标检查、JSON 输出与退出码保持不变；仅同步帮助、语言包与文档文案。
- 承接 v1.75.0 的 README 改版与事实校正；完整历史见各版本小节。

## v1.75.0

本次为文档改版，功能与 v1.74.0 相同，无破坏性变更；升级后命令与配置保持不变。

- **README 全面改版**：新增「FusionBox 是什么」「核心能力」「演示」「质量与验证」「参与贡献」等分区，重排徽章、目录、
  快速开始、升级与卸载入口；参考 Coolify、Nezha Monitoring、Komari、1Panel、Uptime Kuma 等信息架构，突出定位、
  适用人群、受管应用清单与验证口径。
- **文档事实校正**：受管应用清单补全为 22 个条目（10 个内置 + 12 个声明式，含 1 个声明式示例与 1 个不可安装安全夹具）；质量数据更新为当前回归结果，并明确
  区分历史真机验收基线；中英文界面语言包保持 3486 键逐键对等。
- **行为说明更精确**：README 明确模块内未知子命令退出码为 2、顶层未知命令为 1；`restore --dry-run` 只做预检且不创建目标
  或暂存；整盘重装、清理、卸载等破坏性操作需显式确认并说明不可逆范围。
- **品牌与演示**：README 新增终端图标与备份校验、恢复演练演示图；三张终端演示图均注明为真实命令的结构示意。
- **文档入口**：统一在线文档、路线图、发布记录、Discussions、Issues、贡献指南、安全策略与行为准则入口，补充
  中英文档索引。

升级方式：`fusionbox update`，或按 README「快速开始」使用 `--version v1.75.0` 重新安装。

## v1.74.0

- **路径备份新增逐文件校验清单（manifest v2）**：`fusionbox panels cloud-backup push-path` 现在会在归档内附带 manifest v2，
  记录每个普通文件的大小与 SHA-256、条目 mode/uid/gid/mtime、符号链接目标、跳过统计；`verify` 与 `restore` 会校验清单、
  逐文件哈希与元数据，内容被篡改、清单条目/哈希/元数据/符号链接目标不一致时拒绝。旧版 `push-path` 生成的归档
  （无 manifest）继续支持校验与恢复，结果
  会标记 `integrity_verified=false`；重要恢复仍建议用 `--sha256` 固定整个归档的摘要。
- **新增恢复演练 `fusionbox panels cloud-backup restore <remote:file> <target-dir> --confirm --dry-run`**：只做归档与
  manifest 校验、目标与父目录安全检查、磁盘/inode 余量检查并输出恢复统计，不创建目标或暂存；归档会下载到私有临时
  目录并在退出时清理。
  `--json` 返回 `dry_run=true` / `would_restore=true` 与 `free_bytes`。这是预检，不验证目标实际可写、rename/chown 等
  运行期条件，不能保证真实恢复必然成功。
- **共享安全归档内核**：把成员类型/路径/链感知符号链接校验、资源上限、有界 gzip 读取、manifest 校验与安全解包集中到
  共享模块，云备份、系统备份与 Compose 备份复用同一套规则，降低多份安全校验实现产生分歧的风险。
- 文档：README 双语速查与最近更新、`docs/guide.html` 与 `docs/release-notes.md` 更新。

## v1.73.0

- **远端备份校验 `fusionbox panels cloud-backup verify <remote:file> [--sha256 HEX]`**：下载远端备份并核对大小与
  SHA-256；对 tar.gz 归档校验 gzip/tar 完整性与逐文件数据，并检查成员安全（绝对路径、`..`、链式/循环符号
  链接、硬链接、设备/FIFO/稀疏文件、重复成员）。可用 `--max-bytes` / `--max-members` 调整资源上限（默认
  256 GiB / 500000；按归档声明的普通文件未压缩字节总和与成员数计，不含 tar 头与解压开销；对不可信远端建议
  显式调低）；非归档文件必须提供 `--sha256`。`--json` 输出 `ok`、`restorable`、
  `archive`（条目/文件/目录/符号链接/字节数/unsafe 明细）；校验和不符、归档损坏或不可安全恢复时退出码为 1。
  未提供 `--sha256` 时仅能确认结构与成员安全，不能防止远端内容被替换；重要恢复请固定校验和。
- **安全恢复 `fusionbox panels cloud-backup restore <remote:file> <target-dir> --confirm [--sha256 HEX] [--preserve-owner]`**：
  将 `push-path` 归档恢复到新建或空目录（目标父目录必须已存在），拒绝覆盖已有文件或改动现有配置；root 运行时
  目标父目录及所有上级须为 root 拥有且非组/其他可写（root 拥有的 sticky 目录允许），新建目标权限 0700、
  已有空目录保留原权限，目标下保留归档顶层目录；在目标父目录内以 0700 暂存并逐成员独占写入，保留权限与
  mtime（`--preserve-owner` 保留数值 uid/gid，setuid/setgid 不恢复），校验通过后原子激活，失败自动清理暂存；
  拒绝不安全归档（含链式/循环符号链接、绝对路径、硬链接、设备/FIFO/稀疏文件与重复成员）；只解包文件，
  不恢复 Compose 项目。
- **`push-path` 与校验策略对齐**：硬链接按普通文件归档；socket/设备/FIFO、绝对/越界符号链接以及含反斜杠/
  控制字符/非 UTF-8 名称会跳过并计入 `skipped`（分项 `skipped_special`/`skipped_links`/`skipped_names`）；
  归档打包后先做同套自校验再上传，自校验失败不会上传。升级前生成的旧归档若包含这些成员，新 `verify` 会
  标记为不可安全恢复、`restore` 会拒绝；请用新版 `push-path` 重新生成或人工处理。
- **ChatGPT 解锁检测上游修复**：原 `missuo/OpenAI-Checker` 仓库及脚本地址已失效，改用持续维护的
  `liandu2024/OpenAI-Checker` 固定版本 `v2.1.0` 脚本源，解锁检测继续可用。
- 文档：README 双语速查与最近更新、`docs/guide.html` 云备份小节补充校验与安全恢复说明。

## v1.72.0

- **统一通知联动**：新增共享通知分发器，读取既有 `/etc/fusionbox/notify.conf`（Webhook：飞书/钉钉/
  企业微信/ntfy/通用 JSON，以及 Telegram）。`fusionbox panels docker auto-update` 在回滚或失败时发送
  通知（`--no-notify` 可关闭）；`fusionbox proxy user enforce` 禁用超配额用户时发送通知；云备份定时任务
  失败时通过 `fusionbox system notify send` 发送失败提示；`system notify send` 也可用于手动或脚本发送
  通知（支持 `--stdin` 与 `--json`）。
- **新增定时任务概览 `fusionbox system tasks [--json] [--lines N]`**：汇总健康巡检、资源告警、流量守护、
  云备份、代理配额、Docker 自动更新、DDNS、Cloudflare 守护、自更新、rsync 以及动态发现的
  `/etc/cron.d/fusionbox-*` 任务，显示安装状态、计划表达式、最近状态/时间与日志末尾，便于统一查看
  定时任务健康度与排障。
- 文档：README 双语速查与最近更新、`docs/guide.html` 自动化章节补充任务概览与通知联动说明。

## v1.71.0

- **公开路线图与社区入口**：新增仓库根目录 `ROADMAP.md`，说明近期优先、明确不做与安全边界以及参与方式；
  开启 GitHub Discussions 用于使用问答、想法与经验分享（可复现 Bug 与功能请求仍走 Issues，安全漏洞按
  `SECURITY.md` 私密报告）；README、用户指南、贡献指南与 Issue 模板已补充对应入口。
- **新增终端演示图** `docs/generated/demo-market.svg`：展示受管应用安装/状态、任意路径云备份与代理订阅
  二维码的命令示例，双语 README 与 `docs/guide.html` 同步展示。

## v1.70.0

- **受管应用目录新增 Actual Budget（记账）与 changedetection.io（网页变更监控）**（声明式目录 `builtin-v4`）：
  - `fusionbox market managed install actual-budget`：本地优先的个人/家庭记账应用（8102→容器 5006），
    数据保存在具名卷 `/data`，以镜像用户 1001:1001 运行；首次访问按页面提示设置服务器密码。
  - `fusionbox market managed install changedetection`：网页变更监控（8103→容器 5000），数据保存在具名卷
    `/datastore`；默认仅 HTTP 抓取（浏览器/Playwright 抓取需额外配置）；首次访问按页面提示设置访问密码。
  - 两者镜像按摘要锁定、仅 localhost 监听、无域名/TLS；安装后可用 `market managed status` / `logs` /
    `update` / `uninstall` 等生命周期命令管理。
- 文档：README 双语速查与最近更新、`docs/guide.html` 应用市场示例补充 Actual Budget 与 changedetection.io。

## v1.69.0

- **受管应用目录新增 Vaultwarden（密码管理）与 Memos（轻量笔记）**（声明式目录 `builtin-v3`）：
  - `fusionbox market managed install vaultwarden`：Bitwarden 兼容的开源密码管理服务（8100→容器 80），
    数据保存在具名卷 `/data`，使用 `curl /alive` 健康检查；首次访问请立即注册首个账号，之后可设置
    `SIGNUPS_ALLOWED=false` 关闭注册，管理页需自行设置 `ADMIN_TOKEN` 后启用。
  - `fusionbox market managed install memos`：自托管轻量笔记/微博客（8101→容器 5230），数据保存在
    具名卷 `/var/opt/memos`，使用 `wget /healthz` 健康检查；默认 private 访问模式，首个注册用户成为管理员。
  - 两者镜像按摘要锁定、仅 localhost 监听、无域名/TLS；安装后可用 `market managed status` / `logs` /
    `update` / `uninstall` 等生命周期命令管理。
- 文档：README 双语速查与最近更新、`docs/guide.html` 应用市场示例补充 Vaultwarden 与 Memos。

## v1.68.0

- **新增任意文件/目录云备份 `fusionbox panels cloud-backup push-path <本地文件|目录> <remote:目录>`**：
  将指定文件或目录打包为 tar.gz（保留权限与符号链接），临时归档 0600 并校验归档条目、计算 SHA-256，
  经 rclone 临时名上传→大小校验→改名（失败自动清理）；路径必须为绝对路径、非根目录、非符号链接，结果
  返回 source/label/archive/remote/size/sha256/files/entries。
- **定时备份支持 `--include <路径>`（可重复）**：`panels cloud-backup schedule install` 在已注册 Compose
  项目之外可纳入任意文件/目录，远端保存到 `<remote>/_includes/<标签>/` 并按 `--keep` 清理；
  `status --json` 返回 `includes`；同一路径去重、不同路径同标签拒绝、路径不存在不覆盖原调度；单个路径
  失败不影响其余项目并令本次任务返回非零。
- 文档：README 双语速查与最近更新、`docs/guide.html` 云备份小节补充 `push-path` 与 `--include` 用法。

## v1.67.0

- **新增代理分享链接/订阅二维码（`--qr`）**：`fusionbox proxy url <节点> --qr`、`fusionbox proxy sub --qr`、
  `fusionbox proxy user link <节点> <用户> --qr`、`fusionbox proxy sub server url --qr` 均支持
  `--qr [--ascii] [--png <文件>]`；终端默认以 ANSI 白底黑码半块显示，`--ascii` 输出纯 ASCII，`--png`
  另存 0600 PNG；待编码内容经标准输入传入，不进入进程参数；内置纯 stdlib 编码器自动选择最小版本（1-40）
  与最优掩码，ECC M 最多 2331 字节，超限时明确报错；`proxy sub --qr` 与 `-o` 互斥；`proxy sub server url`
  新增 `--links` 用于选择明文订阅地址。
- 文档：README 双语补充 `proxy url --qr` 速查命令与说明，`docs/guide.html` 增加「分享链接与订阅二维码」
  小节。

## v1.66.0

- **新增 `fusionbox panels docker auto-update`（镜像自动更新 + 健康检查 + 失败回滚）**：仅处理
  `update-check` 判定为 `outdated` 的运行中容器——拉取新镜像后保留旧容器，用原配置重建
  （`docker create` 参数还原端口/挂载/网络与别名/重启策略/资源限制/健康检查等；环境变量经 0600
  `--env-file` 传入，不出现在 argv）；启动后等待 HEALTHCHECK 变 `healthy`（无健康检查则观察稳定运行），
  成功删除旧容器；失败（unhealthy/退出/超时/create/start/network 失败）自动删除新容器、改回并重启
  旧容器，回滚失败明确报告；`--dry-run` 预演、`--json` 机读、运行锁防并发、结果状态写入
  `/var/lib/fusionbox/docker-autoupdate/last.json`（0600），有回滚或失败时退出码为 1。
- **新增 `fusionbox panels docker auto-update schedule install|status|uninstall`**：每日定时自动更新
  （cron.d，默认 04:00，`--hour 0-23` 可调），脚本带 flock 锁与 1MiB 日志轮转，日志
  `/var/log/fusionbox-docker-autoupdate.log`。
- 文档：README 双语补充 `auto-update` 速查命令与说明，`docs/guide.html` 增加「Docker 镜像自动更新
  与失败回滚」小节。

## v1.65.0

- **新增 `fusionbox network tunnel cloudflared install|status|uninstall`（Cloudflare Tunnel 一键安装）**：
  默认从 GitHub latest 下载 cloudflared（linux amd64/arm64）并校验 Release 资产 SHA-256 摘要；
  支持 `--binary <路径>` 安装本地二进制，已有可执行 cloudflared 默认复用；令牌经 `--token-stdin`、
  `CLOUDFLARED_TOKEN` 环境变量或 TTY 隐藏输入提供，写入 `/etc/cloudflared/token.env`（0600，目录 0700），
  由 systemd 单元 `fusionbox-cloudflared.service` 的 `EnvironmentFile` 注入，不出现在 unit/命令行/输出；
  `status` 仅显示掩码令牌与二进制版本，`uninstall` 停用并清理 unit/token/状态与受管二进制（保留既有
  非受管二进制）。
- 公开文档站同步 Cloudflare Tunnel；README 双语与 `docs/release-notes.md` 1.65.0 更新；
  语言包 3459 → 3465 键（+6）。

## v1.64.0

- **新增 `fusionbox proxy user` 多用户与流量配额**：`list [节点] [--json]`、`add <节点> <用户> [--quota-gb N]`、
  `del`、`link`（vless/vmess/trojan 节点；默认用户受保护不可删/不可设配额）；用户写入节点配置并带 `email` 标签，
  metadata `/etc/fusionbox/proxy/users.json` 与节点配置均 0600 原子写；xray 后端重建 `config.json` 时自动注入
  `127.0.0.1:10085` API/StatsService 与 `user>>>email>>>` 统计策略。
- **Xray 统计与配额闭环**：`usage [节点] [--json]` 合并基线字节 + 实时 Xray 计数并标记 exceeded；
  `quota <节点> <用户> <GB|off>`、`disable`/`enable`、`reset`（清零基线与实时计数）；`enforce [--json]` 将
  超配额用户移除客户端并置 disabled（基线快照保留全部用户用量）；`schedule install|status|uninstall` 管理
  每 5 分钟配额 cron（flock + 日志轮转）；代理服务 stop/restart 前自动快照实时用量；修改配置会先校验再重启，
  失败自动回滚节点配置与 metadata。
- 公开文档站同步多用户与配额；README 双语与 `docs/release-notes.md` 1.64.0 更新；
  语言包 3452 → 3459 键（+7）。

## v1.63.0

- **新增 `fusionbox network ddns` Cloudflare 动态 DNS**：`set <记录> <zone_id> [--type A|AAAA] [--proxied|--no-proxied]`
  （令牌经 `--token-stdin` 或 `CF_API_TOKEN` 提供，0600 配置，`show` 仅显示掩码）；`run [--ip 地址] [--json]`
  检测公网 IP 并仅更新已存在的 A/AAAA 记录（相同则 unchanged 不发 PUT，响应确认新地址，失败信息不泄露令牌）；
  令牌只经 `curl --config -` stdin 的 Authorization 头传递，不出现在进程参数；`install` / `status` / `uninstall`
  管理每 5 分钟 cron（flock 防重入 + 日志轮转），`off` 停用并清理配置/cron/状态。
- **`fusionbox system audit --history [N] [--json]`**：按时间倒序列出已保存审计报告（默认 10 条，含
  `saved_at` / `overall` / ok-warn-fail 统计 / 路径）；与 `--save` 互斥，`N` 越界退出码 2，无历史时明确提示。
- 公开文档站同步 DDNS 与审计历史；README 双语与 `docs/release-notes.md` 1.63.0 更新；
  语言包 3445 → 3452 键（+7）。

## v1.62.0

- **新增 `fusionbox proxy sub server install|status|uninstall|url` 本地订阅 HTTP 服务**：令牌保护的只读服务，默认监听
  `127.0.0.1:18080`（可 `--bind` / `--port`）；`/sub/<令牌>` 输出 base64 订阅文本、`/sub/<令牌>/links` 输出明文链接，
  仅允许 GET/HEAD，访问日志脱敏不记录令牌；令牌文件 0600，systemd 单元 `fusionbox-sub.service`（重装保留令牌）；
  默认仅本机监听，对外请配置防火墙或 HTTPS 反向代理。
- **`fusionbox system audit --save` 审计历史导出**：每次保存时间戳 JSON 报告到 `/var/lib/fusionbox/audit/`
  （目录 0700 / 文件 0600，保留最新 30 份）；`--json` 输出包含 `saved_to`，文本输出附带 `saved:` 路径。
- **发行包新增 CycloneDX 1.4 SBOM**：GitHub 与 CNB 的 tag 发布流水线均生成 `FusionBox-vX.Y.Z.sbom.json`
  （逐文件 SHA-256 与大小、可复现），随 Release 资产发布并列入 `SHA256SUMS`。
- 公开文档站同步订阅服务与审计导出；README 双语与 `docs/release-notes.md` 1.62.0 更新；
  语言包 3439 → 3445 键（+6）。

## v1.61.0

- **云备份闭环**：`panels cloud-backup` 新增 `prune <remote:目录> --keep N`（按修改时间保留最新 N 份，删除更旧备份）与
  `schedule install <remote:目录> [--hour H] [--keep N]` / `schedule status|run|uninstall`（每日定时备份全部已注册
  Compose 项目，含受管应用，上传到 `<remote:目录>/<项目>/` 并自动清理旧备份；默认 3 点 / 保留 7 份）；
  `panels compose-backup restore` / `dbrestore` 支持 `--from-remote <remote:文件>` 直接从 rclone remote 拉取归档、
  校验大小后临时落盘并恢复。
- **新增 `fusionbox system alerts [--json]` 证书到期与磁盘趋势提醒**：记录根分区小时快照（保留 14 天，0600 状态文件），
  24 小时增长 ≥5 个百分点、7 天增长 ≥10 个百分点或证书剩余 ≤15 天时提醒；扫描 `/etc/letsencrypt/live` 与
  Nginx `ssl_certificate` 引用证书。已接入 `system health-check` 定时巡检脚本：有提醒时同样触发 Telegram / Webhook
  通知（6 小时冷却）。
- **受管应用备份打通**：`fusionbox market managed backup/restore/dbdump/dbrestore` 复用 Compose 备份与数据库逻辑备份，
  支持 `--remote` / `--from-remote`，按 `fb-market-<应用>` 项目校验归属后执行。
- 公开文档站新增 CLI 演示图 `docs/generated/demo-cli.svg`；README 双语与 `docs/release-notes.md` 1.61.0 更新；
  语言包 3434 → 3439 键（+5）。

## v1.60.0

- **新增 `fusionbox panels cloud-backup` 云备份目标（rclone）**：`status` 查看 rclone 可用性与已配置 remote 名称；
  `push <本地文件> <remote:路径>` 上传备份（临时对象 → 校验大小 → 改名，失败自动清理）；`pull <remote:路径> <本地文件>`
  下载（临时文件 → 校验大小 → 原子替换，0600）；`list <remote:路径>` 列远端目录；均支持 `--json`。
  `panels compose-backup backup` / `dbdump` 支持 `--remote <remote:目录>`，完成后自动上传并校验大小（失败保留本地归档）。
- **新增 `fusionbox panels docker update-check [容器...] [--json]`**：对运行中容器（或指定容器）用本地 `RepoDigests`
  对比 `docker buildx imagetools` 获取的远端摘要，输出 `current` / `outdated` / `pinned` / `uncheckable` 与汇总；
  无 buildx 或注册表不可达时降级为 `uncheckable`，只读不改动镜像或容器。
- 公开文档站 `docs/guide.html` 同步云备份与更新检查；README 双语与 `docs/release-notes.md` 1.60.0 更新；
  语言包 3424 → 3434 键（+10）。

## v1.59.0

- **新增 `fusionbox proxy sub` 订阅导出**：根据已配置的代理节点生成分享链接——默认输出 base64 订阅文本，
  `--links` 输出明文链接，`-o <文件>` 以 0600 权限写入文件；支持 VLESS / VMess / Trojan / Hysteria2 / TUIC /
  Shadowsocks 六种协议，非法参数退出码 2。
- **新增 `fusionbox system audit` 安全基线只读审计**：检查 SSH root 登录与密码认证、防火墙、fail2ban、
  内核 ASLR 与 TCP SYN cookies、`/etc/shadow` 与 `/etc/passwd` 权限共 8 项，输出逐项 OK/WARN/FAIL 与汇总；
  `--json` 输出机读结果，存在 FAIL 时退出码 1。只读，不修改任何系统配置。
- 公开文档站 `docs/guide.html` 同步版本与新增命令；README 双语与 `docs/release-notes.md` 1.59.0 更新；
  语言包 3417 → 3424 键（+7）。

## v1.58.0

- **`install.sh` 支持 `--version` 指定版本安装 / 回滚**：
  `bash <(curl -fsSL https://raw.githubusercontent.com/motao123/FusionBox/main/install.sh) --version v1.58.0`
  （也接受不带 v 的 `1.58.0`）。仅使用该 tag 的 `SHA256SUMS` 按资产名校验；钉定版本的下载失败只会在镜像上
  重试同一 tag，不会回退到 main 分支快照或本地已有代码；解包后还会校验包内 `version.txt` 与目标版本一致。
  `--help` 输出用法，非法参数 / 版本号退出码 2。
- **新增 Docker 试用镜像**：仓库新增 `Dockerfile`、`.dockerignore` 与 `.github/workflows/docker.yml`
  （tag 推送构建并发布 `ghcr.io/motao123/fusionbox:<tag>` 与 `latest`；`workflow_dispatch` 推送 `edge`）。
  容器内可直接 `docker run --rm fusionbox doctor` / `status --json` / `report --html -`，适合只读体检与演示。
- 公开文档站 `docs/guide.html` 同步版本钉定与 Docker 试用法；README 双语 30 秒上手与最近更新更新；
  语言包 3413 → 3417 键（+4）。

## v1.57.0

- **新增 `fusionbox report --html <FILE>`**：只读生成自包含单页 HTML 体检报告（深浅色自适应），数据来自
  `status --json` 与 `doctor --json`：主机 / FusionBox 版本 / OS / CPU / 内存（含已用百分比）/ 根分区、
  4 项依赖、模块状态、doctor 检查明细与 OK/WARN/FAIL 汇总；所有字段做 HTML 转义。`--html -` 输出到 stdout；
  写文件自动创建父目录并原子替换（0644）；非 root 可运行；非法参数 rc=2。
- **补齐开源社区工程文件**：`CONTRIBUTING.md`、`SECURITY.md`、`CODE_OF_CONDUCT.md`、
  `.github/ISSUE_TEMPLATE/bug_report.yml`、`.github/ISSUE_TEMPLATE/feature_request.yml`、
  `.github/PULL_REQUEST_TEMPLATE.md`。
- 公开文档站 `docs/guide.html` 新增「HTML 体检报告」小节；README 双语速查与最近更新同步；
  语言包 3409 → 3413 键（+4）。

## v1.56.0

- **新增 `fusionbox market managed outdated [--json]`**：只读、离线检查已安装受管应用是否有目录更新——
  - 声明式条目：逐服务比对已存快照与当前目录镜像，给出 `changes` 明细与 `update` 提示（`images` 可原地换镜像，
    `reinstall` 表示服务集合/结构变化）；镜像/目录摘要一致则 `current`；
  - legacy 固定摘要条目：通过容器引擎 RepoDigests 判断摘要是否匹配（`current` / `outdated`）；
  - 纯标签 legacy、镜像已被清理或目录类型变化等无法离线判定的标 `uncheckable`；不在当前目录的标 `removed`；
  - `--json` 输出 `schema_version` / `tool` / `catalog` / `summary` / `apps`；无注册记录时输出空清单不报错。
- **Docker 日常命令补齐**：
  - `fusionbox panels docker logs <容器> [--tail N]`：校验容器存在后输出最近 N 行日志（默认 200；容器名/ID
    严格校验，`--tail` 仅接受数字，非法参数 rc=2）；
  - `fusionbox panels docker stats [容器] [--json]`：表格（名称 / CPU% / 内存 / 内存% / 网络 / 磁盘 / PIDs）
    或 `--json` 输出 NDJSON（`docker stats --no-stream --format '{{json .}}'`），便于脚本采集。
- 帮助与文档：`market managed` 帮助新增 `outdated` 说明；公开文档站 `docs/guide.html` 同步；README 双语
  速查与最近更新同步；i18n 键数不变（3409）。

## v1.55.0

- **新增公开文档站**：<https://motao123.github.io/FusionBox/guide.html>（源码 `docs/guide.html`）。覆盖：
  快速开始（安装、`doctor` 自检、语言切换、更新/自动更新/卸载）、9 大模块速查表、自动化与集成（JSON 输出、
  Prometheus `metrics` 与 node_exporter 接入、MCP 只读工具、`cluster health` 多机汇总、Webhook 告警格式与
  用法）、应用市场（受管 / 经典 / 官方脚本）、备份与迁移（Compose 备份、dbdump/dbrestore、跨主机迁移）、
  安全与隐私、FAQ 与链接。
- 首页导航、首屏按钮、页脚与中英 README 顶部新增「文档 / Docs」入口；文档页与首页共用深浅色主题。
- 本版只新增文档与入口，不改动任何命令行为（i18n 3409 键不变）。

## v1.54.0

- **新增通用 Webhook 通知渠道**：`fusionbox system notify webhook [show | set <URL> [格式] | off | test]`，
  在 `/etc/fusionbox/notify.conf` 里写 `WEBHOOK_URL` / `WEBHOOK_FORMAT`（0600；`show` 只显示主机，不打印完整 URL）。
  支持 `feishu`（飞书群机器人）/ `dingtalk`（钉钉）/ `wecom`（企业微信）/ `ntfy` / `generic`（`{"text": "..."}`），
  默认 `auto` 按主机名自动识别。URL 仅通过 curl 的 stdin 配置传入（不出现在进程参数里），消息体经 0600 临时文件传递。
- **三套定时告警脚本统一接入**：`notify-check`（资源阈值）、`traffic-guard`（流量阈值）、`health-check`（doctor
  巡检）现在都支持「Telegram 和/或 Webhook」：只配 Webhook 时无需 Telegram 凭据也能告警；两个都配则各自发送，
  冷却 / 重试 / 状态语义保持不变；原 Telegram 行为不变（菜单保存 TG 配置时也会保留已设的 Webhook）。
- 用法示例：`fusionbox system notify webhook set "https://open.feishu.cn/open-apis/bot/v2/hook/xxxx" feishu`
  → `fusionbox system notify webhook test` → 到 `system notify` 菜单重装资源告警（或重跑 traffic-guard / health-check 的安装）。
- 语言包 3397 → 3409 键（+12）。

## v1.53.0

- **新增 `fusionbox metrics`**：Prometheus 文本格式的指标输出（版本、CPU 核数、1 分钟负载、内存总量/可用、
  根分区总量/已用/可用、4 项依赖是否安装），只读、非 root 可跑。`--textfile <路径>` 把指标原子写入 0644
  文件，可直接交给 node_exporter 的 textfile collector，接入 Prometheus / Grafana / Beszel 等。
- **新增 `fusionbox mcp`**：只读 MCP（Model Context Protocol）stdio 服务器，供支持 MCP 的 AI 客户端/Agent
  调用 FusionBox。实现 `initialize` / `tools/list` / `tools/call`，提供 4 个只读工具：
  `fusionbox_doctor`、`fusionbox_status`、`fusionbox_search`、`fusionbox_market_catalog`；不接受写操作。
- **新增 `fusionbox cluster health [--json]`**：对 `cluster` 登记的每个节点远程执行 `doctor --json`，汇总
  ok / warn / fail / unreachable 与 overall；退出码 0（全部 ok/warn）、1（有 fail 或不可达）。可选
  `--identity <key>` 指定专用密钥、`--timeout <秒>` 控制单节点超时。
- 语言包 3390 → 3397 键（+7）。

## v1.52.1

- **仓库不再包含 `tests/`**：测试资产只保留在本地与验证服务器（`.gitignore` 排除，`.gitattributes`
  的 `export-ignore` 继续保证发布包不含测试）。CI 的 `syntax` 回到纯静态门禁，不再在仓库内跑
  `tests/run_checks.sh`。
- 上一版 v1.52.0 的功能（`compose-backup dbdump / dbrestore` 数据库逻辑备份）保持不变；
  本次没有功能变化。

## v1.52.0

- **`compose-backup` 支持数据库逻辑备份**：
  - `fusionbox panels compose-backup dbdump <项目> <归档> --confirm-online-dump`：对注册 Compose 项目里的
    PostgreSQL / MySQL / MariaDB 服务做原生在线转储（PostgreSQL 按库 `pg_dump --clean --if-exists`；
    MySQL/MariaDB `mysqldump --single-transaction`），打包成带 manifest 与 SHA-256 的归档，不停止服务。
  - `fusionbox panels compose-backup dbrestore <项目> <归档> --confirm-db-restore`：先完整校验归档，
    再逐库恢复（目标库不存在会自动创建；psql 使用 ON_ERROR_STOP 遇错即停）。
  - 前提：数据库服务在运行；原有的文件级 backup/restore（停写一致性）保持不变。
  - 本次真机验证覆盖 PostgreSQL；MySQL/MariaDB 使用相同的原生工具路径，尚未做真机验证。
- **`tests/` 随仓库提供并进入 CI**：GitHub `syntax` job 与 CNB `syntax` stage 在静态门禁之后追加
  `tests/run_checks.sh`（无需 root / Docker / 网络的行为回归）；`tests/comprehensive_test.sh` 与
  `tests/acceptance/` 仍只在本地与验证服务器运行；发布包依旧不含测试（`tests/ export-ignore`）。

## v1.51.0

- **新增 `fusionbox system health-check`**：定时健康巡检，四条子命令：
  `install`（安装，每 15 分钟运行一次）/ `uninstall` / `status`（看状态与最近记录）/
  `run`（立即手动跑一次）。
- 每次巡检执行 `fusionbox doctor --json`，把 `ok / warn / fail` 摘要写进
  `/var/log/fusionbox-health.log`（超过 1MB 自动裁剪）；发现失败项且
  `/etc/fusionbox/notify.conf` 配了 Telegram 时会发一条告警（6 小时冷却，避免刷屏）；
  没配凭据就只写本地日志，不打扰也不报错。
- 默认不安装（需要时执行 `fusionbox system health-check install`）；`status` 可随时查看
  是否已启用与最近几条记录。

## v1.50.1

- **修复：定时告警的正文在真实 cron 里是空的**。`fusionbox system notify`（资源告警）和
  `fusionbox system traffic-guard`（流量守护）安装的定时脚本此前没有加载 FusionBox 的语言包，
  cron 平时执行时取不到告警文案（日志/通知里是空消息）。现在两个脚本启动时会自己只读加载
  已安装的配置与语言包（跟随你的界面语言），源码缺失时也有可读的兜底文本。
- 如果你已经在用这两项：升级后到 `fusionbox system notify` / `fusionbox system traffic-guard`
  菜单里各重新点一次「安装」（资源告警是第 3 项），让新脚本落盘即可，其他配置不用动。

## v1.50.0

- **`fusionbox status --json`**：状态快照的机器可读输出（平台 / CPU / 内存 / 磁盘 / 依赖 / proxy / bbr /
  docker / nginx / warp），字段名固定英文、不随界面语言变化；非 root 也能跑（普通
  `fusionbox status` 仍需 root）。
- **`fusionbox market managed catalog --json`**：受管应用目录的机器可读 JSON（目录元信息 +
  每个应用的 kind 与 spec）。
- **官方脚本应用现在会留一条安装登记**：`fusionbox market official install <id>` 成功后，记录 id、
  时间、上游脚本地址与脚本 SHA-256 到 `/var/lib/fusionbox/market-official-installed.tsv`；
  `fusionbox market official list` 会标出已安装的条目，`fusionbox market official installed`
  查看登记明细。只记录「装过什么脚本」，升级 / 卸载 / 备份仍按上游方式（不受管）；登记写入
  失败不会让安装失败。
- 修复了非 root 被拒绝时的提示：之前会显示 `L: command not found` 而不是本地化的「需要 root」提示。
- 本次只有新增，不改动已有命令的默认输出（`status` 不带 `--json` 时与原来一致）。

## v1.49.0

- **新增 `fusionbox doctor` 环境自检**：一条命令看这台机器适不适合跑 FusionBox——平台、权限、
  安装完整性、下载工具、Python、配置、服务管理、Docker、磁盘、内存，逐项给出 OK / WARN / FAIL。
  默认只读（不装包、不改配置、不重启动服务），非 root 也能跑。加 `--json` 输出固定字段的
  JSON 供脚本读取；退出码 0 表示没有 FAIL，1 表示有 FAIL。
- **新增 `fusionbox search <关键词>`**：忘了命令叫什么的时候，跨 9 个模块的帮助正文搜一遍，
  比如 `fusionbox search dns`。不区分大小写，结果按模块列出。
- **bash 补全现在真的能用了**：执行 `eval "$(fusionbox completion bash)"`（或把输出放进
  `/etc/bash_completion.d/fusionbox`）之后，`fusionbox <TAB>` 补全一级命令，`fusionbox system <TAB>`
  补全该模块的子命令。补全候选直接从已安装的模块源码读取，以后加子命令不用改补全表。
- 顺手修正了两处文档与实际不符的地方：`.gitattributes` 里关于 tests/ 的注释，以及 README 里
  让人误以为验证数字是「当前」的措辞（现在指向最新的逐项记录）。

## v1.48.1

- **订正上一版说明里的一处不准确描述**：v1.48.0 的说明把「卸载时会报错」这个问题写成
  「卸载卡在中间、状态没写完整」，这与实际不符——卸载本身是正常完成的，容器已删除、数据与
  凭据按设计保留，真正的问题只是命令以报错结束，并且少打印一行「凭据保留在哪」。
  这个错误是我们自己复核时发现的，已按代码的实际行为改写。
- 本次**没有任何功能变化**，代码只改了一处注释。如果你已经升到 1.48.0，正常升级即可。

## v1.48.0

- **新增 2FAuth 条目**：自托管的双因素验证码管理器，TOTP / HOTP / Steam Guard 都能管，
  单容器 + SQLite，容器以普通用户（uid 1000）运行，只监听本机 `127.0.0.1:8098`。装好后
  打开页面注册账号就能用。
- **新增 Nexterm 条目**：自托管的 SSH / VNC / RDP / SFTP 远程管理面板，只监听本机
  `127.0.0.1:8099`。有两处需要如实说明：
  - 它以容器内 root 运行——该镜像没有声明数据卷，换成普通用户会在启动阶段因无法创建
    数据目录而直接失败（实机验证过）。能力收敛（全部 cap 丢弃 + 禁止提权）照常生效。
  - 它走桥接网络，所以官方推荐 host 网络才有的能力用不了：网络唤醒、连接宿主机本机
    端口上的服务；另外没有挂载 Docker socket，它内置的 Docker 管理功能也不可用。
- **凭据生成支持三种编码了**：上一版只会生成 URL 安全 base64，而 2FAuth 这类应用要求
  标准 base64，用错了它启动就失败（返回 500）。现在应用可以按需要声明 `urlsafe` /
  `base64` / `hex`。这个坑是实机试出来的，不是照文档写的。
- 两个新条目都跑通了完整生命周期：安装 → 健康检查通过 → 卸载保留数据与凭据 → 复用数据
  重装后**凭据指纹逐字节不变**。
- **修一个卸载时会报错的问题**：上一版新增的「卸载后打印凭据保留位置」，对一部分早期形态的
  应用会触发报错。卸载本身是正常完成的（容器已删除、数据与凭据按设计保留），但命令会以报错
  结束，并且少了「凭据保留在哪」这行提示。现在不会再报错。
  （这个问题是完整回归跑出来的，不是用户反馈。）

## v1.47.0

- **受管应用可以带「安装时生成的凭据」了**：像 LiteLLM 这类要求随机密钥的服务，现在安装
  时自动生成主密钥与数据库口令，写进 **0600 文件**后由 Compose 引用。密钥不进 compose
  文件、不进命令行、不进系统备份，只有宿主机上的保密文件和容器进程环境能看到。
- **新增 LiteLLM 条目**（模型网关 + PostgreSQL）：镜像摘要固定、依赖顺序启动，仅监听本机
  `127.0.0.1:8097`。装好后请用 `docker exec` 进入容器查看首次配置入口。
- **凭据不重复生成**：卸载会保留凭据，重装复用同一份——避免作废已经存进应用数据库的密钥
  （真机验证过重装后指纹逐字节不变）。
- **修复一个端口冲突**：`ntfy` 与 `rocketchat` 曾都用 8091，装了其中一个就装不了另一个；
  `ntfy` 让位到 8095。目录校验现在会直接拒绝两个条目共用同一端口，不再拖到安装时才报错。

## v1.45.0

- **新增「官方脚本安装」入口**：有些应用装不进本工具的受管模型（需要特权容器、
  Elasticsearch，或必须占用公网裸端口），对它们不再强行接入，而是提供一条直通上游
  官方安装脚本的路——`fusionbox market official install <id>`，也可在市场菜单里选。
  首批收录 **JumpServer**（堡垒机）与 **SafeLine 雷池**（WAF）。
- **执行前你会看到脚本指纹**：下载后先展示来源与 SHA256，并打印脚本地址，需输入 `YES`
  才执行。这类脚本会创建特权容器或改动系统，所以只在交互终端可用（脚本与 CI 中直接拒绝）。
- **这些应用装完后归上游管**：本工具不接管其升级、卸载与备份，请按上游官方文档操作。
- **下载更可靠了**：以往上游地址返回 404 时，错误页会被当成文件悄悄存下来（拿它当
  脚本执行不会有任何报错）；现在 HTTP 错误会直接判为失败并明确提示。

## v1.44.3

- **代理后端只剩 Xray / v2ray / sing-box**：Clash.Meta 已从安装菜单移除。它此前虽然能装上，
  但无法在本工具里添加节点，服务也起不来——它的配置格式与 FusionBox 生成的不同。
- **如果你之前装过 Clash.Meta，不用担心**：`fusionbox proxy uninstall` 仍会把它和它的服务
  一并清理干净。
- 不需要你做任何操作。Xray / v2ray / sing-box 的安装、节点管理、状态查询方式完全不变。

## v1.44.2

- **代理配置校验失败时真正回滚了**：上一版的"回滚"实际是把刚写入的坏配置原样写回，
  旧的好配置已经丢失。现在校验失败会恢复到你原来的配置，服务维持原状。
- **校验失败不再重启代理服务**：添加/删除节点时若新配置未通过内核校验，操作中止，
  坏配置不可能被加载进正在运行的代理。
- **报错信息正常显示了**：上一版三处提示因内部文案编号写错，界面上显示的是
  `MSG_PROXY_xxxx` 这样的编号而不是说明文字。
- **校验用的是当前内核**：上一版会用磁盘上找到的第一个内核去校验配置，机器上装过
  多个内核时可能用错内核、把合法配置误判为坏配置。
- **安装 Xray/v2ray 更稳**：解包所需的 unzip 缺失时会自动安装，且安装失败会先刷新
  软件包索引再重试一次（最小化系统上索引过期是常见原因）。

## v1.44.1

- **移除 MTProto 协议**（v1.43.11 引入）：实测发现 Xray 与 v2ray 的当前版本都已
  不支持 MTProto 入站（配置会被内核拒绝，且一个坏配置会拖垮该后端下的全部代理
  配置）。协议总数回到 15 种。
- **代理配置加内核校验**：添加/修改代理配置时会先用内核的 test 模式校验，失败
  自动回滚旧配置——坏配置不再可能影响正在运行的代理。
- **安装代理内核更省心**：Xray/v2ray 发行包解包所需的 unzip 缺失时会自动安装。

## v1.44.0

- **受管应用新增 RocketChat 团队聊天**：`fusionbox market managed install rocketchat --confirm`。
  MongoDB 双容器、镜像摘要固定、依赖顺序启动，仅监听 localhost:8091（公网访问请用
  `fusionbox web` 配反向代理 + TLS）。首次访问网页向导创建管理员。支持复用数据重装
  与按服务换镜像。
- **README 软件数与源码派生值对齐**：市场应用计数在主页与两份 README 之间不再有
  「下限口径」与「精确口径」的分歧，统一由源码派生并由闸门强制。

## v1.43.11

- **代理新增 MTProto 协议**：Telegram 专用代理。`fusionbox proxy add` 选择 MTProto
  （仅 Xray 后端支持；v2ray-core 已弃用该 inbound），生成配置后直接给出
  `tg://proxy?server=…&port=…&secret=…` 分享链接，在 Telegram 里点开即用。
  协议总数 15 → 16。
- **评测矩阵新增 UnixBench**：经典 UNIX 基准测试，编译 byte-unixbench 后运行
  CPU 与文件拷贝项，完整一轮约 30 分钟（重型档）。上游为 bench.sh 同作者的
  teddysun/across 仓库，已纳入上游 URL 存活巡检。
- **协议计数同步**：主页与 README 的协议总数已更新为 16 种。

## v1.43.10

- **新增内存压测**：`fusionbox system memtest [大小MB] [轮数]`，也可在
  `fusionbox system tools` 菜单选第 13 项。基于 memtester：默认取当前可用内存的
  一半（下限 64MB），硬上限为可用内存的 90%——宁可测得少，也不会把机器压到
  内存耗尽。memtester 未安装时交互确认自动安装；脚本/管道等非交互环境只打印
  安装提示，不会偷偷装包。压测发现错误会明确报警（建议更换内存或联系服务商）。
- **测试卫生**：修复更新路径的快捷链守卫——当部署目标不是标准安装位（如测试的
  临时目录）时不再写 `/usr/local/bin` 全局快捷链。这一直是测试环境软链泄漏的
  根源，也是此前 `fb: command not found` 悬空链问题的根因。

## v1.43.9

- **配置文件注释不再被写坏**：修复 `privacy` / `lang` 等写配置操作的一个格式缺陷——
  正则匹配会吞掉行尾注释前的对齐空格，导致每次写配置都把注释粘到值上
  （例如 `stats: false# 匿名使用统计…`）。现写入时注释统一保留两格缩进，
  已被粘住的注释会在下一次写配置时自动恢复正常对齐。功能行为不受影响，
  纯可读性修复。

## v1.43.8

- **重装/更新会自动修复失效的 `fb` / `FB` 快捷命令**：如果这两个命令是指向已不存在
  目标的悬空软链（例如某次安装的临时目录被清理后遗留），重装或更新时会自动重建；
  此前"外部同名命令不覆盖"的保护守卫会把这种断链误当成别人的命令而放任不管，
  导致 `fb` 永远 command not found。真正的外部同名命令（正常文件、有效的他人软链）
  仍然一律不碰。

## v1.43.7

- **第三方脚本源更可靠**：新增"上游 URL 存活巡检"——评测矩阵与工具类功能调用的第三方
  脚本地址（当前 21 个）全部纳入持续探活，任何一个失效都会让 CI 变红，而不是等用户
  踩到才发现。本轮基线实测 21/21 全部存活。
- **卸载更干净**：卸载后不再遗留空的主体目录。
- **文档更精确**：安装命令注明需要系统已带 curl 或 wget（否则命令会静默失败，这是
  此类安装命令的通病）；历史验收数据明确标注为"历史基线"，与当前口径分开。
- **质量口径**：补跑了完整回归套件并覆盖 v1.43.4-6 的全部改动，零失败；本轮还修正了
  一处变更日志违反项目外部引用策略的问题。

## v1.43.6

- **新增"系统一键重装"**：`fusionbox system tools` 菜单第 12 项。调用上游
  [bin456789/reinstall](https://github.com/bin456789/reinstall)（13k+ 星、GPL-3.0、持续维护），
  目标系统支持 Debian 12/13、Ubuntu 22.04/24.04、Alpine 3.22 与自定义 DD 镜像（https URL）。
  GitHub 不可达时自动改走 CNB 镜像下载上游脚本，执行前展示脚本 SHA256 指纹。
- **⚠ 使用前必读**：重装会**销毁整盘数据且不可回滚**。仅限 KVM/独立服务器（OpenVZ/LXC/
  容器不支持）；仅在交互终端可用（脚本/CI 自动拒绝）；需要连续确认三次（风险告知、
  输入 YES、最终确认）。新 root 密码可直接输入或由工具自动生成（只展示一次，请立即记录）。
  写入引导后需重启才真正开始重装；安装期间可通过商家 VNC 观察进度，安装失败也可
  SSH 救砖（上游自带 Alpine 救援路径）。
- **建议先备份**：重装前请确认已备份网站数据、数据库与配置文件；FusionBox 的
  `system backup` 只备份系统配置，不替代完整备份。

## v1.43.5

- **GitHub 访问受限也能更新**：`fusionbox update` 检查更新遇到 GitHub 不可达时，自动改走
  CNB 镜像下载发布资产——镜像资产与 GitHub 逐字节一致，仍通过 SHA256 校验后才安装；
  镜像与 GitHub 都不可用才回落 main 分支快照。与安装器共用同一套镜像
  （`FUSION_MIRROR` 环境变量可覆盖）。
- **生效时点请留意**：更新检查由你当前正在运行的版本执行。从 v1.43.4 或更早版本升级到
  本版时，那一次更新仍走原路径；**升到本版之后**，后续更新（含自动更新计划任务）才
  具备镜像后备能力。

## v1.43.4

- **GitHub 访问受限也能安装**：安装器检测到 GitHub 不可达时，会自动改走 CNB 镜像下载
  发布资产——镜像资产与 GitHub 逐字节一致，仍通过 SHA256 校验后才安装。
  纯镜像的手动安装步骤见 README「GitHub 访问受限时的备用安装」；自建镜像可用
  环境变量 `FUSION_MIRROR=https://你的镜像仓库` 指定。
- **依赖安装更抗抖动**：首次安装依赖若撞上软件源瞬时故障（如镜像池 404），安装器会
  自动刷新软件源索引并重试一次，不再直接中断。
- **语言一次性覆盖修复**：`FUSION_LANG=en fusionbox help` 这类单次覆盖，此前在任何
  已安装的系统上都会被配置文件里的 `lang: auto` 压掉（等于永远无效）。现在 `auto`
  表示"尚未选择"，环境变量可以生效；用 `fusionbox lang en` 显式设置过的语言仍然优先。
- **英文文档更纯粹**：README.en 的品牌名统一为官方英文名（宝塔 → BT Panel、
  哪吒监控 → Nezha monitoring、棉花云 → Mianhua Cloud），命令占位符改为英文
  （`<name>`、`<port>`、`<keyword>`、`<app>`），正文中文残留清零。
- **受限环境更安静**：HOME 不可写（例如容器内的受限用户）时，`fusionbox help` 等
  只读命令不再打印日志写入报错；日志自动停用，功能不受影响。
- **文档勘误**：README 曾写"完整 Docker 卸载尚未实现"，实际
  `fusionbox panels docker uninstall` 早已提供一键完整卸载（容器/镜像/卷/网络/软件包，
  数据可选保留，需输入 YES 确认），已按实际能力订正。
- **老用户建议补一个配置键**：v1.43.3 之前安装的用户，配置文件里没有
  `panels.bt_install_code`，`fusionbox panels bt` 会以不带渠道码的方式安装
  （与宝塔官方默认行为一致，不影响使用）。如需携带渠道码，在
  `~/.config/fusionbox/config.yaml` 的 `panels:` 段下加一行：
  `bt_install_code: rU2tN9mZ`。新装用户无需任何操作。

## v1.43.3

- **安装与升级更顺手**：安装程序默认中文（此前在 `LANG` 未设置或为 `C.UTF-8` 的服务器上会
  装出英文界面）；交互式安装完成后直接进入主菜单，不必再手敲命令。管道式安装
  （`curl | bash`）行为不变，仍只打印用法提示。
- **快捷命令**：装完可直接敲 `fb` 或 `FB` 打开，与 `fusionbox` 完全等价。系统里若已有同名
  命令，安装程序不会覆盖它；卸载时也只清除确实由本程序创建的那两个链接。
- **面板清单调整**：新增 1Panel 一键安装，移除 Aapanel，宝塔安装改为携带安装码。
  面板菜单编号不变，第 3 项现在是 1Panel。
- **升级说明改成人话**：`fusionbox update` 完成后打印的"本次更新内容"改自
  `docs/release-notes.md`，只写你能感知的变化和需要做的动作，不再罗列维护过程的记录。
  注意这条对**下一次**升级才生效：升级提示是由你当前正在运行的那个版本打印的，所以刚升到
  本版时看到的仍是旧格式。
- **一处描述修正**：评测矩阵里 TcpQuality 这项的名字与说明原写成"TCP 重传"，实际是
  向全国三网运营商节点做 TCP 质量探测，已改准。

## v1.43.2

- **面板类一键部署默认只对本机开放**：Halo、KodExplorer、LinkStack、Uptime Kuma、
  Vaultwarden、Memos 部署完成后只监听 `127.0.0.1`，公网地址访问不到。要从外部使用，
  两种做法任选：用 `fusionbox web` 配反向代理并签发 HTTPS 证书后按域名访问；
  或临时用 SSH 隧道 `ssh -L 端口:127.0.0.1:端口 root@服务器` 在本地打开。
  其余一键部署（WordPress、Nextcloud、Discuz、Flarum 等站点类，以及 Emby、Jellyfin
  等局域网媒体服务）保持原来的对外方式，行为未变。
- **密码管理器不再接受陌生人注册**：Vaultwarden 部署后注册功能是关闭的。添加第一个账户时，
  按部署完成时屏幕给出的步骤临时打开注册、建号后再关闭。
- **监控栈模板不再有内置管理员口令**：使用 `templates/docker/monitoring.yml` 前，请在同目录
  的 `.env` 里设置 `GRAFANA_ADMIN_PASSWORD`；没设置时启动会直接报错提示，而不是用默认口令。
  Prometheus 与 Grafana 面板同样只对本机开放。
- **Web 模块生成的站点更规范**：新建站点、反向代理与 HTTPS 配置会带上三类常用安全响应头；
  已废弃的 `X-XSS-Protection` 不再下发。HSTS 需要你自行决定，配置里留有说明。
- **修复**：`fusionbox web` 里的"苹果 CMS 一键部署"此前一直用不上专用镜像，部署出来的是
  一个空的通用 PHP 容器；现在优先使用专用镜像，只有它不可用时才回落到通用方案。
- **遥测更收紧**（遥测默认关闭，需你主动开启才会上报）：上报请求的体积上限与跨域写入
  限制都已加强，统计接口的行为不变。
