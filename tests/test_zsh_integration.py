"""Exercise installed, pinned plugins offline in an isolated HOME and real ZLE."""
import os
from pathlib import Path
import pty
import select
import shutil
import signal
import subprocess
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
PLUGIN_HOME = Path(os.environ.get(
    "DOTFILES_ZINIT_TEST_HOME",
    str(Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share"))) / "zinit"),
))


class ZshIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repositories = []
        for line in (ROOT / "tools/zsh-plugins.lock").read_text().splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            name, repo, revision, entry = line.split()
            relative = Path("zinit.git" if name == "zinit" else "plugins/" + repo.replace("/", "---"))
            directory = PLUGIN_HOME / relative
            if not (directory / entry).is_file():
                raise unittest.SkipTest("Install locked Zsh plugins to run the integration checks")
            actual = subprocess.run(["git", "-C", str(directory), "rev-parse", "HEAD"],
                                    text=True, capture_output=True, check=True).stdout.strip()
            if actual != revision:
                raise unittest.SkipTest(f"Installed {name} differs from tools/zsh-plugins.lock")
            cls.repositories.append(relative)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="dotfiles-zsh-test-")
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.config = self.home / ".config/zsh"
        self.config.mkdir(parents=True)
        shutil.copy2(ROOT / "tools/zsh-plugins.lock", self.config / "plugins.lock")
        for relative in self.repositories:
            shutil.copytree(PLUGIN_HOME / relative, self.home / ".local/share/zinit" / relative,
                            ignore=shutil.ignore_patterns(".git", "*.zwc", ".zinit-meta"))
        # Cold-cache startup must not download anything, even with curl installed.
        self.network_log = self.home / "network.log"
        stub_bin = self.home / "bin"
        stub_bin.mkdir()
        for command in ("curl", "wget"):
            stub = stub_bin / command
            stub.write_text('#!/bin/sh\nprintf "%s\\n" "$0" >> "$DOTFILES_TEST_NETWORK_LOG"\nexit 99\n')
            stub.chmod(0o755)
        self.env = {key: value for key, value in os.environ.items()
                    if not key.startswith(("ZINIT", "ZSH", "XDG_", "MISE_", "FAST_"))}
        self.env.update(HOME=str(self.home), ZDOTDIR=str(self.home), PATH=f"{stub_bin}:/usr/bin:/bin",
                        DOTFILES_TEST_NETWORK_LOG=str(self.network_log),
                        XDG_CONFIG_HOME=str(self.home / ".config"),
                        XDG_DATA_HOME=str(self.home / ".local/share"),
                        XDG_CACHE_HOME=str(self.home / ".cache"),
                        XDG_STATE_HOME=str(self.home / ".local/state"),
                        TERM="xterm-256color", DOTFILES_TEST_SOURCE=str(ROOT / "dot_config/zsh"))

    def test_fzf_styles_keep_defaults_and_command_previews(self):
        script = r'''
source "$HOME/.local/share/zinit/plugins/Freed-Wu---fzf-tab-source/fzf-tab-source.plugin.zsh"
# Include a source with its own layout preference; keep its flag after defaults.
zstyle ':fzf-tab:complete:fixture:*' fzf-flags --preview-window=down,40% --height=75%
for pass in 1 2; do
  source "$DOTFILES_TEST_SOURCE/plugins.zsh"
  for cmd in cd __zoxide_z nvim git-checkout tldr fixture; do
    zstyle -a ":fzf-tab:complete:${cmd}:argument-rest" fzf-flags flags
    print -r -- "$pass|$cmd|${(j: :)flags}"
  done
done
zstyle -s ':fzf-tab:complete:git-checkout:argument-rest' fzf-preview preview
print -r -- "git-preview|$preview"
zstyle -s ':fzf-tab:complete:cd:argument-rest' fzf-preview preview
print -r -- "cd-preview|$preview"
'''
        result = subprocess.run(["zsh", "-fc", script], env=self.env, text=True,
                                capture_output=True, timeout=10, check=True)
        output = dict(line.split("|", 1) for line in result.stdout.splitlines()
                      if line.startswith(("git-preview|", "cd-preview|")))
        rows = {(parts[0], parts[1]): parts[2].split()
                for line in result.stdout.splitlines() if line.startswith(("1|", "2|"))
                for parts in [line.split("|", 2)]}
        for cmd in ("cd", "__zoxide_z", "nvim", "git-checkout", "tldr", "fixture"):
            with self.subTest(command=cmd):
                flags = rows["1", cmd]
                for flag in ("--height=60%", "--layout=reverse", "--border", "--info=inline-right"):
                    self.assertEqual(flags.count(flag), 1)
                self.assertEqual(flags, rows["2", cmd])
        self.assertIn("--preview-window=+0", rows["1", "git-checkout"])
        self.assertIn("--preview-window=right,70%", rows["1", "tldr"])
        self.assertEqual(rows["1", "fixture"][-2:], ["--preview-window=down,40%", "--height=75%"])
        self.assertIn("sources/git-checkout.zsh", output["git-preview"])
        self.assertTrue(output["cd-preview"].startswith("eza "))

    def test_first_prompt_has_suggestions_highlighting_completions_and_autopair(self):
        # Generated completions must still win over the extra collection.
        generated = self.home / ".local/share/zsh/site-functions"
        generated.mkdir(parents=True)
        (generated / "_node").write_text("#compdef node\nreturn 0\n")
        (self.home / ".zsh_history").write_text('echo dotfiles-history-fixture\necho "paired" history-fixture\n')
        (self.home / "autopair-fixture.txt").touch()
        (self.home / "autopair with spaces.txt").touch()
        (self.home / "autopair-dir").mkdir()
        (self.home / ".zshrc").write_text(r'''
PROMPT='DOTFILES_READY> '
RPROMPT=''
fpath=("$HOME/.local/share/zsh/site-functions" $fpath)
_dotfiles_test_probe() {
  local -a node_sources=(${^fpath}/_node(N))
  print -r -- "PROBE_AGE=${_comps[age]}"
  print -r -- "PROBE_NODE=${_comps[node]}"
  print -r -- "PROBE_NODE_SOURCE=${node_sources[1]}"
  print -r -- "PROBE_TAB=$(bindkey -M viins '^I')"
  print -r -- "PROBE_MAIN=$(bindkey -lL main)"
  print -r -- "PROBE_HISTORY=$(bindkey -M vicmd k)"
  print -r -- "PROBE_GIT_HIGHLIGHT=${widgets[autosuggest-orig-1-fzf-git-files-widget]}"
  print -r -- "PROBE_PAIR_HIGHLIGHT=${widgets[autosuggest-orig-1-autopair-insert]}"
  print -r -- 'PROBE_DONE'
  zle redisplay
}
zle -N dotfiles-test-probe _dotfiles_test_probe
for module in options history keys plugin-manager completion plugins; do
  source "$DOTFILES_TEST_SOURCE/$module.zsh"
done
bindkey '^X^Z' dotfiles-test-probe
_dotfiles_test_reset() {
  BUFFER=''
  POSTDISPLAY=''
  zle vi-insert
}
_dotfiles_test_buffer() {
  print -r -- "$CURSOR|$KEYMAP|$BUFFER" > "$HOME/buffer-probe"
  print -r -- 'BUFFER_PROBE_DONE'
  zle redisplay
}
zle -N dotfiles-test-reset _dotfiles_test_reset
zle -N dotfiles-test-buffer _dotfiles_test_buffer
for keymap in viins vicmd; do
  bindkey -M "$keymap" '^X^U' dotfiles-test-reset
  bindkey -M "$keymap" '^X^B' dotfiles-test-buffer
done
cd "$HOME"
''')
        master, slave = pty.openpty()
        process = subprocess.Popen(["zsh", "-di"], env=self.env, stdin=slave, stdout=slave,
                                   stderr=slave, start_new_session=True)
        os.close(slave)
        output = b""

        def read_until(marker, timeout=5):
            nonlocal output
            deadline = time.monotonic() + timeout
            while marker not in output and time.monotonic() < deadline:
                if select.select([master], [], [], max(0, deadline - time.monotonic()))[0]:
                    output += os.read(master, 65536)
            self.assertIn(marker, output, output.decode(errors="replace"))

        try:
            read_until(b"DOTFILES_READY> ")
            # Let Turbo run without submitting a command or entering a second prompt.
            time.sleep(1.2)
            os.write(master, b"echo dot")
            read_until(b"files-history-fixture")
            os.write(master, b"\x18\x1a")
            read_until(b"PROBE_DONE")
            text = output.decode(errors="replace")
            self.assertNotIn("name=''", text)
            self.assertIn("PROBE_AGE=_age", text)
            self.assertIn("PROBE_NODE=_node", text)
            self.assertIn(f"PROBE_NODE_SOURCE={generated}/_node", text)
            self.assertIn('PROBE_TAB="^I" fzf-tab-complete', text)
            self.assertIn('PROBE_MAIN=bindkey -A viins main', text)
            self.assertIn('PROBE_HISTORY="k" history-substring-search-up', text)
            self.assertIn("PROBE_GIT_HIGHLIGHT=user:_zsh_highlight_widget_", text)
            self.assertIn("PROBE_PAIR_HIGHLIGHT=user:_zsh_highlight_widget_", text)

            def check_edit(keys, expected, cursor, keymap="viins", suggestion=None):
                nonlocal output
                output = b""
                os.write(master, b"\x18\x15" + keys)
                if suggestion:
                    read_until(suggestion.encode())
                os.write(master, b"\x18\x02")
                read_until(b"BUFFER_PROBE_DONE")
                fields = (self.home / "buffer-probe").read_text().rstrip("\n").split("|", 2)
                self.assertEqual(fields[2], expected)
                self.assertEqual(fields[0], str(cursor))
                self.assertIn(fields[1], ("viins", "main") if keymap == "viins" else (keymap,))

            for opening, closing in ('()', '[]', '{}', '""', "''", '``'):
                with self.subTest(pair=opening + closing):
                    check_edit(('echo ' + opening).encode(), 'echo ' + opening + closing, 6)
                    check_edit(('echo ' + opening + closing).encode(), 'echo ' + opening + closing, 7)
                    check_edit(('echo ' + opening).encode() + b"\x7f", 'echo ', 5)
            check_edit(b'echo "\x08', 'echo ', 5)
            check_edit(b'echo "\x17', 'echo ', 5)
            check_edit(b'echo [ ', 'echo [  ]', 7)
            check_edit(b'echo [ \x7f', 'echo []', 6)
            check_edit(b'echo \\"', 'echo \\"', 7)
            # Completion must preserve the automatically inserted closing quote.
            check_edit(b'cat "autopair-fi\t', 'cat "autopair-fixture.txt"', 25)
            check_edit(b"cat 'autopair-fi\t", "cat 'autopair-fixture.txt'", 25)
            check_edit(b'cat "autopair with spa\t', 'cat "autopair with spaces.txt"', 29)
            check_edit(b'cat autopair-fi\t', 'cat autopair-fixture.txt ', 25)
            check_edit(b'cat autopair-fi\tx', 'cat autopair-fixture.txt x', 26)
            check_edit(b'cat "no-such-fixture\t', 'cat "no-such-fixture"', 20)
            check_edit(b'cd "autopair-di\t', 'cd "autopair-dir/"', 17)
            check_edit(b'echo "\x1b', 'echo ""', 5, keymap="vicmd")
            check_edit(b'echo "\x1bahello"', 'echo "hello"', 12)
            # Pasting a balanced string must not add another set of delimiters.
            check_edit(b'\x1b[200~echo "pasted"\x1b[201~', 'echo "pasted"', 13)
            check_edit(b'echo "paired"', 'echo "paired"', 13, suggestion='history-fixture')
            self.assertFalse(self.network_log.exists(), "Shell startup attempted a download")
            theme = self.home / ".local/share/zinit/plugins/zdharma-continuum---fast-syntax-highlighting/share/free_theme.zsh"
            self.assertEqual((self.home / ".cache/fsh/secondary_theme.zsh").read_bytes(),
                             theme.read_bytes())
        finally:
            os.write(master, b"\x15exit\n")
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=3)
            os.close(master)


if __name__ == "__main__":
    unittest.main()
