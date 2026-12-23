import html
import os
import threading
import uuid
from typing import TypedDict

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from langgraph.types import Command

from agentforge import build_graph


class Glance(TypedDict):
    status: str
    thread_id: str
    waiting: bool
    test_stderr: str
    repair_stderr: str
    pr_url: str
    skip_publish: bool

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
    "branch",
)

ENV_KEYS = ("TARGET_DIR", "TEST_COMMAND")

app = FastAPI()
graph = None
current = {"error": ""}
_env_lock = threading.Lock()
_RUN_ENV_SQL = (
    "CREATE TABLE IF NOT EXISTS run_env ("
    "thread_id TEXT PRIMARY KEY, "
    "target_dir TEXT NOT NULL, "
    "test_command TEXT NOT NULL)"
)


def checkpointer_conn(compiled):
    saver = getattr(compiled, "checkpointer", None)
    return getattr(saver, "conn", None)


def save_run_env(compiled, thread_id: str, overlay: dict[str, str]) -> None:
    conn = checkpointer_conn(compiled)
    if conn is None:
        return
    conn.execute(_RUN_ENV_SQL)
    conn.execute(
        "INSERT OR REPLACE INTO run_env(thread_id, target_dir, test_command) "
        "VALUES (?, ?, ?)",
        (
            thread_id,
            overlay.get("TARGET_DIR") or "",
            overlay.get("TEST_COMMAND") or "",
        ),
    )
    conn.commit()


def load_run_env(compiled, thread_id: str) -> dict[str, str]:
    conn = checkpointer_conn(compiled)
    if conn is None:
        return {}
    conn.execute(_RUN_ENV_SQL)
    row = conn.execute(
        "SELECT target_dir, test_command FROM run_env WHERE thread_id = ?",
        (thread_id,),
    ).fetchone()
    if row is None:
        return {}
    return {"TARGET_DIR": row[0], "TEST_COMMAND": row[1]}


def invoke_with_env(compiled, payload, config: dict, overlay: dict[str, str]):
    with _env_lock:
        previous = {key: os.environ.get(key) for key in ENV_KEYS}
        try:
            for key in ENV_KEYS:
                value = (overlay.get(key) or "").strip()
                if value:
                    os.environ[key] = value
                else:
                    os.environ.pop(key, None)
            return compiled.invoke(payload, config)
        finally:
            for key in ENV_KEYS:
                if previous[key] is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = previous[key]


def get_graph():
    global graph
    if graph is None:
        graph = build_graph()
    return graph


def blank(task: str) -> dict[str, str]:
    state = {field: "" for field in FIELDS}
    state["task"] = task
    return state


def load_snapshot(compiled, thread_id: str) -> dict | None:
    saved = compiled.get_state({"configurable": {"thread_id": thread_id}})
    state = dict(saved.values)
    if saved.interrupts:
        state["__interrupt__"] = saved.interrupts
    elif not state:
        return None
    return state


def run_status(saved) -> str:
    if saved.interrupts:
        return "paused"
    approval = str(dict(saved.values).get("approval") or "")
    if approval == "approve":
        return "approved"
    return "rejected"


def run_rows(compiled) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    listed = list(compiled.checkpointer.list(None))
    for item in listed:
        thread_id = str(item.config["configurable"]["thread_id"])
        if thread_id in seen:
            continue
        seen.add(thread_id)
        saved = compiled.get_state({"configurable": {"thread_id": thread_id}})
        values = dict(saved.values or {})
        if not values and not saved.interrupts:
            continue
        rows.append(
            {
                "thread_id": thread_id,
                "task": str(values.get("task") or ""),
                "status": run_status(saved),
            }
        )
    return rows


