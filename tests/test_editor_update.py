"""Optional real lazy.nvim upgrade test, using only a local Git remote."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NVIM = os.environ.get("NVIM_TEST_BIN")
LAZY = os.environ.get("LAZY_TEST_DIR")


@unittest.skipUnless(NVIM and LAZY, "Set NVIM_TEST_BIN and LAZY_TEST_DIR for the editor upgrade test")
class EditorUpdateTests(unittest.TestCase):
    def test_restore_keeps_pin_and_explicit_update_records_new_commit(self):
        with tempfile.TemporaryDirectory(prefix="dotfiles-editor-update-") as directory:
            base = Path(directory)
            remote = base / "remote"
            remote.mkdir()
            home = base / "home"
            config = home / ".config/nvim"
            config.mkdir(parents=True)
            env = {key: value for key, value in os.environ.items()
                   if not key.startswith(("XDG_", "MISE_", "DOTFILES_", "NVIM_"))}
            env.update(HOME=str(home), PATH="/usr/bin:/bin", TERM="xterm-256color",
                       DOTFILES_EDITOR_PHASE="plugins", DOTFILES_INSTALL_EDITOR="1")

            def run(command, cwd=base):
                result = subprocess.run(command, cwd=cwd, env=env, text=True, capture_output=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result.stdout.strip()

            def commit(text):
                (remote / "plugin.lua").write_text(text)
                run(["git", "add", "."], remote)
                run(["git", "-c", "user.name=Dotfiles Test", "-c", "user.email=test@example.invalid",
                     "commit", "-m", "test revision"], remote)
                return run(["git", "rev-parse", "HEAD"], remote)

            run(["git", "init", "--quiet", "--initial-branch=main"], remote)
            first = commit("return { version = 1 }\n")
            lockfile = config / "lazy-lock.json"
            lockfile.write_text("{}\n")
            plugin_root = home / ".local/share/nvim/plugins"
            init = config / "init.lua"
            init.write_text(
                "vim.opt.rtp:prepend(" + json.dumps(LAZY) + ")\n"
                'if vim.env.DOTFILES_UPDATE_EDITOR ~= "1" then require("lazy.manage.lock").update = function() end end\n'
                'require("lazy").setup({spec={{name="fixture",branch="main",url='
                + json.dumps(remote.as_uri()) + "}},root=" + json.dumps(str(plugin_root))
                + ",lockfile=" + json.dumps(str(lockfile))
                + ',checker={enabled=false},rocks={enabled=false},pkg={enabled=false}})\n'
            )
            command = [NVIM, "--headless", "-u", str(init), "-c",
                       "lua dofile(" + json.dumps(str(ROOT / "scripts/nvim-install.lua")) + ")"]
            env["DOTFILES_UPDATE_EDITOR"] = "1"
            run(command)
            self.assertEqual(json.loads(lockfile.read_text())["fixture"]["commit"], first)
            second = commit("return { version = 2 }\n")
            env["DOTFILES_UPDATE_EDITOR"] = "0"
            run(command)
            self.assertEqual(run(["git", "rev-parse", "HEAD"], plugin_root / "fixture"), first)
            self.assertEqual(json.loads(lockfile.read_text())["fixture"]["commit"], first)
            env["DOTFILES_UPDATE_EDITOR"] = "1"
            run(command)
            self.assertEqual(run(["git", "rev-parse", "HEAD"], plugin_root / "fixture"), second)
            self.assertEqual(json.loads(lockfile.read_text())["fixture"]["commit"], second)
