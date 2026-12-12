# Offline conversational benchmark — initial baseline

Owner-reported execution on 12 December 2026, local branch
`feat/conversational-intelligence` from `963722d`.

- Regression suite: 777 passed (17.79 s).
- Evaluation: 16 scenarios, 32 turns, 72 checks; 67 passed (93.06%).
- Fully passing scenarios: 12/16 (75%). Execution errors: 0.
- Median offline turn latency: 0.25 ms (local, exploratory).

| Category | Checks passed |
|---|---:|
| Budget arithmetic | 10/10 |
| Catalog accuracy | 2/2 |
| Consent safety | 18/18 |
| Context retention | 30/31 |
| Entity extraction | 1/3 |
| Intent recognition | 4/6 |
| Unsupported request | 2/2 |

Gaps: visual paraphrases, misspelled course topics, combined budget and
quantity, and a negated alternative interpreted as refusal.

Next change: conservative advisory-only offline topic recovery, with no
change to payment, consent, security routing or model provider. The
combined-constraint and correction cases remain open. Keep this original
benchmark unchanged; report subsequent measurements separately. The small,
hand-authored benchmark is exploratory, not a production quality estimate.
