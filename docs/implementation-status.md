# 当前实施状态（v1.49.0）

2026-12-19 本轮（1.49.0）按项目评估的 P0 清单落地「可发现性与自检」三项（纯增量，不动受管模型）：① **`fusionbox doctor [--json]`**（新全局命令，只读、非 root 可运行）：10 项固定 id 检查（`platform` / `privilege` / `installation` / `download` / `python3` / `config` / `service-manager` / `docker` / `disk` / `memory`），逐项 `ok` / `warn` / `fail` / `skip`；探测带 3 秒超时；`--json` 输出 `{"schema_version":1,"tool":"fusionbox","version":"…","checks":[{"id","status","detail"}],"summary":{...}}`（`id`/`status` 固定英文，`detail` 本地化）；退出码 0（无 FAIL）/ 1（有 FAIL）/ 2（参数错误）。阈值：根分区 ≥90% 记 warn、可用内存 <256MB 记 warn、docker 已装但当前用户连不上守护进程记 warn、未装 docker 记 warn。② **`fusionbox search <关键词>`**（只读）：在 9 个模块的 `*_help()` 输出上 `grep -iF`（先剥 ANSI 颜色），每模块 ≤12 行；无匹配退出码 1；非交互缺参退出码 2。③ **bash 补全真正可用**：原 `src/init.sh` 的 `_fusion_completion` 只在 fusionbox 进程内 `complete -F`、用户交互 shell 拿不到（也没有安装路径）→ 删掉该死代码，新增 `src/lib/completion.sh`，`fusionbox completion bash` 输出脚本（`eval "$(fusionbox completion bash)"` 或 `/etc/bash_completion.d/fusionbox`）；一级补全 23 个全局命令，二级按 `*_main()` 的 `case "$cmd"` 缩进解析（避开嵌套 case，system 得 59 项），`help <模块>` 补模块名，`doctor` 补 `--json --help`，`fusionbox` 与 `fb` 都注册。④ **文档订正**：`.gitattributes` 注释与 `.gitignore`（tests/ 不入库）矛盾已改；README 真机表 203/203（v1.43.10 口径）与诚实边界 193/193（v1.43.0 口径）分别标注基线并指向本文件。⑤ **i18n**：新增 40 键（3322 → 3362），`site_facts.py --write` 回写。**验证**（服务器 `163.227.192.54`，Debian 13 trixie / 6.12.118 / python 3.13.5 / 32G 内存 / 为跑完整套件后装 Docker 26.1.5 + Compose 2.26.1）：静态门禁全绿（bash -n、py_compile+catalog、i18n、README 双语、site_facts、暴露审计、版本一致性）；`tests/run_checks.sh` **216/216**（root 与 `nobody` 各跑一次；非 root 需对仓库目录 `a+rwX` 以允许 `py_compile` 写 `__pycache__`）；`tests/comprehensive_test.sh` **bash 3 个 + python 36 模块，RC=0**（387 秒）；新增 `tests/test_doctor.py` **25/25** 并已登记 `PY_TESTS`；`fusion_deploy` 部署 `/etc/fusionbox` 后 `fusionbox doctor` → **OK 10 / WARN 0 / FAIL 0**（未装 Docker 时 9/1/0），`doctor --json` 可被 `json.tool` 解析；非 root doctor → 7 OK / 3 WARN / 0 FAIL；`search ssh`、`completion bash` 过了 `bash -n`、`eval` 后 `_fusionbox_subcommands system` 返回 59 项、`help` 列出三个新命令。**未做（留下批）**：P0-3「tests 入库 + CI 行为回归」仍维持「tests 不入库」的既有约定未改；P0-4 只做了 `doctor --json`（`status` 等未加 `--json`）；P1 各项未动。

2026-10-10 本轮（1.48.1）**纯文档订正，无功能变化**，两处都是「文档高估/错述自身状态」——本项目一贯把这类债和代码缺陷同等对待：① **订正 v1.48.0 对卸载报错后果的描述**（MonkeyScan 在 PR #77 评审指出）：初稿写「容器已删、registry 仍为 installed 的半成品」，而 `operate('uninstall')` 实际顺序是 `stop/rm`（948-950）→ `state='uninstalled'` + `save()`（951-952）→ 崩溃点，**状态在崩溃前已完整落盘**，真实后果只是非零退出 + 少打印一行「凭据保留位置」。已同步改 6 处（代码注释、CHANGELOG、release-notes、双语 README、本文件）。② **订正 `docs/roadmap.md` B3 的高估**：该节称两主机夹具「一次覆盖 5 项（含 G15/G16）」，但按 `tests/acceptance/two_host.sh` 的实际断言核对，脚本**既没有 `cluster sshout connect` 也没有 `system rsync` 远端执行**，实际只覆盖 G29/G61/G63 + `cluster add/trust/node-exec/exec`；因此本表 G15（connect 真实目标需第二台主机）/G16（远端执行依赖第二台主机）标注「未验证」**是准确的**，不应当作过期陈述清理，而 roadmap 那句才是错的。结论：G15/G16 属**「条件可造、夹具已有、脚本没跑」**，与「环境阻塞」性质不同，已单独列出待补。门禁：7 道静态检查全绿（含 bash 语法、i18n 3322 键、README 双语闸门、Pages facts 10 项派生、compose 暴露审计、版本一致性）。

2026-10-10 本轮（1.48.0）A6 第一/二档收尾：① **新增框架能力「凭据编码 encoding」**（`urlsafe` 默认 / `base64` / `hex`）——起因是实机发现上一版只产出 urlsafe，而 2FAuth（Laravel）对 `APP_KEY` 做 `base64_decode`、PHP 解码器**静默丢弃 `-`/`_`** → 解不出 32 字节 → 启动即 **HTTP 500**；实机对照 urlsafe 500 / 标准 base64 200。同时把 `SECRET_PREFIX` 放宽到 `[A-Za-z0-9_:-]{0,16}` 以支持 `base64:` 这类**格式标记**。② **新增 `twofauth` 条目**（id 不能用 `2fauth`：目录 `ID` 要求以小写字母开头）：数据落点澄清——`/srv/database/database.sqlite` 是指向 `/2fauth/database.sqlite` 的**符号链接**，具名卷挂 `/2fauth` 即覆盖全部数据；健康探针用「wget 取首页 + grep 品牌串」而非裸状态码（该应用 `/`、`/health`、`/api/health` 全是 SPA 兜底路由，任意路径都返回 200）。③ **新增 `nexterm` 条目**：`ENCRYPTION_KEY` 用 `encoding: hex`；**容器以 `0:0` 运行**——镜像未声明 `VOLUME`，具名卷初始为空且属 root，非 root uid 会在启动阶段创建数据目录失败而直接退出（实机验证）；桥接网络故 Wake-on-LAN 与宿主机 localhost 目标不可用，不挂 socket 故内置 Docker 管理不可用（均已写进条目描述）。**上游核实**：Nexterm 官方镜像是 Docker Hub `nexterm/aio`（搜索结果里的 `ghcr.io/nexterm/nextterm` 是拼写错误的 AI 生成内容，不采用）；2FAuth 是 `2fauth/2fauth`（v8.0.2，uid 1000）。门禁：服务器 `run_checks.sh` **212/212**、`test_market_secrets.py` **50/50**（新增 13 项）、market 相关 Python 测试全绿、`site_facts.py` 派生 `managed_declared` **6→8** 已回写。真机：两条目 install→healthy（8098/8099 均 200）、机密 `600`、compose 无明文、uninstall 保留并打印位置、`reinstall --reuse-data` 指纹逐字节不变。④ **修复 v1.47.0 引入的卸载崩溃**：`operate('uninstall')` 用 `spec['services']` 列举要保留的凭据文件，而 **legacy 扁平条目没有 `services` 键** → `KeyError`，崩溃发生在 `stop/rm` 容器与 `state='uninstalled'` + `save()` 落盘**之后**——**没有半成品**，真实后果是命令以非零退出 + traceback 结束（脚本/CI 会误判失败）且少打印一行「凭据保留位置」（初稿写成「状态未落盘、registry 仍为 installed」是**错的**，由 MonkeyScan 在 PR #77 评审指出后已订正）；改用 `spec.get('services', [])`（其余 12 处 `spec['services']` 都在 `is_manifest(spec)` 分支内，唯独这处漏了守卫）。该缺陷由 `tests/test_market_apps.py::test_uninstall_preserves_data_and_metadata` 抓到，**在 HEAD（未含本轮改动）上同样失败**，确认为既有问题；修复后 `test_market_apps.py` **40 项全 OK**。

2026-10-09 本轮（1.47.0）A7（harness 管理器）**收口**，并补上一条框架级能力（PR #70 + #72/#73/#74）：① **受管应用支持「安装时机密」**——应用级 `secrets[]` + 服务级 `secret_env`，安装时生成 → **按服务各一个 0600 文件** → compose 用 `env_file` 引用；**`env_file` 是整文件生效**，所以隔离只能靠拆文件（PR #70 曾错称已隔离，已修）；明文边界：compose/命令行/系统备份均不含，仅宿主机 0600 文件与容器进程环境含；**幂等**不重生成（真机验过 `--reuse-data` 后指纹逐字节不变）；卸载保留并打印位置。② **litellm 目录条目**（app + postgres:16，digest 固定、`depends_on`、仅 localhost:8097），**真机 L1 全通**（install→healthy、`/health/liveliness` 200、uninstall 保留、`reinstall --reuse-data` 指纹不变）。**真机抓出 3 个静态测试抓不到的问题**：机密名必须等于应用实读的环境变量名（postgres 读 `POSTGRES_PASSWORD`，叫 `DB_PASSWORD` 就因"未设密码"重启）；数据库必须显式 `user` 且**uid 随镜像变体不同**（`postgres:16` Debian 是 999、alpine 是 70，照抄别的条目会 `initdb: could not change permissions`）；`env_file` 整文件生效（见上）。`POSTGRES_PASSWORD_FILE` 虽被官方支持，但要求文件对容器 uid 可读，与 root 0600 冲突，**不采用**。③ **修复跨条目端口冲突**：`ntfy-v1` 与 `rocketchat` 曾都声明 8091（装了其一就装不了另一个），`ntfy-v1` 让位到 8095；**新增框架级校验**——`market_catalog.parse()` 现在拒绝两个条目共用同一 `published` 端口/协议，把这类问题从「安装时才发现」提前到「目录校验时」。门禁：i18n 审计 3322 键 / Pages facts 10 项由源码派生 / catalog 与机密测试全绿。**L3（真实模型对话/流式/用量统计）未验证**（需真实 API key），按设计稿 §5 不声称。（tests/ 不入库，回归在本地与验证服务器执行）

2026-10-09 本轮（1.45.0）新增「官方脚本安装（不受管）」入口（PR #66 + #67）：A6 第三档候选（JumpServer/ONLYOFFICE CS/RustDesk/雷池）**逐个核实后全部与受管模型冲突**（privileged / Elasticsearch / 公网裸端口），故不做受管接入，改为提供直通上游官方安装脚本的路径（`market official list|install`，market 菜单第 7 项，首批 JumpServer + SafeLine）。沿用 `system_reinstall` 既有约束：非交互拒绝 → 下载 → 展示 SHA256 + 脚本 URL → 要求 YES → 执行；不接管升级/卸载/备份。**真机验证抓到两个真问题并修复**：① `_download` 用 `curl -sL` 缺 `-f`，HTTP 404 时错误页被当成下载成功（14B 的 "404: Not Found" 照样算 SHA256 并打印）——影响所有 `_download` 调用方，加 `-f` 后 HTTP≥400 即失败；② JumpServer 脚本地址写成 `main`，而 `jumpserver/installer` 默认分支是 `dev`（实测 main 404 / dev 2482B 真脚本）。上游 URL **有意不进** `upstream_url_audit.py`（该脚本口径排除 `src/modules/`，纳入会假红），改由 `run_checks` 不联网结构断言 + 真机验证覆盖。门禁：i18n 审计 3322 键 / 结构断言 9/9 / 语法全绿；真机复验：404 按失败处理、两条目均下到 `#!` 开头的真脚本。（tests/ 不入库，回归在本地与验证服务器执行）

