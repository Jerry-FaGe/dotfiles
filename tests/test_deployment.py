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

    def stub(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/bash\n" + body + "\n")
        path.chmod(0o755)
        return path

    def run_command(self, args, env=None, cwd=ROOT):
        return subprocess.run(args, env=env or self.env, cwd=cwd, text=True,
                              capture_output=True, timeout=30, start_new_session=True)

    def run_cli(self, *args):
        return self.run_command(["/bin/bash", str(ROOT / "scripts/dotfiles"), *args])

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
        result = self.run_command(["bash", "install.sh", "--dry-run", "--profile", "minimal",
                                   "--age-key-file", str(key), "--proxy", "http://user:dummy@localhost:8888"])
        self.assert_ok(result)
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertFalse(self.log.exists())
        self.assertNotIn("user:dummy", result.stdout + result.stderr)

    def test_invalid_profile_fails_before_writes(self):
        result = self.run_cli("bootstrap", "--profile", "invalid")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_dev_prepares_lazyvim_by_default_and_can_opt_out(self):
        default = self.run_cli("bootstrap", "--profile", "dev", "--dry-run")
        self.assert_ok(default)
        self.assertIn("LazyVim preparation: enabled", default.stdout)
        skipped = self.run_cli("bootstrap", "--profile", "dev", "--skip-editor", "--dry-run")
        self.assert_ok(skipped)
        self.assertIn("LazyVim preparation: skipped", skipped.stdout)
        server = self.run_cli("bootstrap", "--profile", "server", "--dry-run")
        self.assert_ok(server)
        self.assertIn("LazyVim preparation: skipped", server.stdout)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_saved_preferences_are_data_not_shell(self):
        settings = self.home / ".config/dotfiles/settings"
        settings.parent.mkdir(parents=True)
        settings.write_text('profile=server\nmachine_type=server\nsecrets=off\nignored=$(touch /bad)\n')
        result = self.run_cli("tools", "--dry-run")
        self.assert_ok(result)
        self.assertIn("profile=server", result.stdout)

    def test_legacy_environment_and_explicit_arguments(self):
        self.env.update(CHEZMOI_MACHINE_TYPE="desktop", CHEZMOI_AGE_KEY_PATH="/tmp/test-key")
        result = self.run_cli("bootstrap", "--dry-run")
        self.assert_ok(result)
        self.assertIn("machine=desktop", result.stdout)
        result = self.run_cli("bootstrap", "--dry-run", "--machine-type", "wsl")
        self.assert_ok(result)
        self.assertIn("machine=wsl", result.stdout)

    @unittest.skipUnless(CHEZMOI, "Requires chezmoi")
    def test_no_apply_initializes_only_and_allows_pending_identity(self):
        bindir = self.home / ".local/bin"
        bindir.mkdir(parents=True)
        (bindir / "chezmoi").symlink_to(CHEZMOI)
        (bindir / "mise").symlink_to(self.stub("mise", 'echo WRONG_MISE >> "$CALL_LOG"; exit 99'))
        self.stub("sha256sum", "exit 0")
        for command in ("sudo", "apt-get", "curl"):
            self.stub(command, 'echo WRONG_INSTALL >> "$CALL_LOG"; exit 99')
        self.assert_ok(self.run_command(["bash", "install.sh", "--no-apply", "--secrets", "age", "--non-interactive"]))
        self.assertTrue((self.home / ".config/chezmoi/chezmoi.toml").exists())
        self.assertIn("secrets=age", (self.home / ".config/dotfiles/settings").read_text())
        for name in (".zshrc", ".config/nvim", ".config/mise"):
            self.assertFalse((self.home / name).exists())
        self.assertFalse(self.log.exists())

    def test_noninteractive_sudo_failure_is_not_success(self):
        self.stub("id", "echo 1000")
        self.stub("sudo", 'echo sudo >> "$CALL_LOG"; exit 1')
        result = self.library("NON_INTERACTIVE=1; ensure_sudo; echo WRONG_SUCCESS")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("WRONG_SUCCESS", result.stdout)
        self.assertIn("--user-only", result.stderr)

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
        result = self.run_cli("bootstrap")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_root_does_not_need_sudo_and_receives_proxy(self):
        self.stub("id", "echo 0")
        self.stub("sudo", 'echo WRONG_SUDO >> "$CALL_LOG"; exit 99')
        self.stub("apt-get", 'printf "%s|%s|%s" "$http_proxy" "$https_proxy" "$DEBIAN_FRONTEND" > "$CALL_LOG"')
        result = self.library('PROXY_URL=http://localhost:7897; configure_proxy; as_root apt-get update')
        self.assert_ok(result)
        self.assertEqual(self.log.read_text(), "http://localhost:7897|http://localhost:7897|noninteractive")

    def test_sudo_only_forwards_proxy_allowlist(self):
        self.stub("id", "echo 1000")
        self.stub("sudo", '[[ $2 == -v ]] && exit 0; shift; exec "$@"')
        self.stub("apt-get", 'printf "%s|%s" "$http_proxy" "$DEBIAN_FRONTEND" > "$CALL_LOG"')
        result = self.library('PROXY_URL=http://localhost:7897; configure_proxy; as_root apt-get update')
        self.assert_ok(result)
        self.assertEqual(self.log.read_text(), "http://localhost:7897|noninteractive")

    def test_no_proxy_clears_inherited_proxy(self):
        self.env.update(HTTPS_PROXY="http://localhost:1", http_proxy="http://localhost:1")
        result = self.library('NO_PROXY_REQUESTED=1; configure_proxy; test -z "${HTTPS_PROXY:-}${http_proxy:-}"')
        self.assert_ok(result)

    def test_proxy_file_without_final_newline(self):
        path = self.base / "proxy"
        path.write_text("http://localhost:7897")
        self.env["PROXY_FILE"] = str(path)
        result = self.library('configure_proxy; test "$https_proxy" = http://localhost:7897')
        self.assert_ok(result)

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
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(target.read_text(), "old binary")

    def test_tools_can_retry_after_failure(self):
        self.stub("mise", '[[ "$*" == *trust* ]] && exit 0; if [[ ! -f "$CALL_LOG" ]]; then touch "$CALL_LOG"; exit 1; fi; exit 0')
        self.stub("chezmoi", 'echo "#compdef chezmoi"')
        self.assertNotEqual(self.run_cli("tools", "--profile", "minimal", "--non-interactive").returncode, 0)
        self.assert_ok(self.run_cli("tools", "--profile", "minimal", "--non-interactive"))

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
        source = self.base / "source"
        shutil.copytree(ROOT, source, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        self.stub("chezmoi", "exec " + shlex.quote(CHEZMOI) + ' "$@"')
        self.stub("mise", 'echo mise >> "$CALL_LOG"')
        self.stub("tmux", "exit 0")
        cli = ["bash", str(source / "scripts/dotfiles")]
        self.assert_ok(self.run_command(cli + ["tools", "--profile", "minimal", "--non-interactive"]))
        self.assertFalse((self.home / ".zshrc").exists())
        self.assert_ok(self.run_command(cli + ["doctor", "--non-interactive"]))
        manifest = source / "tools/profiles/minimal/mise.toml"
        old = manifest.read_text()
        manifest.write_text(old.replace('"0.72.0"', '"0.72.1"'))
        stale = self.run_command(cli + ["doctor", "--non-interactive"])
        self.assertNotEqual(stale.returncode, 0)
        self.assertIn("Active mise configuration differs", stale.stderr)
        self.assert_ok(self.run_command(cli + ["tools", "--non-interactive"]))
        self.assertIn('"0.72.1"', (self.home / ".config/mise/config.toml").read_text())
        self.assert_ok(self.run_command(cli + ["doctor", "--non-interactive"]))

    def test_zsh_update_preserves_lock_if_a_remote_fails(self):
        lock = self.base / "plugins.lock"
        original = "# plugins\none test/one " + "0" * 40 + " one.zsh\ntwo test/two " + "0" * 40 + " two.zsh\n"
        lock.write_text(original)
        self.stub("git", 'if [[ ${FAIL_SECOND:-0} == 1 && "$*" == *"/two.git"* ]]; then exit 128; fi; '
                  + "printf '%s\\tHEAD\\n' " + "a" * 40)
        command = ["python3", str(ROOT / "scripts/update-zsh-lock.py"), str(lock)]
        self.env["FAIL_SECOND"] = "1"
        self.assertNotEqual(self.run_command(command).returncode, 0)
        self.assertEqual(lock.read_text(), original)
        self.env["FAIL_SECOND"] = "0"
        self.assert_ok(self.run_command(command))
        self.assertEqual(lock.read_text(), original.replace("0" * 40, "a" * 40))

    @unittest.skipUnless(CHEZMOI and MISE, "Requires chezmoi and mise")
    def test_node_project_version_files_override_global_version(self):
        self.env.update(DOTFILES_PROFILE="dev", DOTFILES_MACHINE_TYPE="server", DOTFILES_SECRETS="off",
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
        result = self.run_cli("sync", "--non-interactive", "--age-key-file", str(new))
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(old.read_text(), "old-key")

    def test_explicit_key_replaces_existing_key_after_validation(self):
        self.stub("chezmoi", "exit 0")
        old = self.home / ".config/chezmoi/key.txt"
        old.parent.mkdir(parents=True)
        old.write_text("old-key")
        new = self.base / "new-key"
        new.write_text("new-key")
        self.assert_ok(self.run_cli("sync", "--non-interactive", "--age-key-file", str(new)))
        self.assertEqual(old.read_text(), "new-key")
        self.assertEqual(old.stat().st_mode & 0o777, 0o600)

    def chezmoi(self, *args):
        return self.run_command([CHEZMOI, "--source", str(ROOT), "--destination", str(self.home),
                                 "--config", str(self.home / ".config/chezmoi/chezmoi.toml"),
                                 "--persistent-state", str(self.base / "state.db"), "--no-tty", *args])

    @unittest.skipUnless(CHEZMOI, "Set CHEZMOI_TEST_BIN or install chezmoi for template integration tests")
    def test_all_profiles_render_without_keys_or_install_hooks(self):
        for profile in ("minimal", "server", "dev"):
            for machine in ("wsl", "server", "desktop"):
                with self.subTest(profile=profile, machine=machine):
                    self.env.update(DOTFILES_PROFILE=profile, DOTFILES_MACHINE_TYPE=machine, DOTFILES_SECRETS="off")
                    self.assert_ok(self.chezmoi("init", "--promptDefaults"))
                    cfg = (self.home / ".config/chezmoi/chezmoi.toml").read_text()
                    self.assertIn(f'machine_type = "{machine}"', cfg)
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
    def test_sync_preserves_old_directories_and_shell_never_downloads(self):
        for name in (".nvm", ".config/sheldon", ".config/lsd"):
            directory = self.home / name
            directory.mkdir(parents=True)
            (directory / "sentinel").write_text("keep")
        self.env.update(DOTFILES_PROFILE="minimal", DOTFILES_MACHINE_TYPE="server", DOTFILES_SECRETS="off")
        self.assert_ok(self.chezmoi("init", "--promptDefaults"))
        self.assert_ok(self.chezmoi("apply"))
        self.assert_ok(self.chezmoi("apply"))
        for name in (".nvm", ".config/sheldon", ".config/lsd"):
            self.assertEqual((self.home / name / "sentinel").read_text(), "keep")
        for name in ("git", "curl", "wget", "sudo"):
            self.stub(name, f'echo {name} >> "$CALL_LOG"; exit 99')
        result = self.run_command(["/usr/bin/zsh", "-ic", "exit"])
        self.assert_ok(result)
        self.assertFalse(self.log.exists())
        self.assertFalse((self.home / "scripts").exists())
        self.assertFalse((self.home / "tools").exists())

    @unittest.skipUnless(CHEZMOI, "Requires chezmoi")
    def test_config_conflict_in_noninteractive_mode_is_preserved(self):
        self.stub("chezmoi", "exec " + shlex.quote(CHEZMOI) + ' "$@"')
        self.assert_ok(self.run_cli("sync", "--non-interactive", "--profile", "minimal"))
        target = self.home / ".zshrc"
        target.write_text("# local changes\n")
        result = self.run_cli("sync", "--non-interactive")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(target.read_text(), "# local changes\n")

    @unittest.skipUnless(CHEZMOI, "Requires chezmoi")
    def test_secrets_off_does_not_source_existing_private_config(self):
        self.env.update(DOTFILES_PROFILE="minimal", DOTFILES_MACHINE_TYPE="server", DOTFILES_SECRETS="off")
        self.assert_ok(self.chezmoi("init", "--promptDefaults"))
        self.assert_ok(self.chezmoi("apply"))
        private = self.home / ".config/zsh/proxy.private.zsh"
        private.write_text('echo PRIVATE_LOADED >> "$CALL_LOG"\nPROXY_URL=http://localhost:7897\n')
        self.run_command(["zsh", "-ic", "proxy-on"])
        self.assertFalse(self.log.exists())
        self.assertTrue(private.exists())

    @unittest.skipUnless(CHEZMOI, "Requires chezmoi")
    def test_proxy_detects_local_and_nat_hosts_but_preserves_explicit_url(self):
        template = (ROOT / "dot_config/zsh/proxy.zsh.tmpl").read_text()
        result = self.chezmoi("--override-data", json.dumps({"machine_type": "server", "secrets": "age"}),
                              "execute-template", template)
        self.assert_ok(result)
        rendered = self.base / "proxy.zsh"
        rendered.write_text(result.stdout)
        self.env["PROXY_SCRIPT"] = str(rendered)
        self.stub("ip", 'echo "2: eth0 inet 192.0.2.10/24 scope global eth0"')
        self.stub("dig", 'echo dig >> "$CALL_LOG"; echo 198.51.100.20')
        private = self.home / ".config/zsh/proxy.private.zsh"
        private.parent.mkdir(parents=True)
        for host, expected in (("192.0.2.10", "127.0.0.1"), ("198.51.100.20", "127.0.0.1"),
                               ("203.0.113.30", "203.0.113.30")):
            private.write_text(f"PROXY_SERVER_IP={host}\nPROXY_PORT=7897\n")
            result = self.run_command(["zsh", "-fc", 'source "$PROXY_SCRIPT"; proxy-on; print -r -- "$https_proxy"'])
            self.assert_ok(result)
            self.assertIn(f"http://{expected}:7897", result.stdout)
        self.log.unlink()
        result = self.run_command(["zsh", "-fc", 'source "$PROXY_SCRIPT"; proxy-on http://192.0.2.10:8888; print -r -- "$https_proxy"'])
        self.assert_ok(result)
        self.assertIn("http://192.0.2.10:8888", result.stdout)
        self.assertFalse(self.log.exists())
        self.env["TEST_PROXY_URL"] = "http://fixture-user:fixture-value@localhost:7897/secret-path"
        result = self.run_command(["zsh", "-fc", 'source "$PROXY_SCRIPT"; '
                                   'proxy-on "$TEST_PROXY_URL"; '
                                   'proxy-status; proxy-off; test -z "${https_proxy:-}${NO_PROXY:-}"'])
        self.assert_ok(result)
        self.assertIn("localhost:7897", result.stdout)
        for hidden in ("fixture-user", "fixture-value", "secret-path"):
            self.assertNotIn(hidden, result.stdout)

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
        self.env.update(DOTFILES_PROFILE="minimal", DOTFILES_MACHINE_TYPE="server", DOTFILES_SECRETS="off")
        self.assert_ok(self.chezmoi("--source", str(source), "init", "--promptDefaults"))
        self.assert_ok(self.chezmoi("--source", str(source), "apply"))
        self.assert_ok(self.run_command([str(self.home / ".local/bin/dotfiles"), "doctor", "--dry-run"]))

    @unittest.skipUnless(CHEZMOI, "Requires chezmoi")
    def test_custom_identity_path_survives_reinit(self):
        identity = str(self.home / "private keys/identity.txt")
        self.env.update(DOTFILES_PROFILE="minimal", DOTFILES_MACHINE_TYPE="server", DOTFILES_SECRETS="age", DOTFILES_AGE_KEY_PATH=identity)
        self.assert_ok(self.chezmoi("init", "--promptDefaults"))
        self.assertIn(f'identity = "{identity}"', (self.home / ".config/chezmoi/chezmoi.toml").read_text())
        for key in ("DOTFILES_SECRETS", "DOTFILES_AGE_KEY_PATH"):
            self.env.pop(key)
        self.assert_ok(self.chezmoi("init", "--promptDefaults"))
        self.assertIn(f'identity = "{identity}"', (self.home / ".config/chezmoi/chezmoi.toml").read_text())


if __name__ == "__main__":
    unittest.main()
