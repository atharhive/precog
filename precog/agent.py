"""The judged agent: the class the organisers' harness instantiates."""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import index as idx
from .parser import Parser
from .policy import Policy


class Agent:
    """Anticipatory shopping agent.

    Contract (see the starter kit's evaluate.py):

        Agent(tools)          tools.search(query, filters, k), tools.record_search()
        start(request_id)
        observe(word) -> None | {"commit": product_id} | {"filters": {...}}
        finish() -> product_id
    """

    def __init__(self, tools=None, catalogue: str | Path | None = None):
        self.tools = tools
        self.cat = idx.load(catalogue or os.environ.get("PRECOG_CATALOGUE"))
        self.policy = Policy()
        self.trace: list[dict] = []
        self.record_trace = os.environ.get("PRECOG_TRACE") == "1"
        self.start("")

    # -------------------------------------------------------------- lifecycle

    def start(self, request_id: str) -> None:
        self.request_id = request_id
        self.parser = Parser(self.cat)
        self.committed: str | None = None
        self.commit_at: int | None = None
        self.searches = 0
        self.last_slot: str | None = None
        self.last_updates: list[dict] = []
        self.last_decision: str = "wait"
        self.last_update_t = 0
        self.trace = []
        self.policy.commits = 0
        self.policy.holds = 0

    def observe(self, word: str):
        updates = self.parser.feed(word)
        self.last_updates = [u.to_json() for u in updates]
        for u in updates:
            if u.slot:
                self.last_slot = u.slot
                self.last_update_t = u.t

        mask = self.parser.mask()
        self.redundant = self._redundant(mask)
        slots = self.parser.slots
        self.freshest = max(slots.items(), key=lambda kv: kv[1].pos)[0] if slots else None
        pick, reason = self.policy.decide(
            mask=mask, slots=self.parser.slots,
            correction_age=self.parser.correction_age,
            last_slot=self.last_slot, t=self.parser.t,
            committed=self.committed,
            since_update=self.parser.t - self.last_update_t,
            redundant_last=self.redundant,
            freshest=self.freshest,
        )

        self.last_decision = reason
        out = None
        if pick is not None and self.committed is None:
            pid = self.cat.one(mask)
            if pid:
                self.committed = pid
                self.commit_at = self.parser.t
                self.policy.commits += 1
                out = {"commit": pid, "reason": reason,
                       "confidence": self.confidence(mask),
                       "filters": self.parser.simple_filters(),
                       "updates": self.last_updates}

        if self.record_trace:
            self.trace.append({
                "t": self.parser.t, "word": word,
                "updates": [u.to_json() for u in updates],
                "candidates": mask.bit_count(),
                "decision": reason,
                "commit": self.committed,
                "filters": self.parser.simple_filters(),
            })
        return out

    def finish(self):
        if self.committed:
            return self.committed

        filters = self.parser.simple_filters()
        trial = dict(filters)
        # drop the least trustworthy constraint first, then rank what survives
        for drop in (None, "max_price", "size", "colour", "brand", "category"):
            if drop:
                trial.pop(drop, None)
            mask = self._mask_for(trial)
            if not mask:
                continue
            if self.tools is not None:
                self.searches += 1
                self.tools.search(" ".join(self.parser.tokens), trial, k=1)
            best = self.cat.rank(mask, set(self.parser.tokens))
            if best:
                return best
        return self.cat.ids[0]

    # ---------------------------------------------------------------- helpers

    def _redundant(self, mask: int) -> bool:
        """True when dropping the freshest slot still leaves one product.

        A revision rewrites the slot that was just spoken. If the product is
        already pinned without that slot, the freshest words cannot un-pin it.
        """
        slots = self.parser.slots
        if len(slots) < 2 or not mask or mask & (mask - 1):
            return False
        freshest = max(slots.items(), key=lambda kv: kv[1].pos)[0]
        m = self.cat.full
        for name, slot in slots.items():
            if name == freshest:
                continue
            if name == "max_price":
                m &= self.cat.price_mask(int(next(iter(slot.values))))
            else:
                m &= self.cat.value_mask(name, slot.values)
        return m == mask

    def _mask_for(self, filters: dict) -> int:
        mask = self.cat.full
        for name, value in filters.items():
            if name == "max_price":
                mask &= self.cat.price_mask(int(value))
            else:
                mask &= self.cat.value_mask(name, [value])
        return mask

    def confidence(self, mask: int) -> float:
        """Posterior mass on the committed product under a uniform prior."""
        n = max(1, mask.bit_count())
        return round(1.0 - 1.0 / (n + 1), 4)

    def state(self) -> dict:
        return {
            "request_id": self.request_id,
            "t": self.parser.t,
            "slots": self.parser.to_json(),
            "candidates": self.parser.mask().bit_count(),
            "committed": self.committed,
            "commit_at": self.commit_at,
            "filters": self.parser.filters(),
        }
