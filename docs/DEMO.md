# Demo film

`film/precog-demo.mp4` is 1:51, silent, 1600x900, and built entirely from the repo:
`film/scenes.html` renders the cards, `web/` produces the live frames, and
`film/build.sh` assembles the clips with ffmpeg. Rebuild it with:

```bash
cd film && ./build.sh
```

## Shot list

| time | shot | what it is |
|---|---|---|
| 0:00 | title | PRECOG, Techfest x Rezolve AI, Challenge 1 |
| 0:08 | the gap | ACP, UCP and AP2 all start after the sentence ends |
| 0:21 | live, mid-stream | 1074 candidates falling, branches pre-built, ledger moving |
| 0:34 | live, committed | one product left, order committed, six words early |
| 0:46 | the machine | parse, posterior, decide, speculate |
| 0:59 | the rule | the loss function, and the 90% break-even precision |
| 1:11 | the frontier | eight policies, published |
| 1:23 | the ledger | 12 branches, 1 committed, 0.2 ms wasted, 980 ms saved |
| 1:32 | what we do not claim | six wrong commits, stated plainly |
| 1:44 | close | the order exists before the sentence does |

## Narration, if you record a voice track

Record this over the film, then `ffmpeg -i precog-demo.mp4 -i voice.wav -c:v copy -c:a aac -shortest out.mp4`.

> Shopping agents wait for you to stop talking. A good salesperson does not. They are already
> walking to the shelf halfway through the sentence.
>
> Every commerce protocol shipped so far, ACP, UCP, AP2, begins after the request is complete.
> That leaves a gap of a few hundred milliseconds, and nobody owns it.
>
> This is PRECOG. It reads the request one word at a time and keeps every product the words
> still allow. One thousand and seventy four, then a hundred and twenty eight, then twenty
> nine, then one.
>
> The belief is a single integer. Every catalogue value is a bitmask, so narrowing it costs one
> AND instruction. Twelve microseconds per word, on a laptop, with no model call.
>
> It commits on a fact, not a feeling: when the catalogue has exactly one answer left. The loss
> punishes a wrong commit twenty two times harder than it rewards a word of earliness, so the
> break even precision is about ninety percent.
>
> And while you are still speaking, it has already built the order. Stock held, delivery dated,
> coupon applied, payment mandate bounded by your own budget. If it guessed wrong, the branch
> is dropped for a fraction of a millisecond. Twelve branches opened, one committed, zero
> charged.
>
> On the organisers' scorer: ninety seven percent accuracy, eight percent of the request early,
> six wrong commits, and we publish all eight policy settings that trade those against each
> other.
>
> The benchmark ceiling is forty nine point eight and the serious entries are all inside three
> points of each other. The benchmark is not the differentiator. The layer underneath it is.
>
> The order exists before the sentence does.

## Re-recording the live segment

```bash
python3 service/app.py          # http://localhost:8000
```

Click the first preset and screen-record 0:00 to 0:20 of it. The engine is deterministic, so
the branch ids, prices and ledger numbers are identical on every run.
