import json
from typing import List, Optional, TypedDict

from langgraph.graph import END, StateGraph

from . import audit, config, github_client
from .agents.design_agent import propose_design
from .agents.requirements_agent import analyze_requirements
from .schemas import DesignProposal, RequirementsAnalysis


class PipelineState(TypedDict, total=False):
    issue_number: int
    issue_title: str
    issue_body: str
    comments: List[str]
    requirements: Optional[RequirementsAnalysis]
    design: Optional[DesignProposal]
    trigger: str  # "new" | "clarification_reply" | "review_decision"
    decision: Optional[str]  # "approved" | "changes_requested"
    feedback: Optional[str]
    actor: str


# --- routing -----------------------------------------------------------

def router(state: PipelineState) -> str:
    if state["trigger"] in ("new", "clarification_reply"):
        return "requirements_node"
    if state["trigger"] == "review_decision" and state["decision"] == "approved":
        return "finalize_node"
    if state["trigger"] == "review_decision" and state["decision"] == "changes_requested":
        return "revise_design_node"
    raise ValueError(f"Unroutable state: {state}")


def route_after_requirements(state: PipelineState) -> str:
    if state["requirements"].open_questions:
        return "ask_clarifying_node"
    return "design_node"


# --- nodes ---------------------------------------------------------------

def requirements_node(state: PipelineState) -> PipelineState:
    result = analyze_requirements(state["issue_title"], state["issue_body"], state["comments"])
    audit.record("requirements_analyzed", state["issue_number"], "requirements_agent", result.model_dump())
    state["requirements"] = result
    return state


def ask_clarifying_node(state: PipelineState) -> PipelineState:
    questions = "\n".join(f"- {q}" for q in state["requirements"].open_questions)
    body = (
        "**Requirements agent needs clarification before proposing a design:**\n\n"
        f"{questions}\n\n"
        "Reply on this issue with answers and the pipeline will continue automatically."
    )
    github_client.post_comment(state["issue_number"], body)
    github_client.add_label(state["issue_number"], config.AWAITING_CLARIFICATION_LABEL)
    audit.record(
        "clarification_requested",
        state["issue_number"],
        "requirements_agent",
        {"questions": state["requirements"].open_questions},
    )
    return state


def design_node(state: PipelineState) -> PipelineState:
    result = propose_design(state["requirements"])
    audit.record("design_proposed", state["issue_number"], "design_agent", result.model_dump())
    state["design"] = result
    return state


def revise_design_node(state: PipelineState) -> PipelineState:
    result = propose_design(state["requirements"], feedback=state.get("feedback"))
    audit.record(
        "design_revised",
        state["issue_number"],
        "design_agent",
        {"feedback": state.get("feedback"), "new_design": result.model_dump()},
    )
    state["design"] = result
    return state


def post_for_review_node(state: PipelineState) -> PipelineState:
    d = state["design"]
    r = state["requirements"]
    hidden_state = json.dumps({"requirements": r.model_dump(), "design": d.model_dump()})
    body = (
        "**Design proposal — awaiting human review**\n\n"
        f"**Summary:** {d.summary}\n\n"
        f"**Affected components:** {', '.join(d.affected_components) or 'none identified'}\n\n"
        f"**Interface changes:** {', '.join(d.interface_changes) or 'none'}\n\n"
        f"**Risks:** {', '.join(d.risks) or 'none identified'}\n\n"
        f"**Alternatives considered:** {', '.join(d.alternatives_considered) or 'none recorded'}\n\n"
        "---\n"
        f"Reply `{config.APPROVE_COMMAND}` to approve, "
        f"or `{config.REQUEST_CHANGES_PREFIX}: <feedback>` to send it back for revision.\n"
        f"<!-- agent-state: {hidden_state} -->"
    )
    github_client.post_comment(state["issue_number"], body)
    github_client.add_label(state["issue_number"], config.AWAITING_REVIEW_LABEL)
    audit.record("posted_for_human_review", state["issue_number"], "orchestrator", {})
    return state


def finalize_node(state: PipelineState) -> PipelineState:
    d = state["design"]
    doc = (
        f"# Design doc — issue #{state['issue_number']}\n\n"
        f"{d.summary}\n\n"
        "## Affected components\n" + "\n".join(f"- {c}" for c in d.affected_components) + "\n\n"
        "## Interface changes\n" + "\n".join(f"- {c}" for c in d.interface_changes) + "\n\n"
        "## Risks\n" + "\n".join(f"- {c}" for c in d.risks) + "\n\n"
        "## Alternatives considered\n" + "\n".join(f"- {c}" for c in d.alternatives_considered) + "\n"
    )
    pr_url = github_client.open_design_doc_pr(state["issue_number"], f"issue-{state['issue_number']}.md", doc)
    github_client.remove_label(state["issue_number"], config.AWAITING_REVIEW_LABEL)
    github_client.add_label(state["issue_number"], config.READY_FOR_DEV_LABEL)
    github_client.post_comment(state["issue_number"], f"Design approved. Doc opened for merge: {pr_url}")
    audit.record(
        "design_approved_and_finalized",
        state["issue_number"],
        state["actor"],
        {"pr_url": pr_url},
    )
    return state


# --- graph assembly --------------------------------------------------------

def build_graph():
    g = StateGraph(PipelineState)
    g.add_node("requirements_node", requirements_node)
    g.add_node("ask_clarifying_node", ask_clarifying_node)
    g.add_node("design_node", design_node)
    g.add_node("revise_design_node", revise_design_node)
    g.add_node("post_for_review_node", post_for_review_node)
    g.add_node("finalize_node", finalize_node)

    g.set_conditional_entry_point(
        router,
        {
            "requirements_node": "requirements_node",
            "finalize_node": "finalize_node",
            "revise_design_node": "revise_design_node",
        },
    )

    g.add_conditional_edges(
        "requirements_node",
        route_after_requirements,
        {"ask_clarifying_node": "ask_clarifying_node", "design_node": "design_node"},
    )
    g.add_edge("ask_clarifying_node", END)
    g.add_edge("design_node", "post_for_review_node")
    g.add_edge("revise_design_node", "post_for_review_node")
    g.add_edge("post_for_review_node", END)
    g.add_edge("finalize_node", END)

    return g.compile()
