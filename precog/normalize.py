"""Token normalisation: number words, Hinglish, sizes, and shopper synonyms.

Kept dependency free on purpose. The judged path must run on a bare Python
interpreter with nothing installed, and it must not touch the network.
"""
from __future__ import annotations

import re
import unicodedata

# ---------------------------------------------------------------- tokenising

_PUNCT = re.compile(r"[^\w\s.,]", re.UNICODE)
_THOUSANDS = re.compile(r"(?<=\d),(?=\d)")
_DECIMAL = re.compile(r"(?<=\d)\.(?=\d)")
_SPACE = re.compile(r"\s+")


def clean(word: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace. Never raises."""
    if not word:
        return ""
    w = unicodedata.normalize("NFKC", word).strip().lower()
    w = w.replace("'", "").replace("\u2019", "")
    w = _THOUSANDS.sub("", w)          # 7,500 -> 7500
    w = w.replace(",", " ")
    w = _PUNCT.sub(" ", w)             # keeps dots so 1.1k survives
    w = " ".join(t.strip(".") for t in w.split() if t.strip("."))
    return _SPACE.sub(" ", w).strip()


def tokens(word: str) -> list[str]:
    return [t for t in clean(word).split(" ") if t]


# ------------------------------------------------------------ number words

_UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
}
# Roman-Hindi numerals, as Indian shoppers actually type them.
_HINDI = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "panch": 5,
    "paanch": 5, "chhe": 6, "che": 6, "saat": 7, "aath": 8, "nau": 9,
    "das": 10, "bees": 20, "pachas": 50, "pachaas": 50, "sau": 100,
    "gyarah": 11, "barah": 12, "terah": 13, "chaudah": 14, "pandrah": 15,
    "pandra": 15, "solah": 16, "satrah": 17, "atharah": 18, "unnis": 19,
    "tees": 30, "chalis": 40, "saath": 60, "sattar": 70, "assi": 80,
    "nabbe": 90,
    "hazaar": 1000, "hajaar": 1000, "hazar": 1000, "hazar": 1000,
}
_NUM = {**_UNITS, **_TENS, **_HINDI}
_HUNDRED = {"hundred", "sau", "hundreds"}
_THOUSAND = {"thousand", "thousands", "k", "hazaar", "hajaar", "hazar"}
_HALF = {"saadhe": 0.5, "sadhe": 0.5, "sava": 0.25, "sawa": 0.25}
_ONE_HALF = {"dedh": 1.5, "derh": 1.5, "dhai": 2.5, "dhai": 2.5, "adhai": 2.5}

_AMOUNT_RE = re.compile(r"^(\d+(?:\.\d+)?)(k|m|lakh|lac|cr)?$")


def number_at(toks: list[str], i: int) -> tuple[int | None, int]:
    """Read a rupee amount starting at ``toks[i]``.

    Returns ``(value, consumed)``. ``value`` is None when no amount starts here.
    Handles digits (``2,000``, ``1.1k``), English number words
    (``forty five hundred``) and Roman-Hindi (``saadhe teen hazaar``),
    including the fractional multipliers ``dedh`` / ``dhai`` / ``saadhe``.
    """
    if i >= len(toks):
        return None, 0
    head = toks[i].replace(",", "")

    m = _AMOUNT_RE.match(head)
    if m:
        base = float(m.group(1))
        scale = {"k": 1_000, "m": 1_000_000, "lakh": 100_000, "lac": 100_000,
                 "cr": 10_000_000}.get(m.group(2) or "", 1)
        return int(round(base * scale)), 1

    # fractional multipliers: "dedh hazaar", "saadhe teen hazaar"
    if head in _ONE_HALF or head in _HALF:
        mult = _ONE_HALF.get(head) or _HALF.get(head)
        if i + 1 < len(toks):
            nxt = toks[i + 1]
            if nxt in _THOUSAND:
                return int(round(mult * 1000)), 2
            if nxt in _HUNDRED:
                return int(round(mult * 100)), 2
            if nxt in _NUM and i + 2 < len(toks) and toks[i + 2] in _THOUSAND:
                return int(round((mult + _NUM[nxt]) * 1000)), 3
        return None, 0

    if head not in _NUM and head not in _HUNDRED and head not in _THOUSAND:
        return None, 0

    total = 0
    current = 0
    seen = False
    j = i
    while j < len(toks):
        t = toks[j]
        if t in _NUM:
            if t in _HINDI and _NUM[t] >= 1000:  # bare "hazaar"
                total += max(current, 1) * _NUM[t]
                current = 0
            else:
                current += _NUM[t]
        elif t in _HUNDRED:
            current = max(current, 1) * 100
        elif t in _THOUSAND:
            total += max(current, 1) * 1000
            current = 0
        else:
            break
        seen = True
        j += 1
        # stop at a word that clearly begins something else
        if j < len(toks) and toks[j] not in _NUM and toks[j] not in _HUNDRED and toks[j] not in _THOUSAND:
            break
    if not seen:
        return None, 0
    value = total + current
    if value <= 0:
        return None, 0
    return value, j - i


# ------------------------------------------------------------------- sizes

_WORD_SIZE = {
    "extra small": "XS", "x small": "XS", "xsmall": "XS",
    "small": "S", "medium": "M", "med": "M", "large": "L",
    "extra large": "XL", "x large": "XL", "xlarge": "XL",
    "double extra large": "XXL", "double xl": "XXL", "xx large": "XXL",
    "2xl": "XXL", "3xl": "XXL", "xxl": "XXL", "xs": "XS", "xl": "XL",
    "s": "S", "m": "M", "l": "L",
}
_LETTER_SIZES = {"XS", "S", "M", "L", "XL", "XXL"}


def size_value(tok: str) -> str | None:
    """Map a single token to a catalogue size, or None."""
    if tok in _WORD_SIZE:
        return _WORD_SIZE[tok]
    if tok in _UNITS and 5 <= _UNITS[tok] <= 11:
        return str(_UNITS[tok])
    if tok.isdigit() and 5 <= int(tok) <= 46:
        return tok
    return None


# ------------------------------------------------------- categories/aliases
# A value may map to several catalogue categories: the belief keeps the set,
# so "shoes" narrows without committing to running shoes vs sneakers.
CATEGORY_ALIASES: dict[str, tuple[str, ...]] = {
    "running shoes": ("running shoes",),
    "runners": ("running shoes",),
    "trainers": ("running shoes", "sneakers"),
    "sneakers": ("sneakers",),
    "sneaker": ("sneakers",),
    "shoes": ("running shoes", "sneakers"),
    "shoe": ("running shoes", "sneakers"),
    "sandals": ("sandals",),
    "sandal": ("sandals",),
    "slides": ("sandals",),
    "slippers": ("sandals",),
    "slipper": ("sandals",),
    "chappals": ("sandals",),
    "flip flops": ("sandals",),
    "floaters": ("sandals",),
    "floater": ("sandals",),
    "jogging": ("running shoes",),
    "t-shirts": ("t-shirts",),
    "t-shirt": ("t-shirts",),
    "tshirt": ("t-shirts",),
    "tshirts": ("t-shirts",),
    "tee": ("t-shirts",),
    "tees": ("t-shirts",),
    "shirts": ("shirts",),
    "shirt": ("shirts",),
    "jeans": ("jeans",),
    "jean": ("jeans",),
    "denim": ("jeans",),
    "dresses": ("dresses",),
    "dress": ("dresses",),
    "kurtas": ("kurtas",),
    "kurta": ("kurtas",),
    "kurti": ("kurtas",),
    "kurtis": ("kurtas",),
    "hoodies": ("hoodies",),
    "hoodie": ("hoodies",),
    "hooded sweatshirt": ("hoodies",),
    "sweatshirt": ("hoodies",),
    "jackets": ("jackets",),
    "jacket": ("jackets",),
    "track pants": ("track pants",),
    "tracks": ("track pants",),
    "trackpants": ("track pants",),
    "joggers": ("track pants",),
    "backpacks": ("backpacks",),
    "backpack": ("backpacks",),
    "bag": ("backpacks",),
    "bags": ("backpacks",),
    "caps": ("caps",),
    "cap": ("caps",),
    "hat": ("caps",),
    "headphones": ("headphones",),
    "headphone": ("headphones",),
    "earphones": ("headphones",),
    "earpods": ("headphones",),
    "ear pods": ("headphones",),
    "airpods": ("headphones",),
    "watches": ("watches",),
    "watch": ("watches",),
    "wallets": ("wallets",),
    "wallet": ("wallets",),
}

COLOUR_ALIASES: dict[str, str] = {
    "grey": "grey", "gray": "grey", "navy": "navy", "tan": "tan",
    "beige": "beige", "maroon": "maroon", "olive": "olive", "gold": "gold",
    "silver": "silver", "black": "black", "white": "white", "blue": "blue",
    "red": "red", "green": "green", "yellow": "yellow", "pink": "pink",
    "brown": "brown", "golden": "gold", "silverish": "silver",
}
# Hindi colour words Indian shoppers use in Roman script.
COLOUR_HINDI: dict[str, str] = {
    "kaala": "black", "kala": "black", "kaali": "black",
    "safed": "white", "safaid": "white", "white": "white",
    "neela": "blue", "nila": "blue", "neeli": "blue",
    "hara": "green", "hari": "green",
    "laal": "red", "lal": "red",
    "peela": "yellow", "pila": "yellow",
    "gulabi": "pink", "bhura": "brown", "brown": "brown",
}

# Two-word forms that must win over their parts ("navy blue" is navy, not blue).
BIGRAMS: dict[tuple[str, str], tuple[str, str]] = {
    ("navy", "blue"): ("colour", "navy"),
    ("olive", "green"): ("colour", "olive"),
    ("light", "blue"): ("colour", "blue"),
    ("dark", "blue"): ("colour", "navy"),
    ("charcoal", "grey"): ("colour", "grey"),
    ("charcoal", "gray"): ("colour", "grey"),
    ("extra", "small"): ("size", "XS"),
    ("extra", "large"): ("size", "XL"),
}

PRICE_CUES = {
    "under", "below", "within", "max", "maximum", "upto", "budget", "around",
    "approximately", "approx", "less", "cheaper", "than", "rupees", "rs",
    "inr", "tak", "ke", "andar", "mein", "me", "till", "below", "up", "kam",
    "se", "ka", "ki",
}
SIZE_CUES = {"size", "uk", "us", "waist", "fit", "foot", "length", "inseam"}

# Words that signal the shopper is revising what they already said.
CORRECTION_CUES = {
    "oops", "sorry", "actually", "wait", "instead", "rather", "no", "nah",
    "make", "correction", "ignore", "scratch", "nevermind", "never", "mind",
    "galat", "nahi", "arre", "matlab",
}

STOPWORDS = {
    "hi", "hello", "hey", "please", "pls", "plz", "show", "me", "i", "want",
    "need", "looking", "for", "a", "an", "the", "some", "any", "have", "do",
    "you", "can", "could", "would", "find", "get", "buy", "is", "are", "of",
    "in", "on", "at", "to", "with", "and", "or", "it", "that", "this", "my",
    "mujhe", "chahiye", "kya", "aapke", "paas", "milega", "mil", "jaye",
    "please", "bhai", "yaar", "sir", "madam", "if", "also", "too", "very",
    "nothing", "something", "flashy", "nice", "good", "best", "new", "like",
    "im", "id", "its", "thats", "whats", "only", "mean", "change",
}


def is_amount_word(tok: str) -> bool:
    return tok in _NUM or tok in _HUNDRED or tok in _THOUSAND or bool(
        _AMOUNT_RE.match(tok.replace(",", ""))
    )
