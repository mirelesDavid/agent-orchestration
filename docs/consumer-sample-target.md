# Sample consumer target

Milestone work needs a **concrete** `TARGET_DIR` that is not the agentforge forge clone. This document names literal paths and ties them to [consumer-checkout-setup.md](consumer-checkout-setup.md) and [consumer-test-command.md](consumer-test-command.md).

## Recommended template (in this repository)

Files live at:

`samples/agentforge-consumer-sample/`

That folder is the canonical template: [README](../samples/agentforge-consumer-sample/README.md) plus `.gitignore` with `generated/`. Copy those files into any empty GitHub consumer repository, or let the init script seed a local worktree from them.

## Option A — GitHub consumer repository

1. Create an empty repository on GitHub that is **not** [mirelesDavid/agent-orchestration](https://github.com/mirelesDavid/agent-orchestration). Suggested name: `agentforge-consumer-sample` under your user or org (for example `you/agentforge-consumer-sample`).
2. Add the template `.gitignore` and README from `samples/agentforge-consumer-sample/`, commit on `main`, and push.
3. Clone to a fixed path and export absolute `TARGET_DIR` and matching `GITHUB_REPOSITORY`.

**macOS example** (replace `you` with your GitHub login):

```bash
mkdir -p /Users/you/code
git clone git@github.com:you/agentforge-consumer-sample.git /Users/you/code/agentforge-consumer-sample
export TARGET_DIR=/Users/you/code/agentforge-consumer-sample
export GITHUB_REPOSITORY=you/agentforge-consumer-sample
```

**Linux example**:

```bash
mkdir -p /home/you/code
git clone git@github.com:you/agentforge-consumer-sample.git /home/you/code/agentforge-consumer-sample
export TARGET_DIR=/home/you/code/agentforge-consumer-sample
export GITHUB_REPOSITORY=you/agentforge-consumer-sample
```

Finish token scopes, `origin` checks, and verification in [consumer-checkout-setup.md](consumer-checkout-setup.md). Run the forge via [consumer-entrypoints.md](consumer-entrypoints.md) and set `TEST_COMMAND` from [consumer-test-command.md](consumer-test-command.md).

## Option B — Local bare remote + worktree (no GitHub)

From the forge clone, create a consumer worktree with no API tokens:

```bash
chmod +x scripts/init-consumer-target.sh
scripts/init-consumer-target.sh
```

Optional first argument is the parent directory (default `~/agentforge-consumer-local`). The script creates:

- `~/agentforge-consumer-local/bare.git` — bare remote
- `~/agentforge-consumer-local/worktree` — checkout with `generated/` gitignored

It prints **`TARGET_DIR`** as an absolute path, for example:

```text
TARGET_DIR=/Users/you/agentforge-consumer-local/worktree
```

Use that value in the dashboard form or:

```bash
export TARGET_DIR=/Users/you/agentforge-consumer-local/worktree
```

Local smoke covers `execute` writing `generated/<branch>.py` under `TARGET_DIR` and optional `TEST_COMMAND` in that directory. Opening a pull request on GitHub still requires a real `GITHUB_REPOSITORY`, `GITHUB_TOKEN`, and a consumer `origin` that points at GitHub (Option A).

## Quick link table

| Goal | Use |
|------|-----|
| Template files | `samples/agentforge-consumer-sample/` |
| Local `TARGET_DIR` without GitHub | `scripts/init-consumer-target.sh` → printed path |
| GitHub `TARGET_DIR` | Clone URL `git@github.com:you/agentforge-consumer-sample.git` and matching `GITHUB_REPOSITORY` |
| Checkout steps | [consumer-checkout-setup.md](consumer-checkout-setup.md) |
| `TEST_COMMAND` strings | [consumer-test-command.md](consumer-test-command.md) |
| `main.py` / dashboard | [consumer-entrypoints.md](consumer-entrypoints.md) |