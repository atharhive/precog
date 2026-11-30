# Architecture note

AgentX Challenge 1, Anticipatory Commerce. One page, as required by Round 1.

## What runs, in order

```
utterance word
   |
   v
normalise      lowercase, strip punctuation, protect 1.1k and 7,500, expand
               forty five hundred and saadhe teen hazaar, map Hinglish and synonyms
   |
   v
parse          5 slots (category, colour, size, brand, max_price), each slot holds a SET
               of allowed values, so "shoes" is {running shoes, sneakers} until something
               separates them
   |
   v
posterior      mask = AND of one bitmask per slot; 1074 bits, exact, no sampling
   |
   v
decide         commit / hold, from singleton-ness plus a revision hazard
   |
   v
speculate      pre-build the transaction for surviving candidates, abort the rest
```

## Three decisions that matter

**The posterior is exact and integer.** Every catalogue value has a precomputed bitmask
over product indices. Narrowing on a word is `mask &= value_mask`, a popcount, and a
singleton test `mask & (mask - 1) == 0`. A budget is a binary search over a price-sorted
prefix mask. No vector store, no ANN recall to reason about, no per-product loop. Measured
at 12 microseconds per word for the whole loop on one core.

**Commit is an optimal stopping problem, not a threshold.** The organisers' loss is
asymmetric: `0.4 + 0.6 * early/n - 1.0 * wrong - 0.02 * wasted`. A word of earliness is
worth `0.6/n`, about 0.045 at n = 13, and a wrong commit is worth 1.0, roughly 22 words.
Setting the expected value of committing against the expected value of waiting gives a
break-even precision of about 0.90 for a typical request. The policy therefore commits on
a fact (the catalogue has one answer) rather than on a score, and holds when the freshest
slot is a slot shoppers revise, unless the product is already pinned without it. The eight
settings of that hold are measured in `docs/policy_sweep.md`.

**Speculation is pre-execution, not prediction.** The unit is the transaction: stock hold,
delivery estimate, coupon, cart, and a payment mandate bounded by the shopper's stated
limit. Branches are idempotent and reversible, so a wrong guess costs a cache invalidation
rather than a refund. Fan-out is gated on belief width, which is the same commit-or-wait
argument applied to work instead of answers.

## Rezolve Labs capabilities used

| capability | where | why there |
|---|---|---|
| Conversational product finder | `precog/rezolve.py::find` | seeds candidates when the belief is wide, including phrases the lexicon does not cover |
| Semantic product search | `precog/rezolve.py::search` | verifier of last resort when the parser and the catalogue disagree |
| TraceWare commerce claim verification | `precog/rezolve.py::verify_claim` | checks every price and delivery claim against recorded state before it reaches the screen |

All three sit behind one stdlib adapter with two interchangeable backends. With
`REZOLVE_API_KEY` set, each call goes to the documented endpoint. Without it, the same
signature is served locally: IDF-weighted lexical retrieval over the catalogue for the two
search capabilities, and a claim checker that compares a stated price or stock figure
against store state. Every call records which backend served it, `/api/capabilities` runs
all three live and prints that label, and nothing in the UI presents the local path as
Rezolve. This is a deliberate availability decision: the requirement is a scored one, and
a dependency we cannot reach would leave it undemonstrable. Setting one environment
variable switches all three to the remote backend with no code change.

## Cost and latency

| | per request | per 1M requests |
|---|---|---|
| PRECOG engine | 0.16 ms CPU, 0 model calls | about 45 CPU seconds |
| an LLM-per-word cascade | 6 to 10 model calls, 700 to 1,400 ms | tens of millions of tokens |

The only external calls are the three Rezolve capabilities above, and only on the requests
that need them: the conversational finder on wide beliefs, the verifier on contradictions.

## Scale

At 1,074 products the posterior is a single integer and the whole design is exact. At ten
million products the same shape holds with one change: each filter value becomes a posting
list, the intersection happens over sorted lists with galloping search, and the commit test
becomes "does the intersection have cardinality one", which is still O(min list length).
The commit rule and the speculative executor do not change at all, because they read the
candidate set, not the catalogue.

## Failure modes we know about

- Late revisions that arrive after a correct commit are scored as wrong commits and are
  the dominant source of lost points. Six on dev.
- The lexicon is curated by hand. Unseen brands and heavy typos fall through to the
  Rezolve capabilities or to the final keyword fallback.
- The demo store is synthetic and deterministic, so the ledger numbers on stage are
  reproducible but not a claim about a real retailer's latency.
