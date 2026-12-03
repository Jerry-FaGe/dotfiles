#!/usr/bin/env python3
"""Resolve explicit zsh plugin updates; replace the lock only after all lookups succeed."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile


def update(path):
    lines = []
    for line in path.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            lines.append(line)
            continue
        name, repo, previous, entry = line.split()
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
            raise ValueError(f"Invalid GitHub repository: {repo}")
        result = subprocess.run(
            ["git", "-c", "http.lowSpeedLimit=1024", "-c", "http.lowSpeedTime=30",
             "ls-remote", f"https://github.com/{repo}.git", "HEAD"],
            text=True, stdout=subprocess.PIPE, timeout=60, check=True,
        )
        fields = result.stdout.split()
        if len(fields) != 2 or fields[1] != "HEAD" or not re.fullmatch(r"[0-9a-f]{40}", fields[0]):
            raise ValueError(f"Invalid default branch response: {repo}")
        revision = fields[0]
        print(f"{name}: {previous[:12]} -> {revision[:12]}", flush=True)
        lines.append(f"{name} {repo} {revision} {entry}")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False,
                                         encoding="utf-8", newline="\n") as stream:
            temporary = Path(stream.name)
            stream.write("\n".join(lines) + "\n")
        temporary.chmod(path.stat().st_mode & 0o777)
        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lockfile", type=Path)
    try:
        update(parser.parse_args().lockfile)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Could not resolve plugin versions; lockfile preserved: {error}")
