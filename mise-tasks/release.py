#!/usr/bin/env -S uv run --script
# MISE description="Release a version: merge release-please's release PR once its checks pass"
# USAGE flag "--base <branch>" default="main" help="The branch whose release PR to merge: main, or a hotfix/* branch"
# /// script
# requires-python = ">=3.12"
# ///
"""Merges release-please's release PR once its checks pass, waits for its
tag, then hands over to `promote` if the repo has one.
"""

import json
import os
import re
import subprocess
import time
from collections.abc import Callable

import shell_utils
from shell_utils import fail, output, run, try_output


def main() -> None:
    base = os.environ.get("usage_base", "main")
    pr = release_pr(base)
    number = pr["number"]
    version = re.search(r"\d+\.\d+\.\d+$", pr["title"])
    if not version:
        fail(f"No version in the release PR's title: '{pr['title']}'.")
    tag = f"v{version[0]}"

    run("gh", "pr", "view", str(number), env={**os.environ, "GH_PAGER": "cat"})
    print()
    if input(f"Release {tag} (PR #{number})? [y/N] ") not in ("y", "Y"):
        fail("Not released.")

    # The PR's checks take a few seconds to show up after release-please pushes.
    wait_until(lambda: check_count(number) > 0, tries=12)
    if subprocess.run(
        [
            "gh",
            "pr",
            "checks",
            str(number),
            "--watch",
            "--fail-fast",
            "--interval",
            "20",
        ],
        check=False,
    ).returncode:
        fail("The release PR's checks did not pass: not released.")

    # The head read with the PR: the merge refuses if release-please updated
    # the PR since (a newer merge to the base), so what is merged is what was shown.
    run(
        "gh",
        "pr",
        "merge",
        str(number),
        "--rebase",
        "--match-head-commit",
        pr["headRefOid"],
    )

    print(f"Merged. Waiting for release-please to tag {tag}…")
    if not wait_until(lambda: tag_exists(tag), tries=36):
        fail(
            f"No tag {tag} after 3 minutes: see gh run list --workflow release-please.yml"
        )
    run("git", "fetch", "--tags", "--quiet")
    print(f"Released {tag}.")
    if try_output("mise", "tasks", "info", "promote") is not None:
        os.execvp("mise", ["mise", "run", "promote", tag])


def release_pr(base: str) -> dict:
    prs = json.loads(
        output(
            "gh",
            "pr",
            "list",
            "--base",
            base,
            "--state",
            "open",
            "--label",
            "autorelease: pending",
            "--json",
            "number,title,headRefOid",
        )
    )
    if prs:
        return prs[0]

    # No PR either because nothing is releasable, or because release-please
    # failed (e.g. the RELEASE_PLEASE_TOKEN secret is missing or expired).
    runs = json.loads(
        try_output(
            "gh",
            "run",
            "list",
            "--workflow",
            "release-please.yml",
            "--branch",
            base,
            "--limit",
            "1",
            "--json",
            "conclusion,url",
        )
        or "[]"
    )
    if runs and runs[0]["conclusion"] == "failure":
        fail(
            f"No release PR open on {base}: release-please's last run failed"
            f" (a missing or expired RELEASE_PLEASE_TOKEN secret?): {runs[0]['url']}"
        )
    fail(
        f"No release PR open on {base}: nothing to release since the last version (fix: or feat: commits make one)."
    )


def check_count(number: int) -> int:
    checks = try_output("gh", "pr", "checks", str(number), "--json", "name")
    return len(json.loads(checks)) if checks else 0


def tag_exists(tag: str) -> bool:
    return bool(output("git", "ls-remote", "--tags", "origin", f"refs/tags/{tag}"))


def wait_until(condition: Callable[[], bool], tries: int, seconds: int = 5) -> bool:
    for _ in range(tries):
        if condition():
            return True
        time.sleep(seconds)
    return False


if __name__ == "__main__":
    shell_utils.main(main)
