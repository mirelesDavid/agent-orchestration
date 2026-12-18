import html
import io
import os
import shlex
import sqlite3
import subprocess
import sys
import tempfile
import threading
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

import agentforge.github as github_module
from agentforge.github import open_pull_request, snippet_path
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
        "branch": "",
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
            and "<dt>branch</dt>" in detail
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


def _dashboard_target_dir_form_ok() -> bool:
    def planner(state: GraphState) -> dict[str, str]:
        return {"plan": "plan"}

    def coder(state: GraphState) -> dict[str, str]:
        return {"code": "print('from-dashboard-target')\n"}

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
    previous_target = os.environ.get("TARGET_DIR")
    previous_graph = web.graph
    with tempfile.TemporaryDirectory() as directory:
        leaked = os.path.join(directory, "leaked")
        work = os.path.join(directory, "work")
        os.makedirs(leaked)
        os.makedirs(work)
        connection = sqlite3.connect(
            os.path.join(directory, "checkpoints.sqlite"),
            check_same_thread=False,
        )
        stub = builder.compile(checkpointer=SqliteSaver(connection))
        os.environ["TARGET_DIR"] = leaked
        web.graph = stub
        try:
            client = TestClient(web.app)
            home = client.get("/").text
            started = client.post(
                "/start",
                data={"task": "print from target", "TARGET_DIR": work},
            )
            if os.environ.get("TARGET_DIR") != leaked:
                return False
            thread_id = started.url.path.rstrip("/").rsplit("/", 1)[-1]
            decided = client.post(
                "/run/" + thread_id + "/decide",
                data={"decision": "approve"},
            )
            if os.environ.get("TARGET_DIR") != leaked:
                return False
            body = decided.text
            page = client.get("/run/" + thread_id).text
            empty = client.post(
                "/start",
                data={"task": "print from empty", "TARGET_DIR": ""},
            )
            empty_id = empty.url.path.rstrip("/").rsplit("/", 1)[-1]
            empty_page = client.post(
                "/run/" + empty_id + "/decide",
                data={"decision": "approve"},
            ).text
            if os.environ.get("TARGET_DIR") != leaked:
                return False
        finally:
            web.graph = previous_graph
            if previous_target is None:
                os.environ.pop("TARGET_DIR", None)
            else:
                os.environ["TARGET_DIR"] = previous_target
        generated = os.path.join(work, "generated")
        if not os.path.isdir(generated):
            return False
        names = [
            name
            for name in os.listdir(generated)
            if name.startswith("agentforge-") and name.endswith(".py")
        ]
        if len(names) != 1:
            return False
        branch = names[0][:-3]
        path = snippet_path(branch)
        with open(os.path.join(work, path), encoding="utf-8") as handle:
            written = handle.read()
        return (
            'name="TARGET_DIR"' in home
            and "<dt>branch</dt>" in body
            and branch in body
            and "<dt>branch</dt>" in page
            and branch in page
            and written == "print('from-dashboard-target')"
            and not os.path.isdir(os.path.join(leaked, "generated"))
            and "<dt>branch</dt>" in empty_page
            and branch not in empty_page
        )


def _dashboard_overlay_survives_restart_ok() -> bool:
    def planner(state: GraphState) -> dict[str, str]:
        return {"plan": "plan"}

    def coder(state: GraphState) -> dict[str, str]:
        return {"code": "print('from-restart-overlay')\n"}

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
    previous_target = os.environ.get("TARGET_DIR")
    previous_graph = web.graph
    with tempfile.TemporaryDirectory() as directory:
        leaked = os.path.join(directory, "leaked")
        work = os.path.join(directory, "work")
        os.makedirs(leaked)
        os.makedirs(work)
        sqlite_path = os.path.join(directory, "checkpoints.sqlite")
        connection = sqlite3.connect(sqlite_path, check_same_thread=False)
        stub = builder.compile(checkpointer=SqliteSaver(connection))
        os.environ["TARGET_DIR"] = leaked
        web.graph = stub
        try:
            client = TestClient(web.app)
            started = client.post(
                "/start",
                data={"task": "print after restart", "TARGET_DIR": work},
            )
            if os.environ.get("TARGET_DIR") != leaked:
                return False
            thread_id = started.url.path.rstrip("/").rsplit("/", 1)[-1]
            connection.close()
            restarted = sqlite3.connect(sqlite_path, check_same_thread=False)
            stub = builder.compile(checkpointer=SqliteSaver(restarted))
            web.graph = stub
            decided = client.post(
                "/run/" + thread_id + "/decide",
                data={"decision": "approve"},
            )
            if os.environ.get("TARGET_DIR") != leaked:
                return False
            body = decided.text
        finally:
            web.graph = previous_graph
            if previous_target is None:
                os.environ.pop("TARGET_DIR", None)
            else:
                os.environ["TARGET_DIR"] = previous_target
        generated = os.path.join(work, "generated")
        if not os.path.isdir(generated):
            return False
        names = [
            name
            for name in os.listdir(generated)
            if name.startswith("agentforge-") and name.endswith(".py")
        ]
        if len(names) != 1:
            return False
        branch = names[0][:-3]
        path = snippet_path(branch)
        with open(os.path.join(work, path), encoding="utf-8") as handle:
            written = handle.read()
        return (
            "<dt>branch</dt>" in body
            and branch in body
            and written == "print('from-restart-overlay')"
            and not os.path.isdir(os.path.join(leaked, "generated"))
        )


