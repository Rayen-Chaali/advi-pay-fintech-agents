# Advi-Pay

Advi-Pay is a local FinTech simulation built for the TechX ENIT × ENICarthage hackathon. A customer chooses a training course, reviews the catalog price in Tunisian dinars, and explicitly confirms a quote. A supervisor reviews the same order before a simulated debit can occur.

**AI proposes, code decides.** The sales, intelligence and strategy agents can use Groq. Python owns catalog prices, quantities, budgets and permissions. SQLite records the consent, approval and payment outcome. The customer flow also works offline.

## Run locally

Use Python 3.13 (the CI version) or the tested Windows Python 3.15 environment. In the project folder, run these PowerShell commands.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest tests -q
```

If the checkout already has a working environment, use its Python executable. On Linux or macOS the equivalent path is `.venv/bin/python`. The requirements pin the application and test dependencies. Their transitive dependencies are resolved by pip.

For a repeatable demonstration, set the following variables in PowerShell before starting Streamlit. The PIN prompt keeps the value out of shell history.

```powershell
$env:ADVIPAY_SUPERVISOR_PIN = Read-Host "Choose a local supervisor PIN" -MaskInput
$env:ADVIPAY_MODE_TEST = "true"
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address=127.0.0.1
```

Open the local address printed by Streamlit. The masked prompt uses PowerShell 7. On other shells, set a private supervisor PIN in an ignored local `.env` file using `.env.example` as the template. A blank PIN disables supervisor access. Leave `GROQ_API_KEY` blank for offline operation. Configure a key only when you intend to send fictional chat content to Groq.

## Five-minute demonstration

1. Select the **15,000 TND** test balance and **Start a conversation**. Save the private recovery code from the sidebar.
2. Enter **My budget is 3000 TND** and then **FORM-IA-PRO**. The catalog sets the price at **2,890.000 TND**. Confirm the displayed order.
3. Leave the conversation. Open the supervisor dashboard with your PIN and the arithmetic challenge. Check the order ID, quantity, total and balance. Select **Approve order**, then **Simulate payment**.
4. Open **History** to see the transaction and audit events. Resume the customer conversation using the recovery code. The balance is **12,110.000 TND**, including after an application restart.
5. Repeat with a zero opening balance to see a persisted refusal with a zero debit. In a separate dossier, enter **Quantity: 3** before selecting a course to preview a group quote. Group checkout is disabled by default.

## Architecture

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
| Supervisor | A configured PIN and a one-use arithmetic challenge establish a server-side demo session. Approval and simulated payment are separate, explicit actions. This is a shared local role with no production identity provider, account lockout or per-person attribution. |
| Model and messages | The code checks security before calling Groq, separates system instructions from user data, validates JSON and consumes only allowed fields. Pattern matching and sensitive-text detection are best effort. A model cannot set prices or authorize writes. |
| Financial state | Integer millimes, immutable order terms, catalog checks, consent and approval snapshots, balance constraints and a unique successful payment per order protect normal application writes. A person with direct filesystem or arbitrary Python access controls the database. |
| Logs and history | Operational logs contain event codes. The SQL audit records identifiers. Accepted fictional chat messages are stored separately to restore customer conversations. The local database and retained legacy data are unencrypted and require filesystem protection. |
| Deployment | Run on loopback for an educational demonstration. There is no bank connection, external payment provider, production authentication or public deployment configuration. SQLite serializes writers and the local dashboard loads its reporting data in memory. |

## Verification

`python -m pytest tests -q` exercises parsing, model fallbacks, money, migrations, stale writes, rollback, exact consent, approvals, concurrent retries and the Streamlit checkout. Tests use temporary databases and disable live Groq access. GitHub Actions installs the pinned direct dependencies, checks the environment and runs pytest on Ubuntu. Milestone evidence and the status of local and hosted checks are in [ROADMAP.md](ROADMAP.md).
