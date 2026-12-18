# Consumer `TEST_COMMAND`

Use this after [consumer-checkout-setup.md](consumer-checkout-setup.md). Overview of forge vs consumer is in [consumer-workflow.md](consumer-workflow.md). End-to-end `main.py` and dashboard steps are in [consumer-entrypoints.md](consumer-entrypoints.md). Sandbox and publish rules are in [DECISIONS.md](../DECISIONS.md).

`TEST_COMMAND` is an optional shell command agentforge runs **after** the snippet, with **current working directory** set to `TARGET_DIR`. When `TARGET_DIR` is set, `execute` has already written the snippet to `generated/<branch>.py`, where `<branch>` is `agentforge-` plus eight lowercase hex characters (for example `agentforge-a1b2c3d4`). The same run reuses that branch name and overwrites the same file on a second `execute`.

Leave `TEST_COMMAND` empty to run only the snippet. A blank value skips the extra command.

## When publish runs

Publish opens the consumer `agentforge-*` pull request only when `execute` finishes with **empty `stderr`**.

If `TEST_COMMAND` exits non-zero, agentforge appends text to `stderr` starting with `TEST_COMMAND exited` and the exit code, optionally followed by the command’s own stderr or stdout. That makes `stderr` non-empty, so **`publish` skips** and `pr_url` stays empty. The same skip applies when the snippet itself errors or when `TEST_COMMAND` times out (after 5 seconds).

This is the milestone success metric: a consumer pull request is created only when stderr is empty after execute (snippet plus optional test).

A failed test can still trigger **one repair** when `attempts` is `1` and stderr is non-empty. The graph may send the run back to `coder` once. After a second failed execute, the run still reaches `publish`, but publish skips because stderr is still non-empty.

`TEST_COMMAND` does not receive `ANTHROPIC_API_KEY`. Use consumer-local tests only.

## Example commands (`my-consumer` layout)

These assume the sample consumer from [consumer-sample-target.md](consumer-sample-target.md) (or [consumer-checkout-setup.md](consumer-checkout-setup.md)): absolute `TARGET_DIR` pointing at your clone or local worktree (for example `/Users/you/agentforge-consumer-local/worktree` after `scripts/init-consumer-target.sh`), `generated/` in `.gitignore`, and snippets under `generated/agentforge-*.py`.

### Minimal: run the new snippet with `python -I`

Runs the newest generated snippet file in isolation mode (no user site packages), matching how agentforge runs the snippet itself:

```bash
python -I "$(ls -1t generated/agentforge-*.py 2>/dev/null | head -1)"
```

Copy this as a single line into the dashboard **TEST_COMMAND** field or into your shell `export`. The command uses the shell because agentforge invokes `TEST_COMMAND` with `shell=True`.

If no matching file exists yet, the subshell fails and publish skips. That is expected before the first successful `execute` on the run.

### Better: consumer test suite

When the consumer repository already has tests, point at that entrypoint instead of executing the snippet file directly:

```bash
python -m pytest -q
```

Use `python -m unittest discover -s tests -q`, `make test`, or any other command that exits `0` when the checkout is healthy. The command still runs with cwd `TARGET_DIR`, so it sees the new `generated/<branch>.py` on disk even though that path is gitignored.

## Set `TEST_COMMAND` in the dashboard

Start the forge dashboard from the agent-orchestration clone:

```bash
.venv/bin/uvicorn web:app --host 127.0.0.1 --port 8000
```

On `http://127.0.0.1:8000`, the home form has **task**, **TARGET_DIR**, and **TEST_COMMAND**.

Example for one run (paths for macOS; adjust for Linux):

- **task:** `add a function that prints hello`
- **TARGET_DIR:** `/Users/you/code/my-consumer`
- **TEST_COMMAND:** paste the [minimal `python -I` command](#minimal-run-the-new-snippet-with-python--i) from above

`GITHUB_REPOSITORY` and `GITHUB_TOKEN` are **not** on this form. Set them in the forge environment or `.env` before starting `web.py` (see [consumer-checkout-setup.md](consumer-checkout-setup.md)).

Per-run `TARGET_DIR` and `TEST_COMMAND` are stored in the checkpointer sqlite and reused when you approve the gate, including after restarting `web.py`.

## Set `TEST_COMMAND` for `main.py`

From the forge clone, export the consumer path, repository slug, token, and test command, then run the CLI graph:

```bash
export TARGET_DIR=/Users/you/code/my-consumer
export GITHUB_REPOSITORY=you/my-consumer
export GITHUB_TOKEN=ghp_...
export TEST_COMMAND='python -I "$(ls -1t generated/agentforge-*.py 2>/dev/null | head -1)"'

APPROVAL=approve .venv/bin/python main.py
```

Use single quotes around `TEST_COMMAND` so the shell that launches `main.py` does not expand `$(...)` early. Agentforge runs the stored string in a subshell inside `TARGET_DIR` during `execute`.

You can put `TEST_COMMAND` in the forge `.env` together with `TARGET_DIR` when you prefer not to pass it on every invocation.

## See also

- [consumer-workflow.md](consumer-workflow.md) — per-thread vs process-wide env
- [consumer-checkout-setup.md](consumer-checkout-setup.md) — clone, `.gitignore`, and `origin`
- [DECISIONS.md](../DECISIONS.md) — sandbox, `TEST_COMMAND` stderr shape, skip-publish