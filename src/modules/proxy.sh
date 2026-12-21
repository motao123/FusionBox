# FusionBox 代理管理模块
# 支持多后端：Xray-core、v2ray-core、sing-box、Clash.Meta

# ---- 路径定义 ----
P_BASE_DIR="/etc/fusionbox/proxy"
P_BIN_DIR="$P_BASE_DIR/bin"
P_CONF_DIR="$P_BASE_DIR/conf"
P_LOG_DIR="/var/log/fusionbox-proxy"
P_SERVICE_DIR="/etc/systemd/system"
# 可选根目录覆盖（隔离测试/镜像）：shell 侧与 proxy_users.py 使用同一根目录。
if [[ -n "${FUSION_PROXY_ROOT:-}" && "${FUSION_PROXY_ROOT%/}" != "" ]]; then
  _FB_PROXY_ROOT="${FUSION_PROXY_ROOT%/}"
  P_BASE_DIR="${_FB_PROXY_ROOT}/etc/fusionbox/proxy"
  P_BIN_DIR="$P_BASE_DIR/bin"
  P_CONF_DIR="$P_BASE_DIR/conf"
  P_LOG_DIR="${_FB_PROXY_ROOT}/var/log/fusionbox-proxy"
  P_SERVICE_DIR="${_FB_PROXY_ROOT}/etc/systemd/system"
  _FB_PROXY_ISOLATED=1
  unset _FB_PROXY_ROOT
fi

# ---- 支持的后端 ----
# 仅列「本模块能生成并校验其配置」的服务端内核：xray / v2ray 由本模块直接生成
# Xray JSON；sing-box 安装后交给 233boy 脚本接管。
# Clash.Meta（mihomo）有意不在列：它的配置 schema（proxies/proxy-groups/rules）
# 与本模块生成的 Xray JSON（inbounds/outbounds）不兼容，启动参数也不同
# （mihomo 是 `-f`，不是 `run -c`）。此前列入会导致「装得上、加不了节点、
# 服务也起不来」。如需历史安装的清理，见 proxy_uninstall 与 _proxy_rebuild_config
# 的 clash-meta 分支（保留兼容）。
P_BACKENDS=(
  "xray:Xray:https://github.com/XTLS/Xray-core"
  "v2ray:v2ray:https://github.com/v2fly/v2ray-core"
  "sing-box:sing-box:https://github.com/SagerNet/sing-box"
)

# ---- 支持的协议 ----
P_PROTOCOLS=(
  "VLESS-TCP"       "vless"   "tcp"
  "VLESS-WS"        "vless"   "ws"
  "VLESS-GRPC"      "vless"   "grpc"
  "VLESS-HTTPUpgrade" "vless" "httpupgrade"
  "VMess-TCP"       "vmess"   "tcp"
  "VMess-WS"        "vmess"   "ws"
  "VMess-GRPC"      "vmess"   "grpc"
  "VMess-HTTPUpgrade" "vmess" "httpupgrade"
  "Trojan-TCP"      "trojan"  "tcp"
  "Trojan-WS"       "trojan"  "ws"
  "Trojan-GRPC"     "trojan"  "grpc"
  "Hysteria2"       "hysteria2" "udp"
  "TUIC"            "tuic"    "udp"
  "Shadowsocks"     "shadowsocks" "tcp"
  "SOCKS5"          "socks"   "tcp"
)

# ---- 随机密钥生成（128-bit hex，可用于 UUID 回退与协议密码） ----
_proxy_gen_secret() {
  if command -v openssl &>/dev/null; then
    openssl rand -hex 16
  else
    head -c 16 /dev/urandom | od -An -tx1 | tr -d ' \n'
  fi
}

# ---- 233boy/sing-box 集成 ----
# 社区最佳实践的 sing-box 管理脚本：https://github.com/233boy/sing-box
# 真实内核装在 /etc/sing-box/bin/（与 FusionBox 自有内核目录不冲突），
# 管理命令为 /usr/local/bin/sing-box，服务名 sing-box，配置 /etc/sing-box/conf/
SB_SH_BIN="/usr/local/bin/sing-box"
SB_CORE_DIR="/etc/sing-box"

_singbox_233_installed() {
  [[ -x "$SB_SH_BIN" ]] && _proxy_link_points_to "$SB_SH_BIN" "$SB_CORE_DIR/sh/sing-box.sh"
}

# Resolve ownership without executing commands, including dangling native links.
_proxy_link_points_to() {
  [[ -L "$1" && "$(readlink -m -- "$1")" == "$(readlink -m -- "$2")" ]]
}

# 233boy/sing-box 安装（脚本落地临时文件再执行；官方安装器全程无交互）
_singbox_233_install() {
  _singbox_233_installed && return 0
  local path
  for path in "$SB_SH_BIN" "$(dirname "$SB_SH_BIN")/sb" "$SB_CORE_DIR" \
    "$P_SERVICE_DIR/sing-box.service" /var/log/sing-box; do
    if [[ -e "$path" || -L "$path" ]]; then
      msg_err "$(L MSG_PROXY_0104 "$path")"
      return 1
    fi
  done
  msg_info "$(L MSG_PROXY_0105)"
  local tmpf
  tmpf=$(mktemp) || return $?
  local rc=0
  _download "https://raw.githubusercontent.com/233boy/sing-box/main/install.sh" "$tmpf" || rc=$?
  if [[ $rc -ne 0 ]]; then
    msg_err "$(L MSG_PROXY_0106)"
    rm -f "$tmpf"
    return "$rc"
  fi
  bash "$tmpf" || rc=$?
  rm -f "$tmpf"
  if [[ $rc -ne 0 ]]; then
    msg_err "$(L MSG_PROXY_0107 "$rc")"
    return "$rc"
  fi
  if ! _singbox_233_installed; then
    msg_err "$(L MSG_PROXY_0108)"
    return 1
  fi
  msg_ok "$(L MSG_PROXY_0109)"
  msg_info "$(L MSG_PROXY_0110)"
  _log_write "$(L MSG_PROXY_0111)"
}

# 入口: fusionbox proxy sb [参数] —— 无参数进 233boy 交互主菜单，带参数原样透传
proxy_sb() {
  _require_root || return $?
  if ! _singbox_233_installed; then
    confirm "$(L MSG_PROXY_0112)" || return 1
    _singbox_233_install || return $?
    return
  fi
  if [[ $# -gt 0 ]]; then
    "$SB_SH_BIN" "$@"
  else
    "$SB_SH_BIN"
  fi
}

# ---- 主入口 ----
proxy_main() {
  local cmd="${1:-menu}"; shift || true

  case "$cmd" in
    install|i)      proxy_install "$@" ;;
    uninstall|un)   proxy_uninstall "$@" ;;
    add|a)          proxy_add "$@" ;;
    del|d|remove)   proxy_del "$@" ;;
    list|l)         proxy_list ;;
    info)           proxy_info "$@" ;;
    start)          proxy_service "start" ;;
    stop)           proxy_service "stop" ;;
    restart)        proxy_service "restart" ;;
    status|s)       proxy_status ;;
    log)            proxy_log ;;
    bbr)            proxy_bbr "$@" ;;
    sb|singbox)     proxy_sb "$@" ;;
    url|share)      proxy_url "$@" ;;
    sub|subscription) proxy_sub "$@" ;;
    user|users)     proxy_user "$@" ;;
    menu|main)      proxy_menu ;;
    help|h)         proxy_help ;;
    *)              _module_unknown_cmd "proxy" "$cmd" ;;
  esac
}

