#!/usr/bin/env python3
"""One-time cleanup after migration. Preview by default; never runs on login."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
# Only names written by the pre-refactor installer, not every file in local/bin.
LEGACY_BINARIES = (
    "fzf", "age", "age-keygen", "nvim", "eza", "bat", "fd", "rg", "yazi", "ya",
    "lazygit", "lazydocker", "fastfetch", "tldr", "starship", "uv", "uvx", "zoxide",
)
LEGACY_DOWNLOAD = re.compile(
    r"^(fzf|age|nvim|eza|bat|fd|ripgrep|yazi|lazygit|lazydocker|fastfetch|fnm|tealdeer)-[0-9]"
)


def command(args, env, cwd):
    return subprocess.run(args, env=env, cwd=cwd, text=True, capture_output=True, timeout=30)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Move the previewed files out of service into a private backup")
    parser.add_argument("--retire-fnm", action="store_true", help="Also retire fnm after you have migrated project Node versions and global packages")
    args = parser.parse_args()
    home = Path.home().resolve()
    config = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config")).absolute()
    data = Path(os.environ.get("XDG_DATA_HOME", home / ".local/share")).absolute()
    cache = Path(os.environ.get("XDG_CACHE_HOME", home / ".cache")).absolute()
    state = Path(os.environ.get("XDG_STATE_HOME", home / ".local/state")).absolute()
    settings = config / "dotfiles/settings"
    if not settings.is_file():
        parser.error("Run the new dotfiles install and verify it before retiring legacy files.")
    mise = home / ".local/bin/mise"
    if not mise.is_file() or not os.access(mise, os.X_OK):
        parser.error("mise is missing; complete dotfiles install first.")
    env = dict(os.environ, MISE_AUTO_INSTALL="0", MISE_OFFLINE="1")
    installs = (data / "mise/installs").resolve()
    selected = []

    def safe_path(path):
        # Do not traverse links, external XDG directories or custom installations.
        if not path.exists() and not path.is_symlink():
            return False
        if not path.is_relative_to(home) or path.resolve() != path:
            print(f"[keep] Linked or external path: {path}")
            return False
        return True

    def replacement(name):
        result = command([str(mise), "which", name], env, home)
        if result.returncode:
            return None
        path = Path(result.stdout.strip())
        if not path.is_absolute():
            return None
        path = path.resolve()
        if path.is_relative_to(installs) and path.is_file() and os.access(path, os.X_OK):
            return path
        return None

    for name in LEGACY_BINARIES:
        path = home / ".local/bin" / name
        if not safe_path(path) or not path.is_file():
            continue
        target = replacement(name)
        if target and not path.samefile(target):
            selected.append((path, f"replaced by {target}"))
        else:
            print(f"[keep] No separate active mise replacement: {path}")

    for name in ("uv-completion.zsh", "uvx-completion.zsh"):
        path = cache / "zsh" / name
        if safe_path(path) and path.is_file():
            selected.append((path, "obsolete startup-generated completion"))
    downloads = cache / "dotfiles/downloads"
    if downloads.is_dir():
        for path in sorted(downloads.iterdir()):
            # New downloads are named by SHA256 and must remain reusable.
            if LEGACY_DOWNLOAD.match(path.name) and safe_path(path) and path.is_file():
                selected.append((path, "legacy installer download"))

    if args.retire_fnm:
        if not replacement("node") or not replacement("npm"):
            parser.error("--retire-fnm requires active Node and npm installed by mise.")
        fnm = data / "fnm"
        configured_fnm = os.environ.get("FNM_DIR")
        if configured_fnm and Path(configured_fnm).absolute() != fnm:
            parser.error("Custom FNM_DIR detected; migrate and retire that installation manually.")
        for path in (home / ".local/bin/fnm", fnm, data / "zsh/site-functions/_fnm"):
            if safe_path(path) and (path.is_file() or path.is_dir()):
                selected.append((path, "fnm retired after Node migration"))

    if not selected:
        print("[info] No eligible legacy files remain.")
        return
    for path, reason in selected:
        print(f"[plan] {path.relative_to(home)} ({reason})")
    if not args.apply:
        print("[info] Preview only. After reviewing paths, rerun with --apply.")
        return

    # Verify the actual deployment, not just the existence of replacement files.
    result = subprocess.run(["bash", str(ROOT / "dotfiles"), "doctor"], env=env, cwd=home, timeout=300)
    if result.returncode:
        raise SystemExit("dotfiles doctor failed; no legacy files were moved.")
    if not state.is_relative_to(home) or state.resolve() != state:
        raise SystemExit("Cleanup backup requires an unlinked XDG_STATE_HOME inside HOME.")
    backup_parent = state / "dotfiles"
    if backup_parent.resolve() != backup_parent:
        raise SystemExit("Cleanup backup parent must not be a symlink.")
    if any(backup_parent.is_relative_to(path) for path, _ in selected):
        raise SystemExit("Cleanup backup must be outside the directories being retired.")
    backup_parent.mkdir(parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix="retired-legacy-" + datetime.now().strftime("%Y%m%d-"), dir=backup_parent))
    manifest = {"home": str(home), "files": [str(path.relative_to(home)) for path, _ in selected], "moved": []}

    def record():
        temporary = backup / "manifest.json.tmp"
        temporary.write_text(json.dumps(manifest, indent=2) + "\n")
        temporary.chmod(0o600)
        temporary.replace(backup / "manifest.json")

    record()
    print(f"[info] Recovery backup: {backup}", flush=True)
    for path, _ in selected:
        if not safe_path(path):
            raise SystemExit(f"Path changed during verification; stopped at {path}. See backup manifest.")
        relative = path.relative_to(home)
        target = backup / "home" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(target))
        manifest["moved"].append(str(relative))
        record()
        print(f"[retired] {relative}")
    print("[info] Cleanup complete. Open a fresh login session and run dotfiles doctor again.")


if __name__ == "__main__":
    main()
