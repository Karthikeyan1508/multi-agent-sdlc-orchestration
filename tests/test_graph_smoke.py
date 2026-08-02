"""
Not a full test suite — a smoke test to verify the graph actually routes
correctly end to end, with GitHub and the model mocked out. Run with:
    python -m pytest tests/test_graph_smoke.py -v
"""

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.schemas import RequirementsAnalysis, DesignProposal  # noqa: E402

POSTED_COMMENTS = []
LABELS_ADDED = []
LABELS_REMOVED = []
AUDIT_EVENTS = []


def fake_post_comment(issue_number, body):
    POSTED_COMMENTS.append(body)


def fake_add_label(issue_number, label):
    LABELS_ADDED.append(label)


def fake_remove_label(issue_number, label):
    LABELS_REMOVED.append(label)


def fake_audit_record(event, issue_number, actor, detail):
    AUDIT_EVENTS.append(event)


def fake_open_pr(issue_number, filename, content):
    return "https://github.com/example/repo/pull/1"


CLEAR_REQUIREMENTS = RequirementsAnalysis(
    user_stories=["As a customer, I want to reset my password so that I can regain access."],
    acceptance_criteria=["Reset link expires after 15 minutes."],
    edge_cases=["User requests multiple resets in quick succession."],
    open_questions=[],
)

AMBIGUOUS_REQUIREMENTS = RequirementsAnalysis(
    user_stories=["As a customer, I want to reset my password."],
    acceptance_criteria=[],
    edge_cases=[],
    open_questions=["Should this apply to SSO-only accounts?"],
)

SAMPLE_DESIGN = DesignProposal(
    summary="Add a password-reset endpoint with a short-lived signed token.",
    affected_components=["auth-service"],
    interface_changes=["POST /auth/reset-password"],
    risks=["Rate limiting needed to prevent abuse"],
    alternatives_considered=["Email-only magic link — rejected, weaker audit trail"],
)


def _reset():
    POSTED_COMMENTS.clear()
    LABELS_ADDED.clear()
    LABELS_REMOVED.clear()
    AUDIT_EVENTS.clear()


@patch("src.graph.audit.record", side_effect=fake_audit_record)
@patch("src.graph.github_client.post_comment", side_effect=fake_post_comment)
@patch("src.graph.github_client.add_label", side_effect=fake_add_label)
@patch("src.graph.github_client.remove_label", side_effect=fake_remove_label)
@patch("src.graph.github_client.open_design_doc_pr", side_effect=fake_open_pr)
@patch("src.graph.analyze_requirements", return_value=CLEAR_REQUIREMENTS)
@patch("src.graph.propose_design", return_value=SAMPLE_DESIGN)
def test_clear_ticket_reaches_human_review(*_mocks):
    _reset()
    from src.graph import build_graph

    graph = build_graph()
    graph.invoke(
        {
            "issue_number": 1,
            "issue_title": "Add password reset",
            "issue_body": "Users need to reset their password.",
            "comments": [],
            "trigger": "new",
            "decision": None,
            "feedback": None,
            "actor": "test",
        }
    )
    assert "awaiting-design-approval" in LABELS_ADDED
    assert any("awaiting human review" in c for c in POSTED_COMMENTS)
    assert "posted_for_human_review" in AUDIT_EVENTS


@patch("src.graph.audit.record", side_effect=fake_audit_record)
@patch("src.graph.github_client.post_comment", side_effect=fake_post_comment)
@patch("src.graph.github_client.add_label", side_effect=fake_add_label)
@patch("src.graph.analyze_requirements", return_value=AMBIGUOUS_REQUIREMENTS)
def test_ambiguous_ticket_asks_for_clarification(*_mocks):
    _reset()
    from src.graph import build_graph

    graph = build_graph()
    graph.invoke(
        {
            "issue_number": 2,
            "issue_title": "Add password reset",
            "issue_body": "Users need to reset their password.",
            "comments": [],
            "trigger": "new",
            "decision": None,
            "feedback": None,
            "actor": "test",
        }
    )
    assert "awaiting-clarification" in LABELS_ADDED
    assert any("needs clarification" in c for c in POSTED_COMMENTS)


@patch("src.graph.audit.record", side_effect=fake_audit_record)
@patch("src.graph.github_client.post_comment", side_effect=fake_post_comment)
@patch("src.graph.github_client.add_label", side_effect=fake_add_label)
@patch("src.graph.github_client.remove_label", side_effect=fake_remove_label)
@patch("src.graph.github_client.open_design_doc_pr", side_effect=fake_open_pr)
def test_approval_finalizes_without_regenerating_design(*_mocks):
    _reset()
    from src.graph import build_graph

    graph = build_graph()
    graph.invoke(
        {
            "issue_number": 3,
            "issue_title": "Add password reset",
            "issue_body": "Users need to reset their password.",
            "comments": [],
            "requirements": CLEAR_REQUIREMENTS,
            "design": SAMPLE_DESIGN,  # the exact state recovered from the comment
            "trigger": "review_decision",
            "decision": "approved",
            "feedback": None,
            "actor": "reviewer1",
        }
    )
    assert "ready-for-dev" in LABELS_ADDED
    assert "awaiting-design-approval" in LABELS_REMOVED
    assert any("Design approved" in c for c in POSTED_COMMENTS)


@patch("src.graph.audit.record", side_effect=fake_audit_record)
@patch("src.graph.github_client.post_comment", side_effect=fake_post_comment)
@patch("src.graph.github_client.add_label", side_effect=fake_add_label)
@patch("src.graph.propose_design", return_value=SAMPLE_DESIGN)
def test_changes_requested_loops_back_to_revision(*_mocks):
    _reset()
    from src.graph import build_graph

    graph = build_graph()
    graph.invoke(
        {
            "issue_number": 4,
            "issue_title": "Add password reset",
            "issue_body": "Users need to reset their password.",
            "comments": [],
            "requirements": CLEAR_REQUIREMENTS,
            "design": SAMPLE_DESIGN,
            "trigger": "review_decision",
            "decision": "changes_requested",
            "feedback": "Please also consider account lockout after repeated resets.",
            "actor": "reviewer1",
        }
    )
    # should re-post for review, not finalize
    assert "awaiting-design-approval" in LABELS_ADDED
    assert any("awaiting human review" in c for c in POSTED_COMMENTS)


if __name__ == "__main__":
    test_clear_ticket_reaches_human_review()
    test_ambiguous_ticket_asks_for_clarification()
    test_approval_finalizes_without_regenerating_design()
    test_changes_requested_loops_back_to_revision()
    print("All smoke tests passed.")
