"""Model access with a hard call budget. Gemini's free tier by default; 'offline' needs no key."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

PAID_PROVIDERS: set[str] = set()  # add a provider here if you ever wire in a paid one


class BudgetExceeded(RuntimeError):
    pass


class LLM:
    def __init__(self, cfg: dict):
        llm_cfg = cfg.get("llm", {})
        self.provider = llm_cfg.get("provider", "offline")
        self.model = llm_cfg.get("model", "gemini-2.5-flash")
        self.max_calls = int(cfg.get("daily", {}).get("max_llm_calls", 60))
        self.calls = 0
        if self.provider in PAID_PROVIDERS and not llm_cfg.get("allow_paid_apis", False):
            raise RuntimeError(f"{self.provider} is a paid API and allow_paid_apis is false")
        self.key = os.environ.get("GEMINI_API_KEY", "")
        if self.provider == "gemini" and not self.key:
            print("[llm] GEMINI_API_KEY not set, using offline templates")
            self.provider = "offline"

    @property
    def online(self) -> bool:
        return self.provider != "offline"

    def json(self, prompt: str) -> dict | list | None:
        """Ask for a JSON answer. Returns None when offline, over budget, or on error."""
        if not self.online:
            return None
        if self.calls >= self.max_calls:
            raise BudgetExceeded(f"hit max_llm_calls={self.max_calls}")
        self.calls += 1
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        body = json.dumps({
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.9},
        }).encode()
        req = urllib.request.Request(
            url, data=body, method="POST",
            headers={"Content-Type": "application/json", "x-goog-api-key": self.key},
        )
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = json.loads(r.read())
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(text)
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 2:  # free-tier rate limit: back off and retry
                    time.sleep(20 * (attempt + 1))
                    continue
                print(f"[llm] HTTP {e.code}: {e.read()[:200]!r}")
                return None
            except (urllib.error.URLError, KeyError, IndexError, json.JSONDecodeError) as e:
                print(f"[llm] error: {e}")
                return None
        return None
