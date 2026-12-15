import os
import sys

from langgraph.types import Command

from agentforge import build_graph

THREAD = {"configurable": {"thread_id": "local"}}
INITIAL = {
    "task": "add a hello function",
    "plan": "",
    "code": "",
    "review": "",
    "approval": "",
    "stdout": "",
    "stderr": "",
    "pr_url": "",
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


graph = build_graph()
paused = graph.invoke(INITIAL, THREAD)
interrupts = paused.get("__interrupt__")
if interrupts:
    print("paused:", interrupts[0].value)
    final = graph.invoke(Command(resume=human_decision()), THREAD)
else:
    final = paused
print(final)
