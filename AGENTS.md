# Advi-Pay engineering rules

- Use English for source, tests, documentation and application output. Preserve legacy input fixtures and migration mappings.
- This is a TND simulation. AI proposes, code decides. Only the catalog sets prices. Groq is optional and all model responses require validation. Keep all six agents and deterministic offline behavior.
- Validate identity, ownership, version, security, quantity, budget, current quote, explicit consent and human approval at the server boundary. Keep group confirmation disabled by default.
- Use integer millimes, parameterized SQL, foreign keys and versioned migrations. Acquire a write lock before reading mutable financial state. Persist the outcome and audit event in the same transaction. Replays must never debit twice.
- Run targeted tests and the full `python -m pytest tests -q` suite for each milestone. Use temporary databases, synthetic credentials and offline model doubles. Keep existing coverage. Update ROADMAP.md with evidence and limitations.
- Keep credentials, local data, logs, database sidecars and environments out of Git. Never log raw messages, credentials or provider exceptions.
- Get explicit owner permission before committing, pushing, merging, deploying, spending money, destructive operations or major architecture changes. Never use real financial services.
