# FusionBox 变更历史

> 本文件由 README 迁移而来，内容为各版本发布说明原文（时间倒序）。最新摘要见 [README](../README.md#最近更新)；逐项实施对账见 [implementation-status.md](implementation-status.md)。

## v1.49.0 可发现性与自检：doctor / search / 补全

- **`fusionbox doctor [--json]`**（新全局命令，只读）
  - 10 项检查，固定 id：`platform` / `privilege` / `installation` / `download` / `python3` /
    `config` / `service-manager` / `docker` / `disk` / `memory`；逐项 `ok` / `warn` / `fail` / `skip`。
  - 只读（不写配置、不装包、不重启动服务），非 root 可运行（`privilege` 记 `warn`）。
    探测有 3 秒超时（`timeout` 存在时），避免 docker 等卡住。
  - `--json`：`{"schema_version":1,"tool":"fusionbox","version":"…","checks":[{"id","status","detail"}],"summary":{"ok","warn","fail"}}`；
    `id`/`status` 固定英文标识，`detail` 为本地化文案。退出码 0（无 FAIL）/ 1（有 FAIL）/ 2（参数错误）。
  - 阈值：根分区 ≥ 90% 记 `warn`；可用内存 < 256MB 记 `warn`；docker 已装但守护进程不响应记
    `warn`，未装 docker 也记 `warn`（其余功能不依赖它，但受管模型需要）。
- **`fusionbox search <关键词>`**（新全局命令，只读）
  - 在 9 个模块的 `*_help()` 输出里按关键词查（`grep -iF`，先剥 ANSI 颜色），每模块最多 12 行；
    无匹配退出码 1。交互式下未给关键词会提示输入；非交互缺参报用法并退出 2。
- **bash 补全真正生效**：`fusionbox completion bash` 输出 `src/lib/completion.sh`（新文件）。
  - 原 `src/init.sh` 里的 `_fusion_completion` 只在本进程内 `complete -F`，用户交互 shell 从未
    加载到它（也没有安装路径）→ 实际不可用。移除该死代码，改为输出独立脚本；
    `eval "$(fusionbox completion bash)"` 或放 `/etc/bash_completion.d/fusionbox` 即可。
  - 一级补全 23 个全局命令（含 doctor / search / completion / lang / log / rescue / menu / k）；
    二级按 `*_main()` 的 `case "$cmd"` 分支用 awk 按缩进解析（避开嵌套 case，system 得 59 项）；
    `help <模块>` 补模块名；`doctor` 补 `--json --help`；`fusionbox` 与 `fb` 都注册。
- **文档订正**：`.gitattributes` 注释原称「tests/ 随仓库提供，供 CI 与本地回归使用」，与
  `.gitignore`（tests/ 不入库）矛盾；README 真机表写 **203/203**（v1.43.10 口径）与同文件
  诚实边界 **193/193**（v1.43.0 口径）并存且被暗示为「当前」。现把两处分别标注为对应基线并
  指向 `docs/implementation-status.md` 作为最新逐项记录。
- **i18n**：新增 40 键（3322 → 3362；doctor 30 + search 4 + completion 3 + 全局帮助 3），
  `site_facts.py --write` 回写 `i18n_keys`。
- 改动面：`fusion.sh`（路由/帮助/doctor/search/completion）、`src/init.sh`（移除死补全）、
  新增 `src/lib/completion.sh`、双语言包、README 双语、`.gitattributes`、本文件、release-notes、
  implementation-status、version 七处同步。
- 门禁与真机验证结果见 `docs/implementation-status.md` 的 v1.49.0 条目。

## v1.48.1 文档订正（无功能变化）

- **订正 v1.48.0 里对「卸载报错」后果的描述**。MonkeyScan 在 PR #77 的评审中指出：初稿写
  「崩溃发生在容器已 stop/rm 之后、状态写盘之前，会留下『容器没了但 registry 仍为 installed』
  的半成品」，而 `src/lib/market_apps.py` 的 `operate('uninstall')` 实际顺序是
  `stop/rm`（948-950）→ `state = 'uninstalled'` + `save()`（951-952）→ 崩溃点（958/962），
  **状态在崩溃前已完整落盘**。核对后确认**评审是对的、我们的初稿是错的**。
  - 真实后果：卸载本身完整（无半成品），问题是命令**非零退出 + traceback**（脚本/CI 误判失败）
    且**少打印一行「凭据保留位置」**。修法不变（`spec.get('services', [])`）。
  - 同步改了 6 处：`src/lib/market_apps.py` 注释、`docs/CHANGELOG.md`、
    `docs/release-notes.md`、双语 README 的「最近更新 / Recent Changes」、
    `docs/implementation-status.md` 的 v1.48.0 条目。
- **订正 `docs/roadmap.md` B3 节的一处高估**：该节称两主机夹具「一次覆盖 5 项：G15（SSH 出站
  真实目标）、G16（rsync 远端）、G29、G61、G63」，但 `tests/acceptance/two_host.sh` 的实际
  断言只覆盖 `cluster add/trust/node-exec/exec`、docker-v1 `archive push/pull` 往返与跨主机
  迁移编排（含中断回滚）——**既没有 `cluster sshout connect`，也没有 `system rsync` 远端执行**。
  因此 G15/G16 仍是「条件可造但未做」（夹具已有，脚本没跑这两项），
  `docs/implementation-status.md` 里「G15/G16 未验证」的标注**是准确的**，不该被当成过期陈述。
  脚本头部注释同样写成「覆盖 G15/G16」，一并按实际断言收敛。
- 本次**代码只改注释**，无行为变化；门禁（7 道静态检查）全绿。

## v1.48.0 A6 收尾：2FAuth / Nexterm 条目 + 凭据编码能力

- **背景**：roadmap A6 第一/二档只剩两个「上游镜像地址待确认」的应用（Nexterm、2FAuth）。
  本轮沿用既有纪律——**先核实上游，再写条目**：
  - Nexterm 官方镜像是 **Docker Hub `nexterm/aio`**（官方文档列了 `aio`/`server`/`engine`
    三个镜像）；搜索结果里出现的 `ghcr.io/nexterm/nextterm:latest` 是**拼写错误的 AI 生成
    内容**，不是真实上游，不采用。实测：`nexterm/aio:latest` 端口 6989、`User=None`、
    `Cmd=[/bin/sh, docker-start.sh]`、`Volumes=None`、434MB。
  - 2FAuth 是 **`2fauth/2fauth`**（实测 VERSION=8.0.2，容器 `User=1000:1000`，
    `/health` 是 SPA 兜底路由）。
- **新增框架能力：凭据编码 `encoding`**（`urlsafe` 默认 / `base64` / `hex`）
  - 起因：上一版只产出 `secrets.token_urlsafe()`。2FAuth（Laravel）对 `APP_KEY` 做
    `base64_decode`，而 PHP 的解码器在**非严格模式下静默丢弃 `-`/`_`** → urlsafe 值一旦含
    这两个字符就解不出 32 字节 → 应用启动即 **HTTP 500**。
    **实机对照**：urlsafe → 500，标准 base64 → 200。
  - 同时放开 `prefix` 允许 `:`（`base64:` 是**格式标记**而非命名前缀，故 `SECRET_PREFIX`
    由 `[A-Za-z0-9_-]{0,16}` 放宽为 `[A-Za-z0-9_:-]{0,16}`）。
  - 兼容性：默认仍是 urlsafe，既有 litellm 条目零改动。
- **新增 `twofauth` 条目**（id 不能用 `2fauth`：目录 `ID` 正则是 `[a-z][a-z0-9-]{0,31}`，
  **必须以小写字母开头**，这是校验当场拦下的）
  - `APP_KEY` = `base64:` + 32 字节标准 base64（`encoding: base64` + `prefix: "base64:"`）；
  - **数据落点澄清**：`/srv/database/database.sqlite` 是**指向 `/2fauth/database.sqlite` 的
    符号链接**（实机 `ls -li` 确认），具名卷挂 `/2fauth` 即覆盖全部数据——卷内出现
    `database.sqlite` / `installed` / `storage`；
  - **健康探针用 `wget … | grep -qi '2fauth'` 而非裸状态码**：该应用 `/`、`/health`、
    `/api/health` 全部返回 SPA 首页（任意路径都 200），只有**内容匹配**才能把「应用真的
    起来了」与「SPA 壳子还在但后端已崩」区分开（500 时才状态码不同）。
- **新增 `nexterm` 条目**
  - `ENCRYPTION_KEY` = `encoding: hex`（等同上游文档的 `openssl rand -hex 32`，64 位 hex）；
  - **容器以 `0:0` 运行**：镜像未声明 `VOLUME`，具名卷初始为空且属 root，任何非 root uid
    都会在启动阶段 `mkdir: can't create directory '/app/data/logs/': Permission denied`
    （实机：`--user 65534:65534` 直接 exited；默认 root 正常 200）；
  - 边界已写进条目描述：桥接网络 → 上游「强烈推荐 host 网络」带来的 Wake-on-LAN、连宿主机
    localhost 目标不可用；不挂 Docker socket → 内置 Docker 管理功能不可用。
- **验证**：`tests/test_market_secrets.py` **50/50**（新增 13 项：encoding 合法/非法矩阵、
  三种编码产物形态、内置目录两个真实使用者的编码接线）；验证服务器 `run_checks.sh`
  **212/212**；`test_market_catalog` 11 项 / `test_market_apps` / `test_market_domain` /
  `test_i18n` 21 项 / `test_config_keys` 全 OK；`site_facts.py` 派生 `managed_declared`
  **6 → 8** 已回写。
  **真机端到端**：两个应用 install → healthy（8098/8099 均 HTTP 200）、机密文件 `600`、
  compose 文档无明文、容器内取到的 `APP_KEY` 前缀 `base64:` 且为标准 base64 字符集、
  `ENCRYPTION_KEY` 长度 64 且全 hex、uninstall 保留机密并打印位置且数据卷保留、
  `reinstall --reuse-data` 后**指纹逐字节不变**（`twofauth 35a8f616…`、`nexterm 3760b4d8…`）。
- **修复：卸载 legacy 形态受管应用会崩溃（v1.47.0 引入）**
  - 现象：`market_apps.operate('uninstall')` 在 `src/lib/market_apps.py:958` 用
    `spec['services']` 列举要保留的凭据文件，而 **legacy（非声明式）条目是扁平结构**，
    没有 `services` 键 → `KeyError: 'services'`。
  - **实际后果（已订正）**：崩溃发生在 `stop/rm` 容器（第 948-950 行）与
    `state = 'uninstalled'` + `save()` 落盘（第 951-952 行）**之后**，所以**卸载本身是完整的，
    没有半成品**。真正的问题是命令以**非零退出 + traceback** 结束（脚本与 CI 会误判为失败），
    并且**少打印一行「凭据保留位置」**。
    > 初稿把它写成「状态未落盘 / registry 仍为 installed」是**错的**，由 MonkeyScan 在 PR #77
    > 的评审中指出（代码顺序确实是先落盘后崩溃）。本条已按代码实际顺序改写。
  - 修法：改用 `spec.get('services', [])`；legacy 条目本就不可能带安装时机密，无需列举。
    其余 12 处 `spec['services']` 都在 `is_manifest(spec)` 分支内，唯独这一处漏了守卫。
  - **由 `tests/test_market_apps.py::test_uninstall_preserves_data_and_metadata` 抓到**；
    该测试在 HEAD（未含本轮改动）上同样失败，确认是既有缺陷而非本轮引入。修复后
    `test_market_apps.py` **40 项全 OK**。
- **顺带修两处「只有本地完整回归看得见」的债**（再次验证那条老结论）
  - `docs/roadmap.md` 第 211 行（**v1.45.0 引入**）提到了 sing-box 上游脚本名，而该文件不在
    `tests/reference_policy.sh` 的白名单内 → 引用策略红。改为不点名的中立表述，
    **没有放宽白名单**（放宽闸门来消红是本仓库明确禁止的做法）。
  - `tests/test_market_secrets.py`（v1.47.0 新增）未登记到 `tests/comprehensive_test.sh` 的
    `PY_TESTS`，被套件的「未登记测试文件」自检拦下 → 已登记。
  - 二者都印证同一条：`tests/` 不入库，CI 永远跑不到本地套件，**改完必须在本机或真机跑一遍
    完整回归**，不能拿 CI 绿代替。本轮三个缺陷（卸载崩溃 + 上面两处）全是这么抓到的。
- **仍未做（外部条件）**：A5 Oracle 三件套需真实 OCI 实例；TG bot token 未到位；A7 的
  L3（真实模型对话/流式/用量）需真实模型 API key，未验证前不声称支持。

## v1.47.0 A7 收口：受管应用「安装时机密」+ LiteLLM 条目 + 端口冲突修复

- **背景**：A7（harness 管理器）实现前核实发现——设计稿没定「管哪个上游」（全文只有 `hermes`
  这个例子与占位符式 env 名），搜索得到的全是 AI 生成劣质博客；真实对应物是 **LiteLLM**
  （模型网关，60k★、活跃）。但它**强制要求安装时生成的随机密钥**，而框架的 `environment`
  只接受静态字符串、**没有任何生成机制** → 先补框架能力，而不是硬塞应用。
- **新增框架能力：安装时机密**
  - 应用级 `secrets[]`（`name` / `bytes` 16..64 / `prefix?` / `template?`）+ 服务级 `secret_env`
    （`true` 或**名单**）；
  - 安装时生成 → **按服务各一个 0600 文件**（`atomic()` 用 `mkstemp`+`chmod`+`rename`，
    **无窗口期**）→ compose 用 **`env_file`** 引用；
  - **`env_file` 是整文件生效**，所以「隔离」只能靠**拆文件**（共用一个文件时每个服务都
    拿到全部变量——PR #70 曾错称已隔离，本版修正）；
  - `template` 只允许引用**生成的**值（如 `postgresql://u:{MASTER_KEY}@db:5432/x`），
    拒绝引用另一个 template（避免环与顺序歧义）；
  - **幂等**：已存在不重新生成（轮换会静默作废已入库凭据）；卸载**保留 + 打印位置**；
  - `manifest_shape` 纳入 `secret_env`：目录给应用**新增机密**属结构变更，拒绝原地更新。
  - 明文边界（真机验证）：compose 文档 / 命令行与历史 / 系统备份**均不含**（`archive.py` 的
    `SCOPES` 本就无受管目录）；宿主机保密集**含且 0600**；容器进程环境含（`env_file` 固有）。
  - 选 `env_file` 而非 `_FILE` 约定：LiteLLM **不支持**从文件读密钥（代码搜索
    `LITELLM_MASTER_KEY_FILE` 0 命中）；postgres 虽支持 `POSTGRES_PASSWORD_FILE`，但要求
    文件对容器 uid 可读，与 root 0600 保证冲突。
- **新增 LiteLLM 目录条目**：`app`(litellm，digest 固定) + `db`(postgres:16)，`depends_on`，
  仅 `127.0.0.1:8097`；`LITELLM_MASTER_KEY`(prefix `sk-`) 与 `POSTGRES_PASSWORD`（模板派生自
  主密钥，天然一致）；db 走名单只拿 `POSTGRES_PASSWORD`。
  **真机 L1 全通**：install→healthy、`/health/liveliness` **200**、uninstall 保留数据并打印机密
  位置、`reinstall --reuse-data` 后**机密指纹逐字节不变**。
- **真机抓出 3 个静态测试抓不到的问题（都修了）**：
  1. **机密名必须等于应用实际读的环境变量名**：db 的机密叫 `DB_PASSWORD`，而 postgres 读
     `POSTGRES_PASSWORD` → 视为未设 → 容器反复重启。既有 `umami` 从未暴露，因为它是把字面值
     直接写进 `environment`，没有「机密名 → 变量名」这层转换。**不引入 rename 映射**，直接
     让机密名 = 变量名。
  2. **数据库必须显式 `user`，且 uid 随镜像变体不同**：`postgres:16`（Debian）是 **999**，
     alpine 版是 **70**。照抄 umami 的 `70:70` 会
     `initdb: could not change permissions … Operation not permitted`。
  3. **`env_file` 整文件生效**（见上）。
- **修复跨条目端口冲突（既存问题）**：`ntfy-v1` 与 `rocketchat` **都声明 8091**——端口按条目
  固定，装了其一就装不了另一个（第二个在安装时被 `preflight` 拦下）。`ntfy-v1` 让位到 **8095**，
  并**新增框架级校验**：`market_catalog.parse()` 现在拒绝两个条目共用同一 `published`
  端口/协议，把这类问题从「安装时才发现」提前到「目录校验时」。
- **验证**：i18n 审计 3322 键；Pages facts 10 项由源码派生；`tests/test_market_secrets.py`
  **37 项**（21 条非法矩阵 + 生成/渲染/0600/幂等/按服务隔离/compose 无明文）；
  `tests/test_market_catalog.py` 新增跨条目端口唯一性断言；真机 L1 全通。
- **未声称**：**L3（真实模型对话 / 流式输出 / 用量统计）未验证**（需真实 API key），
  按设计稿 §5 不出现「已支持」这类表述。

## v1.45.0 官方脚本安装入口（不受管）+ _download 校验 HTTP 状态

- **背景**：`roadmap.md` A6 第三档候选（JumpServer / ONLYOFFICE Community Server /
  RustDesk 服务端 / 雷池）在动手前逐个查官方源核实，**全部与受管模型冲突**——
  JumpServer 的 `koko` 需要 `privileged`（官方 `compose/koko.yml` 第 9 行
  `privileged: ${KOKO_PRIVILEGED:-true}`，另有 `cap_addon.yml`）；ONLYOFFICE CS 依赖
  Elasticsearch（需 `vm.max_map_count`，而 `SYSCTLS` 白名单仅 3 键）；RustDesk 客户端
  走裸 TCP/UDP；雷池需拦截流量。硬塞要放开安全模型，代价过大。
- **做法**：不做受管接入，改为复用仓库既有先例（`system_reinstall` 调上游
  `bin456789/reinstall`、sing-box 交 233boy、面板走官方命令），新增
  `market official list|install <id>`（market 菜单第 7 项）。数据表
  `MARKET_OFFICIAL` 格式 `id|显示名|URL|CNB镜像`——**必须用 `|` 分列**，URL 含 `://`，
  用 `:` 会把字段切坏。行为：非交互终端拒绝 → 下载 → 展示 SHA256 → 打印脚本 URL →
  要求 `YES` → 执行；完成后明确告知按上游文档操作。首批 JumpServer + SafeLine。
- **上游 URL 不进 `upstream_url_audit.py`（有意）**：该脚本提取口径为
  `src/i18n/*.sh` + `install.sh`，**明确排除 `src/modules/`**（模块级域名按地域可达性
  波动大，纳入会产生假红，而 flaky 闸门会训练人忽略红灯）。改由 `run_checks` 的
  **不联网结构断言**（条目 4 段 / URL 为 https / 渲染函数与菜单路由接线齐全）覆盖，
  真实可达性由真机验收负责。
- **真机验证抓到两个真问题（都修了）**：
  - **`_download` 缺 `-f`**：`curl -sL` 在 HTTP 404 时仍以 0 退出，错误页被当作
    「下载成功」存下来——实测 404 响应体是 14 字节的 `404: Not Found`，却照样被算出
    SHA256 并打印。上游 URL 一旦腐烂，后果是「拿错误页当脚本执行」且全程无报错，
    正是「上游 URL 腐烂无人知」要防的场景。加 `-f` 后 HTTP ≥400 非零退出
    （wget 分支本就是此语义）。**影响所有 `_download` 调用方**，非新功能独有。
  - **URL 分支写错**：`jumpserver/installer` 的默认分支是 `dev`（我写了 `main`，实测 404）；
    `dev` 返回真实脚本（2482B / 82 行，`#!` 开头）。另核实**雷池 `setup.sh` 可用**
    （11059B / 290 行）；**RustDesk 官方仓库根目录只有 compose/kubernetes/systemd，
    没有安装 `.sh`**，故不收录。
- **验证**：i18n 审计通过（3322 键 / 3716 处引用全可解析）；`run_checks` 结构断言 9/9；
  真机复验 404 按失败处理、两条目均下到 `#!` 开头的真脚本；真机入口行为四项全过
  （列表渲染 / 非交互拒绝 rc=2 / PTY 下真实下载+SHA256+取消 / 未知条目报错）。
- **踩坑**：新增 i18n 键会让 `site_facts.py` 派生的 `i18n_keys` 变，而它是主页
  `data-fact` —— 第一轮 CI 因此变红（主页 3299 / 派生 3322），须跑
  `site_facts.py --write` 回写。

## v1.44.3 移除不可用的 Clash.Meta 后端

- **问题**：`proxy install` 的菜单把 Clash.Meta 列为可安装后端，但装完是死路——
  本模块生成 **Xray JSON**（`inbounds`/`outbounds`），mihomo 用完全不同的 schema
  （`proxies`/`proxy-groups`/`rules`）；启动参数也不同（mihomo 是 `-f`，不是 `run -c`）；
  `_proxy_proto_supported` 又对 clash-meta 拒绝**所有**协议。三者叠加即
  「装得上、加不了节点、systemd 单元语法还不符 → 服务起不来」。
- **处置**：`P_BACKENDS` 移除 clash-meta（安装菜单 **4→3**：Xray / v2ray / sing-box）；
  删除已无引用的 `_proxy_download_clash` 与下载分发 case；**保留** `proxy_uninstall`
  清理列表与 `_proxy_rebuild_config` 探针的 clash-meta 分支，兼容历史安装
  （避免升级后清不掉遗留服务/软链）。
- **文档联动**：`scripts/site_facts.py` 从 `P_BACKENDS` 派生主页 `proxy_backends`，
  用 `--write` 回写 `docs/index.html`（4→3）后手改句中的 Clash.Meta；README 中英各 3 处
  同步（模块表、能力表、支持后端清单、`install` 注释的「4选1」→「3选1」）。**易漏点**：
  主页里 Clash.Meta 有**两处**（功能模块段 + 使用场景卡命令注释），第一遍只改了前者，
  是靠核验**线上 Pages** 的 `grep -c` 才发现的。
- **验证**：真机（Ubuntu 24.04）菜单只剩 3 项、越界输入判无效、**xray 安装 + 加节点
  E2E 通过**（端口监听、服务 active）；本地 harness 10/10；门禁全绿（i18n 审计 /
  Pages facts / README 中英同步 / 语法 / py_compile）；线上 Pages 核验
  `proxy_backends=3`、Clash 出现 0 次。

## v1.44.2 代理配置校验守卫的三个实际缺陷修复 + i18n 悬空键门禁

> 本轮由代码评审（open-code-review delegate 模式取规则 + 逐项实证核验）发现，
> 全部缺陷均经「注入 bug → 对应测试变红」的反向验证，确认可被回归捕获。

- **P0 回滚是空操作**：`_proxy_rebuild_config` 的备份（`cp config.json .config.json.prev`）
  发生在 `cat > config.json` **之后**，备份到的是刚写坏的新配置；校验失败时的「回滚」
  等于把坏配置原样写回，而旧的好配置在写入那一刻就已永久丢失——v1.44.1 声称要防的
  「坏 inbound 拖死全部入站」完全没防住。修复：备份移到写入之前；无旧配置可回滚时
  删除坏配置（宁可无配置，也不能让服务加载坏配置）
- **P0 三处 i18n 键名写错**：源码引用 `MSG_PROXY_0121b` / `0121c` / `0210`，语言包里
  定义的是 `0208` / `0209` / `0207`——引用集与定义集零交集。`L` 对未知键原样返回键名
  且 rc=0，所以用户在「正在安装 unzip」「unzip 安装失败」「配置校验失败已回滚」三处
  看到的都是 `MSG_PROXY_xxxx` 乱码；其中第三处正是回滚路径的报错，最需要解释清楚的地方
  恰好不可读。提交信息里写的键名是对的，代码里敲错了
- **P1 校验内核选错**：`for be in xray v2ray sing-box clash-meta` 取磁盘上第一个存在的
  二进制，而实际运行配置的后端在 `$P_BASE_DIR/current_backend`（systemd
  `ExecStart=$P_BIN_DIR/$backend`）。机器上存在多个内核时会用错内核校验，把合法配置
  误判为坏配置。修复：改读 current_backend；未知内核保守放行（不误杀）
- **P1 调用点忽略返回值**：`proxy add` / `proxy del` 两处都不检查
  `_proxy_rebuild_config` 的 `return 1`，紧接着照样 `proxy_service restart`——与 P0
  叠加即「坏配置回滚无效 + 仍然重启」，恰好把坏配置加载进运行中的服务。修复：失败即中止
- **P2 unzip 安装缺索引刷新兜底**：注释称「与 install.sh 的依赖补齐同语义」，但
  install.sh 是 `install || { 刷新索引; install; }`，proxy.sh 只有一次尝试。apt 索引
  过期的最小化系统（恰是最可能缺 unzip 的场景）会直接失败
- **P3 修复自身引入的返回码陷阱**：函数以 `[[ -n "$prev_cfg" ]] && rm -f "$prev_cfg"`
  收尾，首次安装时 `prev_cfg` 为空、`&&` 短路使整个函数返回 1，把「校验通过」误报成
  失败（调用方据此中止并清理刚生成的子配置）。修复：显式 `return 0`
- **门禁补强（防回归）**：`scripts/i18n_audit.py` 新增 `check_referenced_keys_exist`，
  断言「源码引用的每个键 ⊆ 两套语言包定义的键」。此前 `test_no_key_is_unresolvable`
  只遍历语言包已有的键、`*_fully_extracted` 只查未抽取的中文字面量，而
  `L MSG_PROXY_0121b` 本身是合法调用形式，因此悬空引用对 CI 完全隐形——这正是上面
  P0 能过 CI 的原因。现审计口径：源码 3233 个键 / 3685 处引用全部可解析
- **验收测试**：`tests/test_proxy_lifecycle.py` 新增 `ConfigValidationGuard` 8 项
  （回滚恢复旧配置 / 首次安装失败不留坏配置 / 用活动内核而非诱饵内核 / 报错渲染真实文案
  且无键名乱码 / 校验失败不 restart / 校验通过正常 restart / 删除失败还原子配置 /
  删除成功不留备份）。反向验证：逐个注入上述 5 个缺陷，对应测试全部变红
- **顺带核实（非缺陷，勿误报）**：`_proxy_proto_supported` 对 sing-box / clash-meta
  一律 `return 1` 是**有意设计**（proxy.sh 注释：两者配置格式与本模块生成的 Xray JSON
  不同，一律拒绝以免配置写入后服务起不来）；sing-box 在 `proxy_install` 中提前 return
  交给 233boy 脚本，不走 `proxy_add`。但 clash-meta 未做同样的提前引导，且 systemd
  `ExecStart` 用的是 xray 语法（`$backend run -c config.json`），存在「能装出起不来的
  服务」的 UX 缺口——列为后续项，本轮不动
- **验证口径**：本地全量 shell 语法 OK；i18n 审计通过（zh/en 各 3299 键、占位符一致、
  英文包无中文、3685 处引用零悬空）；`ConfigValidationGuard` 8/8；反向验证 5/5 注入
  均被捕获。`tests/` 按仓库策略不入库，完整回归在本地与验证服务器执行

## v1.44.1 移除 MTProto + 代理配置内核校验守卫

- **移除 MTProto（纠正 v1.43.11）**：v1.43.11 新增的 MTProto 协议在宿主机实测中被内核
  拒绝——Xray 26.3.27 与 v2fly 5.53.0 均报 `unknown config id: mtproto`（两大主流内核
  都已移除该 inbound，sing-box/Clash.Meta 从未支持），且一个坏 inbound 会拖死统一
  配置里的全部入站（服务崩溃循环）。本次全部移除：P_PROTOCOLS（协议 16→15）、
  配置模板、分享链接分支、支持矩阵；index.html/README 协议数联动还原。
  **教训**：v1.43.11 只验证了"配置生成"，未验证"内核接受"——协议类改动必须先过
  内核 test 模式
- **代理配置内核校验守卫（本轮 E2E 发现的缺陷修复）**：`_proxy_rebuild_config` 在
  写入统一 config.json 前备份旧配置，写入后用当前内核的 test/check 模式校验
  （xray run -test / v2ray test / sing-box check / clash -t），失败即回滚旧配置并报
  MSG_PROXY_0207——坏配置不再可能拖死运行中的代理服务
- **unzip 依赖（随本轮验证发现）**：proxy 安装 xray/v2ray 需要 unzip，最小化系统常
  缺失且无依赖检查——现缺失时自动按包管理器安装（MSG_PROXY_0208/0209），非交互
  场景亦可用
- **验证口径**：宿主机实测——移除坏配置后重建校验通过、fusionbox-proxy active、
  VLESS 端口恢复监听；本地套件与三闸门全绿

## v1.44.0 受管应用 RocketChat（A6 第三档首个）+ README 计数派生对齐

- **RocketChat（P2，A6 第三档首个多容器应用）**：market-catalog.v1.json 新增声明式条目
  （id rocketchat，db(mongo 6.0) + app(rocket.chat 6.11.0) 双服务，digest 固定，
  app depends_on db，仅 localhost:8091）。受管加固模型的三处实证适配（全部由宿主机
  E2E 过程发现）：①mongo 官方镜像 entrypoint 的 chown/gosu 在 cap_drop ALL 下
  Operation not permitted → db 以 user 999:999 直跑（与 umami postgres user 70:70
  同一模式，非 root 启动时 entrypoint 直接 exec mongod）；②mongo 镜像 Dockerfile 自带
  VOLUME /data/configdb → 容器创建即产生匿名卷，所有权校验（实际挂载 == 声明挂载）
  拒绝 → 声明为具名卷 configdb 一并持久化；③部署层健康检查超时硬编码 2s，mongosh
  启动需 2-4s 必超时 → 探针改用 bash /dev/tcp 端口探测（<50ms；框架级 per-service
  health_timeout 字段列入下批次）。**失败即保留现场的受管语义在调试全程生效**
  （拒绝收养孤儿登记/拒绝缺卷复用/存储不匹配拒绝卸载）
- **README 软件数派生对齐（终审 P2）**：site_facts 新增 README 断言——两份 README
  必须包含派生的市场应用数（75）且禁止过期的「70+ 软件市场」等下限短语（按短语
  匹配，不误伤发布说明里的历史叙述）；README 四处 70+ 已改为 75
- **验证口径**：宿主机完整生命周期 E2E（安装→双容器 healthy→HTTP 200→status→
  卸载保留 3 卷→reinstall --reuse-data healthy→清场零残留）；静态门禁 203/203；
  本地 Windows 199/4

## v1.43.11 MTProto 协议 + UnixBench 评测项

- **MTProto（P3）**：`P_PROTOCOLS` 新增 `"MTProto" "mtproto" "tcp"`（协议 15→**16**，
  site_facts/README/Pages 联动）；`_proxy_proto_supported` 将 mtproto 列为 v2ray 不支持
  （v2ray-core 已弃用该 inbound，仅 Xray）；`_proxy_generate_config` 新增 mtproto 分支
  （`settings.users[].secret` 为 16 字节 hex，plain 模式无 ee 前缀，密钥复用
  `_proxy_gen_secret`）；`proxy_url` 新增 secret 提取与 `tg://proxy?server=&port=&secret=`
  分享链接；添加流程对 mtproto 打印专用提示（MSG_PROXY_0207）替代 UUID 行
  （MTProto 无 UUID 概念）。语言包 3295→**3297**（MSG_NET_0287 + MSG_PROXY_0207）
- **UnixBench（P3）**：评测矩阵新增第 14 项 `MSG_NET_0287`（综合评测/重型档）——
  上游选定 teddysun/across（bench.sh 同作者，长期维护；实测 200 可达，已纳入上游
  URL 存活巡检）。bench 运行器为通用"下载 URL → bash"结构，零运行器改动
- **门禁**：计数不变（203/203，两项均为数据驱动扩展，由 i18n 棘轮 + site_facts 派生 +
  URL 巡检覆盖）；本地套件 198/5（fcntl 链 + 3 个 docker 消息检查 + 版本一致性过渡态
  为平台/流程伪影）
- **验证口径**：容器实测——`_proxy_generate_config MTProto mtproto tcp` 生成合法 JSON
  （含 32 位 hex secret）、`proxy_url` 正确输出 `tg://proxy` 链接、`network bench list`
  计 15 项含 UnixBench；静态门禁全绿

## v1.43.10 内存压测 + 测试卫生：快捷链泄漏根因修复

- **内存压测（P2，源自同类工具箱对标分析，覆盖 roadmap G32/G33 的负载类缺口）**：
  `src/modules/system.sh` 新增 `system_memtest`（分发 `fusionbox system memtest [大小MB] [轮数]`，
  工具菜单第 13 项），memtester 封装：默认取 `MemAvailable` 的一半（下限 64MB），
  硬上限为其 90%——宁可测得少，不把机器压 OOM；大小/轮数参数校验（非数字报
  MSG_SYS_2184）；memtester 缺失时交互确认自动安装（apt/yum/apk），非交互环境只打
  `_pkg_install_hint` 提示不偷装包；结果诚实分档（通过/发现错误+建议），写日志
  （MSG_SYS_2214）。语言包 3282→**3295**（MSG_SYS_2202-2214，13 键中英对等）
- **测试卫生（悬空链根因）**：v1.43.8 的悬空链追因定位到 self_update 测试路径——
  更新流不传 bin，`deploy.sh` 的快捷链守卫回退到 `/usr/local/bin` 创建指向测试临时
  base 的软链并泄漏。修复：`base != /etc/fusionbox` 且未传 bin 时跳过全局快捷链
  （生产 base 恒为标准位，行为不变；测试临时 base 不再泄漏）。与 v1.43.8 的悬空
  重建分支互补：守卫既会自愈历史断链，也不再制造新断链
- **门禁 202→203**：新增断言 j——memtest 封装存在（函数/memtester/MemAvailable/
  非交互提示四项静态 grep）
- **验证口径**：容器实测（缺包非交互提示、超限拒绝）+ 宿主机实跑小容量压测通过；
  静态门禁服务器 203/203；本地 Windows 198/4

## v1.43.9 配置写入的注释缩进归一

- **缺陷**：`_config_set_general`（`common.sh`）的正则 `^([[:space:]]+)key:[[:space:]]*[^#]*([[:space:]]*#.*)?$`
  中，贪婪的 `[[:space:]]*` 会吞掉行尾注释前的对齐空格，`BASH_REMATCH[2]` 只剩
  `# 注释`——于是 `privacy` / `lang` 每次写配置都把注释粘到值上（宿主机实测产生
  `stats: false# 匿名使用统计…`）。解析不受影响（`%%#*` 截断），纯可读性退化，
  但每写一次就固定一次
- **修复**：重写行时对注释组做缩进归一（非空且不以空白开头则补两格）；
  夹具实测：已粘住的行一次写入即恢复 `stats: false  # 注释`，原对齐行保持不变
- **验证口径**：本地夹具 + 服务器静态门禁 202/202；顺带记录：验证服务器
  `~/.config/fusionbox/config.yaml` 曾出现 `stats: true`（默认应为 false），
  系回归期间某测试写真实 HOME 所致，已用 `fusionbox privacy off` 恢复默认关闭，
  污染源待定位（疑为 tmux 回归窗口的未隔离用例）——列入后续观察

## v1.43.8 快捷命令守卫：悬空 fb/FB 软链自动重建

- **缺陷来源**：验证服务器上用户实测敲 `fb` 得到 command not found——排查发现宿主机
  残留两条悬空软链 `/usr/local/bin/{fb,FB} -> /tmp/fusionbox-install-*/installed/fusion.sh`，
  系完整套件的安装器测试在宿主机运行时创建（测试清理了临时目录但没清理全局软链）。
  随后的正式安装被 `deploy.sh` 的"外部同名命令不覆盖"守卫挡住：守卫对 `-L` 为真的
  链接一律跳过，分不清"别人的命令"和"本程序遗留的断链"
- **修复**（`src/lib/deploy.sh` 快捷命令守卫）：悬空软链（`-L` 为真且 `-e` 为假，即目标
  已不存在）没有任何保留价值，视同未占用、`ln -sfn` 重建为本程序快捷命令，并打印
  `Replacing dangling shortcut` 英文诊断（沿用 deploy.sh 既有英文诊断语气，不新增
  语言包键）；正常文件与有效的他人软链仍一律不碰
- **门禁 201→202**：新增断言 i——悬空软链重建分支存在（静态 grep）
- **验证口径**：容器实测——安装 v1.43.7 → 手工把 fb 断链指向 /tmp/dead → 以新树重装
  （走"既有主体"部署路径）→ 软链重建为 /etc/fusionbox/fusion.sh 且 `fb version` 正常；
  服务器静态门禁 **202/202**；本地 Windows 口径 197/4。附带说明：安装器测试泄漏全局
  软链的问题由此守卫自愈（每次重装自动清理断链），测试侧无需额外清理

## v1.43.7 终审跟进：上游 URL 存活巡检、卸载收尾、文档口径、完整回归补跑

- **上游 URL 存活巡检（P2）**：新增 `scripts/upstream_url_audit.py`——从双语语言包与
  install.sh 提取全部第三方 URL（当前 **21 个**，基线下限 15，防止提取口径悄悄坏掉），
  GET 跟随重定向逐个探活（超时 15s、瞬时错误重试 1 次），任一不可达即失败。
  `--list` 离线提取模式供快闸门使用——run_checks 遵守"无 root、无 Docker、无网络"的
  设计承诺，探活本身只在 GitHub Actions（海外出口）联网执行；CNB 出口对部分域名
  不稳定，有意不接入并在 `.cnb.yml` 注明原因。基线实测：验证服务器 21/21 全部 200。
  `src/modules/` 内的工具类 URL（宝塔/1Panel/reinstall 等）暂不纳入——部分域名按地域
  可达性波动大，会产生假红，待有分位观测再议
- **卸载收尾（P2）**：`self_uninstall` 末尾 `rmdir` 收掉只剩空壳的主体目录
  （`/etc/fusionbox` 与其 `configs/`，目录非空则保留、不碰用户数据）；容器实测卸载后
  主体目录不再残留
- **文档口径（P2）**：README 安装命令注明"命令本身需要系统已带 curl 或 wget"（裸系统
  上 `bash <(curl 失败)` 会静默退出 0 的通病，文档明示前提）；「当前真机口径（v1.43.0）」
  改为「历史基线（v1.43.0）」并指向当前静态门禁口径行，消除评估者对版本基线的误读
- **验收欠账清偿 + 完整回归连抓三个问题**：服务器补跑完整套件（bash 229 项 + Python
  764 项），①外部引用策略检查（刻意的品牌隔离设计，快闸门 201 项不含此项）当场抓到
  v1.43.6 的 CHANGELOG 违规提及同类工具箱项目名——按策略改写为"同类聚合工具箱"，
  未给白名单开口子；②受管应用市场夹具 19 项失败定位为环境缺件（新验证服务器装
  docker.io 未带 compose v2 插件，安装 docker-compose-v2 后归零，非代码回归）；
  ③安装器测试抓到真行为缺陷——curl 不可用（CI 与断网系统常见场景）且探针误判在线时，
  全部下载路径失败后会直接退出而不回落本地安装；现下载链在 main/镜像全失败且本地树
  存在时回落 `_do_local_install`，另将"GitHub 不可达 + 本地树存在"的分支改为本地优先
  （与镜像引导文档口径一致，引导装出的已校验 tarball 不再二次下载）。另一条署名类
  报警为会话导出文件混入服务器副本所致（副本无 .git 时策略按目录扫描），已清理
- **门禁 200→201**：新增断言 h——URL 巡检脚本离线提取口径正常（`--list`）+ 已接线
  GitHub 流水线（release.yml 含探活步骤）
- **验证口径**：验证服务器（Ubuntu 24.04）：完整套件零失败（覆盖 v1.43.4-6 全部改动）、
  静态门禁 **201/201**、在线 URL 探活 21/21 存活、容器实测卸载后主体目录清空；
  本地 Windows 口径 197/4（fcntl 链 + 3 个 docker 消息检查为平台伪影）

## v1.43.6 系统一键重装（DD）：集成 bin456789/reinstall，从严安全边界

- **背景**：同类聚合工具箱对标分析（2026-09-25）后，维护者拍板集成 DD 重装能力。上游选用
  [bin456789/reinstall](https://github.com/bin456789/reinstall)：13.3k 星、GPL-3.0、
  2026-09 仍在持续维护（对比同类聚合工具箱普遍 2023-12 后已停更）；FB 此前审计的结论是
  "DD 不可回滚、不建议集成"，维护者以产品决策推翻，集成时把安全边界做到最严
- **实现**（`src/modules/system.sh` 新增 `system_reinstall`，分发位 `system reinstall`，
  工具菜单第 12 项）：
  - **TTY 门禁**：`[[ ! -t 0 ]]` 直接拒绝（exit 2）——整盘销毁级操作不进脚本/CI 路径，
    与"菜单只在交互终端出现"的项目原则一致
  - **虚拟化守卫**：`systemd-detect-virt` 检测，openvz/lxc/lxc-libvirt/systemd-nspawn/
    docker/podman 直接拒绝（与上游 README 的不支持清单一致）
  - **三重确认**：风险告知（数据全毁/不可回滚/失联需 VNC 救砖）→ confirm y/N →
    输入 YES → 最终确认再输 YES
  - **目标选择**：debian 12/13、ubuntu 22.04/24.04、alpine 3.22、自定义 DD 镜像 URL
    （`dd --img`，正则校验 https 前缀）；DD 模式跳过密码/端口交互——上游的
    `--password` 在 DD 模式仅用于安装期观察日志，目标系统凭据由镜像自带
  - **密码**：可手输（二次确认一致）或回车自动生成 20 位强密码（复用 G22 的
    `_genpass_raw`，仅 A-Za-z0-9 避免上游 SSH 配置歧义），明文只展示一次
  - **双源下载**：GitHub raw → CNB `-/git/raw/`（用户提供的国内源，实测返回真实
    shell 内容而非软 404——CNB raw 可用性与仓库配置有关，FusionBox 自家仓库的
    `-/raw/` 仍是软 404）；展示下载文件 SHA256 指纹，**不锁定上游版本**（滚动发布，
    指纹每次执行前展示，诚实口径）
  - **执行后**：写入引导成功才提示重启（y/N），记录日志（密码脱敏）；上游脚本
    失败则提示未做任何更改可重试
- **i18n**：新增 MSG_SYS_2170-2201 共 32 键（中英逐键对等），语言包 3250→**3282**；
  EN 包文案严格避开 CJK 标点（破折号等会触发双语闸门残留检查）
- **门禁 199→200**：新增断言 g——重装功能存在（函数 + TTY 门禁 + 虚拟化检测 +
  上游 URL + CNB 源五项静态 grep）
- **验证口径（诚实边界：重装主流程会抹盘，无法在任何测试环境安全实测）**：
  容器实测虚拟化守卫拒绝路径（docker 被拒）、非 TTY 拒绝路径（exit 2）、双源下载
  可达（CNB 源返回真实脚本内容）、上游 README 的 CLI/环境要求逐项核对；本地套件
  与服务器静态门禁全绿；真机重装效果以上游仓库自身的测试与 13k+ 用户实践背书

## v1.43.5 更新检查镜像后备：fusionbox update 在 GitHub 不可达时自动改走 CNB 镜像

- **背景**：v1.43.4 给安装器加了 CNB 镜像后备，但更新路径（`fusionbox update` /
  `self_update_cron`）仍只走 GitHub——屏蔽 GitHub 的容器实测确认更新会失败。本轮补齐：
  更新与安装共用同一套镜像常量（`FUSION_MIRROR`，默认 CNB，环境变量可覆盖）
- **实现**：`fusion.sh` 新增 `_update_from_mirror`——307 Location 匿名发现最新 tag
  （与 install.sh 同一机制），Release 资产 + SHA256SUMS 下载并同源校验，产物写入
  与 GitHub 路径相同的临时文件名，通过校验后并入既有"已校验 Release 包"安装分支
  （archive_root=FusionBox、tag 记录、版本比较、`_update_show_notes` 全部复用）。
  **静默尝试**：不打印提示、不新增语言包键——更新由运行中的旧版 fusion.sh 执行，
  新增键会在"新 fusion.sh + 旧语言包"窗口打印裸键名，复用既有键无此问题
- **避免整包空下载**：镜像最新版与当前版本一致时（cron 定时更新的常态），提前返回
  "已是最新"（复用 `MSG_MAIN_0008`），不下载 tarball；镜像落后于运行版本的极端情形
  由既有的 `_version_is_newer` 降级保护兜底（warn 后拒绝）
- **回落顺序**：GitHub Release →（不可达）CNB 镜像 Release →（也失败）main 分支快照
  （无校验，沿用既有 MSG_MAIN_0012/0013 提示）→ 失败报错
- **门禁 198→199**：新增断言——更新检查镜像后备存在（`_update_from_mirror` +
  `FUSION_MIRROR` 静态 grep）
- **验证口径**：屏蔽 GitHub 的裸容器实测：v1.43.4 经镜像装出（安装镜像后备）→
  以新 fusion.sh 覆盖运行侧（version.txt 保持 1.43.4 模拟"已装旧版"）→
  `fusionbox update` 静默走镜像发现 v1.43.5 → 下载 + SHA256 校验 → 升级成功且
  升级说明打印；同版本场景提前返回不下载；镜像与 GitHub 资产 sha256 双端一致；
  静态门禁服务器 **199/199**

## v1.43.4 审计跟进：安装镜像后备、FUSION_LANG 优先级、日志静默降级、文档勘误

- **安装镜像后备（P1）**：实测发现 CNB 匿名 `-/raw/` 与 `-/archive/` 返回的是 HTTP 200 的
  **软 404 HTML 页**（Content-Type: text/html，不能凭状态码判断可用性），只有 Release 资产
  真实可用且与 GitHub 逐字节一致（`FusionBox-v1.43.3.tar.gz` sha256 双端均为 `f1c9168e…`），
  `-/releases/latest` 以 307 Location 匿名暴露最新 tag。install.sh 据此新增 `_download_mirror`
  （默认 `https://cnb.cool/code_free/FusionBox`，环境变量 `FUSION_MIRROR` 可覆盖）：
  GitHub 探测失败时先探测镜像主机（bash 内建 `/dev/tcp`，裸系统无 curl/wget 也能判），
  可达则照常补依赖（系统源不经 GitHub）后走镜像 Release 下载并过 SHA256SUMS 校验；
  GitHub 可达但 Release 下载/校验失败时同样回落镜像。校验逻辑抽取为 `_verify_downloaded`
  两条路径共用。新增 `MSG_INST_0035`，语言包 3249→3250，install.sh 内置表同步。
  README 双语「30 秒上手」各补一个纯镜像手动安装 `<details>` 块（4 行：latest 发现 →
  资产+SUMS 下载 → `sha256sum -c` → 解包跑 install.sh，GitHub 被屏时走本地安装路径）
- **FUSION_LANG 优先级（P1）**：`common.sh::_load_config` 原先 env 先设、config 后覆盖，
  而安装器总会写入 `general.lang`（哪怕值是 `auto`），导致 docs/i18n.md 承诺的
  `FUSION_LANG=en` 单次覆盖在**所有已安装系统上永远无效**（真机夹具复现：config=auto +
  env=en 输出仍中文）。改为显式配置 > 环境变量 > `auto`（跟随 `$LANG`）——`auto` 语义
  即"尚未选择"，环境变量可打破平局，显式选择不被翻转
- **日志静默降级（P2）**：HOME 不可写（如容器内 nobody）时 `_init_log` 的 `mkdir` 报错 +
  每条 `_log_write` 的 append 报错会污染帮助输出（真机实测 4 行 stderr）。现 `mkdir`
  失败置 `F_LOG_OK=0` 静默停用，`_log_write` 加守卫与 `2>/dev/null`；正常路径日志行为不变
- **文档勘误（P1）**：README 双语"完整 Docker 卸载尚未实现"为过期假话——
  `panels_docker_uninstall`（c5280aa，G30 起）是停删容器、清镜像/卷/网络、禁服务、
  四类包管理器卸包、数据可选擦除、验证 docker 消失的完整实现，同文件命令参考也早已
  列出 `fusionbox panels docker uninstall`；按实际能力订正双语各一处
- **README.en 净化（P2）**：品牌名改官方英文（宝塔→BT Panel、哪吒监控→Nezha monitoring、
  棉花云→Mianhua Cloud，与 `src/i18n/en.sh` 既有译法一致），命令占位符改英文
  （`<名称>`→`<name>`、`<端口>`→`<port>`、`<关键词>`→`<keyword>`、`<应用>`→`<app>`），
  正文中文残留清零；双语闸门 `CJK_ALLOW` 白名单清空，命令与行内代码比对引入
  **占位符归一化**（`<...>` → `<#>` 后比对，两边可各用目标语言书写占位符，其余仍逐字）；
  负向测试复跑：删 EN 命令、命令本体错字仍被抓住，占位符翻译正确放行
- **依赖安装自动重试**：真机 Ubuntu 24.04 裸容器实测撞上 security 池与索引瞬时不同步
  （`libcurl4t64 ... 404 Not Found`，apt 自身提示 "maybe run apt-get update"），而 `set -e`
  让整个安装以 RC=100 裸死、无任何提示。现各包管理器分支在首次安装失败后
  `_ensure_dep_index --force` 强制重刷索引并重试一次，仍失败才经既有 `MSG_INST_0016`
  报错退出；`_ensure_dep_index` 增加 `--force` 绕过一次性守卫
- **门禁 193→198**：新增 5 断言——FUSION_LANG 打破 auto（夹具 config + env 断言
  `F_LANG`）、显式 config 仍优先于 env、日志静默降级（HOME 指向普通文件触发 mkdir 失败）、
  安装器镜像后备存在（静态 grep）、依赖安装失败自动重试（静态 grep）；run_checks.sh 顶部
  加 Windows 环境提示（自动 `PYTHONUTF8=1`；fcntl 类检查假红以 Linux 为准）；
  tests/README.md（不入库）记录 Linux-only 口径、WindowsApps python3 stub 陷阱与假红清单
- **版本计数同步**：README 双语静态门禁当前口径改 **197 / 197**（历史记录保留 193），
  双语「双语口径」键数 3249→3250，index.html `data-fact="i18n_keys"` 同步（site_facts
  棘轮强制）
- **验证口径**：新验证服务器（Ubuntu 24.04，Docker 隔离）：Ubuntu 22.04 裸容器三条安装
  路径（GitHub 正常 / `/etc/hosts` 屏蔽 GitHub 后自动镜像 / 分支树本地离线安装）+
  24.04 裸容器真机安装（当场抓到并修复上述依赖 404）+ 注入一次性失败的 apt-get 包装器
  确证重试路径；`FUSION_LANG` 夹具矩阵（auto+en→en、en+zh_CN→en）与 nobody 帮助
  stderr=0 实测；1.43.3→1.43.4 端到端升级并确认升级说明通道首次以新版格式可见；
  静态门禁服务器 **198/198**

## v1.43.3 安装体验与面板清单：默认中文、装完进主菜单、fb/FB 快捷命令、1Panel 进 Aapanel 出

- **安装器语言默认值（PR #39）**：`install.sh` 原为 `case "${FUSION_LANG:-${LANG:-en}}"` 且只认
  `zh*`，而云镜像常见 `C.UTF-8` 或非登录 shell 无 `LANG`，导致安装全程英文、装完的菜单却是
  中文。现与运行时 `src/lib/i18n.sh::_i18n_resolve_auto` 同规则：只有显式 `en*` 用英文，其余一律
  中文；`FUSION_LANG` 可显式覆盖
- **装完进主菜单（PR #39）**：交互式（stdin 与 stdout 均为 tty）时 `exec /usr/local/bin/fusionbox`
  （无参数即主菜单）；`curl | bash` 时 `-t 0` 为假，仍走原用法提示分支，不会把脚本剩余内容当
  菜单输入吃掉。新增 `MSG_INST_0034`，并**同时写入 install.sh 内置表**——新安装脚本会配到旧
  发布包（v1.43.2 的语言包无此键），只靠语言包会打印裸键名
- **面板清单（PR #40）**：新增 `panels_1panel`（官方 `resource.fit2cloud.com/1panel/package/v2/quick_start.sh`，
  实测 200/2782B），移除 Aapanel 的函数、`aa|aapanel` 分发、菜单项与 help 行；语言包 0627-0630
  四个键原位改写成 1Panel 语义，故键数不变、菜单编号不变。宝塔安装把安装码作为参数传给官方
  脚本（用户给出的命令前半段 curl/wget 回退 `_download` 已实现，且它落临时文件而非当前目录，
  故保留 `_download`）。**该安装码随公开仓库发布，等于对所有访客公布**，是否需要改法待维护者定
- **快捷命令 fb / FB（PR #41）**：与 `fusionbox` 同是指向 `/etc/fusionbox/fusion.sh` 的软链接，创建点
  在 `fusion_deploy` 提交之后——安装（传 bin）与更新（不传 bin，回退到 `/usr/local/bin/fusionbox`
  同目录）两条路径都补齐。**但 `self_update` 原先 `source "$FUSION_BASE/src/lib/deploy.sh"` 加载的是
  机器上旧版那份 deploy.sh**（尽管它已校验过新下载的那份存在、非软链、包体哈希正确），
  于是 deploy.sh 里的新动作要再下一次更新才落地——真机升级 v1.43.2→v1.43.3 实测确认 `fb`/`FB`
  未被创建。现改为 `bash -n` 后加载刚下载的那份；已存在且非本脚本所建的链接只提示不覆盖；`self_uninstall` 对称删除。
  提示沿用 `deploy.sh` 既有英文诊断语气，未新增语言包键
- **升级说明通道（PR #38）**：新增 `docs/release-notes.md`，`fusion.sh` 的升级提示与
  CNB 的 `descriptionFromFile` 都改指它；GitHub 每次 push/PR 的版本一致性步与 CNB 的 validate-version
  都要求"顶部小节版本 == version.txt"，即升版本号却不写使用者说明会让闸门变红。
  **生效时点纠正**：发布 v1.43.3 后端到端实测发现，升级提示是由"正在运行的旧版 fusion.sh"打印的，
  所以 1.43.2 → 1.43.3 这次更新输出的仍是 CHANGELOG 原文；新通道从 1.43.3 → 下一版起才生效。
  原先写"本版首次生效"是错的
- **描述修正**：`MSG_NET_0152` 原名"TCP 重传｜统计 TCP 重传率"，与 `ibsgss/TcpQuality` 实际行为
  （全国三网节点 TCP 质量探测、输出带宽与链路质量）不符，已改准。另核实 `LloydAsp/NodeQuality`
  与 `ibsgss/TcpQuality` 早已在评测矩阵内（`MSG_NET_0148` / `MSG_NET_0152`，URL 与两仓库 README 的
  官方命令逐字一致），无需新增
- **验证口径**：真机（Ubuntu 22.04 / Docker 29.8.1 / nginx 1.18.0）在隔离 base 目录跑真实
  `fusion_deploy` 验证软链接三种情形（外部同名命令不覆盖、正常建链、更新路径建链）并实跑
  `fb version` / `FB version`；四个外部 URL 实测可达；CI 静态闸门（语法、Python 产物、i18n 3249 键
  逐键对等、README 双语同步含注释闭合断言、主页数字派生、端口与凭据棘轮、版本一致性含
  发版说明检查）全绿。
  **发布后补跑（2026-09-24）**：在验证服务器跑了 `tests/run_checks.sh` 与 `tests/comprehensive_test.sh`，
  结果 **193/193 通过、完整回归 RC=0**。这一跑当场抓到 3 个由前几轮改动造成的陈旧检查——函数改名后
  按名字抽取落空、POSIX 字符类 `[[:space:]]` 被 bashism 判据误伤、引用策略白名单未含新增的
  `README.en.md`——均已修正并复跑至全绿。因 `tests/` 不入库，这些修复只存在于本机与验证服务器。
  本节原先的"未重跑"仅指发布前那一刻，现予订正

## v1.43.2 安全加固：遥测 Worker 收口、交付编排端口与凭据棘轮、6 个面板默认只绑本机

外部扫描结果逐条独立复核后的修复；判级与机理以本条为准，其中两处扫描结论属夸大或影响面写错，已注明。

- **遥测 Worker**（`telemetry-worker/src/index.ts`）：`readBody()` 原为 `await request.arrayBuffer()` 全量缓冲后再判 4096 字节上限，且 `Content-Length` 头检在分块传输与 HTTP/2（无该头）下被整体跳过——现改为按块累计、越限立即取消流。测试用一条 1 MiB 无 `Content-Length` 的流断言"只读过上限一块就停"，旧实现下实测吸完 1056768 字节才拒绝
- **写入端点不再对浏览器开放跨域**：原先所有响应带 `Access-Control-Allow-Origin: *` 且 `Allow-Methods` 含 POST，配合 `/v1/event` 无鉴权，任意网页可借访客出口 IP 消耗其 source 限流额度并伪造遥测。通配 CORS 现只保留 `/v1/public/summary`、`/v1/public/badge` 两个只读端点，`/v1/event` 见 `Origin` 请求头即 403（采集端是 curl，不发该头）；`version` 数值段由无界 `\d+` 改为 `\d{1,10}`，避免它成为可被撑到请求体上限的 D1 主键片段。D1 表的保留/清理策略是数据口径决定，本轮有意未做
- **`templates/docker/monitoring.yml`**：Grafana 管理员口令原为内置字面量 `fusionbox`，现改 `${GRAFANA_ADMIN_PASSWORD:?}`（缺失即启动前失败，不回落默认口令）并关闭 Grafana 自助注册；Prometheus 与 Grafana 端口改绑 `127.0.0.1`，与托管应用层 `src/lib/market_apps.py:207` 的渲染口径一致。扫描报告称 node-exporter 同样暴露属夸大——该服务无 `ports` 段
- **`web` 模块生成的 nginx 配置**：站点、反向代理 HTTPS 块、ACME 托管 TLS 块补 `X-Content-Type-Options` / `X-Frame-Options` / `Referrer-Policy`；`web_firewall` 注入集与 `templates/nginx/fusionbox.conf` 去掉已废弃的 `X-XSS-Protection`。HSTS 与 CSP 有意不自动下发并在产物内留注：前者一旦下发，证书失效时浏览器仍强制 HTTPS，用户没有临时回退余地；后者对未知应用会直接打断第三方脚本。扫描报告称 `fusionbox.conf` 缺头会"传播到所有 vhost"不准确——全仓无任何代码安装或 include 该文件，它是给人手工 include 的模板
- **6 个一键部署默认只绑本机**：判据是"首个访问者能否拿到管理员或完成初始化"。改：Halo（初始化向导）、KodExplorer（默认账号）、LinkStack（管理面板）、Uptime Kuma（首个访问者即管理员）、Vaultwarden（明文 HTTP 上的密码管理器，同时 `SIGNUPS_ALLOWED` 默认 false）、Memos（首个注册者即所有者）。保持对外并注明理由的 10 处：WordPress / Typecho / Discuz / Nextcloud / Flarum / 苹果 CMS 属对外站点且各有真实认证，Emby / Jellyfin 的正常用法是局域网内设备连媒体库，Alist 的随机管理员口令只出现在服务端日志，IT-Tools 是无状态纯前端工具箱
- **新断言**：`scripts/deploy_exposure_audit.py` 要求交付的 compose 中每个已发布端口要么绑回环、要么就地注明 `# fb-expose: <理由>`，口令类环境变量必须运行时取值否则注明 `# fb-cred-ok: <理由>`；已接入 `.cnb.yml` 的 `&ci-stages`（push 与 pull_request 同源）与 GitHub syntax job。扫描器只报出 1 处裸端口，该断言在仓库内定位到 **25 处**（`web.sh` 17、`cluster.sh` 5、`panels.sh` 1、`nginx-proxy.yml` 2），至此全部显式表态
- **缺陷修复（苹果 CMS）**：`_deploy_apple_cms` 写完主编排并 `chmod` 后，又无条件用"fallback：若专用镜像不可用"的编排覆盖同一个文件，而代码里没有任何条件判断——`maccms` 镜像从未生效，部署出来的始终是空 docroot 的 `php:8.1-apache`。现改为仅当 `docker compose up -d` 失败才 `down` 后写入回落编排重启。以 docker 桩实测四条路径确认差异
- **文档闸门缺陷修复**：README 与 README.en 的发布槽位在 v1.43.1 发布时丢了闭合符，导致从"最近更新"起整篇正文被当作 HTML 注释（GitHub 渲染时"命令参考"及其后内容全部消失）。已闭合，并给 `scripts/docs_readme_gate.py` 加"注释必须成对、且发布槽位之后不得残留未闭合注释"的断言——双语闸门当时未报，是因为两个文件同病，结构对比自然相等
- **验证口径**：遥测 Worker 套件 8/8 + `tsc --noEmit` 干净；静态闸门本地全绿（i18n 3248 键逐键对等、README 双语同步、主页数字派生、端口与凭据棘轮、语法与 Python 产物）。**本轮未重跑真机验收**：端口绑定与 nginx 配置变更需在验证服务器确认，环境限制未变（真实 OCI 实例、TG bot token、真机关机分支）

## v1.43.1 修补：应用市场最后一条硬编码文案 + 审计器补数据数组棘轮

- `src/modules/market.sh` 的 `MARKET_APPS` 里，`"utility:Warp:cloudflare-warp:Cloudflare WARP VPN"`
  是 75 条中唯一一条硬编码（其余 74 条均为 `$(L MSG_MARKET_xxxx)`），中文模式下这一行的说明会显示英文
- 已改为键式取值：新增 `MSG_MARKET_0429`，中文包补中文说明、英文包保留原英文文案不改写；
  语言包由 **3247 键 → 3248 键**，中英仍逐键对等
- **为什么之前没被发现**：v1.43.0 的「全仓未抽取归零」结论本身没错，但 `scripts/i18n_audit.py --coverage`
  只扫描 `msg/echo/printf` 等文案出口，**不检查数据数组里的字面量**，所以这类漏网条目不会让审计变红。
  本条不改写 v1.43.0 的历史记录，只在此补记实际缺口。
- **已给审计器补上这条盲区**：`scripts/i18n_audit.py` 新增数据数组检查——`MARKET_APPS` /
  `SYSTEM_TZ_PRESETS` / `PANELS_DOCKER_MIRRORS` / `CLUSTER_TASKS` / `NETWORK_BENCH_ITEMS`
  这 5 个约定全量键式的数组，出现任何字面量条目即失败（**与语种无关**，漏网的正是纯英文条目）；
  另加兜底规则：任何数组条目含中文且未走语言包一律失败。标识符型数组
  （`P_PROTOCOLS` 的 `"VLESS-TCP" "vless" "tcp"`、`CLUSTER_GAMES` 的纯 ASCII 条目）不受影响
- **同批交付**：`README.en.md` 全文英译与 `scripts/docs_readme_gate.py`（中英结构/命令/链接/锚点同步闸门）、`scripts/site_facts.py`（主页数字派生校验）一并接入 GitHub 与 CNB 两条流水线；主页数字改由源码派生，不再手打
- **验证口径**：本版只动文案与工具链，未重跑真机验收；真机口径沿用 v1.43.0 的 Ubuntu 22.04 结果（闸门 193/193、完整套件 bash 229 + Python 764 项）


## v1.43.0 双语支持第二批：模块层 100% 双语（全仓文案收口）

- **9 个模块全部双语化**：system / web / panels / cluster / network / market / workspace /
  proxy / warp；语言包从 290 键扩到 **3247 键**，中英两套**逐键对等**（键集合、占位符数量与顺序
  由 `tests/test_i18n.py` 与 `run_checks.sh` 第 22 节强制）
- **抽取器覆盖全部文案出口**（不再只认 `msg/echo/printf`）：
  - 交互与守卫：`read -p`、`confirm`、`read_input`、`select_option`、
    `_fb_user_read_password`、`_require_python3/_docker/_docker_compose`、`shutdown -h +5`
  - 日志：`_log_write`
  - 变量赋值：`local status="${F_RED}离线${F_RESET}"`、`note="[FusionBox] 流量告警：…"`
  - 数据表：应用市场目录（74 条 `分类:名称:包:描述`）、VPS 评测矩阵（13 条
    `名称|分类|说明|URL|模式`）、时区预设（29 条）、Docker 镜像源、集群任务表
  - 值表达式：`${x:-默认}` / `${#arr[@]}` / `${arr[$i]}` / `$((算术))` / `$(命令)` / `$1`
    一律**整体作为参数透传**（同一行内求值时机与结果等价，语言包里因此不留变量）
- **全仓未抽取文案归零**：`scripts/i18n_audit.py --coverage` 逐文件均为 0；
  `run_checks.sh` 第 22 节由「核心层」升级为「全仓」强制——新增的中文字面量出口会让闸门直接变红
- **顺带修掉一个真实产品缺陷**：`_env_backup` 两次调用 `date`（秒级精度），跨秒时返回给调用方的
  备份路径与实际落盘文件名不一致，`system env edit` 的「编辑失败自动恢复」会**静默失效**；
  现改为一次取时间戳，并补回归测试（mock date 复现跨秒场景）
- 语言包取值统一做 shell 转义（`\`、`"`、`$`、反引号），避免 `.` 加载时被二次展开
- 修掉 here-string（`<<<`）被误判为 heredoc、以及 `printf` 跨行格式串被跳过的两个抽取器缺陷
- **仓库策略**：测试资产不再入库——`tests/` 进 `.gitignore`（本地与验证服务器保留完整测试），
  CI 收敛为静态检查（语法 / Python 产物 / i18n 契约审计 / 版本一致性）；发布包口径不变
  （`.gitattributes` 的 `export-ignore` 一直保证 tar.gz 不含测试）

- 实测（真机，逐字节对比 v1.42.0）：中文输出**完全一致**；英文模式下 9 个模块的帮助、
  菜单与入口输出 **0 中文**

## v1.42.0 双语支持第一批：核心层 100% 双语 + 语言切换命令

- i18n 核心独立为 `src/lib/i18n.sh`：两套**地位对等**的完整语言包
  （`src/i18n/zh_CN.sh` / `en.sh`，各 290 键），按当前语言取值、缺键回落另一语言
  并登记缺失；颜色与变量一律作为参数传入，语言包内不含转义码
- 新增 `fusionbox lang [zh_CN|en|auto]`：查看/切换界面语言（写入
  `config.yaml` 的 `general.lang`，非 root 可查看）；`FUSION_LANG` 仍可单次覆盖
- **核心层完成**：主菜单、全局帮助、通用提示（暂停/确认/选择）、依赖守卫、
  卸载流程、安装器全部走语言包；`fusionbox help` 新增 `lang` 一行
- **顺带修掉脚本化缺陷**：只读命令在非交互场景不再卡在「按 Enter 键继续...」
  （`pause` 在 stdin 非 TTY 时立即返回），管道与 CI 可直接消费输出
- 工具与门禁：`scripts/i18n_extract.py`（抽取/改写，带两条防丢变量自检）、
  `scripts/i18n_audit.py`（键与占位符一致性、英文包无中文、覆盖进度、安装器内置表漂移）、
  `tests/test_i18n.py`（21 项契约测试）、`run_checks.sh` 第 22 节
- 实测（全新 Ubuntu 22.04，逐字节对比 v1.41.0）：中文模式输出**完全一致**（仅新增 lang 帮助行）；
  英文模式 `help` / `version` / `status` / `privacy` / 主菜单 **0 中文**
- 模块层待续：system(911) / web(578) / panels(298) / cluster(230) / network(120) /
  market(110) / workspace(98) / proxy(93) / warp(76) 共约 2514 条文案，已有工具链，
  按模块分批推进，覆盖计数用棘轮约束只增不减

## v1.41.0 Cloudflare 联动真实凭据验证与 Global Key 铸造（B4 收口）

- **B4 收口（Cloudflare 半边）**：最小权限 API Token 真实凭据验证完成——`fusionbox-cf-guard` 负载自适应开盾真机 8/8（security_level 真实切到 under_attack + 负载回落恢复基线 + 幂等），`fusionbox-cf-ban` 封禁/解封/幂等真机全过；新增真机验收 `tests/acceptance/cloudflare_guard.sh`（21/21，任何退出路径恢复 security_level 基线并清理测试规则）
- **实测修复**：CF API 会返回 pretty JSON（`"success": true` 冒号带空格），cf-ban/cf-guard 的紧凑格式断言全部改为空白容忍——静态测试抓不到、真机首跑即现形
- **新功能**：Cloudflare 联动配置支持直接粘贴 Global API Key——自动列出账户 Zone、现场铸造仅限所选 Zone 的最小权限 Token（Zone Settings + Firewall Services，14 天有效期），Global Key 本身绝不落盘；真实 Key 端到端验证通过（铸造 → verify active → 读取 security_level）
- **TG 半边维持**：`system notify` 真实发送验证仍需 bot token，凭据缺失时显式拒绝的姿势保持不变

- B4 收口（Cloudflare 半边）：用户提供 Global API Key 后，按 roadmap 建议
  现场铸造仅限测试 Zone（endgo.top）的最小权限 API Token
  （Zone Read + Zone Settings Read/Write + Firewall Services Write，14 天
  有效期），Global Key 本身不落盘
- 真机验收 `tests/acceptance/cloudflare_guard.sh`（21/21，不进 CI）：
  Token verify、security_level 基线、缺凭据显式拒绝（conf 缺失/Token 缺失/
  非法 IP 三路全部退出 1）、封禁 → API 侧确认 → 幂等 → 解封 → 确认消失、
  cf-guard 高负载档真实切到 under_attack + 幂等 + 负载回落恢复基线 medium +
  state 文件断言；任何退出路径恢复 security_level 基线并清理测试规则
  （默认测试 IP 192.0.2.1 TEST-NET-1，绝不误伤真实用户）
- **实测修复（静态测试抓不到）**：CF API 返回 pretty JSON（`"success": true`
  冒号带空格），cf-ban 的 `"success":true`/`"id":"..."` 紧凑断言与 cf 配置
  purge 的同类断言全部改为空白容忍正则；find_rule_id 改 sed 提取
- **新功能**：`web guard → Cloudflare 联动配置` 支持直接粘贴 Global API Key
  （37 位十六进制识别）——验证邮箱 → 列出账户 Zone → 选择 → 现场铸造
  仅限所选 Zone 的最小权限 Token 并写入配置；真实 Key 端到端验证通过
  （菜单驱动 → 铸造 → verify active → 读取 security_level）
- 单测：`test_notifications.py` 新增 cf-ban pretty/compact 双格式矩阵
  （封禁/失败/幂等/解封七场景）与 Global Key 铸造流程（成功 + 失败显式
  拒绝，绝不把 Global Key 写进配置）
- TG 半边维持：`system notify` 真实发送仍待 bot token，凭据缺失显式拒绝

## v1.40.0 应用扩容、harness 设计与真实参数收尾（roadmap 批次 4）

- A6 首批扩容：`vocechat` 入内置目录（digest 固定、单容器 256m、具名卷 data、
  自检端点健康检查），真机验收 `tests/acceptance/market_app_expansion.sh`
  （安装 → HTTP 200 → 卸载保留卷 → reuse-data 重装 → 数据与 HTTP 复核）
- 实测边界（如实记录）：Webtop（linuxserver s6 系列）在 `cap_drop ALL` 下无法
  运行（s6 需要 setuid/setgid），与受管加固模型不兼容；WireGuard 需 NET_ADMIN
  （high_privilege 路径）与雷池（多容器）可行未实施；2FAuth/Nexterm 上游镜像
  源未确认
- A7 设计稿：docs/harness-design.md——容器化、凭据文件化（0600 卷内 + stdin
  输入）、备份默认排除凭据卷、L1–L4 分层验收（L3 真实对话需模型 API 凭据）
- B5 收口：`tests/acceptance/netopt_sysctl.sh`——`system netopt` 真实改值
  （somaxconn 等运行值实测变化）+ 首次应用前快照逐键一致 + 恢复后 11 键与
  基线零漂移；G18/G67 的「真实改参数」缺口就此收口
- A3/A5 判定收口：一键 DD 维持「明确拒绝 + 带外恢复」（roadmap A3 判定）；
  Oracle 三件套在真实 OCI 实例就位前只做「拒绝的姿势」——均为设计决策

## v1.39.0 ACME 两条真机验证路线（Pebble + Let's Encrypt staging）

roadmap 批次 3（P2）：G35/G36/G59 从「部分实现」推进到「真机验证」。

- `web ssl issue/renew` 新增 `--server`（`WEB_ACME_SERVER` env）：覆盖 ACME 目录
  URL，指向 Pebble / Let's Encrypt staging 等非生产服务；必须为 https://
- 自定义 `WEB_ACME_LE_DIR` 时 certbot 的 `--config-dir/--work-dir/--logs-dir`
  整体切换——测试签发绝不污染生产 /etc/letsencrypt
- 保留 TLD 守卫（拒绝 `.invalid/.test/.local/.localhost`）保护生产签发路径；
  显式 server 覆盖时放行，用于测试域名——生产默认行为零变化
- 路线 A `tests/acceptance/acme_pebble.sh`（24/24）：本地 Pebble 容器 +
  `PEBBLE_VA_ALWAYS_VALID=1`（challenge 判定交由路线 B 的真实传输覆盖）——
  真实 certbot 协议链路、SAN/私钥/受管 TLS 装配、Pebble 证书短有效期断言、
  `renew --days 30` 真实触发（指纹变化 + nginx 重载）、不可达目录 URL 失败后
  无证书且 challenge 配置回滚
- 路线 B `tests/acceptance/acme_staging.sh`（16/16）：`<公网IP>.sslip.io` +
  Let's Encrypt staging——真实 DNS 解析报告、真实 HTTP-01 传输、真实 CA 签发
  （staging 中间证书）、受管 TLS 启用、DNS 不可解析域失败回滚
- run_checks 新增第 19 节（server 覆盖/放行参数/目录隔离/验收资产静态检查）

验证（Linux 验证服务器 Ubuntu 24.04.5）：闸门 174/174（root 与非 root）；
完整套件零失败；两条 ACME 路线真机全过。生产 LE 目录（非 staging）签发
未验证——同代码路径，但速率限制与真实账号注册不同，如实标注。

## v1.38.0 两主机夹具、真实容器生命周期与跨主机迁移编排

roadmap 批次 2（P1）：B1 真实容器生命周期 + B3 两主机夹具 + A4 跨主机迁移编排（G29，
同时覆盖 G15/G16/G61/G63 的真实条件验证）。

- 新增 `panels docker-migration remote`（`src/lib/docker_migration_remote.py`）：
  目标机环境门禁（python3/docker/守护进程/FusionBox 安装/0700 落地目录）→
  `archive_transfer --kind docker-v1` 校验传输（源包保留）→ 目标机只读 preflight →
  目标机 `restore`（事务化）→ 逐容器健康校验；restore 失败或健康不达标时目标机
  自动 rollback，rollback 也失败则报告事务 ID 与恢复指引；`--dry-run` 不向目标机
  写入任何文件；`--json` 输出单行机器可读摘要（单点上报，无中间行污染）
- 编排只做顺序化，不新写 SSH/传输/恢复机制：复用 `cluster_session.key_options`
  （严格 known_hosts、禁密码、禁 agent）、`archive_transfer.run`、目标机自身的
  `docker_migration.py preflight|restore|rollback`
- 两主机夹具：privileged 容器（ubuntu + sshd + 内嵌 dockerd vfs）扮演第二台主机；
  `cluster_session.run_ssh` 对远端只要求 bash/python3，无物理机依赖；专用临时密钥
  （一次性 ssh-agent 或 `--identity`），不复用生产密钥；容器销毁即回收
- `cluster node-exec|connect` 新增 `--identity`：`run_ssh` 一直支持显式身份，
  CLI 此前未暴露；真机同时确认 OpenSSH 默认身份取自 passwd 而非 $HOME，
  HOME 覆盖对 ssh 无效
- 真机修复 4 个既有缺陷（全部只在真实 Docker 上暴露）：
  1) 迁移契约拒绝 `MaskedPaths/ReadonlyPaths`——引擎对每个容器注入默认值
     （且含宿主特定条目），导致任何真实 `docker run` 容器都无法导出；改为纳入
     声明做审计（engine-managed，无 CLI 入口，不可能携带用户意图），契约升为 2
  2) `docker ps -aq` 返回截断的 12 位 ID，与 64 位选中 ID 比对恒假——
     「拓扑一致性」校验在真实 Docker 上从未生效；补 `--no-trunc`
  3) 跨镜像存储后端镜像 ID 不可移植：containerd snapshotter 以 manifest digest
     为镜像 ID，经典存储以 config digest 为 ID，`docker load` 不保留
     RepoDigests——加载校验改为以声明 RepoTags + 离线包完整性为准，
     create 用原始 `image_reference`（tag）而非引擎特定 ID
  4) 架构命名不一致：`docker info` 报 x86_64/aarch64，镜像 inspect 报
     amd64/arm64，preflight 的 OS/架构比较恒假；加归一映射
