#!/bin/bash
# v1.43.2 真机验收：本轮加固里"静态检查证明不了"的四件事。不进 CI。
#   1) Uptime Kuma 的端口是否真的只落回环，且非回环地址确实连不上
#   2) 生成的 nginx 配置在真 nginx 上能否通过 nginx -t 并带上安全头（可选，默认跳过）
#   3) 苹果 CMS 主编排是否真的优先于回落编排（用假 docker 跑交付代码，不碰真容器）
#   4) 完整闸门套件在本机的结果
# 用法: bash tests/acceptance/hardening_v1432.sh [仓库根目录]
#       WITH_NGINX=1 追加第 2 项（会在 /etc/nginx 下建一个测试站点并 reload，结束自动清理）
set -u
ROOT="${1:-$(cd "$(dirname "$0")/../.." && pwd)}"
cd "$ROOT" || exit 1

PASS=0; FAIL=0; SKIP=0
ok()   { printf '  PASS  %s\n' "$1"; PASS=$((PASS + 1)); }
bad()  { printf '  FAIL  %s\n' "$1"; FAIL=$((FAIL + 1)); }
skip() { printf '  SKIP  %s（%s）\n' "$1" "$2"; SKIP=$((SKIP + 1)); }
check(){ if [[ "$2" == "0" ]]; then ok "$1"; else bad "$1"; fi; }
step() { printf '\n== %s ==\n' "$1"; }

DIR=/tmp/fb-hardening-$$
cleanup() {
  cd / || true
  if command -v docker >/dev/null 2>&1 && [[ -d "$DIR/kuma" ]]; then
    docker compose -f "$DIR/kuma/docker-compose.yml" down -v --remove-orphans >/dev/null 2>&1
  fi
  if [[ -n "${SITE_FILE:-}" && -f "$SITE_FILE" ]]; then
    rm -f "$SITE_FILE" "/etc/nginx/sites-enabled/$SITE_NAME"
    nginx -t >/dev/null 2>&1 && { nginx -s reload 2>/dev/null || systemctl reload nginx 2>/dev/null; }
  fi
  rm -rf "$DIR"
}
trap cleanup EXIT INT TERM

step "0. 前置"
[[ $EUID -eq 0 ]] || { echo "需要 root"; exit 1; }
mkdir -p "$DIR"
command -v docker >/dev/null 2>&1 || { echo "缺 docker，第 1 项无法做"; }
VER_SRC=$(cat version.txt)
printf '  源码树版本 %s / 已安装版本 %s\n' "$VER_SRC" "$(command -v fusionbox >/dev/null 2>&1 && fusionbox version 2>/dev/null | tr -d '\r' || echo '未安装')"

step "1. Uptime Kuma 只绑回环（真实 docker）"
if ! command -v docker >/dev/null 2>&1; then
  skip "本项" "无 docker"
else
  mkdir -p "$DIR/kuma"
  # 走交付代码本身：抽出 _deploy_uptime_kuma，只把目标目录与 pause 替掉，docker 是真的
  awk '/^_deploy_uptime_kuma\(\)/,/^}/' src/modules/web.sh \
    | sed "s#/opt/docker/uptime-kuma#$DIR/kuma#; s#^  pause\$##" > "$DIR/kuma_fn.sh"
  cat > "$DIR/kuma_drv.sh" <<DRV
L() { printf '%s' "\$1"; }
_require_root() { :; }
msg() { :; }; msg_ok() { printf '%s\n' "\$2" >/dev/null; }; msg_err() { printf 'ERR %s\n' "\$*" >&2; }
msg_info() { :; }; msg_warn() { :; }; _log_write() { :; }; pause() { :; }
hostname() { echo 127.0.0.1; }
. "$DIR/kuma_fn.sh"
_deploy_uptime_kuma
DRV
  bash "$DIR/kuma_drv.sh" >"$DIR/kuma.out" 2>&1
  grep -q '127.0.0.1:3001:3001' "$DIR/kuma/docker-compose.yml" 2>/dev/null
  check "生成的 compose 使用 127.0.0.1:3001:3001" "$?"
  docker compose -f "$DIR/kuma/docker-compose.yml" up -d >/dev/null 2>&1
  if [[ $? -ne 0 ]]; then
    skip "运行期断言" "容器未能启动（可能无法拉镜像）"
  else
    sleep 12
    ss -ltn 2>/dev/null | grep -Eq '(^| )127\.0\.0\.1:3001($| )'
    check "监听地址为 127.0.0.1:3001" "$?"
    curl -fsS -m 8 -o /dev/null http://127.0.0.1:3001/; check "回环可访问 Web UI" "$?"
    HOSTIP=$(hostname -I 2>/dev/null | awk '{print $1}')
    if [[ -n "$HOSTIP" && "$HOSTIP" != "127.0.0.1" ]]; then
      if curl -fsS -m 5 -o /dev/null "http://$HOSTIP:3001/" 2>/dev/null; then
        bad "非回环地址 $HOSTIP:3001 仍可访问（应不可达）"
      else
        ok "非回环地址 $HOSTIP:3001 不可达"
      fi
    else
      skip "非回环不可达断言" "找不到宿主非回环 IPv4"
    fi
  fi
fi

