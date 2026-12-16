import os
import sqlite3
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from agentforge.complete import complete
from agentforge.github import open_pull_request
from agentforge.sandbox import extract_python, run_python


class GraphState(TypedDict):
    task: str
    plan: str
    code: str
    review: str
    approval: str
    stdout: str
    stderr: str
    pr_url: str
    attempts: str
    branch: str


def planner(state: GraphState) -> dict[str, str]:
    plan = complete("Write a one-sentence plan. Task: " + state["task"])
    print("planner: " + plan)
    return {"plan": plan}


def coder(state: GraphState) -> dict[str, str]:
    if state["stderr"].strip():
        prompt = (
            "Fix this Python. It failed.\n"
            + state["code"]
            + "\nError:\n"
            + state["stderr"]
        )
    else:
        prompt = "Write a few lines of Python. Plan: " + state["plan"]
    code = complete(prompt)
    print("coder: " + code)
    return {"code": code}


def reviewer(state: GraphState) -> dict[str, str]:
    review = complete(
        "Read this Python. Reply with accept or reject, then one sentence.\n"
        + state["code"]
    )
    print("reviewer: " + review)
    return {"review": review}


def gate(state: GraphState) -> dict[str, str]:
    decision = interrupt(
        {
            "review": state["review"],
            "code": state["code"],
            "attempts": state["attempts"],
            "stderr": state["stderr"],
        }
    )
    if decision not in ("approve", "reject"):
        decision = "reject"
    print("approval: " + decision)
    return {"approval": decision}


def after_gate(state: GraphState) -> str:
    if state["approval"] == "approve":
        return "execute"
    return END


def execute(state: GraphState) -> dict[str, str]:
    stdout, stderr, branch = run_python(
        extract_python(state["code"]), state.get("branch") or ""
    )
    attempts = str(int(state["attempts"] or "0") + 1)
    print("stdout: " + stdout)
    print("stderr: " + stderr)
    return {"stdout": stdout, "stderr": stderr, "attempts": attempts, "branch": branch}


def after_execute(state: GraphState) -> str:
    if state["stderr"].strip() and state["attempts"] == "1":
        return "coder"
    return "publish"


def publish(state: GraphState) -> dict[str, str]:
    url = ""
    if not state["stderr"].strip():
        url = open_pull_request(
            state["task"],
            extract_python(state["code"]),
            state["stdout"],
            state.get("branch", ""),
        )
    if not url:
        print("pull request: skipped")
        return {"pr_url": ""}
    print("pull request: " + url)
    return {"pr_url": url}


def store_dir() -> str:
    directory = os.path.join(os.getcwd(), ".agentforge")
    os.makedirs(directory, exist_ok=True)
    return directory


def build_graph():
    connection = sqlite3.connect(
        os.path.join(store_dir(), "checkpoints.sqlite"),
        check_same_thread=False,
    )
    graph = StateGraph(GraphState)
    graph.add_node("planner", planner)
    graph.add_node("coder", coder)
    graph.add_node("reviewer", reviewer)
    graph.add_node("gate", gate)
    graph.add_node("execute", execute)
    graph.add_node("publish", publish)
    graph.add_edge(START, "planner")
    graph.add_edge("planner", "coder")
    graph.add_edge("coder", "reviewer")
    graph.add_edge("reviewer", "gate")
    graph.add_conditional_edges("gate", after_gate, {"execute": "execute", END: END})
    graph.add_conditional_edges(
        "execute", after_execute, {"coder": "coder", "publish": "publish"}
    )
    graph.add_edge("publish", END)
    return graph.compile(checkpointer=SqliteSaver(connection))
