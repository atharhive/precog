<div align="center">

<img src="docs/banner.svg" alt="PRECOG: speculative execution for commerce" width="100%" />

[![ci](https://github.com/atharhive/precog/actions/workflows/ci.yml/badge.svg)](https://github.com/atharhive/precog/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.9%20%7C%203.10%20%7C%203.12-3776AB?logo=python&logoColor=white)
![dependencies](https://img.shields.io/badge/dependencies-0-2ea043)
![tests](https://img.shields.io/badge/tests-35%20passing-2ea043)
![latency](https://img.shields.io/badge/latency-12%20%C2%B5s%2Fword-57e3c4)
![dev score](https://img.shields.io/badge/AgentX%20dev%20score-41.6%20%2F%2049.8-c8ff4d?labelColor=111111)
![license](https://img.shields.io/badge/license-MIT-3b82f6)

**An anticipatory shopping agent that builds the order before the sentence ends.**

[AgentX: The Agentic Commerce Challenge](https://techfest.org/competitions/agentx) &middot; Techfest, IIT Bombay &times; Rezolve AI &middot; Challenge 1

</div>

---

## The thesis in one paragraph

Every agentic commerce protocol starts after the human finishes typing. ACP, UCP and
AP2 describe feeds, carts, checkout and mandates, and all of them assume the request is
already complete. That leaves a gap of a few hundred milliseconds which nobody owns: the
window in which a good salesperson is already walking to the shelf. PRECOG owns that
window. It resolves intent word by word, commits only when the catalogue leaves exactly
one possible answer, and while the shopper is still speaking it pre-executes the
transaction, so the last word arrives with an order already built and one tap from done.

**Demo film:** [`film/precog-demo.mp4`](film/precog-demo.mp4) (1:51, silent, rebuilt by `film/build.sh`).

## Tech stack

No framework, no SDK, no build step, no model download. Every choice below is doing work.

| layer | what it is | why |
|---|---|---|
| language | **Python 3.9+**, standard library only | the judged path must run on the organisers' interpreter with nothing installed; verified on 3.9, 3.10 and 3.12 in CI |
| set algebra | **1074-bit integers** as bitsets | a catalogue is 134 bytes, so narrowing it is one AND and a popcount instead of a loop over products |
| ranking | IDF-weighted lexical scoring, hand written | the fallback path when the structured parser and the catalogue disagree |
| parsing | streaming lexicon + bigram folding, sticky cues | Indian English and Roman-Hindi money, sizes and synonyms, at 12 microseconds per word |
| decision | optimal stopping under an asymmetric loss | a wrong commit costs about 22 words of earliness, so the policy is derived, not tuned |
| execution | deterministic speculative executor, idempotent branch keys | pre-built transactions with free rollback, and a ledger that proves the cost |
| transport | `urllib`, no client library | three Rezolve Labs calls, one header, one timeout, no dependency tree |
| service | `ThreadingHTTPServer` | the demo has to be one command on a laptop with no venv |
| frontend | **vanilla JS, CSS Grid, no bundler** | three columns, 1074 cells, zero install; the whole page is two static files |
| film | **FFmpeg** concat, zoompan and drawtext | the video is rebuilt from the repo with `film/build.sh` |
| CI | **GitHub Actions** | 35 tests plus the organisers' scorer on every push, across three Python versions |

## What is measured

Run the organisers' own scorer on the public 300-request dev set:

```bash
python3 bench/evaluate.py --agent agent_entry.py
```

| | baseline | PRECOG |
|---|---|---|
| accuracy | 0.527 | **0.967** |
| wrong commits | 0 | **6** |
| earliness | 0.0% | **8.3%** |
| searches per request | 1.53 | **0.48** |
| latency | not reported | **0.012 ms per word** |
| score | 20.0 | **41.6** (published ceiling 49.8) |

The score ceiling is 49.8 and the public leaderboard of every entry we could find sits
between 44.9 and 48.3, because the metric is dominated by one number: a wrong commit
costs a full point, while a word of earliness is worth `0.6 / n`. One mistake costs about
22 words. So the whole competition is really a question about precision, and the honest
answer is that the benchmark is close to saturated.

<details>
<summary>Why the benchmark is not the differentiator (and what is)</summary>

Round 1 and Round 2 share one 100-point scorecard: benchmark 25, technical depth 20,
robustness 15, innovation 15, feasibility and cost 15, presentation 10. If the top twenty
teams land inside a 3-point band on the benchmark, the other 75 points decide the result.
PRECOG is built for those 75: a measured precision/earliness frontier instead of a single
tuned threshold, a formal statement of the commit rule, and a demo where the order is
visibly finished before the shopper is.

</details>

## How it works

```
word --> normalise --> slots --> 1074-bit posterior --> commit policy --> speculative executor
                        |                |                    |                    |
                  Hinglish,        one AND per         singleton plus        stock, ETA, coupon,
                  number words     filter, exact       revision hazard       mandate, rollback
```

<details>
<summary>1. The posterior is a 1074-bit integer</summary>

A catalogue of 1074 products fits in 134 bytes, so a Python `int` is already a set type.
Every field value gets a precomputed bitmask, and narrowing the catalogue is one bitwise
AND plus a popcount. `max_price` uses a binary search over a price-sorted prefix mask, so
a budget change is O(log n) with no product scan. The hot loop costs about 12 microseconds
per word on one CPU core and touches no network, no model and no index server.

Ambiguity is stored rather than resolved early. "shoes" narrows the category to
`{running shoes, sneakers}` and both survive until the catalogue or a later word separates
them. A parser that guesses here is the reason so many entries lose points on late
constraints.

</details>

<details>
<summary>2. The commit rule is optimal stopping, not a threshold</summary>

Per request the score is `0.4 + 0.6 * early/n - 1.0 * wrong - 0.02 * wasted`. Committing
one word earlier is worth `0.6/n`, about 0.045. A wrong commit costs 1.0. Working the two
against each other, committing beats waiting only when the commit is correct about 90% of
the time: `p * (0.4 + 0.6 * e) - (1 - p) > 0.4` gives `p > 0.90` for a typical `e`.

So the policy commits on exactness, never on vibes: a commit happens when the posterior is
a singleton, which is a fact about the catalogue rather than a model score. It then holds
when the freshest slot is one shoppers habitually revise, because a revision can only
rewrite the thing that was just said, and if the product is already pinned without that
slot then fresh words cannot un-pin it.

`docs/policy_sweep.md` has the measured frontier over eight policy settings. The default
is the best point on it.

</details>

<details>
<summary>3. Speculation is pre-execution with free rollback</summary>

Predicting a product is the easy half. The half nobody ships is the transaction: stock
hold, delivery date, coupon, cart, and a payment mandate bounded by the shopper's own
stated limits. PRECOG builds all of it for the surviving candidates, before the answer is
final, and throws the losers away.

That is only sane because the undo is free. Every branch is idempotent, nothing is charged,
and aborting costs a cache invalidation. Fan-out is itself gated: one branch once the
belief is under twelve candidates, three once it is under four. Pre-building a transaction
for one of 1074 products is work for nothing, which is the same commit-or-wait argument
applied to effort instead of answers.

The demo shows the ledger live: branches opened, branches committed, wasted milliseconds,
net latency saved, and implied cost per session.

</details>

<details>
<summary>4. Rezolve Labs capabilities used</summary>

Three, each at a different point in the loop, in `precog/rezolve.py`:

- **Conversational product finder** when the belief is still wide, to seed candidates from
  the sentence so far. It is the only component allowed to reach products the structured
  parser cannot, such as unseen brands or odd transliterations.
- **Semantic product search** as the verifier of last resort when the belief is empty,
  which means the parser and the catalogue disagree.
- **TraceWare commerce claim verification** on price and delivery claims before they are
  shown, so nothing on screen is unsupported by store state.

One adapter, two backends, same signatures. With `REZOLVE_API_KEY` the calls go to the
documented endpoints. Without it they are served locally by an IDF ranker over the
catalogue and a claim checker against store state, and every call is labelled
`backend: local` in `/api/capabilities` so the demo cannot overstate what it is showing.
The judged path itself never touches the network.

</details>

<details>
<summary>5. The browser demo</summary>

```bash
python3 service/app.py            # http://localhost:8000
```

One page, no build step, no framework, no bundler. Left: the utterance and the slots as
they fill. Middle: the posterior as 1074 cells going dark one by one, plus a word timeline
with the commit and the organisers' oracle marked. Right: the speculative orders, each
with its own price, coupon, delivery estimate and mandate, dying in red as candidates
drop. Bottom: the ledger.

`POST /api/score` runs the organisers' scorer in-process and returns the summary, so the
number in the header is never a claim.

</details>

## Install

```bash
git clone https://github.com/atharhive/precog && cd precog
python3 bench/evaluate.py --agent agent_entry.py     # score it, no install
python3 service/app.py                               # run the demo
python3 -m unittest discover -s tests                # 28 tests, 5 ms
```

Python 3.9 or newer. Standard library only. Nothing to pip install, no model download,
no API key needed to score.

## Repository

```
precog/normalize.py   number words, Roman-Hindi, sizes, synonyms
precog/index.py       the catalogue as bitsets and price prefix masks
precog/parser.py      streaming slot parser with sticky cues
precog/policy.py      the commit rule, and the frontier it sits on
precog/agent.py       the class the organisers' harness instantiates
precog/speculate.py   reversible pre-execution and the ledger
precog/rezolve.py     conversational finder, semantic search, TraceWare
precog/session.py     one streaming session, shared by demo and benchmark
service/app.py        zero-dependency HTTP service
web/                  the demo, hand written
bench/                the organisers' starter kit, unmodified
docs/                 architecture note, abstract, policy sweep, demo script
tests/                28 engineering tests
```

## Honest limitations

- Six wrong commits on the dev set, all of them late revisions that arrive after a
  correct commit. They are irreducible without clairvoyance and are the reason the
  frontier is a frontier; the redundancy-gated variant gets to three wrong commits at the
  cost of most of the earliness.
- The parser is a rule system with a curated lexicon. It is fast and auditable, and it is
  not a language model. The cascade hook for the out-of-grammar tail exists in
  `precog/rezolve.py` but the dev set never needs it.
- The demo store is synthetic: stock, delivery and coupons are deterministic hashes over
  the catalogue, chosen so that every run and every test sees the same store.
- The 1,074-product posterior is exact. At ten million products the same design needs an
  inverted index over filter values and falls back to candidate ranking inside the
  surviving posting lists; that is a day of work and is described in the architecture note.

<div align="center"><sub>Built for AgentX, Techfest IIT Bombay 2026-27. Original work, standard library only.</sub></div>
