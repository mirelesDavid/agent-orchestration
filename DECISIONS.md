# Design choices

## Package layout

The import package is `agentforge`. It lives in `src/agentforge`. `graph.py` holds `GraphState`, `planner`, `coder`, and `build_graph`. `main.py` stays at the repository root.

## pyproject.toml

`pyproject.toml` is the install definition. `pip install -e .` puts `agentforge` on the import path. A requirements file would list `langgraph` and would still need a second step to make the package importable.

## State

`GraphState` has three strings. `task` is the input. `plan` is what `planner` writes. `code` is what `coder` writes. `main.py` starts `plan` and `code` as empty strings, so every field exists on the first call.

## Edges

The graph is linear. START goes to `planner`. `planner` goes to `coder`. `coder` goes to END. `planner` reads `task`. `coder` reads `plan`.

## Invoke

`main.py` calls `build_graph().invoke` once. The task is `add a hello function`.

## Prints

`planner` prints `planner: ` and the plan. `coder` prints `coder: ` and the code. `main.py` prints the final state.
