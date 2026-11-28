"""Weekly selection: cull losers, breed winners, add immigrants, and write down what was learned."""
from __future__ import annotations

import json
import math
import random
import statistics
from collections import defaultdict
from datetime import date

from . import genome
from .fitness import post_fitness, post_signals, strategy_scores
from .genome import GENE_NAMES, Strategy, crossover, mutate, random_strategy
from .llm import LLM
from .store import data_dir

EXTRA_GENES = "gene_pool_extra.json"


def load_extra_genes() -> None:
    """Gene values the trend scout invented in earlier weeks join the gene pool."""
    p = data_dir() / EXTRA_GENES
    if p.exists():
        for g, vals in json.loads(p.read_text()).items():
            for v in vals:
                if g in genome.GENES and v not in genome.GENES[g]:
                    genome.GENES[g].append(v)


def scout_new_genes(llm: LLM, cfg: dict) -> dict[str, list[str]]:
    """Ask the model for fresh angles and hook styles; they enter the pool for immigrants and mutation."""
    raw = llm.json(
        f'Niche: "{cfg.get("niche", "")}". Current angles: {genome.GENES["angle"]}. '
        f'Current hook styles: {genome.GENES["hook_style"]}. Suggest 2 new short-form video angles and '
        '2 new hook styles that are working on TikTok and Shorts right now and are not in the lists. '
        'Each under 8 words, no health or earnings claims. Return JSON {"angle": [..], "hook_style": [..]}.'
    )
    if not isinstance(raw, dict):
        return {}
    added: dict[str, list[str]] = {}
    for g in ("angle", "hook_style"):
        for v in raw.get(g, [])[:2]:
            v = str(v).strip()
            if v and v not in genome.GENES[g] and len(v) < 60:
                genome.GENES[g].append(v)
                added.setdefault(g, []).append(v)
    if added:
        p = data_dir() / EXTRA_GENES
        cur = json.loads(p.read_text()) if p.exists() else {}
        for g, vals in added.items():
            cur.setdefault(g, []).extend(vals)
        p.write_text(json.dumps(cur, indent=2))
    return added


def _assign_tracking(new: list[Strategy], all_strats: list[Strategy], cfg: dict) -> None:
    pool = list(cfg.get("posting", {}).get("amazon_tracking_ids") or [])
    in_use = {s.tracking_id for s in all_strats if s.status == "alive" and s.tracking_id}
    free = [t for t in pool if t not in in_use]
    for s in new:
        if free:
            s.tracking_id = free.pop(0)


