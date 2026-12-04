# Runs in the machine, as its default user (passwordless sudo), from the lines
# ci-runner.py prepends to it: TOKEN, VERSION, REPO, LABEL, REGISTERED,
# MISE_VERSION and MISE_CONFIG. Installs mise, then applies MISE_CONFIG with `mise bootstrap`.
set -euo pipefail
# Out of the jobs' PATH: they bring their own mise.
mise="$HOME/.ci-runner/mise"
if [ "$("$mise" version 2>/dev/null | cut -d' ' -f1)" != "$MISE_VERSION" ]; then
  curl -fsSL https://mise.run | MISE_QUIET=1 MISE_VERSION="v$MISE_VERSION" MISE_INSTALL_PATH="$mise" sh
fi
printf '%s\n' "$MISE_CONFIG" >"$HOME/.ci-runner/mise.toml"
"$mise" trust --quiet "$HOME/.ci-runner/mise.toml"
# For the bootstrap task.
export TOKEN VERSION REPO LABEL REGISTERED
"$mise" bootstrap --yes --cd "$HOME/.ci-runner"
