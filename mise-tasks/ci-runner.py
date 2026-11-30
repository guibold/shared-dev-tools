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

  setup    create the machines and register their runners (idempotent)
  status   machines, runners and where CI runs
  start    start the machines (their runners start with them)
  stop     stop the machines: frees their CPU and memory; jobs then queue
  delete   unregister the runners and delete the machines with everything in them
  mac      CI runs on these runners (repository variable CI_RUNNER)
  github   CI runs on GitHub's runners (on the train, or the Mac off)

Jobs that hold deploy secrets always run on GitHub's runners.
"""

import json
import os
import shlex
import subprocess
from dataclasses import dataclass

import shell_utils
from shell_utils import fail, output, run, try_output


@dataclass(frozen=True)
class Machine:
    name: str
    label: str  # the runner label its jobs ask for
    cpus: int
    memory_mib: int
    disk: str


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
            f"{prefix}-ci-heavy", label="heavy", cpus=6, memory_mib=7168, disk="80G"
        ),
        Machine(
            f"{prefix}-ci-light", label="light", cpus=4, memory_mib=4096, disk="30G"
        ),
    ]


# Runs in the machine, as its default user (passwordless sudo). Reads TOKEN,
# VERSION, REPO and LABEL from the line `provision` prepends to it.
PROVISION = r"""
set -euo pipefail
# What the jobs need beyond OrbStack's minimal Ubuntu (GitHub's image has
# it): Docker for testcontainers and the stack (Ubuntu's docker.io has
# neither Compose nor buildx), libatomic for mise's Node, a compiler for
# native packages, rsync for scripts that copy trees. Playwright installs
# its own libraries.
pkgs="docker.io docker-compose-v2 docker-buildx git curl jq unzip rsync libatomic1 build-essential iproute2"
missing="$(for p in $pkgs; do dpkg -s "$p" >/dev/null 2>&1 || echo "$p"; done)"
if [ -n "$missing" ]; then
  sudo apt-get -qq update
  # shellcheck disable=SC2086
  sudo DEBIAN_FRONTEND=noninteractive apt-get -qq install -y $missing >/dev/null
fi
getent group docker | grep -qw "$USER" || sudo usermod -aG docker "$USER"
# Docker's default overlay storage can't unpack some images inside an
# OrbStack machine; its disk is btrfs, which Docker uses natively.
conf='{"storage-driver": "btrfs", "features": {"containerd-snapshotter": false}}'
if [ "$(cat /etc/docker/daemon.json 2>/dev/null)" != "$conf" ]; then
  echo "$conf" | sudo tee /etc/docker/daemon.json >/dev/null
  sudo systemctl restart docker
fi
dir="$HOME/actions-runner"
# The runner keeps its registration in .runner (.runner_migrated in newer
# versions). A renamed machine registers again under its new name (setup
# removed the old registration from GitHub).
registered() { cat "$dir/.runner" "$dir/.runner_migrated" 2>/dev/null; }
if [ -n "$(registered)" ] && ! registered | grep -q "\"agentName\": *\"$(hostname)\""; then
  cd "$dir"
  sudo ./svc.sh stop >/dev/null 2>&1 || true
  sudo ./svc.sh uninstall >/dev/null 2>&1 || true
  rm -f .runner .runner_migrated .credentials .credentials_migrated .credentials_rsaparams .service
fi
if [ -z "$(registered)" ]; then
  mkdir -p "$dir" && cd "$dir"
  curl -fsSL "https://github.com/actions/runner/releases/download/v$VERSION/actions-runner-linux-arm64-$VERSION.tar.gz" | tar xz
  sudo ./bin/installdependencies.sh >/dev/null
  ./config.sh --unattended --replace --url "https://github.com/$REPO" --token "$TOKEN" \
    --name "$(hostname)" --labels "$LABEL" --work _work
  sudo ./svc.sh install "$USER" >/dev/null
fi
cd "$dir" && sudo ./svc.sh start >/dev/null
"""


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
                machine.disk,
                "ubuntu:noble",
                machine.name,
            )
        # Existing machines follow a changed ceiling (applied on their restart).
        run(
            "orb",
            "config",
            "set",
            f"machine.{machine.name}.cpu",
            str(machine.cpus),
            stdout=subprocess.DEVNULL,
        )
        run(
            "orb",
            "config",
            "set",
            f"machine.{machine.name}.memory_mib",
            str(machine.memory_mib),
            stdout=subprocess.DEVNULL,
        )
        run("orb", "start", machine.name, stdout=subprocess.DEVNULL)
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
    status(repo)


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
    }
    assignments = " ".join(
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
        input=f"{assignments}\n{PROVISION}",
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
