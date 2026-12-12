# Phase 7.2 — Exploratory conversation baseline

This benchmark measures observable state from the conversation orchestrator,
not the Streamlit interface or persisted checkout. It is separate from pytest
because unmet target behavior is expected in the current chatbot.

From the repository root:

```powershell
.\venv\Scripts\python.exe evaluation/run_offline.py --validate-only
.\venv\Scripts\python.exe evaluation/run_offline.py
```

The runner uses synthetic dossiers, a temporary working directory and database
path, disables Groq, and stubs the two conversational model calls. It does
not call Checkout, supervisor approval or settlement. Group confirmation is
disabled. It does not edit the original project files.

`GAP` means a target state was not met (including a missing field).
`ERROR` means the harness or implementation could not execute a scenario.
A normal run reports gaps but does not fail solely for them. `--strict` turns
gaps into a nonzero exit status; do not use it as a CI gate yet.

The 72 checks are selected behavioral assertions, not a representative
accuracy estimate. They do not measure response-text quality, price accuracy
across every reply, real provider latency, persistent recovery or financial
authorization. Those need dedicated later evaluations. The existing pytest
suite remains the regression gate.

The explicit-confirmation case checks only the orchestrator state
`AWAITING_HUMAN_APPROVAL`, not database consent or payment execution.
