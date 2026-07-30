# Run the coordination layer yourself — install, reproduce, then try your own data

This folder lets you run the **Relate coordination layer** (the multi-hop successor to
the FinSearchComp orchestration in this repo) on your own machine, in three steps:

1. **Install** the runtime wheel
2. **Reproduce** the published FRAMES numbers — in the same setup we used
3. **Run it on your own data** from a simple CSV

Everything runs locally. Your queries go to the APIs *you* configure (you.com for
retrieval, Anthropic for the reasoning model, OpenAI only for grading) — they never
pass through us.

## The numbers you'll be reproducing

Measured on all 824 questions of [FRAMES](https://huggingface.co/datasets/google/frames-benchmark)
(Google's multi-hop reasoning benchmark), inside
[you.com's own open-source eval harness](https://github.com/youdotcom-oss/web-search-api-evals),
with their published grader:

| System | Accuracy | p50 latency | you.com API cost / 1k |
|---|---:|---:|---:|
| you.com research `lite` | 71.6% | 3.7 s | $12 |
| you.com research `standard` | 76.8% | 11.5 s | $50 |
| you.com research `deep` | 84.0% | 12.5 s | $100 |
| **+ coordination layer** (over their $5/1k search primitive) | **81.3%** | **9.2 s** | **~$34 + orchestration** |

Above `standard` with paired significance p = 0.001; statistically even with `deep`
(p = 0.25) at about a third of its per-call cost. The layer decomposes each question
into simple `/v1/search` calls, recomposes with evidence-grounded reasoning, and
overrides the baseline `lite` answer only when an adjudication step confirms the
evidence supports it — so the baseline is a floor by construction.

---

## Step 1 — Install (2 minutes)

Requirements: Python 3.10+ and the `relate_runtime` wheel file (distributed directly —
[email us](mailto:info@relatelab.dev) if you don't have it).

```bash
python3 -m venv relate-env && source relate-env/bin/activate
pip install relate_runtime-0.1.0-py3-none-any.whl
pip install pandas datasets   # for the eval scripts in this folder
```

Set your keys (three needed for a faithful reproduction):

```bash
export SEARCH_API_KEY=...      # you.com API key  (api.you.com — powers retrieval + the lite baseline)
export ANTHROPIC_API_KEY=...   # runs the reasoning model (claude-sonnet-5, the configuration we published)
export OPENAI_API_KEY=...      # grading ONLY — the FRAMES judge is gpt-5.4-mini, same as you.com's harness
```

> **Why an OpenAI key?** The accuracy numbers above were graded by the judge model
> you.com's own harness uses (GPT-5.4-mini, FRAMES-paper prompt). Using the same judge
> is what makes your reproduction comparable to the published table.

## Step 2 — Reproduce FRAMES (quick: ~15 min · full: ~2.5 h)

```bash
# Quick check on 50 random questions (~$4 in API costs)
python eval_frames.py --n 50

# Full 824-question reproduction (~$60–70 in API costs, ~2.5 hours)
python eval_frames.py --full
```

The script prints a running score, is **resumable** (re-run the same command to
continue after any interruption), and finishes with a table comparing your run to the
published numbers. Expect small-sample noise on `--n 50` (±13pp at 95% confidence);
the full run should land within ~2pp of 81.3% / 71.6% (the underlying APIs are
mildly non-deterministic).

## Step 3 — Your own data

Format a CSV with one required column and two optional ones (see
`your_data_template.csv`):

| column | required? | meaning |
|---|---|---|
| `question` | **yes** | the query |
| `answer` | no | gold answer — if present, results are graded and scored |
| `baseline` | no | your current system's answer — if absent, the you.com `lite` answer is fetched as the baseline/floor |

```bash
python eval_custom.py --csv my_questions.csv
```

Output: `my_questions_results.csv` with, per question — the layer's answer, whether it
overrode the baseline (`source` = `relate` / `baseline`), the search queries it planned,
and (if you supplied gold answers) a graded accuracy table: baseline vs. layer.

**A meaningful test needs ~100+ questions** — below that, per-question noise dominates.
The layer targets *multi-hop* questions (answers that require chaining several lookups);
on single-hop lookups it will mostly keep your baseline, by design.

---

## What's in the box, honestly

- The runtime calls the model *you* configure. Published numbers use `claude-sonnet-5`;
  the model is configurable (`LLM_MODEL`, `LLM_BASE_URL` for any OpenAI-compatible
  endpoint) but accuracy varies materially by model — we tune per deployment.
- Costs are yours, on your keys. The scripts print an estimate before running.
- Serving the layer as a production endpoint (`relate-serve`) is licensed separately;
  benchmark reproduction with these scripts needs no license.

Questions, wheel requests, or a validation on your production workload:
**info@relatelab.dev**
