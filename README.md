# Coordination Intelligence for Multi-Agent Systems


**A lightweight decompose-and-recompute orchestration layer on top of the
[you.com](https://you.com) Finance Research API: it lifts accuracy on the hardest
tier of [FinSearchComp](https://arxiv.org/abs/2509.13160) (T3, "Complex Historical
Investigation") using only the same `deep` calls, with zero regressions.**

## The result (FinSearchComp T3-Global, 84 questions)

| System | T3-Global accuracy | Correct |
|---|---|---|
| you.com Finance Research — `deep` (published) | 58.3% | 49 / 84 |
| **+ decompose-and-recompute orchestration** | **64.3%** | **54 / 84** |
|  | **+6 points** | **+5 questions · 0 regressions** |

Same `deep` tier for both, no additional data source. The you.com API is already #1 on T3 —
a genuine data moat — and well ahead of general web agents. The orchestration layer **extracts more from it** on the multi-hop questions, with
**zero regressions** across all 84.

> **On the baseline:** 58.3% is you.com's *published* T3 `deep` figure. you.com is
> non-deterministic run-to-run — measured *live in the same session* as the layer, a
> direct `deep` call scored 60.7% (51/84), so the layer beats even that fresh run by
> **+3.6pp** with 0 regressions. Both comparisons are fully live, same tier.

## ➕ New: run the layer yourself (multi-hop / FRAMES)

The successor to this orchestration now runs as an installable runtime. See
[`relate-layer/`](relate-layer/) for lay-person instructions to **(1)** install the
wheel, **(2)** reproduce the published FRAMES numbers (you.com research `lite`
71.6% → **81.3%** with the layer, measured with the same judge you.com's own
eval harness uses), and **(3)** run it on your own questions from a CSV.

## Why it works

The hardest T3 misses aren't data-access failures, they're **composition** failures: for example, retrieve four values across different fiscal periods, then combine them, and a single
call can nail the retrieval yet slip on the arithmetic or a period edge. So we
**separate retrieval from computation**, here is the breakdown:

1. **Decompose** the question into atomic lookups — an ensemble of *K* independent
   plans, unioned for coverage and stability.
2. **Retrieve** each lookup precisely via you.com `deep`.
3. **Recompute** the answer explicitly from the itemized evidence.
4. **Arbitrate**: if the recompute agrees with a direct you.com answer, ship the
   direct answer; if they disagree, small verifier panel decides: defaulting to
   the direct answer unless the recompute is clearly better. Open-universe screening
   questions ("top-N among *all* S&P 500…") are detected and deliberately left to the API.

The net effect is *reliable* recoveries of composition errors, with **no downside**
(total zero regressions on 84 questions).

### Decision flow

Every path keeps you.com's answer **except** the single blue one — a confident recompute
that disagrees *and* wins the 2-verifier panel 2/2. That's the only place the layer changes
anything, which is the structural reason for **zero regressions**.

![Decision flow: how the layer arbitrates between you.com's direct answer and its own recompute](docs/orch_you_T3_flow.png)

*Mermaid source: [`docs/decision-flow.md`](docs/decision-flow.md).*

## How it compares to single models (with web search)

FinSearchComp evaluates models with their *own native web search*. Placed on that same
benchmark, with the *same judge*:

| System | T3-Global | Setup | Source |
|---|---|---|---|
| Gemini 2.5-pro | 27.4% | native web | FinSearchComp paper |
| Gemini 2.5-pro | 25.3% | Google Search | our run — reproduces paper ✓ |
| Fable | 36.9% | native web | our run |
| GPT-5-Thinking | 47.6% | native web | FinSearchComp paper |
| Grok 4 | 51.2% | native web | FinSearchComp paper |
| Human expert | 51.4% | — | FinSearchComp paper |
| **you.com Finance API** | **58.3%** | licensed data | you.com (published) |
| **+ this orchestration layer** | **64.3%** | you.com + decompose-recompute | this repo |

We reproduce the paper's Gemini number (**25.3% vs 27.4%**), which validates the judge
and harness. On that trusted scale, **you.com's licensed data beats every single model
_and_ the human expert baseline (51.4%)** — and this layer extends the lead to 64.3%. A
strong model with *generic* web search lands ~20 points below you.com's *licensed* data:
the gap is the data, not the model. (Full breakdown in
[`results/RESULTS.md`](results/RESULTS.md).)

## Running the benchmark

```bash
pip install -r requirements.txt
cp .env.example .env    # add YOU_API_KEY and ANTHROPIC_API_KEY
python run_benchmark.py            # all 84 T3-Global
python run_benchmark.py --limit 10 # quick sample
```

Our per-question results are in [`results/t3_results.json`](results/t3_results.json)
and the write-up in [`results/RESULTS.md`](results/RESULTS.md).

## Notes

- **you.com is non-deterministic** (~a few questions run-to-run), so the layer is
  compared *paired* against a you.com run from the same session.
- **The layer costs latency**, but additions are slight: it fires several `deep` hops per question,
  median latency per question: 167s, for a single call 139s. 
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