STYLE = """
:root {
  --vanilla: #FFF8F0;
  --card: #FFFFFF;
  --ink: #1A2330;
  --sky: #5EC8F2;
  --sky-2: #7DD3FC;
  --pink: #FF8FB8;
  --pink-2: #F9A8D4;
  --radius: 16px;
  --pad: 32px;
  --column: 840px;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  padding: var(--pad);
  background: var(--vanilla);
  color: var(--ink);
  font: 16px/1.5 ui-sans-serif, system-ui, sans-serif;
}
.card {
  max-width: var(--column);
  margin: 0 auto;
  padding: var(--pad);
  background: var(--card);
  border-radius: var(--radius);
}
h1 { margin: 0 0 1rem; font-size: 1.5rem; }
a { color: var(--sky); }
a:hover { color: var(--sky-2); }
button {
  font: inherit;
  color: var(--ink);
  background: var(--sky);
  border: 0;
  border-radius: 999px;
  padding: 0.45rem 1rem;
  cursor: pointer;
}
button:hover { background: var(--sky-2); }
button[name="decision"][value="approve"] { background: var(--pink); }
button[name="decision"][value="approve"]:hover { background: var(--pink-2); }
button[name="decision"][value="reject"] {
  background: var(--card);
  color: var(--ink);
  border: 1px solid var(--pink-2);
}
button[name="decision"][value="reject"]:hover { background: var(--pink-2); }
table { width: 100%; border-collapse: collapse; margin-top: 1.25rem; }
th, td { text-align: left; padding: 0.55rem 0.4rem; vertical-align: top; }
th { font-weight: 600; }
dl { margin: 1rem 0 0; }
dt { font-weight: 600; margin-top: 0.85rem; }
dd { margin: 0.2rem 0 0; }
pre {
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  padding: 0.75rem;
  background: var(--vanilla);
  border-radius: 12px;
  font: 13px/1.45 ui-monospace, SFMono-Regular, Menlo, monospace;
}
.start {
  display: flex;
  flex-direction: column;
  gap: 1.5rem;
  margin: 0 0 1.75rem;
}
.field {
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}
.field label { font-weight: 600; }
.hint {
  margin: 0;
  font-size: 0.9rem;
  line-height: 1.4;
  opacity: 0.72;
}
.field input {
  width: 100%;
  font: inherit;
  color: var(--ink);
  background: var(--vanilla);
  border: 1px solid var(--sky-2);
  border-radius: 12px;
  padding: 0.75rem 0.9rem;
}
.field input:focus {
  outline: 2px solid var(--sky);
  outline-offset: 1px;
}
.start button[type="submit"] {
  align-self: flex-start;
  padding: 0.65rem 1.35rem;
}
.glance { margin: 0.5rem 0 1.25rem; }
.status {
  margin: 0;
  font-size: 1.6rem;
  font-weight: 700;
  line-height: 1.2;
}
.status.running { color: var(--sky); }
.status.waiting,
.status.failed { color: var(--pink); }
.status.idle { opacity: 0.72; }
.thread {
  margin: 0.35rem 0 0;
  font-size: 0.9rem;
  opacity: 0.72;
}
.gate {
  margin: 1.15rem 0 0;
  padding: 1rem 1.1rem;
  background: var(--vanilla);
  border-radius: 12px;
}
.gate p { margin: 0 0 0.75rem; font-weight: 600; }
.gate button { padding: 0.65rem 1.35rem; margin-right: 0.5rem; }
.panel {
  margin: 1.15rem 0 0;
  padding: 1rem 1.1rem;
  background: var(--vanilla);
  border-radius: 12px;
}
.panel h2 { margin: 0 0 0.55rem; font-size: 1rem; }
.skip {
  margin: 1.15rem 0 0;
  font-weight: 600;
}
a.pr {
  display: inline-block;
  margin-top: 1.15rem;
  padding: 0.65rem 1.35rem;
  color: var(--ink);
  background: var(--sky);
  border-radius: 999px;
  text-decoration: none;
}
a.pr:hover { background: var(--sky-2); color: var(--ink); }
details.dump {
  margin-top: 1.75rem;
  opacity: 0.78;
}
details.dump summary {
  cursor: pointer;
  font-weight: 600;
}
"""


def chrome(body: str) -> str:
    return (
        "<!DOCTYPE html>\n<html>\n<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "  <title>agentforge</title>\n"
        "  <style>" + STYLE + "</style>\n"
        "</head>\n<body>\n"
        '  <main class="card">\n'
        "    <h1>agentforge</h1>\n"
        + body
        + "\n  </main>\n</body>\n</html>"
    )


def list_page(runs: list[dict[str, str]], error: str = "") -> str:
    shown = ""
    if error:
        shown = "<p>" + html.escape(error) + "</p>"
    rows = ""
    for run in runs:
        thread_id = html.escape(run["thread_id"])
        task = html.escape(run["task"])
        status = html.escape(run["status"])
        rows += (
            f'<tr class="run"><td><a href="/run/{thread_id}">{thread_id}</a></td>'
            f"<td>{task}</td><td>{status}</td></tr>"
        )
    return chrome(
        f"""{shown}
  <form class="start" method="post" action="/start">
    <div class="field">
      <label for="task">task</label>
      <input id="task" name="task" value="add a hello function">
    </div>
    <div class="field">
      <label for="TARGET_DIR">TARGET_DIR</label>
      <p class="hint">Overlay for this run. Consumer checkout path.</p>
      <input id="TARGET_DIR" name="TARGET_DIR" value="">
    </div>
    <div class="field">
      <label for="TEST_COMMAND">TEST_COMMAND</label>
      <p class="hint">Overlay for this run. Command after the snippet.</p>
      <input id="TEST_COMMAND" name="TEST_COMMAND" value="">
    </div>
    <button type="submit">run</button>
  </form>
  <table>
    <thead><tr><th>thread</th><th>task</th><th>status</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>"""
    )


