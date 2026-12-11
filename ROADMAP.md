# Engineering roadmap

| Milestone | Status and evidence |
|---|---|
| Baseline audit | Verified 684 passing tests on Windows, Python 3.15.2 and pytest 9.2.0. Branch `feat/sqlite-persistence` at `c3b19a1` included four pending files. Step 47's quote protection call was unreachable after an exception. |
| English conversion | Translated the interface, agent prompts, output, code, schema, tests and documentation. Retained legacy input patterns, compatibility fixtures and migration vocabulary. The original 684 cases passed after converting the core. |
| SQLite and Step 47 | Conversation save, quote invalidation and audit share a transaction. Version checks reject stale saves. New constraints guard order terms, monetary arithmetic, balance writes and one active quote. The v1 migration retains archived rows. 157 targeted tests and 693 full-suite tests passed at this milestone. |
| Consent, review and payment | Persisted exact order snapshots, explicit consent, human decisions, idempotency keys, declines and debit receipts. Tests cover concurrent requests with identical and distinct keys, rollback after an injected audit failure, and restart between stages. |
| Defensive security | Added customer recovery credentials, scoped dossier reads, supervisor verification, stricter model JSON validation and redacted operational logging. Negative tests cover role checks, prompt handling, tampered snapshots and direct balance edits. 132 targeted tests and 729 full-suite tests passed after checkout integration. |
| Streamlit | Added persistent chat, test balances, supervisor review, explicit settlement, multi-client metrics, recommendations and history. 84 targeted checks passed. AppTest covered a complete checkout and recovery. A localhost server check exercised startup, course selection, consent and logout against a temporary database. |
| Quality and documentation | Pinned direct dependencies, documented installation, local operation, architecture, demo and security limits. Verified the actual v1 schema with synthetic historical financial data. Ruff formatting, selected lint checks, application type checks and pip dependency checks passed. |
| Final local suite | 731 passing tests with Groq disabled. All SQLite tests and UI smoke checks use isolated databases. |
| Hosted CI | GitHub reports a successful push workflow for the original `c3b19a1` checkpoint. A hosted run for this local diff requires a separately authorized commit and push. |

## Boundaries for the demonstration

- Use one trusted local deployment with fictional data. The shared supervisor PIN and arithmetic challenge provide simulated role separation. Production identity, encrypted storage, distributed writers and real settlement are outside this project.
- Group confirmations remain disabled by default. French input compatibility and historical customer messages are intentional. Python integrations using the old module or field names require the English names.
- Migrated v1 customer records lack recovery credentials. Their history is available to the supervisor. Original rows are retained for recovery. An inconsistent legacy database may need owner-reviewed repair before migration.
- The offline and mocked Groq paths were exercised. A live provider call requires separately configured credentials. The README covers what is transmitted when Groq is enabled.
