"""Command line: python -m cc <seed|daily|approve|collect|weekly|status>."""
from __future__ import annotations

import argparse
import random
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from . import bandit, evolve, generator, judge, render, store, youtube
from .fitness import strategy_scores
from .genome import random_strategy
from .guardrails import kill_switch_on
from .llm import LLM, BudgetExceeded


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _video_path(post_id: str) -> Path:
    return store.output_dir() / "videos" / f"{post_id}.mp4"


def _render_post(post: dict, strategies: dict) -> Path:
    s = strategies.get(post["strategy_id"])
    out = _video_path(post["id"])
    if not out.exists():
        render.render(post["slides"].split(" | "), s.tone if s else "deadpan",
                      float(s.length_s) if s else 15.0, out)
    return out


def cmd_seed(args, cfg) -> None:
    existing = store.load_strategies()
    if existing and not args.force:
        sys.exit("strategies.csv already has strategies; use --force to replace them")
    rng = random.Random(args.seed)
    t = _today().isoformat()
    strategies = [random_strategy(rng, t) for _ in range(int(cfg["population"]["seed_size"]))]
    evolve._assign_tracking(strategies, [], cfg)
    store.save_strategies(strategies)
    store.append_log(f"- {t}: seeded {len(strategies)} strategies")
    print(f"Seeded {len(strategies)} strategies into data/strategies.csv")