# ---- 安装代理核心 ----
proxy_install() {
  _require_root || return $?
  msg_title "$(L MSG_PROXY_0113)"
  msg ""

  # 选择后端
  msg "$(L MSG_PROXY_0114)"
  local i=1
  for be in "${P_BACKENDS[@]}"; do
    local name="${be%%:*}"; local rest="${be#*:}"; local label="${rest%%:*}"
    local installed=""
    [[ -f "$P_BIN_DIR/$name" ]] && installed="$(L MSG_PROXY_0115 "${F_GREEN}" "${F_RESET}")"
    msg "  ${F_GREEN}$i${F_RESET}) $label$installed"
    i=$((i+1))
  done
  msg ""
  read -p "$(L MSG_PROXY_0116 "${#P_BACKENDS[@]}")" be_choice
  [[ "$be_choice" =~ ^[0-9]+$ ]] || { msg_err "$(L MSG_PROXY_0117)"; return 1; }
  be_choice=$((be_choice - 1))

  if [[ $be_choice -lt 0 || $be_choice -ge ${#P_BACKENDS[@]} ]]; then
    msg_err "$(L MSG_PROXY_0117)"
    return 1
  fi

  local be_entry="${P_BACKENDS[$be_choice]}"
  local be_name="${be_entry%%:*}"
  local rest="${be_entry#*:}"
  local be_label="${rest%%:*}"
  local be_repo="${rest#*:}"

  # sing-box 后端交由 233boy 脚本接管（社区最佳实践，自动 REALITY + 全协议管理）
  if [[ "$be_name" == "sing-box" ]]; then
    if _singbox_233_installed; then
      msg_ok "$(L MSG_PROXY_0111)"
      proxy_sb
      return
    fi
    confirm "$(L MSG_PROXY_0118)" || return
    _singbox_233_install
    return
  fi

  local command_path="/usr/local/bin/$be_name"
  if [[ -e "$command_path" || -L "$command_path" ]] && \
    ! _proxy_link_points_to "$command_path" "$P_BIN_DIR/$be_name"; then
    msg_err "$(L MSG_PROXY_0119 "$command_path")"
    return 1
  fi

  # 检查是否已安装
  if [[ -f "$P_BIN_DIR/$be_name" ]]; then
    msg_warn "$(L MSG_PROXY_0120 "$be_label")"
    confirm "$(L MSG_PROXY_0121)" || return
  fi

  # 创建目录（配置目录存放密钥，权限收紧）
  mkdir -p "$P_BIN_DIR" "$P_CONF_DIR" "$P_LOG_DIR"
  chmod 700 "$P_CONF_DIR"

  # 检测架构
  local arch="amd64"
  [[ "$F_ARCH" == "arm64" ]] && arch="arm64"

  # 下载安装（长等待，给出阶段反馈）
  progress_begin 4
  progress_step "$(_tr MSG_PROXY_STAGES_1)"
  local tmpdir=$(mktemp -d)

  # xray/v2ray 的发行包是 zip：解包依赖 unzip。最小化系统（如容器/云镜像）常缺失，
  # 缺失时按包管理器自动安装（与 install.sh 的依赖补齐同语义），失败则给出提示。
  if [[ "$be_name" == "xray" || "$be_name" == "v2ray" ]] && ! command -v unzip >/dev/null 2>&1; then
    msg_info "$(L MSG_PROXY_0208)"
    # 首次失败后刷新包索引再试一次：最小化系统的 apt/yum 索引常是过期的，
    # 而这恰恰是最可能缺 unzip 的场景（与 install.sh 的依赖补齐同语义）。
    _proxy_install_unzip() {
      case "$F_PKG_MGR" in
        apt)  apt-get install -y unzip >/dev/null 2>&1 ;;
        yum)  yum install -y unzip >/dev/null 2>&1 ;;
        apk)  apk add unzip >/dev/null 2>&1 ;;
        *)    return 1 ;;
      esac
    }
    if ! _proxy_install_unzip; then
      case "$F_PKG_MGR" in
        apt)  apt-get update -qq >/dev/null 2>&1 || true ;;
        yum)  yum -q makecache >/dev/null 2>&1 || true ;;
        apk)  apk update >/dev/null 2>&1 || true ;;
      esac
      _proxy_install_unzip || true
    fi
    command -v unzip >/dev/null 2>&1 || {
      msg_err "$(L MSG_PROXY_0209)"
      rm -rf "$tmpdir"
      progress_end
      return 1
    }
  fi

  case "$be_name" in
    xray)      _proxy_download_xray "$tmpdir" "$arch" ;;
    v2ray)     _proxy_download_v2ray "$tmpdir" "$arch" ;;
    sing-box)  _proxy_download_singbox "$tmpdir" "$arch" ;;
  esac

  if [[ ! -f "$tmpdir/$be_name" ]]; then
    msg_err "$(L MSG_PROXY_0122)"
    rm -rf "$tmpdir"
    progress_end
    return 1
  fi

  progress_step "$(_tr MSG_PROXY_STAGES_2)"
  cp "$tmpdir/$be_name" "$P_BIN_DIR/$be_name"
  chmod +x "$P_BIN_DIR/$be_name"
  ln -sf "$P_BIN_DIR/$be_name" "/usr/local/bin/$be_name" 2>/dev/null
  rm -rf "$tmpdir"

  # 保存当前后端
  echo "$be_name" > "$P_BASE_DIR/current_backend"

  # 安装 systemd 服务
  progress_step "$(_tr MSG_PROXY_STAGES_3)"
  _proxy_install_service "$be_name"

  progress_step "$(_tr MSG_PROXY_STAGES_4)"
  local ver=$($P_BIN_DIR/$be_name version 2>/dev/null | head -1)
  progress_end
  msg_ok "$(L MSG_PROXY_0123 "$be_label" "$ver")"
  _log_write "$(L MSG_PROXY_0124 "$be_label" "$ver")"
  pause
}

# ---- 下载函数 ----
_proxy_download_xray() {
  local tmpdir="$1"; local arch="$2"
  local api_url="https://api.github.com/repos/XTLS/Xray-core/releases/latest"
  local info=$(curl -s "$api_url" 2>/dev/null)
  local tag=$(echo "$info" | grep '"tag_name"' | cut -d'"' -f4)
  [[ -z "$tag" ]] && return 1
  # Xray uses "64" for amd64, "arm64-v8a" for arm64
  local xray_arch="64"
  [[ "$arch" == "arm64" ]] && xray_arch="arm64-v8a"
  local filename="Xray-linux-${xray_arch}.zip"
  local dl_url="https://github.com/XTLS/Xray-core/releases/download/$tag/$filename"
  _download "$dl_url" "$tmpdir/xray.zip" || return 1
  unzip -o "$tmpdir/xray.zip" xray -d "$tmpdir/" 2>/dev/null
}

_proxy_download_v2ray() {
  local tmpdir="$1"; local arch="$2"
  local api_url="https://api.github.com/repos/v2fly/v2ray-core/releases/latest"
  local info=$(curl -s "$api_url" 2>/dev/null)
  local tag=$(echo "$info" | grep '"tag_name"' | cut -d'"' -f4)
  [[ -z "$tag" ]] && return 1
  # v2ray uses "64" for amd64
  local v2ray_arch="64"
  [[ "$arch" == "arm64" ]] && v2ray_arch="arm64-v8a"
  local filename="v2ray-linux-${v2ray_arch}.zip"
  local dl_url="https://github.com/v2fly/v2ray-core/releases/download/$tag/$filename"
  _download "$dl_url" "$tmpdir/v2ray.zip" || return 1
  unzip -o "$tmpdir/v2ray.zip" v2ray -d "$tmpdir/" 2>/dev/null
}

