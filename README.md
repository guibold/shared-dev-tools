# shared-dev-tools

Common mise tasks, checks and Claude Code hooks shared across repos. A repo includes the tasks through a
pinned git URL, and enables the hooks as a plugin, instead of keeping its own copy.

| Task | What it does | Needs in `[env]` |
|---|---|---|
| `ci-runner` | self-hosted GitHub Actions runners in OrbStack machines (setup, status, start, stop, delete, mac, github) | `CI_RUNNER_PREFIX` (sizes optional) |
| `format-staged` | run the fixing git hooks on the staged files and re-stage them | `FORMAT_STAGED_HOOKS` |
| `prune` | delete what deleted worktrees left behind (`--dry-run` lists only) | nothing |
| `release` | merge release-please's release PR once its checks pass | nothing |

`shell_utils.py` is the helpers module the tasks import; it is not executable,
so mise lists no task for it.
`ci-runner/` is what `ci-runner` runs inside each machine: a `mise bootstrap`
config (packages, Docker on btrfs, the runner's registration) and the script that
installs a pinned mise to apply it. Neither is executable, so neither is a task.

## Using it in a repo

In the repo's `mise.toml`:

```toml
[task_config]
includes = [
  "git::https://github.com/guibold/shared-dev-tools.git//mise-tasks?ref=vX.Y.Z",
  "mise-tasks",
]

[env]
CI_RUNNER_PREFIX = "my-repo"
CI_RUNNER_LIGHT_MEMORY_MIB = 2048  # optional, see below
FORMAT_STAGED_HOOKS = "backend-lint backend-format frontend-format"
```

- **Order matters.** The last include wins, so a same-named file in the repo's
  own `mise-tasks/` overrides the shared task. Leave `"mise-tasks"` out and the
  repo's own file tasks stop loading.
- **`CI_RUNNER_PREFIX`** prefixes the OrbStack machines' names (`<prefix>-ci-heavy`,
  `<prefix>-ci-light`). OrbStack names are global to the Mac, so it is set
  explicitly rather than derived from the repo's name: renaming the repo
  would not orphan its machines. Missing, `ci-runner` fails with a message
  (`mac` and `github` need no machines).
- **Machine sizes** (optional), each a whole number, its unit in the key's name:

  | Key | Default | Key | Default |
  |---|---|---|---|
  | `CI_RUNNER_HEAVY_CPUS` | 6 | `CI_RUNNER_LIGHT_CPUS` | 4 |
  | `CI_RUNNER_HEAVY_MEMORY_MIB` | 7168 | `CI_RUNNER_LIGHT_MEMORY_MIB` | 4096 |
  | `CI_RUNNER_HEAVY_DISK_GIB` | 80 | `CI_RUNNER_LIGHT_DISK_GIB` | 30 |

  One key per value, so a repo sets only the ones it changes. `setup` applies
  a changed size to existing machines too (on their next restart). An invalid
  value fails with a message naming the key.
- **`FORMAT_STAGED_HOOKS`** is the space-separated ids of the git hooks that
  rewrite files. Missing, `format-staged` fails with a message.

## Shared checks

`checks/` holds TOML task files, one per topic, loaded through the same pinned include as the file
tasks. A repo includes only the topics it has:

| File | Loaded by | Tasks |
|---|---|---|
| `checks/git.toml` | the repo's root | `check` |
| `checks/python.toml` | the repo's root | `python-lint`, `python-format`, `python-typecheck`, `python-test-unit`, `python-deptry` |
| `checks/toml.toml` | the repo's root | `toml-format` |
| `checks/api.toml` | the repo's root | `regen-api-contract` |
| `checks/python-member.toml` | each Python workspace member | `test-unit`, `deptry` (tagged `python`) |

They live outside `mise-tasks/`: mise loads every `.toml` file in an included folder, so each repo
would get them all.

In the root's `mise.toml`:

