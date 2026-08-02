import os

GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")
GITHUB_REPOSITORY = os.environ.get("GITHUB_REPOSITORY")  # "owner/repo" — set automatically in GH Actions
MODEL_NAME = os.environ.get("MODEL_NAME", "gemini-2.0-flash")

NEEDS_DESIGN_LABEL = "needs-design"
AWAITING_CLARIFICATION_LABEL = "awaiting-clarification"
AWAITING_REVIEW_LABEL = "awaiting-design-approval"
READY_FOR_DEV_LABEL = "ready-for-dev"

APPROVE_COMMAND = "/approve-design"
REQUEST_CHANGES_PREFIX = "/request-changes"
