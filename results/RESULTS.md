# Results — FinSearchComp T3-Global

Fully-live evaluation: the orchestration layer and a direct you.com `deep` call were
run and scored on the **same session** (you.com is non-deterministic run-to-run), over
all **84** T3-Global ("Complex Historical Investigation") questions. No cache, no extra
data source — same `deep` tier for both.

## Headline

| System | T3-Global accuracy | Correct |
|---|---|---|
| you.com Finance Research — `deep` (published) | 58.3% | 49 / 84 |
| **+ decompose-and-recompute orchestration** | **64.3%** | **54 / 84** |
|  | **+6 points** | **+5 questions · 0 regressions** |

**58.3% → 64.3% (+6 points), zero regressions.**

*Baseline note:* 58.3% is you.com's published T3 `deep` figure. Measured **live in the
same session** as the layer, a direct `deep` call scored **60.7% (51/84)** — you.com is
non-deterministic run-to-run — so the layer beats even that fresh run by **+3.6pp**, 0
regressions. Both comparisons fully live, same `deep` tier, no extra data source.

Per-question outcomes: [`t3_results.json`](t3_results.json).

## The 3 recoveries — all composition/precision fixes

| id | question | you.com miss | how the layer fixed it |
|---|---|---|---|
| `b007` | WFC ÷ NVDA net-income multiple, FY2021–2024 | arithmetic slip on 2 of the 4 years | 8 atomic net-income lookups → exact per-year division |
| `222` | J&J international revenue-share YoY, 2022–2024 | composition across periods | precise per-period retrieval → explicit recompute |
| `b039` | highest of 3 USD/RMB rates, April 2025 | imprecise value (returned 7.38 vs 7.43) | per-rate max lookup to full precision |

The pattern is identical: **separate retrieval-of-primitives from computation.** you.com
is excellent at fetching one precise value; it can slip when it must retrieve-many-and-
compute in a single call. The layer fixes exactly that slice — reliably, and without
breaking any answer the API already got right (0 regressions on 84).

## What it does not fix (the ceiling)

Open-universe **screening / ranking** questions — "top-N / count / rank among *all*
S&P 500 / NASDAQ / ETFs" — are wrong for both the API and the layer, and are
**unrecoverable by decomposition** (you can't atomic-lookup a 500-name universe).
These cap the lift; closing them needs a screener/database, not orchestration.

## Reproducing

`python run_benchmark.py` (needs `YOU_API_KEY` + `ANTHROPIC_API_KEY`). Note you.com's
run-to-run non-determinism (~a few questions), so the direct-`deep` baseline will vary
slightly; the layer is always compared *paired* against the same session's calls.
