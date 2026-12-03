#!/usr/bin/env bash
set -Eeuo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd "$ROOT"
python3 scripts/generate-profiles.py --check
shell_files=(dotfiles scripts/deploy.sh scripts/lib.sh scripts/bootstrap-versions.sh check.sh)
for file in "${shell_files[@]}"; do bash -n "$file"; done
for file in dot_config/zsh/*.zsh; do zsh -n "$file"; done
python3 -m unittest discover -s tests -v
if command -v shellcheck >/dev/null; then
  # Analyze sourced helpers with their caller's variables and function arguments.
  shellcheck --check-sourced -x dotfiles check.sh
fi
git diff --check
