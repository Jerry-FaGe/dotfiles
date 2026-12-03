#!/usr/bin/env bash
# Sourced by the dotfiles CLI after it selects a checkout and validates arguments.
system_packages() {
  STAGE='system prerequisites'
  local pkg state missing=()
  if [[ $USER_ONLY == 0 ]]; then
    while IFS= read -r pkg; do
      state=$(dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null || true)
      [[ $state == 'install ok installed' ]] || missing+=("$pkg")
    done < "$ROOT/tools/profiles/$PROFILE/packages.txt"
    if [[ $(uname -r) == *[Mm]icrosoft* ]]; then
      [[ $(dpkg-query -W -f='${Status}' xclip 2>/dev/null || true) == 'install ok installed' ]] || missing+=(xclip)
    fi
    if [[ ${#missing[@]} -gt 0 ]]; then
      ensure_sudo
      section "Installing system packages: ${missing[*]}"
      as_root apt-get -o Acquire::Retries=2 -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30 -o DPkg::Lock::Timeout=60 update
      as_root apt-get -o Acquire::Retries=2 -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30 -o DPkg::Lock::Timeout=60 \
        -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold install -y --no-install-recommends "${missing[@]}"
    fi
  fi
  for pkg in curl git python3 tar unzip sha256sum zsh tmux timeout script; do require_command "$pkg"; done
  if [[ $PROFILE == dev ]]; then require_command cc; require_command make; fi
}

ensure_binary() {
  local target=$1 checksum=$2 url=$3
  if [[ ! -x $target ]] || ! printf '%s  %s\n' "$checksum" "$target" | sha256sum --check --status; then
    download_verified "$url" "$checksum" "$target"
  fi
}

bootstrap_chezmoi() {
  ensure_binary "$CHEZMOI_BIN" "$CHEZMOI_SHA256" "https://github.com/twpayne/chezmoi/releases/download/v$CHEZMOI_VERSION/chezmoi-linux-amd64"
}

bootstrap_tools() {
  ensure_binary "$MISE_BIN" "$MISE_SHA256" "https://github.com/jdx/mise/releases/download/v$MISE_VERSION/mise-v$MISE_VERSION-linux-x64"
  install_tools
}

install_tools() {
  STAGE='CLI tools'
  [[ -x $MISE_BIN ]] || die 'mise is missing; run dotfiles install first.'
  section 'Reconciling locked CLI versions'
  profile_mise trust "$ROOT/tools/profiles/$PROFILE/mise.toml"
  profile_mise install --locked
}

update_tool_locks() (
  STAGE='tool locks'
  [[ -x $MISE_BIN ]] || die 'mise is missing; run dotfiles install first.'
  local staging profiles_dir directory lock file dest
  staging=$(mktemp -d "$ROOT/tools/.locks.XXXXXX")
  trap 'rm -rf -- "$staging"' EXIT
  profiles_dir="$staging/profiles"
  python3 "$ROOT/scripts/generate-profiles.py" --output "$profiles_dir"
  export XDG_STATE_HOME="$staging/state"
  for directory in "$profiles_dir"/*; do
    lock="$ROOT/tools/profiles/${directory##*/}/mise.lock"
    if [[ -f $lock ]]; then cp -- "$lock" "$directory/mise.lock"; fi
    mise_in_dir "$directory" trust "$directory/mise.toml"
    mise_in_dir "$directory" lock --platform linux-x64
  done
  for file in "$profiles_dir"/*/*; do
    dest="$ROOT/tools/profiles/${file#"$profiles_dir"/}"
    cmp -s -- "$file" "$dest" || mv -f -- "$file" "$dest"
  done
)

install_completions() {
  [[ -x $CHEZMOI_BIN ]] || die 'chezmoi is missing; run dotfiles install first.'
  local completions="$DATA_HOME/zsh/site-functions" name url checksum
  generate_completion "$completions/_chezmoi" "$CHEZMOI_BIN" completion zsh
  generate_completion "$completions/_mise" "$MISE_BIN" completion zsh
  if [[ $PROFILE != minimal ]]; then
    generate_completion "$completions/_gh" profile_mise exec -- timeout 15 gh completion -s zsh
  fi
  while IFS=$'\t' read -r name url checksum; do
    [[ -n $name ]] || continue
    download_verified "$url" "$checksum" "$completions/$name"
    chmod 644 "$completions/$name"
  done < "$ROOT/tools/profiles/$PROFILE/completion-downloads.tsv"
  if [[ $PROFILE == dev ]]; then
    generate_completion "$completions/_uv" profile_mise exec -- timeout 15 uv generate-shell-completion zsh
    generate_completion "$completions/_uvx" profile_mise exec -- timeout 15 uvx --generate-shell-completion zsh
  fi
}

prepare_identity() {
  [[ $SECRETS == age ]] || return 0
  local candidate=${AGE_KEY_FILE:-$AGE_KEY_PATH} temporary
  [[ -r $candidate ]] || die 'Age identity missing. Use --age-key FILE or --age-key off.'
  temporary=$(mktemp -d)
  python3 - "$candidate" "$temporary/config.json" <<'PY'
import json, sys
from pathlib import Path
Path(sys.argv[2]).write_text(json.dumps({"encryption": "age", "age": {"identity": str(Path(sys.argv[1]).resolve())}}))
PY
  # Verify against the actual ciphertext before replacing an existing identity.
  if ! "$CHEZMOI_BIN" --config "$temporary/config.json" --use-builtin-age=true decrypt \
      "$ROOT/dot_config/zsh/encrypted_private_proxy.private.zsh.age" >/dev/null; then
    rm -rf -- "$temporary"
    die 'This identity cannot decrypt the private config; existing identity was preserved.'
  fi
  rm -rf -- "$temporary"
  if [[ $(realpath -m "$candidate") != $(realpath -m "$AGE_KEY_PATH") ]]; then
    mkdir -p "$(dirname "$AGE_KEY_PATH")"
    temporary=$(mktemp "${AGE_KEY_PATH}.XXXXXX")
    install -m 600 "$candidate" "$temporary"
    mv -- "$temporary" "$AGE_KEY_PATH"
  else
    chmod 600 "$AGE_KEY_PATH"
  fi
}

sync_config() {
  STAGE='configuration'
  [[ -x $CHEZMOI_BIN ]] || die 'chezmoi is missing; run dotfiles install first.'
  require_command python3
  # Narrow public-config updates do not need to decrypt private files. An
  # explicitly supplied identity is always validated before it is imported.
  if [[ $# == 0 || -n $AGE_KEY_FILE ]]; then prepare_identity; fi
  section 'Applying configuration'
  export DOTFILES_PROFILE="$PROFILE" DOTFILES_SECRETS="$SECRETS"
  "$CHEZMOI_BIN" "${CHEZMOI_ARGS[@]}" init --promptDefaults
  apply_config "$@"
}

apply_config() {
  if [[ $NON_INTERACTIVE == 0 ]] && ( : </dev/tty ) 2>/dev/null; then
    "$CHEZMOI_BIN" "${CHEZMOI_ARGS[@]}" apply --parent-dirs "$@" </dev/tty
  else
    "$CHEZMOI_BIN" "${CHEZMOI_ARGS[@]}" apply --parent-dirs "$@"
  fi
}

bootstrap_config() {
  DOTFILES_DEFER_MISE=1 sync_config
}

activate_tools() {
  install_completions
  apply_config "$CONFIG_HOME/mise"
}

install_plugins() {
  STAGE='zsh plugins'
  require_command git
  section 'Preparing pinned zinit and zsh plugins'
  local name repo revision entry directory temporary
  local plugins="$DATA_HOME/zinit/plugins"
  mkdir -p "$plugins"
  while read -r name repo revision entry; do
    [[ -n $name && $name != \#* ]] || continue
    if [[ $name == zinit ]]; then directory="$DATA_HOME/zinit/zinit.git"
    else directory="$plugins/${repo//\//---}"; fi
    if [[ -d $directory/.git ]]; then
      # zinit may generate metadata and bytecode. Tracked user edits still block.
      [[ -z $(git -C "$directory" status --porcelain --untracked-files=no) ]] || die "Plugin contains local changes: $directory"
      if [[ $(git -C "$directory" rev-parse HEAD) == "$revision" ]]; then
        [[ -f $directory/$entry ]] || die "Plugin entry missing: $name/$entry"
        continue
      fi
      timeout 180 git -C "$directory" -c http.lowSpeedLimit=1024 -c http.lowSpeedTime=30 fetch --depth=1 origin "$revision"
      git -C "$directory" -c advice.detachedHead=false checkout --detach "$revision"
    else
      [[ ! -e $directory ]] || die "Unexpected directory: $directory"
      temporary=$(mktemp -d "$plugins/.${name}.XXXXXX")
      git init --quiet "$temporary"
      git -C "$temporary" remote add origin "https://github.com/$repo.git"
      timeout 180 git -C "$temporary" -c http.lowSpeedLimit=1024 -c http.lowSpeedTime=30 fetch --depth=1 origin "$revision" || {
        local code=$?
        rm -rf -- "$temporary"
        return "$code"
      }
      git -C "$temporary" -c advice.detachedHead=false checkout --quiet --detach "$revision"
      [[ -f $temporary/$entry ]] || die "Plugin entry missing: $name/$entry"
      mv -- "$temporary" "$directory"
    fi
  done < "$ROOT/tools/zsh-plugins.lock"
}

setup_editor() {
  STAGE='editor dependencies'
  [[ -x $MISE_BIN ]] || die 'mise is missing; run dotfiles install first.'
  [[ -f $CONFIG_HOME/nvim/lua/config/deployment.lua ]] || die 'Apply the dev configuration first: dotfiles install --profile dev'
  require_command cc
  require_command make
  export DOTFILES_INSTALL_EDITOR=1 DOTFILES_EDITOR_SCRIPT="$ROOT/scripts/nvim-install.lua"
  export DOTFILES_UPDATE_EDITOR=0
  [[ $COMMAND != update ]] || DOTFILES_UPDATE_EDITOR=1
  local phase
  for phase in plugins mason parsers; do
    section "Installing editor $phase (15 minute timeout)"
    export DOTFILES_EDITOR_PHASE="$phase"
    profile_mise exec -- timeout 900 nvim --headless -c 'lua dofile(vim.env.DOTFILES_EDITOR_SCRIPT)'
  done
  if [[ $COMMAND == update ]]; then
    "$CHEZMOI_BIN" --source "$ROOT" add "$CONFIG_HOME/nvim/lazy-lock.json"
    info 'Updated editor lockfile in the repository; review and commit the changes.'
  fi
}

check_zsh_startup() {
  local zsh_path output
  zsh_path=$(command -p -v zsh) || return 1
  # Require the login shell to reach our command. An early "exit 0" in a
  # startup file would pass an exit-code-only probe and close future logins.
  local probe='(( $+functions[compdef] && $+functions[zinit] )) && printf "\ndotfiles-zsh-ready\n"'
  if output=$(SHELL=/bin/sh timeout 20 script -qec "exec \"$zsh_path\" -lic '$probe'" /dev/null </dev/null) &&
      grep -Fxq dotfiles-zsh-ready <<< "${output//$'\r'/}"; then
    return 0
  fi
  printf '[fail] Zsh login startup check failed.\n%s\n' "$output" >&2
  return 1
}

set_login_shell() {
  local entry account account_home current zsh_path target
  entry=$(getent passwd "$(id -un)") || die 'Cannot look up the current account.'
  IFS=: read -r account _ _ _ _ account_home current <<< "$entry"
  if [[ ! $account_home -ef $HOME ]]; then
    info 'Skipping login shell change for an installation into an alternate HOME.'
    return 0
  fi
  zsh_path=$(command -p -v zsh)
  if [[ $current == */zsh && $current -ef $zsh_path ]]; then return 0; fi
  while IFS= read -r target; do
    [[ $target == /*/zsh && $target -ef $zsh_path ]] || continue
    local change=(chsh -s "$target" "$account")
    if [[ $(id -u) == 0 ]]; then
      "${change[@]}"
    elif [[ $NON_INTERACTIVE == 1 ]] || sudo -n -v 2>/dev/null; then
      sudo -n "${change[@]}"
    else
      # chsh can authenticate the account owner through PAM, including non-sudoers.
      "${change[@]}" </dev/tty
    fi
    info "New login sessions for $account will use $target."
    return 0
  done < /etc/shells
  die 'System zsh is missing from /etc/shells.'
}

doctor() {
  STAGE=doctor
  local command failed=0
  section 'Checking installed tools'
  [[ -x $MISE_BIN ]] || die 'mise is missing.'
  local config expected actual
  # Readiness depends on configuration content, not chezmoi's umask-dependent modes.
  for config in "$CONFIG_HOME/mise/config.toml" "$CONFIG_HOME/mise/mise.lock"; do
    if [[ ! -x $CHEZMOI_BIN || ! -f $config ]] ||
        ! expected=$("$CHEZMOI_BIN" --source "$ROOT" --no-tty \
          --override-data "{\"profile\":\"$PROFILE\"}" cat "$config") ||
        ! actual=$(cat -- "$config"); then
      printf '[fail] Cannot check active mise configuration; run dotfiles install tools.\n' >&2; failed=1
      break
    elif [[ $actual != "$expected" ]]; then
      printf '[fail] Active mise configuration differs from the selected profile; run dotfiles install tools.\n' >&2; failed=1
      break
    fi
  done
  profile_mise lock --check --platform linux-x64 || failed=1
  profile_mise install --locked --dry-run-code || failed=1
  while IFS= read -r command; do
    # Yazi initializes its terminal before parsing --version. Give it a PTY.
    if [[ $command == yazi ]]; then
      if ! profile_mise exec -- timeout 15 script -qec 'yazi --version' /dev/null >/dev/null; then
        printf '[fail] yazi cannot run\n' >&2; failed=1
      fi
    elif ! profile_mise exec -- timeout 15 "$command" --version >/dev/null; then
      printf '[fail] %s cannot run\n' "$command" >&2; failed=1
    fi
  done < "$ROOT/tools/profiles/$PROFILE/commands.txt"
  for command in zsh tmux git curl python3; do command -v "$command" >/dev/null || failed=1; done
  # Full installs run this check independently of the CLI and editor stages.
  if [[ $COMMAND == doctor && -f $HOME/.zshrc ]]; then
    check_zsh_startup || failed=1
  fi
  if [[ $PROFILE == dev ]]; then
    profile_mise exec -- npm --version >/dev/null || failed=1
    command -v cc >/dev/null || failed=1
    [[ -d $DATA_HOME/nvim/lazy/lazy.nvim ]] || info 'Editor plugins pending: run dotfiles install editor when needed.'
  fi
  [[ $failed == 0 ]] || die 'Some checks failed; fix them and rerun dotfiles doctor.'
  info 'Core environment is ready.'
}

stage() {
  local name=$1 action=$2 dependency code
  shift 2
  if [[ $DRY_RUN == 1 ]]; then
    printf '[plan] %s\n' "$name"
    return 0
  fi
  for dependency in "$@"; do
    if [[ ${stage_status[$dependency]} != 0 ]]; then
      printf '[skip] %s requires %s\n' "$name" "$dependency" >&2
      stage_status[$name]=skipped
      return 0
    fi
  done

  # Testing a Bash function in an if/|| would disable errexit inside it.
  # Keep the worker strict and let its parent collect the exit status.
  set +e
  (set -e; "$action")
  code=$?
  set -e
  stage_status[$name]=$code
  case $code in
    0) printf '[ok] %s\n' "$name" ;;
    129|130|131|143) exit "$code" ;;  # Hangup, interrupt, quit or termination.
    *)
      printf '[fail] %s (exit %s)\n' "$name" "$code" >&2
      failures+=("$name")
      if [[ $first_failure == 0 ]]; then first_failure=$code; fi
      ;;
  esac
}

bootstrap() {
  local -A stage_status=()
  local -a failures=()
  local first_failure=0
  trap - ERR

  stage prerequisites system_packages
  stage chezmoi bootstrap_chezmoi prerequisites
  stage config bootstrap_config chezmoi
  stage tools bootstrap_tools prerequisites
  stage activate-tools activate_tools config tools
  stage plugins install_plugins prerequisites
  stage zsh check_zsh_startup activate-tools plugins
  if [[ $USER_ONLY == 0 ]]; then stage login-shell set_login_shell zsh; fi
  if [[ $PROFILE == dev ]]; then
    stage editor setup_editor config tools
  fi
  stage doctor doctor activate-tools

  if [[ $first_failure != 0 ]]; then
    printf '[error] Failed stages: %s. Fix the errors above and rerun the same command.\n' "${failures[*]}" >&2
  fi
  return "$first_failure"
}
