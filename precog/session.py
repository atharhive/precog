"""A single streaming session: parser, belief, speculative executor, event log.

This is the object the demo streams over a WebSocket. It is deliberately the
same object the benchmark uses, so the thing on stage is the thing that was
scored, not a mock-up of it.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from . import index as idx
from .agent import Agent
from .rezolve import Rezolve
from .speculate import Executor, Store


class NullTools:
    def search(self, *a, **k):
        return []

    def record_search(self, n: int = 1):
        return None


@dataclass
class Session:
    session_id: str = "demo"
    catalogue: str | None = None
    budget_cap: int | None = None
    fan_out: int = 3
    speculate_under: int = 12

    def __post_init__(self):
        self.cat = idx.load(self.catalogue)
        self.agent = Agent(NullTools(), self.catalogue)
        self.store = Store(self.cat.rows)
        self.exec = Executor(self.store, max_open=self.fan_out)
        self.rezolve = Rezolve().attach(self.cat.rows)
        self.events: list[dict] = []
        self.t = 0
        self.started = time.perf_counter()
        self.t0_word = 0.0

    # ---------------------------------------------------------------- stream

    def start(self, request_id: str = "demo") -> dict:
        self.agent.start(request_id)
        self.exec = Executor(self.store, max_open=self.fan_out)
        self.events = []
        self.t = 0
        self.started = time.perf_counter()
        return self.snapshot()

    def feed(self, word: str) -> dict:
        t0 = time.perf_counter()
        self.t += 1
        out = self.agent.observe(word)
        mask = self.agent.parser.mask()

        # Speculation is only worth it once the belief is narrow: pre-building a
        # transaction for one of 1074 products is work for nothing. This is the
        # same commit-or-wait logic applied to *work*, not to answers.
        n = mask.bit_count()
        width = self.fan_out if n <= 3 else (2 if n <= 6 else (1 if n <= self.speculate_under else 0))
        top = self.cat.ids_in(mask, width) if width else []
        for pid in top:
            self.exec.speculate(pid, word=self.t, cap=self.budget_cap)
        live = {b.product_id for b in self.exec.open.values()}
        for pid in list(live - set(top)):
            for bid, b in list(self.exec.open.items()):
                if b.product_id == pid:
                    self.exec.abort(bid, "candidate dropped")

        commit = None
        if out and out.get("commit"):
            bid = next((k for k, b in self.exec.open.items()
                        if b.product_id == out["commit"]), None)
            committed = self.exec.commit(bid) if bid else None
            self.exec.abort_all(keep=None, reason="committed")
            commit = {
                "product_id": out["commit"],
                "at_word": self.t,
                "confidence": out.get("confidence"),
                "reason": out.get("reason"),
                "order": committed.to_json() if committed else None,
            }

        ev = self.snapshot()
        ev.update({
            "t": self.t, "word": word, "commit": commit,
            "decision": self.agent.last_decision,
            "updates": self.agent.last_updates,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 3),
        })
        self.events.append(ev)
        return ev

    def finish(self) -> dict:
        final = self.agent.finish()
        ev = self.snapshot()
        ev.update({"final": final, "elapsed_ms": round((time.perf_counter() - self.started) * 1000, 1)})
        return ev

    # -------------------------------------------------------------- snapshot

    def snapshot(self) -> dict:
        mask = self.agent.parser.mask()
        return {
            "session_id": self.session_id,
            "t": self.t,
            "slots": {k: v.to_json() for k, v in self.agent.parser.slots.items()},
            "filters": self.agent.parser.filters(),
            "candidates": mask.bit_count(),
            "mask_hex": format(mask, "x"),
            "candidate_ids": self.cat.ids_in(mask, 6),
            "branches": [b.to_json() for b in list(self.exec.open.values())[:8]],
            "ledger": self.exec.stats(),
            "events": len(self.events),
            "total_products": self.cat.n,
        }
