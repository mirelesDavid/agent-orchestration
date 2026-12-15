from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class GraphState(TypedDict):
    text: str


def draft(state: GraphState) -> GraphState:
    return {"text": state["text"] + " | draft"}


def review(state: GraphState) -> GraphState:
    return {"text": state["text"] + " | review"}


def build_graph():
    graph = StateGraph(GraphState)
    graph.add_node("draft", draft)
    graph.add_node("review", review)
    graph.add_edge(START, "draft")
    graph.add_edge("draft", "review")
    graph.add_edge("review", END)
    return graph.compile()
