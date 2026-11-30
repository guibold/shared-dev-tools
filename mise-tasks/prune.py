#!/usr/bin/env -S uv run --script
# MISE description="Delete what deleted worktrees left behind: git metadata, daemon state and data"
# USAGE flag "-n --dry-run" help="List what would be removed, remove nothing"
# /// script
# requires-python = ">=3.12"
# ///
"""Stopping a daemon keeps its data; this removes the leftovers of
checkouts that no longer exist. It never touches the main checkout or a
worktree that still exists, and never removes worktree folders: it can't tell
an open agent session from an archived one. Remove a folder with
`git worktree remove` (or the app's own cleanup), then run this.
"""

import os
import sys

import shell_utils
from shell_utils import run, step


def main() -> None:
    dry_run = os.environ.get("usage_dry_run") == "true"

    step("git worktrees whose folder is gone")
    run("git", "worktree", "prune", "--verbose", *(["--dry-run"] if dry_run else []))

    step("daemon state and data of deleted checkouts")
    # With .claude/worktrees/ empty, mise can't tell a deleted worktree from an
    # unmounted volume: `--yes` then keeps that state. In a terminal, it asks.
    if dry_run:
        run("mise", "daemons", "prune", "--dry-run")
    elif sys.stdin.isatty():
        run("mise", "daemons", "prune")
    else:
        run("mise", "--yes", "daemons", "prune")

    # One step per service that keeps data outside the worktree (Docker volumes
    # named per checkout, simulators…), keyed like the daemons, e.g.:
    #   docker volume ls -q --filter "label=<project>.checkout"   # skip existing paths


if __name__ == "__main__":
    shell_utils.main(main)
