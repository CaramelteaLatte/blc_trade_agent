# All controlled evaluation batches

Both batches are retained; no per-question best-of selection. Strict scores below are the frozen scores, including failures. Successful-only timing and eligible draft comparisons are post-run diagnostics, not replacement primary outcomes.

| Batch | Arm | Success / attempts | Correct / required slots | Full tasks passed | Median seconds, all | Median seconds, successful only |
|---|---|---:|---:|---:|---:|---:|
| 1 | A | 14/24 | 36/64 | 12/24 | 12.86 | 15.05 |
| 1 | B | 11/24 | 34/64 | 10/24 | 17.16 | 25.17 |
| 1 | C | 11/24 | 23/64 | 11/24 | 13.62 | 26.57 |
| 2 | A | 24/24 | 62/64 | 18/24 | 13.17 | 13.17 |
| 2 | B | 24/24 | 64/64 | 21/24 | 19.45 | 19.45 |
| 2 | C | 24/24 | 64/64 | 21/24 | 28.93 | 28.93 |

## How to interpret these results

- Transport errors count as zero under the frozen protocol. A network-disrupted batch cannot establish which arm reasons better.
- Exact hour strings and status labels can cause strict grading differences without an incorrect market statistic. All successful-trial mismatches are retained in [diagnostics.json](diagnostics.json); see [review notes](../review_notes.md).
- The frozen raw C draft aggregate counts failed zero-versus-zero records as unchanged. The diagnostic file reports only pairs with a successful final answer and an available draft; unavailable pairs are not evidence that review had no effect.
- Successful-only latency conditions on successful completion and is descriptive; it does not replace the all-attempt metric or repair network selection bias.
- [Review cards](review_cards.json) hide explicit arm/batch labels. Wording can still reveal tool use. Keep [the mapping](review_mapping.json) separate from reviewers. No independent human reviews have yet been filled in.

## Batch figures and records

- [Batch 1: full report](batch-1/README.md) · [CSV](batch-1/trials.csv) · [accuracy PNG](batch-1/accuracy.png) · [efficiency PNG](batch-1/efficiency.png)
- [Batch 2: full report](batch-2/README.md) · [CSV](batch-2/trials.csv) · [accuracy PNG](batch-2/accuracy.png) · [efficiency PNG](batch-2/efficiency.png)
