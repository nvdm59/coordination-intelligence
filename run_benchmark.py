"""Run the decompose-and-recompute orchestrator over FinSearchComp T3-Global and
score both it and a direct you.com `deep` call, so you can see the lift per question.

  python run_benchmark.py                 # all 84 T3-Global
  python run_benchmark.py --limit 10      # a quick sample
  python run_benchmark.py --concurrency 1 # gentler on the you.com rate limit

Requires YOU_API_KEY and ANTHROPIC_API_KEY (see .env.example). Writes incremental
results to results/run.json so a stop never loses completed work.
"""
import os
import sys
import json
import time
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed

import orchestrator
import scoring

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "t3_global.json")
OUT = os.path.join(HERE, "results", "run.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="0 = all 84")
    ap.add_argument("--concurrency", type=int, default=2)
    args = ap.parse_args()

    questions = json.load(open(DATA, encoding="utf-8"))
    if args.limit:
        questions = questions[:args.limit]
    print(f"Running {len(questions)} T3-Global questions "
          f"(K_DECOMP={orchestrator.K_DECOMP}, override>={orchestrator.OVERRIDE_VOTES})")

    results = {}

    def work(rec):
        pid = rec["prompt_id"]
        try:
            t0 = time.perf_counter()
            safe = orchestrator.you_deep(rec["prompt"])          # direct you.com deep
            out = orchestrator.answer(rec["prompt"], safe_answer=safe)  # orchestrated
            latency = round(time.perf_counter() - t0, 1)
            youcom_score = scoring.judge(rec, safe)
            # if the orchestrator kept safe, its answer == safe -> reuse that score
            orch_score = (youcom_score if out["answer"] == safe
                          else scoring.judge(rec, out["answer"]))
            return pid, {"youcom_correct": youcom_score, "orchestrated_correct": orch_score,
                         "mode": out["mode"], "latency_s": latency}
        except Exception as e:
            return pid, {"youcom_correct": None, "orchestrated_correct": None, "error": repr(e)[:200]}

    with ThreadPoolExecutor(max_workers=args.concurrency) as ex:
        futs = [ex.submit(work, r) for r in questions]
        for i, f in enumerate(as_completed(futs), 1):
            pid, r = f.result()
            results[pid] = r
            json.dump(results, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            print(f"  [{i}/{len(questions)}] you.com={r.get('youcom_correct')} "
                  f"orch={r.get('orchestrated_correct')} [{r.get('mode')}] {pid.split('_')[-1]}")

    scored = [r for r in results.values() if r.get("orchestrated_correct") in (0.0, 1.0)]
    yc = sum(r["youcom_correct"] for r in scored if r["youcom_correct"] in (0.0, 1.0))
    orc = sum(r["orchestrated_correct"] for r in scored)
    rec = sum(1 for r in scored if r["youcom_correct"] == 0 and r["orchestrated_correct"] == 1)
    reg = sum(1 for r in scored if r["youcom_correct"] == 1 and r["orchestrated_correct"] == 0)
    n = len(scored)
    print("\n=== T3-Global result ===")
    print(f"  you.com deep:  {yc}/{n} = {yc/n*100:.1f}%")
    print(f"  orchestrated:  {orc}/{n} = {orc/n*100:.1f}%  ({(orc-yc)/n*100:+.1f}pp)")
    print(f"  recoveries: {rec}   regressions: {reg}   net: {rec-reg:+d}")
    print(f"\nsaved -> {OUT}")


if __name__ == "__main__":
    main()
