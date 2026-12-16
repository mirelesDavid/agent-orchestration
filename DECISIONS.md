# Design choices

## Package layout

The import package is `agentforge`. It lives in `src/agentforge`. `graph.py` holds `GraphState`, the nodes, and `build_graph`. `sandbox.py` runs the snippet. `github.py` opens the pull request. `main.py` stays at the repository root.

## pyproject.toml

`pyproject.toml` is the install definition. `pip install -e .` puts `agentforge` on the import path. A requirements file would list `langgraph` and would still need a second step to make the package importable.

## State

`GraphState` fields are strings. `task` is the input. `plan` is what `planner` writes. `code` is what `coder` writes. `review` is what `reviewer` writes. `approval` is what `gate` writes after a human answers. `stdout` and `stderr` are what `execute` writes. `pr_url` is what `publish` writes. `attempts` counts executions. `main.py` starts every field except `task` as an empty string, so every field exists on the first call.

## Edges

START goes to `planner`. `planner` goes to `coder`. `coder` goes to `reviewer`. `reviewer` goes to `gate`. `gate` goes to `execute` when `approval` is `approve`, and to END otherwise. `execute` increments `attempts`. When `stderr` is non-empty and `attempts` is `1`, `execute` goes back to `coder`. That call receives the failed code and the stderr. `reviewer`, `gate`, and `execute` then run again. Any other `execute` result goes to `publish`, including a second failure. `attempts` is `2` after that second run, so a third trip to `coder` does not happen. `publish` goes to END. `planner` reads `task`. The first `coder` call reads `plan`. `reviewer` reads `code`. `gate` shows `review`, `code`, `attempts`, and `stderr`, then waits. The first pause has empty `attempts` and `stderr`. After a failed first execute, the second pause has `attempts` `1` and that execute stderr. `execute` reads `code`. A failed `TEST_COMMAND` is part of the stderr `execute` stores. `publish` reads `task`, `code`, `stdout`, and `stderr`.

## Approval

`build_graph` compiles with a SQLite checkpointer at `.agentforge/checkpoints.sqlite`, so `gate` can pause. That directory is gitignored. A new process with the same thread id reads the same pause. `main.py` passes thread id `local`. On the pause it prints `paused:` and the interrupt value from `gate`: `review`, `code`, `attempts`, and `stderr`. It resumes with `approve` or `reject`.

Set `APPROVAL` to one of those two words to answer without a prompt. At a terminal, the script asks. Any other answer, including a missing `APPROVAL` when stdin is not a terminal, is stored as `reject`.

## Sandbox

`execute` takes the last fenced Python block in `code`. When there is no Python fence, it takes the first fence of any kind, or the whole string when there is no fence. It runs that file with `python -I`. When `TARGET_DIR` is empty, the file is `snippet.py` in a temporary directory, and that directory is deleted after the run. When `TARGET_DIR` is set, `run_python` creates `generated/` under that directory if needed, writes `generated/<branch>.py` with `snippet_path`, and uses `TARGET_DIR` as the working directory. The branch name is `agentforge-` plus eight hex characters. That directory is not deleted. Other files under it stay. `generated/` is not removed. `generated/snippet.py` is not used. `GraphState` has no `branch` field. `publish` still mints its own GitHub branch. The child environment is `PATH` and `PYTHONNOUSERSITE`. `ANTHROPIC_API_KEY` is not passed in. The process stops after 5 seconds. Each stream is kept to 4000 characters. This is a separate process with a timeout, not a container. A `reject` leaves `stdout`, `stderr`, and `pr_url` empty. When `TEST_COMMAND` is non-empty after stripping whitespace, `run_python` runs that command through the shell in the same working directory after the snippet. When the snippet ran in a temporary directory, the command runs before that directory is deleted. Exit 0 leaves the snippet stdout and stderr unchanged. A non-zero exit appends text to stderr that starts with `TEST_COMMAND exited` and the status, so the text is non-empty even when the command prints nothing. A timeout appends `TEST_COMMAND timed out after 5 seconds.` to stderr. The combined stderr is clipped to 4000 characters. The command inherits the parent environment. It stops after 5 seconds. A missing or blank `TEST_COMMAND` runs nothing, and `execute` stays as it was.

## Pull request

`publish` runs after a clean `execute`. A non-empty `stderr` skips it and leaves `pr_url` empty. A failed `TEST_COMMAND` leaves stderr non-empty, so `publish` skips. Missing `GITHUB_TOKEN`, or a `GITHUB_REPOSITORY` that is not `owner/name`, is the same skip. `open_pull_request` returns an empty string in that case and does not call GitHub. HTTP errors from GitHub still raise. Otherwise it creates branch `agentforge-` plus eight hex characters, writes `generated/<branch>.py`, and opens a pull request against the repository's default branch. Each run has its own path, so a merged pull request does not block the next one. `generated/snippet.py` is not used.

