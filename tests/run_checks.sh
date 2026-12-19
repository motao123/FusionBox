#!/usr/bin/env bash
# FusionBox v1.35.0 regression checks.
#
# These checks lock in the shipped UX fixes: dependency preflight, backup scope
# skipping, Chinese help for raw passthrough subcommands, i18n coverage, CPU
# accounting, numbered workspace slots, update changelog display, long-task
# stage progress and the SSH-resident workspace. They must run without root,
# without Docker and without network access so CI stays deterministic.

set -uo pipefail

# Windows（Git Bash）提示：本套件按 Linux 口径设计。python3 可能解析到
# WindowsApps 占位 stub，依赖 fcntl 的检查项在 Windows 上必然假红——
# 最终口径以 Linux（本地 WSL/验证服务器）为准，详见 tests/README.md。
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)
    export PYTHONUTF8=1
    printf '[提示] Windows 环境：已启用 UTF-8；依赖 fcntl 的少数检查项会假红，最终口径以 Linux 为准。\n' >&2 ;;
esac

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$REPO_ROOT/src"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

PASS=0
FAIL=0
FAILED_NAMES=()

ok()   { PASS=$((PASS + 1)); printf '  \033[32mPASS\033[0m %s\n' "$1"; }
bad()  { FAIL=$((FAIL + 1)); FAILED_NAMES+=("$1"); printf '  \033[31mFAIL\033[0m %s\n' "$1"; }

# check <name> <expected-substring> <command...>
check_contains() {
  local name="$1" needle="$2"; shift 2
  local out
  out="$("$@" 2>&1)"
  if grep -qF -- "$needle" <<<"$out"; then
    ok "$name"
  else
    bad "$name (期望包含: $needle)"
    printf '%s\n' "$out" | sed 's/^/       | /' | head -15
  fi
}

check_absent() {
  local name="$1" needle="$2"; shift 2
  local out
  out="$("$@" 2>&1)"
  if grep -qF -- "$needle" <<<"$out"; then
    bad "$name (不应包含: $needle)"
    printf '%s\n' "$out" | sed 's/^/       | /' | head -15
  else
    ok "$name"
  fi
}

check_exit() {
  local name="$1" want="$2"; shift 2
  "$@" >/dev/null 2>&1
  local got=$?
  if [[ "$got" == "$want" ]]; then ok "$name"; else bad "$name (exit=$got, 期望 $want)"; fi
}

section() { printf '\n\033[1m== %s ==\033[0m\n' "$1"; }