_proxy_download_singbox() {
  local tmpdir="$1"; local arch="$2"
  local api_url="https://api.github.com/repos/SagerNet/sing-box/releases/latest"
  local info=$(curl -s "$api_url" 2>/dev/null)
  local tag=$(echo "$info" | grep '"tag_name"' | cut -d'"' -f4)
  [[ -z "$tag" ]] && return 1
  # Try glibc first, then plain
  local ver="${tag#v}"
  local filename="sing-box-${ver}-linux-${arch}.tar.gz"
  local dl_url="https://github.com/SagerNet/sing-box/releases/download/$tag/$filename"
  if ! _download "$dl_url" "$tmpdir/sing-box.tar.gz" 2>/dev/null; then
    filename="sing-box-${ver}-linux-${arch}-glibc.tar.gz"
    dl_url="https://github.com/SagerNet/sing-box/releases/download/$tag/$filename"
    _download "$dl_url" "$tmpdir/sing-box.tar.gz" || return 1
  fi
  tar xzf "$tmpdir/sing-box.tar.gz" -C "$tmpdir" 2>/dev/null
  find "$tmpdir" -name "sing-box" -type f -not -path "*/sing-box.tar.gz" -exec cp {} "$tmpdir/" \; 2>/dev/null
  # Also check if binary is in extracted subdirectory
  if [[ ! -f "$tmpdir/sing-box" ]]; then
    local extracted_dir=$(find "$tmpdir" -maxdepth 1 -type d -name "sing-box-*" | head -1)
    [[ -f "$extracted_dir/sing-box" ]] && cp "$extracted_dir/sing-box" "$tmpdir/"
  fi
}

# ---- 重建主配置文件（合并所有子配置） ----
_proxy_rebuild_config() {
  local all_inbounds=""
  local all_outbounds='[{"protocol": "freedom", "tag": "direct"}]'
  local first=1

  for f in "$P_CONF_DIR"/*.json; do
    [[ ! -f "$f" ]] && continue
    [[ "$(basename "$f")" == "config.json" ]] && continue

    # Use python3/jq to extract inbounds if available, else use sed with unique marker
    local inbound=""
    if command -v jq &>/dev/null; then
      inbound=$(jq -c '.inbounds[]' "$f" 2>/dev/null)
    elif command -v python3 &>/dev/null; then
      inbound=$(python3 -c "import json; d=json.load(open('$f')); [print(json.dumps(x)) for x in d.get('inbounds',[])]" 2>/dev/null)
    else
      # Fallback: use awk with a unique start marker and end at the line with only }],
      inbound=$(awk '/"inbounds"/{found=1; next} found && /^[[:space:]]*\}\],/{exit} found{print}' "$f")
      # Remove trailing }],
      inbound=$(echo "$inbound" | sed '$ s/}],.*//')
    fi
    if [[ -n "$inbound" ]]; then
      if [[ $first -eq 1 ]]; then
        all_inbounds="$inbound"
        first=0
      else
        all_inbounds="${all_inbounds},
$inbound"
      fi
    fi
  done

  # 活动后端 xray 时启用统计 API（多用户流量/配额依赖 user>>>email>>> 统计）。
  local backend probe_bin="" extra_config=""
  backend=$(cat "$P_BASE_DIR/current_backend" 2>/dev/null)
  if [[ "$backend" == "xray" ]]; then
    local api_inbound='{"listen":"127.0.0.1","port":10085,"protocol":"dokodemo-door","settings":{"address":"127.0.0.1"},"tag":"api"}'
    if [[ -n "$all_inbounds" ]]; then
      all_inbounds="${all_inbounds},
$api_inbound"
    else
      all_inbounds="$api_inbound"
    fi
    extra_config=',
  "api": {"tag": "api", "services": ["StatsService"]},
  "stats": {},
  "policy": {"levels": {"0": {"statsUserUplink": true, "statsUserDownlink": true}}},
  "routing": {"rules": [{"type": "field", "inboundTag": ["api"], "outboundTag": "api"}]}'
  fi

  # 写入前备份旧配置：校验失败时要能真正回滚。
  # 必须在 cat > 之前——写在后面等于备份的是刚写坏的新配置，回滚就成了空操作。
  local prev_cfg=""
  if [[ -f "$P_CONF_DIR/config.json" ]]; then
    prev_cfg="$P_CONF_DIR/.config.json.prev"
    cp -f "$P_CONF_DIR/config.json" "$prev_cfg" 2>/dev/null || prev_cfg=""
  fi

  cat > "$P_CONF_DIR/config.json" << MEOF
{
  "inbounds": [
$all_inbounds
  ],
  "outbounds": $all_outbounds$extra_config
}
MEOF
  chmod 600 "$P_CONF_DIR/config.json"   # 合并后的配置含全部入站密钥

  # 内核配置校验：一个坏 inbound 会拖死统一配置里的全部入站，绝不允许上线。
  # 必须用「当前活动后端」校验：拿别的内核去 test 这份配置会把合法配置误判为坏配置。
  if [[ -n "$backend" && -x "$P_BIN_DIR/$backend" ]]; then
    probe_bin="$P_BIN_DIR/$backend"
  fi
  if [[ -n "$probe_bin" ]]; then
    local test_ok=1
    case "$(basename "$probe_bin")" in
      xray)       "$probe_bin" run -test -c "$P_CONF_DIR/config.json" >/dev/null 2>&1 || test_ok=0 ;;
      v2ray)      "$probe_bin" test -c "$P_CONF_DIR/config.json" >/dev/null 2>&1 || test_ok=0 ;;
      sing-box)   "$probe_bin" check -c "$P_CONF_DIR/config.json" >/dev/null 2>&1 || test_ok=0 ;;
      clash-meta) "$probe_bin" -t -d "$P_CONF_DIR" -f "$P_CONF_DIR/config.json" >/dev/null 2>&1 || test_ok=0 ;;
      *)          test_ok=1 ;;   # 未知内核：不校验（保守放行，避免误杀合法配置）
    esac
    if (( ! test_ok )); then
      if [[ -n "$prev_cfg" && -f "$prev_cfg" ]]; then
        mv -f "$prev_cfg" "$P_CONF_DIR/config.json"
        chmod 600 "$P_CONF_DIR/config.json" 2>/dev/null || true
      else
        # 无旧配置可回滚：宁可不留配置，也不能让坏配置被服务加载
        rm -f "$P_CONF_DIR/config.json"
      fi
      msg_err "$(L MSG_PROXY_0207)"
      return 1
    fi
  fi
  # 注意不能用 `[[ -n "$prev_cfg" ]] && rm -f ...` 收尾：首次安装时 prev_cfg 为空，
  # && 短路会让整个函数返回 1，把「校验通过」误报成失败（调用方据此中止并清理）。
  if [[ -n "$prev_cfg" ]]; then rm -f "$prev_cfg"; fi
  return 0
}

# ---- 安装 systemd 服务 ----
_proxy_install_service() {
  local backend="$1"
  cat > "$P_SERVICE_DIR/fusionbox-proxy.service" << SEOF
[Unit]
Description=FusionBox Proxy Service ($backend)
After=network.target
# 每次增删配置都会 restart，连续操作会触发 systemd 默认启动限速（5次/10s）
StartLimitIntervalSec=0

[Service]
Type=simple
ExecStart=$P_BIN_DIR/$backend run -c $P_CONF_DIR/config.json
Restart=on-failure
RestartSec=5s
LimitNOFILE=infinity

[Install]
WantedBy=multi-user.target
SEOF
  if [[ "${_FB_PROXY_ISOLATED:-0}" == "1" ]]; then
    return 0
  fi
  systemctl daemon-reload 2>/dev/null
  systemctl enable fusionbox-proxy 2>/dev/null
}

