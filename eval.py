import html
import io
import os
import shlex
import sqlite3
import sys
import tempfile
import threading

from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from agentforge.github import snippet_path
from main import chosen_task
from agentforge.graph import GraphState, after_execute, after_gate, execute, gate, publish
from agentforge.sandbox import extract_python, run_python
import web

CASES = (
    {
        "task": "print a greeting",
        "code": "print('Hello, World!')\n",
        "stdout": "Hello, World!\n",
    },
    {
        "task": "print the sum of one and one",
        "code": "print(1 + 1)\n",
        "stdout": "2\n",
    },
    {
        "task": "run the fenced snippet",
        "code": "notes\n```python\nprint('from-fence')\n```\n",
        "stdout": "from-fence\n",
    },
    {
        "task": "run the last of two fenced snippets",
        "code": "```python\nprint('first')\n```\n```python\nprint('from-last-fence')\n```\n",
        "stdout": "from-last-fence\n",
    },
)


def _blank() -> GraphState:
    return {
        "task": "repair a failing snippet",
        "plan": "",
        "code": "",
        "review": "",
        "approval": "",
        "stdout": "",
        "stderr": "",
        "pr_url": "",
        "attempts": "",
    }


def _probe(bad: str, repaired: str) -> tuple[GraphState, dict[str, str]]:
    seen = {"coder": "0", "failed_code": "", "error": ""}

    def coder(state: GraphState) -> dict[str, str]:
        seen["coder"] = str(int(seen["coder"]) + 1)
        if state["stderr"].strip():
            seen["failed_code"] = state["code"]
            seen["error"] = state["stderr"]
            return {"code": repaired}
        return {"code": bad}

    def reviewer(state: GraphState) -> dict[str, str]:
        return {"review": "accept"}

    def gate(state: GraphState) -> dict[str, str]:
        return {"approval": "approve"}

    def publish(state: GraphState) -> dict[str, str]:
        if state["stderr"].strip():
            return {"pr_url": ""}
        return {"pr_url": "reached"}

    graph = StateGraph(GraphState)
    graph.add_node("coder", coder)
    graph.add_node("reviewer", reviewer)
    graph.add_node("gate", gate)
    graph.add_node("execute", execute)
    graph.add_node("publish", publish)
    graph.add_edge(START, "coder")
    graph.add_edge("coder", "reviewer")
    graph.add_edge("reviewer", "gate")
    graph.add_conditional_edges("gate", after_gate, {"execute": "execute", END: END})
    graph.add_conditional_edges(
        "execute", after_execute, {"coder": "coder", "publish": "publish"}
    )
    graph.add_edge("publish", END)
    final = graph.compile().invoke(_blank())
    return final, seen


def _repair_cases() -> list[tuple[str, bool]]:
    bad = "print(1/0)\n"
    good = "print('Hello, World!')\n"
    fixed, fixed_seen = _probe(bad, good)
    fixed_ok = (
        fixed_seen["coder"] == "2"
        and fixed_seen["failed_code"] == bad
        and "ZeroDivisionError" in fixed_seen["error"]
        and fixed["stdout"] == "Hello, World!\n"
        and fixed["stderr"] == ""
        and fixed["attempts"] == "2"
        and fixed["pr_url"] == "reached"
    )
    failed, failed_seen = _probe(bad, bad)
    failed_ok = (
        failed_seen["coder"] == "2"
        and failed["attempts"] == "2"
        and failed["stderr"].strip() != ""
        and failed["pr_url"] == ""
    )
    return [
        ("repair a failing snippet", fixed_ok),
        ("stop after a second failure", failed_ok),
    ]


