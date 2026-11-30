#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# ///
"""PreToolUse (Bash): before an agent's `git commit`, format the staged files
so a fixing hook doesn't fail the commit and cost a turn.

Desktop worktree sessions run hooks in the main checkout: the session's own
checkout is the input's cwd. Never blocks the command: always exits 0. Does
nothing where there is no `format-staged` task, so the plugin can be enabled
in any repo.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

# A regex, not shlex: a commit message in a heredoc can hold a lone quote,
# which shlex rejects.
GIT_COMMIT = re.compile(
    r"""
    (?: ^ | [;&|(\s] ) git                # git as a command, anywhere in the line
    (?: \s+ -C \s+ (?P<dir> [^\s;&|]+ )   # git -C <dir> …
      | \s+ -c \s+ \S+                    # git -c <key=value> …
    )*
    \s+ commit (?: \s | $ )
    """,
    re.VERBOSE,
)

# With `monorepo_root = true`, mise names the root's task `//:format-staged`.
FORMAT_STAGED = re.compile(r"(?:^|:)format-staged$")


def has_format_staged(directory: Path) -> bool:
    """Ask mise, which sees included and local tasks alike. No task is run."""
    listing = subprocess.run(
        ["mise", "tasks", "ls", "--json"],
        check=False,
        cwd=directory,
        capture_output=True,
        text=True,
    )
    if listing.returncode != 0:
        return False
    return any(
        FORMAT_STAGED.search(task["name"]) for task in json.loads(listing.stdout)
    )


def main() -> None:
    hook_input = json.load(sys.stdin)
    command = hook_input.get("tool_input", {}).get("command", "")
    match = GIT_COMMIT.search(command)
    if not match:
        return

    checkout = Path(hook_input.get("cwd") or ".")
    commit_dir = checkout / (match["dir"] or ".").strip("'\"")
    if not has_format_staged(commit_dir):
        return
    subprocess.run(
        ["mise", "run", "--quiet", "format-staged"],
        check=False,
        cwd=commit_dir,
        stdout=sys.stderr,
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 # a hook never blocks the agent
        print(f"format-before-commit: {error}", file=sys.stderr)
    sys.exit(0)
