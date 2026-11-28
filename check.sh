#!/usr/bin/env bash
set -Eeuo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd "$ROOT"
python3 scripts/generate-profiles.py --check
for file in install.sh scripts/dotfiles scripts/lib.sh scripts/bootstrap-versions.sh check.sh; do bash -n "$file"; done
for file in dot_config/zsh/*.zsh; do zsh -n "$file"; done
python3 -m unittest discover -s tests -v
if command -v shellcheck >/dev/null; then
  shellcheck -x install.sh scripts/dotfiles scripts/lib.sh scripts/bootstrap-versions.sh check.sh
fi
git diff --check
