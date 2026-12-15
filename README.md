# agentforge

## Run the graph

Run these commands from the repository root.

```
python -m venv .venv
.venv/bin/pip install -e .
.venv/bin/python main.py
```

The run prints the planner line, the coder line, and the final state.

```
planner: Plan for: add a hello function
coder: # Plan for: add a hello function
pass
{'task': 'add a hello function', 'plan': 'Plan for: add a hello function', 'code': '# Plan for: add a hello function\npass'}
```

[Design choices](DECISIONS.md) records the package layout and the graph.
