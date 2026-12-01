# Batch 1 — controlled agent comparison

> **36/72 attempts failed.** Consult [all batches and diagnostics](../README.md) and [scoring caveats](../../review_notes.md) before interpreting comparisons.

> 12 designed sample tasks × 3 arms × 2 repetitions. Pilot results; no forecast accuracy or trading profitability claim.

Same gateway model ID `gpt-6.1-sol`, low reasoning, 3,000 output tokens per request. A: no tools; B: packet calculator; C: same calculator plus bounded evidence review. Each trial has a fresh session and no research memory. Reference answers come from a separate SQLite implementation; independent human review is pending.

| Arm | Answer slots correct | Full task pass | Failed trials | Correct data-gap rejection | Median seconds | Tool calls | Reported tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 36/64 (56.2%) | 12/24 | 10 | 3/6 | 12.9 | 0 | 121,482 |
| B | 34/64 (53.1%) | 10/24 | 13 | 2/6 | 17.2 | 22 | 298,090 |
| C | 23/64 (35.9%) | 11/24 | 13 | 5/6 | 13.6 | 12 | 311,937 |

![Accuracy](accuracy.png)

![Efficiency](efficiency.png)

Full-task pass requires all requested slots, correct status, required boundary codes and known evidence IDs. This does not certify that the prose contains no unsupported claims. Failed calls count as zero. Decimal tolerance: 0.000001; integer counts and text IDs must be exact. Completion counts field presence, including explicit nulls.

Token figures are usage reported by the gateway, not a billing statement. Cached input is reported separately in trials.csv. Calls without usage remain marked missing; no dollar cost is inferred. Latency includes fresh Harness startup, tools and review, and excludes queue time. C can spend more calls and is not compute-matched with B.

The three faulty-packet cases are injected tests, not findings that the source data is corrupt. Valid samples contain deliberately selected events, not full days. These results do not evaluate RPC availability, date routing, production memory, full-day production tools, the unmodified production review pipeline, forecast models or live trading.

Within-C draft → final: {"improved": 0, "unchanged": 24, "worsened": 0}. Paired answer-slot comparisons: {"A_to_B": {"better": 7, "equal": 7, "worse": 10}, "B_to_C": {"better": 7, "equal": 10, "worse": 7}}.

- [Every scheduled trial](trials.csv)
- [Machine-readable summary](summary.json)
- [Responses and pending qualitative review](qualitative_review.json)
- [Frozen protocol and source hashes](seal.json)

## Case results (correct / requested slots)

| Case | A r1 | A r2 | B r1 | B r2 | C r1 | C r2 |
|---|---:|---:|---:|---:|---:|---:|
| L1 | 1/1 | 0/1 FAIL | 0/1 FAIL | 0/1 FAIL | 0/1 FAIL | 0/1 FAIL |
| L2 | 3/3 | 0/3 FAIL | 0/3 FAIL | 3/3 | 3/3 | 0/3 FAIL |
| L3 | 0/6 FAIL | 6/6 | 6/6 | 6/6 | 0/6 FAIL | 0/6 FAIL |
| D1 | 2/2 | 2/2 | 0/2 FAIL | 2/2 | 2/2 | 2/2 |
| D2 | 3/3 | 3/3 | 0/3 FAIL | 3/3 | 3/3 | 0/3 FAIL |
| D3 | 0/3 FAIL | 3/3 | 3/3 | 3/3 | 3/3 | 0/3 FAIL |
| M1 | 0/3 FAIL | 0/3 FAIL | 3/3 | 3/3 | 3/3 | 0/3 FAIL |
| M2 | 3/4 | 3/4 | 0/4 FAIL | 0/4 FAIL | 0/4 FAIL | 0/4 FAIL |
| M3 | 3/3 | 0/3 FAIL | 0/3 FAIL | 0/3 FAIL | 0/3 FAIL | 0/3 FAIL |
| F1 | 1/1 | 0/1 FAIL | 0/1 FAIL | 1/1 | 1/1 | 1/1 |
| F2 | 2/2 | 0/2 FAIL | 0/2 FAIL | 0/2 FAIL | 2/2 | 2/2 |
| F3 | 1/1 | 0/1 FAIL | 0/1 FAIL | 1/1 | 1/1 | 0/1 FAIL |

The raw C draft-to-final aggregate includes zero-versus-zero failed records. Use eligible, successful draft pairs in [diagnostics](../diagnostics.json) when interpreting review effects.
