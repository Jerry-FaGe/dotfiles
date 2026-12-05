# Initialize before compinit so zinit's completions join the same completion pass.
typeset -gA ZINIT
ZINIT[HOME_DIR]="${XDG_DATA_HOME:-$HOME/.local/share}/zinit"
ZINIT_HOME="${ZINIT[HOME_DIR]}/zinit.git"
if [[ -r "$ZINIT_HOME/zinit.zsh" ]]; then
  source "$ZINIT_HOME/zinit.zsh"

  # Register extra completion definitions before the single compinit pass.
  # The plugin appends to fpath, preserving system and generated completions.
  () {
    local name repo revision entry
    while read -r name repo revision entry; do
      [[ "$name" == completions ]] || continue
      [[ -r "${ZINIT[PLUGINS_DIR]}/${repo//\//---}/$entry" ]] || continue
      zinit ice lucid nocompletions ver"$revision" pick"$entry"
      zinit light "$repo"
    done < "$HOME/.config/zsh/plugins.lock"
  }
fi
