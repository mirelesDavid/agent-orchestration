# agentforge

## Run the graph

Run these commands from the repository root.

```
python -m venv .venv
.venv/bin/pip install -e .
.venv/bin/python main.py
```

Set `ANTHROPIC_API_KEY` in the environment before the last command. The model is `claude-haiku-5-5`.

The run prints the planner line, the coder line, the reviewer line, and the final state. The plan, the code, and the review come from that model, so the words change from run to run.

[Design choices](DECISIONS.md) records the package layout and the graph.
