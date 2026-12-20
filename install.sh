#!/bin/bash
# FusionBox One-Click Installer

set -e

FUSION_BASE="/etc/fusionbox"
FUSION_REPO="https://github.com/motao123/FusionBox"
FUSION_API="https://api.github.com/repos/motao123/FusionBox"
FUSION_BRANCH="main"
FUSION_BIN="/usr/local/bin/fusionbox"
# GitHub 不可达时的下载镜像（CNB Release 资产与 GitHub 逐字节一致，SHA256SUMS 同源校验）。
# 自建镜像可用环境变量 FUSION_MIRROR=... 覆盖。
FUSION_MIRROR="${FUSION_MIRROR:-https://cnb.cool/code_free/FusionBox}"

RED='\e[31m'; GREEN='\e[32m'; YELLOW='\e[33m'; CYAN='\e[36m'; BOLD='\e[1m'; RESET='\e[0m'
msg()     { echo -e "$*"; }
msg_ok()  { msg "${GREEN}[OK]${RESET} $*"; }
msg_err() { msg "${RED}[ERROR]${RESET} $*"; }
msg_info(){ msg "${CYAN}[INFO]${RESET} $*"; }

# ── 语言包（安装器双语文案）──────────────────────────────────────────────
# 下载/解压之前仓库文件尚未就位，用内置表兜底；解压出 src/i18n 后切换为完整语言包。
# 内置表由 scripts/i18n_extract.py 的同源数据生成，tests/test_i18n.py 会校验不漂移。
# 与运行时 src/lib/i18n.sh 的 auto 规则保持一致：只有显式英文（FUSION_LANG=en* 或 LANG=en*）
# 才用英文，其余（zh_*、C、POSIX、未设置）一律中文。原先的 LANG:-en 兜底会让 Ubuntu 云镜像
# 默认的 C.UTF-8 装出英文界面，而装完之后的菜单本身是中文的。
case "${FUSION_LANG:-${LANG:-zh_CN}}" in
  en*|EN*) FUSION_ILANG=en ;;
  *)       FUSION_ILANG=zh_CN ;;
esac

declare -A _IL_ZH=() _IL_EN=()
_il_pack_loaded=0

# 从目录加载完整语言包（幂等；两个语言包都载入，按 FUSION_ILANG 取用）
_il_load_from() {
  local dir="$1" v
  [[ -f "$dir/zh_CN.sh" && -f "$dir/en.sh" ]] || return 1
  . "$dir/zh_CN.sh" 2>/dev/null || return 1
  while IFS= read -r v; do [[ -n "$v" ]] && _IL_ZH[$v]="${!v}"; done < <(compgen -v | grep -E "^MSG_[A-Z0-9_]+$")
  for v in $(compgen -v | grep -E "^MSG_[A-Z0-9_]+$"); do unset "$v"; done
  . "$dir/en.sh" 2>/dev/null || return 1
  while IFS= read -r v; do [[ -n "$v" ]] && _IL_EN[$v]="${!v}"; done < <(compgen -v | grep -E "^MSG_[A-Z0-9_]+$")
  for v in $(compgen -v | grep -E "^MSG_[A-Z0-9_]+$"); do unset "$v"; done
  _il_pack_loaded=1
  return 0
}