def cmd_collect(args, cfg) -> None:
    if not youtube.configured():
        print("[collect] YouTube secrets not set; skipping automatic stats")
        return
    posts = store.load_posts()
    live = {p["youtube_id"]: p for p in posts if p.get("youtube_id")}
    if not live:
        print("[collect] no uploaded posts yet")
        return
    stats = youtube.stats(list(live))
    now = datetime.now(timezone.utc)
    metrics = store.load_metrics()
    for vid, st in stats.items():
        p = live[vid]
        try:
            posted = datetime.fromisoformat(p["posted_at"])
            hours = int((now - posted).total_seconds() // 3600)
        except (ValueError, KeyError):
            hours = ""
        metrics.append({"post_id": p["id"], "platform": "youtube", "collected_at": now.isoformat(timespec="minutes"),
                        "hours_since_post": hours, **st})
    store.save_metrics(metrics)
    print(f"[collect] stats for {len(stats)} YouTube videos")


def _upload_approved(posts: list[dict], strategies: dict, cfg: dict) -> int:
    if not youtube.configured():
        print("[upload] YouTube secrets not set; approved posts are ready for you to post by hand")
        return 0
    cap = int(cfg["guardrails"]["max_posts_per_platform_per_day"])
    today = _today().isoformat()
    done_today = sum(1 for p in posts if p.get("posted_at", "").startswith(today) and p.get("youtube_id"))
    n = 0
    for p in posts:
        if p["status"] != "approved" or p.get("youtube_id"):
            continue
        if (_today() - date.fromisoformat(p["created"][:10])).days > 3:
            continue  # stale drafts are never uploaded late
        if done_today >= cap:
            print(f"[upload] daily cap of {cap} reached; the rest wait for tomorrow")
            break
        path = _render_post(p, strategies)
        desc = p["caption"] + (f"\n\n{p['link']}" if p.get("link") else "")
        p["youtube_id"] = youtube.upload(str(path), p["hook"], desc, cfg["posting"].get("youtube_privacy", "public"))
        p["status"] = "posted"
        p["posted_at"] = datetime.now(timezone.utc).isoformat(timespec="minutes")
        done_today += 1
        n += 1
        print(f"[upload] {p['id']} -> https://youtube.com/shorts/{p['youtube_id']}")
    return n


def _write_today(chosen: list[dict], strategies: dict) -> None:
    lines = [f"# Posts for {_today().isoformat()}", "",
             "Approve with the **Approve posts** workflow (Actions tab), or reject by id.",
             "Videos are in this run's `videos` artifact. Post the same file on TikTok and Instagram",
             "(add a trending sound there), then type their numbers into `data/metrics.csv`.", ""]
    for p in chosen:
        s = strategies.get(p["strategy_id"])
        lines += [f"## `{p['id']}`  (judge {p['judge_score']}: {p['judge_reason']})",
                  f"Strategy `{p['strategy_id']}`: {s.describe() if s else ''}", "",
                  "Slides:", *[f"1. {x}" for x in p["slides"].split(" | ")], "",
                  "Caption:", "```", p["caption"], "```", f"Link: {p.get('link') or '(add products to data/products.csv)'}", ""]
    (store.data_dir() / "today.md").write_text("\n".join(lines))


def cmd_daily(args, cfg) -> None:
    if kill_switch_on(cfg):
        print("Kill switch is on; doing nothing.")
        return
    evolve.load_extra_genes()
    cmd_collect(args, cfg)
    rng = random.Random(args.seed)
    today = _today()
    llm = LLM(cfg)
    strategies = store.load_strategies()
    by_id = {s.id: s for s in strategies}
    alive = [s.id for s in strategies if s.status == "alive"]
    if not alive:
        sys.exit("No living strategies. Run `python -m cc seed` first.")
    posts = store.load_posts()
    metrics = store.load_metrics()
    scores = strategy_scores(posts, metrics, cfg, today)

    slots = int(cfg["daily"]["posts_per_day"])
    picked = bandit.allocate(alive, scores, slots, rng, float(cfg["fitness"]["shrinkage_posts"]))
    products = store.load_products()
    shadow = bool(cfg["judge"]["shadow_mode"])
    chosen = []
    for sid in picked:
        try:
            drafts = generator.generate(by_id[sid], products, cfg, llm, rng, today.isoformat())
            judge.score(drafts, cfg, llm)
        except BudgetExceeded as e:
            print(f"[daily] {e}; stopping generation early")
            break
        ok = [d for d in drafts if float(d["judge_score"]) > 0]
        if not ok:
            continue
        if shadow:
            pick = rng.choice(ok)  # unbiased while we test whether the judge works
        else:
            ok.sort(key=lambda d: float(d["judge_score"]), reverse=True)
            keep = max(1, round(len(ok) * float(cfg["judge"]["keep_fraction"])))
            pick = ok[0]
            for d in ok[keep:]:
                d["status"] = "filtered"
        pick["status"] = "awaiting_approval" if cfg["posting"]["require_approval"] else "approved"
        chosen.append(pick)
        posts.extend(drafts)

    for p in chosen:
        _render_post(p, by_id)
    if not cfg["posting"]["require_approval"]:
        _upload_approved(posts, by_id, cfg)
    store.save_posts(posts)
    _write_today(chosen, by_id)
    store.append_log(f"- {today}: {len(chosen)} posts drafted ({llm.calls} model calls, provider {llm.provider})")
    print(f"[daily] {len(chosen)} posts ready; see data/today.md and output/videos/")


def cmd_approve(args, cfg) -> None:
    if kill_switch_on(cfg):
        print("Kill switch is on; nothing will be approved or posted.")
        return
    posts = store.load_posts()
    by_id = {s.id: s for s in store.load_strategies()}
    waiting = [p for p in posts if p["status"] == "awaiting_approval"]
    ids = {x.strip() for x in (args.ids or "").split(",") if x.strip()}
    reject = {x.strip() for x in (args.reject or "").split(",") if x.strip()}
    for p in waiting:
        if p["id"] in reject:
            p["status"] = "rejected"
        elif "all" in ids or p["id"] in ids:
            p["status"] = "approved"
    n = _upload_approved(posts, by_id, cfg)
    store.save_posts(posts)
    print(f"[approve] uploaded {n}; {sum(p['status'] == 'approved' for p in posts)} approved and waiting")


def cmd_weekly(args, cfg) -> None:
    evolve.load_extra_genes()
    rng = random.Random(args.seed)
    llm = LLM(cfg)
    strategies, report = evolve.run_weekly(store.load_strategies(), store.load_posts(), store.load_metrics(),
                                           cfg, llm, rng, _today())
    store.save_strategies(strategies)
    with open(store.data_dir() / "learnings.md", "a", encoding="utf-8") as f:
        f.write(report + "\n\n")
    store.append_log(f"- {_today()}: weekly selection ran")
    print(report)


def cmd_status(args, cfg) -> None:
    strategies = store.load_strategies()
    scores = strategy_scores(store.load_posts(), store.load_metrics(), cfg, _today())
    alive = sorted((s for s in strategies if s.status == "alive"),
                   key=lambda s: scores[s.id].fitness if s.id in scores else 1.0, reverse=True)
    print(f"{len(alive)} living, {sum(s.status == 'dead' for s in strategies)} dead")
    for s in alive:
        sc = scores.get(s.id)
        f = f"F={sc.fitness:.2f} n={sc.n_posts}" if sc else "F=?    n=0"
        print(f"  {s.id} gen{s.generation} {f}  {s.describe()}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="cc", description="Evolutionary content command center")
    ap.add_argument("--seed", type=int, default=None, help="random seed (for repeatable runs)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("seed"); p.add_argument("--force", action="store_true")
    sub.add_parser("daily"); sub.add_parser("collect"); sub.add_parser("weekly"); sub.add_parser("status")
    p = sub.add_parser("approve"); p.add_argument("--ids", default=""); p.add_argument("--reject", default="")
    args = ap.parse_args(argv)
    cfg = store.load_config()
    {"seed": cmd_seed, "daily": cmd_daily, "collect": cmd_collect, "weekly": cmd_weekly,
     "status": cmd_status, "approve": cmd_approve}[args.cmd](args, cfg)
