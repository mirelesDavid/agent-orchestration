from agentforge import build_graph

final = build_graph().invoke(
    {"task": "add a hello function", "plan": "", "code": "", "review": ""}
)
print(final)
