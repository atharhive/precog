# Abstract

**PRECOG: speculative execution for commerce.**
AgentX, Challenge 1, Anticipatory Commerce. Techfest IIT Bombay x Rezolve AI, 2026-27.

Shopping agents wait for the sentence to end and then search. A good salesperson does not:
they are already walking to the shelf halfway through "black running shoes, size nine,
under two thousand". The difference is not a better search box. It is a decision about
when a guess is safe to act on, and an order that is already built when the words arrive.

**Impact.** The gap between intent and transaction is the last latency in agentic
commerce. ACP, UCP and AP2 specify feeds, carts, checkout and mandates, and all begin after
the shopper finishes typing. PRECOG owns the window before that. On the 300-request dev set
it resolves the target with 96.7% accuracy, commits 8.3% of the request early, and runs at
12 microseconds per word on one core with no model call in the hot loop.

**Cost.** Zero inference cost per word: the loop is integer bitwise work over a 1074-bit
posterior, so a million requests cost about 45 CPU seconds. The only external calls are
three Rezolve Labs capabilities, used selectively. The conversational product finder seeds
candidates when the belief is wide, semantic search verifies when the parser and catalogue
disagree, and TraceWare checks every price and delivery claim before it reaches the screen.

**Innovation.** Two things. First, the commit decision is stated as optimal stopping under
an asymmetric loss rather than a confidence threshold: one wrong commit costs about 22
words of earliness, which puts the break-even precision near 0.90, so the agent commits on
a fact about the catalogue (exactly one product matches) and holds only when the freshest
slot is one shoppers habitually revise. Second, the unit of prediction is the transaction,
not the product. While the shopper is still speaking, PRECOG pre-executes stock holds,
delivery estimates, coupons and a bounded payment mandate for the surviving candidates,
and throws the losers away. Speculation is only cheap when the undo is free, and here it
is: branches are idempotent, nothing is charged, and a mispredict costs a cache
invalidation.

**Build.** Python 3.9, standard library only, no model download and no API key needed to
score: a streaming parser with a curated lexicon for Indian English and Roman-Hindi, an
exact posterior over bitmasks, a measured frontier of eight policy settings, a reversible
speculative executor with a live ledger, and a hand-written demo that streams 1074
candidates down to one in front of the jury. The demo runs the engine the scorer runs.

**Honest reading.** The benchmark is close to saturated: the published ceiling is 49.8 and
every serious public entry sits between 44.9 and 48.3, because the metric punishes a single
mistake more than it rewards a dozen good guesses. We report 41.6 with six wrong commits, all late human
revisions that arrive after a correct commit, and we publish the frontier that trades those
six for earliness. The differentiation is not a parser. It is the layer underneath:
pre-execution, rollback, and a cost structure that survives deployment.
