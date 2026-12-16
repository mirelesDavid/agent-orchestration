import os
import sys

from langgraph.types import Command

from agentforge import build_graph

THREAD = {"configurable": {"thread_id": "local"}}


def chosen_task() -> str:
    task = os.environ.get("TASK", "").strip()
    if task:
        return task
    return "add a hello function"


def initial_state() -> dict[str, str]:
    return {
        "task": chosen_task(),
        "plan": "",
        "code": "",
        "review": "",
        "approval": "",
        "stdout": "",
        "stderr": "",
        "pr_url": "",
        "attempts": "",
        "branch": "",
    }


def human_decision() -> str:
    preset = os.environ.get("APPROVAL", "").strip().lower()
    if preset in ("approve", "reject"):
        return preset
    if sys.stdin.isatty():
        answer = input("approve or reject: ").strip().lower()
        if answer in ("approve", "reject"):
            return answer
    return "reject"


def main() -> None:
    graph = build_graph()
    final = graph.invoke(initial_state(), THREAD)
    while final.get("__interrupt__"):
        print("paused:", final["__interrupt__"][0].value)
        final = graph.invoke(Command(resume=human_decision()), THREAD)
    print(final)


if __name__ == "__main__":
    main()