- restore 失败原因写入 journal（`error` 字段）——此前 `from None` 吞掉底层异常，
  目标机失败不可诊断；编排失败时读取并展示 journal 错误与最近 stderr
- compose-backup 的市场集成确认：market install 即以 `fusionbox-compose-v1`
  登记，卸载删除登记；restore 语义为「向已重建项目灌回数据」而非从零引导，
  已在验收脚本中如实覆盖
- 新增真机验收（不进 CI，需 root/Docker/网络，可一键重放）：
  `tests/acceptance/two_host.sh` **29/29**（登记/信任/出站/批量/归档往返/
  dry-run 零写入/门禁拒绝/完整迁移/preflight 冲突不波及健康状态/中断回滚清零），
  `tests/acceptance/container_lifecycle.sh` **17/17**（真实 HTTP 部署/停止启动/
  compose 备份确定性/数据全损后重建并灌回/数据行逐字节复核）
- 新增 `tests/test_docker_migration_remote.py`（15 项进 CI）：门禁拒绝矩阵、
  dry-run 零写入、preflight 拒绝保 target_clean、restore 失败回滚、回滚失败
  要求人工介入、无事务即失败、健康不达标回滚、成功路径与 JSON 单行输出

验证（Linux 验证服务器 Ubuntu 24.04.5 / Docker 29.8.1，目标机 Docker 29.1.3 vfs）：
闸门 `run_checks.sh` 168/168（root 与非 root，新增第 18 节）；完整套件
bash 229 项 + Python 741 项（33 模块）全过、零失败。