def glance(thread_id: str, snapshot: dict) -> Glance:
    waiting = "__interrupt__" in snapshot
    stderr = str(snapshot.get("stderr") or "")
    if waiting:
        payload = snapshot["__interrupt__"][0].value
        if isinstance(payload, dict):
            stderr = str(payload.get("stderr") or stderr)
    test_stderr = stderr if stderr.startswith("TEST_COMMAND exited") else ""
    repair_stderr = ""
    if waiting and stderr.strip() and not test_stderr:
        repair_stderr = stderr
    approval = str(snapshot.get("approval") or "")
    pr_url = str(snapshot.get("pr_url") or "")
    if waiting:
        status = "waiting"
    elif approval == "reject" or stderr.strip():
        status = "failed"
    elif approval == "approve":
        status = "done"
    elif any(
        str(snapshot.get(name) or "").strip()
        for name in ("plan", "code", "review", "stdout", "attempts", "branch", "pr_url")
    ):
        status = "running"
    else:
        status = "idle"
    return {
        "status": status,
        "thread_id": thread_id,
        "waiting": waiting,
        "test_stderr": test_stderr,
        "repair_stderr": repair_stderr,
        "pr_url": pr_url,
        "skip_publish": bool(test_stderr) and not waiting and not pr_url,
    }


def page(thread_id: str, snapshot: dict, error: str = "") -> str:
    view = glance(thread_id, snapshot)
    paused = view["waiting"]
    rows = ""
    for field in FIELDS:
        value = html.escape(str(snapshot.get(field, "")))
        rows += f"<dt>{field}</dt><dd><pre>{value}</pre></dd>"
    if paused:
        shown = html.escape(str(snapshot["__interrupt__"][0].value))
        rows += f"<dt>paused</dt><dd><pre>{shown}</pre></dd>"
    shown_error = ""
    if error:
        shown_error = "<p>" + html.escape(error) + "</p>"
    status = html.escape(view["status"])
    thread = html.escape(view["thread_id"])
    decide = ""
    if paused:
        action = html.escape("/run/" + thread_id + "/decide")
        decide = f"""
        <form class="gate" method="post" action="{action}">
          <p>Approve or reject this run.</p>
          <button name="decision" value="approve" type="submit">approve</button>
          <button name="decision" value="reject" type="submit">reject</button>
        </form>
        """
    test_panel = ""
    if view["test_stderr"]:
        test_panel = (
            '<section class="panel"><h2>TEST_COMMAND failed</h2><pre>'
            + html.escape(view["test_stderr"])
            + "</pre></section>"
        )
    repair_panel = ""
    if view["repair_stderr"]:
        repair_panel = (
            '<section class="panel"><h2>stderr</h2><pre>'
            + html.escape(view["repair_stderr"])
            + "</pre></section>"
        )
    skip = ""
    if view["skip_publish"]:
        skip = '<p class="skip">Publish skipped.</p>'
    pr = ""
    if view["pr_url"]:
        href = html.escape(view["pr_url"], quote=True)
        pr = f'<a class="pr" href="{href}">{html.escape(view["pr_url"])}</a>'
    return chrome(
        f"""<p><a href="/">runs</a></p>
  {shown_error}
  <section class="glance">
    <p class="status {status}">{status}</p>
    <p class="thread">{thread}</p>
    {decide}
    {test_panel}
    {repair_panel}
    {skip}
    {pr}
  </section>
  <details class="dump">
    <summary>fields</summary>
    <dl>{rows}</dl>
  </details>"""
    )


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return list_page(run_rows(get_graph()), current["error"])


@app.get("/run/{thread_id}", response_class=HTMLResponse)
def show_run(thread_id: str) -> str:
    snapshot = load_snapshot(get_graph(), thread_id)
    if snapshot is None:
        current["error"] = "no run " + thread_id
        return list_page(run_rows(get_graph()), current["error"])
    current["error"] = ""
    return page(thread_id, snapshot)


@app.post("/start")
def start(
    task: str = Form(),
    TARGET_DIR: str = Form(""),
    TEST_COMMAND: str = Form(""),
):
    current["error"] = ""
    thread_id = uuid.uuid4().hex[:8]
    overlay = {
        "TARGET_DIR": TARGET_DIR.strip(),
        "TEST_COMMAND": TEST_COMMAND.strip(),
    }
    save_run_env(get_graph(), thread_id, overlay)
    try:
        invoke_with_env(
            get_graph(),
            blank(task),
            {"configurable": {"thread_id": thread_id}},
            overlay,
        )
    except Exception as error:
        current["error"] = str(error)
        return HTMLResponse(list_page(run_rows(get_graph()), current["error"]))
    return RedirectResponse("/run/" + thread_id, status_code=303)


@app.post("/run/{thread_id}/decide", response_class=HTMLResponse)
def decide(thread_id: str, decision: str = Form()) -> str:
    current["error"] = ""
    snapshot = load_snapshot(get_graph(), thread_id)
    if snapshot is None:
        current["error"] = "no run to resume"
        return list_page(run_rows(get_graph()), current["error"])
    if decision not in ("approve", "reject"):
        decision = "reject"
    try:
        invoke_with_env(
            get_graph(),
            Command(resume=decision),
            {"configurable": {"thread_id": thread_id}},
            load_run_env(get_graph(), thread_id),
        )
    except Exception as error:
        current["error"] = str(error)
        return page(thread_id, snapshot, current["error"])
    snapshot = load_snapshot(get_graph(), thread_id) or snapshot
    return page(thread_id, snapshot)