# ---- 卸载 ----
proxy_uninstall() {
  _require_root || return $?
  msg_title "$(L MSG_PROXY_0125)"

  # Snapshot both owners before native removal can break the legacy shared link.
  local native=0 upstream=0 path be rc=0
  local native_links=()
  [[ -d "$P_BASE_DIR" ]] && native=1
  if [[ "${_FB_PROXY_ISOLATED:-0}" != "1" ]]; then
    _singbox_233_installed && upstream=1
    for be in xray v2ray sing-box clash-meta; do
      path="/usr/local/bin/$be"
      _proxy_link_points_to "$path" "$P_BIN_DIR/$be" && native_links+=("$path")
    done
  fi
  if [[ $native -eq 0 && $upstream -eq 0 ]]; then
    msg_warn "$(L MSG_PROXY_0126)"
    return 0
  fi

  if [[ $native -eq 1 ]] && confirm "$(L MSG_PROXY_0127)"; then
    local unit="$P_SERVICE_DIR/fusionbox-proxy.service" owned_unit=0
    for be in xray v2ray sing-box clash-meta; do
      if [[ ! -L "$unit" ]] && grep -Fxq "ExecStart=$P_BIN_DIR/$be run -c $P_CONF_DIR/config.json" "$unit" 2>/dev/null; then
        owned_unit=1
      fi
    done
    if [[ $owned_unit -eq 1 ]]; then
      if [[ "${_FB_PROXY_ISOLATED:-0}" != "1" ]]; then
        systemctl stop fusionbox-proxy || return $?
        systemctl disable fusionbox-proxy || return $?
      fi
      rm -f "$unit" || return $?
      if [[ "${_FB_PROXY_ISOLATED:-0}" != "1" ]]; then
        systemctl daemon-reload || return $?
      fi
    fi
    for path in "${native_links[@]}"; do
      rm -f "$path" || return $?
    done
    rm -rf "$P_BASE_DIR" "$P_LOG_DIR" || return $?
    msg_ok "$(L MSG_PROXY_0128)"
    _log_write "$(L MSG_PROXY_0128)"
  fi

  if [[ $upstream -eq 1 ]] && confirm "$(L MSG_PROXY_0129)"; then
    _singbox_233_installed || return 1
    "$SB_SH_BIN" uninstall || rc=$?
    if [[ $rc -ne 0 ]]; then
      msg_err "$(L MSG_PROXY_0130 "$rc")"
      return "$rc"
    fi
    msg_ok "$(L MSG_PROXY_0131)"
    _log_write "$(L MSG_PROXY_0131)"
  fi
  pause
  return 0
}

# ---- 后端-协议支持矩阵 ----
# xray/v2ray 不支持 hysteria2/tuic 入站；sing-box 走 233boy 脚本自管；clash-meta
# 已从可安装后端中移除（配置 schema 不兼容），此处 case 的兜底分支仅为兼容历史
# 安装的 current_backend=clash-meta —— 一律拒绝，避免配置写入后服务起不来。
_proxy_proto_supported() {
  local backend="$1" ptype="$2"
  case "$backend" in
    xray)
      [[ "$ptype" == "hysteria2" || "$ptype" == "tuic" ]] && return 1
      return 0 ;;
    v2ray)
      [[ "$ptype" == "hysteria2" || "$ptype" == "tuic" || "$ptype" == "trojan" ]] && return 1
      return 0 ;;
    *)
      return 1 ;;
  esac
}

# ---- 添加配置 ----
proxy_add() {
  _require_root
  # 只装了 233boy sing-box 时（自有目录不存在）也要正确引导
  if [[ ! -d "$P_BASE_DIR" ]] && _singbox_233_installed; then
    msg_info "$(L MSG_PROXY_0132)"
    msg_info "$(L MSG_PROXY_0133)"
    return 1
  fi
  if [[ ! -d "$P_BASE_DIR" ]]; then
    msg_err "$(L MSG_PROXY_0134)"
    return 1
  fi

  local backend=$(cat "$P_BASE_DIR/current_backend" 2>/dev/null)
  if [[ -z "$backend" ]]; then
    if _singbox_233_installed; then
      msg_info "$(L MSG_PROXY_0132)"
      msg_info "$(L MSG_PROXY_0133)"
      return 1
    fi
    msg_err "$(L MSG_PROXY_0135)"
    return 1
  fi

  # 选择协议
  msg_title "$(L MSG_PROXY_0136)"
  msg ""
  msg "$(L MSG_PROXY_0137 "${F_CYAN}" "$backend" "${F_RESET}")"
  msg ""
  _proxy_show_protocols
  read -p "$(L MSG_PROXY_0138 "${#P_PROTOCOLS[@]}")" proto_idx
  [[ "$proto_idx" =~ ^[0-9]+$ ]] || { msg_err "$(L MSG_PROXY_0117)"; return 1; }
  proto_idx=$((proto_idx - 1))

  local p_name="${P_PROTOCOLS[$((proto_idx * 3))]}"
  local p_type="${P_PROTOCOLS[$((proto_idx * 3 + 1))]}"
  local p_transport="${P_PROTOCOLS[$((proto_idx * 3 + 2))]}"

  if [[ -z "$p_name" ]]; then
    msg_err "$(L MSG_PROXY_0139)"
    return 1
  fi

  if ! _proxy_proto_supported "$backend" "$p_type"; then
    msg_err "$(L MSG_PROXY_0140 "$backend" "$p_name")"
    return 1
  fi

  msg_info "$(L MSG_PROXY_0141 "$p_name")"

  # 生成 UUID 和端口
  local uuid
  uuid=$(cat /proc/sys/kernel/random/uuid 2>/dev/null || uuidgen 2>/dev/null)
  if [[ -z "$uuid" ]]; then
    # /proc 与 uuidgen 均不可用时的回退：16 字节 CSPRNG 构造 v4 格式 UUID
    local h
    h="$(_proxy_gen_secret)"
    uuid="${h:0:8}-${h:8:4}-4${h:13:3}-8${h:17:3}-${h:20:12}"
  fi
  local port=$(_proxy_gen_port)

  # 生成配置文件
  local conf_file="$P_CONF_DIR/${p_name,,}-${port}.json"
  _proxy_generate_config "$p_name" "$p_type" "$p_transport" "$uuid" "$port" "$conf_file"

  if [[ -f "$conf_file" ]]; then
    msg_ok "$(L MSG_PROXY_0142 "$p_name" "$conf_file")"
    msg_info "$(L MSG_PROXY_0143 "$port" "$uuid")"
    # 校验失败（已回滚旧配置）时绝不能 restart：否则等于把坏配置加载进运行中的服务
    _proxy_rebuild_config || { rm -f "$conf_file"; return 1; }
    proxy_service "restart" 2>/dev/null
    _log_write "$(L MSG_PROXY_0144 "$p_name" "$port")"
  else
    msg_err "$(L MSG_PROXY_0145)"
    return 1
  fi
  pause
}

_proxy_show_protocols() {
  msg "$(L MSG_PROXY_0146)"
  local i=1; local idx=0
  while [[ $idx -lt ${#P_PROTOCOLS[@]} ]]; do
    msg "  ${F_GREEN}$i${F_RESET}) ${P_PROTOCOLS[$idx]}"
    i=$((i+1)); idx=$((idx+3))
  done
  msg ""
}

_proxy_gen_port() {
  local port
  for i in $(seq 1 100); do
    port=$((RANDOM % 50000 + 10000))
    if ! ss -tlnp 2>/dev/null | grep -q ":$port "; then
      echo "$port"; return
    fi
  done
  echo $((RANDOM % 50000 + 10000))
}

_proxy_generate_config() {
  local p_name="$1" p_type="$2" p_transport="$3" uuid="$4" port="$5" conf_file="$6"
  # 128-bit 随机密钥（旧版用 sha256(date +%s)，熵≈0，可离线爆破）
  local pass
  pass="$(_proxy_gen_secret)"

  case "$p_type" in
    vless)
      cat > "$conf_file" << JEOF
{
  "inbounds": [{
    "tag": "${p_name,,}-in",
    "listen": "0.0.0.0",
    "port": $port,
    "protocol": "vless",
    "settings": {"clients": [{"id": "$uuid"}], "decryption": "none"},
    "streamSettings": {"network": "$p_transport"}
  }],
  "outbounds": [{"protocol": "freedom", "tag": "direct"}]
}
JEOF
      ;;
    vmess)
      cat > "$conf_file" << JEOF
{
  "inbounds": [{
    "tag": "${p_name,,}-in",
    "listen": "0.0.0.0",
    "port": $port,
    "protocol": "vmess",
    "settings": {"clients": [{"id": "$uuid", "alterId": 0}]},
    "streamSettings": {"network": "$p_transport"}
  }],
  "outbounds": [{"protocol": "freedom", "tag": "direct"}]
}
JEOF
      ;;
    trojan)
      cat > "$conf_file" << JEOF
{
  "inbounds": [{
    "tag": "${p_name,,}-in",
    "listen": "0.0.0.0",
    "port": $port,
    "protocol": "trojan",
    "settings": {"clients": [{"password": "$pass"}]}
  }],
  "outbounds": [{"protocol": "freedom", "tag": "direct"}]
}
JEOF
      ;;
    hysteria2)
      cat > "$conf_file" << JEOF
{
  "inbounds": [{
    "tag": "hysteria2-in",
    "listen": "0.0.0.0",
    "port": $port,
    "protocol": "hysteria2",
    "settings": {"users": [{"password": "$pass"}]}
  }],
  "outbounds": [{"protocol": "freedom", "tag": "direct"}]
}
JEOF
      ;;
    tuic)
      cat > "$conf_file" << JEOF
{
  "inbounds": [{
    "tag": "tuic-in",
    "listen": "0.0.0.0",
    "port": $port,
    "protocol": "tuic",
    "settings": {"users": [{"uuid": "$uuid", "password": "$pass"}]}
  }],
  "outbounds": [{"protocol": "freedom", "tag": "direct"}]
}
JEOF
      ;;
    shadowsocks)
      cat > "$conf_file" << JEOF
{
  "inbounds": [{
    "tag": "ss-in",
    "listen": "0.0.0.0",
    "port": $port,
    "protocol": "shadowsocks",
    "settings": {"method": "aes-256-gcm", "password": "$pass"}
  }],
  "outbounds": [{"protocol": "freedom", "tag": "direct"}]
}
JEOF
      ;;
    socks)
      cat > "$conf_file" << JEOF
{
  "inbounds": [{
    "tag": "socks-in",
    "listen": "0.0.0.0",
    "port": $port,
    "protocol": "socks",
    "settings": {"auth": "password", "accounts": [{"user": "fusionbox", "pass": "$pass"}]}
  }],
  "outbounds": [{"protocol": "freedom", "tag": "direct"}]
}
JEOF
      ;;
  esac

  # 配置文件含明文密钥，禁止其他用户读取
  chmod 600 "$conf_file" 2>/dev/null
}