# L <key> [args...]：优先语言包，其次内置表
L() {
  local key="$1"; shift || true
  local fmt=""
  if [[ "$FUSION_ILANG" == "en" ]]; then
    fmt="${_IL_EN[$key]:-${_IL_ZH[$key]:-}}"
  else
    fmt="${_IL_ZH[$key]:-${_IL_EN[$key]:-}}"
  fi
  [[ -n "$fmt" ]] || fmt="$key"
  if (( $# )); then printf -- "$fmt" "$@"; else printf '%s' "$fmt"; fi
}

# 内置早期表（仅下载前会用到的条目）
_IL_ZH[MSG_INST_0001]="请以 root 身份运行"
_IL_ZH[MSG_INST_0002]="不支持的架构: %s"
_IL_ZH[MSG_INST_0003]="  %sFusionBox 安装程序 %s%s"
_IL_ZH[MSG_INST_0004]="  %sLinux 全能管理工具箱%s"
_IL_ZH[MSG_INST_0005]="  %s一站式 Linux 服务器管理解决方案%s"
_IL_ZH[MSG_INST_0006]="检测到: %s (%s)"
_IL_ZH[MSG_INST_0010]="发现最新稳定版本 %s，正在下载已校验的 Release 包..."
_IL_ZH[MSG_INST_0011]="%s[WARN]%s GitHub latest Release API 不可用或受限，回退到 main 分支快照。"
_IL_ZH[MSG_INST_0012]="%s[WARN]%s main 快照没有 Release SHA256SUMS，无法提供发布资产级完整性校验。"
_IL_ZH[MSG_INST_0013]="网络不可用且未找到本地文件"
_IL_ZH[MSG_INST_0014]="正在安装缺少的依赖: %s..."
_IL_ZH[MSG_INST_0015]="无法自动安装依赖 %s（未知系统: %s）"
_IL_ZH[MSG_INST_0016]="依赖安装失败: %s"
_IL_ZH[MSG_INST_0017]="正在下载 FusionBox..."
_IL_ZH[MSG_INST_0018]="main 分支快照下载失败"
_IL_ZH[MSG_INST_0019]="Release 资产下载或 SHA256 校验失败；为避免降级安装未校验内容，安装已停止"
_IL_ZH[MSG_INST_0034]="正在打开主菜单；退出后可随时用 fusionbox 再次进入"
_IL_ZH[MSG_INST_0035]="GitHub 无法访问，改用镜像下载（Release 资产与 GitHub 逐字节一致，SHA256 校验通过后才会安装）"
_IL_ZH[MSG_INST_0036]="将安装指定版本 %s（SHA256 校验后安装）"
_IL_ZH[MSG_INST_0037]="用法: install.sh [--version vX.Y.Z]"
_IL_ZH[MSG_INST_0038]="版本号无效: %s（示例: v1.57.0）"
_IL_ZH[MSG_INST_0039]="版本校验失败：期望 %s，实际 %s"
_IL_EN[MSG_INST_0001]="Please run as root"
_IL_EN[MSG_INST_0002]="Unsupported architecture: %s"
_IL_EN[MSG_INST_0003]="  %sFusionBox installer %s%s"
_IL_EN[MSG_INST_0004]="  %sThe all-in-one Linux toolbox%s"
_IL_EN[MSG_INST_0005]="  %sOne-stop Linux server management%s"
_IL_EN[MSG_INST_0006]="Detected: %s (%s)"
_IL_EN[MSG_INST_0010]="Latest stable release %s found; downloading the checksum-verified Release package..."
_IL_EN[MSG_INST_0011]="%s[WARN]%s GitHub latest Release API unavailable or rate-limited; falling back to the main branch snapshot."
_IL_EN[MSG_INST_0012]="%s[WARN]%s The main snapshot has no Release SHA256SUMS, so release-level integrity cannot be verified."
_IL_EN[MSG_INST_0013]="Network unavailable and no local files found"
_IL_EN[MSG_INST_0014]="Installing missing dependency: %s..."
_IL_EN[MSG_INST_0015]="Cannot install dependency %s automatically (unknown system: %s)"
_IL_EN[MSG_INST_0016]="Dependency install failed: %s"
_IL_EN[MSG_INST_0017]="Downloading FusionBox..."
_IL_EN[MSG_INST_0018]="Failed to download the main branch snapshot"
_IL_EN[MSG_INST_0019]="Release asset download or SHA256 verification failed; installation stopped to avoid installing unverified content"
_IL_EN[MSG_INST_0034]="Opening the main menu; run fusionbox again any time after you exit"
_IL_EN[MSG_INST_0035]="GitHub unreachable; switching to the mirror download (release assets are byte-identical to GitHub and SHA256-verified before install)"
_IL_EN[MSG_INST_0036]="Installing requested version %s (checksum-verified release package)..."
_IL_EN[MSG_INST_0037]="Usage: install.sh [--version vX.Y.Z]"
_IL_EN[MSG_INST_0038]="Invalid version: %s (example: v1.57.0)"
_IL_EN[MSG_INST_0039]="Version verification failed: expected %s, got %s"

TARGET_TAG=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --version)
      shift || true
      [[ -n "${1:-}" ]] || { msg_err "$(L MSG_INST_0038 "--version")"; msg "$(L MSG_INST_0037)"; exit 2; }
      TARGET_TAG="$1" ;;
    --version=*)
      TARGET_TAG="${1#--version=}"
      [[ -n "$TARGET_TAG" ]] || { msg_err "$(L MSG_INST_0038 "--version")"; msg "$(L MSG_INST_0037)"; exit 2; } ;;
    -h|--help|help)
      msg "$(L MSG_INST_0037)"; exit 0 ;;
    *)
      msg_err "$(L MSG_INST_0038 "$1")"; msg "$(L MSG_INST_0037)"; exit 2 ;;
  esac
  shift
