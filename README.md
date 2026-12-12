# Advi-Pay

Advi-Pay is a Python and Streamlit application for exploring training courses and simulating payments in Tunisian dinars. A customer can describe a learning goal, compare options within a budget and request a quote. A supervisor sees the same terms, reviews the order and tracks the outcome on an interactive dashboard.

Originally developed for TechX ENIT × ENICarthage, the project explores how a conversational assistant can guide course selection while keeping prices, permissions and payment decisions verifiable.

**Six agents share the work.** The sales and customer intelligence agents interpret requests. The security agent checks messages, the payment agent evaluates the simulated debit, the finance agent calculates outcomes and the strategy agent proposes improvements. Groq is optional. Python controls prices and eligibility, and SQLite records customer consent, human approval and settlement together with the corresponding audit events.

[Try the demo](#offline-portfolio-demo) · [Review the architecture](#architecture) · [Read the security review](docs/SECURITY_REVIEW.md) · [See test results](ROADMAP.md)

## Offline portfolio demo

With dependencies installed, run this from the project root. Use the interpreter in your own virtual environment.

```powershell
.\venv\Scripts\python.exe portfolio_demo.py
```

Choose a temporary PIN at the hidden prompt and open the loopback URL printed by Streamlit. Under **Supervisor access**, enter the PIN and type the six characters from the image. The launcher uses a fresh temporary SQLite file, bypasses local environment files, disables Groq and seeds fictional course orders. Ctrl+C ends the session and removes the temporary directory on normal shutdown. Every launch starts a fresh scenario.

![Advi-Pay supervisor overview with synthetic payments and course revenue](docs/dashboard-preview.png)

| Screen | What to demonstrate |
|---|---|
| **Overview** | Start at 30 days with 21 settled payments, two declines and **60,440.000 TND** received. Switch to seven days, filter by **Declined** and verify the single zero-debit receipt. Search by course or by receipt, order or dossier ID. |
| **Review queue** | One confirmed order needs a human decision. A second order is approved and awaits a separate payment action. Only simulated payments can settle. |
| **Performance** | Check lifetime conversion, pending payments, supervisor declines, alert counts and strategy recommendations. Objection topics use keyword grouping of available analyses. The demo includes an explicit learning goal and a cost objection. Interest is unknown without a recognized signal. |
| **History** | Trace a receipt to its order and follow the audit events. The seeded blocked conversation shows how the supervisor can inspect a security alert. |

The period selector covers UTC dates through today. The change under revenue compares the selected window with the preceding window of equal length. Only successful debits contribute to revenue. The success rate uses settled and declined receipts as its denominator. Supervisor refusals and orders awaiting action have no receipt. The search and outcome controls filter only the activity table. Records with unusable dates remain available in History. Select **Refresh dashboard** to see activity from other sessions.

## Try the course assistant

Start a customer conversation with the 15,000 TND test balance. The following turns demonstrate how a selection changes without authorizing payment.

| Customer message | What to look for |
|---|---|
| “Compare machine learning and deep learning” | Two courses appear in the requested order. Advanced Machine Learning costs 150.000 TND less. |
| “Which one is cheaper?” | The assistant uses the current comparison. It keeps the ordering so positional follow-ups still work. |
| “The second one” | The assistant prepares a Deep Learning & Vision quote. The balance stays at 15,000.000 TND. |
| “That's too expensive” | The previous quote is withdrawn and lower-priced choices appear. |
| “I can spend up to 3000 TND” | The catalog narrows to the three eligible courses. Select one to review a new quote. |

![The assistant comparing two course totals and offering follow-up actions](docs/assistant-preview.png)

The assistant saves the last displayed list of course IDs with the dossier. It rechecks those IDs against the current catalog, quantity and total budget before resolving a follow-up. Only explicit confirmation of a current quote advances the order. Group estimates use the full seat count and remain previews.

Offline guidance covers common English learning goals and follow-ups. For questions about schedules, course duration or certification, the assistant points out which details are missing from the catalog. History stays in the local dossier. The optional model receives the current message for classification and the current exchange for intent analysis.

## Run locally

Use Python 3.13 (the CI version) or the tested Windows Python 3.15 environment. In the project folder, run these PowerShell commands.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest tests -q
```

If the checkout already has a working environment, use its Python executable. On Linux or macOS the equivalent path is `.venv/bin/python`. The requirements pin the application and test dependencies. Their transitive dependencies are resolved by pip.

For a persistent workspace, set the following variables in PowerShell before starting Streamlit. This mode opens the configured database. Use the portfolio launcher above for a disposable workspace. The PIN prompt keeps the value out of shell history.

```powershell
$env:ADVIPAY_SUPERVISOR_PIN = Read-Host "Choose a local supervisor PIN" -MaskInput
$env:ADVIPAY_MODE_TEST = "true"
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address=127.0.0.1
```

Open the local address printed by Streamlit. The masked prompt uses PowerShell 7. On other shells, set a private supervisor PIN in an ignored local `.env` file using `.env.example` as the template. A blank PIN disables supervisor access. Leave `GROQ_API_KEY` blank for offline operation. Configure a key only when you intend to send fictional chat content to Groq.

## Appearance and supervisor verification

Open the three-dot menu in the upper right and choose **System**, **Light** or **Dark**. System follows the device preference. Both palettes cover the checkout, dashboard, charts and sidebar.

The default **offline** mode uses a six-character image generated on the server. Letter case is ignored. An image expires after two minutes or one attempt. **New image** replaces an unclear challenge. Five unsuccessful attempts start a 30-second cooldown within the current Streamlit session. A new session has a separate counter. This visual challenge has accessibility limitations and provides only basic bot resistance.

### Optional Cloudflare Turnstile

1. Create a managed widget for the intended hostname using [Cloudflare's setup guide](https://developers.cloudflare.com/turnstile/get-started/).
2. For normal `app.py` launches, set `ADVIPAY_VERIFICATION=turnstile`, `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY` and `TURNSTILE_HOSTNAME` in the ignored local `.env` or server environment. Use only the hostname, without a scheme, port or path. Keep the secret on the server.
3. Restart Streamlit. The sign-in page loads Cloudflare's widget. The server checks the response with [Siteverify](https://developers.cloudflare.com/turnstile/get-started/server-side-validation/), including hostname, action and a value bound to the current challenge. Missing configuration or a failed verification blocks supervisor sign-in. The PIN is still required.
4. To return to local verification, set `ADVIPAY_VERIFICATION=offline` and restart. The disposable portfolio launcher always selects offline verification.

## Five-minute demonstration

1. Select the **15,000 TND** test balance and **Start a conversation**. Use **Reveal recovery code** in the sidebar and save it privately. Hide it before sharing the screen.
2. Enter **My budget is 3000 TND** and then **FORM-IA-PRO**. The catalog sets the price at **2,890.000 TND**. Confirm the displayed order.
3. Leave the conversation. Open the supervisor dashboard with your PIN and the configured human verification check. Open **Review queue** and check the order ID, quantity, total and balance. Select **Approve order**, then **Simulate payment**.
4. Open **History** to see the transaction and audit events. Sign out and resume the customer conversation using the recovery code. The balance is **12,110.000 TND**, including after an application restart in persistent mode.
5. Repeat with a zero opening balance to see a persisted refusal with a zero debit. In a separate dossier, enter **Quantity: 3** before selecting a course to preview a group quote. Group checkout is disabled by default.

## Architecture

A customer message passes through the security agent before any optional model call. The sales agent proposes a catalog course, and the intelligence agent summarizes the interaction. The checkout service validates the quote and records explicit consent. Human review gates the payment simulation. The finance agent aggregates stored outcomes, and the strategy agent turns those metrics into suggested actions.

```mermaid
flowchart LR
    UI[Streamlit] --> W[Checkout service]
    W --> O[Conversation orchestrator]
    O --> Sec[Security agent]
    O --> Sales[Sales agent]
    O --> Intel[Customer intelligence agent]
    W --> Pay[Payment agent]
    W --> Finance[Finance agent]
    UI --> Strategy[Strategy agent]
    Sales --> Groq
    Intel --> Groq
    Strategy --> Groq
    W --> DB[(SQLite)]
    O --> Catalog[Python training catalog]
    Pay --> Catalog
```

| Module | Responsibility |
|---|---|
| `app.py` | Customer conversation, recovery, supervisor review and reporting |
| `course_guidance.py` | Catalog comparisons, eligible alternatives and follow-ups on the most recent list |
| `dashboard.py` | UTC receipt windows, daily totals, course revenue, search and signal summaries |
| `portfolio_demo.py` | Offline fixture generation and disposable localhost launcher |
| `workflow.py` | Role and ownership checks, confirmation, approval, idempotent settlement |
| `orchestrator.py`, `agents/` | Conversation routing, deterministic security and payment checks, validated Groq results, reporting |
| `database.py`, `budget.py`, `quantity.py`, `order.py`, `consent.py`, `money.py` | Catalog, exact amounts, explicit consent and constraints |
| `repository.py`, `order_repository.py`, `order_consistency.py` | Versioned conversations, order history and atomic quote invalidation |
| `persistence.py`, `migration_v1.py` | Schema versioning, relational integrity and audit writes |

```mermaid
erDiagram
    CLIENTS ||--o{ DOSSIERS : owns
    DOSSIERS ||--o{ MESSAGES : stores
    DOSSIERS ||--o{ ORDERS : quotes
    DOSSIERS ||--o{ ALERTS : records
    DOSSIERS ||--o{ AUDIT : records
    ORDERS ||--o| CONSENTS : binds
    ORDERS ||--o| APPROVALS : requires
    ORDERS ||--o{ TRANSACTIONS : settles
```

A quote holds the offer ID, quantity, currency and catalog-derived amounts. Saving an incompatible conversation cancels the old quote in the same write. A version counter rejects a stale browser tab. At confirmation, approval and settlement the service reads the relational order again and checks its terms. A payment transaction takes a SQLite write lock before reading mutable financial state. The receipt, balance change, terminal status and audit event commit together. The original idempotency key returns the stored receipt after a retry.

## Local storage and recovery

The default database is `data/advi_pay.sqlite3`. Use `ADVIPAY_DB` to select another path. Keep it on local storage with one trusted application deployment. When using a synced project folder, point `ADVIPAY_DB` to a directory outside synchronization. To back up an active database, use SQLite's backup API or stop all writers before copying it.

The v1 migration translates schema fields, status codes, structured quote data and existing relationships. It retains original rows in `legacy_*` tables within the transaction. An inconsistent database that violates the new constraints causes the migration to roll back. Validate a **copy** first. Existing v1 dossiers have no recovery credential and are supervisor-visible only. Original user-authored text and legacy input aliases retain their language. Python applications integrating directly with the original French module names need to update imports and field names.

## Security and operating limits

| Trust boundary | Control and limitation |
|---|---|
| Customer browser | A high-entropy recovery code scopes reads and messages to one dossier. The active table holds its SHA-256 digest. Anyone holding the recovery code can resume the dossier. |
| Supervisor | A configured PIN and one-use verification establish a server-side demo session. Approval and simulated payment are separate, explicit actions. This is a shared local role with no production identity provider, account lockout or per-person attribution. |
| Model and messages | The code checks security before calling Groq, separates system instructions from user data, validates JSON and consumes only allowed fields. Pattern matching and sensitive-text detection are best effort. A model cannot set prices or authorize writes. |
| Financial state | Integer millimes, immutable order terms, catalog checks, consent and approval snapshots, balance constraints and a unique successful payment per order protect normal application writes. A person with direct filesystem or arbitrary Python access controls the database. |
| Logs and history | Operational logs contain event codes. The SQL audit records identifiers. Accepted fictional chat messages are stored separately to restore customer conversations. The local database and retained legacy data are unencrypted and require filesystem protection. |
| Deployment | Run on loopback for an educational demonstration. There is no bank connection, external payment provider, production authentication or public deployment configuration. SQLite serializes writers and the local dashboard loads its reporting data in memory. |

See the [local security review](docs/SECURITY_REVIEW.md) for findings, regression evidence and residual risks.

## Verification

To evaluate the conversation flow offline, run `python -m pytest tests/test_course_guidance.py tests/test_app.py -q`. These cases check goal matching, comparison order after restart, budget clarification, group totals, withdrawal of old quotes, role boundaries and the visible checkout controls. The tests exercise deterministic behavior and model doubles. A live comparison of hosted models would require a separate evaluation.

`python -m pytest tests -q` exercises parsing, model fallbacks, money, migrations, stale writes, rollback, exact consent, approvals, concurrent retries and the Streamlit checkout. Tests use temporary databases and disable live Groq access. GitHub Actions installs the pinned direct dependencies, checks the environment and runs pytest on Ubuntu. Milestone evidence and the status of local and hosted checks are in [ROADMAP.md](ROADMAP.md).
