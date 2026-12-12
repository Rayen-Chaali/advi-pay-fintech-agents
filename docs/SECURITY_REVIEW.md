# Advi-Pay security review

**12 December 2026 · Local simulation · feat/dashboard-and-final-polish**

This review covers the Python checkout service, SQLite write boundaries, Streamlit session and reporting paths, and the offline demo launcher. Verification used isolated databases, fictional identities and offline model responses.

## Findings and changes

| Area | Review result | Verification |
|---|---|---|
| Recovery code visibility | The customer must explicitly reveal the code. Leaving the conversation clears access and the reveal control. | `test_recovery_code_requires_explicit_reveal_and_resets` |
| Supervisor session | The service validates the current supervisor credential before the app constructs navigation, charts or data tables. A failed recheck clears the session. | `test_supervisor_rechecked_before_rendering`, `test_customer_isolation_and_roles` |
| Conversational guidance | The service checks security before resolving a comparison. Follow-ups use only course IDs from the current dossier, checked against today's catalog and current constraints. Selecting a different list withdraws the previous quote. | `test_advisor_is_scoped_to_owner_and_checks_security`, `test_replacement_suggestions_invalidate_old_quote` |
| Human decision | Review buttons use the displayed order ID and dossier version. The service rechecks order state, ownership, consent, catalog terms and approval inside the write transaction. | `test_stale_quote_and_consent`, `test_tampered_state_fails_closed`, `test_end_to_end` |
| Payment retries | A retry of a completed payment returns the stored result for that key. A conflicting order or second key cannot trigger another debit. Failed writes roll back with the audit event. | `test_concurrent_payment`, `test_interrupted_payment_can_be_retried`, `test_idempotency_key_belongs_to_order` |
| Report scope | Receipt search uses an explicit set of display fields. Objection categories use fixed labels. Filter changes preserve the supervisor snapshot. | `test_receipt_search_filters_and_projects_only_public_report_fields`, `test_demo_dashboard_filtering_and_logout` |
| Demo isolation | The launcher uses exclusive file creation in a temporary directory, localhost binding and offline mode. The seed routine rejects an existing file. | `test_seeder_preserves_existing_file` |
| Agent boundaries | Security checks run before model calls. Model data cannot authorize a debit or supply the price. Operational logging uses event codes. | `test_block_before_llm`, `test_llm_cannot_approve_or_price`, `test_secret_redaction` |

### Verification modes

The offline image expires after 120 seconds and the server consumes each attempt. The optional Turnstile path checks the PIN and a server-validated token tied to the configured hostname, supervisor action and a per-challenge nonce. The widget loads a third-party script on the sign-in page in Turnstile mode. The portfolio launcher forces offline mode.

Tests cover incorrect or expired answers, replay, refresh, cooldown, missing settings, provider timeouts and mismatched provider responses. Edge exercised the widget using a local provider double. Live provider behavior remains unverified.

## Reproduce the checks

```powershell
python -m pytest -q tests/test_course_guidance.py tests/test_app.py tests/test_dashboard.py tests/test_portfolio_demo.py tests/test_workflow.py tests/test_security.py tests/test_order_repository.py
python -m pytest tests -q
```

## Residual risks

- The shared PIN and one-use challenge provide demo role separation. Five failures trigger a 30-second session cooldown. Individual attribution, account-wide lockout and authenticated session expiry remain outside the demo. The offline image may be machine-readable and requires vision. Credential changes take effect when the running server sees the new value and the session next reruns.
- Anyone with a recovery code can resume its dossier. A person with filesystem access can read or alter local SQLite files, including historical messages. Only use fictional data on a trusted machine.
- The deterministic security rules can miss novel inputs. Live Groq calls are outside this review. The local demo has no bank or payment-provider integration.
- The dashboard reads portfolio data into memory on refresh. The checks cover a local prototype. They do not establish capacity for a public service or constitute an independent penetration test.