done
if [[ -n "$TARGET_TAG" ]]; then
  [[ "$TARGET_TAG" =~ ^v?[0-9]+\.[0-9]+\.[0-9]+$ ]] || { msg_err "$(L MSG_INST_0038 "$TARGET_TAG")"; msg "$(L MSG_INST_0037)"; exit 2; }
  [[ "$TARGET_TAG" == v* ]] || TARGET_TAG="v$TARGET_TAG"
fi
[[ $EUID -ne 0 ]] && msg_err "$(L MSG_INST_0001)" && exit 1

ARCH=$(uname -m)
case "$ARCH" in
  x86_64|amd64) ARCH="amd64" ;;
  aarch64|arm64) ARCH="arm64" ;;
  *) msg_err "$(L MSG_INST_0002 "$ARCH")"; exit 1 ;;
esac

if [[ -f /etc/os-release ]]; then
  source /etc/os-release
  OS="${ID:-unknown}"
else
  OS="unknown"
fi

msg "${BOLD}${CYAN}"
msg "  ███████╗██╗   ██╗███████╗██╗ ██████╗ ███╗   ██╗██████╗  ██████╗ ██╗  ██╗"
msg "  ██╔════╝██║   ██║██╔════╝██║██╔═══██╗████╗  ██║██╔══██╗██╔═══██╗╚██╗██╔╝"
msg "  █████╗  ██║   ██║███████╗██║██║   ██║██╔██╗ ██║██████╔╝██║   ██║ ╚███╔╝ "
msg "  ██╔══╝  ██║   ██║╚════██║██║██║   ██║██║╚██╗██║██╔══██╗██║   ██║ ██╔██╗ "
msg "  ██║     ╚██████╔╝███████║██║╚██████╔╝██║ ╚████║██████╔╝╚██████╔╝██╔╝ ██╗"
msg "  ╚═╝      ╚═════╝ ╚══════╝╚═╝ ╚═════╝ ╚═╝  ╚═══╝╚═════╝  ╚═════╝ ╚═╝  ╚═╝"
msg "${RESET}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FB_VERSION="unknown"
if [[ -r "$SCRIPT_DIR/version.txt" ]]; then
  FB_VERSION="$(tr -d '[:space:]' < "$SCRIPT_DIR/version.txt")"
fi
msg "$(L MSG_INST_0003 "${GREEN}" "${FB_VERSION}" "${RESET}")"
msg "$(L MSG_INST_0004 "${CYAN}" "${RESET}")"
msg "$(L MSG_INST_0005 "${YELLOW}" "${RESET}")"
msg ""

msg_info "$(L MSG_INST_0006 "$OS" "$ARCH")"

