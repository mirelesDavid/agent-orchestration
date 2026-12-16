import html
import os
import uuid

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse
from langgraph.types import Command

from agentforge import build_graph
from agentforge.graph import store_dir

FIELDS = (
    "task",
    "plan",
    "code",
    "review",
    "approval",
    "stdout",
    "stderr",
    "pr_url",
    "attempts",
)

app = FastAPI()
graph = build_graph()
current = {"thread_id": "", "snapshot": None, "error": ""}


def thread_path() -> str:
    return os.path.join(store_dir(), "thread")


def save_thread(thread_id: str) -> None:
    with open(thread_path(), "w", encoding="utf-8") as handle:
        handle.write(thread_id)


def restore() -> None:
    path = thread_path()
    if not os.path.isfile(path):
        return
    thread_id = open(path, encoding="utf-8").read().strip()
    if not thread_id:
        return
    saved = graph.get_state({"configurable": {"thread_id": thread_id}})
    state = dict(saved.values)
    if saved.interrupts:
        state["__interrupt__"] = saved.interrupts
    elif not state:
        return
    current["thread_id"] = thread_id
    current["snapshot"] = state


restore()


def blank(task: str) -> dict[str, str]:
    state = {field: "" for field in FIELDS}
    state["task"] = task
    return state


def page() -> str:
    snapshot = current["snapshot"] or {}
    paused = "__interrupt__" in snapshot
    task = str(snapshot.get("task") or "add a hello function")
    rows = ""
    if snapshot:
        for field in FIELDS:
            value = html.escape(str(snapshot.get(field, "")))
            rows += f"<dt>{field}</dt><dd><pre>{value}</pre></dd>"
        if paused:
            shown = html.escape(str(snapshot["__interrupt__"][0].value))
            rows += f"<dt>paused</dt><dd><pre>{shown}</pre></dd>"
    error = ""
    if current["error"]:
        error = "<p>" + html.escape(current["error"]) + "</p>"
    decide = ""
    if paused:
        decide = """
        <form method="post" action="/decide">
          <button name="decision" value="approve" type="submit">approve</button>
          <button name="decision" value="reject" type="submit">reject</button>
        </form>
        """
    return f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>agentforge</title>
</head>
<body>
  <h1>agentforge</h1>
  {error}
  <form method="post" action="/start">
    <label>task <input name="task" value="{html.escape(task)}" size="60"></label>
    <button type="submit">run</button>
  </form>
  {decide}
  <dl>{rows}</dl>
</body>
</html>"""


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return page()


@app.post("/start", response_class=HTMLResponse)
def start(task: str = Form()) -> str:
    current["error"] = ""
    thread_id = uuid.uuid4().hex[:8]
    save_thread(thread_id)
    try:
        snapshot = graph.invoke(
            blank(task), {"configurable": {"thread_id": thread_id}}
        )
    except Exception as error:
        current["thread_id"] = ""
        current["snapshot"] = None
        current["error"] = str(error)
        return page()
    current["thread_id"] = thread_id
    current["snapshot"] = snapshot
    return page()


@app.post("/decide", response_class=HTMLResponse)
def decide(decision: str = Form()) -> str:
    current["error"] = ""
    if not current["thread_id"]:
        current["error"] = "no run to resume"
        return page()
    if decision not in ("approve", "reject"):
        decision = "reject"
    try:
        snapshot = graph.invoke(
            Command(resume=decision),
            {"configurable": {"thread_id": current["thread_id"]}},
        )
    except Exception as error:
        current["error"] = str(error)
        return page()
    current["snapshot"] = snapshot
    return page()
