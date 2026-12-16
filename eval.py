import os

from langgraph.graph import END, START, StateGraph

from agentforge.github import snippet_path
from main import chosen_task
from agentforge.graph import GraphState, after_execute, after_gate, execute
from agentforge.sandbox import extract_python, run_python

CASES = (
    {
        "task": "print a greeting",
        "code": "print('Hello, World!')\n",
        "stdout": "Hello, World!\n",
    },
    {
        "task": "print the sum of one and one",
        "code": "print(1 + 1)\n",
        "stdout": "2\n",
    },
    {
        "task": "run the fenced snippet",
        "code": "notes\n```python\nprint('from-fence')\n```\n",
        "stdout": "from-fence\n",
    },
)


def _blank() -> GraphState:
    return {
        "task": "repair a failing snippet",
        "plan": "",
        "code": "",
        "review": "",
        "approval": "",
        "stdout": "",
        "stderr": "",
        "pr_url": "",
        "attempts": "",
    }


def _probe(bad: str, repaired: str) -> tuple[GraphState, dict[str, str]]:
    seen = {"coder": "0", "failed_code": "", "error": ""}

    def coder(state: GraphState) -> dict[str, str]:
        seen["coder"] = str(int(seen["coder"]) + 1)
        if state["stderr"].strip():
            seen["failed_code"] = state["code"]
            seen["error"] = state["stderr"]
            return {"code": repaired}
        return {"code": bad}

    def reviewer(state: GraphState) -> dict[str, str]:
        return {"review": "accept"}

    def gate(state: GraphState) -> dict[str, str]:
        return {"approval": "approve"}

    def publish(state: GraphState) -> dict[str, str]:
        if state["stderr"].strip():
            return {"pr_url": ""}
        return {"pr_url": "reached"}

    graph = StateGraph(GraphState)
    graph.add_node("coder", coder)
    graph.add_node("reviewer", reviewer)
    graph.add_node("gate", gate)
    graph.add_node("execute", execute)
    graph.add_node("publish", publish)
    graph.add_edge(START, "coder")
    graph.add_edge("coder", "reviewer")
    graph.add_edge("reviewer", "gate")
    graph.add_conditional_edges("gate", after_gate, {"execute": "execute", END: END})
    graph.add_conditional_edges(
        "execute", after_execute, {"coder": "coder", "publish": "publish"}
    )
    graph.add_edge("publish", END)
    final = graph.compile().invoke(_blank())
    return final, seen


def _repair_cases() -> list[tuple[str, bool]]:
    bad = "print(1/0)\n"
    good = "print('Hello, World!')\n"
    fixed, fixed_seen = _probe(bad, good)
    fixed_ok = (
        fixed_seen["coder"] == "2"
        and fixed_seen["failed_code"] == bad
        and "ZeroDivisionError" in fixed_seen["error"]
        and fixed["stdout"] == "Hello, World!\n"
        and fixed["stderr"] == ""
        and fixed["attempts"] == "2"
        and fixed["pr_url"] == "reached"
    )
    failed, failed_seen = _probe(bad, bad)
    failed_ok = (
        failed_seen["coder"] == "2"
        and failed["attempts"] == "2"
        and failed["stderr"].strip() != ""
        and failed["pr_url"] == ""
    )
    return [
        ("repair a failing snippet", fixed_ok),
        ("stop after a second failure", failed_ok),
    ]


def main() -> int:
    failed = 0
    results: list[tuple[str, bool]] = []
    for case in CASES:
        stdout, stderr = run_python(extract_python(case["code"]))
        ok = stdout == case["stdout"] and stderr == ""
        results.append((case["task"], ok))
        print(("pass: " if ok else "fail: ") + case["task"])
        print("stdout: " + stdout)
        print("stderr: " + stderr)
        if not ok:
            print("expected stdout: " + case["stdout"])
    for name, ok in _repair_cases():
        results.append((name, ok))
        print(("pass: " if ok else "fail: ") + name)
    branch = "agentforge-abc12345"
    path = snippet_path(branch)
    path_ok = path == "generated/" + branch + ".py" and path != "generated/snippet.py"
    results.append(("write each snippet to its own path", path_ok))
    print(("pass: " if path_ok else "fail: ") + "write each snippet to its own path")
    if not path_ok:
        print("path: " + path)
    previous = os.environ.get("TASK")
    os.environ["TASK"] = "print 2"
    try:
        selected = chosen_task()
    finally:
        if previous is None:
            os.environ.pop("TASK", None)
        else:
            os.environ["TASK"] = previous
    task_ok = selected == "print 2" and chosen_task() == "add a hello function"
    results.append(("read TASK from the environment", task_ok))
    print(("pass: " if task_ok else "fail: ") + "read TASK from the environment")
    if not task_ok:
        print("selected: " + selected)
    failed = len([ok for _, ok in results if not ok])
    print(f"{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
