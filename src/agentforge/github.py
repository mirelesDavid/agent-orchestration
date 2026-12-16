import base64
import json
import os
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


def open_pull_request(task: str, source: str, stdout: str) -> str:
    token = _env("GITHUB_TOKEN")
    repository = _env("GITHUB_REPOSITORY")
    if not token or repository.count("/") != 1:
        raise RuntimeError("GITHUB_TOKEN and GITHUB_REPOSITORY are required")
    owner, name = repository.split("/", 1)
    prefix = "/repos/" + owner + "/" + name
    repo = _request(token, "GET", prefix)
    default_branch = repo["default_branch"]
    ref = _request(token, "GET", prefix + "/git/ref/heads/" + default_branch)
    branch = "agentforge-" + uuid.uuid4().hex[:8]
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
