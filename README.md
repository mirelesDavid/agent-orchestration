# agentforge

## Run the graph

Run these commands from the repository root.

```
python -m venv .venv
.venv/bin/pip install -e .
.venv/bin/python main.py
```

Set `ANTHROPIC_API_KEY` in the environment before the last command. The model is `claude-haiku-5-5`.

The run prints the planner line, the coder line, and the reviewer line. It then prints `paused:` and waits. Set `APPROVAL` to `approve` or `reject` to answer without a prompt. At a terminal, the script asks. Any other answer is stored as `reject`.

After the answer, the run prints `approval:`. On `approve`, it also prints `stdout:` and `stderr:` from the snippet. A clean run then prints `pull request:` and a URL. A failed snippet prints `pull request: skipped`. On `reject`, `stdout`, `stderr`, and `pr_url` stay empty.

Set `GITHUB_TOKEN` and `GITHUB_REPOSITORY` before a run that should open a pull request. `GITHUB_REPOSITORY` looks like `owner/name`. The plan, the code, and the review come from the model, so the words change from run to run.

```
APPROVAL=approve .venv/bin/python main.py
```

[Design choices](DECISIONS.md) records the package layout and the graph.
