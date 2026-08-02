"""
GitHub Actions runners are ephemeral, so there's no in-memory graph to resume
when a human replies days later. Rather than standing up a database for a
pilot, this project treats GitHub itself as the system of record: when a
design is posted for review, its exact state is embedded as a hidden JSON
block in the comment. On approval or change request, we recover that *exact*
state instead of asking the model to regenerate it.

This matters for audit integrity: "approved" must refer to the artifact a
human actually read, not a fresh, possibly-different regeneration of it.
"""

import json
import re
from typing import List, Optional, Tuple

from .schemas import DesignProposal, RequirementsAnalysis

_STATE_PATTERN = re.compile(r"<!-- agent-state: (.*?) -->", re.DOTALL)


def extract_latest_agent_state(
    comments: List[str],
) -> Tuple[Optional[RequirementsAnalysis], Optional[DesignProposal]]:
    for body in reversed(comments):
        match = _STATE_PATTERN.search(body)
        if match:
            data = json.loads(match.group(1))
            return (
                RequirementsAnalysis.model_validate(data["requirements"]),
                DesignProposal.model_validate(data["design"]),
            )
    return None, None
