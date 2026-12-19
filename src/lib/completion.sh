# FusionBox bash completion
#
# 安装/启用（二选一）：
#   eval "$(fusionbox completion bash)"                 # 写进 ~/.bashrc
#   fusionbox completion bash > /etc/bash_completion.d/fusionbox
#
# 说明：
# - 这里只依赖 bash 内建与 awk，不需要加载 FusionBox 的其他脚本。
# - 模块子命令列表从已安装的 src/modules/<模块>.sh 的 *_main() 分发块即时解析，
#   不维护静态表，也不需要在加子命令时同步改这里。

_fusionbox_top_commands="proxy system network web panels market warp workspace cluster status version update help uninstall privacy lang log rescue k menu doctor search completion"
_fusionbox_module_names="proxy system network web panels market warp workspace cluster"

# 解析 FusionBox 安装根目录（/etc/fusionbox 或自定义安装位）
_fusionbox_base_dir() {
  local bin dir
  bin="$(command -v fusionbox 2>/dev/null || true)"
  if [[ -n "$bin" ]]; then
    bin="$(readlink -f -- "$bin" 2>/dev/null || printf '%s' "$bin")"
    dir="$(dirname -- "$bin")"
    if [[ -d "$dir/src/modules" ]]; then
      printf '%s' "$dir"
      return 0
    fi
  fi
  if [[ -d /etc/fusionbox/src/modules ]]; then
    printf '%s' "/etc/fusionbox"
    return 0
  fi
  return 1
}

# 取某模块 *_main() 里 case 分支的子命令与别名（按 2/4 空格缩进识别，避开嵌套 case）
_fusionbox_subcommands() {
  local mod="$1" base file
  base="$(_fusionbox_base_dir)" || return 0
  file="$base/src/modules/$mod.sh"
  [[ -r "$file" ]] || return 0
  awk -v fn="${mod}_main" '
    $0 ~ "^" fn "\\(\\)" { inmain = 1; next }
    inmain && /^  case / { incase = 1; next }
    incase && /^  esac/ { exit }
    incase && /^    [a-z0-9_|-]+\)/ {
      line = $0
      sub(/^    /, "", line)
      sub(/\).*/, "", line)
      n = split(line, a, "|")
      for (i = 1; i <= n; i++) print a[i]
    }
  ' "$file" | tr '\n' ' '
}

_fusionbox_completion() {
  local cur="${COMP_WORDS[COMP_CWORD]:-}"
  local prev=""
  (( COMP_CWORD > 0 )) && prev="${COMP_WORDS[COMP_CWORD-1]}"

  if (( COMP_CWORD == 0 )); then
    COMPREPLY=( $(compgen -W "$_fusionbox_top_commands" -- "$cur") )
    return 0
  fi

  if (( COMP_CWORD == 1 )); then
    COMPREPLY=( $(compgen -W "$_fusionbox_top_commands" -- "$cur") )
    return 0
  fi

  # help <模块>  /  fusionbox <模块> help
  if [[ "$prev" == "help" || "$prev" == "h" ]]; then
    COMPREPLY=( $(compgen -W "$_fusionbox_module_names" -- "$cur") )
    return 0
  fi

  # doctor 选项
  if [[ "$prev" == "doctor" || "$prev" == "doc" || "$prev" == "dr" ]]; then
    COMPREPLY=( $(compgen -W "--json --help" -- "$cur") )
    return 0
  fi

  # <模块> <子命令>：仅在第 2 个参数位置补全
  if (( COMP_CWORD == 2 )); then
    local mod=""
    case "$prev" in
      proxy|p) mod=proxy ;;
      system|sys|s) mod=system ;;
      network|net|n) mod=network ;;
      web|w|lnmp) mod=web ;;
      panels|panel|tools|t) mod=panels ;;
      market|m|apps) mod=market ;;
      warp) mod=warp ;;
      workspace|ws) mod=workspace ;;
      cluster|cl) mod=cluster ;;
    esac
    [[ -n "$mod" ]] || return 0
    local subs
    subs="$(_fusionbox_subcommands "$mod")"
    COMPREPLY=( $(compgen -W "$subs" -- "$cur") )
    return 0
  fi

  return 0
}

complete -F _fusionbox_completion fusionbox 2>/dev/null
complete -F _fusionbox_completion fb 2>/dev/null
