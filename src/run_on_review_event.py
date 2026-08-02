from typing import Optional, Tuple

from . import config, github_client
from .graph import build_graph
from .state_recovery import extract_latest_agent_state


def parse_decision(comment_body: str) -> Tuple[Optional[str], Optional[str]]:
    text = comment_body.strip()
    if text.startswith(config.APPROVE_COMMAND):
        return "approved", None
    if text.startswith(config.REQUEST_CHANGES_PREFIX):
        feedback = text.split(":", 1)[1].strip() if ":" in text else ""
        return "changes_requested", feedback
    return None, None


def main(issue_number: int, comment_body: str, actor: str) -> None:
    decision, feedback = parse_decision(comment_body)
    if decision is None:
        return  # not a decision comment — ignore

    issue = github_client.get_issue(issue_number)
    comments = github_client.list_comments(issue_number)

    requirements, design = extract_latest_agent_state(comments)
    if requirements is None or design is None:
        github_client.post_comment(
            issue_number, "Could not find a pending design proposal on this issue to act on."
        )
        return

    state = {
        "issue_number": issue_number,
        "issue_title": issue["title"],
        "issue_body": issue.get("body") or "",
        "comments": comments,
        "requirements": requirements,
        "design": design,
        "trigger": "review_decision",
        "decision": decision,
        "feedback": feedback,
        "actor": actor,
    }

    build_graph().invoke(state)
