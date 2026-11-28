"""Judge agent: scores drafts offline so only plausible ones spend a real post slot."""
from __future__ import annotations

import json
import re

from .guardrails import violations
from .llm import LLM
from .store import data_dir

RUBRIC = """You are a strict short-form video editor for the niche "{niche}".
Score each draft from 0 to 10 for how likely it is to hold viewers past 2 seconds AND get saves,
shares or link clicks. Reward: a specific, curiosity-creating hook; concrete benefits; a clear
payoff; slides that read in under 2 seconds each. Punish: vague hooks, clickbait the video doesn't
pay off, walls of text, claims that can't be verified.

{examples}
Drafts:
{drafts}

Return JSON: a list with one object per draft, in order: {{"score": number, "reason": "under 15 words"}}."""


def _examples() -> str:
    """Past winners and flops written by `weekly`, so the judge learns from our own results."""
    p = data_dir() / "judge_examples.json"
    if not p.exists():
        return ""
    ex = json.loads(p.read_text())
    lines = ["Our past results (learn from these):"]
    for e in ex.get("winners", [])[:5]:
        lines.append(f"- WINNER: {e}")
    for e in ex.get("losers", [])[:5]:
        lines.append(f"- FLOP: {e}")
    return "\n".join(lines) + "\n"


def heuristic(draft: dict) -> tuple[float, str]:
    hook = draft["hook"]
    slides = draft["slides"].split(" | ")
    score, why = 5.0, []
    words = len(hook.split())
    if words <= 9:
        score += 1.5; why.append("short hook")
    elif words > 14:
        score -= 1.5; why.append("long hook")
    if re.search(r"\d", hook):
        score += 1; why.append("number in hook")
    if hook.strip().endswith("?") or hook.lower().startswith(("pov", "stop", "you're")):
        score += 1; why.append("pattern interrupt")
    if any(len(s.split()) > 14 for s in slides):
        score -= 1.5; why.append("wordy slide")
    return max(0.0, min(10.0, score)), ", ".join(why) or "plain"


def score(drafts: list[dict], cfg: dict, llm: LLM) -> None:
    """Fills judge_score and judge_reason on each draft in place."""
    results = None
    if llm.online and drafts:
        listing = "\n".join(f"{i+1}. hook: {d['hook']} | slides: {d['slides']}" for i, d in enumerate(drafts))
        results = llm.json(RUBRIC.format(niche=cfg.get("niche", ""), examples=_examples(), drafts=listing))
    for i, d in enumerate(drafts):
        if isinstance(results, list) and i < len(results) and isinstance(results[i], dict):
            try:
                s, why = float(results[i].get("score", 5)), str(results[i].get("reason", ""))
            except (TypeError, ValueError):
                s, why = heuristic(d)
        else:
            s, why = heuristic(d)
        bad = violations(f"{d['hook']} {d['slides']} {d['caption']}", cfg)
        if bad:
            s, why = 0.0, f"blocked: {', '.join(bad)}"
        d["judge_score"] = f"{s:.1f}"
        d["judge_reason"] = why
