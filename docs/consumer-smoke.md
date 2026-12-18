# Consumer smoke checklist (Milestone 1)

Use this checklist to confirm [Milestone 1 — consumer-repo workflow](https://github.com/mirelesDavid/agent-orchestration/issues/38) on a real setup. It maps **1:1** to the tracking issue success metric. A human operator or a **Mac Cursor agent** with shell access can run it step by step.

**Read first:** [consumer-checkout-setup.md](consumer-checkout-setup.md), then [consumer-entrypoints.md](consumer-entrypoints.md). Sample `TARGET_DIR` without GitHub is optional via [consumer-sample-target.md](consumer-sample-target.md).

## Before you start

- [ ] **Forge clone** — You are in a checkout of [mirelesDavid/agent-orchestration](https://github.com/mirelesDavid/agent-orchestration) (this repo), with `.venv` installed (`python -m venv .venv` and `.venv/bin/pip install -e .`).
- [ ] **Consumer clone** — A separate git checkout exists; its `origin` is **not** the framework repo. See [consumer-checkout-setup.md](consumer-checkout-setup.md).
- [ ] **`generated/` gitignored** — Consumer `.gitignore` includes `generated/` and that commit is on the default branch.

Record paths for the run:

| Item | Example (macOS) |
|------|-----------------|
| Forge root | `/Users/you/agent-orchestration/agent-orchestration` |
| `TARGET_DIR` | `/Users/you/code/my-consumer` |
| `GITHUB_REPOSITORY` | `you/my-consumer` |

## Checklist (success metric)

Each item below matches one bullet in [issue #38](https://github.com/mirelesDavid/agent-orchestration/issues/38#issue-7090503309).

### 1. Secrets and consumer targeting

- [ ] **`ANTHROPIC_API_KEY`** set in the forge environment or forge `.env` (required for planner/coder/reviewer).
- [ ] **`GITHUB_TOKEN`** set with push + pull-request access to the **consumer** repository (see [consumer-checkout-setup.md](consumer-checkout-setup.md#3-confirm-origin-and-push-credentials)).
- [ ] **`GITHUB_REPOSITORY`** set to the consumer `owner/name` (not `mirelesDavid/agent-orchestration` for a real consumer run).
- [ ] **`TARGET_DIR`** set to the **absolute** path of the consumer clone (same repository as `origin` in that clone). Mismatch between `GITHUB_REPOSITORY` and `origin` is a footgun; see [consumer-workflow.md](consumer-workflow.md#match-github_repository-to-target_dir).

**Verify (forge shell):**

```bash
test -n "$ANTHROPIC_API_KEY" && echo "ANTHROPIC_API_KEY set"
test -n "$GITHUB_TOKEN" && echo "GITHUB_TOKEN set"
test -n "$GITHUB_REPOSITORY" && echo "GITHUB_REPOSITORY=$GITHUB_REPOSITORY"
test -d "$TARGET_DIR/.git" && echo "TARGET_DIR is a git checkout"
cd "$TARGET_DIR" && git remote get-url origin
```

The `origin` URL must correspond to `GITHUB_REPOSITORY`.

### 2. Run the graph (dashboard or `main.py`) and pass the approve gate

Pick **one** entrypoint:

- [ ] **CLI** — From the forge root: set `TASK`, optional `TEST_COMMAND`, then run `.venv/bin/python main.py` (or `APPROVAL=approve .venv/bin/python main.py` to skip the TTY prompt). Steps in [consumer-entrypoints.md](consumer-entrypoints.md#cli-mainpy).
- [ ] **Dashboard** — Start `.venv/bin/uvicorn web:app --host 127.0.0.1 --port 8000`, open `http://127.0.0.1:8000`, submit task + `TARGET_DIR` + optional `TEST_COMMAND`, then **approve** at the gate on `/run/{id}/decide`. Steps in [consumer-entrypoints.md](consumer-entrypoints.md#dashboard-webpy).

- [ ] **Approve gate** — Run reached the human gate and you chose **approve** (not reject).

### 3. Consumer checkout contains `generated/agentforge-<id>.py` after execute

After approve + execute (before or regardless of publish):

- [ ] On disk under `TARGET_DIR`, a file exists matching `generated/agentforge-*.py` (eight hex chars after the prefix). Example:

```bash
ls -1 "$TARGET_DIR"/generated/agentforge-*.py
```

The file is normally **gitignored** locally; publish still force-adds it on the `agentforge-*` branch when publish runs.

### 4. `TEST_COMMAND` behavior (if used)

- [ ] If you set `TEST_COMMAND`, it ran with cwd `TARGET_DIR` after the snippet (see [consumer-test-command.md](consumer-test-command.md)).
- [ ] On **success**, combined `stderr` from execute was **empty**, so publish was allowed to proceed.
- [ ] If `TEST_COMMAND` failed (non-zero exit), **`pr_url` stayed empty** and publish skipped until stderr is empty.

Optional: run the same command manually in the consumer clone to confirm it passes when the snippet is good.

### 5. Pull request on the consumer only; framework repo unchanged

- [ ] **Consumer GitHub** — A new pull request exists on **`GITHUB_REPOSITORY`** with branch name `agentforge-*` and snippet path `generated/agentforge-*.py` on that branch (git push + API, not contents API into the framework repo).
- [ ] **Framework repo** — **No** new `generated/*.py` committed or merged on `mirelesDavid/agent-orchestration` from this smoke run.

**Verify framework (forge root):**

```bash
cd /path/to/forge/clone
git status --short generated/
git log -1 --oneline -- generated/ || true
```

Working tree should not show new tracked `generated/*.py` from the run. CI and local policy keep snippet PRs off the framework default branch.

**Verify consumer PR:** open the `pr_url` from the run output or the consumer repo’s pull request list; confirm base is the consumer default branch and head is `agentforge-*`.

### 6. Do **not** merge the snippet pull request

- [ ] Leave the consumer **`agentforge-*` PR open** (unmerged). Milestone 1 policy: merge only **framework** documentation and code PRs on agent-orchestration; snippet PRs on the consumer stay unmerged during development. See [consumer-workflow.md](consumer-workflow.md#policy).

### 7. `eval.py` green (forge)

- [ ] From the forge root:

```bash
.venv/bin/python eval.py
```

Exit code `0`. This matches the milestone requirement that consumer-oriented cases stay green in CI (`.github/workflows/eval.yml` on framework PRs).

## Quick reference: mapping to issue #38

| #38 success item | This checklist section |
|------------------|-------------------------|
| Framework has no new `generated/*.py` from the run | §5 (framework verify) |
| Consumer checkout has `generated/agentforge-<id>.py` after approve + execute | §3 |
| `TEST_COMMAND` documented behavior; empty stderr → publish | §4 |
| `agentforge-*` PR on consumer (git + API) | §5 (consumer PR) |
| `eval.py` green | §7 |
| Do not merge snippet PR | §6 |

## Agent-friendly notes (macOS)

- Use **absolute** paths for `TARGET_DIR` (`/Users/...`).
- Export `GITHUB_REPOSITORY` and `GITHUB_TOKEN` in the forge process before `main.py` or `uvicorn`; the dashboard does not override them per thread.
- Quote `TEST_COMMAND` when exporting in zsh/bash so `$(...)` is not expanded at export time. Copy-ready strings are in [consumer-test-command.md](consumer-test-command.md).
- For local-only smoke without GitHub PRs, use [consumer-sample-target.md](consumer-sample-target.md) and `scripts/init-consumer-target.sh`; sections §5 (consumer PR) and §6 apply only after you add a real `GITHUB_TOKEN` and consumer `origin`.

## See also

- [consumer-workflow.md](consumer-workflow.md) — two-repo model
- [consumer-entrypoints.md](consumer-entrypoints.md) — `main.py` vs dashboard
- [consumer-test-command.md](consumer-test-command.md) — publish gating via `TEST_COMMAND`
- [DECISIONS.md](../DECISIONS.md) — sandbox, skip-publish, git publish