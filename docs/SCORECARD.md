# Scorecard, row by row

The organisers publish one 100-point scorecard across both rounds. This is what we would
put in front of each row, and where the evidence lives.

| criterion | pts | our evidence | where |
|---|---|---|---|
| Benchmark performance | 25 | 41.6 on the public dev set against a ceiling of 49.8 and a baseline of 20.0. Accuracy 0.967, wrong commits 6, earliness 8.3%, 0.48 searches per request, 12 microseconds per word. | `submission/score-dev.txt`, `submission/outputs-dev.jsonl` |
| Technical depth | 20 | Exact posterior as a 1074-bit integer; commit as optimal stopping under an asymmetric loss with a derived 90% break-even precision; belief width gating the speculative fan-out; reversible branches with an idempotent key. | `docs/ARCHITECTURE.md`, `precog/policy.py`, `precog/speculate.py` |
| Robustness | 15 | Corrections, late constraints and Roman-Hindi are first class: `correction 0.891`, `late_constraint 0.980`, `code_mixed 0.920` accuracy by tag. Eight policy settings measured; the frontier is published rather than hidden. | `docs/policy_sweep.md`, `tests/` |
| Innovation | 15 | The unit of prediction is the transaction, not the product: stock, delivery, coupon and a bounded payment mandate are pre-built and thrown away. Nothing is charged and a mispredict costs a cache invalidation. | `precog/speculate.py`, the live ledger in `web/` |
| Feasibility, cost and scale | 15 | Zero inference cost per word, no model download, no API key needed to score, 45 CPU seconds per million requests. Three Rezolve capabilities used selectively rather than per word. Scale path to ten million products described. | `docs/ARCHITECTURE.md` |
| Presentation and Q&A | 10 | A 1:51 film and a live demo where the jury can watch 1074 candidates fall to one, and where the header number comes from the organisers' own script. | `film/precog-demo.mp4`, `web/` |

## The two numbers we expect to be asked about

**41.6 and not 48.** The gap is six wrong commits, worth 6/300 of a point each in the
aggregate and 1.0 each on their own request. All six are requests where a correct commit
landed before the shopper changed their mind. The redundancy-gated policy in
`docs/policy_sweep.md` reaches three wrong commits at 3.5% earliness, and scores lower.
We report the setting that scores best, and we publish the rest.

**8.3% and not 16.3%.** A naive agent that commits at the first singleton reaches 16.6%,
above the organisers' own filter-based oracle, because product identity sometimes resolves
before every gold filter has been spoken. It also gets 21 commits wrong. The 8.3% is what
survives when a wrong commit is priced at what the scorecard actually charges for it.
