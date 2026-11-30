"""The catalogue as bitsets.

A 1074-product catalogue fits in 134 bytes, so a Python ``int`` is already a
perfect set type: ``mask_a & mask_b`` is one C-level word-wise AND, and
``mask.bit_count()`` is a popcount. Narrowing the catalogue object by object
costs more than narrowing it as an integer.
"""
from __future__ import annotations

import csv
from pathlib import Path

DEFAULT_CATALOGUE = Path(__file__).resolve().parent.parent / "bench" / "catalogue.csv"

FIELDS = ("category", "colour", "size", "brand")


try:                       # Python 3.10+
    _popcount = int.bit_count
except AttributeError:      # Python 3.9
    def _popcount(x: int) -> int:
        return bin(x).count("1")


def bits(mask: int) -> int:
    """Population count of a bitset, on 3.9 as well as 3.10 and newer."""
    return _popcount(mask)


class Catalogue:
    """Immutable index over a catalogue CSV."""

    def __init__(self, path: str | Path | None = None):
        path = Path(path) if path else DEFAULT_CATALOGUE
        with open(path, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        if not rows:
            raise ValueError(f"empty catalogue: {path}")

        self.rows = rows
        self.ids = [r["product_id"] for r in rows]
        self.n = len(rows)
        self.by_id = {r["product_id"]: r for r in rows}
        self.index_of = {pid: i for i, pid in enumerate(self.ids)}

        # field -> value -> bitmask of products carrying that value
        self.masks: dict[str, dict[str, int]] = {f: {} for f in FIELDS}
        for i, r in enumerate(rows):
            bit = 1 << i
            for f in FIELDS:
                v = (r.get(f) or "").strip().lower()
                self.masks[f][v] = self.masks[f].get(v, 0) | bit

        self.full = (1 << self.n) - 1

        # price: prefix masks over a price-sorted order, so "under X" is
        # one binary search plus one OR.
        order = sorted(range(self.n), key=lambda i: int(rows[i]["price"]))
        self._price_order = order
        self._price_values = [int(rows[i]["price"]) for i in order]
        prefix = [0] * (self.n + 1)
        acc = 0
        for k, i in enumerate(order):
            acc |= 1 << i
            prefix[k + 1] = acc
        self._price_prefix = prefix

        # text tokens per product, for the fallback ranker only
        self.title_tokens = [
            set(_tok(" ".join([
                rows[i].get("title", ""), rows[i].get("brand", ""),
                rows[i].get("category", ""), rows[i].get("colour", ""),
                rows[i].get("description", ""),
            ])))
            for i in range(self.n)
        ]

    # ---------------------------------------------------------- queries

    def value_mask(self, field: str, values) -> int:
        """OR of the masks of ``values``; unknown values contribute nothing."""
        table = self.masks[field]
        acc = 0
        for v in values:
            acc |= table.get(str(v).lower(), 0)
        return acc

    def price_mask(self, max_price: int | None) -> int:
        if max_price is None:
            return self.full
        import bisect
        k = bisect.bisect_right(self._price_values, max_price)
        return self._price_prefix[k]

    def ids_in(self, mask: int, limit: int = 50) -> list[str]:
        out = []
        m = mask
        while m and len(out) < limit:
            low = m & -m
            out.append(self.ids[low.bit_length() - 1])
            m ^= low
        return out

    def one(self, mask: int) -> str | None:
        """The single product in ``mask``, or None if it is not a singleton."""
        if mask and mask & (mask - 1) == 0:
            return self.ids[mask.bit_length() - 1]
        return None

    def rank(self, mask: int, query_tokens: set[str], max_price=None) -> str | None:
        """Fallback answer: best keyword overlap inside ``mask``."""
        best, best_key = None, None
        m = mask
        while m:
            low = m & -m
            i = low.bit_length() - 1
            overlap = len(query_tokens & self.title_tokens[i])
            price = int(self.rows[i]["price"])
            key = (-overlap, price)
            if best_key is None or key < best_key:
                best, best_key = self.ids[i], key
            m ^= low
        return best


def _tok(text: str) -> list[str]:
    import re
    return re.findall(r"[a-z0-9]+", text.lower())


_CACHE: dict[str, Catalogue] = {}


def load(path: str | Path | None = None) -> Catalogue:
    key = str(path or DEFAULT_CATALOGUE)
    if key not in _CACHE:
        _CACHE[key] = Catalogue(path)
    return _CACHE[key]
