# Forge and consumer

Agentforge uses two git repositories. Clone the forge to run the graph. Point `TARGET_DIR` at a different checkout so snippets and pull requests land there.

## Forge

The forge is [mirelesDavid/agent-orchestration](https://github.com/mirelesDavid/agent-orchestration). That clone holds the LangGraph graph, `web.py` dashboard, SQLite checkpointer, and `eval.py`. Framework pull requests land here. A run does not commit `generated/*.py` into this repository.

## Consumer

The consumer is a separate git clone. Set `TARGET_DIR` to that path. `execute` writes `generated/<branch>.py` there and uses that directory as the working directory. `TEST_COMMAND` runs there after the snippet. A non-zero `TEST_COMMAND` exit fills `stderr` and skips publish. Example commands and dashboard or `main.py` setup are in [consumer-test-command.md](consumer-test-command.md). When the checkout has an `origin` remote, `publish` commits only that file, pushes the `agentforge-*` branch, and opens a pull request on the consumer. It does not write snippet files into the forge with the contents API.

Set `GITHUB_REPOSITORY` to the consumer `owner/name`. That is the GitHub repository the pull request API uses.

### Match `GITHUB_REPOSITORY` to `TARGET_DIR`

Git publish uses two paths that must name the **same** GitHub repository.

- `TARGET_DIR` is a local clone with an `origin` remote. `publish` runs `git push` to that remote for the `agentforge-*` branch.
- `GITHUB_REPOSITORY` is `owner/name` for `POST /repos/{owner}/{repo}/pulls`.

Set `GITHUB_REPOSITORY=owner/consumer-repo` and set `TARGET_DIR` to a clone whose `origin` points at that same `owner/consumer-repo`. A mismatch is a footgun. Git can push to one repository while the API opens a pull request on another, or publish can fail in confusing ways. There is no automatic check that `origin` matches `GITHUB_REPOSITORY`.

Step-by-step setup for a fresh consumer repository (clone, `.gitignore`, `origin`, token scopes, absolute `TARGET_DIR`, verification) is in [consumer-checkout-setup.md](consumer-checkout-setup.md). Numbered end-to-end flows for `main.py` and `web.py` are in [consumer-entrypoints.md](consumer-entrypoints.md). The Milestone 1 smoke checklist aligned with [tracking issue #38](https://github.com/mirelesDavid/agent-orchestration/issues/38) is in [consumer-smoke.md](consumer-smoke.md).

### Environment scope

`GITHUB_REPOSITORY` and `GITHUB_TOKEN` are **process-wide**. They come from the shell environment or from `.env` in the forge clone when the process starts. The dashboard does not store per-thread overrides for them.

`TARGET_DIR` and `TEST_COMMAND` are **per dashboard thread**. The home form sets them for that run. Values are stored in the checkpointer sqlite and reused on approve. They temporarily overlay `os.environ` only during graph invocations on that thread.

Today you cannot run two concurrent dashboard threads that publish to two different GitHub repositories. Each thread can point at a different consumer checkout, but every publish call shares the same `GITHUB_REPOSITORY` for that process. To target another consumer repo, restart the dashboard with different `GITHUB_REPOSITORY` and `GITHUB_TOKEN`, or run one consumer at a time.

Leave `TARGET_DIR` empty to run in a temporary directory. When `GITHUB_REPOSITORY` is `mirelesDavid/agent-orchestration` and `TARGET_DIR` is empty, publish skips so this repository does not get `generated/<branch>.py`.

## Policy

`agentforge-*` pull requests stay unmerged. Merge only framework changes on the forge.

Sandbox, skip-publish, and git publish details are in [DECISIONS.md](../DECISIONS.md).