## v1.37.1 OpenSSH 候选切换与回滚（带自动恢复）

roadmap 批次 1 的第二半（A2）。此前 `ssh-candidate` 只有 `fetch/verify/build/test/status/clean` —— 能验证候选，不能切换。补上 `switch` 与 `rollback`，并把安全网做成机制而不是叮嘱。

**切换是一个带自动恢复的事务，而不是一次替换**

- **门禁**（全部通过才允许动生产二进制）：候选必须来自已验证源码（GPG 验签记录）、必须有**独立登录**成功记录、候选二进制对**现有生产配置**通过 `sshd -t`、生产 sshd 当前确实在应答（读协议横幅）
- **策略漂移必须显式接受**：比对生产与候选对同一配置的 `sshd -T` 有效值（`Port`/`PermitRootLogin`/`PasswordAuthentication`/`PubkeyAuthentication`/`AuthorizedKeysFile`/`UsePAM`/`Subsystem` 等 12 项），有差异时**默认拒绝**并打印差异，`--accept-config-drift` 才放行——静默改变认证策略比切换失败更糟
- **原子替换**：同目录临时文件 + `fsync` + `rename` + 目录 `fsync`，权限 0755/root，拒绝符号链接路径；备份原二进制到状态目录（0700，记录 SHA-256）
- **生效方式**：`reload` 让 sshd 重新 exec 磁盘上的二进制（现有连接不受影响），而不是重启
- **独立看门狗进程**（`setsid` 脱离）：切换后若生产端口在宽限期内没有应答，**自己把旧二进制放回去并重新加载**，状态记为 `auto-rolled-back`。这是「切换 sshd 会把自己锁在外面」这个风险的机制性答案，而不是让操作者自己承担
- **`rollback`**：手动回到上一份（校验备份摘要，不匹配则拒绝）；已回滚状态下再次回滚直接拒绝——不猜
- `--dry-run`：跑完所有门禁并打印计划，**不碰任何文件**
- `status` 增加切换审计：当前状态、生产二进制是否等于候选/备份、上次切换详情