# ---- 列出配置 ----
proxy_list() {
  if [[ ! -d "$P_CONF_DIR" ]]; then
    msg_info "$(L MSG_PROXY_0147)"
    return
  fi

  local configs=()
  for f in "$P_CONF_DIR"/*.json; do
    [[ -f "$f" ]] && [[ "$(basename "$f")" != "config.json" ]] && configs+=("$f")
  done

  if [[ ${#configs[@]} -eq 0 ]]; then
    msg_info "$(L MSG_PROXY_0147)"
    return
  fi

  msg_title "$(L MSG_PROXY_0148)"
  local i=1
  for f in "${configs[@]}"; do
    local name=$(basename "$f" .json)
    local port=$(grep -o '"port": [0-9]*' "$f" 2>/dev/null | head -1 | awk '{print $2}')
    local proto=$(grep -o '"protocol": "[a-z]*' "$f" 2>/dev/null | head -1 | cut -d'"' -f4)
    msg "  ${F_GREEN}$i${F_RESET}) $name ${F_CYAN}($proto:$port)${F_RESET}"
    i=$((i+1))
  done
  msg ""
}

# ---- 查看配置 ----
proxy_info() {
  local name="$1"
  if [[ -z "$name" ]]; then
    proxy_list
    read -p "$(L MSG_PROXY_0149)" name
  fi

  local conf_file="$P_CONF_DIR/$name.json"
  [[ ! -f "$conf_file" ]] && conf_file=$(find "$P_CONF_DIR" -name "*$name*.json" 2>/dev/null | head -1)

  if [[ ! -f "$conf_file" ]]; then
    msg_err "$(L MSG_PROXY_0150 "$name")"
    return 1
  fi

  msg_title "$(L MSG_PROXY_0151 "$(basename "$conf_file" .json)")"
  if command -v jq &>/dev/null; then
    jq . "$conf_file"
  else
    cat "$conf_file"
  fi
  msg ""
}

# ---- 删除配置 ----
proxy_del() {
  _require_root
  local name="$1"
  if [[ -z "$name" ]]; then
    proxy_list
    read -p "$(L MSG_PROXY_0152)" name
  fi

  local conf_file="$P_CONF_DIR/$name.json"
  [[ ! -f "$conf_file" ]] && conf_file=$(find "$P_CONF_DIR" -name "*$name*.json" 2>/dev/null | head -1)

  if [[ ! -f "$conf_file" ]]; then
    msg_err "$(L MSG_PROXY_0150 "$name")"
    return 1
  fi

  confirm "$(L MSG_PROXY_0153 "$(basename "$conf_file")")" || return
  # 删除前留一份：若重建后内核校验失败，需要把子配置还原，
  # 否则会出现「子配置已删、主配置却回滚到含它的旧版」的不一致状态。
  # 备份名不以 .json 结尾，不会被重建时的 *.json 通配收进去。
  local conf_bak="$conf_file.fb-del-bak"
  cp -f "$conf_file" "$conf_bak" 2>/dev/null || conf_bak=""
  rm -f "$conf_file"
  if ! _proxy_rebuild_config; then
    [[ -n "$conf_bak" && -f "$conf_bak" ]] && mv -f "$conf_bak" "$conf_file"
    return 1
  fi
  [[ -n "$conf_bak" ]] && rm -f "$conf_bak"
  msg_ok "$(L MSG_PROXY_0154)"
  proxy_service "restart" 2>/dev/null
  _log_write "$(L MSG_PROXY_0155 "$(basename "$conf_file")")"
}

# ---- 服务管理 ----
proxy_service_menu() {
  msg "$(L MSG_PROXY_0156)"
  read -p "$(L MSG_PROXY_0157)" act
  case "$act" in 1) proxy_service "start" ;; 2) proxy_service "stop" ;; 3) proxy_service "restart" ;; esac
  pause
}

_proxy_service_snapshot_users() {
  [[ "${FUSION_PROXY_SKIP_SNAPSHOT:-0}" == "1" ]] && return 0
  [[ -f "$P_BASE_DIR/users.json" && -n "${FUSION_SRC:-}" && -f "$FUSION_SRC/lib/proxy_users.py" ]] || return 0
  local root
  root=$(cd "$P_BASE_DIR/../../.." 2>/dev/null && pwd) || root="/"
  ( export FUSION_PROXY_ROOT="$root"; command -v python3 >/dev/null 2>&1 && python3 -B "$FUSION_SRC/lib/proxy_users.py" snapshot >/dev/null 2>&1 ) || true
}

proxy_service() {
  local action="$1"
  if [[ "${_FB_PROXY_ISOLATED:-0}" == "1" ]]; then
    case "$action" in
      start|restart) msg_ok "$(L MSG_PROXY_0158)" ;;
      stop) msg_info "$(L MSG_PROXY_0160)" ;;
    esac
    return 0
  fi
  case "$action" in
    start)
      systemctl reset-failed fusionbox-proxy 2>/dev/null
      systemctl start fusionbox-proxy 2>/dev/null
      if systemctl is-active fusionbox-proxy &>/dev/null; then
        msg_ok "$(L MSG_PROXY_0158)"
        return 0
      else
        msg_err "$(L MSG_PROXY_0159)"
        return 1
      fi
      ;;
    stop)
      _proxy_service_snapshot_users
      systemctl stop fusionbox-proxy 2>/dev/null
      msg_info "$(L MSG_PROXY_0160)"
      ;;
    restart)
      _proxy_service_snapshot_users
      systemctl reset-failed fusionbox-proxy 2>/dev/null
      systemctl restart fusionbox-proxy 2>/dev/null
      sleep 1
      if systemctl is-active fusionbox-proxy &>/dev/null; then
        msg_ok "$(L MSG_PROXY_0161)"
        return 0
      else
        msg_err "$(L MSG_PROXY_0162)"
        return 1
      fi
      ;;
  esac
}

# ---- 状态 ----
proxy_status() {
  msg_title "$(L MSG_PROXY_0163)"

  local backend=""
  [[ -f "$P_BASE_DIR/current_backend" ]] && backend=$(cat "$P_BASE_DIR/current_backend")

  # 无自有后端且无 233boy 实例才是真正的"未安装"
  if [[ -z "$backend" ]] && ! _singbox_233_installed; then
    msg "$(L MSG_PROXY_0164 "${F_BOLD}" "${F_RESET}" "${F_RED}" "${F_RESET}")"
    msg ""
    return
  fi

  if [[ -n "$backend" ]]; then
    local ver=$($P_BIN_DIR/$backend version 2>/dev/null | head -1)
    msg "$(L MSG_PROXY_0165 "${F_BOLD}" "${F_RESET}" "$backend" "$ver")"

    if systemctl is-active fusionbox-proxy &>/dev/null; then
      msg "$(L MSG_PROXY_0166 "${F_BOLD}" "${F_RESET}" "${F_GREEN}" "${F_RESET}")"
      local pid=$(systemctl show fusionbox-proxy --property=MainPID --value 2>/dev/null)
      msg "  ${F_BOLD}PID:${F_RESET} $pid"
    else
      msg "$(L MSG_PROXY_0167 "${F_BOLD}" "${F_RESET}" "${F_YELLOW}" "${F_RESET}")"
    fi

    local count=$(find "$P_CONF_DIR" -name "*.json" 2>/dev/null | wc -l)
    msg "$(L MSG_PROXY_0168 "${F_BOLD}" "${F_RESET}" "$count")"
  fi

  # 233boy/sing-box 实例（独立于 FusionBox 自有后端）
  if _singbox_233_installed; then
    local sb_status
    if systemctl is-active sing-box &>/dev/null; then
      sb_status="$(L MSG_PROXY_0169 "${F_GREEN}" "${F_RESET}")"
    else
      sb_status="$(L MSG_PROXY_0170 "${F_YELLOW}" "${F_RESET}")"
    fi
    local sb_count
    sb_count=$(find "$SB_CORE_DIR/conf" -name "*.json" 2>/dev/null | wc -l)
    msg "$(L MSG_PROXY_0171 "${F_BOLD}" "${F_RESET}" "$sb_status" "$sb_count")"
  fi
  msg ""
}

# ---- 日志 ----
proxy_log() {
  local log_file="$P_LOG_DIR/access.log"
  if [[ -f "$log_file" ]]; then
    msg_info "$(L MSG_PROXY_0172)"
    tail -f "$log_file" 2>/dev/null
  else
    journalctl -u fusionbox-proxy --no-pager -n 50 2>/dev/null || msg_info "$(L MSG_PROXY_0173)"
  fi
}

# ---- BBR ----
proxy_bbr() {
  _require_root
  local cc=$(sysctl -n net.ipv4.tcp_congestion_control 2>/dev/null)
  if [[ "$cc" == "bbr" ]]; then
    msg_ok "$(L MSG_PROXY_0174)"
    return
  fi

  local kmaj=$(uname -r | cut -d. -f1)
  local kmin=$(uname -r | cut -d. -f2)
  if [[ $kmaj -lt 4 ]] || [[ $kmaj -eq 4 && $kmin -lt 9 ]]; then
    msg_err "$(L MSG_PROXY_0175 "$(uname -r)")"
    return 1
  fi

  # 幂等：已配置则原地更新，避免重复追加
  if grep -q '^net.ipv4.tcp_congestion_control' /etc/sysctl.conf 2>/dev/null; then
    sed -i 's/^net.ipv4.tcp_congestion_control.*/net.ipv4.tcp_congestion_control = bbr/' /etc/sysctl.conf
  else
    echo 'net.ipv4.tcp_congestion_control = bbr' >> /etc/sysctl.conf
  fi
  if grep -q '^net.core.default_qdisc' /etc/sysctl.conf 2>/dev/null; then
    sed -i 's/^net.core.default_qdisc.*/net.core.default_qdisc = fq/' /etc/sysctl.conf
  else
    echo 'net.core.default_qdisc = fq' >> /etc/sysctl.conf
  fi
  sysctl -p 2>/dev/null
  msg_ok "$(L MSG_PROXY_0174)"
  _log_write "$(L MSG_PROXY_0174)"
}

