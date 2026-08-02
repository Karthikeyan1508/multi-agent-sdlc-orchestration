from pydantic import BaseModel, Field
from typing import List


class RequirementsAnalysis(BaseModel):
    user_stories: List[str] = Field(
        description="Clarified user stories in 'As a ... I want ... so that ...' form"
    )
    acceptance_criteria: List[str] = Field(
        description="Testable acceptance criteria"
    )
    edge_cases: List[str] = Field(
        description="Edge cases and failure modes a developer would need to handle"
    )
    open_questions: List[str] = Field(
        description="Genuine ambiguities that block design and need a human answer. "
        "Empty list if the ticket is clear enough to proceed."
    )


class DesignProposal(BaseModel):
    summary: str = Field(description="One-paragraph summary of the proposed approach")
    affected_components: List[str] = Field(
        description="Existing systems, services, or modules this change touches"
    )
    interface_changes: List[str] = Field(
        description="API, schema, or contract changes, if any"
    )
    risks: List[str] = Field(
        description="Risks, including security, data-handling, and compliance considerations"
    )
    alternatives_considered: List[str] = Field(
        description="Other approaches considered and why they were not chosen"
    )