**真机验证时发现并修掉两个只有真机能暴露的问题**

1. **`sshd -T` 输出格式在 OpenSSH 10.x 变成保留大小写**（`Port 50222`、`PasswordAuthentication no`），而既有 `_candidate_test` 用小写字串比对，于是「独立端口回连」这一步在真实 10.5 构建上必然失败——这段代码此前从未跑过真实产物。改为大小写不敏感比对（比的是有效值，不是某个版本的拼写）。
2. **reload 后立刻探测存在竞态**：`SIGHUP` 触发的 re-exec 有几十到几百毫秒窗口，旧进程已释放监听、新进程尚未绑定。单次探测因此**误判失败并触发一次不必要的回滚**。改为轮询等待（默认 20 秒，可配）。

**验收方式本身也值得说明**：切换事务不在宿主机上做。验证服务器唯一访问路径就是宿主 sshd，按 roadmap 自己的判定，没有带外通道就不该在生产 sshd 上做实验。因此：宿主机跑**真实**的 fetch → GPG 验签 → 构建 → 独立端口回连；把真实产物拷进容器，由容器里的另一个 sshd 扮演「生产 sshd」执行 `switch`/`rollback`，用**真实 SSH 登录 + 远端软件版本**判定是否换了二进制，并断言宿主 `/usr/sbin/sshd` 与配置哈希全程未变。

- `tests/acceptance/openssh_switch.sh`（真机，不进 CI）**32/32 通过**：真实签名获取与验签、真实构建（OpenSSH 10.5p1）、独立端口回连、dry-run 不改文件、策略漂移拒绝、切换后**客户端看到的远端版本就是候选版本**、看门狗复核、手动回滚、三类拒绝路径（非 sshd 文件、符号链接、重复回滚）、宿主未被触碰
- 新增 `tests/test_openssh_switch.py`（13 项，CI 可跑）：事务层测试——门禁、dry-run 不变更、切换、失败自动回滚、看门狗兜底与保留、探测轮询、漂移接受、重复回滚拒绝
- `run_checks.sh` 158/158（root 与非 root）；完整套件 bash 229 项 + Python 725 项（32 模块）全过、零失败

**边界（如实说明）**：`switch` 的实际生效对象在本轮是容器里的 sshd；在宿主机（也就是唯一访问路径）上执行生产切换，需要带外通道（VPS 控制台/救援模式）作为前提——这是 roadmap 对 G20 一贯的判定，本轮没有改变它。源码候选的获取/验签/构建/回连与切换/回滚事务本身均已真机验证。

## v1.37.0 多容器应用：从「只有框架」到「完整生命周期」

roadmap 批次 1 的第一半（A1）。之前多容器「不缺框架、但没人用、也不能维护」：声明式目录与 Compose 生成本就存在，可真正缺的是服务字段白名单、目录里没有任何多服务应用、以及 `update`/`reinstall` 对声明式应用直接拒绝。现在补齐，并配一个真实双服务应用做端到端真机验收。

- **服务字段白名单扩展**：`depends_on` / `shm_size` / `sysctls` / `tmpfs` / `read_only` / `entrypoint`。每一项都是能力，因此每一项都有独立的取值约束，而不是透传给 Docker：
  - `depends_on` 只能引用同一应用内已声明的服务，拒绝自依赖、重复项与**成环**（环会让启动顺序失去定义）
  - `sysctls` 只允许**在这台 Docker 上不加 `--privileged` 真的能生效**的键。白名单来自实测（Docker 29.8.1）：`net.core.somaxconn`、`net.ipv4.ip_local_port_range`、`net.ipv4.tcp_syncookies` 可用；`vm.max_map_count`、`fs.file-max` 被拒。这条实测结论直接决定了一个能力边界：**基于 Elasticsearch 的应用（如 RAGFlow）在本安全模型下无法承载**，已如实写入文档与 roadmap，而不是留一个「理论上支持」的说法
  - `tmpfs` 拒绝相对路径与路径穿越；`shm_size` 复用内存的 `<n>m` 形式；`read_only` 必须是布尔
- **真机踩到并拦下的一个坑**：`entrypoint: ["/bin/sh","-c"]` + `command: ["sleep","600"]` 会被 Docker 拼成一个 argv —— 实际执行的是 `sleep`，`600` 变成 `$0`，容器起来就退出。这不是配置写错那么好发现的问题（pull 成功、容器创建成功、只在运行时静默失败），因此改成**目录校验阶段直接拒绝**，并留下回归断言。
- **`network_mode: bridge` 的语义修正（最关键的修复）**：声明式目录里的 `bridge` 现在表示**应用自己的私有网络**（服务之间用服务 ID 互相解析），不再被写成字面量 `bridge`。此前的写法会把每个服务挂到 Docker 全局默认网桥，服务名互相不可解析 —— 多容器应用连不上自己的数据库，容器反复重启。这个问题只有真机部署才会暴露，静态测试与单服务场景都看不出来。仅 `host` 原样透传，且 host 网络服务不得发布端口。
- **多服务 `update`（事务化、带自动回滚）**：`market managed update <应用> --confirm [--service-image <服务>=<镜像@sha256:…>]`
  - 先按目录计算目标快照，**结构性变更一律拒绝**（服务集合、卷、发布端口、网络模式、binds、devices、socket —— 那属于迁移，不是升级），只允许换镜像
  - 无改动时是明确的 no-op，不会白白重建容器
  - 有改动时是一次事务：先拉齐镜像 → 写私有恢复 journal → 换快照与 Compose → `--wait` 起栈 → 健康门禁；失败则恢复上一份快照与镜像；**两级都失败**才进入 `recovery-required` 并保留 journal，后续变更被拒绝，要求人工介入（不会留下「说不清状态」的中间态）
- **多服务 `reinstall --reuse-data`**：仅从 `uninstalled` 且无容器、且声明的具名卷全都还在时才允许；绝不新建替代卷掩盖数据丢失。
- **`resources()` 反向校验扩展**：新增的每一项能力都会与运行中容器的真实参数比对（网络模式、ShmSize、Sysctls、ReadonlyRootfs、Tmpfs、Entrypoint），任何一项漂移即在 stop/remove/recreate 之前被拒绝。
- **内置目录新增真实应用 `umami`**（网站分析 = 应用 + PostgreSQL 双服务，端口 8090）：用来证明框架不是纸面能力。它的完整生命周期由 `tests/acceptance/market_multicontainer.sh` 在真机上验证。
- **测试**：`tests/test_market_catalog.py` 新增多容器字段校验矩阵（含环、白名单、shell-form entrypoint 守卫、内置 umami 一致性）；`tests/test_market_apps.py` 新增 `ManifestLifecycle`（Compose 生成、host 网络透传、结构性变更拒绝、镜像覆写规则、no-op、成功/失败回滚、双失败保留 journal、reinstall 条件、**逐字段漂移检测**）；`tests/run_checks.sh` 新增第 17 节（不依赖 Docker/root/网络）。
- 真机验收（Linux 验证服务器 Ubuntu 24.04.5，Docker 29.8.1）：`tests/acceptance/market_multicontainer.sh` **34/34 通过** —— 安装后 `db` 先于 `app` 启动、两个容器均 healthy、localhost:8090 真实返回 200、`shm_size` 落地 64 MiB、只暴露声明端口；`update` 无改动为 no-op、真换镜像成功、换成必然起不来的镜像时**失败并自动回滚**（容器回到上一镜像且仍健康、journal 已清除）；新字段在真机上既被正确落地、也能在漂移时被抓到；`uninstall` 保留具名卷，`reinstall --reuse-data` 后**此前写入的数据行仍在**。

## v1.36.6 修掉自造的 CI flake（帮助状态探测）

v1.36.5 的 tag 触发的 CI 通过，**同一提交**由 main 触发的 CI 失败——排查后确认是自己造的 flake，本批修掉。一个 flaky 闸门比没有闸门更糟：它会训练人忽略红灯。

- 根因：`help <模块>` 与 `<模块> help` 的一致性断言直接比对**原始输出**，而帮助末尾的「本机状态」是对宿主机的实时探测。探测用 `timeout 3 docker info --format '{{.ServerVersion}}'`，在负载波动的 runner 上可能一次超时、一次成功，于是两次输出「合法地」不同，断言与真实行为无关地失败。
- 修复分两层，缺一不可：
  - **探测本身更轻、更诚实**：改用 `docker version --format '{{.Server.Version}}'`（不枚举容器/镜像，显著更快，超时窗口内更稳）；超时文案由「已安装，守护进程未运行」改为「已安装（守护进程未响应）」——超时只说明守护进程没在时限内回话，不等于没装，不应替宿主机下结论。
  - **断言只测真正的不变量**：`run_checks.sh` 第 16 节与 `tests/test_help_dispatch.sh` 改为**先归一化状态行再比对**（帮助正文仍逐字节比对），并新增「状态行必须非空」的独立断言，避免归一化把问题一并抹掉。
- 新增 flake 回归夹具（`tests/test_help_dispatch.sh` 1b 节）：给 `PATH` 注入一个第一次调用故意 `sleep 10`（超过 3 秒探测上限）、第二次立刻返回版本号的 docker 垫片，断言**原始输出确实不同**（证明夹具有效）而**归一化后两种写法仍然一致**。这正是 CI 上真实发生过的场景，现在被固定为断言。
- 环境不具备 `timeout` 时该节显式 SKIP 并说明原因，不伪装通过。
- 文档口径同步收紧：README 由「逐字节相同的输出」改为「帮助正文完全相同（末尾状态行是实时探测）」，并加一句说明为什么这一行可能不同。历史版本段落（v1.36.3/v1.36.4 提到的「逐字节一致」）是当时的观测记录，按惯例不改写，以本段为准。
- 验证（Linux 验证服务器 Ubuntu 24.04.5）：`run_checks.sh` **153/153**（root 与非 root）；`test_help_dispatch.sh` **157/157**（含新增夹具）；完整套件 bash **229** 项（42 基础 + 157 帮助/配置 + 30 隐私统计）+ Python 697 项全过、零失败。

## v1.36.5 未完成项清单与过期陈述修正

本批只动文档，不改任何运行时代码。目的是把「还差什么」从一句「后续」变成可执行、可验收的清单。

- 新增 [roadmap.md](roadmap.md)：全部未完成项按四类拆分——**未实现（7 组）/ 环境受限（6 项）/ 明确不做（5 项）/ 有边界（22 项）**。每项给出代码现状（附文件与函数位置）、精确缺口、可执行步骤、可判定的验收口径、依赖与风险；并给出按「一批做完即可独立发布」划分的四个批次。
- 纠正一处长期误判：过去把「真实容器生命周期 / 真实 ACME / 两主机集群」笼统记为受环境限制，复核后确认**其中 5 项的条件现在就能造出来**，不需要新增机器或凭据。
  - 验证服务器 Docker 一直可用（29.8.1 active、13 个镜像、23 GB 空闲），真实容器生命周期可以直接跑；
  - 两主机场景可用容器扮演第二台主机——`cluster_session.run_ssh()` 只用标准 `ssh`、严格 `known_hosts`，远端只要求 bash/python3，**没有对「远端必须是物理机」的依赖**，一个跑 openssh-server 的容器就是合格目标，一次夹具可覆盖 G15/G16/G29/G61/G63 五项；
  - 真实 ACME 有两条路线：本地 Pebble（协议级、无外部依赖）与 Let's Encrypt staging + 含 IP 的公共域名（如 `sslip.io` 形式，真实 CA 与真实 HTTP-01）。
- 澄清一处与文档描述不同的技术现状：多容器应用**不缺框架**——`market_catalog.parse()` 的声明式目录与 `market_apps.manifest_document()` 已能生成并校验多服务 Compose；真正缺的是内置目录 10 个应用全部为单服务形态、以及服务字段白名单缺 `depends_on` / `shm_size` / `sysctls` / `tmpfs` / `read_only` / `entrypoint`、多服务不支持 per-image 覆写。这把该方向的成本从「造框架」改写为「放宽白名单并补校验」。
- 修正 4 行过期陈述（复核时发现文档低估了自身能力，与高估同样有害）：
  - **G12**「SSH 登录通知未实现」→ 实际已实现：`system login-alert install|status|test|uninstall`（PAM `open_session` 钩子 + TG 发送 + 受管状态校验），未验证的只是真实凭据；
  - **G17**「旧归档迁移仍后续」→ 旧归档读取已实现（`archive.py` 的 `legacy_map`），scope 已含 8 项；
  - **G61**「全量 /home 仍后续」→ `home` 早已是可选敏感 scope（逐项确认），剩余的是应用重建与两主机灾备；
  - **G62**「SSH 常驻 attach 模式后续」→ `screen`/`tmux`/`work` 均已有 `attach`，改为待明确语义后收敛为可判定陈述。