`GITHUB_TOKEN` is the credential. `GITHUB_REPOSITORY` is `owner/name`. `github.py` reads them from the environment, or from `.env` in the repository root, the same way `complete()` reads `ANTHROPIC_API_KEY`.

## Dashboard

`web.py` is a FastAPI app at the repository root. It compiles the graph on first use. The home page lists each stored thread from the SQLite checkpointer: thread id, task, and whether that run is paused, approved, or rejected. Opening a row shows the same fields as before: `task`, `plan`, `code`, `review`, `approval`, `stdout`, `stderr`, `pr_url`, and `attempts`. A snapshot with `__interrupt__` is the pause. The paused value is `review`, `code`, `attempts`, and `stderr`. Approve and reject are the same words `gate` already accepts. Any other answer is stored as `reject`.

## Evaluation

`eval.py` holds four fixed tasks. Each task has source text and an expected stdout. The harness takes the last Python fence, or the first fence of any kind when there is no Python fence, or the whole string when there is no fence, and runs it with `run_python`. A case passes when stdout matches and stderr is empty. Two more cases drive `execute` and `after_execute` with fixed snippets. The first snippet raises `ZeroDivisionError`. The repair snippet prints `Hello, World!`. A second failure stays on the failing snippet, leaves `pr_url` empty, and visits `coder` twice. One more case checks that `snippet_path` returns `generated/<branch>.py` and not `generated/snippet.py`. Another sets `TASK` to `print 2` and checks `chosen_task`. One more sets `TARGET_DIR` to a directory that already has `keep-me.txt`, runs a fixed print, and checks stdout, empty stderr, one new `generated/agentforge-*.py` whose contents are the source, and that the sentinel is still there. It then restores `TARGET_DIR` the same way the `TASK` case restores `TASK`, runs `run_python` again, and checks that the same generated file is still the only one. One more pops `GITHUB_TOKEN` and `GITHUB_REPOSITORY`, changes to a temporary directory with no `.env`, and drives `publish` with empty stderr. It checks that `publish` does not raise, `pr_url` is empty, and stdout contains `pull request: skipped`. It also covers a missing token with a valid repository name, a missing repository, and a repository name that is not `owner/name`. One more injects two snapshots into a stub graph and checks that the dashboard home page shows two rows. One more stubs planner, coder, and reviewer, uses the real `gate` with a MemorySaver, and resumes `approve` once. The second pause value has `attempts` `1` and stderr with `ZeroDivisionError`. The dashboard pause page for that snapshot includes those strings. Three more cases set `TEST_COMMAND` and drive the real `execute` node. They stub `publish` the same way as the repair cases. `pr_url` is `reached` only when stderr is empty. One command exits 1 when `snippet.py` is in the working directory, and `pr_url` stays empty. One command exits 0 when that file is present, and `pr_url` is `reached`. One sets `TARGET_DIR` and exits 1 when `generated` is in that directory, and `pr_url` stays empty. Those cases save `TEST_COMMAND` and `TARGET_DIR`, then restore both. The model is not called, so the check stays fixed and no pull request is opened. Pull requests run `eval.py` through `.github/workflows/eval.yml`.

## Invoke

`main.py` invokes the graph, then resumes it after the pause. It reads `TASK` from the environment when that value is set, and otherwise uses `add a hello function`.

## Model

`complete()` calls the Anthropic Messages API. The model id is `claude-haiku-5-5`, which is the cheapest current Claude model. The key is `ANTHROPIC_API_KEY`, from the environment or from a `.env` file in the repository root. That file is gitignored.

`planner` asks for a one-sentence plan of `task`. `coder` asks for a few lines of Python from `plan`. `reviewer` asks for `accept` or `reject`, then one sentence, about `code`.

## Prints

`planner` prints `planner: ` and the plan. `coder` prints `coder: ` and the code, including the repair call. `reviewer` prints `reviewer: ` and the note. `main.py` prints `paused:` and the value `gate` is waiting on, including `attempts` and `stderr`. It resumes until the graph has no pause left, so a repair can ask a second time. After the answer, `gate` prints `approval: ` and the decision. On `approve`, `execute` prints `stdout:` and `stderr:`. `publish` prints `pull request:` and the URL, or `pull request: skipped` when `stderr` is not empty or the pull request URL is empty. `main.py` prints the final state.
