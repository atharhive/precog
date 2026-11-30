# Demo film

`film/precog-demo.mp4`: 1:10, 1600x900, 25 fps, generated narration, captions burned in.
Rebuild with `make film`. Every input is in the repo.

## How it is made

| part | source |
|---|---|
| card scenes | `film/scenes.html`, rendered as stills at 1600x900 |
| live app frames | `web/` in capture mode: `?shot=N` paints the first N events of a request with no timers, so a recorder can step the demo frame by frame instead of racing a `setInterval` |
| repository shot | the public GitHub page |
| narration | eight clips in `film/vo/`, one per beat |
| assembly | `film/build_film.py`: each segment's length is derived from its own narration clip, so picture and sound cannot drift |

```bash
cd film && python3 build_film.py
```

## Beats

| time | caption | picture |
|---|---|---|
| 0:00 | shopping agents wait. salespeople do not. | live app, mid-request |
| 0:09 | one word at a time - every candidate kept | title card |
| 0:17 | 1074 products then one | the capture sequence, one frame per word |
| 0:24 | commit only when one product is left | the rule card |
| 0:34 | the order is pre-built and reversible | branches committing, ledger settling |
| 0:44 | 97% accurate - 12 us per word - 0 model calls | the policy frontier |
| 0:56 | 35 tests - python 3.9 to 3.12 - no dependencies | the repository |
| 1:05 | the order exists before the sentence does | close |

## Re-recording with your own voice

The narration text is in `film/build_film.py` next to each segment. Replace the clips in
`film/vo/` with your own recordings of the same lines, keep the filenames, and rerun the
build. The captions and the timing follow the audio automatically.
