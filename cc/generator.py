"""Generator agent: turns a strategy's genes into concrete post drafts."""
from __future__ import annotations

import random
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from .genome import Strategy, new_id
from .guardrails import add_disclosure
from .llm import LLM

SLIDES_FOR_LENGTH = {"7": 3, "15": 5, "30": 7}

HOOK_TEMPLATES = {
    "stop doing X": "Stop overpaying for {cat}",
    "POV text": "POV: you finally fixed your {cat} for under $25",
    "question": "Why does nobody talk about this {cat} find?",
    "number list": "3 {cat} finds under $25 I use every day",
    "bold claim": "The best $25 I spent on my {cat} this year",
    "you're using it wrong": "You're doing {cat} wrong",
    "under $X challenge": "Upgrading my {cat} with only $25",
}


def pick_product(strategy: Strategy, products: list[dict], rng: random.Random) -> dict:
    matches = [p for p in products if p.get("category", "").strip().lower() == strategy.category.lower()]
    if matches:
        return rng.choice(matches)
    return {"name": f"{strategy.category} find", "price": "", "url": "", "notes": "generic (no product in products.csv)"}


def affiliate_link(url: str, tag: str) -> str:
    """Put the strategy's tracking tag on an Amazon link so sales are credited to it."""
    if not url or not tag:
        return url
    parts = urlparse(url)
    q = dict(parse_qsl(parts.query))
    q["tag"] = tag
    return urlunparse(parts._replace(query=urlencode(q)))


def _offline_drafts(s: Strategy, product: dict, n: int, rng: random.Random) -> list[dict]:
    cat = s.category
    n_slides = SLIDES_FOR_LENGTH.get(s.length_s, 5)
    base_hook = HOOK_TEMPLATES.get(s.hook_style, "This {cat} find is worth it").format(cat=cat)
    twists = ["", " (under $25)", " - honestly", "!", " - part 1"]
    drafts = []
    for i in range(n):
        name = product["name"]
        body = [
            f"My {cat} was missing one thing",
            f"Found this: {name}" + (f" (${product['price']})" if product.get("price") else ""),
            "It does one job and does it well",
            "Cheap enough to just try it",
            "Would I buy it again? Yes",
            "Full list in my bio",
        ]
        slides = [base_hook + twists[i % len(twists)]] + body[: n_slides - 2] + [s.cta]
        drafts.append({
            "hook": slides[0],
            "slides": slides,
            "caption": f"{name} - {s.angle}. {s.cta}. #amazonfinds #under25",
        })
    rng.shuffle(drafts)
    return drafts


PROMPT = """You write short-form vertical video scripts (TikTok, YouTube Shorts, Reels) for a faceless
account in the niche "{niche}". The video is a slideshow of text on screen, no voice.

Strategy genes:
- angle: {angle}
- hook style: {hook_style}
- format: {format}
- length: {length_s} seconds, so exactly {n_slides} slides
- tone: {tone}
- call to action (last slide): {cta}

Product: {product} {price}. Notes: {notes}

Write {n} clearly different variants. Each slide is at most 12 words. Slide 1 is the hook.
Rules: no health, safety, medical or earnings claims; no claims you can't know about the product
(materials, ratings, sales numbers) unless they are in the notes; no real people's names.
Return JSON: a list of {n} objects with keys "hook" (string), "slides" (list of {n_slides} strings),
"caption" (string, under 150 characters, 2 to 4 hashtags)."""


def generate(s: Strategy, products: list[dict], cfg: dict, llm: LLM, rng: random.Random, today: str) -> list[dict]:
    n = int(cfg["daily"]["variants_per_strategy"])
    product = pick_product(s, products, rng)
    n_slides = SLIDES_FOR_LENGTH.get(s.length_s, 5)
    raw = llm.json(PROMPT.format(
        niche=cfg.get("niche", ""), n=n, n_slides=n_slides, product=product["name"],
        price=f"(${product['price']})" if product.get("price") else "",
        notes=product.get("notes", ""), **s.genes(),
    ))
    drafts = []
    if isinstance(raw, list):
        for d in raw[:n]:
            if isinstance(d, dict) and d.get("slides"):
                slides = [str(x) for x in d["slides"]][:n_slides]
                drafts.append({"hook": str(d.get("hook") or slides[0]), "slides": slides,
                               "caption": str(d.get("caption", ""))})
    if not drafts:
        drafts = _offline_drafts(s, product, n, rng)

    tag = s.tracking_id or cfg.get("posting", {}).get("amazon_default_tag", "")
    link = affiliate_link(product.get("url", ""), tag)
    rows = []
    for d in drafts:
        rows.append({
            "id": new_id("p"), "strategy_id": s.id, "created": today,
            "product": product["name"], "price": product.get("price", ""), "link": link,
            "hook": d["hook"], "slides": " | ".join(d["slides"]),
            "caption": add_disclosure(d["caption"], cfg), "status": "draft",
        })
    return rows
