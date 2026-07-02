"""A lightweight decompose-and-recompute orchestration layer over the you.com
Finance Research API, for hard multi-hop financial questions (FinSearchComp T3).

The idea in one line: the hardest T3 misses aren't data-access failures, they're
*composition* failures — retrieve several values across periods, then combine them,
and a single call can slip on the arithmetic or a fiscal-period edge. So we separate
retrieval from computation:

    1. Decompose the question into atomic lookups (an ensemble of K plans, unioned).
    2. Fetch each lookup precisely via you.com's `deep` calls.
    3. Recompute the answer explicitly from the retrieved evidence.
    4. Arbitrate: if the recompute agrees with a direct you.com answer, ship the
       direct answer; if they disagree, a small verifier panel decides — and it
       defaults to the direct answer unless the recompute is clearly better.

Same API, same `deep` tier, no new data source. On FinSearchComp T3-Global this
lifts accuracy over a direct deep call with zero regressions.
"""
from __future__ import annotations

import os
import re
import json
from concurrent.futures import ThreadPoolExecutor

import requests
from anthropic import Anthropic

REASON_MODEL = os.environ.get("REASON_MODEL", "claude-opus-4-8")
K_DECOMP = int(os.environ.get("K_DECOMP", "5"))       # decompositions to union
OVERRIDE_VOTES = int(os.environ.get("OVERRIDE_VOTES", "2"))  # panel votes to override
CONF_MIN = float(os.environ.get("CONF_MIN", "0.7"))   # corrector-confidence floor
YOU_TIMEOUT = int(os.environ.get("YOU_TIMEOUT", "400"))

_anthropic = Anthropic()
_YOU_KEY = os.environ["YOU_API_KEY"]


# ── clients ──────────────────────────────────────────────────────────────────
def you_deep(question: str) -> str:
    """One you.com Finance Research `deep` call, with exponential-backoff retry."""
    import time
    last = None
    for attempt in range(5):
        try:
            r = requests.post(
                "https://api.you.com/v1/finance_research",
                headers={"X-API-Key": _YOU_KEY, "Content-Type": "application/json"},
                json={"input": question, "research_effort": "deep"},
                timeout=YOU_TIMEOUT,
            )
            r.raise_for_status()
            out = r.json().get("output", {})
            content = out.get("content", "")
            srcs = out.get("sources", [])
            cites = "\n".join(f"[[{i+1}]] {s.get('url')}" for i, s in enumerate(srcs))
            return f"{content}\n\nSources:\n{cites}" if cites else content
        except requests.exceptions.RequestException as e:
            last = e
            if attempt < 4:
                time.sleep(min(45, 4 * (2 ** attempt)))
    return f"(retrieval error: {last})"


def _opus(system: str, user: str, max_tokens: int = 1200) -> str:
    m = _anthropic.messages.create(model=REASON_MODEL, max_tokens=max_tokens,
                                   system=system, messages=[{"role": "user", "content": user}])
    return "".join(b.text for b in m.content if b.type == "text")


def _json(text: str, brackets: str = "{}"):
    o, c = brackets
    mt = re.search(re.escape(o) + r".*" + re.escape(c), text, re.DOTALL)
    if not mt:
        return None
    try:
        return json.loads(mt.group(0))
    except Exception:
        return None


# ── prompts ──────────────────────────────────────────────────────────────────
PLAN_SYS = (
    "Decompose the question into the MINIMAL ordered list of atomic steps, each a "
    "single precise LOOKUP (one entity, one exact date/fiscal period, one metric, "
    "with units). Be exact about dates and fiscal periods. Output ONLY a JSON list: "
    '[{"step":1,"q":"...","kind":"lookup"}, ...]')

MERGE_SYS = (
    "You are given several independent decompositions of the SAME question into atomic "
    "lookups. Produce the UNION: include every distinct sub-question any decomposition "
    "proposes, but merge duplicates (the same underlying fact asked differently) into "
    "one canonical, maximally precise lookup — entity, exact date/period, metric, unit. "
    'Output ONLY a JSON list: [{"step":1,"q":"...","kind":"lookup"}, ...]')

SOLVE_SYS = (
    "Using ONLY the evidence ledger, work through the arithmetic explicitly, per period "
    "if several are asked; show each input number and respect rounding/units. Then "
    "self-assess: did the ledger contain every primitive you needed, and are you "
    "confident? Output ONLY JSON: {\"value\":\"<final answer with units>\","
    "\"sufficient_evidence\":true|false,\"confidence\":0.0-1.0}.")

VERIFY_ARITH_SYS = (
    "You are a STRICT verifier choosing between two answers to the SAME question. "
    "ANSWER_A is from a single research call: well-sourced but it FREQUENTLY makes "
    "composition/period/rounding mistakes on multi-part questions — do NOT trust it "
    "just because it is long or cited. ANSWER_B is computed step-by-step from the "
    "itemized EVIDENCE LEDGER. Recompute each part yourself from the ledger and pick "
    "the answer that matches on ALL parts. If the ledger lacks what you need, prefer A. "
    'Output ONLY JSON: {"choice":"A" or "B"}.')

