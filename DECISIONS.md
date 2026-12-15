# Design choices

## Package layout

The import package is `agentforge`. It lives in `src/agentforge`. `graph.py` holds `GraphState`, the nodes, and `build_graph`. `sandbox.py` runs the snippet. `github.py` opens the pull request. `main.py` stays at the repository root.

## pyproject.toml

`pyproject.toml` is the install definition. `pip install -e .` puts `agentforge` on the import path. A requirements file would list `langgraph` and would still need a second step to make the package importable.

## State

`GraphState` has seven strings. `task` is the input. `plan` is what `planner` writes. `code` is what `coder` writes. `review` is what `reviewer` writes. `approval` is what `gate` writes after a human answers. `stdout` and `stderr` are what `execute` writes. `pr_url` is what `publish` writes. `main.py` starts every field except `task` as an empty string, so every field exists on the first call.

## Edges

START goes to `planner`. `planner` goes to `coder`. `coder` goes to `reviewer`. `reviewer` goes to `gate`. `gate` goes to `execute` when `approval` is `approve`, and to END otherwise. `execute` goes to `publish`. `publish` goes to END. `planner` reads `task`. `coder` reads `plan`. `reviewer` reads `code`. `gate` shows `review` and `code`, then waits. `execute` reads `code`. `publish` reads `task`, `code`, `stdout`, and `stderr`.

## Approval

`build_graph` compiles with an in-memory checkpointer, so `gate` can pause. `main.py` passes thread id `local`. On the pause it prints `paused:` and the review and code. It resumes with `approve` or `reject`.

Set `APPROVAL` to one of those two words to answer without a prompt. At a terminal, the script asks. Any other answer, including a missing `APPROVAL` when stdin is not a terminal, is stored as `reject`.

## Sandbox

`execute` takes the first fenced Python block in `code`, or the whole string when there is no fence. It runs that file with `python -I` in a temporary directory. The child environment is `PATH` and `PYTHONNOUSERSITE`. `ANTHROPIC_API_KEY` is not passed in. The process stops after 5 seconds. Each stream is kept to 4000 characters. This is a separate process with a timeout, not a container. A `reject` leaves `stdout`, `stderr`, and `pr_url` empty.

## Pull request

`publish` runs after a clean `execute`. A non-empty `stderr` skips it and leaves `pr_url` empty. Otherwise it creates branch `agentforge-` plus eight hex characters, writes `generated/snippet.py`, and opens a pull request against the repository's default branch.

`GITHUB_TOKEN` is the credential. `GITHUB_REPOSITORY` is `owner/name`. Both are required for that step. `github.py` reads them from the environment, or from `.env` in the repository root, the same way `complete()` reads `ANTHROPIC_API_KEY`.

## Dashboard

`web.py` is a FastAPI app at the repository root. It calls `build_graph()` once and keeps one run, `{thread_id, snapshot}`. The checkpointer lives on that graph, so resume uses the same object and the same thread id. A snapshot with `__interrupt__` is the pause. Approve and reject are the same words `gate` already accepts. Any other answer is stored as `reject`. The page shows `task`, `plan`, `code`, `review`, `approval`, `stdout`, `stderr`, and `pr_url`.

## Evaluation

`eval.py` holds three fixed tasks. Each task has source text and an expected stdout. The harness takes the first Python fence, or the whole string when there is no fence, and runs it with `run_python`. A case passes when stdout matches and stderr is empty. The model is not called, so the check stays fixed and no pull request is opened.

## Invoke

`main.py` invokes the graph, then resumes it after the pause. The task is `add a hello function`.

## Model

`complete()` calls the Anthropic Messages API. The model id is `claude-haiku-5-5`, which is the cheapest current Claude model. The key is `ANTHROPIC_API_KEY`, from the environment or from a `.env` file in the repository root. That file is gitignored.

`planner` asks for a one-sentence plan of `task`. `coder` asks for a few lines of Python from `plan`. `reviewer` asks for `accept` or `reject`, then one sentence, about `code`.

## Prints

`planner` prints `planner: ` and the plan. `coder` prints `coder: ` and the code. `reviewer` prints `reviewer: ` and the note. `main.py` prints `paused:` and the value `gate` is waiting on. After the answer, `gate` prints `approval: ` and the decision. On `approve`, `execute` prints `stdout:` and `stderr:`. `publish` prints `pull request:` and the URL, or `pull request: skipped` when `stderr` is not empty. `main.py` prints the final state.
