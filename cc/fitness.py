"""Fitness: turn raw post metrics into one score per strategy.

A score of 1.0 means "average for this account". Each signal is divided by the account's median
for that signal, missing signals are skipped, small samples are pulled toward 1.0 and old results
count less.
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

RATIO_CAP = 5.0


def _f(x) -> float | None:
    try:
        if x is None or str(x).strip() == "":
            return None
        return float(x)
    except ValueError:
        return None


def post_signals(metrics: list[dict]) -> dict[str, dict[str, float]]:
    """Raw signals per post, using the latest reading for each platform and summing platforms."""
    latest: dict[tuple[str, str], dict] = {}
    for m in metrics:
        key = (m["post_id"], m.get("platform", ""))
        if key not in latest or (_f(m.get("hours_since_post")) or 0) >= (_f(latest[key].get("hours_since_post")) or 0):
            latest[key] = m
    by_post: dict[str, list[dict]] = defaultdict(list)
    for (pid, _), m in latest.items():
        by_post[pid].append(m)

    out = {}
    for pid, rows in by_post.items():
        views = sum(_f(r.get("views")) or 0 for r in rows)
        if views <= 0:
            continue
        sig: dict[str, float] = {"reach": views}

        def pct(field):
            pairs = [(_f(r.get(field)), _f(r.get("views")) or 0) for r in rows]
            pairs = [(v, w) for v, w in pairs if v is not None and w > 0]
            if pairs:
                sig_w = sum(w for _, w in pairs)
                return sum(v * w for v, w in pairs) / sig_w
            return None

        def total(*fields):
            vals = [_f(r.get(f)) for r in rows for f in fields]
            vals = [v for v in vals if v is not None]
            return sum(vals) if vals else None

        for name, field in (("hold", "hold_2s_pct"), ("watch", "avg_watch_pct")):
            v = pct(field)
            if v is not None:
                sig[name] = v
        for name, fields_, per_k in (
            ("shares", ("shares", "saves"), True),
            ("engage", ("likes", "comments"), True),
            ("clicks", ("link_clicks",), True),
            ("sales", ("sales",), False),
        ):
            t = total(*fields_)
            if t is not None:
                sig[name] = t / views * 1000 if per_k else t
        out[pid] = sig
    return out


def post_fitness(signals: dict[str, dict[str, float]], weights: dict[str, float]) -> dict[str, float]:
    medians = {}
    for term in weights:
        vals = [s[term] for s in signals.values() if term in s]
        medians[term] = statistics.median(vals) if vals else 0.0
    out = {}
    for pid, sig in signals.items():
        num = den = 0.0
        for term, w in weights.items():
            if term not in sig or w <= 0:
                continue
            v, m = sig[term], medians[term]
            ratio = v / m if m > 0 else (1.0 + v if v > 0 else 1.0)
            num += w * min(ratio, RATIO_CAP)
            den += w
        if den > 0:
            out[pid] = num / den
    return out


@dataclass
class StrategyScore:
    strategy_id: str
    fitness: float      # shrunk, decayed mean; 1.0 = account average
    raw_mean: float
    n_posts: int        # measured posts
    n_eff: float        # decay-weighted post count


def strategy_scores(posts: list[dict], metrics: list[dict], cfg: dict, today: date) -> dict[str, StrategyScore]:
    fcfg = cfg.get("fitness", {})
    weights = fcfg.get("weights", {})
    k = float(fcfg.get("shrinkage_posts", 2))
    half_life = float(fcfg.get("half_life_days", 14))
    pf = post_fitness(post_signals(metrics), weights)

    acc: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for p in posts:
        if p["id"] not in pf:
            continue
        try:
            age = (today - date.fromisoformat((p.get("posted_at") or p["created"])[:10])).days
        except ValueError:
            age = 0
        acc[p["strategy_id"]].append((pf[p["id"]], 0.5 ** (max(age, 0) / half_life)))

    out = {}
    for sid, items in acc.items():
        n_eff = sum(w for _, w in items)
        mean = sum(f * w for f, w in items) / n_eff if n_eff else 1.0
        out[sid] = StrategyScore(sid, (n_eff * mean + k * 1.0) / (n_eff + k), mean, len(items), n_eff)
    return out
