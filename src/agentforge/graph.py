from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agentforge.complete import complete


class GraphState(TypedDict):
    task: str
    plan: str
    code: str
    review: str


def planner(state: GraphState) -> dict[str, str]:
    plan = complete("Write a one-sentence plan. Task: " + state["task"])
    print("planner: " + plan)
    return {"plan": plan}


def coder(state: GraphState) -> dict[str, str]:
    code = complete("Write a few lines of Python. Plan: " + state["plan"])
    print("coder: " + code)
    return {"code": code}


def reviewer(state: GraphState) -> dict[str, str]:
    review = complete(
        "Read this Python. Reply with accept or reject, then one sentence.\n"
        + state["code"]
    )
    print("reviewer: " + review)
    return {"review": review}


def build_graph():
    graph = StateGraph(GraphState)
    graph.add_node("planner", planner)
    graph.add_node("coder", coder)
    graph.add_node("reviewer", reviewer)
    graph.add_edge(START, "planner")
    graph.add_edge("planner", "coder")
    graph.add_edge("coder", "reviewer")
    graph.add_edge("reviewer", END)
    return graph.compile()
