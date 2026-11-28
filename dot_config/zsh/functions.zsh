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

# 按仓库锁定版本安装/修复插件；更新版本需先修改 tools/zsh-plugins.lock。
zsh-plugins-update() {
  dotfiles plugins
}