# ---- 分享链接 ----
# 从单个节点配置生成分享 URI（$2 可选传入公网 IP，避免批量导出时重复探测）
_proxy_share_uri() {
  local conf_file="$1" ip="${2:-}" port proto uuid pass net
  port=$(grep -o '"port": [0-9]*' "$conf_file" | head -1 | awk '{print $2}')
  proto=$(grep -o '"protocol": "[a-z0-9-]*' "$conf_file" | head -1 | cut -d'"' -f4)
  uuid=$(grep -o '"id": "[^"]*"' "$conf_file" | head -1 | cut -d'"' -f4)
  pass=$(grep -o '"password": "[^"]*"' "$conf_file" | head -1 | cut -d'"' -f4)
  net=$(grep -o '"network": "[a-z0-9]*"' "$conf_file" | head -1 | cut -d'"' -f4)
  [[ -n "$port" ]] || return 1
  if [[ -z "$ip" ]]; then
    ip="${F_IP:-$(curl -s4 --connect-timeout 5 ip.sb 2>/dev/null || echo "YOUR_IP")}"
  fi
  case "$proto" in
    vless) printf 'vless://%s@%s:%s?type=%s\n' "$uuid" "$ip" "$port" "${net:-tcp}" ;;
    vmess) printf 'vmess://%s\n' "$(printf '{"v":"2","add":"%s","port":"%s","id":"%s"}' "$ip" "$port" "$uuid" | base64 -w0 2>/dev/null)" ;;
    trojan) printf 'trojan://%s@%s:%s\n' "$pass" "$ip" "$port" ;;
    hysteria2) printf 'hysteria2://%s@%s:%s\n' "$pass" "$ip" "$port" ;;
    tuic) printf 'tuic://%s:%s@%s:%s\n' "$uuid" "$pass" "$ip" "$port" ;;
    shadowsocks) printf 'ss://%s@%s:%s\n' "$(printf 'aes-256-gcm:%s' "$pass" | base64 -w0 2>/dev/null)" "$ip" "$port" ;;
    *) return 1 ;;
  esac
}