- 建议的下一步（见 roadmap 第 6 节）：批次 1 = 多容器应用框架 + OpenSSH `switch`/`rollback`（两者都不依赖真实 OCI、真实 ACME 或第二台机器）；批次 2 = Docker 真机与两主机夹具；批次 3 = ACME 两路；批次 4 = Oracle 三件套与 harness 管理器（需真实环境或先出设计）。
- 版本号五处一致更新为 1.36.5；`tests/run_checks.sh` 与完整回归套件在验证服务器上照旧全绿。

## v1.36.4 结束双发布线（仓库统一）

本批不新增功能能力，只解决一个结构性债务：**两个仓库、两条版本线、同一功能两套实现**。

- 背景：GitHub 与 CNB 在 v1.33.0（`28fe054`）之后各自演进。GitHub 线到 1.34.0（一致性修复），CNB 线到 1.36.2（OpenSSH 候选生命周期、i18n 首启体验、备份报错中文化、CNB 流水线等 11 个提交）。两条线**版本号互相冲突且指向不同内容**：`v1.34.0` 在 GitHub 上是帮助/配置一致性修复，在本仓库上却是首启体验修复。结果就是同一处逻辑被改两遍、同一批测试资产存在两个版本、发布说明无法对齐。
- 处理方式：以真实 merge 合并两条历史（无 force push、无提交丢失），两个仓库现在指向**同一个提交、同一个版本号 `v1.36.4`**，后续只维护一条线。
- 版本号对照（历史事实，不改写）：GitHub 的 `v1.34.0` 标签对应的一致性修复，其内容已并入本文件下文的 `v1.36.3` 段落；本仓库的 `v1.34.0` 是首启体验修复，两者不是同一件事。`v1.33.0` 及更早为两条线共有。
- 测试策略统一：`tests/` 全部随仓库发布并接入 CI（此前本仓库只跟踪 `tests/run_checks.sh`），发布包仍经 `.gitattributes` 的 `export-ignore` 不含测试。CNB 独有的 `.cnb.yml`、`src/lib/openssh_candidate.py`、`tests/run_checks.sh` 保留。
- CI 统一为三层：`syntax`（全部 shell/测试脚本语法、Python 产物、市场目录、下载量脚本、**`run_checks.sh` 快速闸门**、五处版本一致性）→ `tests`（`comprehensive_test.sh` 完整套件，root 下运行）→ `release`（仅打标签时，`needs: [syntax, tests]`）。CNB 侧 `.cnb.yml` 继续执行同一份 `run_checks.sh`，两个平台的闸门口径一致。
- 验证（Linux 验证服务器 Ubuntu 24.04）：`bash tests/run_checks.sh` **153/153**，且在 **root 与非 root 下都通过**（不依赖 root/Docker/网络）；完整套件 **bash 217 项 + Python 697 项全部通过、零失败**；真机 CLI 验收通过（三种等价帮助写法逐字节一致、13 组别名、未知模块 `rc=1`、未知子命令 `rc=2` 且不渲染菜单、29 城市时区设置后原时区已恢复、`color=false` 关闭全部 ANSI）。
- 未变：受环境限制仍未验证的项（真实容器生命周期、真实 ACME 签发、两主机集群、TG/CF 真实凭据）与明确不做的四项（KPanel、广告联盟、一键 DD、受管模板追数量）保持原状。

## v1.36.3 帮助分发、未知子命令与配置诚实性

本批不新增功能能力，只处理「文档/提示承诺了、代码没兑现」的一致性问题——边界内的不一致最伤信任。

- `fusionbox help <模块>` 从空头支票变成真实分发：`show_help` 过去打印「提示: fusionbox help <模块>」却完全忽略该参数，用户被自己的提示误导一次。现在 `_help_module_spec` 把别名映射到模块文件与 `<模块>_help()`，覆盖 9 个模块与全部别名（`p/sys/s/net/w/tools/m/ws/cl` 等），退出码为 0（成功）/1（未知模块）/2（模块加载失败）。
- `fusionbox help <模块>` 与 `fusionbox <模块> help` 在 `route()` 层归一化到同一条路径，**输出逐字节相同**；两者都是纯只读帮助，因此 `FUSION_HELPONLY` 让它们无需 root（`panels docker help` 同样放行），真实操作仍被 root 门禁拦住。模块帮助后追加**本机安装状态**（只读、3 秒超时探测，避免 `docker info` 在守护进程未运行时卡住），补齐 `status` 有依赖自检而 `help` 没有的短板。
- 9 个模块（含 `panels docker` 子分发）的未知子命令不再静默滑进交互菜单：统一走 `_module_unknown_cmd`，明确报错并给出 `help` / 菜单两条出路，退出码 2。此前 `fusionbox network bogus` 会直接渲染菜单并等输入，无 tty 时 `read` 报错后仍继续，脚本与 CI 场景直接卡死。
- `configs/config.yaml` 重写为「只声明真实会被读取的键」：移除 `general.auto_update`、`proxy.*`、`web.php_version`、`docker.auto_clean`、`panels.*_port`、`network.streaming_test` 等全部无读取点的键，并在文件末尾列出它们的真实归属（自动更新走 `update --cron`，代理路径由安装布局固定）。同时新兑现四个键：`general.color`（false 清空全部 ANSI 变量；i18n 文案不含内嵌转义码，因此关色完整）、`system.monitor_interval`（正整校验 + 非法回退）、`system.backup_dir`（backup/restore 默认目录）、`network.speedtest_server`（`auto` 或数值 ID，非法值告警回退而非静默忽略）。
- G07 时区预设从硬编码 4 个城市扩到 **29 个**，按亚洲/欧洲/美洲/大洋洲/非洲分区展示，改为数据表驱动（`SYSTEM_TZ_PRESETS`，新增城市只需追加一行）；新增 `_system_tz_apply` 做 IANA 标识白名单校验与 zoneinfo 存在性检查，拒绝路径穿越式输入（如 `../../etc/passwd`），`timedatectl` 失败回退软链接 + 写 `/etc/timezone`。仅在真正改动时写日志（旧实现取消也记「已更改」）。
- G18 修正文档与代码不一致：`implementation-status.md` 标记为「后续」，而 `system tuning apply` 早已支持 `high/balanced/web/stream/game/db` 六个场景，本批改为如实标注。
- `tests/run_checks.sh` 回归检查由 94 项扩到 153 项，新增第 16 节：帮助分发（9 模块 + 13 组别名 + 两种写法逐字节一致 + 条目数不少于 100）、未知子命令（rc=2 且不渲染菜单、help 参数不被误伤）、配置键闭环（每个键都有读取点、声明了不受控设置、不再含装饰性的 `auto_update`）、`general.color=false` 清空 ANSI、时区预设数量与校验函数、发布版本号在五处一致。全部在非 root / 无 Docker / 无网络下可跑。
- CI 增加发布版本一致性检查步骤（`version.txt` / `src/init.sh` / README / Pages / 实施状态）；GitHub 侧另有完整套件 job（bash 217 项 + Python 697 项），而本仓库按既有约定只随仓库发布 `tests/run_checks.sh`。
- 验证：Linux 验证服务器（Ubuntu 24.04）完整回归通过——bash 217 项（42 基础 + 145 帮助/配置 + 30 隐私统计）与 Python 697 项（31 个测试模块）全部 OK、零失败；另有真机 CLI 验收 95 项全过（三种等价帮助写法逐字节一致、13 组别名、未知模块 rc=1、未知子命令 rc=2 且不进菜单、`help panels` 0 秒返回、29 城市时区菜单设置与非法值拒绝后原时区已恢复、`color=false` 关闭全部 ANSI）。
- 未变：受环境限制仍未验证的项（真实容器生命周期、真实 ACME 签发、两主机集群、TG/CF 真实凭据）与明确不做的四项（KPanel、广告联盟、一键 DD、受管模板追数量）保持原状，本批不声称任何新增的外部集成完成度。

## v1.36.2 修复发布附件上传

- 修复 CNB `tag_push` 的 `upload-release-attachments` 阶段必失败的问题：`cnbcool/attachments` 插件按 Tag 查找 Release（日志 `目标 RELEASE / 获取 release id`），而仓库此前从未创建 Release，插件直接 404 退出，`FusionBox-*.tar.gz` 与 `SHA256SUMS` 无法成为发布附件。
- `tag_push` 流水线新增 `create-release` 阶段（内置任务 `git:release`，描述取自 `docs/CHANGELOG.md`，标记 `latest`），置于 `package` 之后、上传附件之前，使附件有目标 Release 可挂。
- `tests/run_checks.sh` 回归检查由 93 项扩展至 94 项：新增「先建 Release 再上传附件」顺序断言。
- 版本号、README、`docs/implementation-status.md`、`docs/index.html` 同步到 1.36.2。

## v1.36.1 修复 tag_push 发布流水线

- 修复 CNB `tag_push` 发布流水线 `validate-version` 阶段必失败的问题：默认 Runner 的 shell 是 `sh`（dash），而脚本使用了 bash 专属的 `[[ ... ]]`，实测报 `sh: 4: [[: not found` 后直接退出，导致 Tag 推送无法产出发布资产。
- 将 `validate-version` 与 `package` 脚本改写为 POSIX `sh` 兼容（`case` 做格式校验、`[ ... ]` 做比较、`set -eu` 不依赖 `pipefail`），版本一致性校验逻辑不变。
- `tests/run_checks.sh` 回归检查由 90 项扩展至 93 项：新增「CI 显式指定镜像」「tag_push 段落不含 bash 专属语法」「版本校验用 POSIX case」三项，防止回退。
- 版本号、README、`docs/implementation-status.md`、`docs/index.html` 同步到 1.36.1。

## v1.36.0 备份/恢复报错中文化、建议清单收尾

- 备份与恢复的全部用户可触达报错改为中文并给出下一步，不再暴露英文技术串：未知备份范围、备份文件重名、恢复冲突（abort 策略下目标已存在）、备份中不含所请求范围、备份源在快照期间变化、归档校验失败等。
- 顶层报错前缀统一为「备份操作失败:」；`--require-all-scopes` 严格模式的失败信息同步中文化（此前为英文 `No backup sources for scope`）。
- 严格模式语义不变：`--require-all-scopes` 仍对任一空范围硬失败；默认路径仍跳过空范围、仅全部为空时失败。
- `tests/run_checks.sh` 回归检查由 83 项扩展至 90 项：新增 7 项覆盖中文报错与顶层前缀（未知范围、严格模式、重名、范围缺失、abort 冲突、无英文前缀残留）。
- 完成 1.34.0 优先改进清单第 9 项（发布版本与 main 对齐）：`v1.36.0` Tag 与 `version.txt`、`src/init.sh` 的 `FUSION_VER` 三处一致，CNB 侧 `tag_push` 流水线据此校验并打包 `FusionBox-v1.36.0.tar.gz` + `SHA256SUMS` 作为发布附件。
- 修复 CNB 流水线 `syntax` 阶段必失败的问题：该阶段原先依赖默认 Runner 镜像提供 `python3`，而默认镜像没有，`python3 -m py_compile` 直接返回 127，导致 main 与 PR 的 CNB CI 从未真正通过。现为 `main`/`pull_request` CI 与 `tag_push` 发布流水线显式指定 `python:3.11` 镜像，并设 `PYTHONDONTWRITEBYTECODE=1`。
- 版本号、README、`docs/implementation-status.md`、`docs/index.html` 同步到 1.36.0。

## v1.35.0 更新变更摘要、阶段进度与 SSH 常驻工作区

- `fusionbox update` 成功更新后展示本次版本的变更摘要：从已校验的归档内 `docs/CHANGELOG.md` 精确截取目标版本段落；版本段落缺失或文件不存在时给出「未提供变更说明」提示，不静默失败。
- 新增可复用的阶段进度反馈：`progress_begin` / `progress_step` / `progress_end`，输出 `[n/总数] 阶段名`。LNMP 安装接入 4 个阶段；受管应用安装在调用前说明「校验端口 → 拉取镜像 → 创建容器 → 等待健康检查」，如实反映慢在哪，不伪造无法观测的百分比。
- 工作区升级为 SSH 常驻重连：`fusionbox ws w3` 在槽位不存在时自动创建并进入（断线重登永远回到同一编号）；新增 `ws w<n> ensure|resume` 显式确保存在、`ws w<n> ssh` 打印重连方法；菜单与帮助同步。
- `tests/run_checks.sh` 回归检查由 59 项扩展至 71 项：新增更新变更摘要截取、阶段进度输出格式、工作区常驻入口与自愈创建三组覆盖。
- 长任务阶段反馈扩展到 Docker 安装（`[1/4] 安装 Docker 引擎`…`[4/4] 校验 docker 与 compose`）与代理核心安装（下载 → 安装 → 建服务 → 校验），此前仅 LNMP 安装有阶段计数。
- 新增 CNB 侧流水线 `.cnb.yml`：`main` 与 PR 跑语法检查 + `tests/run_checks.sh` 回归；`tag_push` 校验 Tag 与 `version.txt`/`src/init.sh` 一致后打包 `FusionBox-vX.Y.Z.tar.gz` 与 `SHA256SUMS` 并作为 release 附件上传，使本仓库托管在 CNB 时有真实 CI 与可同步的发布产物。
- 回归检查由 71 项扩展至 83 项：新增 Docker/代理安装阶段接入、阶段结束复位与 8 个新 i18n 键的中英同步校验。
- 版本号、README、`docs/implementation-status.md`、`docs/index.html` 同步到 1.35.0。

## v1.34.0 首次使用体验修复与依赖前置检查

- 修复 `market.sh` 中 `2>/dev/null` 吞掉 python3 缺失错误导致的误导提示「不支持的受管应用 ID」；缺 python3 时现在给出中文原因与安装命令。
- 新增全局依赖自检：主菜单与 `fusionbox status` 显示 python3 / docker / docker compose v2 / curl 状态与受影响功能；`_require_python3`、`_require_docker_compose` 等守卫覆盖备份/恢复、用户与 SSH 管理、受管市场等 50+ 调用点。
- 修复全新机器 `system backup` 必然失败：不存在的 scope 跳过并中文提示，全部为空才失败；新增 `--require-all-scopes` 恢复严格模式。
- 受管市场新增 Docker/Compose v2 前置检查，缺依赖时给出中文原因与安装命令，不再以「输出已隐藏」掩盖根因。
- `market managed`、`panels compose-backup`、`panels docker-migration` 无参时输出中文帮助，不再暴露英文 argparse 堆栈。
- 受管应用菜单文案改为从 catalog 动态读取数量，并修正为「受管应用生命周期」；README 同步。
- `en.sh` 鸣谢串补英文翻译；`status` 与应用信息同时显示可用核数与宿主核数（容器内不再误报宿主核数）。
- 缺 `ping` 等可选命令时给出安装建议，不再只报「未找到」。
- 重新纳入 `tests/run_checks.sh` CI 回归检查（59 项）：覆盖依赖前置检查、空 scope 跳过、无参中文帮助、i18n 英文环境、CPU 口径、编号工作区槽位归一化与新入口；此前 v1.24.2 移出仓库的 `tests/` 仅供 CI 使用，不含本地/验证服务器专用用例。
- 修复 `show_dependency_status` 与 `show_logs` 未走 i18n 的问题：英文环境不再输出中文依赖自检与日志标题。
- 新增 `fusionbox log`/`system log fusionbox` 日志入口、`fusionbox rescue` 只读救援指引、`fusionbox cluster alias` 中文速查表。
- 编号工作区升级为固定槽位 `w1`-`w10`，支持 tmux/screen 自动选择，可直接 `fusionbox ws w3` 进入、`ws w3 send/capture` 注入与查看回显。
- `fusionbox help` 增加依赖说明；版本号同步为 1.34.0。

## v1.33.0 OpenSSH 只读预检与破坏性边界

- 新增 `fusionbox system ssh-preflight`：只读运行 `sshd -t/-T`，汇总有效端口、认证策略、授权密钥路径、systemd 服务/socket activation 和当前 TCP listeners；不会写配置、切换版本或 reload 服务。
- 提供候选升级前的配置有效性与监听状态证据；测试服务器 5522 端口真实预检通过，并如实报告 `PermitRootLogin yes`、`PasswordAuthentication yes`，未修改 SSH。
- DD 重装、OpenSSH 候选版本并行启动/切换和自动回滚仍未实现；必须先有专用机器、固定下载摘要、双重确认、救援通道和独立故障演练。
- 预检从主入口绕过日志/统计初始化；服务状态查询失败保留 unknown，`switch_allowed` 恒为 false，不能据此批准版本切换。
- 修复 SSH 进程组在 leader 已退出、子进程忽略 TERM 时的清理；密码 writer 非阻塞且可取消，ASKPASS 仅支持初次密码提示且原子单次消费；known_hosts 通过锁定 FD 读取、检查路径漂移和子命令错误，追加前补 LF。
- Oracle 识别进一步收紧：普通 Oracle DMI 不证明 OCI，metadata 严格验证后仅输出证据类别，状态检查不读取未知登记内容；help/别名均使用只读入口。
- 首页版本说明替换为“累计装机 N 次”；受限 Cloudflare Token 存 GitHub Secrets，持续部署验证公网汇总，缺少凭据时明确失败。累计量为 opt-in 安装标识去重数，详见隐私说明。
- Linux 验证服务器完整回归：42 项基础检查 + 632 项行为测试全部通过、零跳过；另有独立高端口 sshd 11/11 验收，包含无尾换行公钥保留、重复迁移、认证失败与资源清理。ASKPASS 重复提示和孤儿进程使用真实本地子进程测试；未声称真实密码过期/PAM 改密服务器验收。
- 修复全量回归发现的 THP 空快照恢复：原 unit 与当前文件都不存在时不调用 systemctl。本地真实 Worker/D1 写入验证重复 install/heartbeat 只增加一个安装标识；没有向线上库写入测试安装数据。

## v1.32.0 Oracle 只读识别与旧保活边界

- 新增 `fusionbox cluster oracle detect|status`：本机 OCI 证据识别，可选一次有界、禁止代理和重定向的 OCI metadata 只读探测；不读取实例凭据、不输出实例标识。
- `status` 报告受管登记、Docker 可用性和旧 `oracle-keepalive` 脚本/cron/log 残留；只读入口跳过启动日志、匿名心跳和状态目录创建。
- lookbusy 负载安装、启停和卸载入口在固定镜像 digest、资源策略和 Linux 隔离验收完成前明确拒绝；不会自动接管或删除旧 cron/脚本。G33/G34 仍未实现。
- 本地 Windows 只读 helper 编译与行为检查通过；无 WSL/OCI 环境，未宣称真实 Oracle 或 Docker 生命周期验证。

## v1.31.0 集群临时密码会话与密钥迁移

- 新增单节点 `trust/connect/node-exec/migrate-key`。默认纯密钥，密码需隐藏交互或显式 FD；批量命令不自动降级。
- ASKPASS 通过私有目录中的 FIFO 收取密码，避免 OpenSSH 关闭继承 FD 导致认证失败；凭据不写普通文件，不进入 argv/env/日志，认证和会话结束清理通道。每次会话只允许一次 ASKPASS，强制改密挑战快速失败并清理整个 SSH 子进程组。
- 使用独立私有 known_hosts，首次需人工核对指纹，变更拒绝；锁内追加并补齐尾换行，迁移前验证 `.pub` 和私钥匹配，远端拒绝链接文件并在追加后验证纯密钥登录。
- Linux 临时高端口 OpenSSH 实际验收 11/11：成功与错误密码、禁止自动降级、CLI 参数、公钥迁移、密钥验证、主机密钥不符拒绝和清理。生产 5522 端口配置不变；不是多节点生产验收。
- 使用方式与限制见 [cluster-sessions.md](cluster-sessions.md)。

## v1.30.0 ACME 预检、签发与续期事务闭环

- 新增 `fusionbox web acme preflight|status|issue|renew`：严格校验域名、邮箱、规范 webroot 和续期阈值；DNS 仅报告，同时检查 80/443、高端口测试覆盖、Nginx site 冲突、Certbot 版本和 webroot 插件。
- 签发复用现有静态站点 webroot，或暂存 FusionBox challenge 配置；每次启用前运行 `nginx -t`，之后任何 mkdir/Certbot/证书/TLS/reload 失败均由统一 trap 恢复原配置并再次校验/reload。
- 成功后验证 SAN、有效期和证书/私钥匹配，再原子安装受管 TLS 配置。Challenge/TLS 固定文件要求精确 owner marker 与 SHA256，外部或漂移配置一律拒绝接管。
- renew 使用 `flock`、剩余天数阈值和证书指纹前后对比，仅在证书变化时执行 `nginx -t` 与 reload；失败向上传播。
- 本地 ACME/P1 专项 20 项及 Web 回归通过；Linux 验证服务器完整 ACME/安全组合 32 项通过并清理测试目录。由于没有可控公网域名、DNS 和 80/443 验证条件，真实证书签发未执行、未宣称完成。

## v1.29.0 SSH 登录通知与六场景内核调优

- 新增 `fusionbox system login-alert install|status|test|uninstall`：复用私有 Telegram 配置，通过 PAM session hook 发送用户、来源地址和时间等最小字段。PAM 使用 `[success=ok default=ignore]`，通知脚本所有失败路径放行，安装前后以 `sshd -t` 校验。
- 登录脚本、PAM 目标及状态文件记录完整期望内容和 SHA256；遇管理员外部编辑时拒绝覆盖、测试或删除。Telegram 凭据通过 curl stdin config 传递，不进入 argv 或操作日志。
- 新增 `fusionbox system tuning high|balanced|web|stream|game|db|status|restore`：按 RAM 自动降档并逐键探测内核支持，仅写受管 sysctl/limits/THP unit。
- 首次快照保存有效 sysctl、原文件内容/hash、THP 当前模式及 unit exists/enabled/active；二次应用保留旧快照字节，应用、切换、restore 或 rollback 任一步失败都会恢复并报告，不静默吞错。
- 本地通知与安全回归通过；Linux 验证服务器上的 POSIX 事务用例覆盖登录通知 install/status/test/uninstall、漂移拒绝、THP 解析、调优 profile 切换与 restore。未使用真实 Telegram 凭据，因此消息实际送达仍标记未验证。

## v1.28.0 Docker 目标机预检与事务恢复（P1b）

- 新增 `docker migration preflight`：验证 bundle 后以只读方式检查目标 OS/架构、Docker/Compose、磁盘与 inode、HostIP/协议端口、名称、网络/IPAM、bind 映射、local volume 和镜像 ID/RepoTag 冲突；失败时零变更。
- `restore --confirm-clean-target` 只支持经过严格声明校验的干净目标：私有 staging 解包、镜像加载与 ID/tag 核验、local bridge 网络和卷创建、目录 bind 恢复、容器重建、多网络连接、启动与 health 检查。
- `/var/lib/fusionbox/docker-migration` 中的 root-owned 0700/0600 journal 在每项副作用前后 fsync；资源使用 pending/created 状态，`resume` 可补齐中断步骤，`rollback` 只删除带本事务标签或 marker 的资源。
- bind 创建、清空、复制、metadata 与回滚使用固定父目录/root FD 和 openat 风格操作，逐级校验 inode/dev，防止符号链接或目录置换导致越界删除。镜像回滚只移除本事务新增且此前不存在的 tags/ID。
- 本地恢复安全测试 13/13，Linux 验证服务器（Docker 29.8.1、x86_64）同样 13/13，验证后零容器且临时文件已清理。尚无独立第二台目标机，因此未把单机测试表述为真实跨主机验收。