# ---------------------------------------------------------------------------
section "1. 语法 / 导入"
# ---------------------------------------------------------------------------
for f in "$REPO_ROOT/fusion.sh" "$REPO_ROOT/install.sh" "$SRC/init.sh" \
         "$SRC/lib/common.sh" "$SRC/lib/deploy.sh" "$SRC"/modules/*.sh "$SRC"/i18n/*.sh; do
  if bash -n "$f" 2>/dev/null; then ok "bash -n $(basename "$f")"; else bad "bash -n $f"; fi
done
if PYTHONDONTWRITEBYTECODE=1 python3 -m py_compile "$SRC"/lib/*.py "$REPO_ROOT"/scripts/*.py 2>/dev/null; then
  ok "python 语法编译"
else
  bad "python 语法编译"
fi

# ---------------------------------------------------------------------------
section "2. P2: 裸透传入口无参输出中文帮助"
# ---------------------------------------------------------------------------
check_contains "market_apps.py 无参 -> 中文" "受管应用生命周期" \
  python3 "$SRC/lib/market_apps.py"
check_absent "market_apps.py 无参不暴露 argparse 英文" "the following arguments are required" \
  python3 "$SRC/lib/market_apps.py"
check_contains "compose_backup.py 无参 -> 中文" "受管 Compose 备份" \
  python3 "$SRC/lib/compose_backup.py"
check_absent "compose_backup.py 无参不暴露 argparse 英文" "the following arguments are required" \
  python3 "$SRC/lib/compose_backup.py"
check_contains "docker_migration.py 无参 -> 中文" "Docker 离线迁移" \
  python3 "$SRC/lib/docker_migration.py"
check_absent "docker_migration.py 无参不暴露 argparse 英文" "the following arguments are required" \
  python3 "$SRC/lib/docker_migration.py"
check_contains "market_apps.py 非法参数 -> 中文" "参数有误" \
  python3 "$SRC/lib/market_apps.py" bogus-action

# ---------------------------------------------------------------------------
section "3. P2: docker / compose 前置检查给中文原因"
# ---------------------------------------------------------------------------
STUB="$WORK/stub"
mkdir -p "$STUB"
# docker CLI present, daemon OK, compose subcommand missing.
cat > "$STUB/docker" <<'DOCKER'
#!/usr/bin/env bash
if [[ "$1" == "--host" && "$3" == "info" ]]; then exit 0; fi
if [[ "$1" == "--host" && "$3" == "compose" ]]; then exit 1; fi
exit 0
DOCKER
chmod +x "$STUB/docker"
check_contains "缺 compose v2 -> 中文说明" "Docker Compose v2" \
  env PATH="$STUB:/usr/bin:/bin" python3 "$SRC/lib/market_apps.py" install nginx
check_absent "缺 compose 不出现「输出已隐藏」" "output withheld" \
  env PATH="$STUB:/usr/bin:/bin" python3 "$SRC/lib/market_apps.py" install nginx

# No docker at all.
EMPTY="$WORK/emptypath"
mkdir -p "$EMPTY"
for b in python3 env sh bash grep cat; do
  p="$(command -v "$b" 2>/dev/null)" && ln -sf "$p" "$EMPTY/$b"
done
check_contains "缺 docker -> 中文说明" "未检测到 docker" \
  env PATH="$EMPTY" python3 "$SRC/lib/market_apps.py" install nginx
check_contains "catalog 无需 docker 即可用" "nginx:" \
  env PATH="$EMPTY" python3 "$SRC/lib/market_apps.py" catalog

# ---------------------------------------------------------------------------
section "4. P1: 备份空 scope 跳过 + 全空中文报错"
# ---------------------------------------------------------------------------
ROOT="$WORK/root"
mkdir -p "$ROOT/var/www"
echo "fusionbox-check" > "$ROOT/var/www/marker.txt"
OUT="$WORK/out"
mkdir -p "$OUT"
check_contains "部分 scope 缺失 -> 跳过并成功" "Created scopes: web" \
  python3 "$SRC/lib/archive.py" create fusion,web,docker "$OUT/partial.tar" --root "$ROOT"
check_contains "skip 报告为中文" "已跳过 scope fusion" \
  python3 "$SRC/lib/archive.py" create fusion,web,docker "$OUT/partial2.tar" --root "$ROOT"
[[ -f "$OUT/partial.tar" ]] && ok "跳过后仍产出备份文件" || bad "跳过后仍产出备份文件"

EMPTYROOT="$WORK/emptyroot"
mkdir -p "$EMPTYROOT"
check_contains "全部 scope 缺失 -> 中文报错" "没有任何可备份范围" \
  python3 "$SRC/lib/archive.py" create fusion,docker "$OUT/empty.tar" --root "$EMPTYROOT"
check_absent "全空时不说英文 No backup sources" "No backup sources" \
  python3 "$SRC/lib/archive.py" create fusion,docker "$OUT/empty.tar" --root "$EMPTYROOT"
[[ ! -f "$OUT/empty.tar" ]] && ok "全空失败不产出半成品备份" || bad "全空失败不产出半成品备份"

# strict mode still fails hard
check_exit "--require-all-scopes 保持严格失败" 1 \
  python3 "$SRC/lib/archive.py" create fusion,web,docker "$OUT/strict.tar" \
  --root "$EMPTYROOT" --require-all-scopes

# 用户可触达的错误必须是中文且可执行（v1.35.1 补齐）
check_contains "未知 scope -> 中文报错" "未知备份范围" \
  python3 "$SRC/lib/archive.py" create bogus "$OUT/bad-scope.tar" --root "$ROOT"
check_contains "严格模式 -> 中文报错" "没有可备份源" \
  python3 "$SRC/lib/archive.py" create fusion,web "$OUT/strict2.tar" \
  --root "$EMPTYROOT" --require-all-scopes
check_exit "备份重名 -> 失败" 1 \
  python3 "$SRC/lib/archive.py" create web "$OUT/partial.tar" --root "$ROOT"
check_contains "备份重名 -> 中文提示" "备份文件已存在" \
  python3 "$SRC/lib/archive.py" create web "$OUT/partial.tar" --root "$ROOT"
check_contains "恢复缺范围 -> 中文提示" "请求的范围不在该备份中" \
  python3 "$SRC/lib/archive.py" verify docker "$OUT/partial.tar"
check_contains "abort 冲突 -> 中文提示" "恢复时发现目标已存在" \
  python3 "$SRC/lib/archive.py" preview web "$OUT/partial.tar" --root "$ROOT" --conflict abort
check_absent "顶层报错前缀为中文" "Backup operation failed" \
  python3 "$SRC/lib/archive.py" create bogus "$OUT/bad-scope2.tar" --root "$ROOT"

# ---------------------------------------------------------------------------
section "5. 备份 -> 校验 -> 预览 -> 恢复 往返"
# ---------------------------------------------------------------------------
check_contains "verify 往返" "Verified scopes" \
  python3 "$SRC/lib/archive.py" verify web "$OUT/partial.tar"
PREVIEW_ROOT="$WORK/preview-target"
mkdir -p "$PREVIEW_ROOT"
check_contains "preview 往返" "var/www" \
  python3 "$SRC/lib/archive.py" preview web "$OUT/partial.tar" --root "$PREVIEW_ROOT"
RESTORE="$WORK/restore"
mkdir -p "$RESTORE"
python3 "$SRC/lib/archive.py" restore web "$OUT/partial.tar" --root "$RESTORE" --conflict replace >/dev/null 2>&1
if [[ -f "$RESTORE/var/www/marker.txt" ]] && \
   [[ "$(cat "$RESTORE/var/www/marker.txt")" == "fusionbox-check" ]]; then
  ok "恢复内容字节一致"
else
  bad "恢复内容字节一致"
fi

# ---------------------------------------------------------------------------
section "6. P3: 菜单数量动态读取 catalog"
# ---------------------------------------------------------------------------
CATALOG_COUNT="$(python3 "$SRC/lib/market_apps.py" catalog 2>/dev/null | grep -c '^[a-z0-9][a-z0-9_-]*:')"
if [[ "$CATALOG_COUNT" =~ ^[0-9]+$ ]] && (( CATALOG_COUNT >= 10 )); then
  ok "catalog 计数可动态读取 ($CATALOG_COUNT)"
else
  bad "catalog 计数可动态读取 (got=$CATALOG_COUNT)"
fi
if grep -q '受管 Nginx / ntfy' "$SRC/modules/market.sh"; then
  bad "菜单文案不再写死 Nginx/ntfy"
else
  ok "菜单文案不再写死 Nginx/ntfy"
fi
check_contains "菜单文案改为「受管应用生命周期」（语言包）" "受管应用生命周期" \
  grep -F "受管应用生命周期" "$SRC/i18n/zh_CN.sh"
check_contains "market 菜单文案已走语言包" '$(L MSG_MARKET_' \
  grep -F '$(L MSG_MARKET_' "$SRC/modules/market.sh"

# 官方脚本安装（不受管）：数据表结构必须自洽——「声明了但不落地」的防线。
# 该表刻意不进 upstream_url_audit.py：模块级域名按地域可达性波动大，纳入会假红
# （见该脚本排除口径），所以这里只做不联网的结构断言。
OFFICIAL_BLOCK="$(awk '/^MARKET_OFFICIAL=\(/,/^\)/' "$SRC/modules/market.sh")"
OFFICIAL_ROWS="$(printf '%s\n' "$OFFICIAL_BLOCK" | grep -cE '^[[:space:]]*"')"
if (( OFFICIAL_ROWS >= 1 )); then
  ok "official 脚本条目已声明 ($OFFICIAL_ROWS 条)"
else
  bad "official 脚本条目为空"
fi
# 每行必须 4 段、以 | 分隔（URL 含 ://，用 : 分列会把 URL 切坏）
if printf '%s\n' "$OFFICIAL_BLOCK" | grep -E '^[[:space:]]*"' |
  awk -F'|' 'NF!=4{bad=1} END{exit bad?1:0}'; then
  ok "official 条目均为 4 段（id|名称|URL|镜像）"
else
  bad "official 条目分段数不是 4"
fi
if printf '%s\n' "$OFFICIAL_BLOCK" | grep -E '^[[:space:]]*"' |
  awk -F'|' '$3 !~ /^https:\/\//{bad=1} END{exit bad?1:0}'; then
  ok "official 条目 URL 均为 https"
else
  bad "official 条目存在非 https URL"
fi
for fn in market_official market_official_menu market_official_install market_official_list; do
  if grep -q "^${fn}()" "$SRC/modules/market.sh"; then
    ok "official: ${fn} 已定义"
  else
    bad "official: ${fn} 缺失"
  fi
done
check_contains "market 菜单已接线 official" 'market_official_menu; pause' \
  grep -F 'market_official_menu; pause' "$SRC/modules/market.sh"
check_contains "market_main 已路由 official" 'official|off)' \
  grep -F 'official|off)' "$SRC/modules/market.sh"

# ---------------------------------------------------------------------------
section "7. P3: i18n 英文环境无中文依赖自检"
# ---------------------------------------------------------------------------
EN_OUT="$(FUSION_SRC="$SRC" LANG=en_US.UTF-8 bash -c '
  source "'"$SRC"'/lib/common.sh"
  F_PKG_MGR=apt
  _load_lang en
  show_dependency_status
' 2>&1)"
# strip ANSI colour codes first: they are non-ASCII but not Chinese.
EN_TEXT="$(printf '%s' "$EN_OUT" | sed $'s/\033\\[[0-9;]*m//g')"
if grep -qF "Dependencies:" <<<"$EN_TEXT"; then ok "英文环境依赖自检为英文"; else
  bad "英文环境依赖自检为英文"; printf '%s\n' "$EN_TEXT" | sed 's/^/       | /'; fi
if python3 -c 'import sys; sys.exit(0 if any("\u4e00" <= c <= "\u9fff" for c in sys.stdin.read()) else 1)' <<<"$EN_TEXT"; then
  bad "英文环境依赖自检不含中文"; printf '%s\n' "$EN_TEXT" | sed 's/^/       | /'
else
  ok "英文环境依赖自检不含中文"
fi
check_contains "en.sh 鸣谢已翻译" "Mianhua Cloud" \
  grep -F 'MSG_ACKNOWLEDGEMENT=' "$SRC/i18n/en.sh"

# ---------------------------------------------------------------------------
section "8. P3: CPU 核数口径"
# ---------------------------------------------------------------------------
CPU_OUT="$(FUSION_SRC="$SRC" bash -c 'source "'"$SRC"'/lib/common.sh"; _cpu_cores_display' 2>&1)"
if grep -qE '[0-9]+' <<<"$CPU_OUT"; then ok "CPU 口径可显示 ($CPU_OUT)"; else
  bad "CPU 口径可显示 ($CPU_OUT)"; fi
if grep -q '_cpu_cores_display' "$SRC/modules/system.sh" && \
   grep -q '_cpu_cores_display' "$REPO_ROOT/fusion.sh"; then
  ok "status / system info 使用可用核口径"
else
  bad "status / system info 使用可用核口径"
fi

# ---------------------------------------------------------------------------
section "9. A 档: 编号工作区槽位归一化"
# ---------------------------------------------------------------------------
check_contains "槽位 3 -> w3" "w3" \
  bash -c 'source "'"$SRC"'/lib/common.sh"; source "'"$SRC"'/modules/workspace.sh"; _ws_work_name 3'
check_contains "槽位 w3 -> w3" "w3" \
  bash -c 'source "'"$SRC"'/lib/common.sh"; source "'"$SRC"'/modules/workspace.sh"; _ws_work_name w3'
check_contains "槽位 work3 -> w3" "w3" \
  bash -c 'source "'"$SRC"'/lib/common.sh"; source "'"$SRC"'/modules/workspace.sh"; _ws_work_name work3'
check_contains "槽位 11 越界被拒" "1-10" \
  bash -c 'FUSION_SRC="'"$SRC"'"; . "$FUSION_SRC/lib/common.sh"; . "$FUSION_SRC/modules/workspace.sh"; _i18n_init; _ws_work_name 11'

# ---------------------------------------------------------------------------
section "10. 依赖守卫存在性覆盖"
# ---------------------------------------------------------------------------
for mod in system panels market; do
  if grep -q '_require_python3' "$SRC/modules/$mod.sh"; then
    ok "$mod.sh 接入 python3 守卫"
  else
    bad "$mod.sh 接入 python3 守卫"
  fi
done
check_contains "系统 backup 入口有守卫" "_require_python3" \
  grep -F '_require_python3' "$SRC/modules/system.sh"
if grep -q '2>/dev/null | grep -q' "$SRC/modules/market.sh"; then
  bad "market.sh 不再用 2>/dev/null 吞错误"
else
  ok "market.sh 不再用 2>/dev/null 吞错误"
fi

# ---------------------------------------------------------------------------
section "11. A/B 档新入口"
# ---------------------------------------------------------------------------
check_contains "fusion.sh 路由 log" "show_logs" grep -F 'show_logs' "$REPO_ROOT/fusion.sh"
check_contains "system_rescue 存在" "system_rescue()" grep -F 'system_rescue()' "$SRC/modules/system.sh"
check_contains "cluster alias 速查表入口" "cluster_k_alias()" grep -F 'cluster_k_alias()' "$SRC/modules/cluster.sh"
# 文案已抽进语言包（v1.42.0）：断言改为语言包内容 + 调用点存在
check_contains "help 补充依赖说明（语言包）" "依赖:" \
  grep -F 'MSG_MAIN_0083=' "$SRC/i18n/zh_CN.sh"
check_contains "help 依赖说明调用点存在" "MSG_MAIN_0083" \
  grep -F 'MSG_MAIN_0083' "$REPO_ROOT/fusion.sh"

# ---------------------------------------------------------------------------
section "12. C 档: 更新后展示本次变更"
# ---------------------------------------------------------------------------
check_contains "fusion.sh 定义 _update_show_notes" "_update_show_notes" \
  grep -F '_update_show_notes()' "$REPO_ROOT/fusion.sh"
check_contains "更新成功后调用 _update_show_notes" "_update_show_notes \"\$tmpdir/\$archive_root\"" \
  grep -F '_update_show_notes "$tmpdir/$archive_root"' "$REPO_ROOT/fusion.sh"

# _update_release_notes_section extracts only the requested version's body.
mkdir -p "$WORK/notes/docs"
{
  printf '# 变更历史\n\n'
  printf '## v1.99.0 目标版本\n'
  printf -- '- 这是目标版本的条目 A\n\n'
  printf '## v1.98.0 旧版本\n'
  printf -- '- 这是旧版本的条目 B\n'
} > "$WORK/notes/docs/CHANGELOG.md"
sed -n '/^_update_release_notes_section()/,/^}/p' "$REPO_ROOT/fusion.sh" > "$WORK/fn.sh"
have_section="$(bash -c 'source "'"$WORK"'/fn.sh"; _update_release_notes_section "'"$WORK"'/notes/docs/CHANGELOG.md" 1.99.0' 2>/dev/null)"
if grep -qF '条目 A' <<<"$have_section" && ! grep -qF '条目 B' <<<"$have_section"; then
  ok "_update_release_notes_section 只取目标版本段落"
else
  bad "_update_release_notes_section 只取目标版本段落"
  printf '%s\n' "$have_section" | sed 's/^/       | /' | head -10
fi

# ---------------------------------------------------------------------------
section "13. B 档: 长任务阶段进度"
# ---------------------------------------------------------------------------
check_contains "common.sh 提供 progress_begin" "progress_begin()" \
  grep -F 'progress_begin()' "$SRC/lib/common.sh"
check_contains "common.sh 提供 progress_step" "progress_step()" \
  grep -F 'progress_step()' "$SRC/lib/common.sh"
check_contains "LNMP 安装接入阶段计数" "progress_begin 4" \
  grep -F 'progress_begin 4' "$SRC/modules/web.sh"
check_contains "受管安装提示阶段流程" "MSG_MARKET_STAGES" \
  grep -F 'MSG_MARKET_STAGES' "$SRC/modules/market.sh"
check_contains "Docker 安装接入阶段计数" "MSG_DOCKER_STAGES_1" \
  grep -F 'MSG_DOCKER_STAGES_1' "$SRC/modules/panels.sh"
check_contains "Docker 安装阶段结束复位" "progress_end" \
  grep -F 'progress_end' "$SRC/modules/panels.sh"
check_contains "代理安装接入阶段计数" "MSG_PROXY_STAGES_1" \
  grep -F 'MSG_PROXY_STAGES_1' "$SRC/modules/proxy.sh"
check_contains "代理安装阶段结束复位" "progress_end" \
  grep -F 'progress_end' "$SRC/modules/proxy.sh"

step_out="$(bash -c 'source "'"$SRC"'/lib/common.sh"; progress_begin 3; progress_step "阶段甲"; progress_step "阶段乙"' 2>&1 | sed -E 's/\x1b\[[0-9;]*m//g')"
if grep -qF '[1/3] 阶段甲' <<<"$step_out" && grep -qF '[2/3] 阶段乙' <<<"$step_out"; then
  ok "progress_step 输出 [n/total] 形式"
else
  bad "progress_step 输出 [n/total] 形式"
  printf '%s\n' "$step_out" | sed 's/^/       | /'
fi

# 新增阶段文案中英同步
for key in MSG_DOCKER_STAGES_1 MSG_DOCKER_STAGES_2 MSG_DOCKER_STAGES_3 MSG_DOCKER_STAGES_4 \
           MSG_PROXY_STAGES_1 MSG_PROXY_STAGES_2 MSG_PROXY_STAGES_3 MSG_PROXY_STAGES_4; do
  zh="$(grep -c "^$key=" "$SRC/i18n/zh_CN.sh")"
  en="$(grep -c "^$key=" "$SRC/i18n/en.sh")"
  if [[ "$zh" == "1" && "$en" == "1" ]]; then
    ok "i18n 中英同步 $key"
  else
    bad "i18n 中英同步 $key (zh=$zh en=$en)"
  fi
done

# ---------------------------------------------------------------------------
section "14. A 档: 工作区 SSH 常驻"
# ---------------------------------------------------------------------------
check_contains "workspace.sh 提供 _ws_slot_ensure" "_ws_slot_ensure()" \
  grep -F '_ws_slot_ensure()' "$SRC/modules/workspace.sh"
check_contains "ws 支持 ensure 动作" "ensure|resume)" \
  grep -F 'ensure|resume)' "$SRC/modules/workspace.sh"
check_contains "ws 支持 ssh 动作" "ssh)" \
  grep -F '    ssh)' "$SRC/modules/workspace.sh"
if grep -q '不存在，正在创建' "$SRC/i18n/zh_CN.sh" \
   && grep -qF '_ws_slot_ensure' "$SRC/modules/workspace.sh"; then
  ok "直接 ws w<n> 不存在时自动创建"
else
  bad "直接 ws w<n> 不存在时自动创建"
fi

# ---------------------------------------------------------------------------
section "15. CNB 流水线：镜像显式指定 + tag_push 脚本 POSIX 兼容"
# ---------------------------------------------------------------------------
CNB_YML="$REPO_ROOT/.cnb.yml"
check_contains "CI 显式指定 python 镜像" "image: python:3.11" \
  grep -F 'image: python:3.11' "$CNB_YML"
# 默认 Runner shell 是 sh（dash）；tag_push 脚本内出现 [[ ]] 会在 dash 下报错。
# 只审查 tag_push 段落：CI 段落通过 bash -n / bash tests 显式调用 bash，不受影响。
# 判据是 "[[ " 而非 "[["：grep 的 POSIX 字符类 [[:space:]] 也含 "[["，用它会把合法写法误报。
if awk '/^  tag_push:/{f=1} /^main:/{f=0} f' "$CNB_YML" | grep -qF '[[ '; then
  bad "tag_push 脚本不含 bashism [[ ]]"
else
  ok "tag_push 脚本不含 bashism [[ ]]"
fi
check_contains "tag_push 版本校验用 POSIX case" 'case "$CNB_BRANCH" in' \
  grep -F 'case "$CNB_BRANCH" in' "$CNB_YML"
# 附件插件按 Tag 查 Release，Release 不存在会 404；必须先建 Release 再上传。
tag_block="$(awk '/^  tag_push:/{f=1} /^main:/{f=0} f' "$CNB_YML")"
rel_line="$(printf '%s\n' "$tag_block" | grep -n 'type: git:release' | head -1 | cut -d: -f1)"
att_line="$(printf '%s\n' "$tag_block" | grep -n 'upload-release-attachments' | head -1 | cut -d: -f1)"
if [ -n "$rel_line" ] && [ -n "$att_line" ] && [ "$rel_line" -lt "$att_line" ]; then
  ok "tag_push 先建 Release 再上传附件"
else
  bad "tag_push 先建 Release 再上传附件 (release=$rel_line attach=$att_line)"
fi

# ---------------------------------------------------------------------------
section "16. 帮助分发 / 未知子命令 / 配置键闭环（v1.36.3）"
# ---------------------------------------------------------------------------
# `help` 是只读入口，不需要 root，因此可以直接走真实 CLI。
FUSION_CLI=(bash "$REPO_ROOT/fusion.sh")
MODULES="proxy system network web panels market warp workspace cluster"

# 16.1 help <模块> 必须真的分发：输出该模块命令清单 + 本机安装状态
for m in $MODULES; do
  out="$("${FUSION_CLI[@]}" help "$m" < /dev/null 2>&1)"
  state="$(awk '/本机状态/ { getline; print; exit }' <<<"$out")"
  if grep -qF -- "fusionbox $m" <<<"$out" && grep -qF "本机状态" <<<"$out" \
     && [[ -n "${state//[[:space:]]/}" ]]; then
    ok "fusionbox help $m 输出模块命令清单 + 本机状态"
  else
    bad "fusionbox help $m 输出模块命令清单 + 本机状态"
  fi
done

# 16.2 help <模块> 与 <模块> help 必须一致（route 层归一化）
#
# 「本机状态」那一行是实时探测（docker 守护进程响应快慢、nginx/php 是否存在），
# 两次调用之间可以合法地不同，因此先把这一行归一化再比对；状态行本身已在 16.1
# 断言非空。曾因直接比对原始输出在 CI 上出现过 flake（同一提交一次通过一次失败）。
help_normalized() {
  awk '/本机状态/ { print; getline; print "    <本机状态>"; next } { print }'
}
for m in proxy system network web panels market warp workspace cluster; do
  a="$("${FUSION_CLI[@]}" help "$m" < /dev/null 2>&1 | help_normalized)"
  b="$("${FUSION_CLI[@]}" "$m" help < /dev/null 2>&1 | help_normalized)"
  if [[ "$a" == "$b" ]]; then
    ok "help $m 与 $m help 输出一致"
  else
    bad "help $m 与 $m help 输出一致"
  fi
done

# 16.3 别名必须命中规范模块
for pair in "p:proxy" "sys:system" "s:system" "net:network" "n:network" "w:web"\
            "lnmp:web" "panels:panels" "tools:panels" "m:market" "apps:market"\
            "ws:workspace" "cl:cluster"; do
  alias_name="${pair%%:*}"
  canonical="${pair##*:}"
  out="$("${FUSION_CLI[@]}" help "$alias_name" < /dev/null 2>&1)"
  if grep -qF -- "fusionbox $canonical" <<<"$out"; then
    ok "别名 help $alias_name -> $canonical"
  else
    bad "别名 help $alias_name -> $canonical"
  fi
done

# 16.4 模块帮助条目数不能再退化成「空头支票」
help_total=0
for m in $MODULES; do
  n="$("${FUSION_CLI[@]}" help "$m" < /dev/null 2>&1 | sed 's/\x1b\[[0-9;]*m//g' | grep -cE '^  +fusionbox ')"
  help_total=$((help_total + n))
done
if (( help_total >= 100 )); then
  ok "模块帮助命令条目 $help_total >= 100"
else
  bad "模块帮助命令条目 $help_total >= 100"
fi

# 16.5 未知模块 -> 退出码 1 + 列出可用模块
check_exit "help <未知模块> 退出码 1" 1 "${FUSION_CLI[@]}" help no-such-module
check_contains "help <未知模块> 列出可用模块" "可用模块" \
  "${FUSION_CLI[@]}" help no-such-module

# 16.6 未知子命令：退出码 2、明确报错、且不进交互菜单
# 函数层验证，避免 fusion.sh 对非 help 命令的 root 门禁（本脚本必须能非 root 运行）。
for m in $MODULES; do
  out="$(bash -c "export HOME='$WORK' FUSION_BASE='$REPO_ROOT' FUSION_SRC='$SRC'; \
    . \"$SRC/init.sh\" >/dev/null 2>&1; _load_module '$m' >/dev/null 2>&1; \
    ${m}_main definitely-not-a-command" 2>&1)"
  rc=$?
  if [[ "$rc" == "2" ]] && grep -qF "未知子命令" <<<"$out" && ! grep -qF "返回主菜单" <<<"$out"; then
    ok "$m 未知子命令 rc=2 且不渲染菜单"
  else
    bad "$m 未知子命令 rc=2 且不渲染菜单 (rc=$rc)"
  fi
done

# 16.7 help 参数不能被未知子命令守卫误伤
for m in $MODULES; do
  out="$(bash -c "export HOME='$WORK' FUSION_BASE='$REPO_ROOT' FUSION_SRC='$SRC'; \
    . \"$SRC/init.sh\" >/dev/null 2>&1; _load_module '$m' >/dev/null 2>&1; \
    ${m}_main help" 2>&1)"
  if grep -qF -- "fusionbox $m" <<<"$out"; then
    ok "$m help 仍输出命令清单"
  else
    bad "$m help 仍输出命令清单"
  fi
done

# 16.8 配置文件里的每个键都必须有真实读取点（禁止「装饰性开关」）
CFG="$REPO_ROOT/configs/config.yaml"
src_text="$(cat "$REPO_ROOT/fusion.sh" "$SRC/init.sh" "$SRC"/lib/*.sh "$SRC"/modules/*.sh 2>/dev/null)"
cfg_keys="$(awk '
  /^[[:space:]]*#/ { next }
  /^[a-zA-Z_][A-Za-z0-9_]*:[[:space:]]*$/ { s=$1; sub(/:$/, "", s); next }
  /^[[:space:]]+[a-zA-Z_][A-Za-z0-9_]*:/ { k=$1; sub(/:$/, "", k); if (s != "") print s "_" k }
' "$CFG")"
cfg_missing=0
while IFS= read -r key; do
  [[ -n "$key" ]] || continue
  if ! grep -qF -- "CONFIG_$key" <<<"$src_text"; then
    bad "配置键 $key 无读取点（写了不生效）"
    cfg_missing=1
  fi
done <<<"$cfg_keys"
if (( cfg_missing == 0 )); then
  ok "config.yaml 全部键都有读取点"
fi
check_contains "config.yaml 声明了不受本文件控制的设置" "不由本文件控制" cat "$CFG"
check_absent "config.yaml 不再含装饰性的 auto_update" "auto_update" cat "$CFG"

# 16.9 general.color=false 必须真正关闭 ANSI
color_out="$(bash -c "export HOME='$WORK' FUSION_BASE='$REPO_ROOT' FUSION_SRC='$SRC'; \
  mkdir -p \"\$HOME/.config/fusionbox\"; \
  printf 'general:\n  color: false\n' > \"\$HOME/.config/fusionbox/config.yaml\"; \
  . \"$SRC/init.sh\" >/dev/null 2>&1; printf 'RED=[%s] BOLD=[%s]\\n' \"\$F_RED\" \"\$F_BOLD\"" 2>&1)"
if grep -qE 'RED=\[\] BOLD=\[\]' <<<"$color_out"; then
  ok "general.color=false 清空 ANSI 变量"
else
  bad "general.color=false 清空 ANSI 变量"
fi

# 16.10 G07 时区预设（条目已走语言包：源码数调用点，语言包数文案）
tz_count="$(sed -n '/^SYSTEM_TZ_PRESETS=(/,/^)/p' "$SRC/modules/system.sh" | grep -cE '^  "')"
tz_pack="$(grep -cE '^MSG_SYS_[0-9]+="[^|]+\|[^|]+\|[^|]+"' "$SRC/i18n/zh_CN.sh")"
if (( tz_count >= 20 )) && (( tz_pack >= 20 )); then
  ok "时区预设 $tz_count >= 20（语言包 $tz_pack 条）"
else
  bad "时区预设 $tz_count >= 20（语言包 $tz_pack 条）"
fi
check_contains "时区校验函数存在（防路径穿越）" "_system_tz_apply()" \
  grep -n '^_system_tz_apply()' "$SRC/modules/system.sh"

# 16.11 发布版本号在仓库内保持一致（docs/implementation-status.md 属本地台账，不在仓库，不参与）
ver="$(tr -d '[:space:]' < "$REPO_ROOT/version.txt")"
ver_bad=0
grep -Fqx "export FUSION_VER=\"$ver\"" "$SRC/init.sh" || ver_bad=1
grep -Fq "version-$ver" "$REPO_ROOT/README.md" || ver_bad=1
grep -Fq "version-$ver" "$REPO_ROOT/README.en.md" || ver_bad=1
grep -Fq "v$ver" "$REPO_ROOT/docs/index.html" || ver_bad=1
if (( ver_bad == 0 )); then
  ok "version.txt / init.sh / 双语 README / Pages 版本一致 ($ver)"
else
  bad "version.txt / init.sh / 双语 README / Pages 版本一致 ($ver)"
fi

# ---------------------------------------------------------------------------
section "17. 多容器声明式目录（v1.37.0）"
# ---------------------------------------------------------------------------
# 全部为静态检查：不装 Docker、不联网、不需要 root。
manifest_out="$(PYTHONDONTWRITEBYTECODE=1 python3 - "$SRC/lib" <<'PYEOF' 2>&1
import json, sys
sys.path.insert(0, sys.argv[1])
import market_apps as apps, market_catalog as catalog

apps.configure_catalog()
apps_by_id = apps.catalog_apps()
umami = apps_by_id.get('umami') or {}
services = {s['id']: s for s in umami.get('services', [])}
record = {'project': 'fb-market-umami', 'compose': '/dev/null',
          'market': {'token': 'a' * 32, 'app': 'umami', 'catalog_app': umami,
                     'catalog_digest': catalog.app_digest(umami)}}
doc = apps.manifest_document(record)['services']
problems = []
if services.get('app', {}).get('depends_on') != ['db']:
    problems.append('umami.app 缺少 depends_on')
if doc['app'].get('depends_on') != {'db': {'condition': 'service_healthy'}}:
    problems.append('depends_on 未落地为 service_healthy')
if 'network_mode' in doc['app'] or 'network_mode' in doc['db']:
    problems.append('声明式 bridge 被写成字面量（服务名将无法互相解析）')
if doc['db'].get('shm_size') != '64m':
    problems.append('shm_size 未落地')
for key in ('net.core.somaxconn', 'net.ipv4.ip_local_port_range', 'net.ipv4.tcp_syncookies'):
    if key not in catalog.SYSCTLS:
        problems.append('sysctl 白名单缺少 ' + key)
for key in ('vm.max_map_count', 'fs.file-max'):
    if key in catalog.SYSCTLS:
        problems.append('sysctl 白名单含需 privileged 的 ' + key)
try:
    catalog.parse(json.dumps({'schema_version': 1, 'catalog_id': 'x', 'revision': 'abcdef1', 'apps': [
        {'id': 'x', 'name': 'x', 'description': 'x', 'revoked': False, 'high_privilege': False,
         'domain': False, 'bytes': 1, 'nas_path': False, 'services': [
             {'id': 'a', 'image': 'nginx@sha256:' + 'a' * 64, 'entrypoint': ['/bin/sh', '-c'],
              'command': ['sleep', '600'], 'ports': [], 'volumes': [], 'binds': [], 'devices': [],
              'network_mode': 'bridge', 'docker_socket': False, 'memory': '64m', 'cpus': '0.50',
              'pids_limit': 32, 'health': ['CMD', 'true'], 'health_retries': 3}]}]}))
    problems.append('sh -c + 多元素 command 未被拒绝')
except ValueError:
    pass
print('OK' if not problems else 'PROBLEM: ' + '; '.join(problems))
PYEOF
)"
if [[ "$manifest_out" == "OK" ]]; then
  ok "多容器目录：depends_on/网络语义/sysctl 白名单/entrypoint 守卫"
else
  bad "多容器目录：${manifest_out:-python 未输出结果}"
fi

check_contains "目录服务字段含 depends_on/shm_size/sysctls/tmpfs/read_only/entrypoint" \
  "'health_retries', 'depends_on', 'shm_size', 'sysctls', 'tmpfs', 'read_only'" \
  cat "$SRC/lib/market_catalog.py"

check_contains "多服务 update/reinstall 已接线（不再是「仅 install/status/uninstall」）" \
  'manifest_update(registry, record, images)' cat "$SRC/lib/market_apps.py"

check_contains "多服务 update 有独立的恢复 journal 与门禁" \
  "project + '.update.json'" cat "$SRC/lib/market_apps.py"

if [[ -f "$REPO_ROOT/tests/acceptance/market_multicontainer.sh" ]] \
   && bash -n "$REPO_ROOT/tests/acceptance/market_multicontainer.sh" 2>/dev/null; then
  ok "真机验收脚本存在且语法正确（不进 CI，需 root/Docker）"
else
  bad "真机验收脚本存在且语法正确（不进 CI，需 root/Docker）"
fi

section "18. 跨主机迁移编排与真机验收资产（v1.38.0）"
# ---------------------------------------------------------------------------
# 全部为静态检查：不装 Docker、不联网、不需要 root。
check_contains "编排入口已接线到 panels docker-migration（两个分发点）" \
  'docker_migration_remote.py' cat "$SRC/modules/panels.sh"

check_contains "编排复用 cluster_session 严格选项（不新写 SSH 语义）" \
  'cluster_session.key_options' cat "$SRC/lib/docker_migration_remote.py"

check_contains "编排复用已验证的 archive_transfer 传输（含 docker-v1 校验）" \
  'archive_transfer.run' cat "$SRC/lib/docker_migration_remote.py"

check_contains "restore 失败 / 健康失败都会尝试目标机 rollback" \
  "_rollback(node, known_hosts, key, args, transaction, summary" \
  cat "$SRC/lib/docker_migration_remote.py"

check_contains "dry-run 明确声明不写目标机、因此不含目标机预检" \
  '未向目标机写入任何文件' cat "$SRC/lib/docker_migration_remote.py"

remote_out="$(PYTHONDONTWRITEBYTECODE=1 python3 - "$SRC/lib" <<'PYEOF' 2>&1
import sys
sys.path.insert(0, sys.argv[1])
import docker_migration_remote as dmr
problems = []
for const, expect in (('REMOTE_SRC_DEFAULT', '/etc/fusionbox/src'),
                      ('STORE_DEFAULT', '/var/lib/fusionbox/docker-migration-store')):
    if getattr(dmr, const) != expect:
        problems.append(const + ' 漂移')
if dmr.TRANSACTION.pattern.find('{32}') < 0:
    problems.append('事务 ID 正则不再约束 32 位十六进制')
print('OK' if not problems else 'PROBLEM: ' + '; '.join(problems))
PYEOF
)"
if [[ "$remote_out" == "OK" ]]; then
  ok "编排常量与事务 ID 约束"
else
  bad "编排常量：${remote_out:-python 未输出结果}"
fi

for script in two_host.sh container_lifecycle.sh market_multicontainer.sh openssh_switch.sh; do
  if [[ -f "$REPO_ROOT/tests/acceptance/$script" ]] \
     && bash -n "$REPO_ROOT/tests/acceptance/$script" 2>/dev/null; then
    ok "真机验收资产 tests/acceptance/$script 存在且语法正确"
  else
    bad "真机验收资产 tests/acceptance/$script 存在且语法正确"
  fi
done

section "19. ACME 两条验证路线与 server 覆盖（v1.39.0）"
# ---------------------------------------------------------------------------
# 全部为静态检查：不装 certbot、不联网、不需要 root。
check_contains "web ssl issue/renew 支持 --server 覆盖（Pebble/staging）" \
  'WEB_ACME_SERVER="${WEB_ACME_SERVER:-$_WEB_ACME_SERVER}"' cat "$SRC/modules/web.sh"

check_contains "server 覆盖时放行保留 TLD（生产守卫不变）" \
  '"${WEB_ACME_SERVER:+allow-reserved}"' cat "$SRC/modules/web.sh"

check_contains "自定义 LE 目录时 certbot 显式切换 config/work/logs" \
  '--config-dir "$le" --work-dir "$le/work" --logs-dir "$le/logs"' cat "$SRC/modules/web.sh"

check_contains "非 https 的 --server 被拒绝（文案在语言包）" \
  "server 必须是 https:// ACME 目录 URL" grep -F "server 必须是 https:// ACME 目录 URL" "$SRC/i18n/zh_CN.sh"
check_contains "web.sh 的 --server 校验分支走语言包" \
  'WEB_ACME_SERVER" == https://* ]] || { msg_err "$(L MSG_WEB_' cat "$SRC/modules/web.sh"

for script in acme_pebble.sh acme_staging.sh; do
  if [[ -f "$REPO_ROOT/tests/acceptance/$script" ]] \
     && bash -n "$REPO_ROOT/tests/acceptance/$script" 2>/dev/null; then
    ok "真机验收资产 tests/acceptance/$script 存在且语法正确"
  else
    bad "真机验收资产 tests/acceptance/$script 存在且语法正确"
  fi
done

section "20. 应用扩容与设计文档（v1.40.0）"
# ---------------------------------------------------------------------------
check_contains "内置目录含 vocechat 条目（digest 固定）" \
  'privoce/vocechat-server@sha256:' cat "$SRC/lib/market-catalog.v1.json"

if [[ -f "$REPO_ROOT/docs/harness-design.md" ]]; then
  check_contains "harness 管理器设计稿存在" \
    '分层验收' cat "$REPO_ROOT/docs/harness-design.md"
else
  ok "harness 管理器设计稿在本地台账（不入库），仓库检出跳过"
fi

if [[ -f "$REPO_ROOT/tests/acceptance/market_app_expansion.sh" ]] \
   && bash -n "$REPO_ROOT/tests/acceptance/market_app_expansion.sh" 2>/dev/null \
   && [[ -f "$REPO_ROOT/tests/acceptance/netopt_sysctl.sh" ]] \
   && bash -n "$REPO_ROOT/tests/acceptance/netopt_sysctl.sh" 2>/dev/null; then
  ok "真机验收资产（app 扩容 + netopt）存在且语法正确"
else
  bad "真机验收资产（app 扩容 + netopt）存在且语法正确"
fi

# ---------------------------------------------------------------------------
section "21. Cloudflare 联动真机验证（v1.41.0）"

if [[ -f "$REPO_ROOT/tests/acceptance/cloudflare_guard.sh" ]] \
   && bash -n "$REPO_ROOT/tests/acceptance/cloudflare_guard.sh" 2>/dev/null; then
  ok "真机验收资产 tests/acceptance/cloudflare_guard.sh 存在且语法正确"
else
  bad "真机验收资产 tests/acceptance/cloudflare_guard.sh 存在且语法正确"
fi

# cf-ban 的 JSON 断言必须兼容 pretty（冒号带空格）格式——真机实测教训
check_contains "cf-ban find_rule_id 使用空白容忍 sed 提取" \
  'sed -n' cat "$SRC/modules/web.sh"
if grep -Eq '\[\[ "\$resp" =~ \\"success\\"' "$SRC/modules/web.sh" \
   || grep -Eq '"success"\[\[:space:\]\]\*:\[\[:space:\]\]\*true' "$SRC/modules/web.sh"; then
  ok "CF purge 响应断言空白容忍"
else
  bad "CF purge 响应断言空白容忍"
fi
if grep -Eq '"success"\[\[:space:\]\]\*:\[\[:space:\]\]\*true' "$SRC/modules/web.sh" \
   && ! grep -Eq 'grep -q .\"success\":true' "$SRC/modules/web.sh"; then
  ok "cf-ban 成功断言已无紧凑格式残留"
else
  bad "cf-ban 成功断言已无紧凑格式残留"
fi

# Global API Key 自动铸造：识别 37 位十六进制 + 权限组常量 + 现场铸造
check_contains "Global Key 识别（37 位十六进制）" \
  '^[a-f0-9]{37}$' cat "$SRC/modules/web.sh"
check_contains "铸造 payload 含 Firewall Services Write 权限组" \
  '43137f8d07884d3198dc0ee77ca6e79b' cat "$SRC/modules/web.sh"
check_contains "Global Key 分支不直接写入原始 Key（先铸造）" \
  'token=$minted' cat "$SRC/modules/web.sh"

# ---------------------------------------------------------------------------
section "22. 双语语言包契约（v1.42.0）"
# ---------------------------------------------------------------------------
if python3 "$REPO_ROOT/scripts/i18n_audit.py" --quiet >/dev/null 2>&1; then
  ok "语言包审计通过（键/占位符一致、英文包无中文、安装器内置表同步）"
else
  bad "语言包审计通过（键/占位符一致、英文包无中文、安装器内置表同步）"
  python3 "$REPO_ROOT/scripts/i18n_audit.py" 2>&1 | tail -8 | sed 's/^/       | /'
fi

# 全仓（核心层 + 9 个模块）必须已 100% 抽取，防止后续回退
if REPO_ROOT="$REPO_ROOT" python3 - <<'PYEOF' >/dev/null 2>&1
import sys, os
sys.path.insert(0, os.environ['REPO_ROOT'] + '/scripts')
import i18n_audit
rows, total = i18n_audit.count_untranslated(i18n_audit.ALL_FILES)
sys.exit(0 if total == 0 else 1)
PYEOF
then
  ok "全仓文案（主菜单/帮助/通用提示/安装器/9 个模块）已全部走语言包"
else
  bad "全仓文案（主菜单/帮助/通用提示/安装器/9 个模块）已全部走语言包"
  REPO_ROOT="$REPO_ROOT" python3 - <<'PYEOF' 2>&1 | head -12 | sed 's/^/       | /'
import sys, os
sys.path.insert(0, os.environ['REPO_ROOT'] + '/scripts')
import i18n_audit
for rel, n in i18n_audit.count_untranslated(i18n_audit.ALL_FILES)[0]:
    if n:
        print('%s: 未抽取 %d 处' % (rel, n))
PYEOF
fi

check_contains "i18n 核心独立成文件（门禁提示可提前本地化）" \
  '_i18n_init' cat "$SRC/lib/i18n.sh"
check_contains "lang 子命令已接入路由" \
  'lang_command' cat "$REPO_ROOT/fusion.sh"
check_contains "非交互下 pause 不阻塞" \
  '[[ -t 0 ]] || return 0' cat "$SRC/lib/common.sh"
check_contains "语言包加载在根权限门禁之前" \
  'i18n.sh' grep -F 'lib/i18n.sh' "$REPO_ROOT/fusion.sh"

# ---------------------------------------------------------------------------
section "23. 审计跟进：语言覆盖优先级 / 日志静默降级 / 安装镜像后备（v1.43.4）"
# ---------------------------------------------------------------------------

# a) FUSION_LANG 单次覆盖必须能打破 config 的 lang: auto（安装器总会写入 auto）
LANG_T="$WORK/lang-auto-home"
mkdir -p "$LANG_T/.config/fusionbox"
printf 'general:\n  lang: auto\n' > "$LANG_T/.config/fusionbox/config.yaml"
LANG_TIE_OUT="$(FUSION_SRC="$SRC" HOME="$LANG_T" FUSION_LANG=en bash -c '
  source "'"$SRC"'/lib/common.sh"
  _load_config
  [[ "${F_LANG:-}" == "en" ]] && echo OVERRIDE_OK || echo "F_LANG=${F_LANG:-unset}"
' 2>&1)"
if [[ "$LANG_TIE_OUT" == "OVERRIDE_OK" ]]; then
  ok "FUSION_LANG=en 可打破 config 的 lang: auto（单次覆盖承诺）"
else
  bad "FUSION_LANG=en 可打破 config 的 lang: auto（单次覆盖承诺）"
  printf '%s\n' "$LANG_TIE_OUT" | sed 's/^/       | /'
fi

# b) 显式配置仍然优先于环境变量（config: en 不被 FUSION_LANG=zh_CN 翻转）
LANG_X="$WORK/lang-en-home"
mkdir -p "$LANG_X/.config/fusionbox"
printf 'general:\n  lang: en\n' > "$LANG_X/.config/fusionbox/config.yaml"
LANG_WIN_OUT="$(FUSION_SRC="$SRC" HOME="$LANG_X" FUSION_LANG=zh_CN bash -c '
  source "'"$SRC"'/lib/common.sh"
  _load_config
  [[ "${F_LANG:-}" == "en" ]] && echo CONFIG_WINS || echo "F_LANG=${F_LANG:-unset}"
' 2>&1)"
if [[ "$LANG_WIN_OUT" == "CONFIG_WINS" ]]; then
  ok "显式 config.lang 仍优先于 FUSION_LANG（配置优先级承诺）"
else
  bad "显式 config.lang 仍优先于 FUSION_LANG（配置优先级承诺）"
  printf '%s\n' "$LANG_WIN_OUT" | sed 's/^/       | /'
fi

# c) HOME 不可写时日志静默停用：_init_log 无报错输出，帮助等只读路径不受污染
#    （用普通文件占住 $HOME/.config，mkdir -p .../logs 在 POSIX 与 NTFS 下都必失败；
#    注意 _init_log 不能放进命令替换——子 shell 里设的 F_LOG_OK 带不出来）
LOG_T="$WORK/log-home"
mkdir -p "$LOG_T"
: > "$LOG_T/.config"
LOG_ERR="$WORK/log-err.txt"
: > "$LOG_ERR"
LOG_OUT="$(FUSION_SRC="$SRC" HOME="$LOG_T" bash -c '
  source "'"$SRC"'/lib/common.sh"
  _init_log 2>"'"$LOG_ERR"'"
  _log_write "gate-probe" 2>>"'"$LOG_ERR"'"
  if [[ ! -s "'"$LOG_ERR"'" && "${F_LOG_OK:-}" == 0 ]]; then
    echo SILENT_OK
  else
    echo "F_LOG_OK=${F_LOG_OK:-unset} err=$(cat "'"$LOG_ERR"'")"
  fi
' 2>&1)"
if [[ "$LOG_OUT" == "SILENT_OK" ]]; then
  ok "HOME 不可写时日志静默停用（非 root 帮助零噪声）"
else
  bad "HOME 不可写时日志静默停用（非 root 帮助零噪声）"
  printf '%s\n' "$LOG_OUT" | sed 's/^/       | /'
fi

# d) 安装器自带 CNB 镜像后备（GitHub 不可达时自动切换，仍过 SHA256 校验）
if grep -qF '_download_mirror' "$REPO_ROOT/install.sh" && \
   grep -qF 'releases/download' "$REPO_ROOT/install.sh" && \
   grep -qF 'cnb.cool' "$REPO_ROOT/install.sh"; then
  ok "安装器自带 CNB 镜像后备（GitHub 不可达时自动切换）"
else
  bad "安装器自带 CNB 镜像后备（GitHub 不可达时自动切换）"
fi

# e) 依赖安装失败先强制刷索引重试一次（真机 24.04 撞过镜像池瞬时 404，set -e 裸死）
if grep -qF '_ensure_dep_index --force' "$REPO_ROOT/install.sh" && \
   grep -qF 'MSG_INST_0016' "$REPO_ROOT/install.sh"; then
  ok "依赖安装失败自动重试（刷索引后重装，仍失败才报错）"
else
  bad "依赖安装失败自动重试（刷索引后重装，仍失败才报错）"
fi

# f) 更新检查自带镜像后备（GitHub 不可达时静默回落 CNB Release，仍过 SHA256 校验）
if grep -qF '_update_from_mirror' "$REPO_ROOT/fusion.sh" && \
   grep -qF 'FUSION_MIRROR' "$REPO_ROOT/fusion.sh"; then
  ok "更新检查自带镜像后备（GitHub 不可达时自动切换）"
else
  bad "更新检查自带镜像后备（GitHub 不可达时自动切换）"
fi

# g) 系统一键重装：仅交互终端 + 虚拟化守卫 + 双源下载 + 双重 YES 门禁
if grep -qF 'system_reinstall' "$REPO_ROOT/src/modules/system.sh" && \
   grep -qF '[[ ! -t 0 ]]' "$REPO_ROOT/src/modules/system.sh" && \
   grep -qF 'systemd-detect-virt' "$REPO_ROOT/src/modules/system.sh" && \
   grep -qF 'bin456789/reinstall' "$REPO_ROOT/src/modules/system.sh" && \
   grep -qF '_REINSTALL_SCRIPT_CNB' "$REPO_ROOT/src/modules/system.sh"; then
  ok "系统一键重装（TTY 门禁/虚拟化守卫/双源下载/上游指纹展示）"
else
  bad "系统一键重装（TTY 门禁/虚拟化守卫/双源下载/上游指纹展示）"
fi

# h) 上游 URL 巡检闸门：离线提取口径正常（--list 不联网，遵守本套件无网络承诺）
#    + 已接入 GitHub 流水线（探活本身在 GitHub CI 联网执行）
if PYTHONDONTWRITEBYTECODE=1 python3 "$REPO_ROOT/scripts/upstream_url_audit.py" --list >/dev/null 2>&1 && \
   grep -qF 'upstream_url_audit.py' "$REPO_ROOT/.github/workflows/release.yml"; then
  ok "上游 URL 巡检闸门（离线提取口径 + GitHub CI 接线）"
else
  bad "上游 URL 巡检闸门（离线提取口径 + GitHub CI 接线）"
fi

# i) 快捷命令守卫：悬空软链（目标已不存在的 fb/FB）视同未占用、自动重建
if grep -qF 'Replacing dangling shortcut' "$REPO_ROOT/src/lib/deploy.sh" && \
   grep -qF '[[ -L "$alias_target" && ! -e "$alias_target" ]]' "$REPO_ROOT/src/lib/deploy.sh"; then
  ok "快捷命令守卫（悬空 fb/FB 软链自动重建）"
else
  bad "快捷命令守卫（悬空 fb/FB 软链自动重建）"
fi

# j) 内存压测：memtester 封装 + 缺失时非交互只给提示 + 可用内存 90% 安全上限
if grep -qF 'system_memtest' "$REPO_ROOT/src/modules/system.sh" && \
   grep -qF 'memtester' "$REPO_ROOT/src/modules/system.sh" && \
   grep -qF 'MemAvailable' "$REPO_ROOT/src/modules/system.sh" && \
   grep -qF '_pkg_install_hint memtester' "$REPO_ROOT/src/modules/system.sh"; then
  ok "内存压测（memtester 封装 + 90% 可用内存上限 + 非交互不偷装包）"
else
  bad "内存压测（memtester 封装 + 90% 可用内存上限 + 非交互不偷装包）"
fi

# k) v1.49.0 可发现性：doctor / search / completion
mkdir -p "$WORK/doctor-home"
# 注意：本脚本开了 set -o pipefail；管道给 `grep -q` 会提前关管导致上游 SIGPIPE(141)，
# 把通过误判成失败。这里统一先捕获输出再比较（与 check_contains 同思路）。
_f2_doctor_json="$(HOME="$WORK/doctor-home" FUSION_LANG=zh_CN bash "$REPO_ROOT/fusion.sh" doctor --json 2>/dev/null)"
_f2_doctor_text="$(HOME="$WORK/doctor-home" FUSION_LANG=zh_CN bash "$REPO_ROOT/fusion.sh" doctor 2>/dev/null)"
if [[ "$_f2_doctor_json" == *'"schema_version":1'* ]] && [[ "$_f2_doctor_text" == *'OK:'* ]]; then
  ok "doctor 只读自检（文本 + --json）"
else
  bad "doctor 只读自检（文本 + --json）"
fi

_f2_search="$(HOME="$WORK/doctor-home" FUSION_LANG=zh_CN bash "$REPO_ROOT/fusion.sh" search ssh 2>/dev/null)"
if [[ "$_f2_search" == *'fusionbox system sshkey'* ]]; then
  ok "search 跨模块帮助检索"
else
  bad "search 跨模块帮助检索"
fi

_f2_comp="$(bash "$REPO_ROOT/fusion.sh" completion bash 2>/dev/null)"
if [[ "$_f2_comp" == *'complete -F _fusionbox_completion fusionbox'* ]]; then
  ok "completion bash 输出补全脚本"
else
  bad "completion bash 输出补全脚本"
fi

if ! grep -qF '_fusion_completion()' "$REPO_ROOT/src/init.sh" && \
   [[ -f "$REPO_ROOT/src/lib/completion.sh" ]] && \
   grep -qF 'completion.sh' "$REPO_ROOT/fusion.sh"; then
  ok "补全脚本移出 init.sh 死代码（src/lib/completion.sh + 命令输出）"
else
  bad "补全脚本移出 init.sh 死代码（src/lib/completion.sh + 命令输出）"
fi

# l) v1.50.0 status --json / catalog --json / 官方脚本安装登记
_f3_status="$(HOME="$WORK/doctor-home" FUSION_LANG=zh_CN bash "$REPO_ROOT/fusion.sh" status --json 2>/dev/null)"
if [[ "$_f3_status" == *'"schema_version":1'* ]] && [[ "$_f3_status" == *'"modules":{'* ]]; then
  ok "status --json 机器可读快照"
else
  bad "status --json 机器可读快照"
fi

_f3_catalog="$(PYTHONDONTWRITEBYTECODE=1 python3 "$REPO_ROOT/src/lib/market_apps.py" catalog --json 2>/dev/null)"
if [[ "$_f3_catalog" == *'"schema_version": 1'* ]] && [[ "$_f3_catalog" == *'"apps":'* ]]; then
  ok "market managed catalog --json 机器可读目录"
else
  bad "market managed catalog --json 机器可读目录"
fi

if grep -qF '_market_official_record' "$REPO_ROOT/src/modules/market.sh" && \
   grep -qF 'market_official_installed' "$REPO_ROOT/src/modules/market.sh" && \
   grep -qF 'market-official-installed.tsv' "$REPO_ROOT/src/modules/market.sh"; then
  ok "官方脚本安装登记（记录函数 + installed 子命令 + 状态文件）"
else
  bad "官方脚本安装登记（记录函数 + installed 子命令 + 状态文件）"
fi

# m) v1.51.0 定时健康巡检（doctor 版）
if grep -qF 'health-check|health|hc)' "$REPO_ROOT/src/modules/system.sh" && \
   grep -qF 'MSG_SYS_2215' "$REPO_ROOT/src/modules/system.sh" && \
   grep -qF '_health_install' "$REPO_ROOT/src/modules/system.sh"; then
  ok "定时健康巡检（health-check 分发 + 帮助 + 安装函数）"
else
  bad "定时健康巡检（health-check 分发 + 帮助 + 安装函数）"
fi

if grep -qF 'declare -f _fb_telegram_send _fb_atomic_state _fb_cron_i18n_init' "$REPO_ROOT/src/modules/system.sh" && \
   grep -qF '*/15 * * * * root /usr/local/bin/fusionbox-health-check' "$REPO_ROOT/src/modules/system.sh"; then
  ok "健康巡检生成脚本（内嵌语言包初始化 + 每 15 分钟 cron）"
else
  bad "健康巡检生成脚本（内嵌语言包初始化 + 每 15 分钟 cron）"
fi

# ---------------------------------------------------------------------------
printf '\n\033[1m== 结果 ==\033[0m\n'
printf '通过 %d / 失败 %d\n' "$PASS" "$FAIL"
if (( FAIL > 0 )); then
  printf '失败项:\n'
  for n in "${FAILED_NAMES[@]}"; do printf '  - %s\n' "$n"; done
  exit 1
fi
echo "全部回归检查通过"
