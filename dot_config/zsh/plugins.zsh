# zinit owns plugin loading and Turbo scheduling. Deployment prepares pinned
# repositories ahead of time; opening a terminal never waits for a download.

zstyle ':fzf-tab:*' fzf-flags --height=60% --layout=reverse --border --info=inline-right
zstyle ':fzf-tab:*' switch-group '<' '>'
zstyle ':fzf-tab:complete:cd:*' fzf-preview 'eza --all --icons=always --group-directories-first $realpath'
zstyle ':fzf-tab:complete:__zoxide_z:*' fzf-preview 'eza --all --icons=always --group-directories-first $realpath'
zstyle ':fzf-tab:complete:(rm|trash):*' fzf-preview 'ls -lh $word 2>/dev/null'
zstyle ':fzf-tab:complete:(vim|nvim|vi):*' fzf-preview 'bat --color=always --style=numbers --line-range=:500 $word 2>/dev/null || command cat -- $word 2>/dev/null'
zstyle ':fzf-tab:complete:tldr:*' fzf-preview 'tldr $word --color=always 2>/dev/null'
zstyle ':fzf-tab:complete:tldr:*' fzf-flags --height=60% --layout=reverse --border --info=inline-right --preview-window=right,70%
ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE='fg=8'
HISTORY_SUBSTRING_SEARCH_ENSURE_UNIQUE=1
YSU_MESSAGE_POSITION=after
YSU_MODE=BESTMATCH

_dotfiles_history_bindings() {
  [[ -z "$terminfo[kcuu1]" ]] || bindkey "$terminfo[kcuu1]" history-substring-search-up
  [[ -z "$terminfo[kcud1]" ]] || bindkey "$terminfo[kcud1]" history-substring-search-down
  bindkey '^[OA' history-substring-search-up
  bindkey '^[OB' history-substring-search-down
  bindkey -M vicmd k history-substring-search-up
  bindkey -M vicmd j history-substring-search-down
}

if (( ${+functions[zinit]} )); then
  local name repo revision entry
  local -a plugin_ices
  while read -r name repo revision entry; do
    [[ -n "$name" && "$name" != \#* && "$name" != zinit ]] || continue
    [[ -r "${ZINIT[PLUGINS_DIR]}/${repo//\//---}/$entry" ]] || continue
    plugin_ices=(lucid ver"$revision" pick"$entry")
    case "$name" in
      # Tab completion must work as soon as the first prompt is ready.
      fzf-tab|fzf-tab-source) ;;
      autosuggestions) plugin_ices+=(wait'0a') ;;
      history) plugin_ices+=(wait'0a' atload'_dotfiles_history_bindings') ;;
      # Highlight after widgets and bindings have been installed.
      highlight) plugin_ices+=(wait'0b') ;;
      forgit|fzf-git|you-should-use) plugin_ices+=(wait'1') ;;
    esac
    zinit ice "${plugin_ices[@]}"
    zinit light "$repo"
  done < "$HOME/.config/zsh/plugins.lock"
fi
if (( ${+commands[zoxide]} )); then
  local cache_dir="${XDG_CACHE_HOME:-$HOME/.cache}/zsh"
  local cache="$cache_dir/zoxide.zsh" binary="${commands[zoxide]}" temporary
  mkdir -p "$cache_dir"
  # Cache the executable path too: mise versions may have older timestamps.
  if [[ ! -s "$cache" || ! -r "$cache.path" || "$(<"$cache.path")" != "$binary" || "$binary" -nt "$cache" ]]; then
    temporary=$(mktemp "$cache_dir/.zoxide.XXXXXX")
    if zoxide init zsh > "$temporary" && [[ -s "$temporary" ]]; then
      mv -- "$temporary" "$cache"
      print -r -- "$binary" > "$cache.path"
    else
      rm -f -- "$temporary"
    fi
  fi
  [[ ! -s "$cache" ]] || source "$cache"
fi
