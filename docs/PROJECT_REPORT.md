# Advi-Pay project report

12 December 2026 · Local main · 963722d

## From course advice to payment review

Advi-Pay is a Python and Streamlit portfolio project that simulates buying training in Tunisian dinars. A customer can explore courses, compare costs and request a quote. A supervisor reviews the order before a separate action simulates payment.

![Supervisor overview with simulated training revenue](dashboard-preview.png)

The seeded 30-day example shows 60,440.000 TND across 21 settled payments. Two more attempts were declined, giving a success rate of 21 out of 23, or 91.3%. These figures describe fictional transactions.

### What changed

The English interface now follows the customer from course selection to a receipt. A TechX-inspired approval mark, light and dark themes, and a separate supervisor workspace give the two roles a consistent visual identity. Legacy French inputs remain supported.

### Recommended next step

Prioritize conversation quality. The dashboard already shows the payment journey. The next useful question is whether customers can change their minds, return to an earlier plan and still get the right answer.

## How the simulation works

Six roles divide the work. The application checks proposed actions against saved state and the course catalog. It keeps the authority to set prices, record consent and change a balance in Python.

| Role | Responsibility |
| --- | --- |
| Security / Fraud | Checks incoming messages before optional model calls. |
| Voice Sales | Suggests courses through text chat and compares options. |
| Customer Intelligence | Summarizes intent, interests and objections when available. |
| Payment | Simulates settlement after approval and records the outcome. |
| Finance | Calculates revenue, declines and other payment metrics. |
| Strategy | Ranks suggested actions based on the available evidence. |

### 01   Explore and recover

The customer can resume a conversation with a private recovery code. The app stores a digest of that code. Optional Groq responses must pass validation. The portfolio demo works offline and uses deterministic rules.

### 02   Review and give consent

The server checks identity, ownership, record version, quantity, budget and current catalog terms. A change that invalidates the quote withdraws it. Opening the review screen leaves the order unconfirmed until the customer explicitly consents.

### 03   Approve and settle

A supervisor makes a separate decision. For an approved order, the settlement step checks the balance under a SQLite write lock. Amounts use integer millimes. The outcome and audit event commit together. A decline debits zero and a repeated request cannot charge twice.

### 04   Inspect the result

Overview compares 7, 30 or 90 days with the preceding period. Review lists orders awaiting a decision. Performance shows longer-term trends and objections. History lets a supervisor investigate events and alerts.

## A five-person startup plan

An early version treated “a team of five to six” as an invalid registration quantity. Later, it lost the plan when the customer chose a higher budget. Both failures became regression scenarios.

### The customer’s request

Five people want to build custom models for clients, including chatbots and image recognition. They prefer to spend 12,000 TND and can stretch to 15,000 TND. The assistant keeps the two amounts separate until they choose a limit.

| Responsibility | Course for one person | TND |
| --- | --- | --- |
| Data and evaluation | Advanced Machine Learning | 2,950.000 |
| Image recognition | Deep Learning & Vision | 3,100.000 |
| Chatbots | Mastering LLMs | 2,500.000 |
| Data protection | Cybersecurity & Defense | 3,200.000 |
| Workflow automation | Agentic AI Bootcamp | 2,890.000 |

### Option A   Stay within the original target

The first four seats cost 11,750.000 TND, leaving 250.000 TND. Defer automation. Even five seats in the least expensive course cost 12,500.000 TND, so the original budget cannot cover everyone.

### Option B   Use the higher limit

One seat per course costs 14,640.000 TND. That leaves 360.000 TND under the chosen limit. The catalog has no dedicated video generation course, so that part of the customer’s request remains open.

### What happens when the customer accepts?

“I accept your offer” opens a review. The customer can inspect an individual quote, change the seat count, restart and return to the team plan with “one registration per course.” Mixed-course plans are previews. Group confirmation remains disabled by default.

## Verification and remaining risks

The full local test suite passed after the merge on Windows with Python 3.15.2. The figures below show the suite size at selected milestones. They are cumulative snapshots and should not be added together.

| Milestone | Full suite passed |
| --- | --- |
| SQLite migration and quote consistency | 693 |
| Checkout, security and initial application baseline | 731 |
| Dashboard, demo, branding and interface checks | 740 |
| Course comparisons and follow-up questions | 753 |
| Team advice, budget changes and course allocation | 768 |
| Offline image verification | 770 |
| Optional Turnstile and final local merge | 777 |

### What the tests establish

Regression tests cover concurrent requests, repeated settlement, rollback after an audit failure and restart between stages. The final focused run passed 123 checks. Edge checks included desktop and narrow layouts, theme switching and challenge refresh. Tests used temporary databases. The existing SQLite database was left unchanged.

### Supervisor access

The offline demo pairs a PIN with a one-use image challenge. It expires after two minutes and has a session cooldown after five failures. Optional Cloudflare Turnstile verifies the token, hostname, action and session challenge on the server. Verification failure denies access. Provider behavior was simulated locally.

### What still needs evidence

A shared PIN, session-only throttling and an unencrypted local database limit this build to trusted demonstrations. The image challenge also presents an accessibility barrier. Live Turnstile and Groq behavior remain unverified. The merge is local, with no push, hosted test run for this revision or deployment.

## Roadmap for the portfolio

These are proposed milestones in priority order. Each has a result that can be demonstrated before taking on more scope.

### 01   Measure and improve conversation quality

Build a repeatable set of anonymized conversations covering paraphrases, corrections, budget changes and interrupted plans. Compare offline rules with an optional model on the same examples. Track relevance, context retention, response time and exact price accuracy. Require every pricing and consent check to pass before changing models.

### 02   Make recommendations easier to trust

Add verified prerequisites, schedules and learning outcomes to the catalog when source material is available. Show why each course fits and flag missing information. Test that the assistant can explain a recommendation without inventing a credential, price or course.

### 03   Show the work behind each decision

Add a privacy-safe timeline connecting advice, quote changes, consent, review and receipt. Add optional customer feedback and display sample sizes. Keep satisfaction unavailable until genuine responses exist. Demonstrate that a supervisor can explain a decline without exposing another customer’s data.

### 04   Prepare a shareable demonstration

Record the walkthrough below and document the offline setup. Before hosting, address accessible verification, individual supervisor accounts, session expiry, shared rate limits and storage protection. Verify Turnstile with owner-configured keys and run hosted checks after separate authorization.

### Later scope decisions

Voice input and mixed-course checkout need separate design decisions. A group order would need explicit quantities and totals per course, fresh consent, human review and tests proving that a failure cannot leave a partial debit.

### Portfolio walkthrough

Run .\venv\Scripts\python.exe portfolio_demo.py from the repository root. Choose a temporary PIN. Start with 15,000.000 TND, select Agentic AI Bootcamp, consent, approve and settle once. Show the 12,110.000 TND balance and receipt. Repeat with an empty balance to demonstrate a decline. Restart for fresh sample data.

Project evidence · README.md, ROADMAP.md and docs/SECURITY_REVIEW.md at local revision 963722d.
