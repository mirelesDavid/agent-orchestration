# Consumer entrypoints (`main.py` and dashboard)

Use this after [consumer-checkout-setup.md](consumer-checkout-setup.md). Forge vs consumer overview is in [consumer-workflow.md](consumer-workflow.md). Copy-ready `TEST_COMMAND` strings are in [consumer-test-command.md](consumer-test-command.md). After a full run, verify success with [consumer-smoke.md](consumer-smoke.md).

Both entrypoints run the same LangGraph graph. They differ in how you set `TASK`, `APPROVAL`, `TARGET_DIR`, and optional `TEST_COMMAND`, and in where approval happens.

## Environment variables

| Variable | Scope | Role |
|----------|--------|------|
| `ANTHROPIC_API_KEY` | Process | Required for planner, coder, and reviewer |
| `GITHUB_TOKEN` | Process | Git push and pull request API; missing token skips publish |
| `GITHUB_REPOSITORY` | Process | `owner/name` for the pull request API; must match `TARGET_DIR`’s `origin` |
| `TARGET_DIR` | CLI or per dashboard thread | Absolute path to the consumer clone; empty uses a temp directory |
| `TASK` | CLI (`main.py` only) | Task text; default `add a hello function` |
| `APPROVAL` | CLI (`main.py` only) | `approve` or `reject`; otherwise `main.py` prompts on a TTY |
| `TEST_COMMAND` | CLI or per dashboard thread | Optional shell command in `TARGET_DIR` after the snippet; non-zero exit skips publish |

Process-wide variables come from the shell or forge `.env` when the process starts. The dashboard home form sets `TARGET_DIR` and `TEST_COMMAND` only for that run’s thread; it does not override `GITHUB_TOKEN` or `GITHUB_REPOSITORY`.

### Framework repo with empty `TARGET_DIR`

When `GITHUB_REPOSITORY` is `mirelesDavid/agent-orchestration` (any casing) and `TARGET_DIR` is empty or whitespace, **publish skips** so this forge repository does not receive `generated/<branch>.py` commits or API writes. That path is for local graph testing in a temp directory. To open an `agentforge-*` pull request on the consumer, set `GITHUB_REPOSITORY` to the consumer `owner/name` and set `TARGET_DIR` to that clone.

## CLI (`main.py`)

### Example command block

Run from the **forge** clone with a venv active. Replace paths, repository, task, and token with yours.

```bash
export ANTHROPIC_API_KEY=sk-ant-...
export GITHUB_TOKEN=ghp_...
export GITHUB_REPOSITORY=you/my-consumer
export TARGET_DIR=/Users/you/code/my-consumer
export TASK='add a function that prints hello'
export TEST_COMMAND='python -I "$(ls -1t generated/agentforge-*.py 2>/dev/null | head -1)"'
APPROVAL=approve .venv/bin/python main.py
```

Use single quotes around `TEST_COMMAND` so the shell that launches `main.py` does not expand `$(...)` early. Agentforge runs the stored string in a subshell with cwd `TARGET_DIR` during `execute`. You can put `TEST_COMMAND` and `TARGET_DIR` in `.env` instead of exporting them each time. Omit `TEST_COMMAND` to run only the snippet. Omit `APPROVAL` to answer `approve` or `reject` when the run pauses at the gate.

### End-to-end steps (CLI)

1. Finish [consumer-checkout-setup.md](consumer-checkout-setup.md): consumer clone on disk, `generated/` gitignored, `origin` pointing at `you/my-consumer`, and `git remote -v` matches `GITHUB_REPOSITORY`.
2. In the forge clone, install the package (`python -m venv .venv` and `.venv/bin/pip install -e .` if you have not already).
3. Set `ANTHROPIC_API_KEY`, `GITHUB_TOKEN`, and `GITHUB_REPOSITORY` in the environment or forge `.env`.
4. Set `TARGET_DIR` to the **absolute** path of the consumer clone and set `TASK` to what you want built.
5. Optionally set `TEST_COMMAND` (see [consumer-test-command.md](consumer-test-command.md)).
6. Run `.venv/bin/python main.py`, or set `APPROVAL=approve` to skip the interactive prompt.
7. When the run prints `paused:` with review output, approve or reject (or rely on `APPROVAL`).
8. After the graph finishes, check stdout/stderr in the terminal. Empty stderr and a set token plus repository are required for publish.
9. On the consumer, confirm `generated/<branch>.py` exists locally (gitignored) and that an `agentforge-*` pull request opened on GitHub when publish did not skip.

## Dashboard (`web.py`)

The dashboard stores per-run `TARGET_DIR` and `TEST_COMMAND` in the checkpointer sqlite (`run_env` table). Those values overlay `os.environ` only during graph invocations on that thread. **`/run/{thread_id}/decide` reuses the overlays from `/start`**, including after you stop and restart `uvicorn` on the same forge clone, as long as `.agentforge/checkpoints.sqlite` is unchanged. Details are in [DECISIONS.md](../DECISIONS.md#dashboard). `eval.py` checks this as “reuse dashboard overlays after a restart”.

### End-to-end steps (dashboard)

1. Finish [consumer-checkout-setup.md](consumer-checkout-setup.md) for the consumer repository.
2. In the forge clone, set `ANTHROPIC_API_KEY`, `GITHUB_TOKEN`, and `GITHUB_REPOSITORY` in the environment or `.env` (process-wide for every dashboard run in that process).
3. Start the server: `.venv/bin/uvicorn web:app --host 127.0.0.1 --port 8000`.
4. Open `http://127.0.0.1:8000`.
5. On the home form, enter **task**, **TARGET_DIR** (absolute consumer path), and optionally **TEST_COMMAND** (paste from [consumer-test-command.md](consumer-test-command.md)), then submit. That POSTs to `/start` and opens a new thread.
6. Open the run from the home list. When the run is paused at the gate, use **approve** or **reject** on `/run/{thread_id}/decide`.
7. After the graph completes, read **stdout**, **stderr**, **branch**, and **pr_url** on the run page. Non-empty stderr or a failing `TEST_COMMAND` keeps **pr_url** empty.
8. Optional restart check: stop `uvicorn`, start it again, open the same paused run, and approve. Execute still uses the **TARGET_DIR** and **TEST_COMMAND** from step 5, not whatever is in your shell after restart.
9. On the consumer, verify `generated/<branch>.py` and the `agentforge-*` pull request when publish succeeded.

To target a different GitHub repository, restart the dashboard with updated `GITHUB_REPOSITORY` and `GITHUB_TOKEN`. Two concurrent threads cannot publish to two different repositories in one process.

## See also

- [consumer-workflow.md](consumer-workflow.md) — two-repo model and `GITHUB_REPOSITORY` vs `TARGET_DIR`
- [consumer-test-command.md](consumer-test-command.md) — `TEST_COMMAND` examples and publish gating
- [DECISIONS.md](../DECISIONS.md) — skip-publish, dashboard overlays, git publish