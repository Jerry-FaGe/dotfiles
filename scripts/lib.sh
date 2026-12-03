#!/usr/bin/env bash
# Shared deployment primitives. Sourcing this file has no filesystem side effects.
info() { printf '[info] %s\n' "$*"; }
die() { printf '[error] %s\n' "$*" >&2; exit 1; }
section() { printf '\n==> %s\n' "$*"; }

require_command() { command -v "$1" >/dev/null 2>&1 || die "Required command missing: $1"; }

download_verified() {
  local url=$1 checksum=$2 target=$3
  local cache="${XDG_CACHE_HOME:-$HOME/.cache}/dotfiles/downloads"
  local archive="$cache/$checksum" partial
  mkdir -p "$cache" "$(dirname "$target")"
  if [[ -f $archive ]] && ! printf '%s  %s\n' "$checksum" "$archive" | sha256sum --check --status; then
    info 'Discarding a damaged bootstrap download'
    rm -f -- "$archive"
  fi
  if [[ ! -f $archive ]]; then
    partial=$(mktemp "$cache/.download.XXXXXX")
    curl --disable --fail --location --show-error --connect-timeout 15 --max-time 300 \
        --speed-limit 1024 --speed-time 30 --retry 2 --retry-delay 2 --retry-max-time 600 \
        --output "$partial" "$url" || {
      local code=$?
      rm -f -- "$partial"
      return "$code"
    }
    if ! printf '%s  %s\n' "$checksum" "$partial" | sha256sum --check --status; then
      rm -f -- "$partial"
      printf '[error] Checksum mismatch for %s\n' "$(basename -- "$target")" >&2
      return 1
    fi
    mv -- "$partial" "$archive"
  fi
  partial=$(mktemp "${target}.XXXXXX")
  install -m 755 "$archive" "$partial"
  mv -- "$partial" "$target"
}

generate_completion() {
  local target=$1 temporary
  shift
  mkdir -p "$(dirname "$target")"
  temporary=$(mktemp "${target}.XXXXXX")
  if ! "$@" > "$temporary" || [[ ! -s $temporary ]]; then
    rm -f -- "$temporary"
    die "Could not generate completion: $(basename "$target")"
  fi
  chmod 644 "$temporary"
  mv -- "$temporary" "$target"
}

ensure_sudo() {
  [[ $(id -u) == 0 ]] && return 0
  require_command sudo
  sudo -n -v 2>/dev/null && return 0
  if [[ ${NON_INTERACTIVE:-0} == 0 ]] && ( : </dev/tty ) 2>/dev/null; then
    # The terminal belongs to the invoking user; this redirect is intentional.
    # shellcheck disable=SC2024
    sudo -v </dev/tty || die 'sudo authentication failed.'
  else
    die 'System changes need sudo. Run from a terminal, authenticate sudo first, or select --user-only.'
  fi
}

as_root() {
  local key
  local environment=(DEBIAN_FRONTEND=noninteractive)
  for key in http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY no_proxy NO_PROXY; do
    [[ -v $key ]] && environment+=("$key=${!key}")
  done
  if [[ $(id -u) == 0 ]]; then
    env "${environment[@]}" "$@"
  else
    ensure_sudo
    sudo -n env "${environment[@]}" "$@"
  fi
}

profile_mise() {
  mise_in_dir "$ROOT/tools/profiles/$PROFILE" "$@"
}

mise_in_dir() {
  local directory=$1
  shift
  env MISE_GLOBAL_CONFIG_FILE="$ROOT/tools/empty.toml" MISE_SYSTEM_CONFIG_FILE="$ROOT/tools/empty.toml" \
    MISE_CEILING_PATHS="${directory%/*}" MISE_ENV= MISE_HTTP_TIMEOUT=30s \
    MISE_HTTP_DOWNLOAD_TIMEOUT=10m MISE_AUTO_INSTALL=0 MISE_ACTIVATE_AGGRESSIVE=1 MISE_YES=1 \
    "$MISE_BIN" -C "$directory" "$@"
}