2026-10-09 本轮（1.44.3）移除不可用的 Clash.Meta 后端（"能装却起不来"）：mihomo 的配置 schema（proxies/proxy-groups/rules）与本模块生成的 Xray JSON（inbounds/outbounds）不兼容，启动参数也不同（mihomo 用 `-f`，不是 `run -c`），叠加 `_proxy_proto_supported` 对其拒绝**所有**协议 → 装得上、加不了节点、systemd 单元语法还不符 → 服务起不来。处置：`P_BACKENDS` 移除 clash-meta（安装菜单 4→3：Xray/v2ray/sing-box）；删除已无引用的 `_proxy_download_clash` 与下载分发 case；保留 `proxy_uninstall` 清理列表与 `_proxy_rebuild_config` 探针的 clash-meta 分支以兼容历史安装。文档联动：`site_facts.py` 派生的主页 `proxy_backends` 用 `--write` 回写为 3，README 中英后端清单与「4选1」同步（主页里 Clash.Meta 有两处，第一遍漏改场景卡，靠核验线上 Pages 的 grep 补上）。验证：真机（Ubuntu 24.04，端口 7503）菜单只剩 3 项、越界输入被拒、**xray 安装 + 加节点 E2E 通过**（端口监听、服务 active）；本地 harness 10/10；全门禁（i18n 审计 / Pages facts / README 中英同步 / 语法 / py_compile）全绿；线上 Pages 核验 `proxy_backends=3`、Clash 出现 0 次。（tests/ 不入库，回归在本地与验证服务器执行）

2026-10-08 本轮（1.44.2）修复 v1.44.1 引入的代理配置校验守卫缺陷（代码评审发现，全部经反向验证）：**P0** 备份时机在写入之后导致「回滚」是空操作（旧配置在写入时已丢失）→ 备份前移，无旧配置时删除坏配置；**P0** 三处 i18n 键名写错（引用 0121b/0121c/0210，定义 0208/0209/0207）导致用户看到键名乱码 → 改正；**P1** 校验用磁盘第一个内核而非 current_backend → 改读活动后端，未知内核保守放行；**P1** proxy add/del 忽略 return 1 仍 restart → 失败即中止；**P2** unzip 安装缺索引刷新兜底 → 补 install.sh 同语义；**P3** 尾部 `&&` 短路使首次安装误返回 1 → 显式 return 0。门禁：i18n_audit 新增「源码引用键 ⊆ 语言包定义键」断言（3685 处引用零悬空），此前悬空引用对 CI 隐形。验收：ConfigValidationGuard 8 项 + 反向验证 5/5 注入均变红。核实澄清：_proxy_proto_supported 拒绝 sing-box/clash-meta 是有意设计（配置格式不同），非缺陷；但 clash-meta 缺 proxy_install 提前引导 + systemd ExecStart 为 xray 语法，「能装出起不来的服务」列为后续 UX 项。验证：本地语法全绿、审计通过、8/8 测试。（tests/ 不入库，回归在本地与验证服务器执行）

2026-09-25 本轮（1.44.1）移除 MTProto 并加代理配置内核校验守卫：宿主机实测发现 Xray 26.3.27 与 v2fly 5.53.0 都拒绝 mtproto inbound（`unknown config id`），v1.43.11 新增的协议配置拖死统一配置（一个坏 inbound 拖垮全部入站，服务崩溃循环）。全部移除（P_PROTOCOLS 16→15、配置模板、tg:// 分支、支持矩阵；index.html/README 联动还原）；`_proxy_rebuild_config` 新增内核校验守卫（写前备份 → xray run -test / v2ray test / sing-box check / clash -t → 失败回滚 + MSG_PROXY_0207）；proxy 安装补 unzip 依赖自动安装（MSG_PROXY_0208/0209，最小化系统缺失导致发行包解包失败——宿主机 E2E 实测发现）。验证：坏配置移除后重建校验通过、fusionbox-proxy active、VLESS 端口恢复监听；三闸门全绿。
# 当前实施状态（v1.44.0）

2026-09-25 本轮（1.44.0）落地 A6 第三档首个多容器应用 **RocketChat**（market-catalog.v1.json 声明式第 5 项：db(mongo 6.0)+app(rocket.chat 6.11.0)，digest 固定、depends_on、仅 localhost:8091）。受管加固模型的三处实证适配全部由宿主机 E2E 发现并修复：mongo entrypoint 的 chown/gosu 在 cap_drop ALL 下不可用 → user 999:999 直跑；镜像自带 VOLUME /data/configdb 产生匿名卷触发所有权校验拒绝 → 声明为具名卷；部署层健康检查 2s 超时对 mongosh 必超 → bash /dev/tcp 探针（框架级 health_timeout 字段列入下批次）。另将 README 市场应用数从「70+」下限口径改为派生精确值（75）并由 site_facts 断言强制。验证口径：宿主机完整生命周期 E2E 全通；静态门禁 203/203；本地 199/4。

2026-09-25 本轮（1.43.11）落地最后两个可选项：**MTProto 协议**（P_PROTOCOLS 第 16 项，仅 Xray——v2ray-core 已弃用；配置模板 `settings.users[].secret` 16 字节 hex plain 模式；`proxy_url` 输出 `tg://proxy` 分享链接；添加流程专用提示替代 UUID 行；协议数 15→16 全链路联动）与 **UnixBench 评测项**（矩阵第 15 项，上游 teddysun/across——bench.sh 同作者长期维护，实测可达并纳入 URL 存活巡检；运行器为通用"下载→bash"结构零改动）。语言包 3295→**3297**。验证口径：容器实测 MTProto 配置生成（合法 JSON + hex secret）与 tg:// 链接解析、bench list 计 15 项、静态门禁与 i18n/site_facts 全绿。

2026-09-25 本轮（1.43.10）新增**内存压测**并修复测试卫生：①`system_memtest`（分发 `fusionbox system memtest [大小MB] [轮数]`，工具菜单第 13 项）——memtester 封装，默认取 MemAvailable 一半（下限 64MB）、硬上限 90%（宁少测不 OOM），参数校验，缺失时交互确认自动装（apt/yum/apk）、非交互只提示，结果诚实分档并记日志；语言包 3282→**3295**（MSG_SYS_2202-2214，13 键）；②悬空链根因修复——self_update 测试路径不传 bin 时快捷链守卫回退 /usr/local/bin 产生指向临时 base 的泄漏软链，现 `base != /etc/fusionbox` 且未传 bin 即跳过全局快捷链（生产行为不变）。门禁 **202→203**（断言 j）。验证口径：容器实测（缺包非交互提示/超限拒绝）+ 宿主机小容量压测通过；静态门禁 203/203；本地 Windows 198/4。

2026-09-25 本轮（1.43.9）修复 `_config_set_general` 的注释缩进归一缺陷（正则贪婪空白匹配吞掉注释对齐空格，`privacy`/`lang` 每次写配置把注释粘到值上；夹具实测已粘行一次写入即恢复）。附带记录：验证服务器 `~/.config` 曾出现 `stats: true`（回归期间测试写真实 HOME，污染源待定位），已用产品路径恢复默认关闭。

2026-09-25 本轮（1.43.8）修复快捷命令守卫的悬空软链盲区：用户在验证服务器实测 `fb` 得到 command not found，排查发现宿主机残留 `/usr/local/bin/{fb,FB} -> /tmp/fusionbox-install-*/installed/fusion.sh` 悬空软链（完整套件的安装器测试在宿主机运行时创建、测试清理临时目录后遗留）；正式安装被 `deploy.sh`"外部同名命令不覆盖"守卫跳过——守卫对 `-L` 为真的链接一律跳过，分不清他人的有效命令与本程序遗留的断链。修复：守卫新增悬空分支（`-L && ! -e` 视同未占用，`ln -sfn` 重建 + `Replacing dangling shortcut` 英文诊断，不新增语言包键），正常文件与有效他人软链仍不碰。门禁 **201→202**（断言 i：悬空重建分支静态 grep）。验证口径：容器实测断链 → 重装 → 自动重建且 `fb version` 正常；静态门禁 202/202；本地 Windows 197/4。附带收益：安装器测试泄漏全局软链的问题由此守卫自愈。

2026-09-25 本轮（1.43.7）为 v1.43.6 终审（四类用户视角全量复审，P0=P1=0、5 项 P2）的跟进批次，按优先级逐项落地：**①上游 URL 存活巡检**——新增 `scripts/upstream_url_audit.py`（提取双语语言包 + install.sh 的第三方 URL，当前 21 个、基线下限 15；GET 跟随重定向探活，超时 15s 重试 1 次；`--list` 离线模式供快闸门），接入 GitHub Actions 流水线联网执行；CNB 侧因出口对部分域名不稳定有意不接入（`.cnb.yml` 注明原因）；基线实测验证服务器 21/21 全部 200。**②卸载收尾**——`self_uninstall` 末尾 `rmdir` 收掉只剩空壳的主体目录（非空保留），容器实测不再残留。**③文档口径**——安装命令注明需 curl/wget（裸系统 `bash <(curl 失败)` 静默退 0 的通病）；「当前真机口径（v1.43.0）」改「历史基线」并指向当前口径行。**④验收欠账清偿**——服务器补跑完整套件（bash 229 + Python 764）覆盖 v1.43.4-6 全部改动，连抓三个问题：①外部引用策略（刻意的品牌隔离设计，quick gate 201 项不含此项）当场抓到 v1.43.6 CHANGELOG 违规提及同类工具箱项目名，按策略改写未开白名单口子；②受管市场夹具 19 项失败为环境缺件（新服务器 docker.io 未带 compose v2，装 docker-compose-v2 后归零）；③安装器真行为缺陷——curl 不可用且探针判在线时全部下载路径失败后直接退出，现下载链全失败且本地树存在时回落 `_do_local_install`，另将「GitHub 不可达 + 本地树存在」改为本地优先（与镜像引导文档一致）。另一条署名类报警为会话导出文件混入服务器副本所致（副本无 .git 时策略按目录扫描，该文件不在任何授权名单内），已清理并加入打包排除名单。门禁 **200→201**（断言 h：URL 巡检离线提取 + CI 接线）。验证口径：完整套件零失败、静态门禁服务器 201/201、URL 探活 21/21、容器卸载干净度实测；本地 Windows 197/4。