def _dashboard_list_ok() -> bool:
    def planner(state: GraphState) -> dict[str, str]:
        return {"plan": "plan"}

    def coder(state: GraphState) -> dict[str, str]:
        return {"code": "print(1)"}

    def reviewer(state: GraphState) -> dict[str, str]:
        return {"review": "accept"}

    builder = StateGraph(GraphState)
    builder.add_node("planner", planner)
    builder.add_node("coder", coder)
    builder.add_node("reviewer", reviewer)
    builder.add_node("gate", gate)
    builder.add_edge(START, "planner")
    builder.add_edge("planner", "coder")
    builder.add_edge("coder", "reviewer")
    builder.add_edge("reviewer", "gate")
    builder.add_edge("gate", END)
    with tempfile.TemporaryDirectory() as directory:
        connection = sqlite3.connect(
            os.path.join(directory, "checkpoints.sqlite"),
            check_same_thread=False,
        )
        stub = builder.compile(checkpointer=SqliteSaver(connection))
        stub.invoke(web.blank("print one"), {"configurable": {"thread_id": "aaaa1111"}})
        stub.invoke(web.blank("print two"), {"configurable": {"thread_id": "bbbb2222"}})
        stub.invoke(Command(resume="reject"), {"configurable": {"thread_id": "bbbb2222"}})
        previous = web.graph
        web.graph = stub
        try:
            client = TestClient(web.app)
            home: dict[str, str] = {}

            def get_home() -> None:
                home["body"] = client.get("/").text

            worker = threading.Thread(target=get_home, daemon=True)
            worker.start()
            worker.join(3)
            if worker.is_alive() or "body" not in home:
                return False
            body = home["body"]
            detail = client.get("/run/aaaa1111").text
            listed: dict[str, list[dict[str, str]]] = {}

            def get_rows() -> None:
                listed["rows"] = web.run_rows(stub)

            row_worker = threading.Thread(target=get_rows, daemon=True)
            row_worker.start()
            row_worker.join(3)
            if row_worker.is_alive() or "rows" not in listed:
                return False
            rows = listed["rows"]
        finally:
            web.graph = previous
        tasks = [run["task"] for run in rows]
        statuses = {run["thread_id"]: run["status"] for run in rows}
        return (
            len(rows) == 2
            and body.count('class="run"') == 2
            and "print one" in body
            and "print two" in body
            and "aaaa1111" in body
            and "bbbb2222" in body
            and "paused" in body
            and "rejected" in body
            and tasks.count("print one") == 1
            and tasks.count("print two") == 1
            and statuses["aaaa1111"] == "paused"
            and statuses["bbbb2222"] == "rejected"
            and "<dt>task</dt>" in detail
            and "print one" in detail
            and "<dt>plan</dt>" in detail
            and "<dt>code</dt>" in detail
            and "<dt>review</dt>" in detail
            and "<dt>approval</dt>" in detail
            and "<dt>stdout</dt>" in detail
            and "<dt>stderr</dt>" in detail
            and "<dt>pr_url</dt>" in detail
            and "<dt>attempts</dt>" in detail
        )


def _show_repair_pause_ok() -> bool:
    def planner(state: GraphState) -> dict[str, str]:
        return {"plan": "plan"}

    def coder(state: GraphState) -> dict[str, str]:
        return {"code": "print(1/0)\n"}

    def reviewer(state: GraphState) -> dict[str, str]:
        return {"review": "accept"}

    def publish(state: GraphState) -> dict[str, str]:
        return {"pr_url": ""}

    builder = StateGraph(GraphState)
    builder.add_node("planner", planner)
    builder.add_node("coder", coder)
    builder.add_node("reviewer", reviewer)
    builder.add_node("gate", gate)
    builder.add_node("execute", execute)
    builder.add_node("publish", publish)
    builder.add_edge(START, "planner")
    builder.add_edge("planner", "coder")
    builder.add_edge("coder", "reviewer")
    builder.add_edge("reviewer", "gate")
    builder.add_conditional_edges("gate", after_gate, {"execute": "execute", END: END})
    builder.add_conditional_edges(
        "execute", after_execute, {"coder": "coder", "publish": "publish"}
    )
    builder.add_edge("publish", END)
    stub = builder.compile(checkpointer=MemorySaver())
    thread = {"configurable": {"thread_id": "repair1"}}
    first = stub.invoke(web.blank("repair a failing snippet"), thread)
    first_payload = first["__interrupt__"][0].value
    if first_payload["attempts"] != "" or first_payload["stderr"] != "":
        return False
    second = stub.invoke(Command(resume="approve"), thread)
    payload = second["__interrupt__"][0].value
    printed = io.StringIO()
    print("paused:", payload, file=printed)
    cli = printed.getvalue()
    previous = web.graph
    web.graph = stub
    try:
        client = TestClient(web.app)
        body = client.get("/run/repair1").text
    finally:
        web.graph = previous
    snapshot = web.load_snapshot(stub, "repair1")
    shown = html.unescape(web.page("repair1", snapshot or {}))
    body = html.unescape(body)
    paused = "'attempts': '1'"
    return (
        payload["attempts"] == "1"
        and "ZeroDivisionError" in payload["stderr"]
        and cli.startswith("paused:")
        and paused in cli
        and "ZeroDivisionError" in cli
        and "<dt>paused</dt>" in body
        and paused in body
        and "ZeroDivisionError" in body
        and paused in shown
        and "ZeroDivisionError" in shown
    )


