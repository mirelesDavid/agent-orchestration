#!/usr/bin/env bash
# Create a bare git remote and worktree for local consumer smoke (no secrets).
# Usage: scripts/init-consumer-target.sh [BASE_DIR]
set -euo pipefail

forge_root="$(cd "$(dirname "$0")/.." && pwd)"
template="${forge_root}/samples/agentforge-consumer-sample"
base="${1:-"${HOME}/agentforge-consumer-local"}"
bare="${base}/bare.git"
work="${base}/worktree"

if [[ ! -d "${template}" ]]; then
  echo "error: missing template at ${template}" >&2
  exit 1
fi

mkdir -p "${base}"

if [[ ! -d "${bare}" ]]; then
  git -c init.defaultBranch=main init --bare "${bare}" >/dev/null 2>&1
fi

if [[ ! -d "${work}/.git" ]]; then
  git -c advice.defaultBranchName=false clone "${bare}" "${work}" >/dev/null 2>&1
  cp "${template}/.gitignore" "${work}/"
  cp "${template}/README.md" "${work}/"
  (
    cd "${work}"
    git add .gitignore README.md
    git commit -m "Initial consumer sample from agentforge template" >/dev/null
    branch="$(git branch --show-current)"
    git push -u origin "${branch}" >/dev/null 2>&1
  )
fi

target="$(cd "${work}" && pwd)"
origin="$(cd "${work}" && git remote get-url origin)"

cat <<EOF
Consumer worktree ready for local smoke.

  TARGET_DIR=${target}
  origin=${origin}

Export for agentforge (publish still needs a real GITHUB_REPOSITORY and GITHUB_TOKEN):

  export TARGET_DIR=${target}

Set TEST_COMMAND from docs/consumer-test-command.md (runs in TARGET_DIR after the snippet).

Full sample-target doc: docs/consumer-sample-target.md
Checkout recipe: docs/consumer-checkout-setup.md
EOF