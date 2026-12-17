import os
import subprocess
import sys
import tempfile
import uuid

from agentforge.github import snippet_path

_TIMEOUT_SECONDS = 5
_CLIP = 4000


def extract_python(text: str) -> str:
    marker = "```"
    python_marker = "```python"
    start = text.rfind(python_marker)
    if start == -1:
        start = text.find(marker)
        if start == -1:
            return text.strip()
        rest = text[start + len(marker) :]
    else:
        rest = text[start + len(python_marker) :]
    if rest.startswith("\n"):
        rest = rest[1:]
    end = rest.find(marker)
    if end == -1:
        return rest.strip()
    return rest[:end].strip()


def _clip(text: str) -> str:
    if len(text) <= _CLIP:
        return text
    return text[:_CLIP]


def _run_file(path: str, cwd: str) -> tuple[str, str]:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin"),
        "PYTHONNOUSERSITE": "1",
    }
    try:
        completed = subprocess.run(
            [sys.executable, "-I", path],
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as error:
        stdout = error.stdout or ""
        stderr = error.stderr or ""
        if isinstance(stdout, bytes):
            stdout = stdout.decode("utf-8", "replace")
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", "replace")
        return _clip(stdout), _clip(stderr + "\nTimed out after 5 seconds.")
    return _clip(completed.stdout), _clip(completed.stderr)


def _test_failure(command: str, cwd: str) -> str:
    env = os.environ.copy()
    env.pop("ANTHROPIC_API_KEY", None)
    try:
        completed = subprocess.run(
            command,
            cwd=cwd,
            shell=True,
            env=env,
            capture_output=True,
            text=True,
            timeout=_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as error:
        stderr = error.stderr or ""
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", "replace")
        return _clip(stderr + "\nTEST_COMMAND timed out after 5 seconds.")
    if completed.returncode == 0:
        return ""
    detail = completed.stderr.strip() or completed.stdout.strip()
    failure = "TEST_COMMAND exited " + str(completed.returncode)
    if detail:
        failure = failure + "\n" + detail
    return _clip(failure)


def _with_test(stdout: str, stderr: str, cwd: str) -> tuple[str, str]:
    command = os.environ.get("TEST_COMMAND", "").strip()
    if not command:
        return stdout, stderr
    failure = _test_failure(command, cwd)
    if not failure:
        return stdout, stderr
    if stderr and not stderr.endswith("\n"):
        stderr = stderr + "\n"
    return stdout, _clip(stderr + failure)


def run_python(source: str, branch: str = "") -> tuple[str, str, str]:
    if not source.strip():
        return "", "No Python to run.", ""
    target = os.environ.get("TARGET_DIR", "").strip()
    if target:
        os.makedirs(os.path.join(target, "generated"), exist_ok=True)
        if not branch:
            branch = "agentforge-" + uuid.uuid4().hex[:8]
        path = os.path.join(target, snippet_path(branch))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(source)
        stdout, stderr = _with_test(*_run_file(path, target), target)
        return stdout, stderr, branch
    with tempfile.TemporaryDirectory() as directory:
        path = os.path.join(directory, "snippet.py")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(source)
        stdout, stderr = _with_test(*_run_file(path, directory), directory)
        return stdout, stderr, ""
