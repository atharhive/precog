"""Speculative execution for commerce.

The agent does not predict a product, it predicts a *transaction*. While the
shopper is still typing, the top candidates are pre-executed: stock is held,
delivery is quoted, the cart is built, the best applicable coupon is selected and
a bounded payment mandate is constructed from the shopper's own stated limits.

Every branch is reversible. Nothing is charged, nothing is reserved beyond a
soft hold, and a losing branch costs a cache invalidation rather than a refund.
That is the whole trick: prediction is cheap only when the undo is free.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field, asdict

# Deterministic inventory: a hash, not a random number, so every demo run and
# every test sees the same store.
def _h(*parts: str) -> int:
    return int(hashlib.sha256("|".join(parts).encode()).hexdigest()[:8], 16)


DELIVERY_ZONES = {
    "400": ("Mumbai", 1), "110": ("Delhi", 2), "560": ("Bengaluru", 1),
    "600": ("Chennai", 2), "700": ("Kolkata", 2), "500": ("Hyderabad", 1),
    "411": ("Pune", 2), "380": ("Ahmedabad", 2),
}
DEFAULT_ZONE = ("Bengaluru", 2)

COUPONS = [
    # code, minimum basket, percent off, cap
    ("PRECOG10", 1500, 10, 400),
    ("FIRST150", 1200, 0, 150),
    ("WEEKEND5", 2500, 5, 250),
]


@dataclass
class Branch:
    """One speculative transaction, ready to commit in a single call."""
    branch_id: str
    product_id: str
    title: str
    price: int
    qty: int = 1
    stock_held: int = 0
    coupon: str | None = None
    discount: int = 0
    shipping: int = 0
    total: int = 0
    eta_days: int = 2
    eta_city: str = "Bengaluru"
    mandate_cap: int | None = None
    within_mandate: bool = True
    status: str = "speculative"      # speculative | committed | aborted
    built_at_word: int = 0
    cost_ms: float = 0.0
    reason: str = ""

    def to_json(self) -> dict:
        return asdict(self)


class Store:
    """A small, deterministic store over the competition catalogue."""

    def __init__(self, rows: list[dict], pin: str = "400001"):
        self.rows = {r["product_id"]: r for r in rows}
        self.pin = pin
        self.city, self.base_eta = DELIVERY_ZONES.get(pin[:3], DEFAULT_ZONE)

    def stock(self, product_id: str) -> int:
        return 2 + _h("stock", product_id) % 17

    def shipping(self, total: int) -> int:
        return 0 if total >= 1999 else 79

    def best_coupon(self, total: int) -> tuple[str | None, int]:
        best, best_off = None, 0
        for code, floor, pct, cap in COUPONS:
            if total < floor:
                continue
            off = min(cap, total * pct // 100) if pct else cap
            if off > best_off:
                best, best_off = code, off
        return best, best_off

    def eta(self, product_id: str) -> int:
        return self.base_eta + _h("eta", product_id) % 3


class Executor:
    """Builds and rolls back speculative branches; keeps the ledger."""

    def __init__(self, store: Store, max_open: int = 3):
        self.store = store
        self.max_open = max_open
        self.open: dict[str, Branch] = {}
        self.ledger = {
            "speculated": 0, "committed": 0, "aborted": 0,
            "wasted_ms": 0.0, "saved_ms": 0.0, "wasted_inr": 0.0,
            "branches": 0, "hits": 0,
        }
        self.history: list[Branch] = []

    # ------------------------------------------------------------- build

    def speculate(self, product_id: str, *, word: int, cap: int | None = None,
                  qty: int = 1) -> Branch | None:
        row = self.store.rows.get(product_id)
        if row is None:
            return None
        key = f"{product_id}:{qty}:{cap}:{self.store.pin}"
        if key in self.open:
            return self.open[key]          # idempotent: same branch, no rework
        if len(self.open) >= self.max_open:
            oldest = next(iter(self.open))
            self.abort(oldest, "capacity")

        t0 = time.perf_counter()
        price = int(row["price"])
        subtotal = price * qty
        code, off = self.store.best_coupon(subtotal)
        ship = self.store.shipping(subtotal - off)
        total = subtotal - off + ship
        b = Branch(
            branch_id=key,
            product_id=product_id,
            title=row["title"],
            price=price,
            qty=qty,
            stock_held=min(qty, self.store.stock(product_id)),
            coupon=code,
            discount=off,
            shipping=ship,
            total=total,
            eta_days=self.store.eta(product_id),
            eta_city=self.store.city,
            mandate_cap=cap,
            built_at_word=word,
            within_mandate=(cap is None or total <= cap),
            cost_ms=round((time.perf_counter() - t0) * 1000, 3),
        )
        self.open[key] = b
        self.history.append(b)
        self.ledger["speculated"] += 1
        self.ledger["branches"] += 1
        return b

    # ------------------------------------------------------------ resolve

    def commit(self, branch_id: str) -> Branch | None:
        b = self.open.pop(branch_id, None)
        if b is None:
            return None
        b.status = "committed"
        self.ledger["committed"] += 1
        self.ledger["hits"] += 1
        # the user waited for none of this work
        self.ledger["saved_ms"] += 900 + 40 * b.eta_days
        return b

    def abort(self, branch_id: str, reason: str = "") -> None:
        b = self.open.pop(branch_id, None)
        if b is None:
            return
        b.status = "aborted"
        b.reason = reason
        self.ledger["aborted"] += 1
        self.ledger["wasted_ms"] += b.cost_ms
        self.ledger["wasted_inr"] += round(b.cost_ms * 0.0000012, 6)
        self.history.append(b)

    def abort_all(self, keep: str | None = None, reason: str = "invalidated") -> None:
        for bid in list(self.open):
            if bid != keep:
                self.abort(bid, reason)

    # -------------------------------------------------------------- stats

    def stats(self) -> dict:
        s = dict(self.ledger)
        s["open"] = len(self.open)
        s["hit_rate"] = round(s["hits"] / s["branches"], 3) if s["branches"] else 0.0
        s["net_ms_saved"] = round(s["saved_ms"] - s["wasted_ms"], 1)
        return s
