# coordination-intelligence

**A lightweight decompose-and-recompute orchestration layer on top of the
[you.com](https://you.com) Finance Research API — it lifts accuracy on the hardest
tier of [FinSearchComp](https://arxiv.org/abs/2509.13160) (T3, "Complex Historical
Investigation") using only the same `deep` calls, with zero regressions.**

## The result (FinSearchComp T3-Global, 84 questions)

| System | T3-Global accuracy | Correct |
|---|---|---|
| you.com Finance Research — `deep` (published) | 58.3% | 49 / 84 |
| **+ decompose-and-recompute orchestration** | **64.3%** | **54 / 84** |
|  | **+6 points** | **+5 questions · 0 regressions** |

Same `deep` tier for both, no additional data source. The API is already #1 on T3 —
a genuine data moat — and well ahead of general web agents. The orchestration layer
doesn't replace it; it **extracts more from it** on the multi-hop questions, with
**zero regressions** across all 84.

> **On the baseline:** 58.3% is you.com's *published* T3 `deep` figure. you.com is
> non-deterministic run-to-run — measured *live in the same session* as the layer, a
> direct `deep` call scored 60.7% (51/84), so the layer beats even that fresh run by
> **+3.6pp** with 0 regressions. Both comparisons are fully live, same tier.

## Why it works

The hardest T3 misses aren't data-access failures — they're **composition** failures:
retrieve four values across different fiscal periods, then combine them, and a single
call can nail the retrieval yet slip on the arithmetic or a period edge. So we
**separate retrieval from computation**:

1. **Decompose** the question into atomic lookups — an ensemble of *K* independent
   plans, unioned for coverage and stability.
2. **Retrieve** each lookup precisely via you.com `deep`.
3. **Recompute** the answer explicitly from the itemized evidence.
4. **Arbitrate**: if the recompute agrees with a direct you.com answer, ship the
   direct answer; if they disagree, a small verifier panel decides — defaulting to
   the direct answer unless the recompute is clearly better. Open-universe screening
   questions ("top-N among *all* S&P 500…") are detected and left to the API.

The net effect is *reliable* recoveries of composition errors, with **no downside**
(zero regressions on 84 questions).

## Run it

```bash
pip install -r requirements.txt
cp .env.example .env    # add YOU_API_KEY and ANTHROPIC_API_KEY
python run_benchmark.py            # all 84 T3-Global
python run_benchmark.py --limit 10 # quick sample
```

Our per-question results are in [`results/t3_results.json`](results/t3_results.json)
and the write-up in [`results/RESULTS.md`](results/RESULTS.md).

## Honest notes

- **you.com is non-deterministic** (~a few questions run-to-run), so the layer is
  compared *paired* against a you.com run from the same session.
- **The layer costs latency**, not less — it fires several `deep` hops per question,
  so it is slower than a single call (~2× median). The trade is accuracy for latency.
- **Ceiling**: open-universe *screening/ranking* questions ("top-N / count among all
  S&P 500 / NASDAQ") are wrong for both the API and the layer and are unrecoverable by
  decomposition — they need a screener/database, not orchestration. That caps the lift.

## Attribution

- **Benchmark**: FinSearchComp (arXiv [2509.13160](https://arxiv.org/abs/2509.13160)),
  dataset `ByteSeedXpert/FinSearchComp` on Hugging Face, CC-BY-4.0. The T3-Global
  questions in [`data/`](data/) are redistributed under that license.
- **Data engine**: [you.com Finance Research API](https://you.com/benchmarks).

## License

Code: MIT (see [LICENSE](LICENSE)). Benchmark data: CC-BY-4.0 (see above).