INSTALL_HAD_CONFIG=0
[[ -e "${HOME:-/root}/.config/fusionbox/config.yaml" || -L "${HOME:-/root}/.config/fusionbox/config.yaml" ]] && INSTALL_HAD_CONFIG=1

# Shared finisher: tighten permissions, create symlink, seed default config
_finalize_install() {
  local source="$1"
  [[ -f "$source/src/lib/deploy.sh" && ! -L "$source/src/lib/deploy.sh" ]] || return 1
  bash -n "$source/src/lib/deploy.sh" || return 1
  source "$source/src/lib/deploy.sh"
  fusion_deploy "$source" "$FUSION_BASE" "$FUSION_BIN"
}

_finish_install_telemetry() {
  local common="$FUSION_BASE/src/lib/common.sh"
  [[ -f "$common" && ! -L "$common" ]] || return 0
  FUSION_SRC="$FUSION_BASE/src"
  source "$common" || return 0
  FUSION_VER="$FB_VERSION"
  if [[ -r "$FUSION_BASE/version.txt" ]]; then
    FUSION_VER="$(tr -d '[:space:]' < "$FUSION_BASE/version.txt")"
  fi
  F_OS="$OS"
  _load_config
  if ! _telemetry_install_consent "$INSTALL_HAD_CONFIG"; then
    msg "$(L MSG_INST_0007 "${YELLOW}" "${RESET}")"
    CONFIG_general_stats=false
  fi
  _telemetry_event install || true
}

# Offline fallback: install from the directory this script lives in
_do_local_install() {
  _il_load_from "$SCRIPT_DIR/src/i18n" || true
_finalize_install "$SCRIPT_DIR"
  msg ""
  msg_ok "$(L MSG_INST_0008)"
  _finish_install_telemetry
  msg "$(L MSG_INST_0009)"
  exit 0
}

_json_string() {
  local key="$1"
  tr -d '\r\n' < "$2" | sed -n "s/.*\"$key\"[[:space:]]*:[[:space:]]*\"\([^\"]*\)\".*/\1/p"
}

