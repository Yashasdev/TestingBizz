"""Hard limits the agents can't override."""
from __future__ import annotations

import re


def violations(text: str, cfg: dict) -> list[str]:
    """Blocklisted phrases found in text (health, earnings and safety claims)."""
    low = text.lower()
    hits = []
    for term in cfg.get("guardrails", {}).get("blocklist", []):
        if re.search(r"\b" + re.escape(term.lower()) + r"\b", low):
            hits.append(term)
    return hits


def add_disclosure(caption: str, cfg: dict) -> str:
    disclosure = cfg.get("posting", {}).get("disclosure", "").strip()
    if disclosure and disclosure not in caption:
        caption = f"{caption.strip()}\n\n{disclosure}"
    return caption


def kill_switch_on(cfg: dict) -> bool:
    return bool(cfg.get("kill_switch", False))
