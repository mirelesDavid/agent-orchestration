from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class GraphState(TypedDict):
    task: str
    plan: str
    code: str


def planner(state: GraphState) -> dict[str, str]:
    plan = "Plan for: " + state["task"]
    print("planner: " + plan)
    return {"plan": plan}


def coder(state: GraphState) -> dict[str, str]:
    code = "# " + state["plan"] + "\npass"
    print("coder: " + code)
    return {"code": code}


def build_graph():
    graph = StateGraph(GraphState)
    graph.add_node("planner", planner)
    graph.add_node("coder", coder)
    graph.add_edge(START, "planner")
    graph.add_edge("planner", "coder")
    graph.add_edge("coder", END)
    return graph.compile()
