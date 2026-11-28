"""CSV storage. Every table is a plain CSV in data/, so you can read and edit it on GitHub."""
from __future__ import annotations

import csv
import os
from pathlib import Path

import yaml

from .genome import Strategy

ROOT = Path(os.environ.get("CC_ROOT", Path(__file__).resolve().parent.parent))

POST_FIELDS = [
    "id", "strategy_id", "created", "product", "price", "link", "hook", "slides", "caption",
    "judge_score", "judge_reason", "status", "youtube_id", "posted_at",
]
# status: draft (not chosen) | filtered (judge killed it) | awaiting_approval | approved | posted | rejected

METRIC_FIELDS = [
    "post_id", "platform", "collected_at", "hours_since_post", "views", "hold_2s_pct",
    "avg_watch_pct", "likes", "comments", "shares", "saves", "link_clicks", "sales",
]
# platform: youtube (filled automatically) | tiktok | instagram (type these in by hand)

PRODUCT_FIELDS = ["name", "category", "price", "url", "notes"]
STRATEGY_FIELDS = list(Strategy("x").to_row().keys())


def data_dir() -> Path:
    d = ROOT / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def output_dir() -> Path:
    d = ROOT / "output"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_config() -> dict:
    with open(ROOT / "config.yaml") as f:
        return yaml.safe_load(f)


def _read(name: str) -> list[dict[str, str]]:
    p = data_dir() / name
    if not p.exists():
        return []
    with open(p, newline="", encoding="utf-8") as f:
        return [dict(r) for r in csv.DictReader(f)]


def _write(name: str, rows: list[dict], fieldnames: list[str]) -> None:
    p = data_dir() / name
    tmp = p.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fieldnames})
    tmp.replace(p)


def load_strategies() -> list[Strategy]:
    return [Strategy.from_row(r) for r in _read("strategies.csv")]


def save_strategies(items: list[Strategy]) -> None:
    _write("strategies.csv", [s.to_row() for s in items], STRATEGY_FIELDS)


def load_posts() -> list[dict[str, str]]:
    return _read("posts.csv")


def save_posts(rows: list[dict]) -> None:
    _write("posts.csv", rows, POST_FIELDS)


def load_metrics() -> list[dict[str, str]]:
    return _read("metrics.csv")


def save_metrics(rows: list[dict]) -> None:
    _write("metrics.csv", rows, METRIC_FIELDS)


def load_products() -> list[dict[str, str]]:
    return [r for r in _read("products.csv") if (r.get("name") or "").strip()]


def append_log(line: str) -> None:
    with open(data_dir() / "log.md", "a", encoding="utf-8") as f:
        f.write(line.rstrip() + "\n")
