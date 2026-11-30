#!/usr/bin/env -S uv run --script
# MISE description="Run the fixing hooks on the staged files and re-stage those fully staged (an agent's commit runs it first)"
# /// script
# requires-python = ">=3.12"
# ///
"""A hook that fixes files in place fails the commit by design ("review,
re-stage, commit again"). This runs those hooks before the commit instead:
.claude/hooks/format-before-commit.py calls it before an agent's
`git commit`, and anyone can run it by hand. The hooks still check on commit.

The hooks are the repo's FORMAT_STAGED_HOOKS ([env] in its mise.toml): the ids
of the hooks that rewrite files, space-separated.

Only files that were fully staged are re-staged. A partly staged file is left
alone, since adding it would also stage its held-back changes; the commit hook
then stops the commit. Nothing unstaged gets staged. Fails only when
FORMAT_STAGED_HOOKS is missing; the commit's own hooks report what is left.
"""

import os
import subprocess
import sys

from shell_utils import fail, output, run


def changed_files(*diff_options: str) -> set[str]:
    names = output("git", "diff", "--name-only", "-z", *diff_options)
    return set(filter(None, names.split("\0")))


def main() -> None:
    hooks = os.environ.get("FORMAT_STAGED_HOOKS", "").split()
    if not hooks:
        fail(
            "FORMAT_STAGED_HOOKS is not set: list the hooks that rewrite files"
            " (space-separated ids) in the repo's mise.toml [env]."
        )
    # git paths are relative to the top level.
    os.chdir(output("git", "rev-parse", "--show-toplevel"))

    staged = changed_files("--cached", "--diff-filter=ACMR")
    if not staged:
        return
    partly_staged = changed_files()  # unstaged changes too
    fully_staged = staged - partly_staged

    # prek exits non-zero when a hook changed files: expected here.
    subprocess.run(
        ["prek", "run", *hooks, "--files", *sorted(staged)],
        check=False,
        stdout=sys.stderr,
    )

    if fully_staged:
        run("git", "add", "--", *sorted(fully_staged))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError:
        pass
    sys.exit(0)
