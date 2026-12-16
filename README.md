# agentforge

## Run the graph

Run these commands from the repository root.

```
python -m venv .venv
.venv/bin/pip install -e .
.venv/bin/python main.py
```

Set `ANTHROPIC_API_KEY` in the environment before the last command. The model is `claude-haiku-5-5`. Set `TASK` to replace `add a hello function`. When `TARGET_DIR` is empty, the snippet runs in a temporary directory. Set `TARGET_DIR` to a directory to write `generated/<branch>.py` there and run with that working directory.

The run prints the planner line, the coder line, and the reviewer line. It then prints `paused:` and the review, the code, the attempt count, and the last execute stderr, then waits. The first pause has empty attempts and stderr. Set `APPROVAL` to `approve` or `reject` to answer without a prompt. At a terminal, the script asks. Any other answer is stored as `reject`.

After the answer, the run prints `approval:`. On `approve`, it also prints `stdout:` and `stderr:` from the snippet. A clean run then prints `pull request:` and a URL. A failed snippet goes back to the coder once with that code and stderr, then through the reviewer and the gate again. The second pause shows `attempts` `1` and that stderr. A second failure prints `pull request: skipped`. On `reject`, `stdout`, `stderr`, and `pr_url` stay empty.

`GITHUB_TOKEN` and `GITHUB_REPOSITORY` can be set in the environment or in `.env`. `GITHUB_REPOSITORY` looks like `owner/name`. The plan, the code, and the review come from the model, so the words change from run to run.

## Dashboard

`web.py` runs the same graph and lists stored runs in a browser.

```
.venv/bin/uvicorn web:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. The home page lists each stored thread id, task, and whether it is paused, approved, or rejected. Submit a task. Open a run. The page pauses on the review, the code, the attempt count, and the last execute stderr. Choose `approve` or `reject`. Any other answer is stored as `reject`. Stop the server and start it again. The stored runs are still on the list. `.agentforge/` holds those checkpoints and is gitignored.

```
APPROVAL=approve .venv/bin/python main.py
```

## Evaluation

`eval.py` checks sandbox stdout for four fixed tasks. It also runs one repair, from a snippet that raises `ZeroDivisionError` to a snippet that prints `Hello, World!`, and one second failure that stops. A further case resumes `approve` once on `print(1/0)`, then checks that the second pause and the dashboard pause page show `attempts` `1` and `ZeroDivisionError`. One more case writes a snippet under `TARGET_DIR` and checks that a later run with `TARGET_DIR` unset does not add a file there. It does not call the model and it does not open a pull request.

```
.venv/bin/python eval.py
```

Pull requests run `eval.py`.

[Design choices](DECISIONS.md) records the package layout and the graph.
