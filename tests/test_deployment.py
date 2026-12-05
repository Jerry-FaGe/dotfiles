"""Offline behavior tests. No real sudo, package installation or private keys."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CHEZMOI = os.environ.get("CHEZMOI_TEST_BIN") or shutil.which("chezmoi")
MISE = os.environ.get("MISE_TEST_BIN") or shutil.which("mise")


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="dotfiles-test-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.bin = self.base / "bin"
        self.bin.mkdir()
        self.log = self.base / "calls"
        self.env = dict(os.environ)
        for key in list(self.env):
            if key.startswith(("CHEZMOI_", "MISE_", "DOTFILES_", "XDG_")) or key.lower().endswith("_proxy"):
                self.env.pop(key)
        self.env.update(HOME=str(self.home), XDG_CONFIG_HOME=str(self.home / ".config"),
                        XDG_DATA_HOME=str(self.home / ".local/share"),
                        XDG_CACHE_HOME=str(self.home / ".cache"),
                        XDG_STATE_HOME=str(self.home / ".local/state"),
                        PATH=f"{self.bin}:/usr/bin:/bin", CALL_LOG=str(self.log), TERM="xterm-256color")
        self.stub("chsh", 'echo unexpected-chsh >> "$CALL_LOG"; exit 99')

    def select_profile(self, profile):
        settings = self.home / ".config/dotfiles/settings"
        settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_text(f"profile={profile}\n")

    def stub(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/bash\n" + body + "\n")
        path.chmod(0o755)
        return path

    def run_command(self, args, env=None, cwd=ROOT):
        return subprocess.run(args, env=env or self.env, cwd=cwd, text=True,
                              capture_output=True, timeout=30, start_new_session=True)

    def run_cli(self, *args):
        return self.run_command(["/bin/bash", str(ROOT / "dotfiles"), *args])

    def library(self, script):
        return self.run_command(["/bin/bash", "-euo", "pipefail", "-c",
                                 'source "$1"; ' + script, "test", str(ROOT / "scripts/lib.sh")])

    def assert_ok(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_dry_run_never_writes_or_executes_downloads(self):
        for name in ("sudo", "curl", "git", "mise", "chezmoi"):
            self.stub(name, f'echo {name} >> "$CALL_LOG"; exit 99')
        key = self.base / "dummy-key"
        key.write_text("not a real key")
        result = self.run_command(["bash", "dotfiles", "install", "--dry-run", "--profile", "minimal",
                                   "--age-key", str(key), "--proxy", "http://user:dummy@localhost:8888"])
        self.assert_ok(result)
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertFalse(self.log.exists())
        self.assertNotIn("user:dummy", result.stdout + result.stderr)

    def test_invalid_profile_fails_before_writes(self):
        result = self.run_cli("install", "--profile", "invalid")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_preview_lists_selected_bootstrap_stages_in_order(self):
        common = ["prerequisites", "chezmoi", "config", "tools", "activate-tools", "plugins", "zsh"]
        for options, remaining in (
                (["--profile", "dev"], ["login-shell", "editor", "doctor"]),
                (["--profile", "server"], ["login-shell", "doctor"]),
                (["--profile", "minimal"], ["login-shell", "doctor"]),
                (["--profile", "minimal", "--user-only"], ["doctor"])):
            with self.subTest(options=options):
                result = self.run_cli("install", "--dry-run", *options)
                self.assert_ok(result)
                stages = [line.removeprefix("[plan] ") for line in result.stdout.splitlines()
                          if line.startswith("[plan] ") and "profile=" not in line]
                self.assertEqual(stages, common + remaining)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_saved_preferences_are_data_not_shell(self):
        settings = self.home / ".config/dotfiles/settings"
        settings.parent.mkdir(parents=True)
        settings.write_text('profile=server\nmachine_type=server\nsecrets=off\nignored=$(touch /bad)\n')
        result = self.run_cli("install", "tools", "--dry-run")
        self.assert_ok(result)
        self.assertIn("profile=server", result.stdout)

    def test_cli_rejects_invalid_combinations_before_checkout_or_writes(self):
        standalone = self.base / "dotfiles"
        shutil.copy2(ROOT / "dotfiles", standalone)
        for command in ("git", "curl", "sudo"):
            self.stub(command, 'echo unexpected >> "$CALL_LOG"; exit 99')
        for entry in (ROOT / "dotfiles", standalone):
            for args in (["update"], ["update", "config"], ["doctor", "--profile", "dev"],
                         ["install", "tools", "--user-only"], ["install", "--profile", "unknown"],
                         ["install", "plugins", "--age-key", "off"], ["install", "--unknown"],
                         ["install", "config", "tools"], ["install", "--proxy", "https://"]):
                with self.subTest(entry=entry, args=args):
                    result = self.run_command(["bash", str(entry), *args])
                    self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertFalse(self.log.exists())
        self.assertEqual(list(self.home.iterdir()), [])

    def test_bare_command_and_scoped_help_do_not_install(self):
        for args, expected in (([], "Usage: dotfiles <command>"),
                               (["install", "--help"], "--age-key"),
                               (["update", "--help"], "tools/catalog.json"),
                               (["doctor", "--help"], "Usage: dotfiles doctor")):
            result = self.run_cli(*args)
            self.assert_ok(result)
            self.assertIn(expected, result.stdout)
            if args and args[0] != "install":
                self.assertNotIn("--age-key", result.stdout)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_standalone_preview_uses_the_installed_checkout(self):
        entry = self.base / "dotfiles"
        shutil.copy2(ROOT / "dotfiles", entry)
        for name in ("git", "curl", "sudo"):
            self.stub(name, 'echo unexpected >> "$CALL_LOG"; exit 99')
        args = ["install", "--profile", "server", "--dry-run"]
        missing = self.run_command(["bash", str(entry), *args])
        self.assertEqual(missing.returncode, 2)
        self.assertIn("local checkout", missing.stderr)
        checkout = self.home / ".local/share/chezmoi"
        checkout.parent.mkdir(parents=True)
        checkout.symlink_to(ROOT, target_is_directory=True)
        local = self.run_cli(*args)
        selected = self.run_command(["bash", str(entry), *args])
        self.assert_ok(local)
        self.assert_ok(selected)
        self.assertEqual(selected.stdout, local.stdout)
        self.assertFalse(self.log.exists())

    def test_noninteractive_sudo_failure_is_not_success(self):
        self.stub("id", "echo 1000")
        self.stub("sudo", 'echo sudo >> "$CALL_LOG"; exit 1')
        self.stub("dpkg-query", "exit 1")
        result = self.run_cli("install", "--profile", "minimal", "--non-interactive")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--user-only", result.stderr)
        self.assertIn("[fail] prerequisites", result.stderr)
        self.assertIn("[skip] config", result.stderr)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_missing_terminal_fails_instead_of_waiting_for_sudo(self):
        self.stub("id", "echo 1000")
        self.stub("sudo", "exit 1")
        result = self.library("NON_INTERACTIVE=0; ensure_sudo")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Run from a terminal", result.stderr)

    def test_interactive_sudo_reads_from_controlling_terminal(self):
        self.stub("id", "echo 1000")
        self.stub("sudo", '[[ $1 == -n ]] && exit 1; [[ -t 0 ]] || exit 2; read -r answer; [[ $answer == test-input ]]')
        command = "bash -euc " + shlex.quote('source "$1"; NON_INTERACTIVE=0; ensure_sudo; echo AUTH_OK')
        command += " test " + shlex.quote(str(ROOT / "scripts/lib.sh"))
        result = subprocess.run(["script", "-qec", command, "/dev/null"], env=self.env,
                                input="test-input\n", text=True, capture_output=True,
                                start_new_session=True, timeout=10)
        self.assert_ok(result)
        self.assertIn("AUTH_OK", result.stdout)

    def test_unsupported_config_layout_fails_before_writing(self):
        self.env["XDG_CONFIG_HOME"] = str(self.home / "custom-config")
        result = self.run_cli("install")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_root_does_not_need_sudo_and_receives_proxy(self):
        self.stub("id", "echo 0")
        self.stub("sudo", 'echo WRONG_SUDO >> "$CALL_LOG"; exit 99')
        self.stub("apt-get", 'printf "%s|%s|%s" "$http_proxy" "$https_proxy" "$DEBIAN_FRONTEND" > "$CALL_LOG"')
        result = self.library('export http_proxy=http://localhost:7897 https_proxy=http://localhost:7897; as_root apt-get update')
        self.assert_ok(result)
        self.assertEqual(self.log.read_text(), "http://localhost:7897|http://localhost:7897|noninteractive")

    def test_sudo_only_forwards_proxy_allowlist(self):
        self.stub("id", "echo 1000")
        self.stub("sudo", '[[ $2 == -v ]] && exit 0; shift; exec "$@"')
        self.stub("apt-get", 'printf "%s|%s" "$http_proxy" "$DEBIAN_FRONTEND" > "$CALL_LOG"')
        result = self.library('export http_proxy=http://localhost:7897 https_proxy=http://localhost:7897; as_root apt-get update')
        self.assert_ok(result)
        self.assertEqual(self.log.read_text(), "http://localhost:7897|noninteractive")

    def test_proxy_file_reaches_download_children_without_logging_its_value(self):
        proxy_file = self.base / "proxy"
        proxy_file.write_text("http://localhost:7897")
        self.stub("mise", 'echo "$https_proxy" >> "$CALL_LOG"; exit 42')
        result = self.run_cli("install", "tools", "--proxy-file", str(proxy_file))
        self.assertEqual(result.returncode, 42)
        self.assertEqual(self.log.read_text().strip(), proxy_file.read_text())
        self.assertNotIn(proxy_file.read_text(), result.stdout + result.stderr)

    def test_corrupt_cache_is_replaced_and_reused(self):
        checksum = hashlib.sha256(b"verified artifact").hexdigest()
        cache = self.home / ".cache/dotfiles/downloads"
        cache.mkdir(parents=True)
        (cache / checksum).write_text("corrupt")
        self.stub("curl", 'echo curl >> "$CALL_LOG"; while [[ $# -gt 0 ]]; do if [[ $1 == --output ]]; then printf "verified artifact" > "$2"; exit 0; fi; shift; done; exit 1')
        self.env.update(TEST_HASH=checksum, TEST_TARGET=str(self.home / "tool"))
        script = 'download_verified https://invalid.example/test "$TEST_HASH" "$TEST_TARGET"'
        self.assert_ok(self.library(script))
        self.assert_ok(self.library(script))
        self.assertEqual((self.home / "tool").read_bytes(), b"verified artifact")
        self.assertEqual(self.log.read_text().splitlines(), ["curl"])

    def test_failed_download_preserves_existing_binary(self):
        target = self.home / "tool"
        target.write_text("old binary")
        self.env.update(TEST_HASH="0" * 64, TEST_TARGET=str(target))
        self.stub("curl", "exit 22")
        result = self.library('download_verified https://invalid.example/test "$TEST_HASH" "$TEST_TARGET"')
        self.assertEqual(result.returncode, 22)
        self.assertEqual(target.read_text(), "old binary")

    def test_tools_can_retry_after_failure(self):
        self.select_profile("minimal")
        self.stub("mise", 'if [[ "$*" == "completion zsh" ]]; then echo "#compdef mise"; exit 0; fi; '
                  '[[ "$*" == *trust* ]] && exit 0; if [[ ! -f "$CALL_LOG" ]]; then touch "$CALL_LOG"; exit 1; fi; exit 0')
        self.stub("chezmoi", 'echo "#compdef chezmoi"')
        self.assertNotEqual(self.run_cli("install", "tools", "--non-interactive").returncode, 0)
        self.assert_ok(self.run_cli("install", "tools", "--non-interactive"))

    def bootstrap_checkout(self, mise_program):
        source = self.base / "source"
        shutil.copytree(ROOT, source, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        mise = self.stub("mise", mise_program)
        binaries = self.home / ".local/bin"
        binaries.mkdir(parents=True)
        for name, executable in (("mise", mise), ("chezmoi", Path(CHEZMOI))):
            (binaries / name).symlink_to(executable)
        with (source / "scripts/bootstrap-versions.sh").open("a") as pins:
            for name in ("mise", "chezmoi"):
                digest = hashlib.sha256((binaries / name).read_bytes()).hexdigest()
                pins.write(f'\n{name.upper()}_SHA256={digest}\n')
        self.stub("curl", 'echo unexpected >> "$CALL_LOG"; exit 99')
        return source

    def installed_zinit_fixture(self, source):
        (source / "tools/zsh-plugins.lock").write_text("# No remote plugins in this fixture\n")
        manager = self.home / ".local/share/zinit/zinit.git"
        manager.mkdir(parents=True)
        (manager / "zinit.zsh").write_text("zinit() { :; }\n")

    @unittest.skipUnless(CHEZMOI, "Requires chezmoi")
    def test_bootstrap_tool_failure_preserves_active_versions_and_runs_plugins(self):
        source = self.bootstrap_checkout('''
case " $* " in
  *" install --locked ") exit "$INSTALL_EXIT" ;;
  *" completion zsh ") echo "#compdef mise" ;;
esac''')
        self.installed_zinit_fixture(source)

        # Seed only the old global tool selection so fresh shell config is observable.
        chezmoi = [CHEZMOI, "--source", str(source), "--no-tty"]
        mise_config = self.home / ".config/mise"
        self.assert_ok(self.run_command(chezmoi + ["init", "--promptDefaults"]))
        self.assert_ok(self.run_command(chezmoi + ["apply", "--parent-dirs", str(mise_config)]))
        previous = {p: p.read_bytes() for p in mise_config.iterdir() if p.is_file()}
        self.assertIn(mise_config / "config.toml", previous)
        self.assertIn(mise_config / "mise.lock", previous)
        entry = ["bash", str(source / "dotfiles"), "install", "--profile", "minimal",
                 "--user-only", "--non-interactive"]
        self.env["INSTALL_EXIT"] = "42"
        failed = self.run_command(entry)
        self.assertEqual(failed.returncode, 42, failed.stdout + failed.stderr)
        self.assertIn("[fail] tools (exit 42)", failed.stderr)
        self.assertIn("[skip] activate-tools requires tools", failed.stderr)
        self.assertIn("[ok] plugins", failed.stdout)
        self.assertTrue((self.home / ".zshrc").is_file())
        self.assertTrue((self.home / ".local/share/zinit/plugins").is_dir())
        for path, content in previous.items():
            self.assertEqual(path.read_bytes(), content)

        self.env["INSTALL_EXIT"] = "130"
        interrupted = self.run_command(entry)
        self.assertEqual(interrupted.returncode, 130)
        self.assertNotIn("[ok] plugins", interrupted.stdout)

        self.env["INSTALL_EXIT"] = "0"
        self.assert_ok(self.run_command(entry))
        self.assertEqual((mise_config / "mise.lock").read_text().rstrip(),
                         (source / "tools/profiles/minimal/mise.lock").read_text().rstrip())
        self.assertFalse(self.log.exists())

    @unittest.skipUnless(CHEZMOI, "Requires chezmoi")
    def test_failed_zsh_plugin_allows_editor_and_doctor(self):
        source = self.bootstrap_checkout('''
case " $* " in
  *completion*) echo "#compdef fixture" ;;
  *" nvim --headless "*) echo "$DOTFILES_EDITOR_PHASE" >> "$CALL_LOG" ;;
esac''')
        (source / "tools/profiles/dev/completion-downloads.tsv").write_text("")
        self.stub("dpkg-query", 'echo "install ok installed"')
        self.stub("git", 'if [[ " $* " == *" fetch "* ]]; then echo "plugin fetch failed" >&2; exit 128; fi\nexec /usr/bin/git "$@"')
        for name in ("cc", "make"):
            self.stub(name, "exit 0")
        for name in ("chsh", "sudo"):
            self.stub(name, 'echo unexpected >> "$CALL_LOG"; exit 99')
        result = self.run_command(["bash", str(source / "dotfiles"), "install", "--profile", "dev",
                                   "--non-interactive"])
        self.assertEqual(result.returncode, 128, result.stdout + result.stderr)
        self.assertIn("plugin fetch failed", result.stderr)
        self.assertIn("[skip] login-shell requires zsh", result.stderr)
        self.assertIn("[ok] editor", result.stdout)
        self.assertIn("[ok] doctor", result.stdout)
        self.assertEqual(self.log.read_text().splitlines(), ["plugins", "mason", "parsers"])

    @unittest.skipUnless(CHEZMOI, "Requires chezmoi")
    def test_login_shell_changes_only_after_a_working_zsh_login(self):
        source = self.bootstrap_checkout('if [[ "$*" == "completion zsh" ]]; then echo "#compdef mise"; fi')
        self.installed_zinit_fixture(source)
        self.stub("dpkg-query", 'echo "install ok installed"')
        self.stub("id", 'case "$1" in -u) echo 1000 ;; -un) echo deployer ;; *) exec /usr/bin/id "$@" ;; esac')
        self.stub("sudo", '[[ $* == "-n -v" ]] && exit 0; shift; exec "$@"')
        shell = self.base / "account-shell"
        shell.write_text("/bin/bash\n")
        self.env["ACCOUNT_SHELL"] = str(shell)
        self.stub("getent", '[[ $* == "passwd deployer" ]] || exit 2; '
                  'printf "deployer:x:1000:1000::%s:%s\\n" "$HOME" "$(cat "$ACCOUNT_SHELL")"')
        self.stub("chsh", '[[ $1 == -s && $2 -ef /usr/bin/zsh && $3 == deployer ]] || exit 2; '
                  'echo chsh >> "$CALL_LOG"; echo "$2" > "$ACCOUNT_SHELL"')
        command = ["bash", str(source / "dotfiles"), "install", "--profile", "minimal", "--non-interactive"]

        # An exit from .zlogin can make the new login unusable while reporting success.
        zlogin = self.home / ".zlogin"
        zlogin.write_text("exit 0\n")
        failed = self.run_command(command)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("Zsh login startup check failed", failed.stderr)
        self.assertIn("[skip] login-shell", failed.stderr)
        self.assertEqual(shell.read_text().strip(), "/bin/bash")
        self.assertFalse(self.log.exists())

        zlogin.unlink()
        self.assert_ok(self.run_command(command))
        self.assertTrue(os.path.samefile(shell.read_text().strip(), "/usr/bin/zsh"))
        self.assert_ok(self.run_command(command))
        self.assertEqual(self.log.read_text().splitlines(), ["chsh"])

    def test_failed_completion_preserves_previous_file(self):
        target = self.home / "_example"
        target.write_text("old completion")
        self.env["COMPLETION_TARGET"] = str(target)
        for command in ("false", "true"):
            result = self.library('generate_completion "$COMPLETION_TARGET" ' + command)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(target.read_text(), "old completion")

    @unittest.skipUnless(CHEZMOI, "Requires chezmoi")
    def test_tools_activate_versions_and_doctor_detects_stale_config(self):
        self.select_profile("minimal")
        source = self.base / "source"
        shutil.copytree(ROOT, source, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        self.stub("chezmoi", "exec " + shlex.quote(CHEZMOI) + ' "$@"')
        self.stub("mise", 'echo mise >> "$CALL_LOG"; if [[ "$*" == "completion zsh" ]]; then echo "#compdef mise"; fi')
        self.stub("tmux", "exit 0")
        cli = ["bash", str(source / "dotfiles")]
        self.assert_ok(self.run_command(cli + ["install", "tools", "--non-interactive"]))
        self.assertFalse((self.home / ".zshrc").exists())
        self.assert_ok(self.run_command(cli + ["doctor"]))
        # A private backup shell and a regular login can have different umasks.
        # Neither that difference nor restrictive config modes makes tools stale.
        configs = [self.home / ".config/mise" / name for name in ("config.toml", "mise.lock")]
        for mode, mask in ((0o644, "077"), (0o600, "022"), (0o644, "022")):
            for config in configs:
                config.chmod(mode)
            self.assert_ok(self.run_command(
                ["bash", "-c", 'umask "$1"; shift; exec "$@"', "test", mask, *cli, "doctor"]))
            self.assertTrue(all(config.stat().st_mode & 0o777 == mode for config in configs))
        manifest = source / "tools/profiles/minimal/mise.toml"
        old = manifest.read_text()
        manifest.write_text(old.replace('"0.72.0"', '"0.72.1"'))
        stale = self.run_command(cli + ["doctor"])
        self.assertNotEqual(stale.returncode, 0)
        self.assertIn("Active mise configuration differs", stale.stderr)
        self.assert_ok(self.run_command(cli + ["install", "tools", "--non-interactive"]))
        self.assertIn('"0.72.1"', (self.home / ".config/mise/config.toml").read_text())
        self.assert_ok(self.run_command(cli + ["doctor"]))
        lock = self.home / ".config/mise/mise.lock"
        lock.write_text(lock.read_text() + "# local change\n")
        self.assertNotEqual(self.run_command(cli + ["doctor"]).returncode, 0)
        lock.unlink()
        missing = self.run_command(cli + ["doctor"])
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("Cannot check active mise configuration", missing.stderr)

    def test_zsh_update_preserves_lock_if_a_remote_fails(self):
        lock = self.base / "plugins.lock"
        original = "# plugins\none test/one " + "0" * 40 + " one.zsh\ntwo test/two " + "0" * 40 + " two.zsh\n"
        lock.write_text(original)
        self.stub("git", 'if [[ ${FAIL_SECOND:-0} == 1 && "$*" == *"/two.git"* ]]; then echo "transport failed" >&2; exit 128; fi; '
                  + "printf '%s\\tHEAD\\n' " + "a" * 40)
        command = ["python3", str(ROOT / "scripts/update-zsh-lock.py"), str(lock)]
        self.env["FAIL_SECOND"] = "1"
        failed = self.run_command(command)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("transport failed", failed.stderr)
        self.assertEqual(lock.read_text(), original)
        self.env["FAIL_SECOND"] = "0"
        self.assert_ok(self.run_command(command))
        self.assertEqual(lock.read_text(), original.replace("0" * 40, "a" * 40))

    def test_tool_update_publishes_all_profiles_only_after_resolution(self):
        source = self.base / "source"
        shutil.copytree(ROOT, source, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        self.select_profile("minimal")
        self.stub("chezmoi", 'echo "#compdef chezmoi"')
        self.stub("mise", '''
if [[ "$*" == "completion zsh" ]]; then echo "#compdef mise"; fi
if [[ " $* " == *" lock --platform "* ]]; then
    printf '# resolved\\n' > "$2/mise.lock"
    if [[ $2 == */server && $FAIL_LOCK == 1 ]]; then exit 42; fi
fi''')
        catalog_path = source / "tools/catalog.json"
        catalog = json.loads(catalog_path.read_text())
        catalog["tools"]["aqua:junegunn/fzf"]["version"] = "0.99.0"
        catalog_path.write_text(json.dumps(catalog))
        profiles = source / "tools/profiles"
        before = {p: p.read_bytes() for p in profiles.glob("*/*")}
        command = ["bash", str(source / "dotfiles"), "update", "tools"]
        self.env["FAIL_LOCK"] = "1"
        failed = self.run_command(command)
        self.assertEqual(failed.returncode, 42, failed.stderr)
        self.assertTrue(all(p.read_bytes() == old for p, old in before.items()))
        self.env["FAIL_LOCK"] = "0"
        self.assert_ok(self.run_command(command))
        for profile in profiles.iterdir():
            self.assertIn("0.99.0", (profile / "mise.toml").read_text())
            self.assertEqual((profile / "mise.lock").read_text(), "# resolved\n")
        self.assertEqual(list((source / "tools").glob(".locks.*")), [])

    @unittest.skipUnless(CHEZMOI and MISE, "Requires chezmoi and mise")
    def test_node_project_version_files_override_global_version(self):
        self.env.update(DOTFILES_PROFILE="dev", DOTFILES_SECRETS="off",
                        MISE_OFFLINE="1", MISE_AUTO_INSTALL="0",
                        MISE_SYSTEM_CONFIG_FILE=str(ROOT / "tools/empty.toml"))
        self.assert_ok(self.chezmoi("init", "--promptDefaults"))
        self.assert_ok(self.chezmoi("apply"))
        global_version = json.loads((ROOT / "tools/catalog.json").read_text())["tools"]["node"]["version"]
        for filename, version in ((".nvmrc", "20.0.0"), (".node-version", "22.0.0")):
            project = self.home / filename[1:]
            project.mkdir()
            path = project / filename
            path.write_text(version + "\n")
            result = self.run_command([MISE, "current", "node"], cwd=project)
            self.assert_ok(result)
            self.assertEqual(result.stdout.strip(), version)
            path.unlink()
            result = self.run_command([MISE, "current", "node"], cwd=project)
            self.assert_ok(result)
            self.assertEqual(result.stdout.strip(), global_version)

    def test_invalid_new_key_preserves_old_key(self):
        self.stub("chezmoi", "exit 1")
        old = self.home / ".config/chezmoi/key.txt"
        old.parent.mkdir(parents=True)
        old.write_text("old-key")
        new = self.base / "new-key"
        new.write_text("bad-key")
        result = self.run_cli("install", "config", "--non-interactive", "--age-key", str(new))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(old.read_text(), "old-key")

    def test_explicit_key_replaces_existing_key_after_validation(self):
        self.stub("chezmoi", "exit 0")
        old = self.home / ".config/chezmoi/key.txt"
        old.parent.mkdir(parents=True)
        old.write_text("old-key")
        new = self.base / "new-key"
        new.write_text("new-key")
        self.assert_ok(self.run_cli("install", "config", "--non-interactive", "--age-key", str(new)))
        self.assertEqual(old.read_text(), "new-key")
        self.assertEqual(old.stat().st_mode & 0o777, 0o600)

    def test_wsl_dependencies_follow_the_running_kernel(self):
        self.env["INSTALLED"] = str(self.base / "packages-ready")
        self.stub("dpkg-query", '[[ $3 == xclip && ! -f $INSTALLED ]] && exit 1; echo "install ok installed"')
        self.stub("apt-get", 'echo "$*" >> "$CALL_LOG"; touch "$INSTALLED"')
        self.stub("id", '[[ $1 == -u ]] && { echo 0; exit; }; exec /usr/bin/id "$@"')
        self.stub("uname", '[[ $1 == -r ]] && { echo "$TEST_KERNEL"; exit; }; exec /usr/bin/uname "$@"')
        for kernel, expects_xclip in (("6.8.0-generic", False), ("6.6.0-microsoft-standard-WSL2", True)):
            with self.subTest(kernel=kernel):
                self.env["TEST_KERNEL"] = kernel
                # Stop after prerequisite resolution, before any downloads.
                self.stub("curl", "exit 130")
                result = self.run_cli("install", "--profile", "minimal", "--non-interactive")
                self.assertEqual(result.returncode, 130, result.stdout + result.stderr)
                calls = self.log.read_text() if self.log.exists() else ""
                self.assertEqual("xclip" in calls, expects_xclip)

    def chezmoi(self, *args):
        return self.run_command([CHEZMOI, "--source", str(ROOT), "--destination", str(self.home),
                                 "--config", str(self.home / ".config/chezmoi/chezmoi.toml"),
                                 "--persistent-state", str(self.base / "state.db"), "--no-tty", *args])

    @unittest.skipUnless(CHEZMOI, "Set CHEZMOI_TEST_BIN or install chezmoi for template integration tests")
    def test_all_profiles_render_without_keys_or_install_hooks(self):
        for profile in ("minimal", "server", "dev"):
            with self.subTest(profile=profile):
                self.env.update(DOTFILES_PROFILE=profile, DOTFILES_SECRETS="off")
                self.assert_ok(self.chezmoi("init", "--promptDefaults"))
                cfg = (self.home / ".config/chezmoi/chezmoi.toml").read_text()
                self.assertIn(f'profile = "{profile}"', cfg)
                self.assertNotIn('encryption = "age"', cfg)
                self.assert_ok(self.chezmoi("apply", "--dry-run"))
                encrypted = self.chezmoi("managed", "--include", "encrypted")
                self.assert_ok(encrypted)
                self.assertEqual(encrypted.stdout.strip(), "")
                managed = self.chezmoi("managed", "--include", "scripts")
                self.assert_ok(managed)
                self.assertEqual(managed.stdout.strip(), "")

    @unittest.skipUnless(CHEZMOI, "Requires chezmoi")
    def test_sync_preserves_unmanaged_files_and_shell_never_downloads(self):
        directory = self.home / ".config/example-app"
        directory.mkdir(parents=True)
        (directory / "sentinel").write_text("keep")
        self.env.update(DOTFILES_PROFILE="minimal", DOTFILES_SECRETS="off")
        self.assert_ok(self.chezmoi("init", "--promptDefaults"))
        self.assert_ok(self.chezmoi("apply"))
        self.assert_ok(self.chezmoi("apply"))
        self.assertEqual((directory / "sentinel").read_text(), "keep")
        for name in ("git", "curl", "wget", "sudo"):
            self.stub(name, f'echo {name} >> "$CALL_LOG"; exit 99')
        result = self.run_command(["/usr/bin/zsh", "-ic", "exit"])
        self.assert_ok(result)
        self.assertFalse(self.log.exists())
        self.assertFalse((self.home / "scripts").exists())
        self.assertFalse((self.home / "tools").exists())
        self.assertFalse((self.home / "dotfiles").exists())
        self.assertTrue((self.home / ".local/bin/dotfiles").is_file())

    @unittest.skipUnless(CHEZMOI, "Requires chezmoi")
    def test_config_conflict_in_noninteractive_mode_is_preserved(self):
        self.stub("chezmoi", "exec " + shlex.quote(CHEZMOI) + ' "$@"')
        self.select_profile("minimal")
        self.assert_ok(self.run_cli("install", "config", "--non-interactive"))
        target = self.home / ".zshrc"
        target.write_text("# local changes\n")
        result = self.run_cli("install", "config", "--non-interactive")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(target.read_text(), "# local changes\n")

    @unittest.skipUnless(CHEZMOI, "Requires chezmoi")
    def test_secrets_off_does_not_source_existing_private_config(self):
        self.env.update(DOTFILES_PROFILE="minimal", DOTFILES_SECRETS="off")
        self.assert_ok(self.chezmoi("init", "--promptDefaults"))
        self.assert_ok(self.chezmoi("apply"))
        private = self.home / ".config/zsh/proxy.private.zsh"
        private.write_text('echo PRIVATE_LOADED >> "$CALL_LOG"\nPROXY_URL=http://localhost:7897\n')
        self.run_command(["zsh", "-ic", "proxy on"])
        self.assertFalse(self.log.exists())
        self.assertTrue(private.exists())

    @unittest.skipUnless(CHEZMOI, "Requires chezmoi")
    def test_proxy_url_precedence_and_redacted_status(self):
        template = (ROOT / "dot_config/zsh/proxy.zsh.tmpl").read_text()
        result = self.chezmoi("--override-data", json.dumps({"secrets": "age"}),
                              "execute-template", template)
        self.assert_ok(result)
        rendered = self.base / "proxy.zsh"
        rendered.write_text(result.stdout)
        self.env["PROXY_SCRIPT"] = str(rendered)
        for command in ("ip", "dig", "curl"):
            self.stub(command, 'echo WRONG_LOOKUP >> "$CALL_LOG"; exit 99')
        private = self.home / ".config/zsh/proxy.private.zsh"
        private.parent.mkdir(parents=True)
        private.write_text("PROXY_URL='http://192.0.2.10:7897'\n")
        local = self.home / ".config/dotfiles/proxy"
        local.parent.mkdir(parents=True)
        for use_file, argument, expected in (
                (False, "", "http://192.0.2.10:7897"),
                (True, "", "http://127.0.0.1:7890"),
                (True, "http://192.0.2.20:8888", "http://192.0.2.20:8888")):
            if use_file:
                # URL files may have no trailing newline.
                local.write_text("http://127.0.0.1:7890")
            self.env["TEST_PROXY_URL"] = argument
            result = self.run_command(["zsh", "-fc", 'source "$PROXY_SCRIPT"; proxy on "$TEST_PROXY_URL"; print -r -- "$https_proxy"'])
            self.assert_ok(result)
            self.assertIn(expected, result.stdout)
            self.assertFalse(self.log.exists())
        self.env["TEST_PROXY_URL"] = "http://fixture-user:fixture-value@localhost:7897/secret-path"
        result = self.run_command(["zsh", "-fc", 'source "$PROXY_SCRIPT"; '
                                   'proxy on "$TEST_PROXY_URL"; '
                                   'proxy status; proxy off; test -z "${https_proxy:-}${NO_PROXY:-}"'])
        self.assert_ok(result)
        self.assertIn("localhost:7897", result.stdout)
        for hidden in ("fixture-user", "fixture-value", "secret-path"):
            self.assertNotIn(hidden, result.stdout)

    @unittest.skipUnless(CHEZMOI, "Requires chezmoi")
    def test_proxy_auto_is_local_persistent_and_preserves_session_overrides(self):
        self.env.update(DOTFILES_PROFILE="minimal", DOTFILES_SECRETS="off", ZDOTDIR=str(self.home))
        self.assert_ok(self.chezmoi("init", "--promptDefaults"))
        self.assert_ok(self.chezmoi("apply"))
        directory = self.home / ".config/dotfiles"
        flag = directory / "proxy-auto"
        url = "http://fixture-user:fixture-secret@127.0.0.1:7897/fixture-path"
        (directory / "proxy").write_text(url + "\n")
        self.env["TEST_PROXY_URL"] = url
        for command in ("ip", "timeout", "curl", "wget"):
            self.stub(command, 'echo unexpected-network >> "$CALL_LOG"; exit 99')

        def shell(script, env=None):
            result = self.run_command(["zsh", "-ic", script], env=env)
            self.assert_ok(result)
            for hidden in ("fixture-user", "fixture-secret", "fixture-path"):
                self.assertNotIn(hidden, result.stdout + result.stderr)
            return result

        self.assertIn("Proxy autostart: off", shell('proxy auto; [[ -z $https_proxy ]]').stdout)
        self.assertFalse(flag.exists())
        shell('umask 0022; test_umask=$(umask); proxy auto on; [[ $(umask) == $test_umask && -z $https_proxy ]]')
        self.assertEqual(flag.read_text(), "on\n")
        self.assertEqual(flag.stat().st_mode & 0o777, 0o600)
        self.assertIn("Proxy autostart: on", shell('[[ $https_proxy == $TEST_PROXY_URL ]] && proxy auto status').stdout)
        shell('proxy off; [[ -z $https_proxy ]]')
        self.assertEqual(flag.read_text(), "on\n")
        shell('[[ $https_proxy == $TEST_PROXY_URL ]]')

        inherited = dict(self.env, HTTPS_PROXY="http://127.0.0.1:8888", NO_PROXY="example.test")
        shell('[[ $HTTPS_PROXY == http://127.0.0.1:8888 && -z $https_proxy && $NO_PROXY == example.test ]]',
              env=inherited)
        self.assert_ok(self.run_command(["zsh", "-c", '[[ -z $https_proxy ]]']))

        # Per-machine startup scripts still have the final say.
        local = self.home / ".config/zsh/local.zsh"
        local.write_text('proxy off >/dev/null\n')
        shell('[[ -z $https_proxy ]]')
        local.unlink()
        for state in ("on", "off"):
            shell(f'proxy auto {state}; [[ $https_proxy == $TEST_PROXY_URL ]]')
            self.assertEqual(flag.read_text(), state + "\n")
            self.assert_ok(self.chezmoi("apply"))
            self.assertEqual(flag.read_text(), state + "\n")
            diff = self.chezmoi("diff")
            self.assert_ok(diff)
            self.assertEqual(diff.stdout, "")
        self.assertIn("Proxy autostart: off", shell('proxy auto status; [[ -z $https_proxy ]]').stdout)
        self.assertFalse(self.log.exists())
        self.assertEqual(list(directory.glob(".proxy-auto.*")), [])

    @unittest.skipUnless(CHEZMOI, "Requires chezmoi")
    def test_proxy_auto_rejects_bad_arguments_and_missing_proxy_does_not_break_startup(self):
        self.env.update(DOTFILES_PROFILE="minimal", DOTFILES_SECRETS="off", ZDOTDIR=str(self.home))
        self.assert_ok(self.chezmoi("init", "--promptDefaults"))
        self.assert_ok(self.chezmoi("apply"))
        flag = self.home / ".config/dotfiles/proxy-auto"
        # A malformed local preference is data, never executable shell code.
        invalid = 'on\ntouch "$CALL_LOG"\n'
        flag.write_text(invalid)
        for args in ("auto status", "auto", "auto invalid", "auto on extra"):
            result = self.run_command(["zsh", "-ic", f"proxy {args}"])
            self.assertEqual(result.returncode, 2 if args in ("auto invalid", "auto on extra") else 0)
            self.assertEqual(flag.read_text(), invalid)
            self.assertFalse(self.log.exists())
        self.assertIn("Proxy autostart: off", self.run_command(["zsh", "-ic", "proxy auto status"]).stdout)

        # WSL fallback is bounded and offline in this fixture.
        for command in ("ip", "timeout"):
            self.stub(command, "exit 1")
        flag.write_text("on\n")
        result = self.run_command(["zsh", "-ic", '[[ -z $https_proxy ]] && print SHELL_READY'])
        self.assert_ok(result)
        self.assertIn("SHELL_READY", result.stdout)
        self.assertIn("No usable proxy", result.stderr)
        self.assertEqual(flag.read_text(), "on\n")

        # A failed save preserves the previous setting and removes its temp file.
        self.stub("mv", "exit 1")
        result = self.run_command(["zsh", "-ic", "proxy auto off"])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(flag.read_text(), "on\n")
        self.assertEqual(list(flag.parent.glob(".proxy-auto.*")), [])

    def test_zoxide_cache_reuses_output_and_invalidates_on_path_change(self):
        self.stub("zoxide", 'echo generated >> "$CALL_LOG"; echo "typeset -g ZOXIDE_FIXTURE=loaded"')
        self.env["PLUGIN_SCRIPT"] = str(ROOT / "dot_config/zsh/plugins.zsh")
        command = ["zsh", "-fc", 'source "$PLUGIN_SCRIPT"; test "$ZOXIDE_FIXTURE" = loaded']
        self.assert_ok(self.run_command(command))
        self.assert_ok(self.run_command(command))
        self.assertEqual(self.log.read_text().splitlines(), ["generated"])
        alternate = self.base / "new-bin"
        alternate.mkdir()
        shutil.copy2(self.bin / "zoxide", alternate / "zoxide")
        os.utime(alternate / "zoxide", (1, 1))
        self.env["PATH"] = str(alternate) + ":" + self.env["PATH"]
        self.assert_ok(self.run_command(command))
        self.assertEqual(self.log.read_text().splitlines(), ["generated", "generated"])

    @unittest.skipUnless(CHEZMOI, "Requires chezmoi")
    def test_command_wrapper_handles_spaces_and_quotes_in_source(self):
        source = self.base / "a quoted ' checkout"
        shutil.copytree(ROOT, source, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        self.env.update(DOTFILES_PROFILE="minimal", DOTFILES_SECRETS="off")
        self.assert_ok(self.chezmoi("--source", str(source), "init", "--promptDefaults"))
        self.assert_ok(self.chezmoi("--source", str(source), "apply"))
        self.assert_ok(self.run_command([str(self.home / ".local/bin/dotfiles"), "install", "--dry-run"]))

if __name__ == "__main__":
    unittest.main()
