# zinit owns plugin loading and Turbo scheduling. Deployment prepares pinned
# repositories ahead of time; opening a terminal never waits for a download.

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

_dotfiles_fzf_tab_apply() {
  _fzf-tab-apply "$@"
  # fzf-tab forces a separator inside paired quotes. Let Zsh handle quoted
  # suffixes so completing "file" never changes the filename to "file ".
  [[ -z $compstate[quote] ]] || compstate[insert]=${compstate[insert]% }
  return 0
}

if (( ${+functions[zinit]} )); then
  local name repo revision entry highlight_cache highlight_theme
  local -a plugin_ices
  while read -r name repo revision entry; do
    [[ -n "$name" && "$name" != \#* && "$name" != (zinit|completions) ]] || continue
    [[ -r "${ZINIT[PLUGINS_DIR]}/${repo//\//---}/$entry" ]] || continue
    plugin_ices=(lucid ver"$revision" pick"$entry")
    case "$name" in
      # Completion and paired editing must work at the first prompt.
      # Autopair binds Vi insert widgets after compinit, before highlighting.
      fzf-tab|fzf-tab-source|autopair) ;;
      history) plugin_ices+=(wait'0a' atload'_dotfiles_history_bindings') ;;
      fzf-git) plugin_ices+=(wait'0a') ;;
      # Highlight after widgets and bindings have been installed.
      highlight)
        # FSH otherwise downloads its secondary theme on a cold cache.
        # Match its cache fallback and use the theme from the pinned checkout.
        highlight_cache=${FAST_WORK_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/fast-syntax-highlighting}
        highlight_cache=${~highlight_cache}
        [[ -w "$highlight_cache" ]] || highlight_cache="${XDG_CACHE_HOME:-$HOME/.cache}/fsh"
        highlight_theme="${ZINIT[PLUGINS_DIR]}/${repo//\//---}/share/free_theme.zsh"
        if [[ ! -e "$highlight_cache/secondary_theme.zsh" && -r "$highlight_theme" ]]; then
          mkdir -p -- "$highlight_cache"
          command cp -n -- "$highlight_theme" "$highlight_cache/secondary_theme.zsh"
        fi
        plugin_ices+=(wait'0b')
        ;;
      # Turbo runs after the first precmd; bind suggestions without another Enter.
      autosuggestions) plugin_ices+=(wait'0c' atload'_zsh_autosuggest_start') ;;
      forgit|you-should-use) plugin_ices+=(wait'1') ;;
    esac
    zinit ice "${plugin_ices[@]}"
    zinit light "$repo"
  done < "$HOME/.config/zsh/plugins.lock"
  if (( ${+functions[autopair-init]} && ${+functions[_fzf-tab-apply]} )); then
    zle -C _fzf-tab-apply complete-word _dotfiles_fzf_tab_apply
  fi
fi

() {
  local context
  local -a contexts defaults=(--height=60% --layout=reverse --border --info=inline-right)
  local -aU flags
  # zstyle selects one matching definition; it does not inherit global flags.
  # Merge defaults into the source plugin's command-specific preview settings.
  zstyle -g contexts
  for context in "${contexts[@]}"; do
    [[ "$context" == :fzf-tab:* ]] || continue
    zstyle -g flags "$context" fzf-flags || continue
    flags=("${defaults[@]}" "${flags[@]}")
    zstyle "$context" fzf-flags "${flags[@]}"
  done

  zstyle ':fzf-tab:*' fzf-flags "${defaults[@]}"
  zstyle ':fzf-tab:*' switch-group '<' '>'
  zstyle ':fzf-tab:complete:cd:*' fzf-preview 'eza --all --icons=always --group-directories-first $realpath'
  zstyle ':fzf-tab:complete:__zoxide_z:*' fzf-preview 'eza --all --icons=always --group-directories-first $realpath'
  zstyle ':fzf-tab:complete:(rm|trash):*' fzf-preview 'ls -lh $word 2>/dev/null'
  zstyle ':fzf-tab:complete:(vim|nvim|vi):*' fzf-preview 'bat --color=always --style=numbers --line-range=:500 $word 2>/dev/null || command cat -- $word 2>/dev/null'
  zstyle ':fzf-tab:complete:tldr:*' fzf-preview 'tldr $word --color=always 2>/dev/null'
  zstyle ':fzf-tab:complete:tldr:*' fzf-flags "${defaults[@]}" --preview-window=right,70%
}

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
