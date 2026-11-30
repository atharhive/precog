# Submission checklist

Round 1 requires one Google Drive folder containing four things. This is where each one is.

| deliverable | file | status |
|---|---|---|
| Abstract, max 500 words | `docs/ABSTRACT.md` (493 words) | ready |
| 3-minute demo video | `film/precog-demo.mp4` (1:51, silent) | ready, add narration if you can |
| Code repository | `https://github.com/atharhive/precog` | public, 15 signed commits |
| Outputs on the public dev set | `submission/outputs-dev.jsonl` | ready, 300 lines |
| Scorecard on the dev set | `submission/score-dev.txt` | ready, produced by the organisers' script |
| Architecture note, 1 page | `docs/ARCHITECTURE.md` | ready |
| Rezolve Labs capabilities used | `docs/ARCHITECTURE.md` table, `precog/rezolve.py` | ready |

## Before you submit

1. **Register and get the Team ID.** Registration and Round 1 close at 23:59 IST on 30
   November 2026. Only the team leader can submit.
2. **Redeem the Rezolve Labs coupon** and export the key: `export REZOLVE_API_KEY=...`.
   Sign in at `rezolvelabs.com/site` with **the exact email the Techfest invitation was
   sent to**; the gate is by invitation and refuses other domains. If the one-time link
   never arrives, raise a Doubt on the competition portal (the mandated channel) and quote
   the deadline. Until then the adapter serves the same three capabilities from its local
   backend and labels every call `backend: local`, so the live demo still shows all three
   working. `GET /api/capabilities` prints exactly what ran.
3. **Re-record 20 seconds of the live demo** if you want your own voice on it. Everything
   is deterministic, so the numbers match the film exactly.
4. **Pick the demo request in advance.** The first preset is the strongest one: it commits
   at word 9 of 15 and the order is fully built at word 7.
5. **Export the abstract to PDF or DOCX** if the form prefers documents over markdown.

## What to say in the five minutes of Q&A

- Why not an LLM in the loop: 12 microseconds against 700 milliseconds, and because the
  commit decision needs a fact about the catalogue, not a probability about language.
- Why six wrong commits: they are late human revisions that arrive after a correct commit.
  `docs/policy_sweep.md` shows the whole frontier, including the setting that gets to three.
- Why the benchmark is not the pitch: 25 of 100 points, and every serious entry is inside
  three points of every other. The layer underneath is the contribution.
- What breaks at ten million products: the candidate intersection moves to posting lists;
  the commit rule and the executor do not change.
