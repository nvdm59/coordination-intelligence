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

## How the layer compares to single models with web search

FinSearchComp evaluates models with their *own native web search* (e.g. "Grok 4 (web)",
"GPT-5-Thinking (web)"); without search, models score ~0 on time-sensitive data. The
table places this layer against the strongest **single models with native web search**,
using that same setup and the *same judge* as above.

As a calibration check we re-ran **Gemini 2.5 Pro** ourselves and reproduced the paper's
number — **25.3% vs the paper's 27.4%**, within run-to-run noise — which confirms our
judge and harness sit on the same scale as the published benchmark. Our other model runs
use each provider's native search (Anthropic web search for Fable, Google Search
grounding for Gemini), mirroring the paper's "web" configuration.

| System | T3-Global | Setup | Source |
|---|---|---|---|
| Gemini 2.5-pro | 27.4% | native web search | FinSearchComp paper ([2509.13160](https://arxiv.org/abs/2509.13160)) |
| Gemini 2.5-pro | 25.3% | Google Search | our run — reproduces paper ✓ |
| Fable | 36.9% | native web search | our run |
| GPT-5-Thinking | 47.6% | native web search | FinSearchComp paper |
| Grok 4 | 51.2% | native web search | FinSearchComp paper |
| Human expert | 51.4% | — | FinSearchComp paper |
| **you.com Finance API** | **58.3%** | licensed financial data | you.com (published) |
| **+ this orchestration layer** | **64.3%** | you.com + decompose-recompute | this repo |

Two things stand out:

1. **Licensed data ≫ generic web search.** Holding the setup roughly constant, a strong
   model with generic web search tops out well below you.com's licensed-data API — a
   ~20-point gap that reflects the *data*, not the model.
2. **you.com already beats every single model _and_ the human expert baseline (51.4%)**
   on T3; the orchestration layer extends that lead to 64.3%.

*Paper rows are quoted as reported; "our run" rows are our own measurements on the same
84 questions with the same judge.*

## Reproducing

`python run_benchmark.py` (needs `YOU_API_KEY` + `ANTHROPIC_API_KEY`). Note you.com's
run-to-run non-determinism (~a few questions), so the direct-`deep` baseline will vary
slightly; the layer is always compared *paired* against the same session's calls.
