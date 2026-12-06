#!/usr/bin/env -S uv run --script
# MISE description="CI on the Mac: self-hosted runners in OrbStack (setup | status | start | stop | delete) and where CI runs (mac | github)"
# USAGE arg "<action>" help="setup | status | start | stop | delete | mac | github"
# /// script
# requires-python = ">=3.12"
# ///
"""Actions runners in isolated OrbStack machines: heavy for the browser
jobs, light for Lint and the backend. One browser job at a time: two at once
each took about three times as long. Nothing reaches the Mac's files,
network, containers or (machines.forward_ports off) ports. Caches stay in
each machine; `delete` then `setup` starts fresh.
Set CI_RUNNER_PREFIX in the repo's mise.toml [env]: the machines' name prefix.
Optionally, CI_RUNNER_{HEAVY,LIGHT}_{CPUS,MEMORY_MIB,DISK_GIB} size each machine.

  setup    create the machines and register their runners (idempotent)
  status   machines, runners and where CI runs
  start    start the machines (their runners start with them)
  stop     stop the machines: frees their CPU and memory; jobs then queue
  delete   unregister the runners and delete the machines with everything in them
  mac      CI runs on these runners (repository variable CI_RUNNER)
  github   CI runs on GitHub's runners (the Mac away or off)

Jobs that hold deploy secrets always run on GitHub's runners.
"""

import json
import os
import re
import shlex
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import shell_utils
from shell_utils import fail, output, run, try_output


@dataclass(frozen=True)
class Machine:
    name: str
    label: str  # the runner label its jobs ask for
    cpus: int
    memory_mib: int
    disk_gib: int


# One integer per key, its unit in the name (as OrbStack's own config keys
# have), so a repo overrides one value alone and no mini-format needs parsing.
DEFAULT_SIZES = {
    "heavy": {"CPUS": 6, "MEMORY_MIB": 7168, "DISK_GIB": 80},
    "light": {"CPUS": 4, "MEMORY_MIB": 4096, "DISK_GIB": 30},
}


def size(label: str, key: str) -> int:
    name = f"CI_RUNNER_{label.upper()}_{key}"
    value = os.environ.get(name, "").strip()
    if not value:
        return DEFAULT_SIZES[label][key]
    if not re.fullmatch(r"[0-9]+", value) or int(value) < 1:
        fail(f"{name} = {value!r}: give a whole number above 0 in the repo's [env].")
    return int(value)


# OrbStack machine names are global to the Mac: the repo's [env] gives its own
# prefix (CI_RUNNER_PREFIX), kept explicit so renaming the repo doesn't orphan
# its machines. Runner labels need no prefix: a runner serves only the repo
# it's registered to, so a job never sees another repo's `heavy`.
# OrbStack's own `cpu` and `memory_mib` settings cap all of its machines and
# containers together, the dev stack included.
def machines() -> list[Machine]:
    prefix = os.environ.get("CI_RUNNER_PREFIX")
    if not prefix:
        fail(
            "CI_RUNNER_PREFIX is not set: give the OrbStack machines' name prefix"
            ' in the repo\'s mise.toml [env] (e.g. CI_RUNNER_PREFIX = "my-repo").'
        )
    return [
        Machine(
            f"{prefix}-ci-{label}",
            label=label,
            cpus=size(label, "CPUS"),
            memory_mib=size(label, "MEMORY_MIB"),
            disk_gib=size(label, "DISK_GIB"),
        )
        for label in DEFAULT_SIZES
    ]


# The machines' setup: install-mise.sh installs this mise, which applies
# mise.toml (`mise bootstrap`), the runner's registration included.
PROVISION = Path(__file__).parent / "ci-runner"
MISE_VERSION = "2026.11.9"


def main() -> None:
    action = os.environ["usage_action"]
    repo = output(
        "gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"
    )
    match action:
        case "setup":
            setup(repo)
        case "status":
            status(repo)
        case "start":
            run("orb", "start", *machine_names())
        case "stop":
            run("orb", "stop", *machine_names())
            if ci_runner() == "mac":
                print(
                    "CI_RUNNER is mac: jobs wait until the machines start again (or: mise run ci-runner github)."
                )
        case "delete":
            for machine in machines():
                for runner_id in runner_ids(repo, machine.name):
                    run(
                        "gh",
                        "api",
                        "-X",
                        "DELETE",
                        f"repos/{repo}/actions/runners/{runner_id}",
                    )
                if machine_exists(machine.name):
                    run("orb", "delete", "-f", machine.name)
        case "mac" | "github":
            run("gh", "variable", "set", "CI_RUNNER", "--body", action)
            print(f"CI now runs on: {action} (from the next run)")
        case _:
            fail(
                f"Unknown action: {action} (setup | status | start | stop | delete | mac | github)"
            )


