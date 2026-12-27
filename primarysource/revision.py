"""Which commit a long-running server started from, and whether its checkout has moved since.

A server process keeps the Python modules it loaded; a checkout that moves to another commit changes none of them.
Comparing the commit at start with HEAD now is how `primarysource_collections` says the running code is old. Only
commits are compared: an uncommitted edit is not noticed. A package that is not in a git checkout of its own (an
installed wheel, even one below some other repository) has no commit, and so does a machine without git.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_REDIRECTS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR")


def head(root: Path | None = None) -> str | None:
    """The commit `root` (default: the checkout holding this package) is at, or None when it cannot be told."""
    root = ROOT if root is None else root
    # `.git` is a folder in a main checkout and a file in a linked worktree; without one, git would walk upwards
    # and report the commit of whatever repository happens to hold the installation
    if not (root / ".git").exists():
        return None
    try:
        done = subprocess.run(  # noqa: S603 - fixed argv, no shell
            ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
            # a stdio server's stdin is the JSON-RPC pipe, which a child must not inherit
            stdin=subprocess.DEVNULL,
            env={k: v for k, v in os.environ.items() if k not in _REDIRECTS},
        )
    except (OSError, subprocess.SubprocessError):
        return None
    commit = done.stdout.strip()
    return commit if done.returncode == 0 and commit else None


def lines(started: str | None, current: str | None) -> list[str]:
    """What to say about a server that started at `started` when its checkout is now at `current`."""
    if started is None:
        return ["server code: commit unknown (not run from a git checkout that git can read)"]
    at = f"server code: started at commit {started[:12]}"
    if current is None:
        return [f"{at}; the checkout's HEAD cannot be read now"]
    if current == started:
        return [at]
    return [
        at,
        f"STALE: the checkout's HEAD is now {current[:12]}. Reconnect the MCP server to run the new code;",
        "primarysource_reload finds new data but does not reload code.",
    ]
