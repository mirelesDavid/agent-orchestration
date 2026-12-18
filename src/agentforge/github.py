import base64
import json
import os
import subprocess
import urllib.error
import urllib.request
import uuid

_API = "https://api.github.com"


def _request(token: str, method: str, path: str, payload: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(
        _API + path,
        data=data,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "agentforge",
        },
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read().decode()
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")
        raise RuntimeError(
            f"GitHub request failed with {error.code}: {detail}"
        ) from None
    if not body:
        return {}
    return json.loads(body)


def _env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if value:
        return value
    path = os.path.join(os.getcwd(), ".env")
    if not os.path.isfile(path):
        return ""
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped.startswith(name + "="):
                found = stripped.split("=", 1)[1].strip().strip('"').strip("'")
                if found:
                    return found
    return ""


def snippet_path(branch: str) -> str:
    return "generated/" + branch + ".py"


def _git_origin(target: str) -> bool:
    git = os.path.join(target, ".git")
    if not os.path.isdir(git) and not os.path.isfile(git):
        return False
    completed = subprocess.run(
        ["git", "-C", target, "remote", "get-url", "origin"],
        capture_output=True,
        text=True,
    )
    return completed.returncode == 0 and bool(completed.stdout.strip())


def _parse_github_repository_url(url: str) -> str:
    cleaned = url.strip()
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]
    if cleaned.startswith("git@github.com:"):
        slug = cleaned[len("git@github.com:") :]
        return slug if slug.count("/") == 1 else ""
    for prefix in (
        "https://github.com/",
        "http://github.com/",
        "ssh://git@github.com/",
    ):
        if cleaned.startswith(prefix):
            slug = cleaned[len(prefix) :]
            return slug if slug.count("/") == 1 else ""
    return ""


def _origin_slug(target: str) -> str:
    completed = subprocess.run(
        ["git", "-C", target, "remote", "get-url", "origin"],
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        return ""
    return _parse_github_repository_url(completed.stdout)


def _ensure_origin_matches_repository(target: str, repository: str) -> None:
    origin = _origin_slug(target)
    if not origin:
        raise RuntimeError(
            "TARGET_DIR origin must be a github.com HTTPS or SSH URL "
            "that matches GITHUB_REPOSITORY ("
            + repository
            + "); could not parse owner/name from origin"
        )
    if origin.lower() != repository.lower():
        raise RuntimeError(
            "TARGET_DIR origin ("
            + origin
            + ") does not match GITHUB_REPOSITORY ("
            + repository
            + ")"
        )


def _git_base(target: str) -> str:
    for ref in ("origin/HEAD", "origin/main"):
        completed = subprocess.run(
            ["git", "-C", target, "rev-parse", "--verify", ref],
            capture_output=True,
            text=True,
        )
        if completed.returncode == 0:
            return ref
    return ""


def _git_publish(target: str, branch: str, task: str, rel: str) -> None:
    base = _git_base(target)
    start = ["git", "-C", target, "checkout", "-b", branch]
    if base:
        start.append(base)
    commands = [
        start,
        ["git", "-C", target, "add", "-f", "--", rel],
        [
            "git",
            "-C",
            target,
            "-c",
            "user.email=agentforge@local",
            "-c",
            "user.name=agentforge",
            "commit",
            "-m",
            "Add snippet for " + task,
            "--",
            rel,
        ],
        ["git", "-C", target, "push", "-u", "origin", branch],
    ]
    for command in commands:
        completed = subprocess.run(command, capture_output=True, text=True)
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "").strip()
            raise RuntimeError("git failed: " + " ".join(command) + ": " + detail)


def open_pull_request(task: str, source: str, stdout: str, branch: str = "") -> str:
    token = _env("GITHUB_TOKEN")
    repository = _env("GITHUB_REPOSITORY")
    if not token or repository.count("/") != 1:
        return ""
    owner, name = repository.split("/", 1)
    prefix = "/repos/" + owner + "/" + name
    target = os.environ.get("TARGET_DIR", "").strip()
    if target and branch and _git_origin(target):
        rel = snippet_path(branch)
        path = os.path.join(target, rel)
        if not os.path.isfile(path):
            raise RuntimeError("snippet missing at " + path)
        _ensure_origin_matches_repository(target, repository)
        _git_publish(target, branch, task, rel)
        repo = _request(token, "GET", prefix)
        default_branch = repo["default_branch"]
        pull = _request(
            token,
            "POST",
            prefix + "/pulls",
            {
                "title": "agentforge: " + task,
                "head": branch,
                "base": default_branch,
                "body": "Generated snippet.\n\nStdout:\n\n```\n" + stdout + "\n```\n",
            },
        )
        return pull["html_url"]
    if repository.lower() == "mirelesdavid/agent-orchestration":
        return ""
    if not branch:
        branch = "agentforge-" + uuid.uuid4().hex[:8]
    repo = _request(token, "GET", prefix)
    default_branch = repo["default_branch"]
    ref = _request(token, "GET", prefix + "/git/ref/heads/" + default_branch)
    _request(
        token,
        "POST",
        prefix + "/git/refs",
        {"ref": "refs/heads/" + branch, "sha": ref["object"]["sha"]},
    )
    _request(
        token,
        "PUT",
        prefix + "/contents/" + snippet_path(branch),
        {
            "message": "Add snippet for " + task,
            "content": base64.b64encode(source.encode()).decode(),
            "branch": branch,
        },
    )
    pull = _request(
        token,
        "POST",
        prefix + "/pulls",
        {
            "title": "agentforge: " + task,
            "head": branch,
            "base": default_branch,
            "body": "Generated snippet.\n\nStdout:\n\n```\n" + stdout + "\n```\n",
        },
    )
    return pull["html_url"]
