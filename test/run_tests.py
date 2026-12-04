#!/usr/bin/env python3
"""Pseudo-terminal tests for git-branch-fuzzy.plugin.zsh.

Starts an interactive zsh in a pty, types a git command, presses Tab, and
checks the command line that results. Everything (the test repository, a bare
"origin", and a minimal ZDOTDIR) is created in a temporary directory and
removed afterwards. Your own repositories and ~/.zshrc are not touched.

Requirements: zsh, git, fzf, fzf-tab (oh-my-zsh custom plugin). Paths can be
overridden with environment variables:
  FZF_TAB_DIR              default: ~/.oh-my-zsh/custom/plugins/fzf-tab
  GIT_ZSH_SITE_FUNCTIONS   default: directory of git's zsh _git (Homebrew path)

Usage: python3 test/run_tests.py
"""

import os
import pty
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "git-branch-fuzzy.plugin.zsh"
FZF_TAB = Path(os.environ.get("FZF_TAB_DIR", Path.home() / ".oh-my-zsh/custom/plugins/fzf-tab"))
GIT_FPATH = Path(os.environ.get("GIT_ZSH_SITE_FUNCTIONS", "/opt/homebrew/share/zsh/site-functions"))

TAB = "\t"
ENTER = "\r"
ANSI = re.compile(rb"\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07]*\x07|\x1b[()][A-Za-z0-9]|\x1b[=>]")

# Mirrors the settings the user relies on (menu, insert-unambiguous) without
# loading oh-my-zsh, so the test is self-contained.
ZSHRC = """\
fpath=(GIT_FPATH $fpath)
zstyle ':completion:*' menu no
zstyle ':completion:*' insert-unambiguous false
zstyle ':completion:*:*:git-switch:*' insert-unambiguous false
zstyle ':completion:*:*:git-checkout:*' insert-unambiguous false
autoload -Uz compinit && compinit -i -d "$ZDOTDIR/.zcompdump"
source "FZF_TAB/fzf-tab.plugin.zsh"
source "PLUGIN"
_gbf_dump() { print -r -- "$BUFFER" > "$GBF_DUMP" }
zle -N _gbf_dump
bindkey '^X^B' _gbf_dump
"""

# Branches created in the test repository. "way" must reach multiway-nlhe, "mu"
# must reach multiway-nlhe (checkout) and feature/mu-login (switch).
BRANCHES = ["multiway-nlhe", "feature/mu-login", "dev"]


def git(*args, cwd):
    subprocess.run(
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],
        cwd=cwd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def make_fixture(base: Path):
    """Create base/origin.git (bare) and base/repo with BRANCHES pushed to origin."""
    origin = base / "origin.git"
    repo = base / "repo"
    git("init", "-q", "--bare", str(origin), cwd=base)
    git("init", "-q", "-b", "main", str(repo), cwd=base)
    git("commit", "-q", "--allow-empty", "-m", "init", cwd=repo)
    git("remote", "add", "origin", str(origin), cwd=repo)
    for b in BRANCHES:
        git("branch", b, cwd=repo)
    git("push", "-q", "origin", "main", *BRANCHES, cwd=repo)
    git("fetch", "-q", "origin", cwd=repo)
    git("remote", "set-head", "origin", "main", cwd=repo)
    return repo


def make_zdotdir(base: Path) -> Path:
    zdot = base / "zdot"
    zdot.mkdir()
    rc = (ZSHRC.replace("GIT_FPATH", str(GIT_FPATH))
               .replace("FZF_TAB", str(FZF_TAB))
               .replace("PLUGIN", str(PLUGIN)))
    (zdot / ".zshrc").write_text(rc)
    return zdot


def run_session(repo: Path, zdot: Path, dump: Path, steps):
    """Run zsh in a pty. steps: list of str (sent as keys) or float (wait seconds).

    Returns (buffer_after_steps, screen_text). buffer is None if the dump widget never ran.
    """
    env = dict(os.environ, ZDOTDIR=str(zdot), GBF_DUMP=str(dump), TERM="xterm-256color",
               PATH="/opt/homebrew/bin:" + os.environ.get("PATH", ""))
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(repo)
        os.execvpe("zsh", ["zsh", "-i"], env)

    screen = []

    def pump(seconds):
        end = time.time() + seconds
        out = b""
        while time.time() < end:
            ready, _, _ = select.select([fd], [], [], 0.05)
            if ready:
                try:
                    out += os.read(fd, 65536)
                except OSError:
                    break
        return ANSI.sub(b"", out).decode("utf8", "replace")

    try:
        pump(3.0)  # let zsh, compinit and fzf-tab finish loading
        for step in steps:
            if isinstance(step, float):
                screen.append(pump(step))
            else:
                os.write(fd, step.encode())
                screen.append(pump(0.8))
        os.write(fd, b"\x18\x02")  # Ctrl-X Ctrl-B: dump $BUFFER
        pump(1.0)
    finally:
        try:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        except (ProcessLookupError, ChildProcessError):
            pass

    buffer = dump.read_text().rstrip("\n") if dump.exists() else None
    return buffer, "".join(screen)


# (name, typed text, keys after typing, expected buffer or None to record only)
CASES = [
    (
        'switch: "way" completes multiway-nlhe',
        "git switch way",
        [TAB, 1.5, ENTER],  # fzf-tab popup opens; Enter accepts the top candidate
        "git switch multiway-nlhe",
    ),
    (
        'checkout: "mu" completes multiway-nlhe',
        "git checkout mu",
        [TAB, 1.5, ENTER],
        "git checkout multiway-nlhe",
    ),
    (
        "switch: empty input, one Tab then Enter (recorded, not asserted)",
        "git switch ",
        [TAB, 1.5, ENTER],
        None,
    ),
    (
        'log: "--on" still completes via git (not branches)',
        "git log --on",
        [TAB],
        "git log --oneline",
    ),
]


def main() -> int:
    missing = [str(p) for p in (FZF_TAB / "fzf-tab.plugin.zsh", GIT_FPATH / "_git") if not p.exists()]
    if missing:
        print("SKIP: required files not found:", *missing, sep="\n  ")
        return 2
    if shutil.which("fzf") is None and not Path("/opt/homebrew/bin/fzf").exists():
        print("SKIP: fzf not found")
        return 2

    base = Path(tempfile.mkdtemp(prefix="gbf-test-"))
    failures = 0
    try:
        repo = make_fixture(base)
        zdot = make_zdotdir(base)
        for name, typed, keys, expected in CASES:
            dump = base / "buffer.txt"
            if dump.exists():
                dump.unlink()
            buffer, screen = run_session(repo, zdot, dump, [typed, 0.8, *keys])
            if expected is None:
                print(f"RECORD {name}\n       buffer: {buffer!r}")
                continue
            # zsh appends a space after an accepted completion; ignore it.
            ok = buffer is not None and buffer.rstrip(" ") == expected
            failures += 0 if ok else 1
            print(f"{'PASS' if ok else 'FAIL'} {name}")
            if not ok:
                print(f"       expected: {expected!r}\n       got:      {buffer!r}")
                print("       screen tail:", screen[-300:].replace("\r", ""))
    finally:
        shutil.rmtree(base, ignore_errors=True)

    print(f"\n{len(CASES) - failures}/{len(CASES)} passed" if failures == 0 else f"\n{failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
