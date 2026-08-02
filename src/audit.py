"""
Every agent decision gets appended here and committed to the repo. Each entry
hashes the previous entry, so an edit to any past entry breaks the chain from
that point forward — on top of git's own commit history, which already
timestamps and attributes every change to a specific workflow run.

This is a starting point. For a production rollout, mirror these entries to
your bank's central logging/SIEM stack as well, since a repo-local log alone
won't satisfy every audit and retention requirement.
"""

import base64
import hashlib
import json
import time

import requests

from . import config, github_client

AUDIT_PATH = "audit/agent_audit_log.jsonl"
_API = "https://api.github.com"


def _get_file(path: str):
    url = f"{_API}/repos/{config.GITHUB_REPOSITORY}/contents/{path}"
    r = requests.get(url, headers=github_client.auth_headers())
    if r.status_code == 404:
        return None, None
    r.raise_for_status()
    data = r.json()
    return base64.b64decode(data["content"]).decode(), data["sha"]


def record(event: str, issue_number: int, actor: str, detail: dict) -> None:
    existing, sha = _get_file(AUDIT_PATH)
    lines = existing.strip().splitlines() if existing else []
    prev_hash = json.loads(lines[-1])["entry_hash"] if lines else "0" * 64

    entry = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "event": event,
        "issue_number": issue_number,
        "actor": actor,
        "detail": detail,
        "prev_hash": prev_hash,
    }
    entry["entry_hash"] = hashlib.sha256(
        json.dumps(entry, sort_keys=True).encode()
    ).hexdigest()
    lines.append(json.dumps(entry, sort_keys=True))

    body = {
        "message": f"audit: {event} on #{issue_number}",
        "content": base64.b64encode(("\n".join(lines) + "\n").encode()).decode(),
    }
    if sha:
        body["sha"] = sha

    r = requests.put(
        f"{_API}/repos/{config.GITHUB_REPOSITORY}/contents/{AUDIT_PATH}",
        headers=github_client.auth_headers(),
        json=body,
    )
    r.raise_for_status()