2026-09-25 本轮（1.43.6）新增**系统一键重装（DD）**，集成 [bin456789/reinstall](https://github.com/bin456789/reinstall)（13.3k 星、GPL-3.0、持续维护）：`src/modules/system.sh` 新增 `system_reinstall`（分发 `fusionbox system reinstall`，工具菜单第 12 项），流程为 TTY 门禁（`[[ ! -t 0 ]]` 拒绝，exit 2）→ `systemd-detect-virt` 虚拟化守卫（openvz/lxc/docker/podman/systemd-nspawn 拒绝）→ 三重确认（风险告知/输入 YES/最终 YES）→ 目标选择（debian 12/13、ubuntu 22.04/24.04、alpine 3.22、自定义 DD 镜像 URL）→ 密码（手输二次确认或自动生成 20 位，DD 模式跳过——上游 `--password` 在 DD 模式仅用于安装期观察日志）→ 双源下载上游脚本（GitHub raw → CNB `-/git/raw/`，后者经用户提供的国内源实测返回真实内容）→ 展示 SHA256 指纹（滚动发布不锁版本，诚实口径）→ 最终确认后执行 → 写入引导成功提示重启（y/N）→ 日志记录（密码脱敏）。上游失败提示未做更改可重试。语言包 3250→**3282**（MSG_SYS_2170-2201，32 键中英对等，EN 包避开 CJK 标点）；门禁 **199→200**（断言 g：函数/TTY 门禁/虚拟化检测/上游 URL/CNB 源五项静态 grep）；README 双语补系统工具能力行与 `system reinstall` 命令行。验证口径（诚实边界：重装主流程会抹盘，无法安全实测）：容器实测虚拟化守卫拒绝、非 TTY 拒绝（exit 2）、双源下载可达、上游 README CLI/环境要求逐项核对；本地套件与服务器静态门禁全绿；真机重装效果以上游自身测试与用户实践背书。

2026-09-25 本轮（1.43.5）补齐更新路径的镜像后备，使安装与更新共用同一套镜像：v1.43.4 给安装器加了 CNB 镜像后备后，实测发现更新路径（`fusionbox update` / `self_update_cron`）仍只走 GitHub、屏蔽 GitHub 的机器更新会失败。`fusion.sh` 新增 `_update_from_mirror`（`FUSION_MIRROR` 常量与安装器同源，环境变量可覆盖）：307 Location 匿名发现最新 tag → Release 资产 + SHA256SUMS 下载并同源校验 → 并入既有"已校验 Release 包"安装分支（版本比较、降级保护、`_update_show_notes` 全部复用）。**静默尝试、零新增语言包键**——更新由运行中的旧版 fusion.sh 执行，新增键会在"新 fusion.sh + 旧语言包"窗口打印裸键名；镜像最新版与当前一致时提前返回"已是最新"（复用 `MSG_MAIN_0008`），避免 cron 场景整包空下载。回落顺序：GitHub Release → CNB 镜像 Release → main 快照（无校验，既有提示）→ 报错。门禁 **198→199**（新增断言：更新镜像后备存在）。验证口径：屏蔽 GitHub 的裸容器实测镜像更新链路（v1.43.4 经镜像装出 → 新 fusion.sh 覆盖运行侧 → `fusionbox update` 走镜像升级 → 升级说明打印）、同版本免下载场景、镜像与 GitHub 资产 sha256 双端一致；静态门禁服务器 **199/199**。

2026-09-25 本轮（1.43.4）为用户视角审计的修复批次，按 P0→P2 逐项落地：**P0 服务器凭据**由维护者本人更换（旧端口/口令实测已不可达，闭环）；**P1 安装镜像后备**——实测发现 CNB 匿名 `-/raw/` 与 `-/archive/` 返回的是 HTTP 200 的软 404 HTML 页（不能用作下载源），仅 Release 资产真实可用且与 GitHub 逐字节一致（sha256 双端比对一致），`-/releases/latest` 以 307 Location 匿名暴露最新 tag，据此 install.sh 新增 `_download_mirror`（`FUSION_MIRROR` 可覆盖，默认 CNB）：GitHub 探测（curl→wget→`/dev/tcp`，镜像主机用 bash 内建 `/dev/tcp` 探测，裸系统无 curl 也能判）失败时照常装依赖后走镜像 Release 下载并过 SHA256SUMS 校验；GitHub 可达但 Release 下载/校验失败时同样回落镜像；校验逻辑抽取为 `_verify_downloaded` 双路径共用，新增 `MSG_INST_0035`（语言包 3249→3250，install.sh 内置表同步）；**P1 FUSION_LANG 优先级**——`common.sh::_load_config` 原先 env 先设、config 后覆盖，而安装器必写 `general.lang`（哪怕 `auto`），导致 docs/i18n.md 承诺的 `FUSION_LANG=en` 单次覆盖在所有已安装系统上失效（真机夹具复现：输出仍中文），改为显式配置 > 环境变量 > `auto`（跟随 `$LANG`）；**P2 日志静默降级**——`_init_log` 的 `mkdir` 失败时置 `F_LOG_OK=0` 静默停用，`_log_write` 加守卫与 `2>/dev/null`，HOME 不可写（容器内 nobody）的帮助输出 stderr 从 4 行噪声降为 0（真机实测）；**P1 文档勘误**——README 双语"完整 Docker 卸载尚未实现"为过期假话（`panels_docker_uninstall` 自 c5280aa/G30 起是含软件包卸载与数据擦除选项的完整实现，命令参考同文件早已列出 `panels docker uninstall`），按实际能力订正；**P2 README.en 净化**——品牌名改官方英文（宝塔→BT Panel、哪吒监控→Nezha monitoring、棉花云→Mianhua Cloud，与 en.sh 译法一致）、命令占位符改英文（`<name>`/`<port>`/`<keyword>`/`<app>`），正文中文残留清零（`CJK_ALLOW` 白名单清空）；双语闸门引入**占位符归一化**（命令行与行内代码比对前把 `<...>` 统一为 `<#>`，两边可各用目标语言书写占位符，其余仍逐字），负向测试复跑（删命令/命令本体错字仍被抓住）；README 双语各补 CNB 镜像手动安装 `<details>` 块；**依赖安装自动重试**——24.04 裸容器真机安装当场撞上 security 池与索引瞬时不同步（404 + `set -e` 裸死 RC=100），各包管理器分支改为失败后 `_ensure_dep_index --force` 强制刷索引重试一次、仍失败才报 `MSG_INST_0016`。门禁 **193→198**：新增 5 断言（FUSION_LANG 打破 auto / 显式 config 仍优先 / 日志静默降级 / 安装器镜像后备存在 / 依赖安装失败自动重试），run_checks.sh 加 Windows 环境提示（自动 `PYTHONUTF8=1`，fcntl 类假红以 Linux 为准），tests/README.md（不入库）记录运行口径。验证口径：新验证服务器（Ubuntu 24.04）Docker 隔离，Ubuntu 22.04 裸容器三条安装路径（GitHub 正常 / `/etc/hosts` 屏蔽 GitHub 后自动镜像 / 分支树本地离线安装）+ 24.04 裸容器真机安装 + 一次性失败包装器确证重试路径，`FUSION_LANG` 夹具矩阵（auto+en→en、en+zh_CN→en）、nobody 帮助 stderr=0、1.43.3→1.43.4 端到端升级并确认升级说明通道首次可见；静态门禁服务器 **198/198**。

2026-09-24 本轮（1.43.3）为安装体验与面板清单收口：安装器语言默认值与运行时 auto 规则对齐（`LANG` 未设置或 `C.UTF-8` 不再装出英文界面），交互式安装完成后直接 `exec` 主菜单（管道式安装仍只打印用法），新增 `MSG_INST_0034` 并同步写入 install.sh 内置表以覆盖"新安装脚本 + 旧发布包"的窗口；新增 `fb` / `FB` 快捷命令（与 `fusionbox` 同为指向 `fusion.sh` 的软链接，创建在 `fusion_deploy` 提交之后，安装与更新两条路径都补齐，外部同名命令不覆盖，卸载对称删除）；面板清单换血——加 1Panel（官方 v2 quick_start）、删 Aapanel（四个语言包键原位改写，键数与菜单编号不变）、宝塔安装携带安装码（该码已随公开仓库发布，是否改法待维护者定）；升级说明通道 `docs/release-notes.md` 铺好（PR #38，CI 强制"顶部小节版本 == version.txt"）——发布后端到端实测纠正了一处错误说法：升级提示由正在运行的旧版 fusion.sh 打印，故本版更新看到的仍是旧格式，新通道自下一版起生效；同时修掉 `self_update` 加载机器上旧 deploy.sh 的问题（真机实测 `fb`/`FB` 在升到本版时未被创建），改为校验后加载刚下载的那份；修正 `MSG_NET_0152` 对 TcpQuality 名不符实的描述，并核实 NodeQuality / TcpQuality 本已在评测矩阵内。验证口径：真机（Ubuntu 22.04 / Docker 29.8.1 / nginx 1.18.0）隔离 base 跑真实 `fusion_deploy` 覆盖三种情形并实跑 `fb version`；四个外部 URL 实测可达；CI 静态闸门全绿；发布后在服务器补跑 193 项快闸门（**193/193**）与完整回归（RC=0），并当场抓到、修正 3 个陈旧检查（详见 CHANGELOG 的 v1.43.3 段）。

2026-09-23 本轮（1.43.2）为安全加固与缺陷修复：逐条复核外部扫描结果后，遥测 Worker 请求体改为带上限的流式读取（分块/HTTP2 原先先整体缓冲再判 4096 上限）、写端点不再向浏览器来源开放跨域（通配 CORS 收窄到两个公开只读端点）、`version` 数值段限长；监控栈模板取消内置 Grafana 口令（缺失即启动前失败）并把面板与 Prometheus 绑定收敛到 127.0.0.1；`web` 模块生成的站点/反代/ACME TLS 配置补齐三类安全响应头（HSTS 与 CSP 有意留白并写明理由）；"首个访问者即管理员"的 6 个一键部署（Halo/KodExplorer/LinkStack/Uptime Kuma/Vaultwarden/Memos）默认只绑本机，Vaultwarden 默认关闭公开注册；新增 `scripts/deploy_exposure_audit.py` 端口与凭据棘轮（交付编排内定位到 25 处裸端口并全部显式表态，已接入两条流水线）；修复苹果 CMS 回落编排无条件覆盖导致 `maccms` 镜像从未生效的缺陷；修复 README / README.en 发布槽位未闭合的 HTML 注释（该缺陷会让"命令参考"之后的正文在渲染时整段消失），并给双语闸门加注释闭合断言。回归口径：遥测 Worker 套件 **8/8** + `tsc --noEmit` 干净，静态闸门本地全绿（i18n 3248 键逐键对等、README 双语同步、主页数字派生、端口与凭据棘轮、语法与 Python 产物）。**本轮未重跑真机验收**：端口绑定与 nginx 配置变更需在验证服务器确认；环境限制未变（真实 OCI 实例、TG bot token、真机关机分支）。

2026-09-23 本轮（1.43.1）补两处文案与工具链缺口：`MARKET_APPS` 最后一条硬编码条目（Warp）改走语言包，语言包 **3247 → 3248 键**（中英逐键对等）；`scripts/i18n_audit.py` 新增**数据数组抽取棘轮**（5 个约定全量键式的表出现任何字面量条目即失败，与语种无关）+ 中文兜底规则，堵住 `--coverage` 只看文案出口、看不见数组条目的盲区。另新增 `README.en.md` 全文英译与 `scripts/docs_readme_gate.py`（中英结构同步闸门）、`scripts/site_facts.py`（主页数字派生校验），三者均已接入 GitHub 与 CNB 两条流水线。**本轮只动文案与工具链，未重跑真机验收**，真机口径沿用下方 1.43.0 的结果。

2026-09-22 本轮（1.43.0）完成 **模块层双语收口**：9 个模块（system/web/panels/cluster/network/market/workspace/proxy/warp）共 2957 处文案改为键式取值，语言包扩到 3247 键（中英逐键对等）；抽取器新增四类出口（交互/日志函数参数、变量赋值、菜单与数据表、值表达式整体透传），全仓未抽取数归零并被闸门强制。回归与验收：闸门 193/193（root 与非 root）+ 完整套件 bash 229 项 + Python 764 项（34 模块）零失败；真机逐字节对照 v1.42.0 中文输出一致、英文模式零中文。环境限制未变：真实 OCI 实例、TG bot token、真机关机分支。

2026-09-21 本轮（1.40.0，roadmap 批次 4）按判定收尾：`vocechat` 入内置目录并真机验收（`market_app_expansion.sh`：安装/HTTP/卸载保留卷/reuse-data 重装）；实测 Webtop（s6）与 `cap_drop ALL` 不兼容并如实记录；harness 管理器设计稿（docs/harness-design.md，L1–L4 分层验收）；`netopt_sysctl.sh` 真实改值 + 快照恢复（11 键零漂移）收口 G18/G67 的真实执行缺口；一键 DD 与 Oracle 三件套的判定收口（设计决策）。回归与验收：闸门 177/177（root 与非 root）+ 完整套件 bash 229 项 + Python 741 项（33 模块）零失败，真机脚本全部可一键重放。环境限制未变：真实 OCI 实例、TG/CF 真实凭据、模型 API 凭据。


2026-09-21 本轮（1.39.0，roadmap 批次 3）完成 **ACME 两条真机验证路线**：`web ssl issue/renew` 新增 `--server`/`WEB_ACME_SERVER` 覆盖与 LE 目录隔离（自定义目录时 certbot config/work/logs 整体切换，不碰生产 /etc/letsencrypt；保留 TLD 守卫仅对生产路径生效）；`acme_pebble.sh` 24/24（本地 Pebble：真实 certbot 协议链路、SAN/私钥/nginx 装配、真实续期指纹变化、不可达目录回滚）；`acme_staging.sh` 16/16（`<公网IP>.sslip.io` + Let's Encrypt staging：真实 DNS、真实 HTTP-01、真实 CA 签发与受管 TLS 启用、DNS 失败回滚）。G35/G36/G59 据此推进到真机验证。回归：闸门 174/174（root 与非 root），完整套件零失败。环境限制未变：真实 OCI 实例、TG/CF 真实凭据、生产 LE 目录（非 staging）签发。


2026-09-21 本轮（1.38.0，roadmap 批次 2）建立 **Docker 两主机夹具**并跑通跨主机迁移：容器扮演第二台主机（cluster_session 对远端无物理机依赖），`tests/acceptance/two_host.sh` 29/29 覆盖 cluster add/trust/node-exec/exec、docker-v1 归档 push/pull 往返、`panels docker-migration remote` 编排全流程（目标机 preflight → 传输 → restore → 健康校验 → 失败自动回滚）与中断场景（掐断 SSH 后目标机 rollback 清零）。`container_lifecycle.sh` 17/17 覆盖真实 HTTP 部署、停止/启动、compose 备份与数据全损恢复。真机修复 4 个既有缺陷：迁移契约拒绝引擎默认 MaskedPaths/ReadonlyPaths（任何真实容器都无法导出）、`docker ps -aq` 截断 ID 使拓扑校验恒假、跨镜像存储后端镜像 ID 不可移植（containerd manifest digest vs 经典 config digest，load 不保留 RepoDigests）、架构命名不一致（x86_64 vs amd64）；并新增 `cluster node-exec --identity`、journal 记录失败原因、编排单点 JSON 摘要。回归：闸门 168/168（root 与非 root），完整套件 bash 229 项 + Python 741 项（33 模块）零失败。环境限制未变：真实 OCI 实例、TG/CF 真实凭据仍未验证。


2026-09-21 本轮（1.37.1，roadmap 批次 1 的 A2）把 OpenSSH 候选从「能验证不能切换」补成**带自动恢复的切换事务**：新增 `switch`/`rollback`，门禁要求已验证源码记录 + 独立登录记录 + 候选对现有生产配置通过 `sshd -t` + 生产当前在应答；比对生产与候选对同一配置的 12 项有效策略，有差异**默认拒绝**（`--accept-config-drift` 才放行）；同目录临时文件 + `fsync` + `rename` 原子替换并备份原二进制；用 `reload` 让 sshd 重 exec（不影响现有连接）；**独立看门狗**在宽限期内发现端口不应答就自动放回旧二进制（`auto-rolled-back`）；`--dry-run` 跑完门禁但不动任何文件。真机验证时修掉两个只有真实产物才会暴露的问题：**OpenSSH 10.x 的 `sshd -T` 保留键名大小写**（既有 `_candidate_test` 的小写比对在真实 10.5 构建上必然失败，该路径此前从未跑过真实产物），以及 **reload 后立刻探测的竞态**（re-exec 窗口内旧进程已释放监听、新进程未绑定，单次探测误判失败并触发一次不必要的回滚，改为轮询）。真机验收 `tests/acceptance/openssh_switch.sh` **32/32**（真实签名获取与 GPG 验签、真实构建、独立端口回连、dry-run 不变更、漂移拒绝、切换后客户端看到的远端版本即候选版本、看门狗复核、手动回滚、三类拒绝路径），并断言宿主 `/usr/sbin/sshd` 与配置哈希全程未变。**边界**：切换事务在容器里验证——宿主机是唯一访问路径，在生产 sshd 上执行切换需以带外通道为前提，这一判定未变。

2026-09-21 本轮（1.37.0，roadmap 批次 1 的 A1）补齐**多容器应用的完整生命周期**：过去多容器「不缺框架、但没人用、也不能维护」——声明式目录与 Compose 生成本就存在，缺的是服务字段白名单、目录里没有任何多服务应用、`update`/`reinstall` 对声明式应用直接拒绝。现在扩展了 `depends_on`/`shm_size`/`sysctls`/`tmpfs`/`read_only`/`entrypoint` 六项能力（每项独立约束，不做透传），实现事务化 `update`（按服务换镜像、拉齐镜像→写恢复 journal→`--wait`→健康门禁，失败恢复上一快照与镜像，两级都失败才进 `recovery-required` 并拒绝后续变更）与 `reinstall --reuse-data`，并把 `resources()` 的反向校验扩展到每一项新能力。真机（Ubuntu 24.04.5 / Docker 29.8.1）跑通新增验收脚本 `tests/acceptance/market_multicontainer.sh` **34/34**。两处只有真机能发现的问题被修掉：目录里的 `bridge` 曾被写成字面量导致服务名无法互相解析（多容器连不上自己的库），以及 `entrypoint ["/bin/sh","-c"]` + 多元素 `command` 被拼成一个 argv 导致容器静默退出（现在在校验阶段就拒绝）。`sysctls` 白名单按实测确定，并据此如实登记一条能力边界：基于 Elasticsearch 的应用（RAGFlow 等）在无 `--privileged` 的受管模型下无法承载。

2026-09-21 本轮（1.36.6）修一个**自造的 CI flake**：`help <模块>` 与 `<模块> help` 的一致性断言此前直接比对原始输出，而帮助末尾的「本机状态」是对宿主机的实时探测（`docker info` 带 3 秒超时）。同一台机器的两次调用里，探测可能一次超时、一次成功，于是断言**与真实行为无关地**失败——v1.36.5 的 tag 触发的 CI 通过、同一提交的 main 触发的 CI 失败，就是这个原因。修法分两层：探测本身改用更轻的 `docker version --format`（不枚举容器/镜像），并把超时文案从「守护进程未运行」改为不替宿主下结论的「守护进程未响应」；断言改为**先归一化状态行再比对**，同时单独断言状态行非空，并新增一个夹具（让 docker 首次调用故意超时）把「探测结果变动时两种写法仍须一致」固定成回归。一个 flaky 闸门比没有闸门更糟——它会训练人忽略红灯。

2026-09-21 本轮（1.36.5）只做文档工作，不新增能力：新增 [docs/roadmap.md](roadmap.md)——把全部未完成项按「未实现 / 环境受限 / 明确不做 / 有边界」四类拆开，每项给出代码现状、缺口、可执行步骤与可判定的验收口径，并纠正一处长期误判：**5 个「受环境限制」项的条件其实现在就能造出来**（验证服务器 Docker 一直可用、两主机可用容器扮演、真实 ACME 可走 Pebble 或 staging + 含 IP 的公共域名），不需要新增机器或凭据。同时修正下表 4 行的过期陈述（G12/G17/G61/G62）：复核发现 `system login-alert` 的 SSH 登录通知早已实现、旧归档读取早已实现、`home` 早已是可选 scope、`attach` 早已支持，而文档仍写着「未实现/后续」。这类文档低估自身能力与高估同样有害，一并按代码事实改写。

2026-09-20 本轮（1.36.4）只做发布线统一，不新增能力：GitHub 与 CNB 两个仓库在 v1.33.0（`28fe054`）之后各自演进、版本号互相冲突（GitHub 到 1.34.0、CNB 到 1.36.2），同一功能存在两套实现与两套验证资产。现在两个仓库指向**同一个提交、同一个版本号 `v1.36.4`**。配套变更：测试策略统一为 `tests/` 全部随仓库发布并接入 CI（发布包仍经 `export-ignore` 不含测试）；GitHub 侧 CI 统一为 `syntax`（语法/产物/版本一致性 + `run_checks.sh` 快速闸门）→ `tests`（完整套件，root 下运行）→ `release`（仅打标签且需前两层通过），CNB 侧 `.cnb.yml` 继续执行同一份 `run_checks.sh`。本轮同时把 1.36.3 的一致性修复带入两个仓库。验证服务器（Ubuntu 24.04）：`run_checks.sh` 153/153（root 与非 root 均通过）、完整套件 bash 217 项 + Python 697 项全过、真机 CLI 验收通过。仍未变的环境限制：真实容器生命周期、真实 ACME 与多机集群无法在本环境端到端验证。

2026-09-20 本轮（1.36.3）只做一致性修复，不新增能力：`fusionbox help <模块>` 从「打印一句提示但忽略参数」改为真正分发到 `<模块>_help()`，与 `fusionbox <模块> help` 逐字节一致且都是只读帮助（无需 root，`panels docker help` 同）；9 个模块与 `panels docker` 的未知子命令统一报错（退出码 2）不再静默进交互菜单；`configs/config.yaml` 只保留有读取点的键，兑现 `general.color`/`system.monitor_interval`/`system.backup_dir`/`network.speedtest_server`，移除 `general.auto_update`、`proxy.*`、`web.php_version`、`docker.auto_clean`、`panels.*_port` 等装饰性键；G07 时区预设 4 → 29 城市并新增 `_system_tz_apply` 白名单校验；G18 修正文档与代码不一致。回归检查从 94 项扩到 153 项（新增帮助分发、未知子命令、配置键闭环、时区预设与版本一致性）。验证服务器（Ubuntu 24.04）另跑完整套件：bash 217 项 + Python 697 项全过、零失败，真机 CLI 验收 95 项全过。仍未变的环境限制：真实容器生命周期、真实 ACME 与多机集群无法在本环境端到端验证。

2026-09-20 本轮（1.36.0）收尾 1.34.0 建议清单：把 `archive.py` 中全部用户可触达报错中文化并给出下一步（未知范围、备份重名、恢复冲突、范围缺失、快照期间变化、校验失败），顶层前缀统一为「备份操作失败:」，严格模式失败信息同步中文化；回归检查 83 → 90 项。同时完成清单第 9 项：Tag `v1.36.0` 与 `version.txt`、`src/init.sh` 三处一致，CNB `tag_push` 据此校验并产出可同步发布资产。另修正 CNB 流水线：`syntax` 阶段依赖默认镜像无 python3 必失败（改显式指定 `python:3.11` 镜像 + `PYTHONDONTWRITEBYTECODE=1`）；`tag_push` 的 `validate-version` 阶段因默认 shell 为 `sh`（dash）却使用 bash 专属语法必失败（改写为 POSIX `sh` 兼容）；`upload-release-attachments` 因附件插件按 Tag 查 Release 而仓库无 Release 报 404（改为先用 `git:release` 建 Release 再上传附件）。仍未变的环境限制：真实容器生命周期、真实 ACME 与多机集群无法在本环境端到端验证；清单第 10 项受管模板扩容仍按「少而可验证」边界，未在无真机容器环境下新增未验证模板。

2026-09-20 本轮（1.35.0）在 1.34.0 首次使用体验修复之上，补齐上轮建议里主动延后的三项：`fusionbox update` 更新后展示本次版本变更摘要（读取归档内 CHANGELOG，缺失时明确提示）；长任务阶段进度（LNMP 按 `[n/4]` 逐阶段，受管安装前说明阶段流程）；编号工作区 SSH 常驻重连（`ws w3` 不存在自动创建、`ensure`/`ssh` 子命令）。回归检查 59 → 71 项，实测 tmux 3.3a 下槽位自愈创建/注入/回显/重建通过。仍未变的环境限制：真实容器生命周期、真实 ACME 与多机集群无法在本环境端到端验证。

2026-09-20 本轮追加：长任务阶段反馈扩展到 Docker 安装与代理核心安装（原先仅 LNMP）；新增 CNB 侧流水线 `.cnb.yml`（main/PR 语法+回归检查，tag_push 校验版本一致性并打包发布附件），使本仓库托管在 CNB 时有真实 CI 与可同步产物；回归检查 71 → 83 项（新增 Docker/代理阶段接入与 8 个 i18n 键中英同步）。GitHub 侧发布资产仍需人工从 CNB 打包产物同步（本环境无 GitHub 写权限），已在 CHANGELOG 记录。

2026-09-20 本批验证：Linux 42 基础 + 632 行为测试通过、零跳过；独立 sshd 11/11 实际验收，生产 5522 配置未切换。新增只读 SSH 预检、保守 OCI 识别及状态查询，修复集群 ASKPASS/进程组/主机密钥追加问题。Cloudflare Worker/D1 在线，GitHub Secrets 与真实自动部署已验证；首页累计装机采用 opt-in 安装标识去重，不计下载量。

尚未完成：OpenSSH 源码候选升级/回连/切换/回滚，DD 重装，Oracle lookbusy 安装与生命周期、oci-helper、root/IPv6 专项，真实两主机迁移、真实 ACME 和 Telegram 凭据验收，以及计划中的应用/AI Agent 扩容。只读预检和“拒绝执行”的入口不算这些能力完成。后文版本记录与旧统计属于历史范围，以逐项状态及本段为当前边界。

## v1.24.0 受管市场大扩容：五款新模板（历史）

G51/G53/G54 扩容：受管目录新增 lobe-chat（G51）、open-webui（G51）、n8n（G51）、openlist（G53）、navidrome（G54）。框架扩展：`mounts` 多具名卷列表、`environment` 映射、每应用 `health_retries` 并使 `compose up --wait-timeout` 随之缩放（修复 45 秒硬编码导致慢启动应用必然失败）、document() 的 command 变为可选（root+全 cap 丢弃运行 openlist）。真机验证 27/27：五款应用完整生命周期（安装/健康/HTTP 服务实测/守卫/卸载清理），测试产物已清理。真实部署驱动修复：lobe-chat 512M OOM 调至 1.5G、openlist 新卷权限改 root 运行、openlist/open-webui 慢启动健康窗口。最终 Linux 验证目标：42 基础 + 584 行为。剩余：G51/G53-55 其余应用按需扩容、G32-34（OCI 环境）、G52 socket 依赖面板、G13 shutdown（不可真机验证）。

## v1.23.0 自动更新开关与 new-api 受管模板（历史）

G66/G51 限定范围完成：`update --cron on|off|status`（受管 cron.d 条目复用既有带校验回滚的 self_update，需已安装部署，0600）；受管目录新增 `new-api`（LLM API 网关，digest 实拉验证，SQLite 具名卷，/api/status 真实健康检查，首启无认证警告写入描述）。真机验证 15 项全过：cron 全往返、真实部署/健康/HTTP 200/守卫/清理。最终 Linux 验证目标：42 基础 + 576 行为。**至此 69 项差距中：受管范围完成 55 项、部分覆盖 6 项、明确不做 8 项；未实现仅剩 G32-34（需真实 OCI 环境）、G51 其余 AI 应用（逐项评估）、G52 中需 Docker socket 的面板（与受管安全模型冲突）、G13 shutdown 分支（不能真机关机，mock 已覆盖）——均为环境/安全边界所限，列入后续观察。**

## v1.22.0 rsync 任务、文件管理器与小工具（历史）

G16/G14/G22 限定范围完成：`system rsync`（0600 持久化清单、端点严格校验、镜像模式确认、受管 cron.d 原子改写、rm 不删数据）；`system file`（ls/cat/mkdir/cp/mv/chmod/tar/untar/send，del 一律进回收站、拒绝删 /）；`system genpass`、`system gai`（前后自动备份）、`system locale`。真机验证 32 项全过：真实 rsync 同步、cron 写入/移除、文件管理器全操作（含回收站与拒绝删 /）、genpass、gai 往返。最终 Linux 验证目标：42 基础 + 576 行为（新增 59）。剩余：G66 自动更新、G51 NewAPI、G32-34（需 OCI 环境）、G52 其余（socket 依赖）。

## v1.21.0 Web 调优档位与 brotli/WP-Redis（历史）

G45/G46/G47/G48 限定范围完成：`web tune`（standard/high 档位事务化修改 nginx/PHP-FPM/MySQL，manifest 备份 + nginx -t/php-fpm -t 校验回滚 + restore；MySQL 仅写配置不自动重启数据库）、`web brotli`（Ubuntu brotli 模块包 + 自有 conf，nginx -t 回滚；zstd 无稳定包不提供）、`web wp-redis`（wp-config 锚点注入，幂等，php -l 校验回滚，Redis Object Cache 插件需用户自装）。真机验证 24 项全过：真实档位修改/备份/恢复、真实 brotli 模块 + Content-Encoding: br 响应实测、真实 redis + wp-config 注入。最终 Linux 验证目标：42 基础 + 517 行为（新增 61）。剩余：G16 rsync 任务、G14 文件管理器、G22 小工具、G66 自动更新、G51 NewAPI。

## v1.20.0 受管市场模板扩容（历史）

G51/G52 限定范围部分完成：受管目录新增 `uptime-kuma`（监控面板，1.5GiB 预检，镜像自带 node healthcheck——实测镜像无 wget 后纠正）与 `ddns-go`（DDNS 更新器，512MiB 预检）。两者均为单具名卷、localhost 发布、digest 固定镜像（实拉验证）、domain 映射明确拒绝。真机验证：两类应用各一轮完整生命周期（安装/健康/状态/HTTP 服务重定向语义/重复与端口占用拒绝/卸载保留卷）共 13 项，测试产物（卷/登记）已清理。最终 Linux 验证目标：42 基础 + 456 行为。剩余：G51-G56 其余应用逐项扩容、Oracle 生态（G32-34）、rsync 任务/文件管理器（G16/G14）、工作区 SSH 常驻模式。

## v1.19.0 运维小工具合集（历史）

G68/G21/G15/G62/G19 限定范围完成：`_psabi_from_flags`（v1-v4 依据 CPU flags）并入 system info；`system sshkey` 选项 7 从 GitHub/https URL 拉取公钥（逐条 ssh-keygen 校验+确认，拒绝时不改动）；`cluster sshout`（add/list/rm/connect，0600 清单、严格校验）；`workspace work`（tmux work1-10 编号会话、首条命令与 send-keys 注入、重复/越界拒绝）；`market clamav <路径>`（按需安装、摘要+0600 日志、威胁 rc=1）。真机验证 25 项全过：真实 CPU v4 识别、GitHub 真实拉取（拒绝时零改动）、sshout 文件往返、tmux 会话注入执行并清理、clamav 拒绝路径；完整扫描 mock 覆盖。最终 Linux 验证目标：42 基础 + 455 行为（新增 85）。剩余：市场受管模板扩容（G51-G56 逐项）、Oracle 生态（G32-34，需真实 OCI 环境）、rsync 任务/文件管理器（G16/G14）、工作区 SSH 常驻模式剩余细节。

## v1.18.0 站点运维闭环（历史）

G39/G41/G42/G49/G50 限定范围完成：`web clone`（server 块解析复用、同级目录复制、域名+路径替换、nginx -t 回滚、可选 WP 数据库克隆）、`web cache`（FPM 重启、fastcgi_cache 目录清理、CF purge 凭据可选）、`web goaccess`（私有目录报表）、`web upgrade`（按包管理器组件升级，无降级声明）、`web uninstall-lnmp`（YES 门禁、配置备份失败即中止、keep/wipe 数据）。真机验证 25 项全过：真实 nginx 夹具上完成清单/克隆/对外服务/缓存/报表/升级/门禁与完整卸载（备份 tar + purge + wipe 逐项核验），验证后恢复原状。最终 Linux 验证目标：42 基础 + 370 行为（新增 37）。剩余：市场模板扩容（G51/G52）与杂项（G62/G68/G32-34/G15/G16/G21/G19/G14）。

## v1.17.0 Docker 一键卸载与容器端口封禁（历史）

G27/G30 限定范围完成：`panels docker port-block add/del/list`（DOCKER-USER 顶部插入、原始目标=容器 IP+端口、comment 标记只管自有规则、插入失败回滚、iptables-save 解析删除时剥离引号保证 -D 匹配）；`panels docker uninstall`（只读统计→YES 门禁→可选数据目录保留→全量清理→按包管理器 purge→命令消失校验）。真机验证 20/20：临时 netns+veth 真实转发流量验证 DROP 生效与恢复；卸载仅拒绝路径，完整流由 mock 覆盖（服务器保留 Docker 供后续夹具）。最终 Linux 验证目标：42 基础 + 333 行为（新增 36）。剩余优先范围：P1 已全部完成；P2 站点闭环（G39/G41/G42/G49/G50）、市场模板扩容（G51/G52）、杂项（G62/G68/G32-34/G15 等）。

## v1.16.0 环境变量与网卡管理（历史）

G09/G10 限定范围完成：`system env`（list/show/check/edit）仅允许清单内 rc 文件，编辑前私有备份、保存后 bash -n 校验并支持一键恢复；`network nic`（list/info/up/down）严格设备名校验、ethtool 详情、默认路由网卡停用需显式风险确认。真机验证 env 全链路（备份/no-op 编辑循环/允许清单拒绝）与 nic 只读、拒绝路径共 17 项通过；nic up/down 未在真实服务器执行（不改网络状态边界），由 mock 覆盖。最终 Linux 验证目标：42 基础 + 297 行为（新增 50）。剩余优先范围：Docker 完整卸载与容器原始目标防火墙规则（G27/G30）。

## v1.15.0 Fail2Ban 管理面板（历史）

G11 限定范围完成：`system fail2ban`（status/banned/unban/log/params/uninstall + 菜单）。unban 以 ipaddress 严格校验 IPv4/IPv6 后调用 fail2ban-client；幂等语义（未封禁 IP 返回同样成功）。log 尾部 N 行上限 500，/var/log/fail2ban.log 优先、journalctl 回退。卸载仅移除受管 marker jail 文件（未知文件拒绝），systemctl disable --now 后按包管理器 purge 并校验二进制消失；jail.local 等自有配置不触碰。params 复用 v1.12.1 受管事务。真机验证：status/banned/TEST-NET ban→unban→banned 清单循环/日志边界共 14 项通过；卸载与 params 仅 mock（服务器真实 fail2ban 正在防护 SSH，不实际停用）。最终 Linux 验证目标：42 基础 + 247 行为（新增 16）。剩余优先范围：环境变量/网卡管理（G09/G10）；Docker 卸载与容器级防火墙（G27/G30）。

## v1.14.0 用户管理与 SSH 加固工作流（历史）

新增 G03/G04/G05 限定范围：用户创建/删除（拒绝 root 与 uid<1000，userdel -r 前置归属审查）、chpasswd 改密（stdin 传入，拒绝冒号/换行，不落 argv/日志）、受管 sudoers.d 授权/回收（marker 归属校验、staged visudo -c 验证、0440 root:root、目标校验失败回滚、不触碰 sudoers 主文件与他人文件）、`ssh PermitRootLogin yes|prohibit-password|no` 事务化切换（沿用 sshd -t/-T 生效值校验、重载回滚、socket activation 拒绝）。`system hardening` 向导：建用户→装公钥（粘贴或本机生成，authorized_keys 0600/.ssh 0700 归属校验）→sudo→验证密钥登录→收紧 root；验证未通过（回环实测失败或无法验证且未人工确认）绝不修改 root 策略。sshkey 菜单新增 root 密码登录开/关。

真机隔离验证：专用测试用户全流程（创建/密码/sudo 授权回收/公钥安装/删除清理）；密钥登录经生产 sshd 以测试用户实测（零配置改动，sshd_config 校验和登录前后一致）；PermitRootLogin 生效值仅在暂存配置副本以 sshd -t/-T 验证，生产 sshd 未重载；root 密码未改动，sudoers 主文件未改动。userdel 对残留登录会话（systemd user slice）可能暂时失败，已给出可操作错误信息。sudoers 主文件全局语义、PAM 限策、SELinux 环境未验证。

最终归档 Linux 验证目标：42 基础 + 231 行为（新增 22），SSH 21、Compose 13、Docker 诊断 15、Nginx 市场 20、ntfy 17、TLS 34。剩余优先范围调整：环境变量/网卡管理、Fail2Ban 完整面板（G09/G10/G11）；Docker 卸载与容器级防火墙（G27/G30）。

## v1.13.0 受管 ntfy 小范围扩容（历史）

新增 ntfy v2.28.0 官方 digest 固定镜像，复用数据驱动 Compose 生命周期；非 root、无特权/socket、localhost 默认、资源限额与每应用磁盘预检。SQLite 消息缓存 24h，非认证本机通知用途；不支持公开入口/域名/TLS，候选镜像改变拒绝升级，避免未经验证的数据库迁移回滚。实际 HTTP JSON 健康检查，卸载保留卷、同镜像重装；离线停容器备份/恢复与持久化通过专用夹具。详情与命令见 README。

最终归档 Linux 验证目标：42 基础 + 209 行为（新增 7），SSH 21、Compose 13、Docker 诊断 15、Nginx 市场 20、ntfy 17、TLS 34。新增真实 API 发布/读取、SQLite 停写快照/恢复、重装/重启持久化、拒绝迁移、失败清理/重试；不改生产服务。外部 ACME/CF/TG 凭据验证仍缺。

当前优先剩余范围（不重开 v1.12.1 六项已修复问题）：
1. P1 环境变量/网卡管理（G09/G10）、用户 CRUD/改密/加固向导（v1.14.0）、Fail2Ban 面板（v1.15.0）均已完成；剩余 P1 为 Docker 完整卸载与容器级防火墙（G27/G30）。
2. P1 全量 Docker 卸载与容器原始目标防火墙规则；归档传输已有，目标机应用重建/迁移与数据库版本升级仍缺。
3. P2 站点克隆/数据库域名替换、CF 缓存清理、GoAccess、运行时热升级/卸载；已有入口/局部校验不等于端到端完成。
4. P2 现代应用各分类仍大部分缺失；ntfy 仅一个轻量运维通知模板，不声称完成 G51–G56。游戏定时备份/兼容矩阵、后台编号工作区/注入、自动更新仍待。
5. 仅模拟/条件依赖：TG/CF 真账户、ACME 公共域名签发、上游代理安装器完整生命周期、真实集群批量操作及发行版矩阵。安全测试通过不等于这些外部集成完成。

## v1.12.1 审计安全修复（历史）

本批完成六项限定修复：SSH plain key 验证与物理行删除、sshd -t/-T/重载回滚；明确确认归属的 /swapfile 定向删除与 fstab 备份/原子写入；Fail2Ban 自有 jail.d 参数配置与验证/回滚；旧 Docker 导出暂存/发布/失败传播；禁用错误 DNAT 端口开关；Nginx/PHP-FPM 优化失败恢复。

SSH Match/socket activation 拒绝自动修改，Include 生效值冲突拒绝，PasswordAuthentication 不等于禁用其他认证。Fail2Ban 保留启用状态/端口/后端，后续配置可能覆盖参数。Swap 不自动恢复激活。备份保留，外部写入须暂停，中断/双重失败仍需人工恢复。端口按容器+宿主原始目标规则、完整 Docker 卸载、全量迁移与其他 G 项均不在完成范围。

最终 Linux 归档验证目标：42 基础 + 202 行为（新增 25），SSH 21、Compose 13、Docker 诊断 15、市场 20、TLS 34。新增真实 sshd/Fail2Ban 临时配置验证，无生产 daemon reload；其他危险操作仅 mock。ACME/CF/TG 凭据依赖保持待验证。

## v1.12.0 历史记录


v1.12.0 完成 G26 容器只读详情与 G31 全局总览限定范围：Bash/Docker 模板，summary/summary --all/detail 与菜单集成；全状态计数、引擎镜像数、网络/卷、Docker 磁盘用量。详情显示镜像 ID、健康、端口/挂载/网络、重启策略、持久化资源限制与运行 stats；环境值/命令/标签/健康输出全部省略。失败非零且不伪装零，菜单原计数失败修复。快照非原子，配置上限与运行占用区分，CPU=0 语义明确；不管理资源，不证明所有 Docker 功能完成。

最终归档验证目标：42 基础 + 177 行为（新增 12），SSH 21、Compose 13、复用 Compose 专用资源的诊断 15、市场 20、TLS 34。仅测试自有夹具；不公开生产清单。外部 ACME/CF/TG 及其余待办保持未完成。

## v1.11.1 历史记录

v1.11.1 完成限定归档文件传输：cluster archive push/pull/status，复用节点校验；显式密钥与严格 known_hosts，不保存密码，不加载用户 SSH config。专用私有归属目录、路径逐段 no-follow、SHA-256 校验临时文件后 no-clobber 原子发布，同哈希可重试，冲突拒绝、源始终保留。pull 校验现有 config/system/web manifest/scope/压缩完整性，不解压；摘要完整性不是作者真实性。Compose 专用归档传输、应用重建、全量 /home、调度和旧 cron 迁移仍待后续。

最终归档验证目标：42 基础 + 165 行为、SSH 21、Compose 13、市场 20、TLS 34。SSH 为单服务器 loopback 独立临时 sshd、临时密钥/authorized_keys，生产 SSH 配置/服务不变；不是两主机灾难恢复。Docker SSH 镜像未预装，采用已安装 sshd 的独立配置方案；CI 同样使用 runner 已安装 OpenSSH，不新增下载依赖。外部 ACME/CF/TG 仍待验证。

## v1.10.0 历史记录

v1.10.0 G64 完成限定范围的节点清单导入/导出：版本化非执行 JSON，仅 id/user/host/port，无凭据；默认 dry-run，确认合并，同名全部拒绝。严格主机/IP/用户/端口校验，支持裸 IPv6；共享 flock、私有原子写入、导出不覆盖、拒绝链接。旧 nodes.conf 保持存储格式，合法旧行直接读，不自动改写；非法/重复/隐式用户旧行需人工修复。执行消费校验快照，不执行导入内容；添加不再自动 SSH 探测。配置/密钥/known_hosts 迁移及真实集群任务不在范围。

Linux 最终归档验证目标：42 基础 + 150 行为（新增 14），Compose 13/市场 20/TLS 34。新增覆盖字段往返、畸形/重复/冲突、注入不执行、权限/链接、失败保持旧配置、共享锁与 IPv6 SCP 参数；无生产集群或 SSH 配置变更。

## v1.9.0 历史记录

v1.9.0 新增受管 `tls-refresh --confirm`，锁内重验当前自备文件、Nginx 校验/重载并等待本机 SNI 证书指纹匹配；status 显示剩余完整天数与文件/实际入口差异。保持不复制私钥的承诺，没有密钥快照；外部已覆盖文件无法回滚。重载/入口验证失败报告 runtime unknown，保留私有 refresh journal，阻止其他变更；修复文件后显式重试成功才清除。未知 journal 拒绝接管。外部写入者须暂停，无 ACME/Certbot hook/自动续期。

本批最终归档验证目标：Linux 42 基础 + 136 行为、Compose 13、市场 20、域名/TLS 34；新增轮换、重载失败旧入口/显式恢复、无效刷新拒绝、读取失败、天数边界、连续失败与状态差异检查。自签名夹具仍以 curl --cacert 验证，不使用 -k。公共 CA、真实 ACME、完整链认证与其余待办仍未完成。

## v1.8.1 历史记录

v1.8.1 自备 PEM HTTPS：显式 cert/key 路径、OpenSSL 解析/精确 SAN/有效期/公钥匹配，私钥归属与 0600/0400、拒绝链接和不安全路径。不复制/删除私钥、不签发、不自动续期。默认 HTTP 重定向，可显式关闭；TLS enable/status/disable 沿用自有配置与事务回滚，双重失败保留 journal。更新/卸载 503/重装保留 TLS。状态校验本地文件不代表公共 CA 信任、链验证或公网可达性。

Linux 42 基础 + 128 行为（新增 4），零跳过；真实专用 Docker Nginx 域名/TLS 24 项检查，以 test.local 自签名证书与 curl --cacert 验证（无 -k），含错误主机名、过期、密钥不匹配、重载失败、持久化与停用。Compose 13/市场 20 继续验证。没有生产 Nginx/443 或外部 ACME 变更。证书外部写入须暂停，失效文件可能需人工恢复。最终发布以 exact archive 重跑为准。

## v1.7.0 历史记录

v1.7.0 补齐受管 Nginx HTTP-only 域名映射：独立自有 conf.d 文件、严格域名/固定上游与路径、已解析 Nginx 配置冲突检查、暂存语法验证、整体验证/重载与失败回滚。双重失败保留恢复 journal 并阻止后续变更，未知文件拒绝覆盖。更新保留映射；卸载暂停入口返回 503，重装沿用原端口恢复入口；有映射时禁止自动换端口。菜单/help/status 可发现。无证书申请、无 TLS 验证、无防火墙修改；本机上游仍可访问，不声称 domain_only 隔离。外部配置写入者需暂停，进程中断需人工恢复。Python 3 是明确依赖。

验证范围：Linux 42 基础 + 124 行为（新增 8）零跳过；专用 Docker Nginx 高端口夹具 12 项检查覆盖真实 Host 路由/拒绝、重载失败恢复、冲突、更新/卸载/重装持久化与删除。既有 Compose 13 与市场 20 夹具继续执行。生产宿主 Nginx、80/443、SSH/DNS/防火墙/sysctl 均不修改。发布以最终提交归档重跑结果为准。

## v1.6.1 历史记录

v1.6.1 仅补齐保留数据重装与自动端口探测：显式 `--confirm --reuse-data`，验证卸载状态/空容器命名空间、私有登记/配置、原镜像与自有卷；失败清理本次创建的自有容器，保留原登记/配置/数据，未知归属拒绝删除。自动端口从首选值最多探测 20 个 localhost 端口，不承诺预留；实际 Docker 竞争失败仍返回失败。新增菜单/help/status 引导。Linux 42 基础 + 116 行为（新 5），真实市场夹具包含内容保留重装、占用首选端口回退、真实绑定竞争失败清理及重试；Compose 13 断言继续验证。中断/清理失败仍需人工恢复，目录不扩容，公网/域名及数据库迁移不在本批。


v1.6.0 Q11/G57 市场生命周期基础：新增独立 `market managed`，只支持已做隔离真实验证的 Nginx 静态站点；复用 Compose JSON 注册表、全局 flock、原子私有写入。端口占用/磁盘预检、明确归属与类型检测、健康状态、固定目录镜像更新与失败回滚、卸载保留具名数据/配置/登记。默认 localhost、内存/CPU/PID/日志限额；失败安装保留恢复线索，不接管旧安装器。更新内容卷只读，无数据库迁移语义。卸载后重装/恢复保留卷仍需人工，不支持自动端口分配、公网/域名入口或任意目录扩容。强杀/断电可能需按登记与 previous 记录人工恢复。

本批验证：Linux 42 基础 + 111 行为测试（原 96 + 新 15），零跳过；真实市场夹具验证安装/HTTP 内容/Compose 备份、更新、失败健康回滚与卸载保留数据。真实 Compose 13 断言继续覆盖备份恢复和双重失败停机。发布以最终提交归档重跑结果为准。


v1.5.1 安全修复：恢复与回滚同时失败不再重启容器，项目保持停止，返回失败并报告安全归档与人工干预要求。备份失败和成功回滚仍恢复原运行状态；部分重启失败继续尝试剩余容器，报告失败数量/可能部分运行，绝不报告成功。安全路径在变更前打印。Linux 42 基础 + 96 行为测试全通过、零跳过；真实隔离 Compose 13 断言包括双重失败保持停止与安全副本保留，确认清理夹具容器/卷/网络。下面 v1.5.0 为历史记录，异常重启行为以此修复为准。

v1.5.0 新增受管 Compose 注册表与本机备份/恢复：项目归属显式确认，规范化 Compose 路径/项目身份，0700/0600 权限与全局 flock；只允许固定本机 Docker socket、已创建的本项目容器和 local named volumes。拒绝 bind/external/anonymous/共享卷、非 local driver、privileged/devices/secrets/configs/tmpfs、paused/restarting/auto-remove 容器及远端/alternate Docker endpoint。归档包含 compose、resolved config、容器元数据、卷数据和 SHA-256 manifest，不输出密钥或 Docker 错误正文。

备份和恢复要求显式停写确认，只停止本项目原本运行容器，完成/失败后尝试恢复原状态；恢复先完整校验再变更，先保留安全归档，失败尝试回滚并保留安全归档。真实 Compose 夹具两个容器混合原始状态、具名卷、成功和注入失败分支共 10 断言通过并清理。Linux 42 基础 + 95 行为测试全通过、零跳过。此项不覆盖数据库语义、bind/external 场景、远端迁移或任意 Compose 规范；真实 API 凭据能力继续待验证。


v1.4.4 完成本地配置任务归档登记/SHA-256、显式 keep-count 保留预览与单次启用删除（默认及 cron 无删除）、锁内校验恢复与菜单入口；旧/未知归档不认领，不按 glob 删除。所有登记归档须校验成功才允许清理，保留数至少 1；磁盘故障/中断留下的失效登记需人工审查。恢复新增 gzip 全流校验，损坏尾部在目标改动前阻断；保留目录回滚机制仍非断电原子性。移除站点旧通配符删除与不可达 cron 生成器，Docker export 明确仅文件系统，旧 Compose 不安全打包/恢复入口禁用。

本批 Linux 测试 42 基础 + 84 行为全部通过、零跳过（新增 6）。真实新建 Docker 专用卷：离线文件内容、权限、恢复副本 3 断言通过，夹具卷与临时数据清理。没有停止或修改任何已有容器/卷；不是完整 Compose 备份或两主机迁移证明。G28 仍缺受管项目登记、卷/运行元数据及确认停写/失败重启；生产数据库一致性、远端迁移、真实 ACME/CF/TG 保持待验证。

v1.4.3 新增本地 nginx/caddy 配置每日任务，明确稳定配置前提，无服务停止/远端传输/数据库快照。支持自有任务创建/列表/删除、flock、防半成品、私有归档/状态，以及不泄露命令内容的旧 cron 检测。7 项隔离回归覆盖权限、失败、并发、归属和旧任务保留。Python 3/cron 是明确依赖。旧远程全量任务不等价，不能自动迁移；远端传输、保留策略与生产一致性认证仍待后续。

v1.4.2 修复 TG 三条发送路径 token argv、失败后重试与冷却、CF 每区域状态/原始级别和配置原子替换。新增 4 项生成脚本测试，API/关机全部模拟；未验证真实账户。CF 卸载保留每区域恢复记录，不改变远端级别。旧远程定时备份不兼容安全清单，新建入口暂时拒绝，已有 cron 需人工检查，安全迁移尚待实现。

v1.4.1 本批 Linux 隔离验证：42 项基础检查、12 项安全、19 项安装器、24 项代理生命周期、12 项可靠性测试全部通过，无跳过。保留原生 Linux 软链接和权限验证。新增证书负天数与重载失败传播、调度暂存写入、DNS 标准库地址校验/暂存替换、集群 swap 前置失败阻断与批量失败状态、系统/站点手动备份清单范围检查和目录回滚。备份需要 Python 3，拒绝旧归档、链接和特殊文件；恢复替换清单中的整个目录并保留旧目录，不自动停服务，不提供数据库一致性或断电原子性。

v1.4.1 当时待处理（前三项现已在 v1.4.2 修复）：TG token argv、流量通知重试、CF 每区域状态、远程定时备份加固。上游安装器、真实 ACME/CF/TG 仍未验证；不是全部 69 项完成声明。下方 v1.4.0 与 Windows 记录为历史验证，不替代本批 Linux 结果。

这是一份候选清单，不是全功能通过声明。原报告声称 69 项，但按实际需求表提取为 69 行；分类数量与正文不完全一致。配套脚本的字节数不能当作行数；未搜索到 renew 不能推断系统没有 Certbot 定时器。

测试证据：42 项基础检查、12 项隔离行为测试（Linux 全通过），6 项真实 Docker/Compose 卷往返断言。服务器未修改 SSH、系统 DNS/sysctl 或既有防火墙，未执行关机；测试项目/卷/网络/备份已清理，Alpine 镜像缓存与 /tmp/fusionbox-v140-validation 测试代码、上传包保留供复核。详细日志保存在操作者仓库外，不含凭据。

状态中的“部分实现/已提供入口”仅说明代码范围；除上述断言外，没有对所有菜单和发行版进行功能认证。CF 未实测；TG 仅 mock；ACME 无域名条件。
本批 P0 安装器修复：独立脚本/进程替换无相邻 version.txt 时不再因 set -e 提前退出；安装与更新共用暂存复制、必需文件/版本/脚本语法校验、代码路径逐项切换和失败回滚。仅替换代码白名单，保留业务数据、既有配置和权限；成功更新保留旧代码恢复目录，回滚失败保留恢复目录与锁。拒绝托管代码路径软链接和命令目录；安装根目录软链接解析后在目标内操作。逐项切换不是全目录原子切换，SIGKILL/断电后需人工检查恢复目录与锁；自动更新/参数回灌仍未实现。

安装命令归属加固：已有命令仅接受可验证指向安装根目录 fusion.sh 的软链接，并原样保留；拒绝普通文件、目录和无关链接。新建用户配置显式设置 0600，事务使用 umask 077 与私有暂存目录；既有用户配置权限不改动。

本批代理生命周期修复：区分 FusionBox 原生核心与上游管理入口，通过链接归属判断而非执行未知命令；拒绝覆盖占用的命令/上游目录与服务路径，卸载分别确认原生和上游组件，仅清理确认归属的命令链接与服务文件，保留未知命令/服务；下载、安装、管理入口、卸载与服务操作失败向上传递退出码。这些为隔离 mock 验证，不代表真实上游安装器或服务端生命周期认证。

本批本地验证（Git Bash / Windows）：安全入口 `bash tests/comprehensive_test.sh` 通过，42 项基础检查通过；原 12 项行为测试为 11 通过、1 跳过；19 项安装测试为 15 通过、4 跳过；24 项代理生命周期测试为 22 通过、2 跳过。安装覆盖 checkout/独立文件/进程替换/stdin、离线与就地安装、更新、部分复制失败、代码及命令激活失败回滚、状态/配置保留、无关命令拒绝和并发锁。跳过项为原生软链接及 POSIX 权限验证；Windows 安装入口以 stub 替代符号链接创建，代理部分测试 mock 链接归属。未安装可用 WSL，本批未做原生 Linux/远端服务器验证，也未访问服务器凭据。


| ID | 候选能力 | 状态 | 范围与下一步 |
|---|---|---|---|
| G01 | 优化 DNS（按国家写 resolv.conf + `chattr +i` 防篡改） | 部分实现 | system dns；普通文件 DNS 配置；受管理链接拒绝覆盖 |
| G02 | 系统更新源切换（内置镜像源/linuxmirrors） | 部分实现 | system mirror；APT/YUM 分支，未覆盖所有发行版 |
| G03 | 用户管理（建普通/高级用户、sudoers 授权回收、删除） | 受管范围完成 | v1.14.0 users add/del/sudo/unsudo：受管 sudoers.d marker 文件 + visudo 暂存校验 + 0440；拒绝 root/uid<1000 与未知归属文件；sudoers 主文件与组成员不修改 |
| G04 | 修改登录密码 / 一键开启 root 密码登录 | 受管范围完成 | v1.14.0 users passwd（stdin chpasswd）+ sshkey 菜单 root 密码登录开/关（PermitRootLogin yes/prohibit-password 事务化）；PAM 限策未验证 |
| G05 | 禁用 root 登录并新建密钥用户 | 受管范围完成 | v1.14.0 system hardening 向导：建用户→公钥→sudo→登录验证门禁→收紧 root（prohibit-password/no）；验证未通过不修改策略 |
| G06 | Swap 任意大小 + 旧 swap 清理 | 部分实现 | 自定义 Swap；未自动清理未知旧 swap |
| G07 | 时区预设 20+ 城市 | 受管范围完成 | v1.36.3 预设扩到 29 个城市（亚洲/欧洲/美洲/大洋洲/非洲分区、数据表驱动）+ 自定义 IANA 时区 + NTP；`_system_tz_apply` 做标识白名单与 zoneinfo 存在性校验，拒绝路径穿越，仅在真正改动时写日志 |
| G08 | 系统日志管理菜单（journalctl 查询/服务日志/secure 登录日志/实时跟踪/清理） | 已提供入口 | system log；未实测所有日志后端 |
| G09 | 系统环境变量管理（查看/编辑 bashrc/profile/source 重载） | 受管范围完成 | v1.16.0 system env：允许清单内文件查看/编辑/语法检查，备份+恢复；source 重载属用户 shell 行为，只提示不代执 |
| G10 | 网卡管理（ip link up/down、ethtool 详情） | 受管范围完成 | v1.16.0 network nic list/info/up/down；默认路由停用双确认；真机仅只读路径 |
| G11 | fail2ban 完整面板（拦截记录/实时日志/参数配置/卸载） | 面板范围完成 | v1.15.0 status/banned/unban/log/params/uninstall；真实 fail2ban 上验证状态/解封/日志；卸载仅 mock（不停用生产防护） |
| G12 | TG Bot 监控预警（CPU/内存/磁盘/流量阈值 + 登录通知） | 凭据依赖 | system notify 资源阈值与冷却；**SSH 登录通知已实现**（`system login-alert install/status/test/uninstall`，PAM `open_session` 钩子 + TG 发送 + 受管状态校验，未实测真实凭据）；TG 发送仅 mock |
| G13 | 流量阈值自动关机（/proc/net/dev 统计超限关机） | 部分实现 | traffic-guard；默认 warn；shutdown 分支未执行，月统计从安装基线开始 |
| G14 | 文件管理器 | 受管范围完成 | v1.22.0 system file：全操作真机验证；del 进回收站；跨机 send 走 scp（真实远端未验证） |
| G15 | SSH 出站连接工具（收藏与管理） | 受管范围完成 | v1.19.0 cluster sshout：0600 受管清单+严格校验+connect 直连；connect 真实目标需第二台主机，未验证 |
| G16 | rsync 远程同步任务管理 | 受管范围完成 | v1.22.0 system rsync：任务清单+可选 cron 真机验证；远端执行依赖第二台主机未验证；密钥管理沿用 cluster 模型 |
| G17 | 系统备份范围扩展 + 备份管理 | 部分实现 | 配置任务归属登记、完整性校验、显式保留/恢复；scope 已含 config/fusion/web/docker/ssh/cron/usr-local/home，**旧归档读取已实现**（`archive.py` `legacy_map`）；剩余边界见 [roadmap.md](roadmap.md) D 类 |
| G18 | 内核参数优化面板（6 场景自适应 + 恢复） | 受管范围完成 | v1.36.3 修正文档与代码不一致：`system tuning apply` 已支持 high/balanced/web/stream/game/db 六个场景 + status/restore，此前误标「后续」；未改动的运行值快照恢复由 mock 断言覆盖，未改服务器真实 sysctl |
| G19 | 病毒扫描（ClamAV 全盘/指定目录+日志） | 受管范围完成 | v1.19.0 market clamav 扫描动作（按需安装、0600 日志、威胁 rc 传播）；真实扫描 mock 覆盖 |
| G20 | 修复 OpenSSH 高危版本（源码编译升级） | 受管范围完成 | v1.33.0 只读预检；**v1.37.1 补齐候选全链路**：真实签名获取 + GPG 验签 + 编译 + 独立端口回连（`ssh-candidate fetch/verify/build/test`），以及**切换事务** `switch`/`rollback`（策略漂移默认拒绝、原子替换 + reload、独立看门狗自动回滚、`--dry-run`）；真机验收 32/32。边界：切换事务在容器内验证，宿主机生产切换需带外通道为前提 |
| G21 | SSH 密钥远端导入（GitHub / URL 一键抓取） | 受管范围完成 | v1.19.0 sshkey 菜单 7：https 拉取+逐条校验确认；真机 GitHub 拉取验证，拒绝时零改动 |
| G22 | 小工具集 | 基本完成 | hostname/hosts/语言切换/密码生成器/gai.conf 已加入（v1.22.0）；命令收藏/快捷键由 cluster kcmd 覆盖；PS1 美化未做（低价值） |
| G23 | 测试脚本合集（17 项评测矩阵，数据表驱动） | 部分实现 | network bench 列表及确认执行；未声称全部上游可用 |
| G24 | 评测前自动补 Swap（小内存机器） | 不自动实施 | 低内存仅提示用户配置 Swap，避免评测自动改变内存策略 |
| G25 | Docker 一键换源 + 内置国内加速源 | 部分实现 | Docker JSON 合并与回滚；失效预设移除，源须现场验证 |
| G26 | 容器管理增强（进容器/日志/占用/详细信息） | 只读详情范围完成 | v1.12.0 detail/菜单：环境值隐藏、状态/健康/镜像/端口/挂载/网络/重启/配置限额与运行占用；已有日志/exec/stats 保留，非所有管理功能认证 |
| G27 | 容器名级端口开关（按容器+宿主 IP 生成规则） | 受管范围完成 | v1.17.0 port-block：DOCKER-USER 原始目标规则+comment 标记；真机转发流量验证 DROP/恢复；IPv4/非持久明示 |
| G28 | Docker 备份增强（compose 项目整备 + 自动生成还原脚本） | 部分实现 | v1.5.0 受管本机单文件 Compose + local named volumes 备份/同项目恢复；数据库/外部卷/迁移仍后续 |
| G29 | Docker 远程迁移（scp 到目标机） | 受管范围完成 | **v1.38.0** `panels docker-migration remote` 编排（目标机 preflight → 校验传输 → restore → 健康校验 → 失败自动回滚），两主机容器夹具真机验收 29/29 含中断回滚清零；边界：夹具中的目标机是容器，生产主机迁移同理需已安装 FusionBox |
| G30 | Docker 一键卸载（清容器/镜像/包/daemon.json） | 受管范围完成 | v1.17.0 uninstall：YES 门禁+可选数据保留+按包管理器 purge；真机仅门禁路径，完整流 mock |
| G31 | Docker 全局状态总览（容器/镜像/网络/卷计数+全列） | 只读总览范围完成 | v1.12.0 summary/--all 与菜单，全状态/引擎镜像/网络/卷计数、完整列表和 Docker 磁盘口径；失败不报零，顺序查询非原子快照 |
| G32 | Oracle 防回收（lookbusy 容器按 CPU/内存比例占用） | 只读/未启用 | v1.32.0 增加 OCI 本地/受限 metadata 识别与旧/受管状态检查；固定镜像 digest、负载生命周期和隔离验收未完成，安装入口明确拒绝 |
| G33 | Oracle：R 探长开机（oci-helper） | 后续 | 未实现；需独立设计、实现与隔离验证 |
| G34 | Oracle：root 密码登录切换 + IPv6 恢复 | 后续 | 未实现；需独立设计、实现与隔离验证 |
| G35 | 证书自动续期（flock + sha256 指纹 + 到期前 15 天 + webroot/standalone 回退 + cron） | 真机验证 | v1.39.0 Pebble 真实续期（指纹变化）24/24；`--server`/LE 目录隔离支持非生产 ACME |
| G36 | 证书到期状态表（全站证书 + 剩余天数） | 真机验证 | v1.39.0 staging 真实域名证书状态 16/16 |
| G37 | 站点清单表（解析 server_name 生成访问地址+证书状态） | 已提供入口 | web sites；解析常规 Nginx 配置，不是完整 Nginx 语法解析器 |
| G38 | 删除站点（目录/conf/证书/库全清） | 部分实现 | web site del；备份配置，数据与证书另行确认；不自动删数据库 |
| G39 | 克隆站点（建库+dump 导入+全表替换域名） | 受管范围完成 | v1.18.0 web clone：目录+配置克隆真机验证；WP 库克隆实现（wp-config 检测+dump 域名替换），真实库场景未验证 |
| G40 | 关联多域名（复制 conf 替换 server_name/证书） | 部分实现 | web site alias；配置校验回滚，证书仍需域名条件 |
| G41 | 清缓存（重启容器 + Cloudflare purge API） | 受管范围完成 | v1.18.0 web cache：FPM 重启+缓存目录清理真机验证；v1.41.0 修复 CF purge 响应断言的 pretty JSON 兼容（purge 真实触发仍未实测） |
| G42 | 站点访问日志分析（goaccess 报表） | 受管范围完成 | v1.18.0 web goaccess：真实安装+报表生成，/root 私有存放 |
| G43 | 防 CC（fail2ban nginx filter + DOCKER-USER chain + Cloudflare action） | 部分实现 | 宿主 Nginx 4xx fail2ban；未覆盖 DOCKER-USER/真实流量测试 |
| G44 | Cloudflare 联动（负载>5 自动 under_attack + CF API 封 IP） | 真机验证 | v1.41.0：最小权限 Token 真机验证 21/21（under_attack 切换/恢复/幂等、封禁/解封/幂等、缺凭据显式拒绝）；实测修复 pretty JSON 断言；Global Key 粘贴自动铸造最小权限 Token（真实 Key 端到端通过） |
| G45 | 优化模式（标准/高性能切换） | 受管范围完成 | v1.21.0 web tune standard/high：真机 nginx 档位验证；MySQL 只写配置不自动重启 |
| G46 | brotli/zstd 压缩开关 | brotli 完成 | v1.21.0 web brotli：真机实测 Content-Encoding: br；zstd 无稳定发行版模块，不提供 |
| G47 | WordPress + Redis 预配置 | 受管范围完成 | v1.21.0 web wp-redis：注入+幂等+php -l 回滚（真机 redis 安装+注入）；Object Cache 插件需 WP 内自装 |
| G48 | 运行时调优模板注入 | 并入 tune 档位 | v1.21.0 tune 档位覆盖 PHP-FPM 池/MySQL buffer/nginx；opcache 细项与 valkey 未单独覆盖 |
| G49 | 组件热更新（单独升级 nginx/mysql/php/redis） | 受管范围完成 | v1.18.0 web upgrade：真机 nginx 升级路径验证；失败保持原版本，不提供降级 |
| G50 | LDNMP 环境卸载 | 受管范围完成 | v1.18.0 uninstall-lnmp：真机完整卸载（备份/purge/wipe），验证后恢复原状 |
| G51 | AI/LLM 类应用 | 部分扩容 | v1.23.0 new-api + v1.24.0 lobe-chat/open-webui/n8n 受管模板（真机验证）；**v1.37.0 多容器框架已就绪并真机验证**（umami：依赖顺序/换镜像/回滚/数据复用重装），Dify 等多容器应用可按同一模型接入；**RAGFlow 等基于 Elasticsearch 的应用受 sysctl 限制无法承载**（`vm.max_map_count` 需 privileged，本模型不授予） |
| G52 | 面板类应用 | 部分扩容 | v1.20.0 uptime-kuma 监控面板受管模板（真机全生命周期）；1Panel/Dockge 等未实现（Dockge 需 Docker socket，与受管安全模型冲突） |
| G53 | 网盘/同步类 | 部分扩容 | v1.24.0 openlist 受管模板（真机全生命周期）；其余应用按需扩容；Syncthing 的 P2P UDP 端口与受管 localhost 模型冲突未收录 |
| G54 | 媒体/影音类 | 部分扩容 | v1.24.0 navidrome 受管模板（data+music 多卷，真机验证）；其余应用按需扩容 |
| G55 | 远程/安全/协作类（RustDesk/WireGuard/Webtop/Nexterm/JumpServer/雷池/ONLYOFFICE/RocketChat/VoceChat/2FAuth） | 后续 | 未在本批补齐；需独立设计、实现与隔离验证 |
| G56 | 运维工具类（Lucky/ddns-go/AllinSSL/searxng/Umami/Beszel/komari/思源/Wallos） | 部分扩容 | v1.13.0 ntfy + v1.20.0 ddns-go 受管模板；其余列举应用未实现 |
| G57 | 市场机制：统一登记（appno.txt 原子写 0600）+ flock 并发锁 + 端口占用探测分配 + 已装检测 + 镜像更新检测 + 卸载清理 | 部分实现 | v1.6.1 复用 Compose JSON 登记/锁、20 端口有界探测、归属/健康、镜像 ID 更新与回滚；卸载保留数据并支持显式重装；旧安装迁移后续 |
| G58 | 应用访问模式持久化（direct/domain_only 记录并在更新后恢复） | 部分实现 | v1.7.0 localhost-direct / HTTP 映射登记与更新/重装持久化；无 domain_only 防火墙隔离 |
| G59 | 一键域名访问（应用=反代+证书一条龙） | 真机验证 | v1.39.0 真实 ACME（staging + 真实 HTTP-01）签发并启用受管 TLS 16/16；生产 LE 目录签发未验证（同一代码路径） |
| G60 | 磁盘空间预检（按应用体积校验 + NAS 路径软链） | 部分实现 | v1.13.0 每应用数据驱动最低预检：Nginx 256 MiB、ntfy 512 MiB，注册表/Docker 数据盘均检查；非配额，NAS/任意应用体积估算后续 |
| G61 | 全量备份/还原（/home 打包 + 可 scp 异地） | 部分实现 | v1.11.1 完成现有 config/system/web 安全归档 SSH push/pull/status；单服务器隔离 SSH 验证；**`home` 已是可选敏感 scope（逐项确认）**；剩余：应用重建与两主机灾备（见 [roadmap.md](roadmap.md) B3） |
| G62 | 后台工作区增强（编号会话、注入命令、SSH 常驻） | 受管范围完成 | v1.19.0 workspace work：tmux 编号会话+注入真机验证；`screen`/`tmux`/`work` 均已有 `attach`；「SSH 常驻」的语义待明确后收敛为可判定陈述 |
| G63 | 集群内置批量任务（18 项：update/clean/docker/swap/time/iptables…） | 部分实现 | cluster task；沿用密钥连接，未在生产节点批量执行 |
| G64 | 集群配置备份/导入导出 | 节点清单范围完成 | v1.10.0 无凭据 JSON、预览/确认合并、冲突拒绝、共享锁与私有原子写入；合法旧 nodes.conf 原格式兼容，异常行人工修复；完整 SSH 配置/密钥/known_hosts 迁移不在范围 |
| G65 | 游戏服管理面板（启停/重启/状态/内存/存档导入导出/定时备份/改配置/更新/卸载 12 项） | 部分实现 | game-manage；真实隔离卷往返测试通过；无定时备份/游戏内容兼容矩阵 |
| G66 | 脚本更新机制增强 | 受管范围完成 | 暂存校验回滚 + 业务状态保留（既有）+ v1.23.0 cron 自动更新开关（真机全往返）；Range 读版本未做（整包校验更严） |
| G67 | 网络优化脚本（探测带宽→分级写 sysctl→restore/status 可回滚） | 部分实现 | system netopt；运行值快照恢复有 mock 断言，未改服务器真实网络参数 |
| G68 | x86-64 psABI 级别检测（v1/v2/v3） | 受管范围完成 | v1.19.0 _psabi_from_flags 并入 system info；真机 CPU 识别为 v4 |
| G69 | hermes / deepseek harness 管理器（AI Agent 服务管理，含 systemd/WebUI/域名+BasicAuth） | 大范围后续 | 独立生态与生命周期设计，未纳入本次实现 |

后续优先顺序：完整 Docker 跨机迁移与系统备份扩围 → DD 重装/OpenSSH/密码集群等高风险事务能力 → Web/ACME 闭环 → 应用与 AI Agent 生态扩容。v1.25.0 已建立默认关闭的匿名统计、可信 Release 下载和声明式远程目录基础；远程目录只解析严格 JSON，禁止任意配置 `source`。商业广告/联盟推广及私有 KPanel/.kpb 协议不纳入能力范围。
