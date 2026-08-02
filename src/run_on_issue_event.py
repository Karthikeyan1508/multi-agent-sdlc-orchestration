import sys

from . import config, github_client
from .graph import build_graph


def main(issue_number: int, trigger: str, actor: str = "github-actions") -> None:
    if trigger == "clarification_reply":
        github_client.remove_label(issue_number, config.AWAITING_CLARIFICATION_LABEL)

    issue = github_client.get_issue(issue_number)
    comments = github_client.list_comments(issue_number)

    state = {
        "issue_number": issue_number,
        "issue_title": issue["title"],
        "issue_body": issue.get("body") or "",
        "comments": comments,
        "trigger": trigger,
        "decision": None,
        "feedback": None,
        "actor": actor,
    }

    build_graph().invoke(state)


if __name__ == "__main__":
    main(issue_number=int(sys.argv[1]), trigger=sys.argv[2])
