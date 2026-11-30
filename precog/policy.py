"""Commit policy: when is a guess safe to act on?

The loss is wildly asymmetric. A wrong commit costs a full point; a word of
earliness is worth ``0.6 / n``, about 0.045 on a 13-word request. So one wrong
commit costs roughly 22 words of earliness: unrecoverable. The optimal policy is
therefore not "commit when confident" but "commit when the alternative is a
strictly worse expected value", which here means: commit when the catalogue
posterior is a singleton and no revision can still be in flight.

Two things do the work:

1. **Exactness.** The posterior is the set of catalogue rows consistent with
   every slot, so a singleton is not a heuristic confidence, it is a fact about
   the catalogue.
2. **A revision hazard.** Corrections arrive late and out of nowhere ("black, no
   wait, white"). On the dev set 55/300 requests contain one and 50 add a
   constraint at the end. The policy holds for a short window after a value
   lands in a slot that is historically revised, which costs a fraction of a
   word on average and removes the tail of expensive mistakes.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

# Slots that shoppers revise most often, from the dev tag distribution.
REVISION_PRONE = {"size", "colour", "max_price"}


@dataclass
class Policy:
    """Thresholds for the commit/wait decision."""
    min_slots: int = int(os.environ.get("PRECOG_MIN_SLOTS", 2))
    hold_after_cue: int = int(os.environ.get("PRECOG_HOLD_CUE", 1))
    hold_after_revision_prone: int = int(os.environ.get("PRECOG_HOLD_SLOT", 0))
    quiet_window: int = int(os.environ.get("PRECOG_QUIET", 0))
    require_redundant: bool = os.environ.get("PRECOG_REDUNDANT") == "1"
    block_freshest: str = os.environ.get("PRECOG_BLOCK", "size,colour")
    block_window: int = int(os.environ.get("PRECOG_BLOCK_WINDOW", 99))
    # calibrated on a held-out split; see scripts/calibrate.py
    min_margin: int = 0
    commits: int = 0
    holds: int = 0
    reasons: dict[str, int] = field(default_factory=dict)

    def _note(self, reason: str) -> None:
        self.reasons[reason] = self.reasons.get(reason, 0) + 1

    def decide(self, *, mask: int, slots: dict, correction_age: int,
               last_slot: str | None, t: int, committed: str | None,
               since_update: int = 99, redundant_last: bool = False,
               freshest: str | None = None) -> tuple[str | None, str]:
        """Return ``(product_id, reason)``; product_id is None to wait."""
        if committed:
            return None, "already_committed"
        if mask == 0:
            self._note("inconsistent")
            return None, "inconsistent"
        if mask & (mask - 1):
            self._note("ambiguous")
            return None, "ambiguous"
        if len(slots) < self.min_slots:
            self._note("thin_evidence")
            return None, "thin_evidence"
        if correction_age <= self.hold_after_cue:
            self._note("revision_in_flight")
            return None, "revision_in_flight"
        # a revision lands within a few words of the value it revises, so the
        # block is a decaying window, not a permanent one
        blocked = {b.strip() for b in self.block_freshest.split(",") if b.strip()}
        if (freshest in blocked and not redundant_last
                and since_update <= self.block_window):
            self._note("freshest_blocked")
            return None, "freshest_blocked"
        if self.require_redundant and not redundant_last:
            self._note("freshest_slot_decisive")
            return None, "freshest_slot_decisive"
        if since_update < self.quiet_window:
            self._note("quiet_window")
            return None, "quiet_window"
        if (last_slot in REVISION_PRONE
                and correction_age <= self.hold_after_cue + self.hold_after_revision_prone):
            self._note("revision_prone_slot")
            return None, "revision_prone_slot"
        self._note("commit")
        return str(mask.bit_length() - 1), "unique_in_catalogue"