def setup(repo: str) -> None:
    version = output(
        "gh",
        "api",
        "repos/actions/runner/releases/latest",
        "--jq",
        '.tag_name | ltrimstr("v")',
    )

    # Registrations of machines no longer in the list (renamed or removed).
    for runner in runners(repo):
        if runner["name"] not in machine_names():
            run(
                "gh",
                "api",
                "-X",
                "DELETE",
                f"repos/{repo}/actions/runners/{runner['id']}",
            )

    for machine in machines():
        if not machine_exists(machine.name):
            print(f"Creating {machine.name}…")
            run(
                "orb",
                "create",
                "--isolated",
                "--isolate-network",
                "--cpus",
                str(machine.cpus),
                "--memory",
                str(machine.memory_mib),
                "--disk",
                str(machine.disk_gib),
                "ubuntu:noble",
                machine.name,
            )
        # Existing machines follow a changed size (applied on their restart).
        for key, value in {
            "cpu": machine.cpus,
            "memory_mib": machine.memory_mib,
            "disk_bytes": machine.disk_gib * 1024**3,
        }.items():
            run(
                "orb",
                "config",
                "set",
                f"machine.{machine.name}.{key}",
                str(value),
                stdout=subprocess.DEVNULL,
            )
        run("orb", "start", machine.name, stdout=subprocess.DEVNULL)
        drop_offline_registration(repo, machine.name)
        print(f"Setting up the runner in {machine.name}…")
        provision(repo, machine, version)
        # A runner registered earlier keeps the labels it registered with:
        # set them, so a changed label follows (replaces the custom labels).
        for runner_id in runner_ids(repo, machine.name):
            run(
                "gh",
                "api",
                "-X",
                "PUT",
                f"repos/{repo}/actions/runners/{runner_id}/labels",
                "-f",
                f"labels[]={machine.label}",
                stdout=subprocess.DEVNULL,
            )

    if (
        "machines.forward_ports: false"
        not in output("orb", "config", "show").splitlines()
    ):
        print(
            "\nOrbStack forwards the machines' ports to the Mac: a CI job's server could take"
            "\na port from your dev servers. Turn it off (OrbStack restarts, so do it when the"
            "\ndev servers can stop):"
            "\n  orb config set machines.forward_ports false && orb stop && open -a OrbStack"
        )
    offline = wait_online(repo)
    status(repo)
    if offline:
        fail(
            f"Still offline: {', '.join(offline)}. Its log, in the machine:"
            " journalctl -u 'actions.runner.*'"
        )


# GitHub can keep listing a runner as offline after deleting its registration,
# which the runner then can't use. setup is run by hand, so dropping an offline
# entry is safe: provisioning then registers again. An online runner keeps its own.
def drop_offline_registration(repo: str, name: str) -> None:
    for runner in runners(repo):
        if runner["name"] == name and runner["status"] == "offline":
            print(f"{name} is offline on GitHub: registering it again.")
            run(
                "gh",
                "api",
                "-X",
                "DELETE",
                f"repos/{repo}/actions/runners/{runner['id']}",
            )


# A started service takes a few seconds to show online on GitHub.
def wait_online(repo: str, timeout: float = 120) -> list[str]:
    deadline = time.monotonic() + timeout
    while True:
        online = {r["name"] for r in runners(repo) if r["status"] == "online"}
        offline = [name for name in machine_names() if name not in online]
        if not offline or time.monotonic() > deadline:
            return offline
        time.sleep(5)


def provision(repo: str, machine: Machine, version: str) -> None:
    token = output(
        "gh",
        "api",
        "-X",
        "POST",
        f"repos/{repo}/actions/runners/registration-token",
        "--jq",
        ".token",
    )
    variables = {
        "TOKEN": token,
        "VERSION": version,
        "REPO": repo,
        "LABEL": machine.label,
        # The provisioning script registers again when GitHub has no
        # registration for the machine, even if the machine still has its files.
        "REGISTERED": "1" if runner_ids(repo, machine.name) else "0",
        "MISE_VERSION": MISE_VERSION,
        "MISE_CONFIG": (PROVISION / "mise.toml").read_text(),
    }
    assignments = "\n".join(
        f"{name}={shlex.quote(value)}" for name, value in variables.items()
    )
    # Through stdin, not orb's arguments: the Mac's process list never shows
    # the (short-lived) registration token.
    run(
        "orb",
        "-m",
        machine.name,
        "bash",
        "-s",
        input=f"{assignments}\n{(PROVISION / 'install-mise.sh').read_text()}",
        text=True,
    )


def status(repo: str) -> None:
    listing = (try_output("orb", "list") or "").splitlines()
    names = machine_names()
    ours = [line for line in listing if line.split(" ", 1)[0] in names]
    if ours:
        # No header line: `orb list` prints one only to a terminal.
        print("\n".join(ours))
    else:
        print("No machine: mise run ci-runner setup")
    print()
    for runner in runners(repo):
        print(
            f"{runner['name']}\t{runner['status']}{' (busy)' if runner['busy'] else ''}"
        )
    print(f"\nCI runs on: {ci_runner()} (repository variable CI_RUNNER)")


def runners(repo: str) -> list[dict]:
    return json.loads(output("gh", "api", f"repos/{repo}/actions/runners"))["runners"]


def runner_ids(repo: str, name: str) -> list[int]:
    return [runner["id"] for runner in runners(repo) if runner["name"] == name]


def machine_names() -> list[str]:
    return [machine.name for machine in machines()]


def machine_exists(name: str) -> bool:
    return name in (try_output("orb", "list", "--quiet") or "").splitlines()


def ci_runner() -> str:
    return try_output("gh", "variable", "get", "CI_RUNNER") or "github"


if __name__ == "__main__":
    shell_utils.main(main)
