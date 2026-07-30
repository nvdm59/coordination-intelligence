"""Reproduce the published FRAMES numbers with the Relate coordination layer.

    python eval_frames.py --n 50     # quick check  (~$4,  ~15 min)
    python eval_frames.py --full     # full 824     (~$65, ~2.5 h)

Requires: pip install relate_runtime-*.whl pandas datasets
Env:      SEARCH_API_KEY (you.com) · ANTHROPIC_API_KEY (reasoning model)
          OPENAI_API_KEY (grading only — the same judge you.com's harness uses)

Resumable: re-run the same command to continue. Results land in results_frames.csv.
"""
import argparse
import asyncio
import os
import re
import sys
import time

import httpx
import pandas as pd

for k in ("SEARCH_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
    if not os.environ.get(k) and not (k == "SEARCH_API_KEY" and os.environ.get("YOU_API_KEY")):
        sys.exit(f"Missing env var {k} — see README step 1.")

os.environ.setdefault("LLM_MODEL", "claude-sonnet-5")   # the published configuration
from relate_runtime import orchestrator as A  # noqa: E402

PUBLISHED = {"lite": 71.6, "relate": 81.3}
SEED = 42
_http = httpx.AsyncClient(timeout=90.0)

# ---------------------------------------------------------------- FRAMES loading
def load_frames() -> pd.DataFrame:
    """From HuggingFace (google/frames-benchmark) or a local frames.csv."""
    if os.path.exists("frames.csv"):
        df = pd.read_csv("frames.csv")
    else:
        from datasets import load_dataset
        df = load_dataset("google/frames-benchmark", split="test").to_pandas()
    cols = {c.lower(): c for c in df.columns}
    qcol = next(cols[c] for c in ("prompt", "problem", "question") if c in cols)
    acol = next(cols[c] for c in ("answer", "gold", "target") if c in cols)
    out = df[[qcol, acol]].rename(columns={qcol: "question", acol: "answer"})
    return out.dropna().astype(str)

# ---------------------------------------------------------------- baseline (lite)
async def call_lite(question: str) -> str:
    key = os.environ.get("SEARCH_API_KEY") or os.environ["YOU_API_KEY"]
    for attempt in range(4):
        try:
            r = await _http.post(
                "https://api.you.com/v1/research",
                headers={"X-API-Key": key, "Content-Type": "application/json"},
                json={"input": question, "research_effort": "lite"})
            r.raise_for_status()
            return r.json().get("output", {}).get("content", "")
        except Exception:
            if attempt == 3:
                raise
            await asyncio.sleep(4 * 2 ** attempt)

# ---------------------------------------------------------------- grading
# Verbatim FRAMES-paper grader prompt — the same judge (gpt-5.4-mini) used by
# you.com's harness, so scores are comparable to the published table.
GRADER_MODEL = os.environ.get("GRADER_MODEL", "gpt-5.4-mini")
GRADER_TEMPLATE = """===Task===
I need your help in evaluating an answer provided by an LLM against a ground truth
answer. Your task is to determine if the ground truth answer is present in the LLM's
response. Please analyze the provided data and make a decision.
===Instructions===
1. Carefully compare the "Predicted Answer" with the "Ground Truth Answer".
2. Consider the substance of the answers - look for equivalent information or correct
answers. Do not focus on exact wording unless the exact wording is crucial to the meaning.
3. Your final decision should be based on whether the meaning and the vital facts of the
"Ground Truth Answer" are present in the "Predicted Answer:"
===Input Data===
- Question: {question}
- Predicted Answer: {predicted_answer}
- Ground Truth Answer: {target}
===Output Format===
Provide your final evaluation in the following format:
"Explanation:" (How you made the decision?)
"Decision:" ("TRUE" or "FALSE")
Please proceed with the evaluation."""

_openai = None
async def grade(question: str, gold: str, predicted: str) -> bool:
    global _openai
    if _openai is None:
        from openai import AsyncOpenAI
        _openai = AsyncOpenAI()
    prompt = GRADER_TEMPLATE.format(question=question, predicted_answer=predicted, target=gold)
    msgs = [{"role": "user", "content": prompt}]
    for attempt in range(4):
        try:
            try:
                r = await _openai.chat.completions.create(
                    model=GRADER_MODEL, max_tokens=600, messages=msgs)
            except Exception as e:
                if "max_completion_tokens" not in str(e):
                    raise
                r = await _openai.chat.completions.create(
                    model=GRADER_MODEL, max_completion_tokens=600, messages=msgs)
            text = r.choices[0].message.content or ""
            m = re.search(r"Decision:\s*\"?(TRUE|FALSE)", text, re.I)
            return bool(m and m.group(1).upper() == "TRUE")
        except Exception:
            if attempt == 3:
                raise
            await asyncio.sleep(4 * 2 ** attempt)

# ---------------------------------------------------------------- the run
async def run_one(row, sem, out, lock, stats):
    async with sem:
        q, gold = row["question"], row["answer"]
        rec = {"question": q}
        try:
            lite_task = asyncio.create_task(call_lite(q))

            async def lite_answer():
                return await lite_task

            t0 = time.time()
            r = await A.answer(q, lite_answer=lite_answer())
            lite_ans = await lite_task
            if r is not None and r["confident"]:
                final, src = r["answer"], "relate"
            else:
                final, src = lite_ans, "baseline"
            lite_ok, final_ok = await asyncio.gather(grade(q, gold, lite_ans),
                                                     grade(q, gold, final))
            rec.update(lite_ok=lite_ok, final_ok=final_ok, source=src,
                       latency_s=round(time.time() - t0, 1),
                       searches=len((r or {}).get("trace", {}).get("searches", [])))
        except Exception as e:
            rec.update(lite_ok=False, final_ok=False, source=f"error:{type(e).__name__}",
                       latency_s=0, searches=0)
        async with lock:
            out.append(rec)
            n = len(out)
            if n % 10 == 0:
                pd.DataFrame(out).to_csv("results_frames.csv", index=False)
                acc = sum(x["final_ok"] for x in out) / n
                lacc = sum(x["lite_ok"] for x in out) / n
                print(f"  {n}/{stats['total']} | layer {acc:.1%} | lite {lacc:.1%}", flush=True)

async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--concurrency", type=int, default=3)
    args = ap.parse_args()

    df = load_frames()
    if not args.full:
        df = df.sample(n=min(args.n, len(df)), random_state=SEED)
    est = len(df) * 0.08
    print(f"Running {len(df)} FRAMES questions with model {A.MODEL}.")
    print(f"Estimated API cost: ~${est:.2f} (you.com + Anthropic + grading). "
          f"Resumable — rerun to continue.\n", flush=True)

    out = []
    if os.path.exists("results_frames.csv"):
        out = pd.read_csv("results_frames.csv").to_dict("records")
        df = df[~df["question"].isin({r["question"] for r in out})]
        print(f"Resuming: {len(out)} done, {len(df)} remaining.", flush=True)

    sem, lock = asyncio.Semaphore(args.concurrency), asyncio.Lock()
    stats = {"total": len(df) + len(out)}
    await asyncio.gather(*[run_one(r, sem, out, lock, stats) for _, r in df.iterrows()])

    res = pd.DataFrame(out)
    res.to_csv("results_frames.csv", index=False)
    n = len(res)
    acc, lacc = res.final_ok.mean(), res.lite_ok.mean()
    lat = res[res.latency_s > 0].latency_s
    print(f"\n=== YOUR RUN (n={n}) vs PUBLISHED (n=824) ===")
    print(f"{'':24s}{'yours':>10}{'published':>12}")
    print(f"{'you.com lite':24s}{lacc:>10.1%}{PUBLISHED['lite']:>11.1f}%")
    print(f"{'+ coordination layer':24s}{acc:>10.1%}{PUBLISHED['relate']:>11.1f}%")
    print(f"\nlift on your run: {acc - lacc:+.1%} | p50 latency {lat.median():.1f}s "
          f"| overrides {(res.source == 'relate').sum()}/{n}")
    if n < 824:
        import math
        p_ = min(max(acc, 1 / n), 1 - 1 / n)   # clamp: CI is never 0 at small n
        ci = 1.96 * math.sqrt(p_ * (1 - p_) / n) * 100
        print(f"note: at n={n} the 95% CI is ±{ci:.0f}pp — run --full for the comparable number.")

if __name__ == "__main__":
    asyncio.run(main())
