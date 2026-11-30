#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# ///
"""SessionEnd: stop this session's checkout's mise daemons, archiving a
Desktop session included, so idle servers don't hold RAM and ports.

Desktop worktree sessions run hooks in the main checkout, with
$CLAUDE_PROJECT_DIR pointing there: the session's own checkout is the input's
cwd. Never fails. Does nothing where mise has no daemons, so the
plugin can be enabled in any repo.
"""

import json
import subprocess
import sys


def main() -> None:
    checkout = json.load(sys.stdin).get("cwd") or "."
    # `daemons ls` fails without a mise config, and lists nothing without daemons.
    listing = subprocess.run(
        ["mise", "daemons", "ls", "--json"],
        check=False,
        cwd=checkout,
        capture_output=True,
        text=True,
    )
    if listing.returncode != 0 or not json.loads(listing.stdout):
        return
    subprocess.run(
        ["mise", "daemons", "stop"], check=False, cwd=checkout, capture_output=True
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 # a hook never blocks the agent
        print(f"stop-daemons: {error}", file=sys.stderr)
    sys.exit(0)
