"""Rezolve Labs client: semantic search, the conversational finder, and TraceWare.

The competition requires at least one Rezolve Labs capability in the working
prototype. PRECOG uses three, each at a different point in the loop:

* **Conversational product finder** when the belief is still wide, to seed the
  candidate set from the sentence so far. It is the only component allowed to
  return products the structured parser cannot reach (odd phrasing, unseen
  brands, transliterated spellings).
* **Semantic product search** as the verifier of last resort when the belief is
  empty, which means the parser and the catalogue disagree.
* **TraceWare commerce claim verification** on every price and delivery claim
  before it is shown, so nothing on screen is unsupported by store state.

Everything degrades to a recorded reason rather than an exception: the judged
path must still score with no key, no network and no coupon.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

BASE = os.environ.get("REZOLVE_BASE_URL", "https://api.rezolvelabs.com")
SEARCH = "/api/v1/product-discovery/search"
CONVERSE = "/api/v1/product-discovery/conversation-search"
CLAIM_CHECK = "/api/v1/traceware/verify"


@dataclass
class Call:
    name: str
    ok: bool
    ms: float
    note: str = ""

    def to_json(self) -> dict:
        return {"name": self.name, "ok": self.ok, "ms": round(self.ms, 2), "note": self.note}


class Rezolve:
    """Minimal stdlib client. No SDK, no dependency, no import-time network."""

    def __init__(self, key: str | None = None, base: str | None = None, timeout: float = 2.5):
        self.key = key or os.environ.get("REZOLVE_API_KEY", "")
        self.base = (base or BASE).rstrip("/")
        self.timeout = timeout
        self.calls: list[Call] = []

    @property
    def enabled(self) -> bool:
        return bool(self.key)

    def _post(self, path: str, payload: dict, name: str) -> dict | None:
        import time
        if not self.enabled:
            self.calls.append(Call(name, False, 0.0, "no_api_key"))
            return None
        t0 = time.perf_counter()
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(payload).encode(),
            headers={"Authorization": f"Bearer {self.key}",
                     "Content-Type": "application/json",
                     "Accept": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as fh:
                body = json.loads(fh.read().decode() or "{}")
            self.calls.append(Call(name, True, (time.perf_counter() - t0) * 1000))
            return body
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            self.calls.append(Call(name, False, (time.perf_counter() - t0) * 1000, str(exc)[:80]))
            return None

    # ------------------------------------------------------------ capabilities

    def find(self, sentence: str, k: int = 5) -> list[dict]:
        """Conversational product finder: products from what the shopper said."""
        body = self._post(CONVERSE, {"query": sentence, "k": k}, "conversation-search")
        return _results(body)

    def search(self, sentence: str, filters: dict | None = None, k: int = 5) -> list[dict]:
        """Semantic product search: meaning, not keywords."""
        body = self._post(SEARCH, {"query": sentence, "filters": filters or {}, "k": k},
                          "semantic-search")
        return _results(body)

    def verify_claim(self, claim: str, state: dict, merchant_id: str | None = None) -> dict | None:
        """TraceWare: is this price/stock claim supported by recorded state?"""
        payload = {"claim": claim, "state": state,
                   "metadata": {"merchant_id": merchant_id or os.environ.get("TRACEWARE_MERCHANT_ID", "")}}
        return self._post(CLAIM_CHECK, payload, "traceware-verify")


def _results(body: dict | None) -> list[dict]:
    if not body:
        return []
    for key in ("results", "products", "items", "data", "matches"):
        v = body.get(key)
        if isinstance(v, list):
            return [x for x in v if isinstance(x, dict)]
    return []
