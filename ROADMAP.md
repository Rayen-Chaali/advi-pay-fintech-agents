# Engineering roadmap

## Dashboard and final polish

Local verification on Windows with Python 3.15.2, 12 December 2026. Branch `feat/dashboard-and-final-polish` started from `a56e116` with 731 tests passing.

| Milestone | Local evidence |
|---|---|
| Customer flow and financial overview | Added progress, private recovery, supervisor navigation, date comparisons, daily settlements and course shares. Five targeted checks and 734 full-suite tests passed. |
| Offline portfolio demo | Tested file collision protection, filtering, search, logout and snapshot integrity. Seven targeted checks and 736 full-suite tests passed. |
| TechX-inspired branding and security review | Added the Advi-Pay approval mark, session revalidation coverage, alert summaries and objection grouping. 111 targeted checks and 738 full-suite tests passed. |
| Final interface and regression checks | Verified UTC ordering and fixed objection labels. Checked the supervisor overview in Edge at 1540 and 390 pixels wide and the customer quote on desktop. 113 targeted checks and 740 full-suite tests passed. |
| Course assistant | Added goal matching, budget follow-ups, ordered comparisons, price objections and clickable choices. Edge exercised comparison, selection by position and cheaper alternatives. 225 targeted tests and 753 full-suite tests passed. |
| Team training guidance | Recognizes advisory team-size ranges, estimates one catalog seat per person and carries the scenario through product and cost follow-ups. The original five-to-six-person startup request passed through Streamlit, including the cost button. 231 targeted and 759 full-suite tests passed offline. Role assignments are illustrative. Mixed-course checkout is unavailable. |
| Team budget and plan review | Planning keeps the target and optional spending limit separate, adapts priorities to product needs and offers a phased estimate. Acceptance opens a review with individual quote choices. The three-turn startup scenario passed in Streamlit. 235 focused checks and 763 full-suite tests passed offline. Mixed-course settlement remains unavailable. |
| Extended budget and course allocation | An explicit choice of the proposed limit updates the active budget. The team plan survives an individual quote, a seat-count change and a restart. One seat per course returns to a mixed-course preview. 240 targeted and 768 full-suite tests passed offline. |
| Light and dark themes | Checked both system preferences and the theme menu in Edge using a temporary database. 12 targeted checks and 768 full-suite tests passed. |
| Offline verification | Replaced addition with a one-use image, expiry, refresh and session cooldown. 116 targeted checks and 770 full-suite tests passed. |
| Optional Turnstile | Added server verification and offline demo isolation. 123 targeted checks and 777 full-suite tests passed. Edge exercised widget delivery and refresh using a simulated provider. Live Cloudflare validation requires owner credentials. |
| Documentation | The [demo guide](README.md#offline-portfolio-demo) includes an actual [dashboard preview](docs/dashboard-preview.png). The [security review](docs/SECURITY_REVIEW.md) records controls and remaining limitations. |

All checks used temporary databases and offline model paths. Hosted CI for these local changes remains pending. The portfolio demo runs on demand and resets on each launch. Interest and objection data depend on available customer analysis. A satisfaction score is unavailable.

## TechX specification coverage

| Requirement | Demonstration and scope |
|---|---|
| Agent collaboration and customer interaction | Six roles share a dossier and validated results. The [architecture diagram](README.md#architecture) shows the handoffs. The customer uses text. Live audio is optional. |
| Simulated checkout and human oversight | Compare courses, request a quote, confirm the terms, review the order and simulate a payment. The queue distinguishes approved orders from orders awaiting review. |
| Dashboard and recommendations | Overview covers receipts and revenue. Performance tracks interactions by dossier, interest, conversion, objections, payment outcomes, alerts and strategy suggestions. History contains the event trail. |
| Security and traceability | The local role, ownership, consent, approval, replay and audit controls are covered by the [review](docs/SECURITY_REVIEW.md). The history records business events. Detailed traces of every agent exchange are partial. |
| Portfolio demonstration | The [walkthrough](README.md#try-the-course-assistant) and screenshots cover the customer and supervisor experience. A separate pitch presentation remains outstanding. |

## Earlier persistence milestones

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

- Use one trusted local deployment with fictional data. The shared supervisor PIN and verification challenge provide simulated role separation. Production identity, encrypted storage, distributed writers and real settlement are outside this project.
- Group confirmations remain disabled by default. French input compatibility and historical customer messages are intentional. Python integrations using the old module or field names require the English names.
- Migrated v1 customer records lack recovery credentials. Their history is available to the supervisor. Original rows are retained for recovery. An inconsistent legacy database may need owner-reviewed repair before migration.
- The offline and mocked Groq paths were exercised. A live provider call requires separately configured credentials. The README covers what is transmitted when Groq is enabled.
