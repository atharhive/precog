"""Engineering tests for the PRECOG engine.

Run with:  python3 -m unittest discover -s tests -v

These are not a benchmark. The benchmark is the organisers' evaluate.py, and it
is run separately in CI. These tests pin the behaviour the benchmark cannot
explain: that "forty five hundred" is 4500 and not 100, that "I'm" is not a size
M, and that aborting a speculative branch never charges anyone.
"""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from precog import index as idx
from precog import normalize as nz
from precog.agent import Agent
from precog.parser import Parser
from precog.policy import Policy
from precog.speculate import Executor, Store


class T:
    def search(self, *a, **k):
        return []

    def record_search(self, n=1):
        return None


CAT = idx.load(str(ROOT / "bench" / "catalogue.csv"))


class Normalise(unittest.TestCase):
    def test_strips_trailing_punctuation(self):
        self.assertEqual(nz.clean("Pacevo,"), "pacevo")
        self.assertEqual(nz.clean("XXL."), "xxl")
        self.assertEqual(nz.clean("\u20b93,000"), "3000")

    def test_keeps_decimals(self):
        self.assertEqual(nz.clean("0.8k"), "0.8k")
        self.assertEqual(nz.clean("1.1k"), "1.1k")

    def test_contractions_do_not_become_sizes(self):
        self.assertEqual(nz.clean("I'm"), "im")
        self.assertEqual(nz.clean("I'd"), "id")

    def test_number_words(self):
        self.assertEqual(nz.number_at(["forty", "five", "hundred"], 0), (4500, 3))
        self.assertEqual(nz.number_at(["seven", "hundred"], 0), (700, 2))
        self.assertEqual(nz.number_at(["one", "thousand", "five", "hundred"], 0), (1500, 4))

    def test_roman_hindi_money(self):
        self.assertEqual(nz.number_at(["saadhe", "teen", "hazaar"], 0), (3500, 3))
        self.assertEqual(nz.number_at(["dedh", "hazaar"], 0), (1500, 2))
        self.assertEqual(nz.number_at(["pandrah", "sau"], 0), (1500, 2))

    def test_digit_forms(self):
        self.assertEqual(nz.number_at(["7500"], 0), (7500, 1))
        self.assertEqual(nz.number_at(["0.8k"], 0), (800, 1))

    def test_sizes(self):
        self.assertEqual(nz.size_value("2xl"), "XXL")
        self.assertEqual(nz.size_value("extra"), None)
        self.assertEqual(nz.size_value("eight"), "8")
        self.assertEqual(nz.size_value("medium"), "M")


class Parsing(unittest.TestCase):
    def parse(self, text):
        p = Parser(CAT)
        for w in text.split():
            p.feed(w)
        return p.filters()

    def test_full_request(self):
        f = self.parse("hi, I want Loomsy navy blue casual sneakers within forty five hundred, size 7 if you have it")
        self.assertEqual(f["brand"], "loomsy")
        self.assertEqual(f["colour"], "navy")       # not blue
        self.assertEqual(f["category"], "sneakers")
        self.assertEqual(f["max_price"], 4500)
        self.assertEqual(f["size"], "7")

    def test_correction_wins(self):
        f = self.parse("show me maroon size M, oops, XS Tanaro kurta max 1500 for a wedding")
        self.assertEqual(f["size"], "XS")
        self.assertEqual(f["colour"], "maroon")

    def test_ambiguity_is_kept(self):
        f = self.parse("need some shoes")
        self.assertEqual(f["category"], ["running shoes", "sneakers"])

    def test_hinglish(self):
        f = self.parse("mujhe like kaala Urbanyx jacket budget saadhe teen hazaar, M size milega?")
        self.assertEqual(f["colour"], "black")
        self.assertEqual(f["max_price"], 3500)
        self.assertEqual(f["size"], "M")

    def test_waist_lookback(self):
        f = self.parse("get me Northweft waist 36 denims in black")
        self.assertEqual(f["size"], "36")
        self.assertEqual(f["category"], "jeans")

    def test_price_after_cue_only(self):
        f = self.parse("show me olive Urbanyx size 6 UK slides")
        self.assertNotIn("max_price", f)
        self.assertEqual(f["size"], "6")

    def test_double_xl(self):
        f = self.parse("hi, I want pink shirt from Tanaro, max 900 rupees, double XL need it this week")
        self.assertEqual(f["size"], "XXL")


class Belief(unittest.TestCase):
    def test_mask_narrows_monotonically(self):
        p = Parser(CAT)
        sizes = []
        for w in "get me olive size XS uh jacket by Urbanyx".split():
            p.feed(w)
            sizes.append(p.mask().bit_count())
        self.assertEqual(sizes, sorted(sizes, reverse=True))
        self.assertEqual(sizes[-1], 1)

    def test_price_mask_is_inclusive(self):
        m = CAT.price_mask(4500)
        self.assertTrue(all(int(CAT.rows[i]["price"]) <= 4500
                            for i in range(CAT.n) if (m >> i) & 1))
        self.assertLess(m.bit_count(), CAT.n)


