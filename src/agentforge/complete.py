import json
import os
import urllib.error
import urllib.request

MODEL = "claude-haiku-5-5"
_URL = "https://api.anthropic.com/v1/messages"


def _api_key() -> str:
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if key:
        return key
    path = os.path.join(os.getcwd(), ".env")
    if not os.path.isfile(path):
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped.startswith("ANTHROPIC_API_KEY="):
                value = stripped.split("=", 1)[1].strip().strip('"').strip("'")
                if value:
                    return value
    raise RuntimeError("ANTHROPIC_API_KEY is not set")


def complete(prompt: str) -> str:
    body = json.dumps(
        {
            "model": MODEL,
            "max_tokens": 256,
            "messages": [{"role": "user", "content": prompt}],
        }
    ).encode()
    request = urllib.request.Request(
        _URL,
        data=body,
        headers={
            "x-api-key": _api_key(),
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")
        raise RuntimeError(
            f"Anthropic request failed with {error.code}: {detail}"
        ) from None
    text = "".join(
        block["text"]
        for block in payload["content"]
        if block.get("type") == "text"
    )
    return text.strip()
