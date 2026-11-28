#######################################################
# 自定义函数
#######################################################

# 退出 Yazi 时同步 shell 当前目录。
if command -v yazi >/dev/null 2>&1; then
  y() {
    local tmp cwd
    tmp="$(mktemp -t yazi-cwd.XXXXXX)" || return
    yazi "$@" --cwd-file="$tmp"
    if cwd="$(<"$tmp")" && [[ -n "$cwd" && "$cwd" != "$PWD" ]]; then
      builtin cd -- "$cwd"
    fi
    rm -f -- "$tmp"
  }
fi

# 显式升级插件并记录新提交；普通启动和 dotfiles plugins 仍使用锁定版本。
zsh-plugins-update() {
  dotfiles plugins --update "$@"
}