_validate_archive() {
  local archive="$1" root="$2" entry target type line
  local listing="$TMPDIR/archive.list" verbose="$TMPDIR/archive.verbose"

  tar tzf "$archive" > "$listing" || return 1
  tar tvzf "$archive" > "$verbose" || return 1
  while IFS= read -r entry; do
    entry="${entry#./}"
    [[ -n "$entry" && "$entry" != /* && "$entry" != *\\* ]] || return 1
    case "/$entry/" in
      */../*|*/./*) return 1 ;;
    esac
    [[ "$entry" == "$root" || "$entry" == "$root/" || "$entry" == "$root/"* ]] || return 1
  done < "$listing"

  while IFS= read -r line; do
    type="${line:0:1}"
    [[ "$type" == "-" || "$type" == "d" ]] || return 1
  done < "$verbose"

  for target in fusion.sh install.sh version.txt src/init.sh src/lib/deploy.sh; do
    grep -Fxq "$root/$target" "$listing" || return 1
  done
}

_verify_downloaded() {
  # 校验已下载到 $TMPDIR/fusionbox.tar.gz 的资产与 $TMPDIR/SHA256SUMS 中
  # $1（资产名）声明的摘要一致。GitHub 与镜像两条下载路径共用。
  local asset="$1" expected actual
  expected="$(while read -r sum name rest; do
    name="${name#\*}"
    if [[ "$name" == "$asset" && -z "$rest" && "$sum" =~ ^[0-9a-fA-F]{64}$ ]]; then
      printf '%s\n' "${sum,,}"
    fi
  done < "$TMPDIR/SHA256SUMS")"
  [[ "$expected" =~ ^[0-9a-f]{64}$ ]] || return 1
  actual="$(sha256sum "$TMPDIR/fusionbox.tar.gz" | cut -d ' ' -f 1)"
  [[ "$actual" == "$expected" ]] || return 1
}

_download_release() {
  local metadata="$TMPDIR/latest-release.json"
  local tag asset checksum_url

  if [[ -n "$TARGET_TAG" ]]; then
    tag="$TARGET_TAG"
    msg_info "$(L MSG_INST_0036 "$tag")"
  else
    if ! curl -fsSL --connect-timeout 10 --retry 2 \
        -H 'Accept: application/vnd.github+json' \
        -H 'X-GitHub-Api-Version: 2022-11-28' \
        "$FUSION_API/releases/latest" -o "$metadata"; then
      return 2
    fi
    tag="$(_json_string tag_name "$metadata")"
    [[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || return 2
    msg_info "$(L MSG_INST_0010 "$tag")"
  fi
  asset="FusionBox-$tag.tar.gz"
  checksum_url="$FUSION_REPO/releases/download/$tag/SHA256SUMS"
  curl -fsSL --connect-timeout 10 --retry 2 \
    "$FUSION_REPO/releases/download/$tag/$asset" -o "$TMPDIR/fusionbox.tar.gz" || return 1
  curl -fsSL --connect-timeout 10 --retry 2 \
    "$checksum_url" -o "$TMPDIR/SHA256SUMS" || return 1

  _verify_downloaded "$asset" || return 1

  DOWNLOAD_ROOT="FusionBox"
  DOWNLOAD_SOURCE="release $tag"
}

# CNB 镜像下载：最新 tag 由 /-/releases/latest 的 307 Location 匿名发现
# （CNB 的匿名 raw/archive 是软 404 HTML，不能用于下载）；资产与 SHA256SUMS
# 同源校验后才安装，校验不通过不会落盘到系统。
_mirror_latest_tag() {
  local loc
  loc="$(curl -fsSI --connect-timeout 10 --retry 2 \
    "$FUSION_MIRROR/-/releases/latest" 2>/dev/null | tr -d '\r' \
    | sed -n 's#^[Ll]ocation:[[:space:]].*/-/releases/tag/##p' | tail -n 1)"
  [[ "$loc" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || return 1
  printf '%s' "$loc"
}

_download_mirror() {
  local tag asset
  msg_info "$(L MSG_INST_0035)"
  tag="${TARGET_TAG:-}"
  if [[ -z "$tag" ]]; then
    tag="$(_mirror_latest_tag)" || return 1
  fi
  asset="FusionBox-$tag.tar.gz"
  curl -fsSL --connect-timeout 10 --retry 2 \
    "$FUSION_MIRROR/-/releases/download/$tag/$asset" -o "$TMPDIR/fusionbox.tar.gz" || return 1
  curl -fsSL --connect-timeout 10 --retry 2 \
    "$FUSION_MIRROR/-/releases/download/$tag/SHA256SUMS" -o "$TMPDIR/SHA256SUMS" || return 1

  _verify_downloaded "$asset" || return 1

  DOWNLOAD_ROOT="FusionBox"
  DOWNLOAD_SOURCE="mirror $tag"
}

_download_main_fallback() {
  msg "$(L MSG_INST_0011 "${YELLOW}" "${RESET}")"
  msg "$(L MSG_INST_0012 "${YELLOW}" "${RESET}")"
  curl -fsSL --connect-timeout 10 --retry 2 \
    "$FUSION_REPO/archive/refs/heads/$FUSION_BRANCH.tar.gz" -o "$TMPDIR/fusionbox.tar.gz" || return 1
  DOWNLOAD_ROOT="FusionBox-$FUSION_BRANCH"
  DOWNLOAD_SOURCE="main branch fallback (no release checksum)"
}

# 连通性探测不能用 curl：裸系统上 curl 正是下面那个循环要装的依赖，命令不存在时
# `curl ...` 以 127 退出，会被误判成"网络不可用"而直接中止，自动补依赖永远走不到。
_net_ok=0
_net_mirror_ok=0
if command -v curl >/dev/null 2>&1; then
  curl -s --connect-timeout 5 https://github.com >/dev/null 2>&1 && _net_ok=1
elif command -v wget >/dev/null 2>&1; then
  wget -q -T 5 -t 1 -O /dev/null https://github.com 2>/dev/null && _net_ok=1
else
  (exec 3<>"/dev/tcp/github.com/443") 2>/dev/null && _net_ok=1
fi

if [[ $_net_ok == 0 ]]; then
  # GitHub 不可达不等于断网：用 /dev/tcp（bash 内建，裸系统没有 curl/wget 也能探）
  # 探测镜像主机。可达则照常装依赖（系统源不经 GitHub），随后走镜像下载。
  _mirror_host="${FUSION_MIRROR#https://}"
  _mirror_host="${_mirror_host%%/*}"
  (exec 3<>"/dev/tcp/$_mirror_host/443") 2>/dev/null && _net_mirror_ok=1
fi

if [[ $_net_ok == 0 ]]; then
  # 本地树优先（与镜像后备引入前的行为一致）：脚本所在目录带完整安装树时
  # 直接本地安装——镜像引导（README 四行）已对 tarball 做过 SHA256 校验，
  # 不应再二次下载；仅当本地无树时才走镜像下载路径。
  if [[ -z "$TARGET_TAG" && -f "$SCRIPT_DIR/fusion.sh" ]]; then
    _do_local_install
  fi
  if [[ $_net_mirror_ok == 0 ]]; then
    msg_err "$(L MSG_INST_0013)"
    exit 1
  fi
fi

# 干净镜像（尤其容器里的 Ubuntu）可能完全没有包索引，直接 install 会报
# "Unable to locate package"；首次装依赖前刷一次索引，失败不中止（让真正的安装步骤报错）。
_dep_index_refreshed=0
_ensure_dep_index() {
  # --force：绕过一次性守卫，用于安装失败后的强制重刷（首次 update 可能只成功了一部分）
  [[ $_dep_index_refreshed == 1 && "${1:-}" != "--force" ]] && return 0
  _dep_index_refreshed=1
  case "$OS" in
    ubuntu|debian) apt-get update -qq >/dev/null 2>&1 || true ;;
    centos|rhel|fedora) yum -q makecache >/dev/null 2>&1 || true ;;
    alpine) apk update >/dev/null 2>&1 || true ;;
  esac
}

for dep in curl tar sha256sum sed grep; do
  command -v "$dep" &>/dev/null && continue
  msg_info "$(L MSG_INST_0014 "$dep")"
  _ensure_dep_index
  # 首次安装可能撞上镜像池与索引瞬时不同步（真机 24.04 撞过 security 池 404），
  # 失败后强制刷新索引重试一次；重试也失败时组内以 || true 收尾（set -e 下不得
  # 裸死），落到下方 command -v 检查打印 MSG_INST_0016 后退出。
  case "$OS" in
    ubuntu|debian)
      apt-get install -y curl tar coreutils sed grep \
        || { _ensure_dep_index --force; apt-get install -y curl tar coreutils sed grep || true; } ;;
    centos|rhel|fedora)
      yum install -y curl tar coreutils sed grep \
        || { _ensure_dep_index --force; yum install -y curl tar coreutils sed grep || true; } ;;
    alpine)
      apk add curl tar coreutils sed grep \
        || { _ensure_dep_index --force; apk add curl tar coreutils sed grep || true; } ;;
    *) msg_err "$(L MSG_INST_0015 "$dep" "$OS")"; exit 1 ;;
  esac
  command -v "$dep" &>/dev/null || { msg_err "$(L MSG_INST_0016 "$dep")"; exit 1; }
