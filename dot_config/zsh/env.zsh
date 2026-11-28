# User tools are available before shell integrations and aliases are evaluated.
typeset -U path PATH
pathprepend() {
  local dir
  for dir in "$@"; do [[ ! -d "$dir" ]] || path=("$dir" $path); done
}
pathappend() {
  local dir
  for dir in "$@"; do [[ ! -d "$dir" ]] || path+=("$dir"); done
}
pathprepend "$HOME/bin" "$HOME/.bin" "$HOME/.local/bin" "${XDG_DATA_HOME:-$HOME/.local/share}/mise/shims"
pathappend "$HOME/.cargo/bin"
fpath=("${XDG_DATA_HOME:-$HOME/.local/share}/zsh/site-functions" $fpath)
# mise only selects already installed tools here; installation is an explicit command.
export MISE_AUTO_INSTALL=0
if (( ${+commands[mise]} )); then
  eval "$(mise activate zsh)"
fi
if (( ${+commands[nvim]} )); then
  export EDITOR=nvim
elif (( ${+commands[vim]} )); then
  export EDITOR=vim
else
  export EDITOR=vi
fi
export VISUAL="$EDITOR" SUDO_EDITOR="$EDITOR" FCEDIT="$EDITOR"
# gh uses its own credential store; do not export its token into every child process.
