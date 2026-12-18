# agentforge

Agentforge is a LangGraph graph of `planner`, `coder`, `reviewer`, `gate`, `execute`, and `publish` on `claude-haiku-5-5`. The graph pauses at a human `gate`. A `python -I` sandbox runs the snippet. The graph allows one repair. Each run uses a unique `generated/<branch>.py` path. When `TARGET_DIR` is set, the sandbox writes and runs that file in that directory. Pull requests run `eval.py` through `.github/workflows/eval.yml`. Publish is skipped when `GITHUB_TOKEN` or `GITHUB_REPOSITORY` is missing. `agentforge-*` pull requests stay unmerged.

## Forge and consumer

Clone this repository to run agentforge. Generated snippets land in a different git checkout.

The forge is `mirelesDavid/agent-orchestration`. It holds the graph, dashboard, checkpointer, and eval harness.

The consumer is a separate clone. Set `TARGET_DIR` to that path and set `GITHUB_REPOSITORY` to that clone’s `owner/name`. Git push uses `TARGET_DIR`’s `origin`; the pull request API uses `GITHUB_REPOSITORY`; both must name the same repository. A mismatch raises before push. The sandbox writes `generated/<branch>.py` there. `TEST_COMMAND` runs there. Publish opens an `agentforge-*` pull request on that origin. Those pull requests stay unmerged. `GITHUB_REPOSITORY` and `GITHUB_TOKEN` are process-wide; the dashboard can set `TARGET_DIR` per thread but not two different GitHub repos at once.

The two-repo workflow is in [docs/consumer-workflow.md](docs/consumer-workflow.md). End-to-end steps for `main.py` and the dashboard are in [docs/consumer-entrypoints.md](docs/consumer-entrypoints.md). Consumer checkout setup is in [docs/consumer-checkout-setup.md](docs/consumer-checkout-setup.md). A concrete sample `TARGET_DIR` (template repo and local init script) is in [docs/consumer-sample-target.md](docs/consumer-sample-target.md). Sample `TEST_COMMAND` values for the consumer checkout are in [docs/consumer-test-command.md](docs/consumer-test-command.md). The Milestone 1 operator smoke checklist (maps to tracking [issue #38](https://github.com/mirelesDavid/agent-orchestration/issues/38)) is in [docs/consumer-smoke.md](docs/consumer-smoke.md). Skip-publish and git publish details are in [DECISIONS.md](DECISIONS.md).

## Install

Run these commands from the repository root.

```
python -m venv .venv
.venv/bin/pip install -e .
```

## Environment

`ANTHROPIC_API_KEY`, `GITHUB_TOKEN`, and `GITHUB_REPOSITORY` can be set in the environment or in `.env`. Set `TASK`, `APPROVAL`, and `TARGET_DIR` in the environment.

- `ANTHROPIC_API_KEY` is required for `main.py` and `web.py`.
- `TASK` replaces `add a hello function`.
- `APPROVAL` is `approve` or `reject`. At a terminal, `main.py` asks. Any other answer is stored as `reject`.
- `TARGET_DIR` writes `generated/<branch>.py` and uses that working directory. Leave `TARGET_DIR` empty to use a temporary directory.
- `GITHUB_REPOSITORY` is `owner/name`. Missing `GITHUB_TOKEN` or `GITHUB_REPOSITORY` skips publish. When `GITHUB_REPOSITORY` is `mirelesDavid/agent-orchestration` and `TARGET_DIR` is empty, publish skips so this repository does not get `generated/<branch>.py`. Set `TARGET_DIR` to another checkout to open an `agentforge-*` pull request. Those pull requests stay unmerged.

## Run main.py

```
.venv/bin/python main.py
```

To skip the prompt, set `APPROVAL`.

```
APPROVAL=approve .venv/bin/python main.py
```

## Run eval.py

```
.venv/bin/python eval.py
```

`.github/workflows/eval.yml` runs that command on pull requests. You do not need `ANTHROPIC_API_KEY` for this command.

## Run web.py

```
.venv/bin/uvicorn web:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. `web.py` runs the same graph and lists stored runs. The home form accepts `TARGET_DIR` and `TEST_COMMAND` for that run without changing the shell environment afterward. Those values live in the checkpointer sqlite, so `/run/{id}/decide` after a new process still uses the overlay from `/start`. `TEST_COMMAND` does not receive `ANTHROPIC_API_KEY`.

## Design choices

Package layout, graph edges, the sandbox, skip-publish, and the two-repo model are in [DECISIONS.md](DECISIONS.md).
