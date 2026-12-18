# Consumer checkout setup

Use this recipe once per consumer repository. The forge stays [mirelesDavid/agent-orchestration](https://github.com/mirelesDavid/agent-orchestration). The consumer is any other GitHub repository whose clone you point `TARGET_DIR` at. Overview is in [consumer-workflow.md](consumer-workflow.md). After setup, follow [consumer-entrypoints.md](consumer-entrypoints.md) for `main.py` or the dashboard, then [consumer-smoke.md](consumer-smoke.md) to confirm Milestone 1 success.

**Warning.** Do not set `TARGET_DIR` to your agent-orchestration clone for real tasks. Publish would push `agentforge-*` branches and open pull requests against the framework repository. Use a separate consumer checkout. Point `TARGET_DIR` at the framework clone only when you are deliberately exercising that path in tests.

## 1. Create or clone the consumer repository

Pick a GitHub repository that is **not** `mirelesDavid/agent-orchestration`. An empty repository is fine.

The recommended template and a local smoke script (bare remote + worktree, no secrets) are in [consumer-sample-target.md](consumer-sample-target.md). Template files are in `samples/agentforge-consumer-sample/`.

Create one on GitHub, or use an existing project repo. Clone it to a fixed location on disk.

**macOS example**

```bash
mkdir -p /Users/you/code
cd /Users/you/code
git clone git@github.com:you/my-consumer.git
```

**Linux example**

```bash
mkdir -p /home/you/code
cd /home/you/code
git clone git@github.com:you/my-consumer.git
```

Use HTTPS remotes if you prefer. `origin` must be the consumer repository URL.

## 2. Ignore generated snippets

Agentforge writes under `generated/` in `TARGET_DIR`. That directory must not be tracked.

Add this line to `.gitignore` in the consumer clone (create the file if needed):

```
generated/
```

Commit and push `.gitignore` so the ignore rule is on the default branch before your first agentforge run. Publish force-adds a single `generated/<branch>.py` file when opening a pull request.

## 3. Confirm `origin` and push credentials

In the consumer clone:

```bash
git remote -v
```

You should see `origin` fetch and push URLs for `you/my-consumer` (your owner and name). There must be an `origin` remote so publish can push the `agentforge-*` branch and open a pull request on that repository.

On the machine where you run agentforge (forge clone), set:

- `GITHUB_REPOSITORY` to the consumer `owner/name` (for example `you/my-consumer`). This must be the same repository as the `origin` remote in the clone you use for `TARGET_DIR` (see [consumer-workflow.md](consumer-workflow.md)).
- `GITHUB_TOKEN` to a credential Git can use for `git push` to `origin` and that can call the GitHub REST API for pull requests.

`GITHUB_REPOSITORY` and `GITHUB_TOKEN` apply to the whole agentforge process. The dashboard can set a different `TARGET_DIR` per run, but every publish in that process shares one `GITHUB_REPOSITORY`.

**Classic personal access token.** Scope `repo` (full control of private repositories) covers push and pull request creation for a private consumer. For a public consumer, `public_repo` is enough for public repositories.

**Fine-grained personal access token.** Grant this repository **Contents** (read and write) and **Pull requests** (read and write). Git push over HTTPS must authenticate as that token (for example `https://x-access-token:TOKEN@github.com/you/my-consumer.git` as `origin`, or a credential helper).

Missing or invalid `GITHUB_TOKEN`, or a `GITHUB_REPOSITORY` that does not match `owner/name`, skips publish. HTTP errors from GitHub still fail the run.

## 4. Set an absolute `TARGET_DIR`

`TARGET_DIR` must be the **absolute** path to the consumer clone, not a relative path.

**macOS**

```bash
export TARGET_DIR=/Users/you/code/my-consumer
export GITHUB_REPOSITORY=you/my-consumer
```

**Linux**

```bash
export TARGET_DIR=/home/you/code/my-consumer
export GITHUB_REPOSITORY=you/my-consumer
```

Put `GITHUB_REPOSITORY` and `GITHUB_TOKEN` in the forge shell or `.env`. Put `TARGET_DIR` there, in `.env`, or in the `web.py` home form for a single run. The dashboard stores per-run `TARGET_DIR` and `TEST_COMMAND` in the checkpointer sqlite, not `GITHUB_REPOSITORY` or `GITHUB_TOKEN`.

## 5. Verify before the first run

From the consumer clone (`cd "$TARGET_DIR"`):

```bash
git remote -v
test ! -d generated || test -z "$(ls -A generated 2>/dev/null)" && echo "generated/ empty or absent"
```

`origin` should list the consumer GitHub URL. `generated/` should not exist yet, or it should be empty. Agentforge creates `generated/` on first `execute` and writes `generated/<branch>.py` there.

From the forge clone, confirm the path exists:

```bash
test -d "$TARGET_DIR/.git" && echo "TARGET_DIR is a git checkout"
```

After a successful run with publish enabled, the consumer still keeps `generated/` gitignored locally. The snippet appears on the `agentforge-*` branch and in the opened pull request, not as a commit on your default branch until you merge (framework policy keeps those pull requests unmerged during development).

## 6. Optional `TEST_COMMAND`

To gate publish on a consumer-side check, set `TEST_COMMAND` for the run. It runs in `TARGET_DIR` after the snippet. Non-zero exit appends to `stderr` and skips publish until stderr is empty.

Copy-ready examples (minimal `python -I` on `generated/agentforge-*.py`, optional `pytest`), dashboard form values, and `main.py` exports are in [consumer-test-command.md](consumer-test-command.md).

Further behavior is in [DECISIONS.md](../DECISIONS.md) and [consumer-workflow.md](consumer-workflow.md).