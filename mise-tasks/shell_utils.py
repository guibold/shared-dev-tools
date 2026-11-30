"""What the file tasks next to this one share: running commands, and ending
the task at the first one that fails.

Not executable, so mise lists no task for it; the tasks import it from their
own folder.
"""

import subprocess
import sys
from collections.abc import Callable
from typing import Any, NoReturn


def run(*command: str, **options: Any) -> None:
    subprocess.run(command, check=True, **options)


def output(*command: str, **options: Any) -> str:
    """The command's stdout, stripped; its stderr still reaches the terminal."""
    return subprocess.run(
        command, check=True, stdout=subprocess.PIPE, text=True, **options
    ).stdout.strip()


def try_output(*command: str) -> str | None:
    """The command's stdout, stripped, or None if it fails; its stderr is hidden."""
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def step(title: str) -> None:
    print(f"\n▸ {title}")


def fail(message: str) -> NoReturn:
    sys.stdout.flush()
    sys.exit(f"✗ {message}")


def main(task: Callable[[], None]) -> None:
    """Run the task; a failed command ends it with that command's exit code."""
    # Line by line, so the task's lines and its commands' stay in order in a log.
    sys.stdout.reconfigure(line_buffering=True)
    try:
        task()
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