## v1.27.0 Docker 完整迁移导出与可信传输（P1a）

- 新增 `fusionbox panels docker migration export|verify`：可选择普通容器集合或完整已创建 Compose project，保存关键 inspect 声明、不可变镜像、网络/IPAM、端口/HostIP、环境变量、启动参数、资源/restart/health 配置及数据挂载。
- 镜像按 ID 去重执行 `docker image save`；local named/anonymous/external volumes 文件级导出，经规范路径和精确文本双确认的 bind 以逻辑名称入包。操作者必须另外冻结宿主进程、其他运行时和网络存储写入者；数据库应先做原生 dump/停写，P1a 不声称提供跨文件事务快照。
- 导出前拒绝特权、设备、tmpfs、host PID/IPC、container network、远程/rootless daemon、非 local volume、危险 bind 和范围外共享写入者；停止完整选择集合后再次复核拓扑与写入者，finally 只恢复本操作实际停止的容器。
- bundle 使用严格 manifest，逐成员记录 size/SHA256/mode/UID/GID，拒绝路径穿越、链接、特殊文件、重复或未声明成员；失败时不发布目标包。
- `archive_transfer.py --kind docker-v1` 支持密钥 SSH push/pull/status 和本地 bundle 校验，不在远端执行恢复。P1a 仅提供可验证离线导出；目标机预检、重建和 journal rollback 属于 P1b。

## v1.26.0 显式范围系统备份与事务恢复

- 系统备份使用显式 `fusion/web/docker/ssh/cron/usr-local/home` scope；默认仍为保守的 `fusion,web,docker`，敏感范围逐项输入确认，定时任务固定使用非交互默认范围。
- format-2 manifest 记录 owner、scope/root 映射以及逐文件 UID/GID、mode、size、SHA256；创建时拒绝链接、特殊文件、跨文件系统和源路径变化。
- 恢复支持 scope 子集、当前状态预览及 abort/replace/skip 冲突策略；先暂存再激活，失败逆序回滚并保留 recovery directory。提取文件时重新校验 SHA256。
- 只读兼容 format-1 历史备份和旧的第四位置 root 参数；站点入口继续同时覆盖 Web 与 `/opt/docker` 数据。
- 当前仍是文件级离线备份，不自动停写入服务，不保证数据库一致性；数据库原生 dump/restore 和跨机 Docker 重建继续后续实现。

## v1.25.0 隐私统计、可信下载与声明式市场基础

- 固定鸣谢“棉花云：优质网络提供商 www.88sup.com”仅出现在交互主菜单、README 与 Pages，不提供商业广告专栏、联盟参数或点击跟踪。
- 修复一层 YAML 配置读取；新增 `fusionbox privacy status|on|off|reset-id`。匿名统计默认关闭，首次交互安装默认拒绝，非交互安装始终关闭；随机安装 ID 与同意记录均原子写入私有配置目录。
- 新增开源 Cloudflare Worker + D1 聚合后端，包含严格事件协议、HMAC 假名化、双主体原子限流、公开 summary/badge 与隐私说明。真实 Worker 尚待 Cloudflare 凭据、D1 ID 和迁移后上线，客户端生产端点在此之前保持为空。
- 安装与自更新优先下载 `FusionBox-vX.Y.Z.tar.gz` 和 `SHA256SUMS`，严格校验摘要、归档路径、条目类型、版本与发行结构；只有 GitHub latest API 不可用时才明确回退 main 快照，Release 下载或校验失败不会降级。
- GitHub Actions 每日只累计 `FusionBox-v*.tar.gz` 主资产下载量，并向 README/Pages 提供确定性 JSON；下载量不冒充用户数。
- 新增版本化声明式应用目录：严格 JSON、digest 固定镜像、HTTPS + SHA256/revision pin、原子缓存、内置回退、撤回条目、多服务/TCP/UDP/NAS/device/host network/Docker socket 能力，以及高权限精确确认。v1 声明式生命周期当前限定为 install/status/uninstall。

## v1.24.2 仓库瘦身与 LICENSE

- tests/ 退出仓库（本地与验证服务器保留；行为测试规模不变：42 基础 + 584 行为，零跳过），CI 改为仅对发布脚本做语法检查后打包
- 补充 MIT LICENSE 文件
- README 已于 v1.24.1 重构为产品式分层结构；本文件承载 v1.24.0 → v1.2.0 全部版本原文

## v1.24.0 受管市场大扩容：五款新模板（G51/G53/G54）

以对标项目的应用定义为配置规格（镜像/端口/挂载/环境变量），全部转换为 FusionBox 受管目录自有格式，digest 均经测试服务器实拉验证：

```bash
fusionbox market managed install lobe-chat --confirm    # AI 聚合对话，8085 -> 3210，内存 1.5G（实测 OOM 调高）
fusionbox market managed install open-webui --confirm   # AI 对话（Ollama/OpenAI），8086 -> 8080，首启约 5-10 分钟
fusionbox market managed install n8n --confirm          # 工作流自动化，8087 -> 5678，localhost HTTP 已关安全 Cookie
fusionbox market managed install openlist --confirm     # 文件列表/WebDAV，8088 -> 5244，root+全 cap 丢弃运行
fusionbox market managed install navidrome --confirm    # 音乐流媒体，8089 -> 4533，music 卷只读挂载
```

- **框架扩展**：受管模板支持多具名卷（`mounts` 列表，navidrome 的 data+music 只读组合）与环境变量（`environment`，经校验）；`compose up --wait-timeout` 随每应用 `health_retries` 缩放（原 45 秒硬编码导致慢启动应用必然失败）。
- 真机验证中发现并修复：lobe-chat 512M 内存 OOM（调至 1.5G）、openlist 非 root 无法写新卷（改为 root+全 cap 丢弃）、openlist/open-webui 首启超过固定健康窗口（60/300 次重试）。
- 真机验证 **27/27 全过**：五款应用各一轮完整生命周期（安装/健康/HTTP 服务实测——lobe-chat 307、n8n 200、openlist 200、navidrome 302 / open-webui 200——重复安装与端口占用拒绝、卸载保留数据、清理核对）。
- 各应用安全语义：localhost 发布、mem/cpus/pids 限额、日志轮转、digest 固定拒绝升级；new-api/lobe-chat 首次设置凭证的提醒在 catalog 描述中。

Linux 验证目标：42 基础 + 584 行为（新增 8），SSH 21、Compose 13、Docker 诊断 15、Nginx 市场 20、ntfy 17、TLS 34；受管应用真机 27/27。ACME/Cloudflare/Telegram 仍待凭据验证，全部剩余待办未宣称完成，优先级见[实施跟踪](docs/implementation-status.md)。

## v1.23.0 自动更新开关与 new-api 受管模板（G66/G51）

```bash
fusionbox update --cron on|off|status    # 每周日 03:07 自动运行 fusionbox update（受管 cron 条目，0600）
fusionbox market managed install new-api --confirm   # LLM API 网关（127.0.0.1:8084 -> 3000，1GiB 预检）
```

- **自动更新（G66）**：受管 `/etc/cron.d/fusionbox-update` 仅调用既有带暂存校验/回滚的 `self_update`；日志写入私有文件；需已安装部署（/usr/local/bin/fusionbox）；off 即删条目。业务状态/配置在既有部署流程中保留。
- **new-api（G51 首个 AI 类模板）**：LLM API 网关与计费面板，SQLite 位于具名卷，digest 固定镜像（实拉验证 `sha256:0a4d62b1…`），`/api/status` 真实健康检查。**首次启动无认证，部署后请立即设置管理员密码**（catalog 描述已注明）。
- 真机验证 15/15：cron on/status/off 全往返（0600 条目写入/删除）、真实部署 new-api（健康 + /api/status 200 + 载荷）、重复安装拒绝、卸载清理核对。

Linux 验证目标：42 基础 + 576 行为（含 update-cron 单元与市场目录校验扩展），SSH 21、Compose 13、Docker 诊断 15、Nginx 市场 20、ntfy 17、TLS 34；真机 15/15。ACME/Cloudflare/Telegram 仍待凭据验证，全部剩余待办未宣称完成，优先级见[实施跟踪](docs/implementation-status.md)。

## v1.22.0 rsync 任务、文件管理器与小工具（G16/G14/G22）

```bash
fusionbox system rsync add|list|run|enable|disable|rm   # 同步任务（0600 清单，可选每日 03:30 cron，镜像模式需确认）
fusionbox system file ls|cat|mkdir|cp|mv|del|chmod|tar|untar|send
fusionbox system genpass [8-128]        # 随机密码生成
fusionbox system gai status|v4-first|default   # IPv4/IPv6 优先级切换（自动备份 gai.conf）
fusionbox system locale [语言]           # 查看或切换系统语言
```

- **rsync 任务**：端点严格校验（本地绝对路径 / user@host:/path）；默认安全同步（-a），`--delete` 镜像模式需显式确认；enable/disable 原子改写受管 `/etc/cron.d/fusionbox-rsync`；rm 仅删任务不删数据。
- **文件管理器**：`del` 一律移入 `/root/.fusionbox_trash/files`（可经 system trash 管理），拒绝删除 `/`；send 走 scp 并校验目标格式；tar/untar 基于 basename 语义。
- **小工具**：genpass 从 /dev/urandom 生成（8-128 位）；gai.conf 修改前后均自动备份；locale 走 locale-gen + update-locale（重新登录生效）。
- 真机验证 32/32：真实 rsync 目录同步落盘、0600 清单与 cron 条目写入/移除、重复与非法名称拒绝、文件管理器全操作（含回收站与拒绝删 /）、真实 genpass 32 位、gai 往返。

Linux 验证目标：42 基础 + 576 行为（新增 59），SSH 21、Compose 13、Docker 诊断 15、Nginx 市场 20、ntfy 17、TLS 34；真机 32/32。ACME/Cloudflare/Telegram 仍待凭据验证，全部剩余待办未宣称完成，优先级见[实施跟踪](docs/implementation-status.md)。

## v1.21.0 Web 调优档位与 brotli/WP-Redis（G45/G46/G47/G48）

```bash
fusionbox web tune show                  # 查看当前 nginx/PHP-FPM/MySQL 关键参数
fusionbox web tune standard|high         # 档位切换（修改前自动备份，可 restore）
fusionbox web tune restore               # 恢复最近一次调优备份
fusionbox web brotli status|on|off       # brotli 压缩开关（Ubuntu brotli 模块包）
fusionbox web wp-redis <domain>          # WordPress Redis 预配置
```

- **tune 档位**：nginx worker_connections（1024/4096）+ gzip（high 档）；PHP-FPM 池按总内存计算（standard 内存÷80、high 内存÷40，下限 5）；MySQL innodb_buffer_pool_size（128M/1G）**只写配置不自动重启数据库**。修改前备份到 `/etc/fusionbox/tune-backups/latest`（manifest 映射），`nginx -t`/`php-fpm -t` 校验失败自动回滚；restore 按 manifest 逐文件恢复并重载。
- **brotli**：安装 Ubuntu 打包的 `libnginx-mod-http-brotli-filter`，写自有 `conf.d/fusionbox-brotli.conf`，`nginx -t` 失败自动移除；off 仅删自有文件。zstd 无稳定发行版模块，明确不提供。
- **wp-redis**：检测 wp-config.php 标准锚点注入 `WP_REDIS_HOST`/`WP_CACHE`（幂等），redis 可用性检查 + 可选安装 redis-server/php-redis，`php -l` 校验失败回滚；激活缓存还需 WP 内 Redis Object Cache 插件（不代装）。
- 真机验证 24/24：真实 nginx 档位修改/备份/恢复、真实 brotli 模块安装并实测 `Content-Encoding: br` 响应、真实 redis 安装 + wp-config 注入与幂等、门禁拒绝。

Linux 验证目标：42 基础 + 517 行为（新增 61），SSH 21、Compose 13、Docker 诊断 15、Nginx 市场 20、ntfy 17、TLS 34；真机 24/24。ACME/Cloudflare/Telegram 仍待凭据验证，全部剩余待办未宣称完成，优先级见[实施跟踪](docs/implementation-status.md)。

## v1.20.0 受管市场模板扩容：Uptime-Kuma 与 ddns-go（G51/G52 部分）

在受管市场（`market managed`）新增两个单卷、localhost 发布的模板，沿用既有登记/锁/端口预检/健康检查/回滚框架：

```bash
fusionbox market managed install uptime-kuma --confirm   # 监控面板，127.0.0.1:8082 -> 3001，1.5GiB 磁盘预检
fusionbox market managed install ddns-go --confirm       # DDNS 更新器，127.0.0.1:8083 -> 9876，512MiB 预检
fusionbox market managed status <app>
fusionbox market managed uninstall <app> --confirm       # 保留数据卷；显式重装沿用原镜像
```

- 镜像以官方 manifest digest 固定（uptime-kuma:1 `sha256:70233f4a…`、ddns-go `sha256:0336e6ed…`，测试服务器实拉验证），候选 digest 变更即拒绝升级。
- 真实健康检查：kuma 使用镜像自带 `extra/healthcheck.js`（镜像无 wget，实测纠正）；ddns-go 用 wget 探测 9876。两者均以容器默认 root 用户运行（镜像默认），localhost only，`domain` 明确不支持。
- 首次访问为重定向语义：kuma `/`→302 `/dashboard`、ddns-go `/`→307 `/login`，属预期而非故障。
- 真机验证：真实部署/健康/状态/对外 HTTP 服务（重定向确认）/重复安装与占用端口拒绝/卸载保留卷/清理核对，共 13 项；两类应用各一轮完整生命周期。

Linux 验证目标：42 基础 + 456 行为（新增 1），SSH 21、Compose 13、Docker 诊断 15、Nginx 市场 20、ntfy 17、TLS 34；受管应用真实部署 13/13。ACME/Cloudflare/Telegram 仍待凭据验证，全部剩余待办未宣称完成，优先级见[实施跟踪](docs/implementation-status.md)。

## v1.19.0 运维小工具合集（G68/G21/G15/G62/G19）

```bash
fusionbox system info                 # 新增 x86-64 psABI 级别（v1-v4，二进制兼容性参考）
fusionbox system sshkey               # 新增 7) 从 GitHub 用户 / https URL 导入公钥（逐条校验+确认）
fusionbox cluster sshout add|list|rm|connect   # SSH 出站收藏（0600 清单、严格校验、直连）
fusionbox workspace work new|attach|send|kill|list   # work1-10 编号 tmux 会话（可注入首条/任意命令）
fusionbox market clamav <路径>         # ClamAV 病毒扫描（按需安装，威胁返回非零，摘要+日志）
```

- sshkey 导入仅接受 https；每行经 ssh-keygen 校验并逐条确认后写入，全部拒绝时不改动 authorized_keys。
- sshout 收藏存 `/etc/fusionbox/ssh_out.conf`（0600），名称/目标/端口严格校验，防注入形态拒绝。
- 编号会话基于 tmux（缺失时明确报错），注入命令经 send-keys 在会话内执行。
- clamav 扫描排除 /sys /proc /dev，日志落 /root（0600）；发现威胁返回 1，出错返回非零。
- 真机验证（25 项全过）：psABI 真实 CPU（v4）、GitHub 真实拉取公钥（全拒绝时 authorized_keys 零改动）、sshout 真实文件往返与拒绝路径、work5 真实 tmux 会话注入命令执行并清理、clamav 拒绝路径；完整扫描为 mock 覆盖（夹具不安装重型杀毒包）。

Linux 验证目标：42 基础 + 455 行为（新增 85），SSH 21、Compose 13、Docker 诊断 15、Nginx 市场 20、ntfy 17、TLS 34；真机 25/25。ACME/Cloudflare/Telegram 仍待凭据验证，全部剩余待办未宣称完成，优先级见[实施跟踪](docs/implementation-status.md)。

## v1.18.0 站点运维闭环（G39/G41/G42/G49/G50）

```bash
fusionbox web clone <源域名> <新域名>      # 克隆站点：目录+配置（nginx -t 回滚；WP 可选克隆库并替换域名）
fusionbox web cache                        # 清缓存：重启 php-fpm、清 fastcgi_cache 目录、重载 nginx、可选 CF purge
fusionbox web goaccess [domain]            # GoAccess 报表（/root/fusionbox-reports，0700/0600，含 IP 不入 Web 目录）
fusionbox web upgrade [nginx|php|mysql|redis|all]   # 组件热升级（按包管理器，失败保持原版本，不提供降级）
fusionbox web uninstall-lnmp               # 卸载 LNMP（YES 门禁；配置先备份到 /root；keep/wipe 数据）
```

- 克隆按源 server 块解析（复用 `web sites` 解析器），新目录建在源根目录同级，配置做域名+路径替换；`nginx -t` 失败自动删除新配置并保留目录回滚；WordPress 站点检测 wp-config.php 后可克隆数据库（CREATE DATABASE + mysqldump + sed 域名替换导入）。
- 缓存清理只清 nginx.conf/conf.d 中声明的 `fastcgi_cache_path` 目录；CF purge 需已配置 `/etc/fusionbox/cloudflare.conf`，未配置时如实跳过。
- 热升级按 dpkg/rpm 实际安装包升级（含 nginx-core）；升级失败不伪装成功，也不宣称可回滚。
- LNMP 卸载配置备份失败即中止；wipe 分支删除 /var/www、/var/lib/mysql、/var/lib/redis。
- 真机验证（25 项全过）：临时启用服务器上已有但损坏的 nginx-core 夹具——sites 清单解析、真实克隆（含克隆站对外服务）、缓存清理、GoAccess 真实安装与报表、nginx 热升级、卸载门禁与完整卸载（配置备份 tar + 包 purge + 数据 wipe 逐项核验）；验证后恢复服务器原状（nginx-core 保持已安装未激活，验证产物清理）。

Linux 验证目标：42 基础 + 370 行为（新增 37），SSH 21、Compose 13、Docker 诊断 15、Nginx 市场 20、ntfy 17、TLS 34；真机 25/25。ACME/Cloudflare/Telegram 仍待凭据验证，全部剩余待办未宣称完成，优先级见[实施跟踪](docs/implementation-status.md)。

## v1.17.0 Docker 一键卸载与容器端口封禁（G30/G27）

```bash
fusionbox panels docker port-block add <容器名> <tcp|udp> <端口>   # DOCKER-USER DROP（原始目标=容器 IP）
fusionbox panels docker port-block list                            # 列出受管规则
fusionbox panels docker port-block del <容器名> <tcp|udp> <端口>    # 按 comment 标记删除
fusionbox panels docker uninstall                                  # 一键卸载（YES 门禁）
```

- **端口封禁（G27）**：规则插入 `DOCKER-USER` 链顶部，按 `容器 IP + 容器端口`（DNAT 后的原始目标）匹配，带 `fb-port-block:容器:协议:端口` comment 标记；只增删自有规则，不触碰他人配置。严格校验容器名/协议/端口；插入失败自动回滚已插规则；容器多网络时逐 IP 出规则。限制：IPv4 only、规则不持久（重启失效）、容器重建后 IP 变化需先 del 旧规则。
- **一键卸载（G30）**：先展示只读资源统计（容器/镜像/卷/网络计数与数据目录体积，失败不伪装为零）→ 双重确认（confirm + 输入 `YES`）→ 可选保留数据目录（`keep`）→ 停止并删除全部容器/网络/卷/镜像 → 停用 docker/docker.socket/containerd → 按 apt/yum/apk/zypper 逐包检测并 purge → 校验 docker 命令消失。无论资源由谁创建（市场/Compose/手工）全部删除，数据不可恢复；containerd 停用影响本机其他容器运行时。
- 真机验证（20/20）：临时 netns + veth 产生真实转发流量——基线可达已发布端口 → 加规则后 DOCKER-USER DROP 生效（curl 超时）→ del 后恢复 → iptables-save 零残留；卸载仅验证拒绝路径（YES 门禁取消后容器数量不变），完整卸载由 36 项 mock 测试覆盖（测试服务器需保留 Docker 环境供后续夹具使用）。

Linux 验证目标：42 基础 + 333 行为（新增 36），SSH 21、Compose 13、Docker 诊断 15、Nginx 市场 20、ntfy 17、TLS 34；真机 20/20。ACME/Cloudflare/Telegram 仍待凭据验证，全部剩余待办未宣称完成，优先级见[实施跟踪](docs/implementation-status.md)。

## v1.16.0 环境变量与网卡管理（G09/G10）

```bash
fusionbox system env list             # 列出清单内 rc 文件与语法状态
fusionbox system env show <file>      # 查看文件（仅允许清单内路径，拒绝 /etc/shadow 等）
fusionbox system env check            # 全部 shell rc 文件 bash -n 语法检查
fusionbox system env edit <file>      # 编辑：预备份到私有目录，保存后 bash -n 校验，失败可一键恢复
fusionbox network nic list            # 网卡/地址一览 + 默认路由网卡识别
fusionbox network nic info <dev>      # 地址/计数器/ethtool 链路与驱动详情
fusionbox network nic down <dev>      # 停用网卡（默认路由网卡需显式风险确认）
fusionbox network nic up <dev>        # 启用网卡
```

