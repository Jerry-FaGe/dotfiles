#!/usr/bin/env bash
set -Eeuo pipefail
# Standalone entry: works both from a checkout and from curl | bash.
repo=${DOTFILES_REPO:-https://github.com/Jerry-FaGe/dotfiles.git}
branch=main
source_dir=${DOTFILES_SOURCE_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/chezmoi}
args=()
proxy='' proxy_file='' no_proxy_requested=0 dry_run=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --repo|--branch|--source)
      [[ $# -ge 2 && -n $2 && $2 != --* ]] || { printf '%s needs a value\n' "$1" >&2; exit 2; }
      case "$1" in --repo) repo=$2 ;; --branch) branch=$2 ;; --source) source_dir=$2 ;; esac
      shift 2 ;;
    --proxy|--proxy-file)
      [[ $# -ge 2 && -n $2 && $2 != --* ]] || { printf '%s needs a value\n' "$1" >&2; exit 2; }
      if [[ $1 == --proxy ]]; then proxy=$2; proxy_file=; else proxy_file=$2; proxy=; fi
      no_proxy_requested=0; args+=("$1" "$2"); shift 2 ;;
    --no-proxy) no_proxy_requested=1; proxy=; proxy_file=; args+=("$1"); shift ;;
    --dry-run) dry_run=1; args+=("$1"); shift ;;
    --non-interactive) export GIT_TERMINAL_PROMPT=0; args+=("$1"); shift ;;
    --profile|--machine-type|--secrets|--age-key-file|--age-key-path)
      [[ $# -ge 2 && -n $2 && $2 != --* ]] || { printf '%s needs a value\n' "$1" >&2; exit 2; }
      args+=("$1" "$2"); shift 2 ;;
    --user-only|--set-shell|--with-editor|--skip-editor|--skip-plugins|-h|--help)
      args+=("$1"); shift ;;
    *) printf 'Unknown option: %s\n' "$1" >&2; exit 2 ;;
  esac
done
# A local checkout is always used as-is; no implicit git pull/reset.
local_source=
if [[ -n ${BASH_SOURCE[0]:-} && -f ${BASH_SOURCE[0]} ]]; then
  candidate=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
  [[ ! -f $candidate/scripts/dotfiles ]] || local_source=$candidate
fi
if [[ -n $local_source ]]; then exec bash "$local_source/scripts/dotfiles" bootstrap "${args[@]}"; fi
for arg in "${args[@]}"; do
  if [[ $arg == --help || $arg == -h ]]; then
    printf 'Download/clone the repository, then run bootstrap.\nOptions: --repo URL --branch NAME --source DIR --profile minimal|server|dev\n         --proxy URL --proxy-file PATH --no-proxy --user-only --non-interactive\n         --secrets off|age --age-key-file PATH --age-key-path PATH --machine-type TYPE\n         --set-shell --with-editor --skip-editor --skip-plugins --dry-run\n'
    exit 0
  fi
done
if [[ $dry_run == 1 ]]; then
  printf '[plan] Clone repository if absent: %s\n[plan] Run bootstrap in: %s\n[plan] No downloads, files or permissions changed.\n' "$repo" "$source_dir"
  exit 0
fi
if [[ $no_proxy_requested == 1 ]]; then
  unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY
elif [[ -n $proxy_file ]]; then
  [[ -r $proxy_file ]] || { printf 'Cannot read proxy file\n' >&2; exit 1; }
  IFS= read -r proxy < "$proxy_file" || [[ -n $proxy ]]
fi
if [[ -n $proxy ]]; then
  case "$proxy" in http://*|https://*) ;; *) printf 'Use an HTTP(S) proxy URL\n' >&2; exit 2 ;; esac
  export http_proxy="$proxy" https_proxy="$proxy" all_proxy="$proxy"
  export HTTP_PROXY="$proxy" HTTPS_PROXY="$proxy" ALL_PROXY="$proxy"
fi
for tool in git timeout; do
  command -v "$tool" >/dev/null || { printf 'Install %s first, then rerun.\n' "$tool" >&2; exit 1; }
done
if [[ ! -e $source_dir ]]; then
  mkdir -p "$(dirname "$source_dir")"
  temporary=$(mktemp -d "${source_dir}.clone.XXXXXX")
  trap 'rm -rf -- "$temporary"' EXIT
  timeout 300 git -c http.lowSpeedLimit=1024 -c http.lowSpeedTime=30 clone --branch "$branch" --depth 1 -- "$repo" "$temporary"
  mv -- "$temporary" "$source_dir"
  trap - EXIT
fi
[[ -f $source_dir/scripts/dotfiles ]] || { printf 'Existing source has no v2 installer: %s. Update the checkout first.\n' "$source_dir" >&2; exit 1; }
exec bash "$source_dir/scripts/dotfiles" bootstrap "${args[@]}"