class Decision(unittest.TestCase):
    def test_waits_when_ambiguous(self):
        a = Agent(T())
        a.start("t")
        out = None
        for w in "show me some shoes".split():
            out = a.observe(w)
        self.assertIsNone(out)

    def test_commits_on_singleton(self):
        a = Agent(T())
        a.start("t")
        out = None
        for w in "get me olive size XS jacket by Urbanyx".split():
            out = a.observe(w)
        self.assertIsNotNone(out)
        self.assertEqual(out["commit"], "P0734")

    def test_slot_in_block_list_holds(self):
        p = Policy()
        pid, reason = p.decide(mask=0b1, slots={"a": 1, "size": 1}, correction_age=9,
                               last_slot="size", t=5, committed=None, freshest="size")
        self.assertIsNone(pid)
        self.assertEqual(reason, "freshest_blocked")

    def test_redundancy_unblocks(self):
        p = Policy()
        pid, reason = p.decide(mask=0b1, slots={"a": 1, "size": 1}, correction_age=9,
                               last_slot="size", t=5, committed=None, freshest="size",
                               redundant_last=True)
        self.assertIsNotNone(pid)
        self.assertEqual(reason, "unique_in_catalogue")


class Speculation(unittest.TestCase):
    def setUp(self):
        self.store = Store(CAT.rows, pin="400001")
        self.ex = Executor(self.store)

    def test_same_branch_is_idempotent(self):
        a = self.ex.speculate("P0001", word=3)
        b = self.ex.speculate("P0001", word=4)
        self.assertIs(a, b)
        self.assertEqual(self.ex.ledger["speculated"], 1)

    def test_abort_is_counted_and_free(self):
        b = self.ex.speculate("P0001", word=3)
        self.ex.abort(b.branch_id, "candidate dropped")
        self.assertEqual(self.ex.ledger["aborted"], 1)
        self.assertNotIn(b.branch_id, self.ex.open)
        self.assertEqual(self.ex.ledger["wasted_inr"], 0.0)

    def test_commit_removes_from_open(self):
        b = self.ex.speculate("P0002", word=5)
        done = self.ex.commit(b.branch_id)
        self.assertEqual(done.status, "committed")
        self.assertEqual(self.ex.open, {})

    def test_mandate_cap_is_checked_not_ignored(self):
        cheap = self.ex.speculate("P0003", word=2, cap=9000)
        self.assertTrue(cheap.within_mandate)
        tight = self.ex.speculate("P0003", word=2, cap=1)
        self.assertFalse(tight.within_mandate)

    def test_capacity_is_bounded(self):
        for pid in ("P0001", "P0002", "P0003", "P0004", "P0005"):
            self.ex.speculate(pid, word=1)
        self.assertLessEqual(len(self.ex.open), self.ex.max_open)

    def test_totals_are_arithmetic(self):
        b = self.ex.speculate("P0001", word=1)
        self.assertEqual(b.total, b.price * b.qty - b.discount + b.shipping)


class RezolveAdapter(unittest.TestCase):
    """The required capabilities must answer even before the coupon arrives,
    and must never claim to be the remote API when they are not."""

    def setUp(self):
        from precog.rezolve import Rezolve
        self.rz = Rezolve(key="", rows=CAT.rows)

    def test_local_mode_is_labelled(self):
        hits = self.rz.find("olive jacket size XS under forty five hundred", k=3)
        self.assertTrue(hits)
        self.assertEqual(self.rz.calls[-1].backend, "local")
        self.assertEqual(self.rz.mode, "local-standin")

    def test_local_search_respects_filters(self):
        hits = self.rz.search("jacket", {"colour": "olive"}, k=5)
        self.assertTrue(all(h["colour"] == "olive" for h in hits))

    def test_traceware_flags_an_unsupported_price(self):
        out = self.rz.verify_claim("This is Rs 1111 today.", {"price": 1899})
        self.assertEqual(out["decision"], "unsupported")
        self.assertTrue(out["evidence"])

    def test_traceware_accepts_a_supported_claim(self):
        out = self.rz.verify_claim("This is Rs 1899 and 4 left in stock.",
                                   {"price": 1899, "stock": 4})
        self.assertEqual(out["decision"], "supported")

    def test_auth_header_is_x_api_key(self):
        from precog.rezolve import Rezolve
        h = Rezolve(key="rzlb_test").headers()
        self.assertIn("X-API-KEY", h)
        self.assertNotIn("Authorization", h)

    def test_no_key_means_no_network_attempt(self):
        self.assertFalse(self.rz.enabled)
        self.assertEqual(self.rz._post("/x", {}, "n"), None)

    def test_self_check_reports_all_three(self):
        out = self.rz.self_check("navy running shoes size 9")
        self.assertEqual(out["mode"], "local-standin")
        self.assertIn("conversation_search", out)
        self.assertIn("semantic_search", out)
        self.assertIn("traceware", out)


class EndToEnd(unittest.TestCase):
    def test_finish_is_always_a_product(self):
        a = Agent(T())
        a.start("t")
        for w in "hello there".split():
            a.observe(w)
        pid = a.finish()
        self.assertIn(pid, CAT.index_of)

    def test_commit_is_never_a_wrong_product_on_known_example(self):
        a = Agent(T())
        a.start("t")
        for w in "get me olive size XS uh jacket by Urbanyx, for under forty five hundred please".split():
            a.observe(w)
        self.assertEqual(a.finish(), "P0734")


if __name__ == "__main__":
    unittest.main()
