"""Run the Relate coordination layer on YOUR OWN questions from a CSV.

    python eval_custom.py --csv my_questions.csv

CSV columns:
  question   required
  answer     optional — gold answer; if present, both systems get graded
  baseline   optional — your current system's answer (the floor). If absent,
             the you.com research `lite` answer is fetched as the baseline.

Output: <name>_results.csv — per question: the layer's answer, whether it overrode
the baseline, the search queries it planned, latency; plus a graded table when gold
answers are provided.

Env: SEARCH_API_KEY (you.com) · ANTHROPIC_API_KEY · OPENAI_API_KEY (only if grading)
"""
import argparse
import asyncio
import os
import sys
import time

import pandas as pd

if not (os.environ.get("SEARCH_API_KEY") or os.environ.get("YOU_API_KEY")):
    sys.exit("Missing SEARCH_API_KEY — see README step 1.")
if not os.environ.get("ANTHROPIC_API_KEY"):
    sys.exit("Missing ANTHROPIC_API_KEY — see README step 1.")

os.environ.setdefault("LLM_MODEL", "claude-sonnet-5")
from relate_runtime import orchestrator as A  # noqa: E402
from eval_frames import call_lite, grade  # noqa: E402  (reuse: baseline + FRAMES-judge grading)


async def run_one(row, sem, out, lock, total, do_grade):
    async with sem:
        q = str(row["question"])
        rec = {"question": q}
        try:
            if isinstance(row.get("baseline"), str) and row["baseline"].strip():
                base = row["baseline"]

                async def base_answer():
                    return base
            else:
                base_task = asyncio.create_task(call_lite(q))
                base = None

                async def base_answer():
                    return await base_task

            t0 = time.time()
            r = await A.answer(q, lite_answer=base_answer())
            if base is None:
                base = await base_task
            if r is not None and r["confident"]:
                final, src = r["answer"], "relate"
            else:
                final, src = base, "baseline"
            rec.update(relate_answer=(r or {}).get("answer", ""), final_answer=final,
                       source=src, baseline_answer=base,
                       planned_searches=" | ".join((r or {}).get("trace", {}).get("searches", [])),
                       latency_s=round(time.time() - t0, 1))
            if do_grade:
                gold = str(row["answer"])
                b_ok, f_ok = await asyncio.gather(grade(q, gold, base), grade(q, gold, final))
                rec.update(baseline_correct=b_ok, final_correct=f_ok)
        except Exception as e:
            rec.update(source=f"error:{type(e).__name__}", final_answer="", latency_s=0)
        async with lock:
            out.append(rec)
            if len(out) % 10 == 0:
                print(f"  {len(out)}/{total} done", flush=True)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--concurrency", type=int, default=3)
    args = ap.parse_args()

    df = pd.read_csv(args.csv)
    if "question" not in df.columns:
        sys.exit("CSV must have a 'question' column — see your_data_template.csv")
    do_grade = "answer" in df.columns and df["answer"].notna().any()
    if do_grade and not os.environ.get("OPENAI_API_KEY"):
        sys.exit("Gold answers present but OPENAI_API_KEY missing (needed for grading).")

    print(f"Running {len(df)} questions | model {A.MODEL} | grading: {'ON' if do_grade else 'off'}")
    print(f"Estimated API cost: ~${len(df) * 0.08:.0f}\n", flush=True)
    if len(df) < 100:
        print("note: below ~100 questions, per-question noise dominates — treat results as a preview.\n")

    out, sem, lock = [], asyncio.Semaphore(args.concurrency), asyncio.Lock()
    await asyncio.gather(*[run_one(r, sem, out, lock, len(df), do_grade) for _, r in df.iterrows()])

    res = pd.DataFrame(out)
    out_path = os.path.splitext(args.csv)[0] + "_results.csv"
    res.to_csv(out_path, index=False)
    print(f"\nWrote {out_path}")
    print(f"overrides: {(res.source == 'relate').sum()}/{len(res)} "
          f"(the layer keeps your baseline unless adjudicated evidence beats it)")
    if do_grade:
        print(f"\n=== GRADED (n={len(res)}) ===")
        print(f"  your baseline : {res.baseline_correct.mean():.1%}")
        print(f"  + layer       : {res.final_correct.mean():.1%}   "
              f"({res.final_correct.mean() - res.baseline_correct.mean():+.1%})")


if __name__ == "__main__":
    asyncio.run(main())