def _target_dir_ok() -> bool:
    source = "print('from-target-dir')\n"
    previous = os.environ.get("TARGET_DIR")
    with tempfile.TemporaryDirectory() as target:
        sentinel = os.path.join(target, "keep-me.txt")
        with open(sentinel, "w", encoding="utf-8") as handle:
            handle.write("keep\n")
        os.environ["TARGET_DIR"] = target
        try:
            stdout, stderr = run_python(source)
        finally:
            if previous is None:
                os.environ.pop("TARGET_DIR", None)
            else:
                os.environ["TARGET_DIR"] = previous
        generated = os.path.join(target, "generated")
        if not os.path.isdir(generated):
            return False
        names = [
            name
            for name in os.listdir(generated)
            if name.startswith("agentforge-") and name.endswith(".py")
        ]
        if (
            stdout != "from-target-dir\n"
            or stderr != ""
            or len(names) != 1
            or snippet_path(names[0][:-3]) != "generated/" + names[0]
            or snippet_path(names[0][:-3]) == "generated/snippet.py"
            or os.path.isfile(os.path.join(generated, "snippet.py"))
            or not os.path.isfile(sentinel)
        ):
            return False
        with open(os.path.join(generated, names[0]), encoding="utf-8") as handle:
            if handle.read() != source:
                return False
        run_python(source)
        later = [
            name
            for name in os.listdir(generated)
            if name.startswith("agentforge-") and name.endswith(".py")
        ]
        return later == names and os.path.isfile(sentinel)


def _publish_skip_ok() -> bool:
    previous_token = os.environ.get("GITHUB_TOKEN")
    previous_repo = os.environ.get("GITHUB_REPOSITORY")
    previous_cwd = os.getcwd()
    state = _blank()
    state["code"] = "print(1)\n"
    state["stdout"] = "1\n"

    def skipped() -> bool:
        captured = io.StringIO()
        previous_stdout = sys.stdout
        try:
            sys.stdout = captured
            result = publish(state)
        except Exception:
            return False
        finally:
            sys.stdout = previous_stdout
        printed = captured.getvalue()
        return (
            result == {"pr_url": ""}
            and "pull request: skipped" in printed
            and "pull request: \n" not in printed
        )

    os.environ.pop("GITHUB_TOKEN", None)
    os.environ.pop("GITHUB_REPOSITORY", None)
    try:
        with tempfile.TemporaryDirectory() as empty:
            os.chdir(empty)
            try:
                if not skipped():
                    return False
                os.environ["GITHUB_REPOSITORY"] = "owner/name"
                if not skipped():
                    return False
                os.environ.pop("GITHUB_REPOSITORY", None)
                os.environ["GITHUB_TOKEN"] = "x"
                if not skipped():
                    return False
                os.environ["GITHUB_REPOSITORY"] = "not-owner-name"
                return skipped()
            finally:
                os.chdir(previous_cwd)
    finally:
        if previous_token is None:
            os.environ.pop("GITHUB_TOKEN", None)
        else:
            os.environ["GITHUB_TOKEN"] = previous_token
        if previous_repo is None:
            os.environ.pop("GITHUB_REPOSITORY", None)
        else:
            os.environ["GITHUB_REPOSITORY"] = previous_repo


def _python_command(script: str) -> str:
    return shlex.quote(sys.executable) + " -c " + shlex.quote(script)