done

# 先下载解压到临时目录，全部成功后才替换现有安装（避免"先删后下"失败导致两空）
msg_info "$(L MSG_INST_0017)"
TMPDIR=$(mktemp -d)
trap 'rm -rf -- "$TMPDIR"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
DOWNLOAD_ROOT=""
DOWNLOAD_SOURCE=""
if [[ $_net_ok == 1 ]]; then
  if _download_release; then
    :
  else
    download_status=$?
    if [[ -n "$TARGET_TAG" ]]; then
      # 钉定版本：只能按该 tag 从镜像再试一次，绝不回退到 main 或本地任意版本
      _download_mirror || { msg_err "$(L MSG_INST_0019)"; exit 1; }
    elif [[ $download_status -eq 2 ]]; then
      _download_main_fallback || _download_mirror || { [[ -f "$SCRIPT_DIR/fusion.sh" ]] && _do_local_install; msg_err "$(L MSG_INST_0018)"; exit 1; }
    else
      # Release 下载或校验失败：镜像资产与 GitHub 同源，值得一试再放弃
      _download_mirror || { [[ -f "$SCRIPT_DIR/fusion.sh" ]] && _do_local_install; msg_err "$(L MSG_INST_0019)"; exit 1; }
    fi
  fi
else
  # GitHub 整体不可达（探测阶段已确认镜像可达）：直接走镜像，仍然过 SHA256 校验
  _download_mirror || { msg_err "$(L MSG_INST_0019)"; exit 1; }