```toml
[task_config]
includes = [
  "git::https://github.com/guibold/shared-dev-tools.git//mise-tasks?ref=vX.Y.Z",
  "git::https://github.com/guibold/shared-dev-tools.git//checks/git.toml?ref=vX.Y.Z",
  "git::https://github.com/guibold/shared-dev-tools.git//checks/python.toml?ref=vX.Y.Z",
  "git::https://github.com/guibold/shared-dev-tools.git//checks/toml.toml?ref=vX.Y.Z",
  "git::https://github.com/guibold/shared-dev-tools.git//checks/api.toml?ref=vX.Y.Z",
  "mise-tasks",
]

[deps.prek]
auto = true
sources = [".pre-commit-config.yaml"]
run = "prek install --quiet"
```

In each Python member's `mise.toml`:

```toml
[task_config]
includes = ["git::https://github.com/guibold/shared-dev-tools.git//checks/python-member.toml?ref=vX.Y.Z"]
```

- **Why a member file, and `[deps.prek]` copied.** mise's config `include` rejects `[deps]`, `[tasks]`
  and `[task_templates]`, and a task file holds only tasks. So the members' tasks can't be templates
  the root shares: each member loads them itself, and `python-test-unit` / `python-deptry` run
  every member's by tag. No `outputs` on `[deps.prek]`: a worktree's `.git` is a file.
- **The repo keeps** its `.pre-commit-config.yaml` (which hooks run) and its tools (`prek`, `ruff`,
  `ty`, `tombi`, `uv`).
- **A member's `includes` replaces its default task folder**: list it again if the member has one.
- **Knobs** are environment variables, not `vars`: `DEPTRY_VERSION` (default 0.25.1) and pytest's
  `PYTEST_ADDOPTS`, in `[env]` or a member's own `[env]`.
- **`regen-api-contract`** runs every `openapi` task, then every `gen-api` task. A repo names its
  tasks that way; without them it fails with "no task found".

### Versions

Tags never move: mise caches an include by URL and ref and never fetches a tag
again. A fix is always a new tag, and each repo bumps its `ref` when it wants
it. Tags (`vX.Y.Z`) come from release-please's release PR.

## Claude Code hooks plugin

This repo is also a Claude Code marketplace (`.claude-plugin/marketplace.json`), with one plugin, `repo-hooks`:

| Hook | What it does |
|---|---|
| `PreToolUse` on Bash: `format-before-commit.py` | before an agent's `git commit`, runs `mise run format-staged`, so a fixing git hook doesn't fail the commit |
| `SessionEnd`: `stop-daemons.py` | runs `mise daemons stop` in the session's checkout |

Both read the session's checkout from the hook input's `cwd` (Desktop worktree sessions run hooks from the main
checkout), and run through `mise x --` (their shebang is `uv run --script`), so they find uv without `mise activate`. Each does nothing in
a checkout that lacks what it acts on: `mise tasks ls` lists no `format-staged` task (`//:format-staged` in a
`monorepo_root` config) for the first, `mise daemons ls`
lists no daemon for the second. That makes it safe to enable at user level.

### Enabling it in a repo

In the repo's `.claude/settings.json`, pin the marketplace's version with `ref`:

```json
{
  "extraKnownMarketplaces": {
    "shared-dev-tools": {
      "source": { "source": "github", "repo": "guibold/shared-dev-tools", "ref": "vX.Y.Z" }
    }
  },
  "enabledPlugins": { "repo-hooks@shared-dev-tools": true }
}
```

Each developer then installs it once per machine:

```bash
claude plugin install repo-hooks@shared-dev-tools --scope project
```

Settings alone don't install it: a plugin enabled only in project settings stays inactive until then.

## Working on this repo

Needs `mise` ≥ 2026.11.9. `mise run lint` runs the git hooks (ruff check and
format on `mise-tasks/` and `plugins/`) on all files; the same hooks run on commit and in CI.
Changes go through PRs against `main`, with conventional-commit titles:
release-please turns them into the next version.

Don't name the folder `mise-tasks`: mise treats a folder with that name as a
task folder for the one above it, so it parses this repo's `ruff.toml` as a
task and fails (here, and in every repo next to it).
