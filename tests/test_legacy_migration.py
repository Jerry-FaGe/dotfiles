"""Optional migration checks against an extracted pre-refactor source tree.

Set DOTFILES_LEGACY_SOURCE and CHEZMOI_TEST_BIN; age/age-keygen must be on PATH.
Old configuration is really applied, but its installation hooks are excluded.
Only disposable identities and HOME directories are used.
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
LEGACY = os.environ.get("DOTFILES_LEGACY_SOURCE")
CHEZMOI = os.environ.get("CHEZMOI_TEST_BIN") or shutil.which("chezmoi")
AGE = shutil.which("age")
AGE_KEYGEN = shutil.which("age-keygen")


@unittest.skipUnless(LEGACY and CHEZMOI and AGE and AGE_KEYGEN,
                     "Requires DOTFILES_LEGACY_SOURCE, chezmoi and age")
class LegacyMigrationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="dotfiles-legacy-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.source = self.base / "current"
        self.legacy = self.base / "legacy"
        for source, destination in ((ROOT, self.source), (Path(LEGACY), self.legacy)):
            shutil.copytree(source, destination, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        self.env = {key: value for key, value in os.environ.items()
                    if not key.startswith(("XDG_", "MISE_", "CHEZMOI_", "DOTFILES_"))
                    and not key.lower().endswith("_proxy")}
        self.env.update(HOME=str(self.home), XDG_CONFIG_HOME=str(self.home / ".config"),
                        XDG_DATA_HOME=str(self.home / ".local/share"),
                        XDG_CACHE_HOME=str(self.home / ".cache"),
                        XDG_STATE_HOME=str(self.home / ".local/state"),
                        PATH=f"{self.home}/.local/bin:/usr/bin:/bin", TERM="xterm-256color")
        self.identity = self.home / ".config/chezmoi/key.txt"
        self.identity.parent.mkdir(parents=True)
        self.ok(self.run_command([AGE_KEYGEN, "-o", str(self.identity)]))
        recipient = self.ok(self.run_command([AGE_KEYGEN, "-y", str(self.identity)])).stdout.strip()
        self.private = b"PROXY_SERVER_IP='192.0.2.8'\nPROXY_PORT=7897\n"
        encrypted = subprocess.run([AGE, "--armor", "-r", recipient], input=self.private,
                                   capture_output=True, check=True).stdout
        for source in (self.source, self.legacy):
            (source / "dot_config/zsh/encrypted_private_proxy.private.zsh.age").write_bytes(encrypted)
            template = source / ".chezmoi.toml.tmpl"
            template.write_text(template.read_text().replace(
                "age1zm7h53lxqmaczhhdejc07935ula0ym7405mckadxpa9l93dgjc7skrwtek", recipient))
        self.ok(self.chezmoi(self.legacy, "init", "--promptDefaults"))
        self.ok(self.chezmoi(self.legacy, "apply", "--exclude=scripts"))
        binaries = self.home / ".local/bin"
        binaries.mkdir(parents=True, exist_ok=True)
        (binaries / "chezmoi").symlink_to(Path(CHEZMOI).resolve())
        self.preserved = {
            ".config/zsh/local.zsh": b"export MIGRATION_LOCAL=preserved\n",
            ".config/gh/hosts.yml": b"# disposable authentication fixture\n",
            ".local/share/fnm/node-versions/v20.0.0/installation/lib/node_modules/example/package.json": b"{}\n",
            ".local/bin/fnm": b"#!/bin/sh\nexit 77\n",
            ".local/bin/fzf": b"#!/bin/sh\nexit 78\n",
            ".zsh_history": b"echo preserved-history\n",
            ".local/share/nvim/mason/migration-sentinel": b"preserved-editor-data\n",
            ".local/state/nvim/migration-sentinel": b"preserved-editor-state\n",
        }
        for relative, content in self.preserved.items():
            path = self.home / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

    def run_command(self, args, cwd=None):
        return subprocess.run(args, env=self.env, cwd=cwd or self.base, text=True,
                              capture_output=True, timeout=30, start_new_session=True)

    def ok(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def chezmoi(self, source, *args):
        return self.run_command([CHEZMOI, "--source", str(source), "--no-tty", *args])

    def cli(self, *args):
        return self.run_command(["bash", str(self.source / "dotfiles"), *args])

    def migrate(self, age_key="off"):
        return self.cli("install", "config", "--non-interactive", "--age-key", str(age_key))

    def snapshot(self):
        return {str(path.relative_to(self.home)): path.read_bytes()
                for path in self.home.rglob("*") if path.is_file()}

    def test_old_config_needs_init_and_preview_does_not_write(self):
        before = self.snapshot()
        direct = self.chezmoi(self.source, "apply", "--dry-run")
        self.assertNotEqual(direct.returncode, 0)
        self.assertIn('map has no entry for key "profile"', direct.stderr)
        preview = self.ok(self.cli("install", "--profile", "dev", "--age-key", "off", "--dry-run"))
        self.assertIn("profile=dev secrets=off", preview.stdout)
        self.ok(self.chezmoi(self.source, "--override-data", '{"profile":"dev","secrets":"off"}',
                            "diff", "--exclude=scripts,encrypted"))
        self.assertEqual(self.snapshot(), before)

    def test_public_migration_and_rerun_preserve_local_data(self):
        identity = self.identity.read_bytes()
        for _ in range(2):
            self.ok(self.migrate())
            self.assertEqual((self.home / ".config/dotfiles/settings").read_text(),
                             "profile=dev\nsecrets=off\n")
            for relative, content in self.preserved.items():
                self.assertEqual((self.home / relative).read_bytes(), content, relative)
            self.assertEqual(self.identity.read_bytes(), identity)
            self.assertEqual((self.home / ".config/zsh/proxy.private.zsh").read_bytes(), self.private)
            self.assertNotIn("proxy.private.zsh", (self.home / ".config/zsh/proxy.zsh").read_text())
            self.assertTrue((self.home / ".local/bin/dotfiles").is_file())
            self.assertEqual(self.ok(self.chezmoi(self.source, "managed", "--include=scripts")).stdout, "")

    def test_explicit_existing_identity_enables_age_without_converting_old_schema(self):
        identity = self.identity.read_bytes()
        self.ok(self.migrate(self.identity))
        self.assertIn("secrets=age", (self.home / ".config/dotfiles/settings").read_text())
        self.assertEqual(self.identity.read_bytes(), identity)
        self.assertEqual(self.identity.stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.home / ".config/zsh/proxy.private.zsh").read_bytes(), self.private)
        # WSL detection must not probe the real host during this fixture test.
        timeout = self.home / ".local/bin/timeout"
        timeout.write_text("#!/bin/sh\nexit 1\n")
        timeout.chmod(0o755)
        command = ["zsh", "-fc", 'source "$HOME/.config/zsh/proxy.zsh"; proxy on']
        failed = self.run_command(command)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("No usable proxy", failed.stderr)
        proxy = self.home / ".config/dotfiles/proxy"
        proxy.write_text("http://127.0.0.1:7897\n")
        proxy.chmod(0o600)
        self.ok(self.run_command(["zsh", "-fc", 'source "$HOME/.config/zsh/proxy.zsh"; '
                                 'proxy on; [[ $https_proxy == http://127.0.0.1:7897 ]]']))

    def test_changed_old_zshrc_is_preserved_and_can_be_resolved(self):
        target = self.home / ".zshrc"
        old = target.read_bytes()
        changed = old + b"\nexport MACHINE_ONLY=keep\n"
        target.write_bytes(changed)
        result = self.migrate()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(target.read_bytes(), changed)
        # Model the user's resolution: move their addition into local.zsh first.
        local = self.home / ".config/zsh/local.zsh"
        local.write_bytes(local.read_bytes() + b"export MACHINE_ONLY=keep\n")
        target.write_bytes(old)
        self.ok(self.migrate())
        self.assertIn("MACHINE_ONLY=keep", local.read_text())

    def test_locally_updated_editor_lock_is_preserved(self):
        target = self.home / ".config/nvim/lazy-lock.json"
        lock = json.loads(target.read_text())
        lock["lazy.nvim"]["commit"] = "0" * 40
        changed = json.dumps(lock) + "\n"
        target.write_text(changed)
        result = self.migrate()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(target.read_text(), changed)
        self.assertEqual((self.home / ".local/share/nvim/mason/migration-sentinel").read_bytes(),
                         self.preserved[".local/share/nvim/mason/migration-sentinel"])

    def test_documented_backup_and_rollback_restore_files_and_chezmoi_state(self):
        # Exercise the published shell recipe, including removing newly created
        # targets from HOME while retaining them in the after-migration archive.
        self.ok(self.run_command(["git", "init", "--quiet", str(self.legacy)]))
        self.ok(self.run_command(["git", "add", "."], cwd=self.legacy))
        self.ok(self.run_command(["git", "-c", "user.name=Migration Test", "-c",
                                  "user.email=test@example.invalid", "commit", "-qm", "legacy"], cwd=self.legacy))
        original_template = (self.legacy / "dot_zshrc.tmpl").read_bytes()
        before = self.snapshot()
        guide = (ROOT / "docs/migration-from-legacy.md").read_text()
        blocks = re.findall(r"```bash\n(.*?)```", guide, re.S)
        backup_script = next(block for block in blocks if block.startswith("backup_umask=$(umask)"))
        restore_script = next(block for block in blocks if block.startswith('backup="$HOME/dotfiles-backup.'))
        self.env["MIGRATION_SOURCE"] = str(self.legacy)
        result = self.ok(self.run_command([
            "bash", "-euc", 'umask 027\nsource="$MIGRATION_SOURCE"\n' + backup_script
            + '\n[[ $(umask) == 0027 ]]']))
        backup = Path(next(line.removeprefix("Backup: ") for line in result.stdout.splitlines()
                           if line.startswith("Backup: ")))
        self.assertEqual(backup.stat().st_mode & 0o777, 0o700)
        self.assertEqual((backup / "home.tar.gz").stat().st_mode & 0o777, 0o600)
        # Replace the source tree at the same path, as a branch switch would.
        self.legacy.rename(self.base / "saved-legacy")
        shutil.copytree(self.source, self.legacy)
        self.source = self.legacy
        self.ok(self.migrate())
        extra = self.home / ".local/share/mise/new-installation"
        extra.parent.mkdir(parents=True)
        extra.write_text("keep for inspection\n")
        self.env["MIGRATION_BACKUP"] = str(backup)
        restore_script = restore_script.replace('backup="$HOME/dotfiles-backup.实际后缀"',
                                                'backup="$MIGRATION_BACKUP"')
        self.ok(self.run_command(["bash", "-euc", restore_script]))
        after = {relative: content for relative, content in self.snapshot().items()
                 if not relative.startswith(backup.name + "/")}
        self.assertEqual(after, before)
        self.assertEqual((self.source / "dot_zshrc.tmpl").read_bytes(), original_template)
        self.assertTrue((self.source / ".git").is_dir())
        self.assertEqual((backup / "after-migration/.local/share/mise/new-installation").read_text(),
                         "keep for inspection\n")

    def plugin_fixture(self):
        remote = self.base / "plugin-remote"
        remote.mkdir()
        self.ok(self.run_command(["git", "init", "--quiet", str(remote)]))

        def commit(content):
            (remote / "zinit.zsh").write_text(content)
            self.ok(self.run_command(["git", "add", "."], cwd=remote))
            self.ok(self.run_command(["git", "-c", "user.name=Migration Test", "-c",
                                      "user.email=test@example.invalid", "commit", "-qm", "fixture"], cwd=remote))
            return self.ok(self.run_command(["git", "rev-parse", "HEAD"], cwd=remote)).stdout.strip()

        commit("# old plugin\n")
        directory = self.home / ".local/share/zinit/zinit.git"
        self.ok(self.run_command(["git", "clone", "--quiet", str(remote), str(directory)]))
        revision = commit("# new pinned plugin\n")
        (self.source / "tools/zsh-plugins.lock").write_text(f"zinit fixture/zinit {revision} zinit.zsh\n")
        return directory, revision

    def test_existing_plugin_checkout_moves_to_pin_and_keeps_untracked_files(self):
        directory, revision = self.plugin_fixture()
        (directory / "local-cache.zwc").write_text("keep generated metadata\n")
        self.ok(self.cli("install", "plugins", "--non-interactive"))
        self.assertEqual(self.ok(self.run_command(["git", "rev-parse", "HEAD"], cwd=directory)).stdout.strip(),
                         revision)
        self.assertEqual((directory / "local-cache.zwc").read_text(), "keep generated metadata\n")

    def test_plugin_with_tracked_edits_blocks_without_resetting(self):
        directory, _ = self.plugin_fixture()
        (directory / "zinit.zsh").write_text("# user changes\n")
        result = self.cli("install", "plugins", "--non-interactive")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Plugin contains local changes", result.stderr)
        self.assertEqual((directory / "zinit.zsh").read_text(), "# user changes\n")


if __name__ == "__main__":
    unittest.main()