def _test_command_cases() -> list[tuple[str, bool]]:
    previous_command = os.environ.get("TEST_COMMAND")
    previous_target = os.environ.get("TARGET_DIR")
    code = "print('Hello, World!')\n"
    exit_1_if_snippet = (
        "import os, sys; sys.exit(1 if os.path.isfile('snippet.py') else 0)"
    )
    exit_0_if_snippet = (
        "import os, sys; sys.exit(0 if os.path.isfile('snippet.py') else 1)"
    )
    exit_1_if_generated = (
        "import os, sys; sys.exit(1 if os.path.isdir('generated') else 0)"
    )
    os.environ.pop("TARGET_DIR", None)
    try:
        os.environ["TEST_COMMAND"] = _python_command(exit_1_if_snippet)
        failed, _ = _probe(code, code)
        fail_ok = failed["pr_url"] == "" and failed["stdout"] == "Hello, World!\n"
        os.environ["TEST_COMMAND"] = _python_command(exit_0_if_snippet)
        passed, _ = _probe(code, code)
        pass_ok = (
            passed["pr_url"] == "reached"
            and passed["stdout"] == "Hello, World!\n"
            and passed["stderr"] == ""
        )
        with tempfile.TemporaryDirectory() as target:
            os.environ["TARGET_DIR"] = target
            os.environ["TEST_COMMAND"] = _python_command(exit_1_if_generated)
            targeted, _ = _probe(code, code)
            target_ok = (
                targeted["pr_url"] == "" and targeted["stdout"] == "Hello, World!\n"
            )
    finally:
        if previous_command is None:
            os.environ.pop("TEST_COMMAND", None)
        else:
            os.environ["TEST_COMMAND"] = previous_command
        if previous_target is None:
            os.environ.pop("TARGET_DIR", None)
        else:
            os.environ["TARGET_DIR"] = previous_target
    return [
        ("skip publish when TEST_COMMAND exits 1", fail_ok),
        ("publish when TEST_COMMAND exits 0", pass_ok),
        ("skip publish when TEST_COMMAND exits 1 in TARGET_DIR", target_ok),
    ]


def main() -> int:
    failed = 0
    results: list[tuple[str, bool]] = []
    for case in CASES:
        stdout, stderr = run_python(extract_python(case["code"]))
        ok = stdout == case["stdout"] and stderr == ""
        results.append((case["task"], ok))
        print(("pass: " if ok else "fail: ") + case["task"])
        print("stdout: " + stdout)
        print("stderr: " + stderr)
        if not ok:
            print("expected stdout: " + case["stdout"])
    for name, ok in _repair_cases():
        results.append((name, ok))
        print(("pass: " if ok else "fail: ") + name)
    branch = "agentforge-abc12345"
    path = snippet_path(branch)
    path_ok = path == "generated/" + branch + ".py" and path != "generated/snippet.py"
    results.append(("write each snippet to its own path", path_ok))
    print(("pass: " if path_ok else "fail: ") + "write each snippet to its own path")
    if not path_ok:
        print("path: " + path)
    previous = os.environ.get("TASK")
    os.environ["TASK"] = "print 2"
    try:
        selected = chosen_task()
    finally:
        if previous is None:
            os.environ.pop("TASK", None)
        else:
            os.environ["TASK"] = previous
    task_ok = selected == "print 2" and chosen_task() == "add a hello function"
    results.append(("read TASK from the environment", task_ok))
    print(("pass: " if task_ok else "fail: ") + "read TASK from the environment")
    if not task_ok:
        print("selected: " + selected)
    target_ok = _target_dir_ok()
    results.append(("write a snippet under TARGET_DIR", target_ok))
    print(("pass: " if target_ok else "fail: ") + "write a snippet under TARGET_DIR")
    skip_ok = _publish_skip_ok()
    results.append(("skip a pull request without GitHub credentials", skip_ok))
    print(
        ("pass: " if skip_ok else "fail: ")
        + "skip a pull request without GitHub credentials"
    )
    list_ok = _dashboard_list_ok()
    results.append(("list stored runs on the dashboard", list_ok))
    print(("pass: " if list_ok else "fail: ") + "list stored runs on the dashboard")
    pause_ok = _show_repair_pause_ok()
    results.append(("show repair attempts and stderr on pause", pause_ok))
    print(
        ("pass: " if pause_ok else "fail: ")
        + "show repair attempts and stderr on pause"
    )
    for name, ok in _test_command_cases():
        results.append((name, ok))
        print(("pass: " if ok else "fail: ") + name)
    failed = len([ok for _, ok in results if not ok])
    print(f"{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
