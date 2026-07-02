"""Scoring for FinSearchComp, using each question's own judge rubric.

Each dataset record ships a `judge_system_prompt` + `judge_prompt_template` — the
trustworthy, question-specific rubric (with numeric tolerances). We fill the template
with the model's answer, call a strong judge, and parse the 0/1 score robustly
(the upstream harness's parser is brittle; this one handles scalar or nested,
fenced or not).
"""
import os
import re
from anthropic import Anthropic

JUDGE_MODEL = os.environ.get("JUDGE_MODEL", "claude-sonnet-4-6")
_anthropic = Anthropic()

_ANSWER_RE = re.compile(r'answer_score"\s*:\s*\[*\s*(-?\d+(?:\.\d+)?)')
_SCORE_RE = re.compile(r'(?<!answer_)score"\s*:\s*"?\[*\s*(-?\d+(?:\.\d+)?)')


def parse_score(judge_text: str):
    if not isinstance(judge_text, str):
        return None
    m = _ANSWER_RE.search(judge_text) or _SCORE_RE.search(judge_text)
    return float(m.group(1)) if m else None


def judge(record: dict, response: str, model: str | None = None) -> float | None:
    """Return 1.0 / 0.0 for (record, model answer), or None if unparseable."""
    user = record["judge_prompt_template"].format(
        prompt=record.get("prompt", ""),
        response_reference=record.get("response_reference", ""),
        ground_truth="",
        response=response or "",
    )
    msg = _anthropic.messages.create(
        model=model or JUDGE_MODEL, max_tokens=600,
        system=record["judge_system_prompt"],
        messages=[{"role": "user", "content": user}])
    text = "".join(b.text for b in msg.content if b.type == "text")
    return parse_score(text)
