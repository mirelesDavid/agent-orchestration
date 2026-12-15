# Design choices

## Package layout

The import package is `agentforge`. It lives in `src/agentforge`. `graph.py` holds `GraphState`, `planner`, `coder`, `reviewer`, and `build_graph`. `main.py` stays at the repository root.

## pyproject.toml

`pyproject.toml` is the install definition. `pip install -e .` puts `agentforge` on the import path. A requirements file would list `langgraph` and would still need a second step to make the package importable.

## State

`GraphState` has four strings. `task` is the input. `plan` is what `planner` writes. `code` is what `coder` writes. `review` is what `reviewer` writes. `main.py` starts `plan`, `code`, and `review` as empty strings, so every field exists on the first call.

## Edges

The graph is linear. START goes to `planner`. `planner` goes to `coder`. `coder` goes to `reviewer`. `reviewer` goes to END. `planner` reads `task`. `coder` reads `plan`. `reviewer` reads `code`.

## Invoke

`main.py` calls `build_graph().invoke` once. The task is `add a hello function`.

## Model

`complete()` calls the Anthropic Messages API. The model id is `claude-haiku-5-5`, which is the cheapest current Claude model. The key is `ANTHROPIC_API_KEY`, from the environment or from a `.env` file in the repository root. That file is gitignored.

`planner` asks for a one-sentence plan of `task`. `coder` asks for a few lines of Python from `plan`. `reviewer` asks for `accept` or `reject`, then one sentence, about `code`.

## Prints

`planner` prints `planner: ` and the plan. `coder` prints `coder: ` and the code. `reviewer` prints `reviewer: ` and the note. `main.py` prints the final state.