fi

_validate_archive "$TMPDIR/fusionbox.tar.gz" "$DOWNLOAD_ROOT" || {
  msg_err "$(L MSG_INST_0020)"
  exit 1
}
tar xzf "$TMPDIR/fusionbox.tar.gz" -C "$TMPDIR"
_il_load_from "$TMPDIR/$DOWNLOAD_ROOT/src/i18n" || true
if [[ -n "$TARGET_TAG" ]]; then
  _got_version="$(tr -d '[:space:]' < "$TMPDIR/$DOWNLOAD_ROOT/version.txt" 2>/dev/null || true)"
  if [[ "$_got_version" != "${TARGET_TAG#v}" ]]; then
    msg_err "$(L MSG_INST_0039 "${TARGET_TAG#v}" "${_got_version:-unknown}")"
    exit 1
  fi
fi
[[ -f "$TMPDIR/$DOWNLOAD_ROOT/fusion.sh" && -f "$TMPDIR/$DOWNLOAD_ROOT/src/lib/deploy.sh" ]] || {
  msg_err "$(L MSG_INST_0021)"
  exit 1
}
msg_info "$(L MSG_INST_0022 "$DOWNLOAD_SOURCE")"

msg_info "$(L MSG_INST_0023 "$FUSION_BASE")"
_finalize_install "$TMPDIR/$DOWNLOAD_ROOT"

rm -rf "$TMPDIR"

msg ""
msg_ok "$(L MSG_INST_0024)"
_finish_install_telemetry

# 交互式安装完直接进主菜单（fusionbox 无参数即主菜单）。curl | bash 时 stdin 是脚本本身、
# -t 0 为假，会走下面的用法提示分支，不会把剩余脚本行当成菜单输入吃掉。
if [[ -t 0 && -t 1 ]]; then
  msg ""
  msg_info "$(L MSG_INST_0034)"
  exec "$FUSION_BIN"
fi

msg ""
msg "$(L MSG_INST_0025 "${BOLD}" "${RESET}")"
msg "$(L MSG_INST_0026 "${CYAN}" "${RESET}")"
msg "$(L MSG_INST_0027 "${CYAN}" "${RESET}")"
msg "$(L MSG_INST_0028 "${CYAN}" "${RESET}")"
msg "$(L MSG_INST_0029 "${CYAN}" "${RESET}")"
msg "$(L MSG_INST_0030 "${CYAN}" "${RESET}")"
msg "$(L MSG_INST_0031 "${CYAN}" "${RESET}")"
msg "$(L MSG_INST_0032 "${CYAN}" "${RESET}")"
msg "$(L MSG_INST_0033 "${CYAN}" "${RESET}")"
msg ""
exit 0
