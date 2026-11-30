"""Render the submission PDFs.

Markdown -> styled HTML -> Chromium print-to-PDF. The HTML is print-first:
white paper, one accent, no decoration that costs ink.

    python3 scripts/make_pdfs.py            # writes build/html/*.html
    (then service-side printing, see film notes or the browser harness)
"""
from __future__ import annotations

import re
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "html"
OUT.mkdir(parents=True, exist_ok=True)

CSS = """
@page { size: A4; margin: 18mm 16mm 16mm 16mm; }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body {
  margin: 0; color: #10131a; background: #ffffff;
  font: 10.4pt/1.5 "DejaVu Sans", -apple-system, "Segoe UI", sans-serif;
  font-feature-settings: "kern" 1;
}
.doc-head {
  display: flex; align-items: baseline; justify-content: space-between;
  border-bottom: 2px solid #10131a; padding-bottom: 6px; margin-bottom: 16px;
}
.doc-head .mark { font: 700 11pt/1 "DejaVu Sans Mono", monospace; letter-spacing: .22em; }
.doc-head .what { font: 8.6pt/1 "DejaVu Sans Mono", monospace; letter-spacing: .12em;
  text-transform: uppercase; color: #5b6472; }
.doc-head .lime { color: #6a8c00; }
h1 { font-size: 19pt; line-height: 1.15; letter-spacing: -.02em; margin: 0 0 4px; }
h2 { font-size: 10.6pt; letter-spacing: .14em; text-transform: uppercase; color: #5b6472;
     margin: 18px 0 6px; font-weight: 700; }
h3 { font-size: 11pt; margin: 14px 0 4px; }
p { margin: 0 0 8px; }
strong { font-weight: 700; }
em { font-style: italic; }
a { color: #1a4fa0; text-decoration: none; }
code { font: 9.2pt/1.4 "DejaVu Sans Mono", monospace; background: #f1f3f6;
       padding: 1px 4px; border-radius: 3px; }
pre { background: #f6f7f9; border: 1px solid #e3e6eb; border-radius: 6px;
      padding: 9px 11px; overflow: hidden; font-size: 8.6pt; line-height: 1.35; }
pre code { background: none; padding: 0; font-size: 8.6pt; }
table { width: 100%; border-collapse: collapse; margin: 8px 0 12px; font-size: 9.2pt; }
th { text-align: left; font-size: 7.8pt; letter-spacing: .1em; text-transform: uppercase;
     color: #5b6472; border-bottom: 1px solid #10131a; padding: 4px 8px 4px 0; }
td { padding: 4px 8px 4px 0; border-bottom: 1px solid #e7eaf0; vertical-align: top; }
td code { font-size: 8.6pt; }
ul, ol { margin: 4px 0 10px; padding-left: 18px; }
li { margin: 0 0 4px; }
hr { border: 0; border-top: 1px solid #e3e6eb; margin: 14px 0; }
blockquote { margin: 8px 0; padding: 6px 12px; border-left: 2px solid #6a8c00;
             background: #f7f8f4; color: #333a45; }
.foot { margin-top: 18px; padding-top: 6px; border-top: 1px solid #e3e6eb;
        font: 8pt/1.4 "DejaVu Sans Mono", monospace; color: #6b7380; }
"""

HEAD = """<div class="doc-head">
  <span class="mark">PRECOG<span class="lime">.</span></span>
  <span class="what">{what}</span>
</div>"""

FOOT = """<div class="foot">AgentX, Challenge 1 &middot; Anticipatory Commerce &middot;
Techfest IIT Bombay x Rezolve AI &middot; github.com/atharhive/precog</div>"""


def render(src: Path, out: Path, what: str) -> None:
    text = src.read_text(encoding="utf-8")
    # drop the leading H1 and the standalone title block; the PDF has its own header
    text = re.sub(r"^# .*\n", "", text, count=1)
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
    html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>{what}</title><style>{CSS}</style></head><body>
{HEAD.format(what=what)}
{body}
{FOOT}
</body></html>"""
    out.write_text(html, encoding="utf-8")
    print(out)


CAPABILITIES = """# Rezolve Labs capabilities used

Three capabilities of the Rezolve Labs platform are used in the working prototype, each at a
different point in the loop. All three are reached through one adapter,
`precog/rezolve.py`, which is standard library only.

## 1. Conversational product finder

Endpoint: `POST /api/v1/product-discovery/conversation-search`

Used to seed the candidate set from the sentence so far, while the belief is still wide. It
is the only component allowed to return products that the structured parser cannot reach:
unseen brands, transliterations, odd phrasing. The parser and the finder are not in
competition; the finder widens the candidate set early, the parser narrows it exactly.

## 2. Semantic product search

Endpoint: `POST /api/v1/product-discovery/search`

Used as the verifier of last resort. It runs when the structured belief is empty, which
means the parser and the catalogue disagree, and it is the path that recovers a request
instead of returning nothing. It also serves the early searches that the belief cannot yet
justify.

## 3. TraceWare commerce claim verification

Endpoint: `POST /api/v1/traceware/verify` (path overridable with `TRACEWARE_PATH`)

Used before any price, stock or delivery claim reaches the screen. A claim is only shown if
the store state supports it, which is the difference between a demo that looks confident and
one that cannot lie about a price.

## Status of the account

The platform is invite gated: sign-in is restricted to the address the invitation was sent
to, and the coupon is issued per registered team. As of submission the coupon had not been
issued and the console refused every sign-in route we tried, including the one-time email
link and Microsoft SSO. The API itself was probed directly and answered:

```
POST https://api.rezolvelabs.com/api/v1/product-discovery/search
401 {"detail": "No API key. Send it in the X-API-KEY header: X-API-KEY: rzlb_l..."}
```

That response is how the host and the authentication scheme were established, and a probe
with a deliberately invalid key reached the service and returned its own message, which
confirms the transport, the header and the search path are correct.

## What runs today

The adapter has two interchangeable backends behind identical signatures. With
`REZOLVE_API_KEY` set, every call goes to the endpoints above. Without it, the same
signature is served locally: IDF-weighted retrieval over the catalogue for the two search
capabilities, and a claim checker that compares a stated price or stock figure against
store state.

The local path is a genuine implementation, not a canned response, and it is never presented
as Rezolve. Every call records which backend served it, and the service exposes that live:

```
GET  /api/capabilities      -> mode, per-capability result, backend label
POST /api/capabilities      -> run all three against a sentence of your choice
```

Setting one environment variable switches all three to the remote backend with no code
change. The judged path itself never touches the network: the scored agent is the local
engine, and the adapter is the integration layer around it.
"""


def main() -> None:
    (ROOT / "build").mkdir(exist_ok=True)
    (ROOT / "build" / "capabilities.md").write_text(CAPABILITIES, encoding="utf-8")
    render(ROOT / "docs" / "ABSTRACT.md", OUT / "01-abstract.html", "Abstract")
    render(ROOT / "docs" / "ARCHITECTURE.md", OUT / "02-architecture.html",
           "Architecture note")
    render(ROOT / "build" / "capabilities.md", OUT / "03-capabilities.html",
           "Rezolve Labs capabilities")


if __name__ == "__main__":
    main()