proxy_url() {
  local name="" qr=0 ascii=0 png=""
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --qr) qr=1 ;;
      --ascii) ascii=1; qr=1 ;;
      --png)
        shift || true
        [[ -n "${1:-}" ]] || { msg_err "$(L MSG_PROXY_0211 "--png")"; return 2; }
        png="$1"; qr=1 ;;
      -h|--help|help)
        msg "$(L MSG_PROXY_0191 "${F_GREEN}" "${F_RESET}")"
        msg "$(L MSG_PROXY_0228)"
        return 0 ;;
      -*) msg_err "$(L MSG_PROXY_0211 "$1")"; return 2 ;;
      *)
        [[ -z "$name" ]] || { msg_err "$(L MSG_PROXY_0211 "$1")"; return 2; }
        name="$1" ;;
    esac
    shift
  done
  if [[ -z "$name" ]]; then
    proxy_list
    read -p "$(L MSG_PROXY_0149)" name
  fi

  local conf_file="$P_CONF_DIR/$name.json"
  [[ ! -f "$conf_file" ]] && conf_file=$(find "$P_CONF_DIR" -name "*$name*.json" 2>/dev/null | head -1)

  if [[ ! -f "$conf_file" ]]; then
    msg_err "$(L MSG_PROXY_0150 "$name")"
    return 1
  fi

  local uri
  msg_title "$(L MSG_PROXY_0176)"
  if uri=$(_proxy_share_uri "$conf_file"); then
    msg_tip "$uri"
    if [[ $qr -eq 1 ]]; then
      _require_python3 "$(L MSG_PROXY_0230)" || return 1
      local -a qargs=(--stdin)
      [[ $ascii -eq 1 ]] && qargs+=(--ascii)
      [[ -n "$png" ]] && qargs+=(--png "$png")
      printf '%s' "$uri" | python3 -B "$FUSION_SRC/lib/qr_code.py" "${qargs[@]}"
      local qrc=$?
      [[ $qrc -eq 0 ]] || return $qrc
      if [[ -n "$png" ]]; then msg_ok "$(L MSG_PROXY_0229 "$png")"; fi
    fi
  else
    local port=$(grep -o '"port": [0-9]*' "$conf_file" | head -1 | awk '{print $2}')
    local ip="${F_IP:-$(curl -s4 --connect-timeout 5 ip.sb 2>/dev/null || echo "YOUR_IP")}"
    msg_info "$(L MSG_PROXY_0177 "$ip" "$port")"
  fi
  msg ""
}

# ---- 代理多用户 / 流量统计 / 配额 ----
_proxy_user_root() {
  if [[ -n "${FUSION_PROXY_ROOT:-}" ]]; then
    printf '%s\n' "$FUSION_PROXY_ROOT"
    return 0
  fi
  (cd "$P_BASE_DIR/../../.." 2>/dev/null && pwd) || printf '\n'
}

_proxy_user_backup() {
  local dir
  dir=$(mktemp -d) || return 1
  mkdir -p "$dir/conf"
  cp -a "$P_CONF_DIR/." "$dir/conf/" 2>/dev/null || true
  if [[ -f "$P_BASE_DIR/users.json" ]]; then
    cp -a "$P_BASE_DIR/users.json" "$dir/users.json" 2>/dev/null || true
  fi
  printf '%s' "$dir"
}

_proxy_user_restore() {
  local dir="$1"
  if [[ -d "$dir/conf" && -d "$P_CONF_DIR" ]]; then
    cp -a "$dir/conf/." "$P_CONF_DIR/" 2>/dev/null || true
  fi
  if [[ -f "$dir/users.json" ]]; then
    cp -a "$dir/users.json" "$P_BASE_DIR/users.json" 2>/dev/null || true
  else
    rm -f "$P_BASE_DIR/users.json"
  fi
}

_proxy_user_mutate() {
  local backup rc
  python3 -B "$FUSION_SRC/lib/proxy_users.py" snapshot >/dev/null 2>&1 || true
  backup=$(_proxy_user_backup) || return 1
  python3 -B "$FUSION_SRC/lib/proxy_users.py" "$@"
  rc=$?
  if [[ $rc -ne 0 ]]; then
    _proxy_user_restore "$backup"; rm -rf "$backup"; return "$rc"
  fi
  if ! _proxy_rebuild_config; then
    _proxy_user_restore "$backup"; rm -rf "$backup"; return 1
  fi
  if ! FUSION_PROXY_SKIP_SNAPSHOT=1 proxy_service "restart" >/dev/null 2>&1; then
    _proxy_user_restore "$backup"
    FUSION_PROXY_SKIP_SNAPSHOT=1 proxy_service "restart" >/dev/null 2>&1 || true
    rm -rf "$backup"; return 1
  fi
  rm -rf "$backup"
  return 0
}

_proxy_user_restore_conf_only() {
  local backup="$1"
  if [[ -d "$backup/conf" && -d "$P_CONF_DIR" ]]; then
    cp -a "$backup/conf/." "$P_CONF_DIR/" 2>/dev/null || true
  fi
  if [[ -f "$P_BASE_DIR/users.json" ]]; then
    python3 -B "$FUSION_SRC/lib/proxy_users.py" reconcile >/dev/null 2>&1 || true
  elif [[ -f "$backup/users.json" ]]; then
    cp -a "$backup/users.json" "$P_BASE_DIR/users.json" 2>/dev/null || true
  fi
}

_proxy_user_enforce() {
  local backup rc
  backup=$(_proxy_user_backup) || return 1
  python3 -B "$FUSION_SRC/lib/proxy_users.py" enforce "$@"
  rc=$?
  if [[ $rc -eq 3 ]]; then
    if ! _proxy_rebuild_config; then
      _proxy_user_restore_conf_only "$backup"; rm -rf "$backup"; return 1
    fi
    if ! FUSION_PROXY_SKIP_SNAPSHOT=1 proxy_service "restart" >/dev/null 2>&1; then
      _proxy_user_restore_conf_only "$backup"
      FUSION_PROXY_SKIP_SNAPSHOT=1 proxy_service "restart" >/dev/null 2>&1 || true
      rm -rf "$backup"; return 1
    fi
    rm -rf "$backup"
    return 0
  fi
  if [[ $rc -ne 0 ]]; then
    _proxy_user_restore_conf_only "$backup"
  fi
  rm -rf "$backup"
  return "$rc"
}

proxy_user() {
  _require_root || return $?
  if [[ $# -eq 0 ]]; then set -- list; fi
  case "$1" in
    help|-h|--help)
      msg "$(L MSG_PROXY_0222)"
      msg "$(L MSG_PROXY_0223)"
      msg "$(L MSG_PROXY_0224)"
      msg "$(L MSG_PROXY_0225)"
      msg "$(L MSG_PROXY_0226)"
      return 0 ;;
  esac
  _require_python3 "$(L MSG_PROXY_0227)" || return 1
  local root
  root=$(_proxy_user_root)
  [[ -n "$root" ]] || root="/"
  export FUSION_PROXY_ROOT="$root"
  case "$1" in
    add|del|disable|enable) _proxy_user_mutate "$@" ;;
    enforce) _proxy_user_enforce "${@:2}" ;;
    *) python3 -B "$FUSION_SRC/lib/proxy_users.py" "$@" ;;
  esac
}

