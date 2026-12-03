"""Cleanup boundaries, replacement requirements and recoverability."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class RetireLegacyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="dotfiles-retire-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.home = self.base / "home"
        self.source = self.base / "source"
        (self.source / "scripts").mkdir(parents=True)
        shutil.copy2(ROOT / "scripts/retire-legacy.py", self.source / "scripts/retire-legacy.py")
        self.env = {key: value for key, value in os.environ.items()
                    if not key.startswith(("XDG_", "MISE_", "FNM_", "DOTFILES_"))}
        self.env.update(HOME=str(self.home), PATH="/usr/bin:/bin", DOCTOR_EXIT="0")
        self.write(".config/dotfiles/settings", "profile=dev\nsecrets=off\n")
        self.write(".local/bin/mise", '''#!/bin/bash
[[ $1 == which ]] || exit 99
path="$HOME/.local/share/mise/installs/fixture/1/bin/$2"
[[ -x $path ]] || exit 1
printf '%s\\n' "$path"
''', executable=True)
        doctor = self.source / "dotfiles"
        doctor.write_text('#!/bin/bash\n[[ $1 == doctor ]] || exit 99\necho doctor >> "$HOME/doctor-calls"\nexit "$DOCTOR_EXIT"\n')
        self.write(".local/bin/fzf", "legacy-fzf", executable=True)
        self.write(".local/bin/nvim", "legacy-nvim", executable=True)
        self.write(".local/bin/fnm", "legacy-fnm", executable=True)
        self.write(".local/bin/npm", "custom-wrapper", executable=True)
        self.write(".local/share/fnm/node-versions/v20/lib/node_modules/keep/package.json", "{}")
        self.write(".local/share/zsh/site-functions/_fnm", "old-completion")
        self.write(".cache/zsh/uv-completion.zsh", "old-uv-completion")
        self.write(".cache/zsh/prompt.zsh", "current-prompt-cache")
        self.write(".cache/dotfiles/downloads/fzf-0.72.0-linux_amd64.tar.gz", "old-archive")
        self.write(".cache/dotfiles/downloads/" + "a" * 64, "new-checksummed-download")
        self.write(".config/chezmoi/key.txt", "disposable-key")
        self.write(".config/gh/hosts.yml", "disposable-credentials")
        self.write(".zsh_history", "keep-history")
        self.write(".local/share/mise/shims/fzf", "keep-new-shim")
        self.replacement("fzf")

    def write(self, relative, content, executable=False):
        path = self.home / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        if executable:
            path.chmod(0o755)
        return path

    def replacement(self, name):
        return self.write(".local/share/mise/installs/fixture/1/bin/" + name,
                          "#!/bin/sh\nexit 0\n", executable=True)

    def run_cleanup(self, *args):
        return subprocess.run(["python3", str(self.source / "scripts/retire-legacy.py"), *args],
                              env=self.env, cwd=self.home, text=True, capture_output=True, timeout=30)

    def ok(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def snapshot(self):
        return {str(path.relative_to(self.home)): path.read_bytes()
                for path in self.home.rglob("*") if path.is_file()}

    def backup(self):
        candidates = list((self.home / ".local/state/dotfiles").glob("retired-legacy-*"))
        self.assertEqual(len(candidates), 1)
        return candidates[0]

    def test_preview_does_not_move_files_or_run_doctor(self):
        before = self.snapshot()
        result = self.ok(self.run_cleanup())
        self.assertIn("[plan] .local/bin/fzf", result.stdout)
        self.assertIn("[keep] No separate active mise replacement", result.stdout)
        self.assertEqual(self.snapshot(), before)

    def test_apply_retires_only_replaced_files_and_keeps_a_private_recovery_copy(self):
        before = self.snapshot()
        self.ok(self.run_cleanup("--apply"))
        backup = self.backup()
        manifest = json.loads((backup / "manifest.json").read_text())
        expected = {".local/bin/fzf", ".cache/zsh/uv-completion.zsh",
                    ".cache/dotfiles/downloads/fzf-0.72.0-linux_amd64.tar.gz"}
        self.assertEqual(set(manifest["moved"]), expected)
        self.assertEqual(backup.stat().st_mode & 0o777, 0o700)
        self.assertEqual((backup / "manifest.json").stat().st_mode & 0o777, 0o600)
        for relative, content in before.items():
            if relative in expected:
                self.assertFalse((self.home / relative).exists())
                self.assertEqual((backup / "home" / relative).read_bytes(), content)
            else:
                self.assertEqual((self.home / relative).read_bytes(), content, relative)
        again = self.ok(self.run_cleanup("--apply"))
        self.assertIn("No eligible legacy files", again.stdout)
        self.assertEqual((self.home / "doctor-calls").read_text(), "doctor\n")

    def test_doctor_failure_leaves_all_legacy_files_in_place(self):
        self.env["DOCTOR_EXIT"] = "1"
        before = self.snapshot()
        result = self.run_cleanup("--apply")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no legacy files were moved", result.stderr)
        after = self.snapshot()
        after.pop("doctor-calls")
        self.assertEqual(after, before)
        self.assertFalse((self.home / ".local/state/dotfiles").exists())

    def test_fnm_requires_both_replacements_and_explicit_opt_in(self):
        before = self.snapshot()
        failed = self.run_cleanup("--apply", "--retire-fnm")
        self.assertNotEqual(failed.returncode, 0)
        self.assertEqual(self.snapshot(), before)
        self.replacement("node")
        self.replacement("npm")
        self.ok(self.run_cleanup("--apply", "--retire-fnm"))
        backup = self.backup()
        for relative in (".local/bin/fnm", ".local/share/fnm", ".local/share/zsh/site-functions/_fnm"):
            self.assertFalse((self.home / relative).exists())
            self.assertTrue((backup / "home" / relative).exists())
        self.assertEqual((self.home / ".local/bin/npm").read_text(), "custom-wrapper")

    def test_custom_fnm_directory_blocks_the_cleanup(self):
        self.replacement("node")
        self.replacement("npm")
        self.env["FNM_DIR"] = str(self.home / "custom-fnm")
        before = self.snapshot()
        self.assertNotEqual(self.run_cleanup("--apply", "--retire-fnm").returncode, 0)
        self.assertEqual(self.snapshot(), before)

    def test_symlinks_and_external_installations_are_not_retired(self):
        external = self.base / "user-fzf"
        external.write_text("custom executable")
        binary = self.home / ".local/bin/fzf"
        binary.unlink()
        binary.symlink_to(external)
        self.ok(self.run_cleanup("--apply"))
        self.assertTrue(binary.is_symlink())
        self.assertEqual(external.read_text(), "custom executable")
        self.assertNotIn(".local/bin/fzf", json.loads((self.backup() / "manifest.json").read_text())["moved"])

    def test_replacement_outside_mise_is_not_sufficient(self):
        replacement = self.home / ".local/share/mise/installs/fixture/1/bin/fzf"
        replacement.unlink()
        external = self.base / "system-fzf"
        external.write_text("#!/bin/sh\nexit 0\n")
        external.chmod(0o755)
        replacement.symlink_to(external)
        self.ok(self.run_cleanup("--apply"))
        self.assertEqual((self.home / ".local/bin/fzf").read_text(), "legacy-fzf")

    def test_backup_cannot_be_inside_a_retired_directory(self):
        self.replacement("node")
        self.replacement("npm")
        self.env["XDG_STATE_HOME"] = str(self.home / ".local/share/fnm/state")
        before = self.snapshot()
        result = self.run_cleanup("--apply", "--retire-fnm")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("outside the directories", result.stderr)
        after = self.snapshot()
        after.pop("doctor-calls")
        self.assertEqual(after, before)


if __name__ == "__main__":
    unittest.main()