def _approve_until_settled(client: TestClient, thread_id: str, command: str) -> str:
    body = ""
    for _ in range(4):
        body = client.post(
            "/run/" + thread_id + "/decide",
            data={"decision": "approve"},
        ).text
        if os.environ.get("TEST_COMMAND") != command:
            return ""
        if "<dt>paused</dt>" not in body:
            return body
    return ""


def _dashboard_test_command_form_ok() -> bool:
    def planner(state: GraphState) -> dict[str, str]:
        return {"plan": "plan"}

    def coder(state: GraphState) -> dict[str, str]:
        return {"code": "print('from-dashboard-test')\n"}

    def reviewer(state: GraphState) -> dict[str, str]:
        return {"review": "accept"}

    def publish(state: GraphState) -> dict[str, str]:
        if state["stderr"]:
            return {"pr_url": ""}
        return {"pr_url": "reached"}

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
    previous_command = os.environ.get("TEST_COMMAND")
    previous_graph = web.graph
    leaked = _python_command(
        "import sys; sys.stderr.write('LEAKED\\n'); sys.exit(1)"
    )
    failing = _python_command("import sys; sys.exit(1)")
    home = ""
    body = ""
    empty_body = ""
    failed_state: dict = {}
    skipped_state: dict = {}
    with tempfile.TemporaryDirectory() as directory:
        connection = sqlite3.connect(
            os.path.join(directory, "checkpoints.sqlite"),
            check_same_thread=False,
        )
        stub = builder.compile(checkpointer=SqliteSaver(connection))
        os.environ["TEST_COMMAND"] = leaked
        web.graph = stub
        try:
            client = TestClient(web.app)
            home = client.get("/").text
            started = client.post(
                "/start",
                data={
                    "task": "print from test command",
                    "TARGET_DIR": "",
                    "TEST_COMMAND": failing,
                },
            )
            if os.environ.get("TEST_COMMAND") != leaked:
                return False
            thread_id = started.url.path.rstrip("/").rsplit("/", 1)[-1]
            body = _approve_until_settled(client, thread_id, leaked)
            if not body:
                return False
            failed_state = web.load_snapshot(stub, thread_id) or {}
            empty = client.post(
                "/start",
                data={
                    "task": "print from empty command",
                    "TARGET_DIR": "",
                    "TEST_COMMAND": "   ",
                },
            )
            if os.environ.get("TEST_COMMAND") != leaked:
                return False
            empty_id = empty.url.path.rstrip("/").rsplit("/", 1)[-1]
            empty_body = _approve_until_settled(client, empty_id, leaked)
            if not empty_body:
                return False
            skipped_state = web.load_snapshot(stub, empty_id) or {}
            if os.environ.get("TEST_COMMAND") != leaked:
                return False
        finally:
            web.graph = previous_graph
            if previous_command is None:
                os.environ.pop("TEST_COMMAND", None)
            else:
                os.environ["TEST_COMMAND"] = previous_command
    failed_page = html.unescape(body)
    skipped_page = html.unescape(empty_body)
    return (
        'name="TEST_COMMAND"' in home
        and str(failed_state.get("stderr", "")).startswith("TEST_COMMAND exited")
        and "LEAKED" not in str(failed_state.get("stderr", ""))
        and failed_state.get("pr_url") == ""
        and failed_state.get("stdout") == "from-dashboard-test\n"
        and "TEST_COMMAND exited" in failed_page
        and "LEAKED" not in failed_page
        and "reached" not in failed_page
        and skipped_state.get("stderr") == ""
        and skipped_state.get("pr_url") == "reached"
        and skipped_state.get("stdout") == "from-dashboard-test\n"
        and "TEST_COMMAND exited" not in skipped_page
        and "LEAKED" not in skipped_page
        and "reached" in skipped_page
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
            stdout, stderr, _branch = run_python(source)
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


def _run_git(*args: str, cwd: str) -> None:
    completed = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError((completed.stderr or completed.stdout or "").strip())


def _init_target_repo(directory: str, bare: str, repository: str = "owner/name") -> None:
    _run_git("git", "init", "-b", "main", cwd=directory)
    _run_git(
        "git",
        "-c",
        "user.email=agentforge@local",
        "-c",
        "user.name=agentforge",
        "commit",
        "--allow-empty",
        "-m",
        "init",
        cwd=directory,
    )
    github_url = "https://github.com/" + repository + ".git"
    _run_git("git", "remote", "add", "origin", github_url, cwd=directory)
    _run_git("git", "remote", "set-url", "--push", "origin", bare, cwd=directory)


def _execute_stores_branch_ok() -> bool:
    code = "print('branch-field')\n"
    previous = os.environ.get("TARGET_DIR")
    fixed = "agentforge-cafebabe"

    class _FakeUUID:
        hex = "cafebabe" + "0" * 24

    with tempfile.TemporaryDirectory() as target:
        os.environ["TARGET_DIR"] = target
        try:
            with patch.object(uuid, "uuid4", return_value=_FakeUUID()):
                state = _blank()
                state["code"] = code
                result = execute(state)
            if result.get("branch") != fixed:
                return False
            path = os.path.join(target, snippet_path(fixed))
            if (
                result["stdout"] != "branch-field\n"
                or result["stderr"] != ""
                or not os.path.isfile(path)
            ):
                return False
            second_code = "print('reused-branch')\n"

            class _OtherUUID:
                hex = "deadbeef" + "0" * 24

            with patch.object(uuid, "uuid4", return_value=_OtherUUID()):
                again = execute(
                    {
                        **result,
                        "task": state["task"],
                        "plan": "",
                        "code": second_code,
                        "review": "",
                        "approval": "",
                        "pr_url": "",
                        "branch": result["branch"],
                    }
                )
            later = [
                name
                for name in os.listdir(os.path.join(target, "generated"))
                if name.startswith("agentforge-") and name.endswith(".py")
            ]
            with open(path, encoding="utf-8") as handle:
                contents = handle.read()
            return (
                again.get("branch") == fixed
                and later == [fixed + ".py"]
                and contents == extract_python(second_code)
                and again["stdout"] == "reused-branch\n"
            )
        finally:
            if previous is None:
                os.environ.pop("TARGET_DIR", None)
            else:
                os.environ["TARGET_DIR"] = previous


def _merge_endpoint(path: str) -> bool:
    segments = [part for part in path.split("?", 1)[0].split("/") if part]
    return "merge" in segments or "merges" in segments


def _publish_same_branch_contents_ok() -> bool:
    calls: list[tuple[str, str]] = []

    def stub_request(token: str, method: str, path: str, payload: dict | None = None) -> dict:
        calls.append((method, path))
        if method == "GET" and path == "/repos/owner/name":
            return {"default_branch": "main"}
        if method == "GET" and path.endswith("/git/ref/heads/main"):
            return {"object": {"sha": "abc"}}
        if method == "POST" and path.endswith("/pulls"):
            return {"html_url": "https://github.com/owner/name/pull/1"}
        return {}

    branch = "agentforge-feedface"
    previous_token = os.environ.get("GITHUB_TOKEN")
    previous_repo = os.environ.get("GITHUB_REPOSITORY")
    previous_target = os.environ.get("TARGET_DIR")
    os.environ["GITHUB_TOKEN"] = "test-token"
    os.environ["GITHUB_REPOSITORY"] = "owner/name"
    os.environ.pop("TARGET_DIR", None)
    try:
        with patch.object(github_module, "_request", stub_request):
            url = open_pull_request("demo", "print(1)\n", "1\n", branch)
    finally:
        for name, previous in (
            ("GITHUB_TOKEN", previous_token),
            ("GITHUB_REPOSITORY", previous_repo),
            ("TARGET_DIR", previous_target),
        ):
            if previous is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = previous
    puts = [path for method, path in calls if method == "PUT"]
    posts = [path for method, path in calls if method == "POST"]
    return (
        url == "https://github.com/owner/name/pull/1"
        and posts == [
            "/repos/owner/name/git/refs",
            "/repos/owner/name/pulls",
        ]
        and puts == ["/repos/owner/name/contents/" + snippet_path(branch)]
        and not any(_merge_endpoint(path) for _, path in calls)
    )


def _publish_consumer_repo_target_git_ok() -> bool:
    repository = "acme/widget"
    calls: list[tuple[str, str]] = []

    def stub_request(token: str, method: str, path: str, payload: dict | None = None) -> dict:
        calls.append((method, path))
        if method == "GET" and path == "/repos/" + repository:
            return {"default_branch": "main"}
        if method == "POST" and path.endswith("/pulls"):
            payload = payload or {}
            return {
                "html_url": "https://github.com/" + repository + "/pull/9",
                "head": {"ref": payload.get("head", "")},
            }
        return {}

    branch = "agentforge-beefdead"
    source = "print('from-git-target')\n"
    previous_token = os.environ.get("GITHUB_TOKEN")
    previous_repo = os.environ.get("GITHUB_REPOSITORY")
    previous_target = os.environ.get("TARGET_DIR")
    with tempfile.TemporaryDirectory() as workspace:
        bare = os.path.join(workspace, "remote.git")
        target = os.path.join(workspace, "work")
        os.makedirs(target)
        os.makedirs(bare, exist_ok=True)
        _run_git("git", "init", "--bare", "-b", "main", cwd=bare)
        _init_target_repo(target, bare, repository)
        with open(os.path.join(target, ".gitignore"), "w", encoding="utf-8") as handle:
            handle.write("generated/\n")
        rel = snippet_path(branch)
        os.makedirs(os.path.join(target, "generated"), exist_ok=True)
        with open(os.path.join(target, rel), "w", encoding="utf-8") as handle:
            handle.write(source)
        os.environ["TARGET_DIR"] = target
        os.environ["GITHUB_TOKEN"] = "test-token"
        os.environ["GITHUB_REPOSITORY"] = repository
        try:
            with patch.object(github_module, "_request", stub_request):
                url = open_pull_request("git task", source, "from-git-target\n", branch)
            listed = subprocess.run(
                ["git", "--git-dir", bare, "branch", "--list"],
                capture_output=True,
                text=True,
            )
            show = subprocess.run(
                ["git", "--git-dir", bare, "show", branch + ":" + rel],
                capture_output=True,
                text=True,
            )
            puts = [path for method, path in calls if method == "PUT"]
            posts = [path for method, path in calls if method == "POST"]
            ok = (
                url == "https://github.com/" + repository + "/pull/9"
                and branch in listed.stdout
                and show.returncode == 0
                and show.stdout == source
                and not puts
                and posts == ["/repos/" + repository + "/pulls"]
                and not any(_merge_endpoint(path) for _, path in calls)
            )
        finally:
            if previous_token is None:
                os.environ.pop("GITHUB_TOKEN", None)
            else:
                os.environ["GITHUB_TOKEN"] = previous_token
            if previous_repo is None:
                os.environ.pop("GITHUB_REPOSITORY", None)
            else:
                os.environ["GITHUB_REPOSITORY"] = previous_repo
            if previous_target is None:
                os.environ.pop("TARGET_DIR", None)
            else:
                os.environ["TARGET_DIR"] = previous_target
        return ok


def _publish_product_repo_unmerged_ok() -> bool:
    branch = "agentforge-a26cf00d"
    previous_token = os.environ.get("GITHUB_TOKEN")
    previous_repo = os.environ.get("GITHUB_REPOSITORY")
    previous_target = os.environ.get("TARGET_DIR")
    os.environ["GITHUB_TOKEN"] = "test-token"
    os.environ.pop("TARGET_DIR", None)

    def skipped(repository: str) -> bool:
        calls: list[tuple[str, str]] = []

        def stub_request(
            token: str, method: str, path: str, payload: dict | None = None
        ) -> dict:
            calls.append((method, path))
            return {}

        os.environ["GITHUB_REPOSITORY"] = repository
        with patch.object(github_module, "_request", stub_request):
            url = open_pull_request("demo", "print(1)\n", "1\n", branch)
        return url == "" and calls == []

    try:
        return skipped("mirelesDavid/agent-orchestration") and skipped(
            "mirelesdavid/agent-orchestration"
        )
    finally:
        if previous_token is None:
            os.environ.pop("GITHUB_TOKEN", None)
        else:
            os.environ["GITHUB_TOKEN"] = previous_token
        if previous_repo is None:
            os.environ.pop("GITHUB_REPOSITORY", None)
        else:
            os.environ["GITHUB_REPOSITORY"] = previous_repo
        if previous_target is None:
            os.environ.pop("TARGET_DIR", None)
        else:
            os.environ["TARGET_DIR"] = previous_target


def _publish_product_repo_target_git_ok() -> bool:
    repository = "mirelesDavid/agent-orchestration"
    calls: list[tuple[str, str]] = []
    stub_url = "https://github.com/" + repository + "/pull/42"

    def stub_request(
        token: str, method: str, path: str, payload: dict | None = None
    ) -> dict:
        calls.append((method, path))
        if method == "GET" and path == "/repos/" + repository:
            return {"default_branch": "main"}
        if method == "POST" and path.endswith("/pulls"):
            return {"html_url": stub_url}
        return {}

    branch = "agentforge-deedbeef"
    source = "print('from-product-git')\n"
    previous_token = os.environ.get("GITHUB_TOKEN")
    previous_repo = os.environ.get("GITHUB_REPOSITORY")
    previous_target = os.environ.get("TARGET_DIR")
    with tempfile.TemporaryDirectory() as workspace:
        bare = os.path.join(workspace, "remote.git")
        target = os.path.join(workspace, "work")
        os.makedirs(target)
        os.makedirs(bare, exist_ok=True)
        _run_git("git", "init", "--bare", "-b", "main", cwd=bare)
        _init_target_repo(target, bare, repository)
        with open(os.path.join(target, ".gitignore"), "w", encoding="utf-8") as handle:
            handle.write("generated/\n")
        rel = snippet_path(branch)
        os.makedirs(os.path.join(target, "generated"), exist_ok=True)
        with open(os.path.join(target, rel), "w", encoding="utf-8") as handle:
            handle.write(source)
        os.environ["TARGET_DIR"] = target
        os.environ["GITHUB_TOKEN"] = "test-token"
        os.environ["GITHUB_REPOSITORY"] = repository
        try:
            with patch.object(github_module, "_request", stub_request):
                url = open_pull_request(
                    "product git task", source, "from-product-git\n", branch
                )
            puts = [path for method, path in calls if method == "PUT"]
            posts = [path for method, path in calls if method == "POST"]
            ok = (
                url == stub_url
                and not puts
                and posts == ["/repos/" + repository + "/pulls"]
                and not any(_merge_endpoint(path) for _, path in calls)
            )
        finally:
            if previous_token is None:
                os.environ.pop("GITHUB_TOKEN", None)
            else:
                os.environ["GITHUB_TOKEN"] = previous_token
            if previous_repo is None:
                os.environ.pop("GITHUB_REPOSITORY", None)
            else:
                os.environ["GITHUB_REPOSITORY"] = previous_repo
            if previous_target is None:
                os.environ.pop("TARGET_DIR", None)
            else:
                os.environ["TARGET_DIR"] = previous_target
        return ok


def _publish_origin_match_ok() -> bool:
    calls: list[tuple[str, str]] = []

    def stub_request(token: str, method: str, path: str, payload: dict | None = None) -> dict:
        calls.append((method, path))
        if method == "GET" and path == "/repos/owner/name":
            return {"default_branch": "main"}
        if method == "POST" and path.endswith("/pulls"):
            return {"html_url": "https://github.com/owner/name/pull/2"}
        return {}

    branch = "agentforge-cafebabe"
    source = "print('origin-match')\n"
    previous_token = os.environ.get("GITHUB_TOKEN")
    previous_repo = os.environ.get("GITHUB_REPOSITORY")
    previous_target = os.environ.get("TARGET_DIR")
    with tempfile.TemporaryDirectory() as workspace:
        bare = os.path.join(workspace, "remote.git")
        target = os.path.join(workspace, "work")
        os.makedirs(target)
        os.makedirs(bare, exist_ok=True)
        _run_git("git", "init", "--bare", "-b", "main", cwd=bare)
        _init_target_repo(target, bare, "Owner/Name")
        rel = snippet_path(branch)
        os.makedirs(os.path.join(target, "generated"), exist_ok=True)
        with open(os.path.join(target, rel), "w", encoding="utf-8") as handle:
            handle.write(source)
        os.environ["TARGET_DIR"] = target
        os.environ["GITHUB_TOKEN"] = "test-token"
        os.environ["GITHUB_REPOSITORY"] = "owner/name"
        try:
            with patch.object(github_module, "_request", stub_request):
                url = open_pull_request(
                    "origin match", source, "origin-match\n", branch
                )
            ok = url == "https://github.com/owner/name/pull/2" and calls == [
                ("GET", "/repos/owner/name"),
                ("POST", "/repos/owner/name/pulls"),
            ]
        finally:
            if previous_token is None:
                os.environ.pop("GITHUB_TOKEN", None)
            else:
                os.environ["GITHUB_TOKEN"] = previous_token
            if previous_repo is None:
                os.environ.pop("GITHUB_REPOSITORY", None)
            else:
                os.environ["GITHUB_REPOSITORY"] = previous_repo
            if previous_target is None:
                os.environ.pop("TARGET_DIR", None)
            else:
                os.environ["TARGET_DIR"] = previous_target
        return ok


def _publish_origin_mismatch_ok() -> bool:
    calls: list[tuple[str, str]] = []

    def stub_request(token: str, method: str, path: str, payload: dict | None = None) -> dict:
        calls.append((method, path))
        return {}

    branch = "agentforge-badorigin"
    source = "print('mismatch')\n"
    previous_token = os.environ.get("GITHUB_TOKEN")
    previous_repo = os.environ.get("GITHUB_REPOSITORY")
    previous_target = os.environ.get("TARGET_DIR")
    with tempfile.TemporaryDirectory() as workspace:
        bare = os.path.join(workspace, "remote.git")
        target = os.path.join(workspace, "work")
        os.makedirs(target)
        os.makedirs(bare, exist_ok=True)
        _run_git("git", "init", "--bare", "-b", "main", cwd=bare)
        _init_target_repo(target, bare, "other/wrong")
        rel = snippet_path(branch)
        os.makedirs(os.path.join(target, "generated"), exist_ok=True)
        with open(os.path.join(target, rel), "w", encoding="utf-8") as handle:
            handle.write(source)
        os.environ["TARGET_DIR"] = target
        os.environ["GITHUB_TOKEN"] = "test-token"
        os.environ["GITHUB_REPOSITORY"] = "owner/name"
        ok = False
        try:
            with patch.object(github_module, "_request", stub_request):
                try:
                    open_pull_request("mismatch", source, "mismatch\n", branch)
                except RuntimeError as error:
                    message = str(error)
                    ok = (
                        "other/wrong" in message
                        and "owner/name" in message
                        and calls == []
                    )
            listed = subprocess.run(
                ["git", "--git-dir", bare, "branch", "--list"],
                capture_output=True,
                text=True,
            )
            ok = ok and branch not in listed.stdout
        finally:
            if previous_token is None:
                os.environ.pop("GITHUB_TOKEN", None)
            else:
                os.environ["GITHUB_TOKEN"] = previous_token
            if previous_repo is None:
                os.environ.pop("GITHUB_REPOSITORY", None)
            else:
                os.environ["GITHUB_REPOSITORY"] = previous_repo
            if previous_target is None:
                os.environ.pop("TARGET_DIR", None)
            else:
                os.environ["TARGET_DIR"] = previous_target
        return ok


def _test_command_cases() -> list[tuple[str, bool]]:
    previous_command = os.environ.get("TEST_COMMAND")
    previous_target = os.environ.get("TARGET_DIR")
    previous_key = os.environ.get("ANTHROPIC_API_KEY")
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
    exit_1_if_key = (
        "import os, sys; sys.exit(1 if os.environ.get('ANTHROPIC_API_KEY') else 0)"
    )
    os.environ.pop("TARGET_DIR", None)
    try:
        os.environ["TEST_COMMAND"] = _python_command(exit_1_if_snippet)
        failed, _ = _probe(code, code)
        fail_ok = (
            failed["pr_url"] == ""
            and failed["stdout"] == "Hello, World!\n"
            and failed["stderr"].startswith("TEST_COMMAND exited")
        )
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
                targeted["pr_url"] == ""
                and targeted["stdout"] == "Hello, World!\n"
                and targeted["stderr"].startswith("TEST_COMMAND exited")
            )
        os.environ.pop("TARGET_DIR", None)
        os.environ["ANTHROPIC_API_KEY"] = "should-not-leak"
        os.environ["TEST_COMMAND"] = _python_command(exit_1_if_key)
        stripped, _ = _probe(code, code)
        key_ok = (
            stripped["pr_url"] == "reached"
            and stripped["stdout"] == "Hello, World!\n"
            and stripped["stderr"] == ""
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
        if previous_key is None:
            os.environ.pop("ANTHROPIC_API_KEY", None)
        else:
            os.environ["ANTHROPIC_API_KEY"] = previous_key
    return [
        ("skip publish when TEST_COMMAND exits 1", fail_ok),
        ("publish when TEST_COMMAND exits 0", pass_ok),
        ("skip publish when TEST_COMMAND exits 1 in TARGET_DIR", target_ok),
        ("keep ANTHROPIC_API_KEY out of TEST_COMMAND", key_ok),
    ]


def main() -> int:
    failed = 0
    results: list[tuple[str, bool]] = []
    for case in CASES:
        stdout, stderr, _branch = run_python(extract_python(case["code"]))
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
    form_ok = _dashboard_target_dir_form_ok()
    results.append(("post TARGET_DIR from the dashboard", form_ok))
    print(
        ("pass: " if form_ok else "fail: ") + "post TARGET_DIR from the dashboard"
    )
    restart_ok = _dashboard_overlay_survives_restart_ok()
    results.append(("reuse dashboard overlays after a restart", restart_ok))
    print(
        ("pass: " if restart_ok else "fail: ")
        + "reuse dashboard overlays after a restart"
    )
    command_form_ok = _dashboard_test_command_form_ok()
    results.append(("post TEST_COMMAND from the dashboard", command_form_ok))
    print(
        ("pass: " if command_form_ok else "fail: ")
        + "post TEST_COMMAND from the dashboard"
    )
    for name, ok in _test_command_cases():
        results.append((name, ok))
        print(("pass: " if ok else "fail: ") + name)
    branch_ok = _execute_stores_branch_ok()
    results.append(("store the snippet branch on execute", branch_ok))
    print(("pass: " if branch_ok else "fail: ") + "store the snippet branch on execute")
    contents_ok = _publish_same_branch_contents_ok()
    results.append(("publish through contents with the stored branch", contents_ok))
    print(
        ("pass: " if contents_ok else "fail: ")
        + "publish through contents with the stored branch"
    )
    consumer_git_ok = _publish_consumer_repo_target_git_ok()
    results.append(
        (
            "publish to a consumer repo from TARGET_DIR git checkout",
            consumer_git_ok,
        )
    )
    print(
        ("pass: " if consumer_git_ok else "fail: ")
        + "publish to a consumer repo from TARGET_DIR git checkout"
    )
    product_ok = _publish_product_repo_unmerged_ok()
    results.append(
        ("skip publish into this repository without TARGET_DIR", product_ok)
    )
    print(
        ("pass: " if product_ok else "fail: ")
        + "skip publish into this repository without TARGET_DIR"
    )
    product_git_ok = _publish_product_repo_target_git_ok()
    results.append(
        ("publish from TARGET_DIR for this repository", product_git_ok)
    )
    print(
        ("pass: " if product_git_ok else "fail: ")
        + "publish from TARGET_DIR for this repository"
    )
    origin_match_ok = _publish_origin_match_ok()
    results.append(
        ("publish when TARGET_DIR origin matches GITHUB_REPOSITORY", origin_match_ok)
    )
    print(
        ("pass: " if origin_match_ok else "fail: ")
        + "publish when TARGET_DIR origin matches GITHUB_REPOSITORY"
    )
    origin_mismatch_ok = _publish_origin_mismatch_ok()
    results.append(
        (
            "fail publish when TARGET_DIR origin mismatches GITHUB_REPOSITORY",
            origin_mismatch_ok,
        )
    )
    print(
        ("pass: " if origin_mismatch_ok else "fail: ")
        + "fail publish when TARGET_DIR origin mismatches GITHUB_REPOSITORY"
    )
    failed = len([ok for _, ok in results if not ok])
    print(f"{len(results) - failed}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