# 本地订阅 HTTP 服务管理（委托 Python sub_server.py；systemd 单元 fusionbox-sub.service）
proxy_sub_server() {
  _require_root || return $?
  if [[ $# -eq 0 ]]; then set -- status; fi
  case "$1" in
    help|-h|--help)
      msg "$(L MSG_PROXY_0215)"
      msg "$(L MSG_PROXY_0217)"
      msg "$(L MSG_PROXY_0218)"
      msg "$(L MSG_PROXY_0219)"
      return 0 ;;
  esac
  _require_python3 "$(L MSG_PROXY_0216)" || return 1
  python3 -B "$FUSION_SRC/lib/sub_server.py" "$@"
}

# 订阅导出：默认 base64 订阅文本（每行一个分享链接）；--links 输出明文。
# -o FILE 写入 0600 文件；不指定时输出到 stdout（便于重定向/管道）。
proxy_sub() {
  if [[ "${1:-}" == "server" ]]; then
    shift
    proxy_sub_server "$@"
    return $?
  fi
  local mode="b64" out="" qr=0 ascii=0 png=""
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --links|--raw|--plain) mode="links" ;;
      --qr) qr=1 ;;
      --ascii) ascii=1; qr=1 ;;
      --png)
        shift || true
        [[ -n "${1:-}" ]] || { msg_err "$(L MSG_PROXY_0211 "--png")"; msg "$(L MSG_PROXY_0210)"; return 2; }
        png="$1"; qr=1 ;;
      -o|--output)
        shift || true
        [[ -n "${1:-}" ]] || { msg_err "$(L MSG_PROXY_0211 "--output")"; msg "$(L MSG_PROXY_0210)"; return 2; }
        out="$1" ;;
      -h|--help|help) msg "$(L MSG_PROXY_0210)"; return 0 ;;
      *) msg_err "$(L MSG_PROXY_0211 "$1")"; msg "$(L MSG_PROXY_0210)"; return 2 ;;
    esac
    shift
  done
  if [[ $qr -eq 1 && -n "$out" ]]; then
    msg_err "$(L MSG_PROXY_0231)"; msg "$(L MSG_PROXY_0210)"; return 2
  fi
  [[ -d "$P_CONF_DIR" ]] || { msg_err "$(L MSG_PROXY_0212)"; return 1; }
  local ip="${F_IP:-$(curl -s4 --connect-timeout 5 ip.sb 2>/dev/null || echo "YOUR_IP")}"
  local f links="" count=0 uri
  for f in "$P_CONF_DIR"/*.json; do
    [[ -f "$f" ]] || continue
    [[ "$(basename "$f")" == "config.json" ]] && continue
    if uri=$(_proxy_share_uri "$f" "$ip"); then
      links="${links}${uri}"$'\n'
      count=$((count + 1))
    fi
  done
  if [[ $count -eq 0 ]]; then
    msg_err "$(L MSG_PROXY_0212)"
    return 1
  fi
  local payload="$links"
  if [[ "$mode" != "links" ]]; then
    if printf x | base64 -w0 >/dev/null 2>&1; then
      payload="$(printf '%s' "$links" | base64 -w0)"
    else
      payload="$(printf '%s' "$links" | base64 | tr -d '\n')"
    fi
  fi
  if [[ $qr -eq 1 ]]; then
    _require_python3 "$(L MSG_PROXY_0230)" || return 1
    local -a qargs=(--stdin)
    [[ $ascii -eq 1 ]] && qargs+=(--ascii)
    [[ -n "$png" ]] && qargs+=(--png "$png")
    printf '%s' "$payload" | python3 -B "$FUSION_SRC/lib/qr_code.py" "${qargs[@]}"
    local qrc=$?
    [[ $qrc -eq 0 ]] || return $qrc
    if [[ -n "$png" ]]; then msg_ok "$(L MSG_PROXY_0229 "$png")"; fi
  elif [[ -n "$out" ]]; then
    ( umask 077; printf '%s\n' "$payload" > "$out" ) || { msg_err "$(L MSG_PROXY_0213 "$out")"; return 1; }
    msg_ok "$(L MSG_PROXY_0214 "$count" "$out")"
  elif [[ "$mode" == "links" ]]; then
    printf '%s' "$links"
  else
    printf '%s\n' "$payload"
  fi
}

# ---- 帮助 ----
proxy_help() {
  msg_title "$(L MSG_PROXY_0178)"
  msg ""
  msg "$(L MSG_PROXY_0179 "${F_GREEN}" "${F_RESET}")"
  msg "$(L MSG_PROXY_0180 "${F_GREEN}" "${F_RESET}")"
  msg "$(L MSG_PROXY_0181 "${F_GREEN}" "${F_RESET}")"
  msg "$(L MSG_PROXY_0182 "${F_GREEN}" "${F_RESET}")"
  msg "$(L MSG_PROXY_0183 "${F_GREEN}" "${F_RESET}")"
  msg "$(L MSG_PROXY_0184 "${F_GREEN}" "${F_RESET}")"
  msg "$(L MSG_PROXY_0185 "${F_GREEN}" "${F_RESET}")"
  msg "$(L MSG_PROXY_0186 "${F_GREEN}" "${F_RESET}")"
  msg "$(L MSG_PROXY_0187 "${F_GREEN}" "${F_RESET}")"
  msg "$(L MSG_PROXY_0188 "${F_GREEN}" "${F_RESET}")"
  msg "$(L MSG_PROXY_0189 "${F_GREEN}" "${F_RESET}")"
  msg "$(L MSG_PROXY_0190 "${F_GREEN}" "${F_RESET}")"
  msg "$(L MSG_PROXY_0191 "${F_GREEN}" "${F_RESET}")"
  msg "$(L MSG_PROXY_0210)"
  msg "$(L MSG_PROXY_0220)"
  msg "$(L MSG_PROXY_0221)"
  msg "$(L MSG_PROXY_0228)"
  msg ""
  msg "$(L MSG_PROXY_0192 "${F_BOLD}" "${F_RESET}")"
  msg "$(L MSG_PROXY_0193 "${F_BOLD}" "${F_RESET}")"
  msg "$(L MSG_PROXY_0194 "${F_BOLD}" "${F_RESET}")"
  msg ""
}

# ---- 交互菜单 ----
proxy_menu() {
  while true; do
    clear
    _print_banner
    msg_title "$(L MSG_PROXY_0195)"
    msg ""
    proxy_status
    msg "$(L MSG_PROXY_0196 "${F_GREEN}" "${F_RESET}")"
    msg "$(L MSG_PROXY_0197 "${F_GREEN}" "${F_RESET}")"
    msg "$(L MSG_PROXY_0198 "${F_GREEN}" "${F_RESET}")"
    msg "$(L MSG_PROXY_0199 "${F_GREEN}" "${F_RESET}")"
    msg "$(L MSG_PROXY_0200 "${F_GREEN}" "${F_RESET}")"
    msg "$(L MSG_PROXY_0201 "${F_GREEN}" "${F_RESET}")"
    msg "$(L MSG_PROXY_0202 "${F_GREEN}" "${F_RESET}")"
    msg "$(L MSG_PROXY_0203 "${F_GREEN}" "${F_RESET}")"
    msg "$(L MSG_PROXY_0204 "${F_GREEN}" "${F_RESET}")"
    msg "$(L MSG_PROXY_0205 "${F_GREEN}" "${F_RESET}")"
    msg ""
    read -p "$(L MSG_PROXY_0206)" choice || { msg ""; break; }   # stdin 关闭时退出，防死循环
    case "$choice" in
      1) proxy_install ;;
      2) proxy_add ;;
      3) proxy_list; pause ;;
      4) proxy_info; pause ;;
      5) proxy_del ;;
      6) proxy_service_menu ;;
      7) proxy_bbr; pause ;;
      8) proxy_url; pause ;;
      9) proxy_sb; pause ;;
      0) break ;;
    esac
  done
}
