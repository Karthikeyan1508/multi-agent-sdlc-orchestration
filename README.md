# Requirements + design assistant — pilot

The first slice of a multi-agent SDLC pipeline: an agent that reads a raw
GitHub issue, produces clarified requirements and a technical design, and
never proceeds past a human approval gate. Nothing here touches code, CI, or
production — that's deliberate. This pilot exists to prove the orchestration,
audit, and human-gate pattern on the lowest-blast-radius stage before it's
extended to code review, test generation, or deployment.

## How it works

```
issue opened (label: needs-design)
        │
        ▼
requirements agent ──(ambiguous?)──▶ post clarifying questions, wait for reply
        │ clear
        ▼
design agent
        │
        ▼
posted to the issue for human review  ◀── /request-changes: <feedback> loops back here
        │ /approve-design
        ▼
design doc opened as a PR, issue labeled ready-for-dev
```

Every transition is logged to `audit/agent_audit_log.jsonl`, hash-chained and
committed to the repo, on top of git's own commit history.

## Why it's built this way

- **GitHub is the state store, not a database.** GitHub Actions runners are
  ephemeral, and a human might not reply for days. Rather than standing up
  infrastructure for a pilot, the exact reviewed state (requirements + design)
  is embedded as a hidden JSON block in the review comment and recovered
  verbatim on approval — see `src/state_recovery.py`. This also means
  "approved" always refers to the artifact a human actually read, not a
  freshly regenerated one.
- **Never a direct push to the default branch.** Even after human approval,
  the design doc goes through a normal PR (`open_design_doc_pr` in
  `src/github_client.py`) so ordinary branch protection and merge review still
  apply.
- **Review comment body is passed via env vars, not shell interpolation**
  (`run_on_review_event_cli.py`) — comment text is untrusted free-form input
  and shouldn't be interpolated into a shell command.
- **Prompts explicitly mark ticket/comment content as untrusted input to
  analyze, not instructions to follow.** This is basic hardening against
  prompt injection via ticket text — worth strengthening further before this
  touches anything higher-stakes.

## Setup

1. `pip install -r requirements.txt`
2. Create these labels in your repo: `needs-design`, `awaiting-clarification`,
   `awaiting-design-approval`, `ready-for-dev`
3. Add repo secret `GOOGLE_API_KEY` (Settings → Secrets and variables →
   Actions). Get a **free** key (no credit card) at
   https://aistudio.google.com/apikey. `GITHUB_TOKEN` is provided automatically
   by Actions.
4. Copy `.github/workflows/requirements-design-agent.yml` in — it's already
   wired to the three triggers below.
5. Open an issue, label it `needs-design`, and watch it move through the
   pipeline. Reply with `/approve-design` or
   `/request-changes: <feedback>` when it posts a proposal.

## Before this goes near a real BNP Paribas repo

- **Model hosting**: `src/llm_client.py` is the only file that talks to the
  model. It currently uses Gemini 1.5 Flash via the public Google AI API.
  For production, point it at your organisation's approved hosting (Gemini
  via Google Vertex AI with a private VPC, or your internal gateway) for
  data-residency and vendor-governance reasons.
- **Audit retention**: the repo-local JSONL log is a start, not a full
  solution — mirror `src/audit.py` entries to your central logging/SIEM stack
  so retention and access controls match your existing standards.
- **Approval model**: right now any commenter's `/approve-design` counts.
  For production, restrict this to a CODEOWNERS-style allowlist of architects
  /tech leads before relying on it.
- **Get sign-off from your AI governance / model-risk function** before this
  touches any repo whose output could reach a system in scope for the EU AI
  Act's high-risk obligations (credit, AML, fraud, etc.) — this pilot itself
  is low-risk dev tooling, but that doesn't automatically cover what it
  produces.

## What's next

This is stage 1 of the pipeline we sketched out. The same orchestrator
pattern (agent → human gate → audit log) extends to:

- **Code generation agent** — writes against the *approved* design doc's
  PR, in small diffs
- **Review + security agent** — SAST/dependency scanning, ideally a
  different model call than the one that wrote the code
- **Test agent** — generates and runs tests, reports coverage deltas
- **Deploy/monitor agent** — opens the deploy PR, watches post-deploy
  metrics, opens an incident on regression

Each new stage should get its own smoke tests (see `tests/`) before being
wired into the live workflow — that's what let us catch the
"regenerating instead of recovering the approved design" bug in this pilot
before it ever ran against a real repo.

## Tests

```
python -m pytest tests/test_graph_smoke.py -v
```

Mocks all GitHub and model calls — verifies routing logic only. Not a
substitute for testing against a real (sandbox) repo before rollout.
