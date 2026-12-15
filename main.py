from agent_orchestration import build_graph

result = build_graph().invoke({"text": "hello"})
print(result["text"])
