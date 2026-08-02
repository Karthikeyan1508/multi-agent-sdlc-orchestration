import base64
import requests

from . import config

_API = "https://api.github.com"


def auth_headers() -> dict:
    return {
        "Authorization": f"Bearer {config.GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
    }


def get_issue(issue_number: int) -> dict:
    url = f"{_API}/repos/{config.GITHUB_REPOSITORY}/issues/{issue_number}"
    r = requests.get(url, headers=auth_headers())
    r.raise_for_status()
    return r.json()


def list_comments(issue_number: int) -> list:
    url = f"{_API}/repos/{config.GITHUB_REPOSITORY}/issues/{issue_number}/comments"
    r = requests.get(url, headers=auth_headers())
    r.raise_for_status()
    return [c["body"] for c in r.json()]


def post_comment(issue_number: int, body: str) -> None:
    url = f"{_API}/repos/{config.GITHUB_REPOSITORY}/issues/{issue_number}/comments"
    r = requests.post(url, headers=auth_headers(), json={"body": body})
    r.raise_for_status()


def add_label(issue_number: int, label: str) -> None:
    url = f"{_API}/repos/{config.GITHUB_REPOSITORY}/issues/{issue_number}/labels"
    r = requests.post(url, headers=auth_headers(), json={"labels": [label]})
    r.raise_for_status()


def remove_label(issue_number: int, label: str) -> None:
    url = f"{_API}/repos/{config.GITHUB_REPOSITORY}/issues/{issue_number}/labels/{label}"
    r = requests.delete(url, headers=auth_headers())
    if r.status_code not in (200, 404):
        r.raise_for_status()


def _get_default_branch() -> str:
    url = f"{_API}/repos/{config.GITHUB_REPOSITORY}"
    r = requests.get(url, headers=auth_headers())
    r.raise_for_status()
    return r.json()["default_branch"]


def open_design_doc_pr(issue_number: int, filename: str, content: str) -> str:
    """Creates a branch, commits the design doc to it, and opens a PR for human
    merge — deliberately never pushes straight to the default branch, even
    though the design itself was already approved on the issue. Merging is a
    separate, ordinary code-review action with normal branch protection."""
    default_branch = _get_default_branch()

    ref_url = f"{_API}/repos/{config.GITHUB_REPOSITORY}/git/ref/heads/{default_branch}"
    r = requests.get(ref_url, headers=auth_headers())
    r.raise_for_status()
    base_sha = r.json()["object"]["sha"]

    branch = f"agent/design-doc-issue-{issue_number}"
    create_ref = requests.post(
        f"{_API}/repos/{config.GITHUB_REPOSITORY}/git/refs",
        headers=auth_headers(),
        json={"ref": f"refs/heads/{branch}", "sha": base_sha},
    )
    # 422 means the branch already exists from a previous run — that's fine, reuse it.
    if create_ref.status_code not in (201, 422):
        create_ref.raise_for_status()

    path = f"docs/design/{filename}"
    encoded = base64.b64encode(content.encode()).decode()
    put = requests.put(
        f"{_API}/repos/{config.GITHUB_REPOSITORY}/contents/{path}",
        headers=auth_headers(),
        json={
            "message": f"Add design doc for #{issue_number}",
            "content": encoded,
            "branch": branch,
        },
    )
    put.raise_for_status()

    pr = requests.post(
        f"{_API}/repos/{config.GITHUB_REPOSITORY}/pulls",
        headers=auth_headers(),
        json={
            "title": f"Design doc: #{issue_number}",
            "head": branch,
            "base": default_branch,
            "body": f"Auto-generated design proposal for #{issue_number}, "
            f"already approved on the issue. Review and merge as normal.",
        },
    )
    if pr.status_code == 201:
        return pr.json()["html_url"]
    return f"(a PR for branch {branch} likely already exists — check the repo)"