def run_weekly(strategies: list[Strategy], posts: list[dict], metrics: list[dict], cfg: dict,
               llm: LLM, rng: random.Random, today: date) -> tuple[list[Strategy], str]:
    pc = cfg["population"]
    t = today.isoformat()
    scores = strategy_scores(posts, metrics, cfg, today)
    alive = [s for s in strategies if s.status == "alive"]
    eligible = [s for s in alive if s.id in scores and scores[s.id].n_posts >= int(pc["min_posts_to_judge"])]
    eligible.sort(key=lambda s: scores[s.id].fitness)
    report = [f"## Generation report {t}", ""]

    champion = eligible[-1] if eligible else None
    n_cull = math.floor(len(eligible) * float(pc["cull_fraction"]))
    killed = [s for s in eligible[:n_cull] if s is not champion]
    for s in killed:
        s.status, s.died = "dead", t

    n_breed = max(1, math.ceil(len(eligible) * float(pc["breed_fraction"]))) if eligible else 0
    breeders = list(reversed(eligible[-n_breed:])) if n_breed else []
    children: list[Strategy] = []
    for b in breeders:
        for _ in range(int(pc["children_per_parent"])):
            others = [o for o in breeders if o is not b]
            if others and rng.random() < float(pc["crossover_rate"]):
                children.append(crossover(b, rng.choice(others), rng, t))
            else:
                children.append(mutate(b, rng, t))

    added_genes = scout_new_genes(llm, cfg) if llm.online else {}
    target = int(pc["target_size"])
    n_imm = max(1, math.ceil(target * float(pc["immigrant_fraction"])))
    immigrants = [random_strategy(rng, t, origin="immigrant") for _ in range(n_imm)]

    living = len(alive) - len(killed)
    room = max(0, target - living)
    imm_kept = immigrants[: max(1, min(len(immigrants), room))] if room else []
    child_kept = children[: max(0, room - len(imm_kept))]
    new = child_kept + imm_kept
    _assign_tracking(new, strategies, cfg)
    strategies.extend(new)

    fmt = lambda s: f"`{s.id}` F={scores[s.id].fitness:.2f} ({scores[s.id].n_posts} posts): {s.describe()}"
    report.append(f"Living before: {len(alive)}. Judged: {len(eligible)}. Killed: {len(killed)}. "
                  f"Born: {len(child_kept)} children + {len(imm_kept)} immigrants. Living now: {living + len(new)}.")
    if champion:
        report += ["", f"**Champion:** {fmt(champion)}"]
    if breeders:
        report += ["", "**Reproduced:**"] + [f"- {fmt(b)}" for b in breeders]
    if killed:
        report += ["", "**Died:**"] + [f"- {fmt(s)}" for s in killed]
    if child_kept:
        report += ["", "**Children:**"] + [f"- `{c.id}` from `{c.parent_id}`: {c.mutation_note}" for c in child_kept]
    if added_genes:
        report += ["", f"**Scout added new genes:** {added_genes}"]
    report += ["", gene_effects(strategies, scores), "", judge_calibration(posts, metrics, cfg)]
    write_judge_examples(posts, metrics, cfg)
    return strategies, "\n".join(report)


def gene_effects(strategies: list[Strategy], scores) -> str:
    """Average fitness of every gene value, so you can see which choices actually matter."""
    by: dict[tuple[str, str], list[float]] = defaultdict(list)
    for s in strategies:
        if s.id in scores:
            for g in GENE_NAMES:
                by[(g, getattr(s, g))].append(scores[s.id].fitness)
    if not by:
        return "**What matters:** not enough measured posts yet."
    lines = ["**What matters (avg fitness by gene value, 1.00 = account average):**", "",
             "| Gene | Value | Avg F | Strategies |", "| --- | --- | --- | --- |"]
    for (g, v), fs in sorted(by.items(), key=lambda kv: (kv[0][0], -statistics.mean(kv[1]))):
        lines.append(f"| {g} | {v} | {statistics.mean(fs):.2f} | {len(fs)} |")
    return "\n".join(lines)


def judge_calibration(posts: list[dict], metrics: list[dict], cfg: dict) -> str:
    """Does the judge's top third beat its bottom third live? If not, don't trust it to filter."""
    pf = post_fitness(post_signals(metrics), cfg["fitness"]["weights"])
    pairs = sorted((float(p["judge_score"]), pf[p["id"]]) for p in posts if p["id"] in pf and p.get("judge_score"))
    if len(pairs) < 9:
        return f"**Judge check:** only {len(pairs)} measured posts, need 9."
    third = len(pairs) // 3
    lo = statistics.mean(f for _, f in pairs[:third])
    hi = statistics.mean(f for _, f in pairs[-third:])
    verdict = "the judge is predicting live results" if hi > lo * 1.1 else \
        "the judge is NOT predicting live results; keep shadow_mode on"
    return f"**Judge check:** top-third live F {hi:.2f} vs bottom-third {lo:.2f}, so {verdict}."


def write_judge_examples(posts: list[dict], metrics: list[dict], cfg: dict) -> None:
    pf = post_fitness(post_signals(metrics), cfg["fitness"]["weights"])
    ranked = sorted((pf[p["id"]], p["hook"]) for p in posts if p["id"] in pf)
    if len(ranked) < 4:
        return
    k = max(1, len(ranked) // 5)
    ex = {"winners": [h for _, h in reversed(ranked[-k:])], "losers": [h for _, h in ranked[:k]]}
    (data_dir() / "judge_examples.json").write_text(json.dumps(ex, indent=2))