VERIFY_SKEPTIC_SYS = (
    "You are a conservative arbiter. DEFAULT to ANSWER_A (the direct answer). Choose "
    "ANSWER_B only if it is provably correct by recomputation from the EVIDENCE LEDGER "
    "AND A is demonstrably wrong. When in doubt, choose A. "
    'Output ONLY JSON: {"choice":"A" or "B"}.')

AGREE_SYS = (
    "Do these two answers to the same financial question report the SAME final value(s), "
    "allowing rounding/unit-format differences and the stated tolerance? "
    'Output ONLY JSON: {"agree":true or false}.')

# Open-universe screening questions ("top-N / rank / count among ALL S&P 500 / NASDAQ")
# can't be answered by atomic lookups — abstain rather than emit a wrong override.
_UNIVERSE = re.compile(
    r"\b(all|every|any)\b.{0,40}\b(nasdaq|nyse|s&p|stocks?|companies|listed|equities)\b|"
    r"\bamong all\b|\bacross all\b|\bwhich\b.{0,20}\b(stock|company|companies|equit)", re.I)


# ── pipeline ─────────────────────────────────────────────────────────────────
def _looks_undecomposable(question: str) -> bool:
    named_set = len(re.findall(r"\b[A-Z]{2,5}\b", question)) >= 3
    return bool(_UNIVERSE.search(question)) and not named_set


def _decompose_union(question: str) -> list[dict]:
    def one(_i):
        plan = _json(_opus(PLAN_SYS, question), "[]") or []
        return [s for s in plan if s.get("kind") == "lookup" and s.get("q")]
    with ThreadPoolExecutor(max_workers=min(K_DECOMP, 5)) as ex:
        plans = list(ex.map(one, range(K_DECOMP)))
    listing = "\n\n".join("DECOMPOSITION %d:\n" % (i + 1) + "\n".join("  - " + s["q"] for s in p)
                          for i, p in enumerate(plans))
    union = _json(_opus(MERGE_SYS, f"QUESTION:\n{question}\n\n{listing}", 1400), "[]") or []
    return [s for s in union if s.get("q")]


def _retrieve_and_solve(question: str, lookups: list[dict]) -> tuple[str | None, str, dict]:
    def fetch(s):
        res = you_deep(s["q"].strip())
        bad = (not res) or ("retrieval error" in res) or (len(res.strip()) < 8)
        return f"[{s.get('step')}] {s['q']}\n  {res[:8000]}", bad
    with ThreadPoolExecutor(max_workers=min(8, len(lookups))) as ex:
        parts = list(ex.map(fetch, lookups))
    ledger = "\n".join(p for p, _ in parts)
    n_bad = sum(1 for _, b in parts if b)
    j = _json(_opus(SOLVE_SYS, f"QUESTION:\n{question}\n\nLEDGER:\n{ledger}", 1500)) or {}
    conf = {"sufficient": bool(j.get("sufficient_evidence", False)),
            "confidence": float(j.get("confidence", 0.0) or 0.0), "n_bad_hops": n_bad}
    return f"FINAL ANSWER: {j.get('value','')}", ledger, conf


def _agree(question, a, b) -> bool:
    j = _json(_opus(AGREE_SYS, f"QUESTION:\n{question}\n\nA:\n{a[:1200]}\n\nB:\n{b[:1200]}", 150)) or {}
    return bool(j.get("agree", False))


def _panel(question, safe, structured, ledger) -> int:
    def vote(sysp):
        j = _json(_opus(sysp, f"QUESTION:\n{question}\n\nANSWER_A:\n{safe[:1800]}\n\n"
                              f"ANSWER_B:\n{structured[:1800]}\n\nEVIDENCE LEDGER:\n{ledger[:4500]}", 300)) or {}
        return j.get("choice", "A").upper()
    with ThreadPoolExecutor(max_workers=2) as ex:
        votes = list(ex.map(vote, [VERIFY_ARITH_SYS, VERIFY_SKEPTIC_SYS]))
    return sum(1 for v in votes if v == "B")


def answer(question: str, safe_answer: str | None = None) -> dict:
    """Orchestrate one question. `safe_answer` may be a pre-fetched direct you.com
    answer (to avoid re-calling); otherwise it is fetched. Returns dict with the
    final `answer` and the decision `mode`."""
    if _looks_undecomposable(question):
        safe = safe_answer if safe_answer is not None else you_deep(question)
        return {"answer": safe, "mode": "abstain:undecomposable"}

    def run_structured():
        return _retrieve_and_solve(question, _decompose_union(question))

    with ThreadPoolExecutor(max_workers=2) as ex:
        f_safe = ex.submit(lambda: safe_answer if safe_answer is not None else you_deep(question))
        f_struct = ex.submit(run_structured)
        safe = f_safe.result()
        s_ans, ledger, conf = f_struct.result()

    # keep-safe when the recompute is not confident / a primitive hop failed
    if not (conf["sufficient"] and conf["n_bad_hops"] == 0 and conf["confidence"] >= CONF_MIN):
        return {"answer": safe, "mode": "abstain:low_confidence"}
    if _agree(question, safe, s_ans):
        return {"answer": safe, "mode": "agree->safe"}
    b_votes = _panel(question, safe, s_ans, ledger)
    override = b_votes >= OVERRIDE_VOTES
    return {"answer": s_ans if override else safe,
            "mode": f"panel:{'B' if override else 'A'}({b_votes}/2)"}