step "2. 生成的 nginx 配置（默认跳过，WITH_NGINX=1 开启）"
if [[ "${WITH_NGINX:-0}" != "1" ]] || ! command -v nginx >/dev/null 2>&1; then
  skip "本项" "未开 WITH_NGINX 或无 nginx"
else
  SITE_NAME="fb-hardening-$$.test.local"
  SITE_FILE=/etc/nginx/sites-available/$SITE_NAME
  # 直接走交付代码里的 web_create_site，只把交互替成定值
  sed -n '/^web_create_site()/,/^}/p' src/modules/web.sh \
    | sed "s#\$(read_input \"\$(L MSG_WEB_081[0-9][0-9])\")#$SITE_NAME#g" > "$DIR/site_fn.sh"
  cat > "$DIR/site_drv.sh" <<DRV2
L() { local k="\$1"; shift; printf '%s' "\$*"; }
_require_root() { :; }
read_input() { printf '%s' "\${2:-}"; }
msg() { :; }; msg_ok() { :; }; msg_err() { printf 'ERR %s\n' "\$*" >&2; } msg_info() { :; }; msg_warn() { :; }
_log_write() { :; }; pause() { :; }
WEB_ROOT="$DIR/www"
. "$DIR/site_fn.sh"
DRV2
  mkdir -p "$DIR/www"
  bash "$DIR/site_drv.sh" >>"$DIR/site.out" 2>&1
  if [[ -f "$SITE_FILE" ]]; then
    n=$(grep -c 'add_header X-Content-Type-Options\|add_header X-Frame-Options\|add_header Referrer-Policy' "$SITE_FILE")
    [[ "$n" -ge 3 ]]; check "站点配置含 3 类安全响应头（实得 $n）" "$?"
    nginx -t >/dev/null 2>&1; check "nginx -t 在接受该配置后仍通过" "$?"
  else
    skip "站点生成" "未能通过本路径落盘（可能交互替身不完整，见 $DIR/site.out）"
  fi
fi

step "3. 苹果 CMS 主编排优先（假 docker，不碰真容器）"
mkdir -p "$DIR/bin" "$DIR/ac"
cat > "$DIR/bin/docker" <<'SH'
#!/bin/sh
printf '%s\n' "$*" >> "$AC_LOG"
if [ "$1" = "compose" ] && [ "$2" = "up" ]; then
  n=$(cat "$AC_CNT" 2>/dev/null || echo 0); n=$((n+1)); echo $n > "$AC_CNT"
  [ "$n" = 1 ] && [ -n "$AC_FIRST_FAILS" ] && exit 1
fi
exit 0
SH
chmod +x "$DIR/bin/docker"
awk '/^_deploy_apple_cms\(\)/,/^}/' src/modules/web.sh | sed "s#/opt/docker/apple_cms#$DIR/ac#" > "$DIR/ac_fn.sh"
cat > "$DIR/ac_drv.sh" <<DRV3
L() { printf '%s' "\$1"; }
_require_root() { :; }
read_input() { printf '%s' "\${2:-pass}"; }
msg() { :; }; msg_ok() { :; }; msg_err() { :; }; msg_info() { :; }; msg_warn() { :; }
_log_write() { :; }; pause() { :; }
. "$DIR/ac_fn.sh"
_deploy_apple_cms
DRV3
PATH="$DIR/bin:$PATH" AC_LOG="$DIR/ac.log" AC_CNT="$DIR/ac.cnt" AC_FIRST_FAILS=1 bash "$DIR/ac_drv.sh" >/dev/null 2>&1
APP_IMG=$(grep 'image:' "$DIR/ac/docker-compose.yml" 2>/dev/null | sed -n 2p | sed 's/.*image: //')
[ "$APP_IMG" = "php:8.1-apache" ]; check "首次 up 失败时回落生效（站点=$APP_IMG）" "$?"
[ "$(tr '\n' ';' < "$DIR/ac.log")" = "compose up -d;compose down;compose up -d;" ]
check "失败路径调用序列为 up → down → up" "$?"
rm -rf "$DIR/ac" "$DIR/ac.log" "$DIR/ac.cnt"; mkdir -p "$DIR/ac"
PATH="$DIR/bin:$PATH" AC_LOG="$DIR/ac.log" AC_CNT="$DIR/ac.cnt" bash "$DIR/ac_drv.sh" >/dev/null 2>&1
APP_IMG=$(grep 'image:' "$DIR/ac/docker-compose.yml" 2>/dev/null | sed -n 2p | sed 's/.*image: //')
[ "$APP_IMG" = "maccms:latest" ]; check "首次 up 成功时用专用镜像 maccms（此前从未发生）" "$?"

step "4. 完整闸门套件"
if [[ -f tests/run_checks.sh ]]; then
  out=$(bash tests/run_checks.sh 2>&1 | tail -3)
  printf '%s\n' "$out" | sed 's/^/  /'
  if printf '%s\n' "$out" | grep -qiE 'FAIL|不通过|✗'; then
    bad "闸门套件存在失败项"
  else
    ok "闸门套件无失败"
  fi
else
  skip "闸门套件" "本机无 tests/（测试资产不入库）"
fi

printf '\n== 汇总 ==\n  PASS %d / FAIL %d / SKIP %d\n' "$PASS" "$FAIL" "$SKIP"
[[ $FAIL -eq 0 ]]