- env 只管理允许清单内文件：/etc/profile、/etc/bash.bashrc、/etc/profile.d/*.sh、/etc/environment、~/.bashrc、~/.bash_profile、~/.profile；拒绝软链接与清单外路径。
- 编辑前自动备份到 `$HOME/.config/fusionbox/backups/env/`（0700），保存后 `bash -n` 校验；语法错误时可从备份一键恢复，防止坏的 rc 文件破坏登录 shell。
- nic up/down 直接改变网络状态：停用承载默认路由的网卡前必须确认风险提示；设备名校验严格（字母/数字/._-，≤15 字符），未知设备在执行前被拒绝。
- 真机验证：env list/check/show/允许清单拒绝/备份与 no-op 编辑循环 11 项 + nic 只读与拒绝路径 6 项；up/down 不在真实服务器执行（隔离边界：不改网络状态），由 mock 测试覆盖。

Linux 验证目标：42 基础 + 297 行为（新增 50 项 env/nic 与夹具中的既有项复核），SSH 21、Compose 13、Docker 诊断 15、Nginx 市场 20、ntfy 17、TLS 34；真机 17/17。ACME/Cloudflare/Telegram 仍待凭据验证，全部剩余待办未宣称完成，优先级见[实施跟踪](docs/implementation-status.md)。

## v1.15.0 Fail2Ban 管理面板（G11）

`fusionbox system fail2ban`（别名 `f2b`）补齐 Fail2Ban 完整运维面板：状态总览、封禁清单、解封、日志、SSH 防护参数与卸载。系统工具菜单选项 11 提供相同入口。

```bash
fusionbox system fail2ban status        # jails 总览 + sshd jail 详情（只读）
fusionbox system fail2ban banned        # 当前封禁 IP 清单
fusionbox system fail2ban unban 192.0.2.1   # 解封（IPv4/IPv6 严格校验后调用 fail2ban-client）
fusionbox system fail2ban log 50        # 日志尾部 N 行（上限 500；无文件时回退 journalctl）
fusionbox system fail2ban params 5 600  # maxretry/bantime（沿用 v1.12.1 受管事务：staged 校验+回滚）
fusionbox system fail2ban uninstall     # 停用服务 + 移除自有参数文件 + 按包管理器 purge
```

- 解封/状态/日志为只读或幂等操作：unban 对未封禁 IP 同样返回成功语义（地址不再在封禁清单）。
- 卸载仅移除 FusionBox 受管的 `jail.d/99-fusionbox-sshd.local`（marker 归属校验，未知文件拒绝删除）；jail.local 等自有配置保留；服务 `systemctl disable --now` 后按 apt/yum/apk/zypper 卸载软件包，卸载后校验二进制消失。
- 卸载会使 SSH 暴力破解防护消失，需显式确认；真机验证仅覆盖 status/banned/ban-unban 循环/日志（测试服务器 fail2ban 正在防护 SSH，不实际停用），卸载与 params 事务由 mock 覆盖。

Linux 验证目标：42 基础 + 247 行为（新增 16），SSH 21、Compose 13、Docker 诊断 15、Nginx 市场 20、ntfy 17、TLS 34；真机 14/14。ACME/Cloudflare/Telegram 仍待凭据验证，全部剩余待办未宣称完成，优先级见[实施跟踪](docs/implementation-status.md)。

## v1.14.0 用户管理与 SSH 加固工作流（G03/G04/G05）

新增用户全生命周期与登录策略管理。危险操作沿用 `system_safety.py` 事务模式：暂存 + 备份 + 校验（visudo/sshd -t/-T）+ 失败回滚，拒绝软链接与未知归属文件。

```bash
fusionbox system users                 # 交互菜单（列表/创建/删除/sudo/密码）
fusionbox system users add deploy      # 创建用户（useradd -m，bash shell）
fusionbox system users passwd deploy   # 修改用户密码（chpasswd，stdin 传入，不落 argv/日志）
fusionbox system users sudo deploy     # 授予 sudo（受管文件 /etc/sudoers.d/90-fusionbox-deploy）
fusionbox system users sudo deploy nopasswd
fusionbox system users unsudo deploy   # 回收 sudo（仅删除自有 marker 文件）
fusionbox system users del deploy      # 删除用户及主目录（拒绝 root 与 uid<1000）
fusionbox system hardening             # 加固向导：建用户→装公钥→sudo→验证登录→收紧 root
fusionbox system sshkey                # 新增 5) 开启 root 密码登录  6) 禁止 root 密码登录
```

- 用户名仅允许小写字母开头、数字/_/-，最长 32 字符；密码拒绝冒号/换行、上限 512 字符，通过 stdin 传递，不进命令行参数与日志。
- sudo 授权只写自有命名文件（marker 归属校验，拒绝覆盖同名未知文件），staged `visudo -c` 验证后安装 0440 root:root，目标验证失败回滚；不修改 sudoers 主文件、组成员或他人配置。
- `PermitRootLogin` 仅接受 yes/prohibit-password/no；沿用 `sshd -t`/`sshd -T` 生效值校验、重载与失败回滚，socket activation 仍拒绝自动处理。
- 加固向导在密钥登录验证通过（本机回环实测或人工独立确认）前绝不修改 root 策略；粘贴公钥场景本机无私钥，必须人工另行验证后再继续。
- 真机验证为隔离范围：密钥登录经生产 sshd 以专用测试用户实测（零配置改动，登录前后校验和一致）；PermitRootLogin 生效值仅在暂存配置副本上以 sshd -t/-T 验证，生产 sshd 未重载；root 密码未改动。

Linux 验证目标：42 基础 + 231 行为（新增 22），SSH 21、Compose 13、Docker 诊断 15、Nginx 市场 20、ntfy 17、TLS 34。ACME/Cloudflare/Telegram 仍待凭据验证，全部剩余待办未宣称完成，优先级见[实施跟踪](docs/implementation-status.md)。

## v1.13.0 受管 ntfy 通知服务（限定目录扩容）

复用原有注册表、flock、归属检查、端口探测及 Compose 备份，不新增第二套生命周期。新增 [ntfy 官方镜像](https://docs.ntfy.sh/install/) `binwiederhier/ntfy:v2.28.0`，固定官方 manifest digest `sha256:6ef4b819f722fccdc036af611c4774cfdc2de821ab74fdd48bbf4c9d6f8973da`，部署登记实际本地 image ID。不是任意镜像安装器。

```bash
fusionbox market managed catalog
fusionbox market managed install ntfy --confirm
curl -d 'hello' http://127.0.0.1:8081/demo
curl 'http://127.0.0.1:8081/demo/json?poll=1&since=all'
fusionbox market managed status ntfy
fusionbox panels compose-backup backup fb-market-ntfy /root/ntfy.tar.gz --confirm-stop-writers
fusionbox market managed uninstall ntfy --confirm
fusionbox market managed reinstall ntfy --confirm --reuse-data
```

- 默认仅 `127.0.0.1:8081`，UID/GID `65534:65534`、全部 capabilities 删除、no-new-privileges，无 Docker socket、无特权模式。内存上限 128 MiB、0.5 CPU、64 PID，日志 2×5 MiB；注册表与 Docker 数据盘各需 512 MiB 空闲（最低预检，不是磁盘配额；镜像现场约 115 MiB，缓存随流量增长）。
- 本机通知 publish/poll 与 SQLite 24 小时消息缓存，卷 `fb-market-ntfy_data` 挂载 `/tmp`，缓存文件 `/tmp/ntfy-cache.db`。**无认证，所有本机可访问者能发布/读取话题，不用于敏感数据或不可信多用户环境。**无需初始化密码，不生成或输出凭据；未启用附件、外部推送或公开入口。
- 实际 `/v1/health` JSON 必须 `healthy: true`，不以“容器运行”代替健康。卸载保留数据/配置/登记，重装只使用原 image ID。`update` 仅检查固定版本；候选 image ID 不同即拒绝，不会把迁移后的数据库盲目回滚到旧镜像。跨版本迁移需另行设计；重装失败只清理新建自有容器，不承诺回滚应用本身可能写入的数据。
- 备份/恢复复用 `panels compose-backup`，必须确认停写，实际停止本项目容器后复制 SQLite；不是在线数据库一致性承诺。仅同一登记/配置/镜像项目恢复，外部写入者须暂停；不支持跨机重建。`domain/tls/tls-refresh ntfy` 明确拒绝，原 Nginx 域名/TLS 能力保持不变。

Linux 验证目标：42 基础 + 209 行为，SSH 21、Compose 13、Docker 诊断 15、Nginx 市场 20、ntfy 17、TLS 34。ntfy 真实夹具覆盖发布/读取、离线备份与恢复、保留卷重装/重启、版本升级拒绝、健康失败清理与重试；只操作专用夹具，结束证明容器/卷/网络清理。ACME/Cloudflare/Telegram 仍缺真实凭据；全部剩余待办未宣称完成，优先级见[实施跟踪](docs/implementation-status.md)。

## v1.12.1 审计安全修复（历史）

- SSH 授权密钥使用 ssh-keygen 验证，显示/删除使用相同物理行号；注释、无效和带选项的密钥不作为禁用密码的依据。密码开关仅修改 PasswordAuthentication，不宣称禁用 PAM/交互式认证。必须先在独立连接验证密钥登录。
- SSH 配置保留权限/归属与私有备份，校验 sshd -t/-T 后重载，失败恢复；Include 生效值不符、Match 或 socket activation 要求人工处理。不会修改 root 登录策略。
- Swap 删除仅针对明确确认归属、非链接、私有的 /swapfile；验证活动路径和 swapoff 成功后原子修改 fstab，保留其他条目。失败不自动 swapon，备份保留。
- Fail2Ban 仅写自有 jail.d/99-fusionbox-sshd.local，拒绝未知同名文件和无效数值；暂存/整体校验及重载失败回滚。不覆盖 jail.local，不改变启用状态/端口/后端；更晚配置可能覆盖参数。
- 旧 Docker export/save 使用私有暂存、校验与不覆盖发布；失败不传输、不报成功。export 仅容器文件系统，不含卷或运行配置。**旧 Docker 端口开关已禁用**：DNAT 后不能按宿主端口正确匹配；请明确设置 Compose 宿主 IP 绑定并验证，容器+原始目标地址规则仍待实现。
- Nginx/PHP-FPM 旧优化入口检查校验和重载结果，失败恢复配置，双重失败明确报告运行状态未知；备份保留。

依赖 Python 3、OpenSSH 工具及对应已安装服务。操作期间须暂停外部配置写入；断电/进程强杀与回滚失败需根据备份人工恢复。这不是全部待办完成声明。Linux 验证目标：42 基础 + 202 行为（新增 25），SSH 21、Compose 13、Docker 诊断 15、市场 20、TLS 34；真实 sshd 和 Fail2Ban 仅临时配置校验，服务重载/Swap/防火墙失败路径使用模拟。ACME/Cloudflare/Telegram 仍待真实凭据验证。

## v1.12.0 Docker 只读诊断（G26/G31 限定范围）

```bash
fusionbox panels docker summary          # 引擎镜像数、容器状态计数、网络/卷数、磁盘用量
fusionbox panels docker summary --all    # 另列全部容器、镜像标签、网络、卷
fusionbox panels docker detail NAME_OR_ID
```

Docker 菜单 14/15、容器管理 9 提供相同入口；已有日志/终端/stats 入口保留。使用 Bash 与 Docker 原生格式模板，无新增 Python 运行依赖。沿用 CLI 的 Docker context/环境与主入口 root 要求，不安装、不启动 Docker、不更改任何资源。CLI 不暂停；参数错误返回 2，查询失败返回非零。缺少 Docker、守护进程不可达、权限不足或对象消失不会伪装为零；错误正文不输出，避免泄露端点凭据。

总览默认仅聚合数据；`--all` 显示所选引擎清单，请勿公开生产输出。Stopped 明确定义为 created + exited + dead，paused/restarting/removing 独立计数；镜像数来自引擎，标签行可能重复同一镜像 ID。磁盘用量使用 Docker shared/reclaimable 口径，不是宿主剩余空间。多个查询不是原子快照。

详情只接受单个简单名称或 ID，显示镜像引用/ID、状态/健康状态、重启策略、配置及运行端口、挂载/网络、持久化 HostConfig 限额和运行容器的即时 stats。全部环境变量值、命令参数、标签、健康检查日志都不展示；无 raw inspect 开关。挂载路径/网络仍可能敏感。Memory=0 表示无容器内存上限；NanoCPUs=0 仅表示无 NanoCPU 上限，quota/cpuset/父 cgroup 仍可能限流；CPU 使用率不是 CPU 限额。停止/暂停容器不采样 stats，配置限额仍显示；采样失败明确标未知并失败退出，不填零。

验证目标：Linux 42 基础 + 177 行为（新增 12），SSH 21、Compose 13、同一 Compose 专用夹具新增 Docker 诊断 15、市场 20、TLS 34。新夹具验证运行/停止/暂停/健康、端口/具名卷/网络、镜像/限额、名称/ID 与敏感环境隐藏；诊断原始输出不进日志。只完成 G26 详情与 G31 总览范围，不代表所有 Docker 管理功能或全部待办完成。ACME、Cloudflare、Telegram 仍待真实凭据验证。

## v1.11.1 校验归档 SSH 异地传输（历史）

新增 `fusionbox cluster archive push|pull|status`，集群菜单选项 9 提供参数帮助。复用严格校验的节点清单；仅支持现有 `archive.py` / `backup_jobs.py` 生成的 `config/system/web` 清单归档。Compose 专用归档、旧无清单 tar、应用重建和跨主机恢复不在本批范围。

```bash
# 先由目标 SSH 用户创建专用、私有、已确认归属的目录（0700）。
# key 与已通过独立渠道核对的 known_hosts 必须操作者拥有、0600/0400。
# 将 ARCHIVE_SHA256 设置为可信来源的完整归档 SHA-256；push 前可用 sha256sum 计算。
fusionbox cluster archive push backup-node config.tar.gz \
  --file /root/config.tar.gz --scope config --sha256 "$ARCHIVE_SHA256" \
  --remote-root /srv/fusionbox-archives --key /root/.ssh/backup_ed25519 \
  --known-hosts /root/.ssh/backup_known_hosts --confirm-owned-store
# pull 使用同样参数，将 --file 改为本地目标；其父目录须已存在、归本人所有且 0700。
# status 使用同样参数但不需要 --file；检查远端文件权限和预期 SHA-256。
```

仅使用显式密钥、BatchMode 与严格 known-host 校验，禁用密码/交互认证、SSH agent、用户 SSH config、转发与自动信任新主机。两端需 Linux/Python 3，客户端需 OpenSSH；不自动安装、不保存密码、不迁移密钥、不修改 SSH 服务。连接超时 10 秒，传输 `--timeout` 默认 300 秒、允许 1–3600 秒；失败返回非零，手动重试。远端路径只接受规范绝对路径的字母/数字/下划线/点/横线，文件名必须为简单 `.tar.gz` basename。

私有临时文件接收完成、SHA-256 一致后才原子发布；使用 no-clobber hard-link publication 避免 rename 覆盖并发目标，随后移除临时名。已有同哈希私有普通文件允许幂等重试，不同内容、软链接、额外硬链接、特殊文件或不安全目录拒绝。push 先冻结并完整校验本地归档；pull 在本地再次检查 SHA-256、清单范围与压缩完整性，从不自动解压。源文件始终保留，临时失败清理；断电/强杀可能留下私有 `.transfer-*`，须人工审查。操作期间须暂停同账户外部写入者；存储目录应专用于归档。无自动调度、保留删除或旧 cron 迁移。

SHA-256 证明与可信预期字节一致，**不是归档作者签名或真实性证明**；SSH host key 认证连接端点。请独立保管可信摘要与 host key。验证目标：Linux 42 基础 + 165 行为测试，真实隔离 SSH 21 检查，Compose 13、市场 20、TLS 34。SSH 使用单台服务器临时 sshd、loopback 高端口、独立配置/密钥/authorized_keys，结束清理；不是两主机灾难恢复演练。公共 ACME、Cloudflare、Telegram 仍待真实凭据验证。

## v1.10.0 集群节点安全导入/导出（历史）

```bash
fusionbox cluster export /root/nodes.json
fusionbox cluster import /root/nodes.json --dry-run
fusionbox cluster import /root/nodes.json --confirm
```

G64 本批仅完成节点清单迁移：版本 1 JSON 包含 `format: fusionbox-cluster-nodes`、`version: 1`、`nodes`，每项仅 `id/user/host/port`。不接受密码、私钥、SSH 选项或命令，不导出 SSH 配置/known_hosts，不连接节点。默认只预览，确认后合并；所有同名节点（即使字段相同）拒绝，无覆盖模式。支持严格 DNS/IPv4/裸 IPv6；不支持 IPv6 zone ID、方括号地址或隐式 SSH 用户。上限 4096 节点/输入 1 MiB。

本地继续使用 `nodes.conf` 的 `name|user@host|port` 格式；合法旧记录可直接读取/导出，不自动迁移或改写。确认合并/增删才原子写入规范化记录（0600），原节点字段保留，导入源文件不变。旧文件中的无用户地址、重复 ID、额外字段或不安全字段必须先人工修复，拒绝静默丢弃。节点目录要求操作者拥有且不可被其他用户写入；文件必须操作者拥有、私有 0600/0400、单硬链接，拒绝所有路径软链接。导出目标必须不存在，父目录须已存在；绝不覆盖既有文件。导入源也需私有权限。新增/删除/导入/导出共享非阻塞 flock，冲突报错后重试；执行从锁内校验的快照读取，快照后节点变更不改变本次目标。外部手工写入者须暂停。

菜单节点管理增加导入/导出。Linux 验证目标：42 基础 + 150 行为（新增 14），Compose 13、市场 20、TLS 34 保留。真实集群连接、批量任务、SSH 密钥/配置迁移均未验证，也未纳入本批。

## v1.9.0 自备证书刷新与实际入口状态（历史）

新增 `fusionbox market managed tls-refresh nginx --confirm`：在注册表锁内重新检查当前登记的 PEM/私钥、SAN、有效期与匹配关系，通过 Nginx 校验后重载，并有界等待本机 SNI 入口实际提供新证书 SHA-256。`status` 显示到期时间、剩余完整天数和本机实际证书是否匹配；本机身份探测不校验 CA 信任，不能替代公共链/主机名验证。

刷新仍不复制、修改或删除用户证书/私钥，无私钥快照。必须先暂停外部证书与 Nginx 配置写入者；外部覆盖了原文件后无法恢复旧文件。校验失败不重载；重载或实际证书确认失败返回失败并保留私有 `.tls-refresh.json` journal，报告运行状态未知，不声称回滚成功。旧工作进程可能仍在服务，但不能保证。修复原路径文件后显式重试同一命令，确认成功才清除 journal；期间其他受管变更被阻止，状态仍可查看。未知 journal 拒绝覆盖，不自动签发/续期，不安装 Certbot hook。

本批验证目标：Linux 42 基础 + 136 行为、Compose 13、市场 20、域名/TLS 34 项；包含真实外部文件轮换、失败后旧证书仍提供服务、显式恢复、过期/错配拒绝，以及读取失败、跨日边界和连续失败回归。完整发布以最终提交归档测试结果为准。

## v1.8.1 自备证书 HTTPS（历史）

受管域名可显式启用已有 PEM 证书与私钥。先创建域名映射，再启用 TLS；默认 HTTPS 443 并将 HTTP 重定向到 HTTPS，`--tls-port` 可选独立端口，`--no-redirect` 显式保留 HTTP 服务。

```bash
fusionbox market managed tls nginx --cert /root/certs/fullchain.pem --key /root/certs/key.pem --confirm
fusionbox market managed status nginx
fusionbox market managed tls nginx --disable-tls --confirm
```

依赖已安装 OpenSSL。只引用操作者提供的文件，不复制、删除、输出私钥，也不自动 chmod。要求绝对规范 ASCII 路径、无软链接/硬链接、当前操作者拥有的普通文件；私钥权限 0600/0400，证书不得组/全局可写，父目录不可被其他用户写入（系统 sticky 临时目录除外）。不支持加密私钥、CN 回退或通配 SAN；验证 PEM 可解析、精确 DNS SAN、有效起止时间、证书和私钥公钥一致。状态重新校验当前文件并显示到期时间；这些检查不证明公共 CA 信任、完整证书链、DNS 或公网可达性。

沿用自有配置、冲突检测、暂存/整体 Nginx 校验、重载失败回滚与双重失败 journal。更新保留 TLS；卸载 HTTP/HTTPS 均返回 503，重装验证证书后恢复 TLS；停用恢复 HTTP 并保留原证书/私钥文件。外部证书或配置写入者必须暂停；证书更换后需重新执行 tls 命令校验并重载，无自动续期。证书文件失效导致 Nginx 无法校验时需人工修复原文件；重装入口失败仍返回失败，不保证应用与入口共同原子恢复。

隔离夹具生成 `test.local` 自签名证书并以 `curl --cacert` 严格验证真实 TLS 握手（不使用 `-k`）；错误主机名、过期证书、私钥不匹配被拒绝且状态不变。这是自签名测试信任，**不是公开 CA/ACME 验证**。未调用任何外部签发服务，未改生产 443。Linux 42 基础 + 128 行为、Compose 13、市场 20、域名/TLS 24 项检查；详见实施跟踪。ACME/Cloudflare/Telegram 与其余待办未宣称完成。

## v1.7.0 受管应用 HTTP 域名入口（历史）

受管 Nginx 支持独立自有宿主 Nginx 配置，不复用旧站点写入器。依赖 Linux、Python 3 标准库、Docker Compose v2 与已运行的宿主 Nginx；宿主配置必须已有 `include /etc/nginx/conf.d/*.conf;`。不安装/改写主配置、不修改防火墙。操作前暂停其他 Nginx 配置写入者，FusionBox 的锁只能协调自身操作。

```bash
fusionbox market managed domain nginx --domain app.example.com --confirm
fusionbox market managed status nginx
fusionbox market managed domain nginx --remove-domain --confirm
# 可选独立 HTTP 端口（默认 80）
fusionbox market managed domain nginx --domain app.example.com --listen 18080 --confirm
```

严格限制小写 ASCII DNS 域名、固定 `/` 路径、来自受管登记的 `127.0.0.1` 上游；拒绝 URL/IP/通配符/配置注入与未知配置覆盖。读取 `nginx -T` 检测其他站点域名冲突；正则 server_name 保守拒绝。配置路径固定为 `/etc/nginx/conf.d/fusionbox-market-fb-market-nginx.conf`，校验 token 与完整内容；先暂存 `nginx -t -c`，再校验整体配置并重载。失败恢复旧配置并再次校验/重载；双重失败保留 `.domain-recovery.json` 并阻止后续变更，需人工核对 before/after、实际文件与运行配置后恢复。强杀/断电不保证跨文件原子性。

更新保留映射；卸载先将自有入口改为 503，保留域名设置，避免端口被其他进程复用时错误转发；重装沿用原上游端口并恢复映射。存在映射时禁止更换端口或 `--auto-port`，需先显式移除映射。应用重装成功但域名重载失败仍返回失败，应用可能运行而入口保持暂停，按恢复信息处理。

这是 **HTTP-only 域名映射**，不是 HTTPS/ACME 集成；TLS 明确不可用，没有签发或验证真实证书。DNS/公网可达性需自行配置和验证。默认直接访问仍仅限 localhost，域名映射不会封锁本机上游访问，不声称 `domain_only` 防火墙隔离。市场菜单 6、help、status 均提供入口。更多应用、迁移、真实 ACME/Cloudflare/Telegram 仍待后续。

## v1.6.1 保留数据重装与端口探测（历史）

受管 Nginx 新增 `reinstall --confirm --reuse-data`，只接受已卸载且无容器、归属正确的保留卷、未改动配置与可用的原镜像 ID；不拉取新镜像、不新建替代数据卷。成功后恢复服务并保留静态内容；失败尝试清理本次创建且归属验证通过的容器，恢复原配置，保留原登记/数据。清理失败明确要求人工检查，不删除未知资源。强杀/断电仍需人工检查，不提供跨文件原子事务。

```bash
fusionbox market managed reinstall nginx --confirm --reuse-data
fusionbox market managed install nginx --port 8080 --auto-port --confirm
fusionbox market managed reinstall nginx --auto-port --confirm --reuse-data
```

`--auto-port` 从首选值起最多检查 20 个 localhost 端口（上限 65535）；重装默认使用原端口，首次安装默认 8080。占用时探测下一端口，磁盘/权限等错误不忽略。探测不是端口预留；Docker 实际绑定或健康失败仍返回失败。市场菜单选项 6、help 和卸载状态提示提供入口。此批仅完善原有生命周期，不扩展应用目录、公网/域名访问或数据库迁移。

## v1.6.0 受管应用生命周期基础

新增独立的 `market managed` 入口，首批只支持低占用 Nginx 静态站点。既有软件包/第三方安装入口保持独立，不自动接管。复用 Compose 注册表 `/var/lib/fusionbox/compose-projects`、全局 flock 与原子 0600 写入，目录 0700；生成固定结构 Compose JSON，不 source/eval 注册数据。安装检查端口与注册表/Docker 数据盘至少 256 MiB 可用空间；仅绑定 localhost，64 MiB 内存、0.5 CPU、64 PID、日志大小有限制。

```bash
fusionbox market managed catalog
fusionbox market managed install nginx --port 8080 --confirm
fusionbox market managed status nginx
fusionbox market managed update nginx --confirm
fusionbox market managed uninstall nginx --confirm
# 已生成的项目也可使用现有备份入口（需确认停写）
fusionbox panels compose-backup backup fb-market-nginx /root/nginx.tar.gz --confirm-stop-writers
```

安装必须通过容器健康检查才成功；状态显示归属类型、事务状态、健康与本地地址。更新拉取固定目录中的 `nginx:stable-alpine`，比较实际 image ID；保留前一镜像记录，用不可变本地 image ID 部署，失败尝试回滚并返回失败。内容卷以只读方式挂入 Nginx，更新不会执行内容迁移。卸载只停止/删除经过归属检查的容器，**保留具名数据卷、配置与登记**，无自动数据删除。数据目录为 `fb-market-nginx_data`，可通过 Docker volume inspect 定位并人工部署静态内容；默认首页为 Nginx 欢迎页。

失败安装保留创建的资源与私有恢复记录，使用 status 检查后确认 uninstall；不会报告成功或删除未知资源。卸载后不自动重新安装/认领保留卷，需人工恢复；配置漂移、未知归属、共享卷拒绝更新。更新/回滚双重失败返回人工恢复要求，保留旧镜像记录和数据，不保证服务可用。进程被强杀或断电后检查登记状态、Compose 与 `.previous.json`，不得与外部 Docker/Compose 操作并发。锁只协调 FusionBox；端口预检后仍可能发生竞争，最终以 Docker 和健康结果为准。仅支持本机 Docker socket、Linux/Python 3/Compose v2+；尚无自动端口分配、远程部署、域名/证书接入或任意应用迁移。

验证结果见本版本实施跟踪。真实 ACME、Cloudflare、Telegram 仍未验证。

## v1.5.1 恢复双重失败停机保护

修复 v1.5.0 的不安全默认：恢复和回滚同时失败时，登记项目保持停止，不执行任何 start，返回失败并报告安全归档路径和人工干预要求。备份失败/恢复前安全备份失败（未改数据）仍恢复原运行状态；恢复失败且回滚成功才允许恢复原运行状态。部分容器重启失败会继续尝试其他原运行容器，但整体返回失败，明确报告失败数量与可能部分运行，不宣称恢复成功。安全归档路径在变更前输出，重启失败时仍可定位。

Linux 42 基础 + 96 行为测试全通过，零跳过；真实隔离双容器 Compose 夹具 13 断言，包括双重失败无重启、停止状态和保留安全副本。测试专用容器/卷/网络已确认清理。

## v1.5.0 受管 Compose 项目备份与恢复

Docker 菜单的 Compose 入口现在支持显式登记本机单文件 Compose 项目，然后执行受管备份/同项目恢复。登记需要确认项目归属，使用规范化 Compose 路径和项目名；注册表与全局 `flock` 使用 0700/0600 私有权限。操作只允许本机 Docker socket、已有 Compose 容器、local named volumes；拒绝 bind、external、anonymous、共享到其他项目、非 local driver、特权/设备/secret/config/tmpfs 等不受支持资源，不把任意宿主路径打进归档。

备份/恢复前必须确认所有外部写入者已停止。程序仅停止该登记项目原本运行的容器，记住原本停止的容器并保持停止；成功或无数据损坏的失败路径尝试恢复原运行状态；恢复和回滚双重失败保持停止。备份包含 Compose 文件、解析后的配置、容器运行元数据和具名卷内容，带 SHA-256 manifest。恢复在停写前完整校验归档、项目身份、Compose 内容、卷范围和压缩尾部；停写后先保留安全备份，失败尝试回滚并保留安全归档及错误状态。恢复不自动执行任意 Compose 文件，不删除项目外资源，不输出元数据内容或 Docker 错误正文。

```bash
fusionbox panels compose-backup register <project> <compose.yaml> --confirm-owned-import
fusionbox panels compose-backup backup <project> <archive.tar.gz> --confirm-stop-writers
fusionbox panels compose-backup restore <project> <archive.tar.gz> --confirm-stop-writers
```

Linux 验证：42 项基础检查 + 95 项行为测试全通过、零跳过；真实隔离 Compose 夹具包含两个容器（一个初始运行、一个初始停止）和具名卷，成功备份/恢复、注入备份失败、注入恢复失败并成功回滚、原状态/内容/安全副本共 10 项断言通过；回滚失败另有隔离单元测试，容器、卷、网络已确认清理。此范围不宣称数据库一致性、bind/external 卷、远端 Docker、两主机迁移或任意 Compose 应用支持。真实 ACME/Cloudflare/Telegram 仍待凭据验证。

恢复仅限原登记项目与未变更的 Compose/resolved 配置，不重建容器或镜像；不包含容器可写层、镜像包、ACL/xattr，不能当作整机迁移。卷文件仅支持目录和常规文件（链接/特殊文件拒绝）。归档可能含密码，必须私密保存；SHA-256 不是签名。需预留归档与安全副本空间；SIGKILL/断电不能保证自动重启或原子恢复，应人工检查项目状态与注册表目录下安全归档。恢复与回滚同时失败时项目保持停止，返回失败并要求人工使用安全归档恢复，不启动可能损坏的数据。不要与外部 Compose 操作并行；锁只协调 FusionBox。

## v1.4.4 备份保留与校验恢复

网站数据菜单 → 每日配置任务新增立即快照、登记归档列表、保留数量预览/确认执行和校验恢复。默认不删除，cron 也不自动清理。只有本版本任务成功写入 `inventory.json` 的归档才受保留策略管理；删除前检查所有登记归档 SHA-256、范围和压缩完整性，至少保留最新 1 份。未知文件、旧版本归档和手动备份不自动认领、不按通配符删除。中断可能留下未登记归档或失效记录，需人工检查；校验失败会阻止后续清理。

```bash
python3 /etc/fusionbox/src/lib/backup_jobs.py retention demo --keep 7                 # 仅预览
python3 /etc/fusionbox/src/lib/backup_jobs.py retention demo --keep 7 --enable-delete # 本次执行
python3 /etc/fusionbox/src/lib/backup_jobs.py restore demo --archive <登记文件名> --ack-stopped-writers
python3 /etc/fusionbox/src/lib/archive.py verify web <归档路径>                      # 只读校验
```

恢复前必须停止配置/数据写入，校验 gzip 尾部和全部文件后才开始暂存；替换清单目录、保留旧目录，不自动重载服务。任务运行、保留和恢复共用 Linux flock。SHA-256 用于本地完整性检查，不是数字签名；恢复不保证断电原子性。

Linux 验证：42 项基础检查 + 84 项行为测试全通过、零跳过；新增 6 项覆盖保留预览/删除、未知文件保留、损坏阻断、链接拒绝、确认恢复和登记失败。真实隔离 Docker 卷离线往返另通过内容、权限、恢复副本 3 项断言并清理夹具。该测试只验证文件归档原语，不是完整 Compose/数据库备份认证。Docker 菜单明确 export 不含卷/运行配置，禁用旧 Compose 全目录打包与向 `/` 解压入口。受管 Compose 项目登记、卷/运行元数据、一致停写与失败重启、远端迁移仍待实现；ACME/CF/TG 无真实凭据，未验证。

## v1.4.3 每日配置备份任务

网站数据菜单选项 3 提供创建、列表/状态、删除自有任务与旧 cron 检测。仅备份 `/etc/nginx`、`/etc/caddy` 到本地 `/var/lib/fusionbox/backup-jobs/<id>/`，使用带 `config` 清单范围的归档；不含站点/数据库/容器数据、不传输远端、不停止服务。必须明确确认计划时段没有配置写入者；含链接或特殊文件时拒绝发布。任务使用 Linux flock、私有权限、原子状态和完整归档发布，失败没有可用的半成品。删除任务保留归档，不自动清理磁盘。

依赖 Python 3 标准库和已运行的 cron 服务，菜单先检查 Python；无需 pip。旧任务只报告文件/行号，不输出可能含凭据的命令、不自动改写：历史远程全量任务与新配置范围不等价。恢复需先停止配置写入，并使用 `python3 /etc/fusionbox/src/lib/archive.py restore config <归档路径>`，替换整个清单目录且保留旧目录，不自动重载服务。

## v1.4.2 通知与区域状态修复

Telegram 三条发送路径共用 stdin curl 配置，不把 token 放进 curl 参数或持久临时文件，并检查 HTTP 退出码与 JSON `ok: true`。生成脚本须重新运行安装/更新菜单部署。资源通知发送失败不进入冷却；流量动作失败不写完成标记，下一检查周期重试（成功发送后其他动作失败可能重复通知）。Cloudflare 自适应状态/初始级别按 Zone ID 隔离，切换配置不复用其他区域状态；卸载保留每区域恢复记录且不改变远端安全级别。API 全部为模拟验证，真实账户未验证。

旧远程定时备份生成的 tar 不兼容清单恢复，新建任务入口暂时拒绝执行；已有 cron 不自动删除，需人工审查。迁移安全归档与远端传输仍待后续。

## v1.4.1 可靠性修复与验证范围

本批保留并验证安装器事务回滚和代理命令归属修复；补齐证书负天数、重载失败、调度文件写入检查、集群任务失败传播、DNS 地址校验及暂存替换。系统/站点手动备份改用 Python 3 标准库：私有临时归档、清单与范围校验、成功后发布；恢复拒绝旧无清单归档、路径穿越、链接和特殊文件，分目录切换并保留恢复前目录，切换失败尝试回滚。恢复会替换清单中的整个目录，不自动重载服务；需先停止写入服务。此机制不是数据库快照或跨目录原子事务，断电/强杀后需人工恢复。包含软链接的配置需人工处理，不能直接使用此保守备份入口。

本批 Linux 隔离验证：42 项基础检查、67 项行为测试全部通过，零跳过；不触碰线上 SSH、DNS、sysctl、防火墙或现有容器卷。外部上游安装器、真实 ACME/Cloudflare/Telegram 未验证。TG token 参数暴露、流量重试和 CF 分区域状态已在 v1.4.2 修复；远程定时备份迁移仍待后续。

### v1.4.0 已有运维能力

新增系统 DNS/主机名/hosts/软件源/日志菜单、自定义 Swap、流量告警与 Telegram 资源告警、分级网络参数优化；新增 VPS 评测列表、Docker 镜像配置合并与回滚、证书状态/续期调度检查、站点清单/删除/别名、基础 fail2ban 防护、Cloudflare 辅助工具、集群任务与游戏服务管理。

- 游戏存档使用 Compose 解析出的真实卷名；恢复先验证归档、停止服务、备份现状，失败时尝试回滚，再恢复原运行状态。需要 Python 3、Docker Compose 和 Alpine 镜像。
- 网络优化保存首次修改前的实际 sysctl 值；DNS 管理由 systemd-resolved 或符号链接接管时拒绝覆盖。安装与卸载保留 `/etc/fusionbox` 中的业务状态和密钥权限。
- 续期管理先检查系统 certbot timer/cron，避免重复调度。没有自建续期脚本不代表证书一定过期；实际 ACME 签发/续期需要可解析域名及挑战条件，本批未验证。
- 安全测试不执行真实安装、不改 SSH/防火墙、不关机。Linux 上验证 42 项基础检查、12 项隔离行为测试；另以独立 Compose 项目验证卷解析、备份、恢复、服务恢复与清理共 6 项断言。Windows 的符号链接测试需权限，Linux 无此跳过。
- Telegram 仅模拟响应成功/失败；Cloudflare 未接入真实账户，自动防护与资源告警属于需要自行验证的可选能力。防 CC 仅匹配宿主 Nginx 标准日志的 4xx 请求，不等于完整 DDoS 防护，也未覆盖 Docker 防火墙链。
- 镜像源按运行环境验证，移除已失效的 USTC/网易/百度 Docker 预设；其他第三方镜像和远程评测脚本不保证可用。评测会执行外部代码，需阅读来源并确认。

候选需求逐项状态见 [实施跟踪](docs/implementation-status.md)。应用市场扩容、通用迁移、站点克隆、SSH 加固等后续项没有写成已完成。

## 功能概览

| 模块 | 命令 | 功能 |
|------|------|------|
| 代理管理 | `fusionbox proxy` | 多后端代理 (Xray/v2ray/233boy sing-box/Clash.Meta) |
| 系统管理 | `fusionbox system` | BBR/基准测试/备份/SSH/防火墙/定时任务/磁盘/时区/回收站 |
| 网络工具 | `fusionbox network` | IP查询/流媒体检测/测速/DNS/路由追踪/端口检测 |
| 网站部署 | `fusionbox web` | LNMP/SSL/17种应用部署/反向代理/L4转发/站点备份 |
| 面板工具 | `fusionbox panels` | Docker完整管理/宝塔/Aapanel/FRP/Aria2 |
| 应用市场 | `fusionbox market` | 80+应用一键安装 (10个分类) |
| WARP管理 | `fusionbox warp` | Cloudflare WARP 安装/Proxy模式/流媒体解锁 |
| 后台工作区 | `fusionbox workspace` | Screen/Tmux 会话管理 |
| 集群控制 | `fusionbox cluster` | 多服务器批量管理/游戏服务端/Oracle防回收/k命令 |

---

## 模块详细功能

### 1. 代理管理 (`fusionbox proxy`)

多后端通用代理管理，支持一键安装和配置：

- **支持后端**：Xray-core、v2ray-core、**233boy/sing-box（推荐）**、Clash.Meta
- **支持协议**：VLESS(含 Reality)、VMess、Trojan、Hysteria2、TUIC、Shadowsocks、SOCKS5
- **传输方式**：TCP、WebSocket、gRPC、HTTPUpgrade
- **配置管理**：自动合并多配置、分享链接生成
- **协议适配**：FusionBox 自带配置生成针对 Xray/v2ray 内核；sing-box 后端由社区最佳实践的 [233boy/sing-box](https://github.com/233boy/sing-box) 脚本接管（安装时自动创建 REALITY 配置，支持 TUIC/Hysteria2 等全协议）；添加配置时自动校验拒绝后端不支持的协议组合

```bash
fusionbox proxy install          # 安装代理核心（4选1，sing-box 走 233boy 脚本）
fusionbox proxy add              # 添加代理配置（按后端自动校验协议）
fusionbox proxy sb               # 进入 233boy sing-box 交互主菜单
fusionbox proxy sb add           # 透传：添加 sing-box 配置（同 sing-box add）
fusionbox proxy sb url           # 透传：生成分享链接
fusionbox proxy list             # 列出所有配置
fusionbox proxy start            # 启动代理服务
fusionbox proxy stop             # 停止代理服务
fusionbox proxy restart          # 重启代理服务
fusionbox proxy status           # 查看代理状态（含 233boy sing-box 实例）
fusionbox proxy url <名称>       # 生成分享链接
fusionbox proxy del <名称>       # 删除配置
fusionbox proxy bbr              # 启用 BBR 加速
```

### 2. 系统管理 (`fusionbox system`)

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
- **时区管理**：常用时区一键切换、NTP 时间同步
- **回收站管理**：安全删除/恢复/清空

```bash
fusionbox system info            # 查看系统信息
fusionbox system bbr             # BBR 管理
fusionbox system benchmark       # 运行性能测试
fusionbox system monitor         # 实时系统监控
fusionbox system backup          # 备份系统配置
fusionbox system update          # 更新系统软件包
fusionbox system clean           # 系统清理
fusionbox system tools           # 系统工具子菜单
fusionbox system users           # 用户管理 (list/add/del/sudo/unsudo/passwd)
fusionbox system hardening       # SSH 加固：新建密钥用户并收紧 root 登录
fusionbox system fail2ban        # Fail2Ban 面板 (状态/解封/日志/参数/卸载)
fusionbox system env             # 环境变量管理 (list/show/check/edit)
fusionbox panels docker port-block  # 容器端口封禁 (DOCKER-USER, list/add/del)
fusionbox panels docker uninstall   # Docker 一键卸载 (YES 门禁)
fusionbox workspace work            # 编号工作区 (tmux work1-10, 命令注入)
fusionbox cluster sshout            # SSH 出站收藏 (add/list/rm/connect)
fusionbox market managed install uptime-kuma / ddns-go   # 受管模板扩容
fusionbox web tune                      # 调优档位 (standard/high/restore)
fusionbox web brotli                    # brotli 压缩开关
fusionbox system rsync                  # rsync 同步任务 (add/list/run/cron)
fusionbox update --cron on|off          # 自动更新开关 (每周)
fusionbox market managed install new-api  # LLM API 网关受管模板
fusionbox market managed install lobe-chat/open-webui/n8n/openlist/navidrome  # 五款新模板
fusionbox system file                   # 文件管理器 (ls/cat/cp/mv/del/tar/send)
fusionbox web clone                 # 站点克隆 (目录+配置+可选 WP 库)
fusionbox web uninstall-lnmp        # 卸载 LNMP (YES 门禁+配置备份)
fusionbox system sshkey          # SSH 密钥管理
fusionbox system firewall        # 防火墙管理
fusionbox system cron            # 定时任务管理
fusionbox system disk            # 磁盘管理
fusionbox system timezone        # 时区管理
fusionbox system trash           # 回收站管理
```

### 3. 网络工具 (`fusionbox network`)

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

### 4. 网站部署 (`fusionbox web`)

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

### 5. 面板与工具 (`fusionbox panels`)

服务器面板和常用工具管理：

**Docker 完整管理 (`fusionbox panels docker`)：**
- Docker 安装入口；完整 Docker 卸载尚未实现
- 容器管理 (启动/停止/重启/删除/日志/终端/资源占用)
- 镜像管理、Docker Compose 项目管理
- 旧容器端口开关已禁用（DNAT 映射缺失）；IPv6 网络配置入口保留
- daemon.json 编辑 (镜像加速/日志限制/DNS)
- 备份/迁移/恢复 (容器/镜像/Compose项目)
- 网络管理/卷管理/垃圾清理

**服务器面板：** 宝塔、Aapanel、X-UI 一键安装

**实用工具：** Aria2、Rclone、FRP 内网穿透、哪吒监控

```bash
fusionbox panels docker          # Docker 完整管理
fusionbox panels bt              # 安装宝塔面板
fusionbox panels frp             # 安装 FRP 内网穿透
fusionbox panels aria2           # 安装 Aria2
fusionbox panels rclone          # 配置 Rclone
fusionbox panels nezha           # 安装哪吒监控
```

### 6. 应用市场 (`fusionbox market`)

80+ 常用软件一键安装，覆盖十大分类：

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

### 7. WARP 管理 (`fusionbox warp`)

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

### 8. 后台工作区 (`fusionbox workspace`)

终端会话管理：

- **Screen 管理**：创建/列出/进入/终止 screen 会话
- **Tmux 管理**：创建/列出/进入/终止 tmux 会话

```bash
fusionbox workspace screen       # Screen 管理
fusionbox workspace tmux         # Tmux 管理
fusionbox workspace list         # 列出所有后台会话
```

### 9. 集群控制与工具 (`fusionbox cluster`)

多服务器管理和实用工具：

**集群管理：** 添加/删除节点、批量执行命令、同步文件

**游戏服务端 (`fusionbox cluster game`)：**
- Minecraft Java 版 (Paper)、Minecraft Bedrock 版
- Terraria、Palworld (幻兽帕鲁)

**Oracle Cloud (`fusionbox cluster oracle`)：** 防回收保活脚本、OCI CLI 安装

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
fusionbox cluster oracle         # Oracle Cloud 防回收
fusionbox cluster kcmd           # 配置 k 命令快捷方式
```

---

## 快速安装

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/motao123/FusionBox/main/install.sh)
```

## 使用方法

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
fusionbox uninstall   # 卸载 FusionBox 本体（不动各模块安装的服务）
fusionbox help        # 查看帮助

# 模块帮助
fusionbox <模块> help # 查看模块详细帮助
```

## 系统要求

- **操作系统**：Debian/Ubuntu/CentOS/RHEL/Fedora/Alpine
- **架构**：amd64(x86_64) / arm64(aarch64)
- **权限**：需要 root 权限运行
- **依赖**：bash、curl（安装脚本会自动安装缺失依赖）

## 项目结构

```
FusionBox/
├── fusion.sh                  # 主入口脚本
├── install.sh                 # 一键安装脚本
├── version.txt                # 版本号
├── README.md                  # 项目文档
├── configs/
│   └── config.yaml            # 默认配置文件
├── src/
│   ├── init.sh                # 初始化脚本
│   ├── lib/
│   │   └── common.sh          # 公共函数库
│   ├── i18n/
│   │   ├── en.sh              # 英文语言包
│   │   └── zh_CN.sh           # 中文语言包
│   └── modules/
│       ├── proxy.sh           # 代理管理模块
│       ├── system.sh          # 系统管理模块
│       ├── network.sh         # 网络工具模块
│       ├── web.sh             # 网站部署模块
│       ├── panels.sh          # 面板与工具模块
│       ├── market.sh          # 应用市场模块
│       ├── warp.sh            # WARP 管理模块
│       ├── workspace.sh       # 后台工作区模块
│       └── cluster.sh         # 集群控制模块
├── templates/
│   ├── nginx/
│   └── docker/
└── tests/
    ├── test_basic.sh          # 基础测试
    └── comprehensive_test.sh  # 综合测试
```

## 安全与健壮性（v1.2.0）

v1.2.0 对全项目做了一轮安全审计与真机功能实测（Ubuntu 24.04 全模块 80+ 项），主要改进：

**安全**
- 第三方面板/工具安装源全部改为 HTTPS，远程脚本先落地临时文件再执行（不再 `curl | bash`）
- 代理密码/UUID 改用 CSPRNG 生成（旧版为 `sha256(时间戳)`，熵≈0）；配置文件 `600`、配置目录 `700`
- Aria2 RPC 密钥随机化（旧版硬编码且公网监听）；Minecraft RCON 密码随机化
- 危险操作默认拒绝：`confirm` 空输入不再视为同意；系统恢复/防火墙重置/mkfs 需输入大写 `YES`
- 修复 MySQL 建用户 SQL 注入与密码经进程列表泄露；修复 crontab/iptables/nginx 配置多处注入面
- SSH 加固顺序修正（先放行防火墙再重启 sshd）；禁用密码登录前强制校验密钥存在
- 修复自更新链路（函数遮蔽 + 仓库地址不一致）

**健壮性**
- 安装脚本事务化：下载解压成功后才替换现有安装；补上缺失的离线本地安装分支
- 修复软链接安装后命令不可用的问题（`$0` 路径解析）
- 修复 Web L4 转发在原生 Ubuntu 上必然失败的问题（自动安装 nginx stream 模块，失败回滚主配置）
- 应用部署/代理服务失败不再谎报成功；Docker Compose 部署失败返回错误
- 全部交互菜单在 stdin 关闭（CI/管道）时安全退出，不再死循环
- 新增 `fusionbox uninstall` 完整卸载；版本号统一从 version.txt 读取

## 更新日志

### v1.3.0

- **代理管理集成 [233boy/sing-box](https://github.com/233boy/sing-box)**：`fusionbox proxy install` 选择 sing-box 后端时由该社区脚本接管（安装全自动、自动创建 REALITY 配置，支持 TUIC/Hysteria2 等全协议）
- 新增 `fusionbox proxy sb [参数]`：无参数进入 233boy 交互主菜单，带参数原样透传（`sb add` / `sb url` / `sb del` / `sb status`…）
- 代理状态与总状态页并列显示 233boy sing-box 实例；`proxy uninstall` 支持联动卸载
- 修复：只装 233boy sing-box（无自有后端）时 `proxy status` 误显示"未安装"、`proxy add` 不给正确引导

### v1.2.0

- 全项目安全加固与真机功能实测（详见下方"安全与健壮性"）；新增 `fusionbox uninstall`；CI 增加测试卡发布
