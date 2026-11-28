# Initialize before compinit so zinit's completions join the same completion pass.
typeset -gA ZINIT
ZINIT[HOME_DIR]="${XDG_DATA_HOME:-$HOME/.local/share}/zinit"
ZINIT_HOME="${ZINIT[HOME_DIR]}/zinit.git"
if [[ -r "$ZINIT_HOME/zinit.zsh" ]]; then
  source "$ZINIT_HOME/zinit.zsh"
fi
