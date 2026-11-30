"""Streaming slot parser: one word in, one belief update out.

The parser never guesses a single value when the language is ambiguous. "shoes"
narrows the category to {running shoes, sneakers}; the belief keeps both until
the catalogue or a later word separates them. That is the difference between a
parser that is merely accurate on the dev set and one that cannot be surprised.

Two things make it robust rather than merely correct on friendly input:

* cues are *sticky* for a few tokens, because Indian-English price phrasing puts
  filler between the cue and the amount ("up to about fifteen hundred") and
  sometimes puts the amount first ("pandrah sau se kam");
* every slot keeps the position it was set at, so a revision ("no wait, white")
  can overwrite the right slot and be counted as a revision rather than as a
  fresh signal.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import normalize as nz
from .index import Catalogue

CUE_TTL = 4
SIZE_TTL = 2


@dataclass
class Slot:
    """One predicted filter: the allowed values, and where they came from."""
    values: frozenset[str]
    pos: int
    source: str = ""
    corrections: int = 0

    def to_json(self) -> dict:
        return {"values": sorted(self.values), "pos": self.pos,
                "source": self.source, "corrections": self.corrections}


@dataclass
class Update:
    """What changed on this word. Consumed by the agent and by the UI trace."""
    word: str
    t: int
    slot: str | None = None
    value: list[str] = field(default_factory=list)
    correction: bool = False
    cue: str | None = None

    def to_json(self) -> dict:
        return {"t": self.t, "word": self.word, "slot": self.slot,
                "value": self.value, "correction": self.correction, "cue": self.cue}


_CAT_BIGRAMS = {
    ("running", "shoes"): ("running shoes",),
    ("running", "shoe"): ("running shoes",),
    ("track", "pants"): ("track pants",),
    ("track", "pant"): ("track pants",),
    ("t", "shirt"): ("t-shirts",),
    ("t", "shirts"): ("t-shirts",),
    ("tee", "shirt"): ("t-shirts",),
    ("tee", "shirts"): ("t-shirts",),
    ("hooded", "sweatshirt"): ("hoodies",),
    ("ear", "pods"): ("headphones",),
    ("flip", "flops"): ("sandals",),
    ("jogging", "shoes"): ("running shoes",),
    ("casual", "shoes"): ("sneakers",),
    ("running", "sneakers"): ("running shoes",),
    ("gym", "shoes"): ("sneakers",),
    ("bag", "pack"): ("backpacks",),
    ("wrist", "watch"): ("watches",),
    ("pair", "of"): None,          # filler: "pair of jeans"
    ("waist", "size"): None,
}

_BRAND_BIGRAMS = {("kesar", "loom"): "kesar loom"}

# "double XL" means 2XL, not XL: size qualifiers fold before the base size.
_SIZE_BIGRAMS = {
    ("double", "xl"): "XXL",
    ("double", "large"): "XXL",
    ("double", "xxl"): "XXL",
    ("two", "xl"): "XXL",
}

_BRAND_ALIASES = {"kesarloom": "kesar loom", "kesar": "kesar loom"}

_MORE_CATEGORY = {
    "denims": ("jeans",),
    "rucksack": ("backpacks",),
    "rucksacks": ("backpacks",),
    "headset": ("headphones",),
    "headsets": ("headphones",),
    "wristwatch": ("watches",),
    "wristwatches": ("watches",),
}


class Parser:
    """Incremental parser over a token stream."""

    def __init__(self, cat: Catalogue):
        self.cat = cat
        self.slots: dict[str, Slot] = {}
        self.t = 0
        self.prev = ""
        self.price_cue = 0
        self.expect_size = 0
        self.correction_age = 99
        self.tokens: list[str] = []
        self.brands = {b.lower() for b in cat.masks["brand"]} - {""}
        self.categories = set(cat.masks["category"]) - {""}

    # ------------------------------------------------------------ API

    def feed(self, raw: str) -> list[Update]:
        toks = nz.tokens(raw)
        out: list[Update] = []
        if not toks:
            return out
        self.t += 1
        self.correction_age += 1
        for tok in toks:
            self.tokens.append(tok)
            out.extend(self._one(tok))
        return [u for u in out if u]

    # -------------------------------------------------------- internals

    def _set(self, name: str, values, source: str, pos: int | None = None) -> Update | None:
        values = frozenset(v for v in values if v)
        if not values:
            return None
        pos = self.t if pos is None else pos
        old = self.slots.get(name)
        if old and old.values == values:
            return None
        corrected = bool(old and old.values != values)
        self.slots[name] = Slot(values=values, pos=pos, source=source,
                                corrections=(old.corrections + 1 if corrected else 0))
        return Update(word=self.prev or source, t=self.t, slot=name,
                      value=sorted(values), correction=corrected, cue=source)

    def _amount_before(self, end: int) -> int | None:
        """A solid rupee amount that ends at token ``end``, if any."""
        j = end
        while j >= 0 and not nz.is_amount_word(self.tokens[j]):
            j -= 1
        if j < 0:
            return None
        start = j
        while start > 0 and nz.is_amount_word(self.tokens[start - 1]):
            start -= 1
        value, used = nz.number_at(self.tokens, start)
        if value and used == j - start + 1 and self._solid_amount(value):
            return value
        return None

    def _one(self, tok: str) -> list[Update]:
        out: list[Update] = []
        prev = self.prev

        if self.price_cue:
            self.price_cue -= 1
        if self.expect_size:
            self.expect_size -= 1

        # 1. two-word forms win over their parts
        if (prev, tok) in _BRAND_BIGRAMS:
            out.append(self._set("brand", [_BRAND_BIGRAMS[(prev, tok)]], "brand:bigram"))
            self.prev = tok
            return [u for u in out if u]
        if (prev, tok) in _SIZE_BIGRAMS:
            out.append(self._set("size", [_SIZE_BIGRAMS[(prev, tok)]], "size:bigram"))
            self.prev = tok
            return [u for u in out if u]
        if (prev, tok) in _CAT_BIGRAMS:
            vals = _CAT_BIGRAMS[(prev, tok)]
            if vals:
                out.append(self._set("category", vals, "category:bigram"))
            self.prev = tok
            return [u for u in out if u]
        if (prev, tok) in nz.BIGRAMS:
            name, value = nz.BIGRAMS[(prev, tok)]
            out.append(self._set(name, [value], f"{name}:bigram", pos=max(1, self.t - 1)))
            self.prev = tok
            return [u for u in out if u]

        # 2. cues change what the next few tokens mean
        if tok in nz.CORRECTION_CUES:
            self.correction_age = 0
            self.prev = tok
            return out
        if tok in nz.SIZE_CUES:
            self.expect_size = SIZE_TTL
            if tok in ("waist", "number", "numbar"):
                n = self._size_from(prev)
                if n:
                    out.append(self._set("size", [n], "size:lookback"))
            self.prev = tok
            return [u for u in out if u]

        if tok in nz.PRICE_CUES:
            self.price_cue = CUE_TTL
            self.expect_size = 0
            value = self._amount_before(len(self.tokens) - 2)
            if value is not None:
                out.append(self._set("max_price", [str(value)], "price:lookback"))
            self.prev = tok
            return [u for u in out if u]

        # 3. size
        if self.expect_size:
            sv = nz.size_value(tok)
            if sv:
                out.append(self._set("size", [sv], "size:cue"))
                self.expect_size = 0
                self.price_cue = 0
                self.prev = tok
                return [u for u in out if u]

        # 4. a revision can restate a size without the "size" cue
        if self.correction_age <= 2 and "size" in self.slots:
            sv = nz.size_value(tok)
            current = next(iter(self.slots["size"].values))
            if sv and sv != current:
                out.append(self._set("size", [sv], "size:revision"))
                self.prev = tok
                return [u for u in out if u]

        # 5. bare letter sizes (S/M/L/XL) are unambiguous enough
        if tok in nz._WORD_SIZE and nz._WORD_SIZE[tok] in nz._LETTER_SIZES:
            out.append(self._set("size", [nz._WORD_SIZE[tok]], "size:letter"))
            self.prev = tok
            return [u for u in out if u]

        # 6. price
        if self.price_cue:
            idx = max(0, len(self.tokens) - 1)
            while idx > 0 and nz.is_amount_word(self.tokens[idx - 1]) \
                    and self.tokens[idx - 1] not in nz.PRICE_CUES:
                idx -= 1
            value, used = nz.number_at(self.tokens, idx)
            if value is not None and used == len(self.tokens) - idx:
                if self._solid_amount(value):
                    out.append(self._set("max_price", [str(value)], "price:cue"))
                    self.prev = tok
                    return [u for u in out if u]

        # 7. brand
        b = tok if tok in self.brands else _BRAND_ALIASES.get(tok)
        if b:
            out.append(self._set("brand", [b], "brand:token"))
            self.prev = tok
            return [u for u in out if u]

        # 8. category
        vals = nz.CATEGORY_ALIASES.get(tok) or _MORE_CATEGORY.get(tok)
        if vals:
            out.append(self._set("category", vals, "category:alias"))
            self.prev = tok
            return [u for u in out if u]
        if tok in self.categories:
            out.append(self._set("category", [tok], "category:token"))
            self.prev = tok
            return [u for u in out if u]

        # 9. colour, including Roman-Hindi
        c = nz.COLOUR_ALIASES.get(tok) or nz.COLOUR_HINDI.get(tok)
        if c:
            out.append(self._set("colour", [c], "colour:token"))
            self.prev = tok
            return [u for u in out if u]

        self.prev = tok
        return [u for u in out if u]

    @staticmethod
    def _size_from(tok: str) -> str | None:
        """Read a size out of the token that precedes a size cue."""
        if tok in nz._WORD_SIZE:
            return nz._WORD_SIZE[tok]
        if tok.isdigit() and 26 <= int(tok) <= 40:
            return tok
        if tok in nz._HINDI and 5 <= nz._HINDI[tok] <= 11:
            return str(nz._HINDI[tok])
        if tok in nz._UNITS and 5 <= nz._UNITS[tok] <= 11:
            return str(nz._UNITS[tok])
        return None

    @staticmethod
    def _solid_amount(value: int) -> bool:
        """Reject partial number-word parses such as 'forty' in 'forty five hundred'."""
        return value >= 100

    # ---------------------------------------------------------- export

    def filters(self) -> dict:
        out = {}
        for name, slot in self.slots.items():
            if name == "max_price":
                out[name] = int(next(iter(slot.values)))
            elif len(slot.values) == 1:
                out[name] = next(iter(slot.values))
            else:
                out[name] = sorted(slot.values)
        return out

    def simple_filters(self) -> dict:
        """Filters the starter-kit search() understands (single values only)."""
        out = {}
        for name, slot in self.slots.items():
            if name == "max_price":
                out[name] = int(next(iter(slot.values)))
            elif len(slot.values) == 1:
                out[name] = next(iter(slot.values))
        return out

    def mask(self) -> int:
        m = self.cat.full
        for name, slot in self.slots.items():
            if name == "max_price":
                m &= self.cat.price_mask(int(next(iter(slot.values))))
            else:
                m &= self.cat.value_mask(name, slot.values)
        return m

    def to_json(self) -> dict:
        return {k: v.to_json() for k, v in self.slots.items()}
