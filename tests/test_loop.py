import random
import shutil
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def sandbox(tmp_path, monkeypatch):
    """A throwaway copy of the project so tests never touch real data."""
    shutil.copy(ROOT / "config.yaml", tmp_path / "config.yaml")
    (tmp_path / "data").mkdir()
    monkeypatch.setenv("CC_ROOT", str(tmp_path))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    import cc.store as store
    monkeypatch.setattr(store, "ROOT", tmp_path)
    return tmp_path


def test_mutation_changes_one_or_two_genes():
    from cc.genome import GENE_NAMES, mutate, random_strategy

    rng = random.Random(0)
    parent = random_strategy(rng, "2026-01-01")
    for _ in range(50):
        child = mutate(parent, rng, "2026-01-02")
        diff = [g for g in GENE_NAMES if getattr(child, g) != getattr(parent, g)]
        assert 1 <= len(diff) <= 2
        assert child.parent_id == parent.id and child.generation == parent.generation + 1


def test_fitness_rewards_better_posts_and_shrinks_small_samples():
    from cc.fitness import strategy_scores

    cfg = {"fitness": {"weights": {"watch": 1.0, "shares": 1.0}, "shrinkage_posts": 2, "half_life_days": 14}}
    posts = [{"id": f"p{i}", "strategy_id": "good" if i < 3 else "bad", "created": "2026-01-01"} for i in range(8)]
    posts.append({"id": "lucky", "strategy_id": "oneshot", "created": "2026-01-01"})
    metrics = []
    for p in posts:
        good = p["strategy_id"] == "good"
        metrics.append({"post_id": p["id"], "platform": "youtube", "hours_since_post": "48", "views": "1000",
                        "avg_watch_pct": "60" if good else "30", "shares": "20" if good else "5", "saves": "0"})
    metrics[-1].update(avg_watch_pct="90", shares="40")  # one lucky post
    sc = strategy_scores(posts, metrics, cfg, date(2026, 1, 3))
    assert sc["good"].fitness > 1.0 and sc["good"].fitness > sc["bad"].fitness
    assert sc["oneshot"].raw_mean > sc["oneshot"].fitness  # pulled toward average


def test_bandit_prefers_proven_winner():
    from cc.bandit import allocate
    from cc.fitness import StrategyScore

    scores = {"win": StrategyScore("win", 2.0, 2.0, 10, 10), "lose": StrategyScore("lose", 0.4, 0.4, 10, 10)}
    rng = random.Random(1)
    picks = [allocate(["win", "lose"], scores, 1, rng)[0] for _ in range(200)]
    assert picks.count("win") > 190


def test_guardrails_block_claims():
    from cc.guardrails import violations

    cfg = {"guardrails": {"blocklist": ["cure", "get rich"]}}
    assert violations("This will CURE your back", cfg) == ["cure"]
    assert violations("secure mount", cfg) == []


def test_affiliate_tag_added():
    from cc.generator import affiliate_link

    assert affiliate_link("https://www.amazon.com/dp/B01?th=1", "me-20") == "https://www.amazon.com/dp/B01?th=1&tag=me-20"


def test_full_loop_offline(sandbox, monkeypatch):
    """seed -> daily -> approve -> fake metrics -> weekly, with no keys and no network."""
    import cc.render as render
    from cc import cli, store

    monkeypatch.setattr(render, "render", lambda slides, tone, seconds, out: out.parent.mkdir(parents=True, exist_ok=True) or out.write_bytes(b"x") or out)
    cli.main(["--seed", "3", "seed"])
    assert len(store.load_strategies()) == 10

    rng = random.Random(5)
    for day in range(6):
        cli.main(["--seed", str(day), "daily"])
        cli.main(["approve", "--ids", "all"])
        posts = store.load_posts()
        metrics = store.load_metrics()
        seen = {m["post_id"] for m in metrics}
        for p in posts:
            if p["status"] == "approved" and p["id"] not in seen:
                metrics.append({"post_id": p["id"], "platform": "tiktok", "hours_since_post": "48",
                                "views": str(rng.randint(200, 5000)), "avg_watch_pct": str(rng.randint(20, 80)),
                                "shares": str(rng.randint(0, 50)), "link_clicks": str(rng.randint(0, 20))})
        store.save_metrics(metrics)

    posts = store.load_posts()
    assert sum(p["status"] == "approved" for p in posts) == 18
    assert all("#ad" in p["caption"] for p in posts)

    cli.main(["--seed", "9", "weekly"])
    strategies = store.load_strategies()
    assert any(s.status == "dead" for s in strategies)
    assert any(s.origin in ("child", "cross") for s in strategies)
    assert any(s.origin == "immigrant" for s in strategies)
    assert sum(s.status == "alive" for s in strategies) <= 20
    assert "Generation report" in (sandbox / "data" / "learnings.md").read_text()


def test_kill_switch_stops_daily(sandbox, capsys):
    import yaml

    from cc import cli, store

    cfg = yaml.safe_load((sandbox / "config.yaml").read_text())
    cfg["kill_switch"] = True
    (sandbox / "config.yaml").write_text(yaml.safe_dump(cfg))
    cli.main(["daily"])
    assert "Kill switch is on" in capsys.readouterr().out
    assert store.load_posts() == []
