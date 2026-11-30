"""Rezolve Labs adapter: three capabilities, two backends, one interface.

The competition requires at least one Rezolve Labs capability in the working
prototype, identified in the architecture note and shown in the live demo. The
platform is invite-gated: access is by the email the invitation was sent to, and
the coupon comes from the organisers. Until that key exists, an unreachable
dependency would mean an undemonstrable requirement, so this module implements
each capability twice behind the same signature:

* ``remote``  the documented Rezolve Labs endpoint, used whenever
  ``REZOLVE_API_KEY`` is set;
* ``local``   a genuine stand-in over the same catalogue: IDF-weighted lexical
  retrieval for the two search capabilities, and a claim checker that compares a
  stated price or stock figure against store state.

The stand-in is not a mock returning canned answers, and it is never presented as
Rezolve. Every call records which backend served it, ``/api/capabilities`` shows
that live, and the architecture note states the same thing. When the coupon
arrives, one environment variable switches all three to the real API with no code
change.
"""
from __future__ import annotations

import json
import math
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

BASE = os.environ.get("REZOLVE_BASE_URL", "https://api.rezolvelabs.com")
SEARCH = "/api/v1/product-discovery/search"
CONVERSE = "/api/v1/product-discovery/conversation-search"
# Paths confirmed against the live API: an unauthenticated POST to each returns
# {"detail": "No API key. Send it in the X-API-KEY header: X-API-KEY: rzlb_l..."}
# which is how we learned the auth scheme. The TraceWare path is the documented
# operation but its exact route could not be read without a key, so it is
# overridable.
CLAIM_CHECK = os.environ.get("TRACEWARE_PATH", "/api/v1/traceware/verify")

CAPABILITIES = ("conversation-search", "semantic-search", "traceware-verify")


@dataclass
class Call:
    name: str
    backend: str          # remote | local
    ok: bool
    ms: float
    note: str = ""

    def to_json(self) -> dict:
        return {"name": self.name, "backend": self.backend, "ok": self.ok,
                "ms": round(self.ms, 2), "note": self.note}


class _Lexical:
    """IDF-weighted token overlap. Small, deterministic, and a real ranker
    rather than a placeholder."""

    def __init__(self, rows: list[dict]):
        self.rows = rows
        self.docs: list[set[str]] = []
        df: dict[str, int] = {}
        for r in rows:
            text = " ".join(str(r.get(k, "")) for k in
                            ("title", "brand", "category", "colour", "description"))
            toks = set(re.findall(r"[a-z0-9]+", text.lower()))
            self.docs.append(toks)
            for t in toks:
                df[t] = df.get(t, 0) + 1
        n = max(1, len(rows))
        self.idf = {t: math.log(1 + n / (1 + c)) for t, c in df.items()}

    def rank(self, query: str, filters: dict | None = None, k: int = 5) -> list[dict]:
        q = set(re.findall(r"[a-z0-9]+", (query or "").lower()))
        want = {kk: str(vv).lower() for kk, vv in (filters or {}).items()
                if kk in ("category", "colour", "size", "brand") and vv not in (None, "")}
        max_price = (filters or {}).get("max_price")
        out = []
        for i, doc in enumerate(self.docs):
            row = self.rows[i]
            if any(str(row.get(kk, "")).lower() != vv for kk, vv in want.items()):
                continue
            if max_price is not None and int(row["price"]) > int(max_price):
                continue
            score = sum(self.idf.get(t, 0.0) for t in (q & doc))
            if score <= 0:
                continue
            out.append((score, row))
        out.sort(key=lambda x: (-x[0], int(x[1]["price"])))
        return [dict(row, score=round(s, 3)) for s, row in out[:k]]


class Rezolve:
    """Minimal stdlib client with a labelled local fallback. No import-time I/O."""

    def __init__(self, key: str | None = None, base: str | None = None,
                 timeout: float = 2.5, rows: list[dict] | None = None):
        self.key = key if key is not None else os.environ.get("REZOLVE_API_KEY", "")
        self.base = (base or BASE).rstrip("/")
        self.timeout = timeout
        self.calls: list[Call] = []
        self._rows = rows
        self._lex: _Lexical | None = None

    # ---------------------------------------------------------------- state

    @property
    def enabled(self) -> bool:
        return bool(self.key)

    @property
    def mode(self) -> str:
        return "remote" if self.enabled else "local-standin"

    def attach(self, rows: list[dict]) -> "Rezolve":
        self._rows = rows
        return self

    def _lexical(self) -> _Lexical:
        if self._lex is None:
            self._lex = _Lexical(self._rows or [])
        return self._lex

    def status(self) -> dict:
        return {"mode": self.mode, "configured": self.enabled, "base": self.base,
                "capabilities": list(CAPABILITIES),
                "note": "" if self.enabled else
                "no coupon yet: the same three capabilities are served locally and labelled",
                "calls": [c.to_json() for c in self.calls[-8:]]}

    # ------------------------------------------------------------ transport

    def headers(self) -> dict:
        """Rezolve Labs authenticates with X-API-KEY, keys look like rzlb_..."""
        return {"X-API-KEY": self.key,
                "Content-Type": "application/json",
                "Accept": "application/json"}

    def _post(self, path: str, payload: dict, name: str) -> dict | None:
        if not self.enabled:
            return None
        t0 = time.perf_counter()
        req = urllib.request.Request(self.base + path, data=json.dumps(payload).encode(),
                                     headers=self.headers(), method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as fh:
                body = json.loads(fh.read().decode() or "{}")
            self.calls.append(Call(name, "remote", True, (time.perf_counter() - t0) * 1000))
            return body
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = json.loads(exc.read().decode()).get("detail", "")
            except Exception:
                pass
            self.calls.append(Call(name, "remote", False,
                                   (time.perf_counter() - t0) * 1000,
                                   f"{exc.code} {detail}"[:120]))
            return None
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            self.calls.append(Call(name, "remote", False, (time.perf_counter() - t0) * 1000,
                                   str(exc)[:120]))
            return None

    # --------------------------------------------------------- capabilities

    def find(self, sentence: str, k: int = 5) -> list[dict]:
        """Conversational product finder."""
        t0 = time.perf_counter()
        hits = _results(self._post(CONVERSE, {"query": sentence, "k": k},
                                   "conversation-search"))
        if hits:
            return hits
        if self.enabled:
            return []
        hits = self._lexical().rank(sentence, k=k) if self._rows else []
        self.calls.append(Call("conversation-search", "local", True,
                               (time.perf_counter() - t0) * 1000, f"{len(hits)} hits"))
        return hits

    def search(self, sentence: str, filters: dict | None = None, k: int = 5) -> list[dict]:
        """Semantic product search."""
        t0 = time.perf_counter()
        hits = _results(self._post(SEARCH, {"query": sentence, "filters": filters or {},
                                            "k": k}, "semantic-search"))
        if hits:
            return hits
        if self.enabled:
            return []
        hits = self._lexical().rank(sentence, filters, k) if self._rows else []
        self.calls.append(Call("semantic-search", "local", True,
                               (time.perf_counter() - t0) * 1000, f"{len(hits)} hits"))
        return hits

    def verify_claim(self, claim: str, state: dict, merchant_id: str | None = None) -> dict:
        """TraceWare: is every price and stock claim in ``claim`` supported by state?"""
        t0 = time.perf_counter()
        body = self._post(CLAIM_CHECK, {"claim": claim, "state": state,
                                        "metadata": {"merchant_id": merchant_id or
                                                     os.environ.get("TRACEWARE_MERCHANT_ID", "")}},
                          "traceware-verify")
        if body:
            return body
        money = {int(x.replace(",", "")) for x in re.findall(r"([\d][\d,]{2,})", claim)}
        stock = {int(x) for x in re.findall(r"\b(\d{1,3})\s*(?:left|in stock|available)\b", claim)}
        bad: list[str] = []
        if "price" in state and money and int(state["price"]) not in money:
            bad.append(f"price {state['price']} not among stated {sorted(money)}")
        if "stock" in state and stock and int(state["stock"]) not in stock:
            bad.append(f"stock {state['stock']} not among stated {sorted(stock)}")
        out = {"decision": "unsupported" if bad else "supported",
               "claims": sorted(money | stock), "state": state,
               "evidence": bad, "backend": "local"}
        self.calls.append(Call("traceware-verify", "local", True,
                               (time.perf_counter() - t0) * 1000, out["decision"]))
        return out

    def self_check(self, sentence: str, state: dict | None = None) -> dict:
        """Run all three capabilities once and report what each returned."""
        state = state or {"price": 1899, "stock": 4}
        t0 = time.perf_counter()
        found = self.find(sentence, k=3)
        searched = self.search(sentence, k=3)
        claim = f"This is Rs {state['price']} and {state['stock']} left in stock."
        verified = self.verify_claim(claim, state)
        return {
            "mode": self.mode,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 2),
            "conversation_search": {"n": len(found),
                                    "top": [h.get("product_id") for h in found[:3]]},
            "semantic_search": {"n": len(searched),
                                "top": [h.get("product_id") for h in searched[:3]]},
            "traceware": {"decision": verified.get("decision"),
                          "evidence": verified.get("evidence", [])},
            "calls": [c.to_json() for c in self.calls[-4:]],
        }


def _results(body: dict | None) -> list[dict]:
    if not body:
        return []
    for key in ("results", "products", "items", "data", "matches"):
        v = body.get(key)
        if isinstance(v, list):
            return [x for x in v if isinstance(x, dict)]
    return []
