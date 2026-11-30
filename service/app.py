"""HTTP service for the PRECOG demo.

Standard library only: no ASGI server, no framework, no build step. `python3
service/app.py` is the whole deployment story, which matters when the thing on
stage has to be the thing that was benchmarked.

Routes
    GET  /                      the demo
    GET  /api/health            liveness plus engine facts
    GET  /api/catalogue?q=      product rows, for the shelf view
    GET  /api/dev               the 300 public dev requests
    POST /api/play              {text, cap} -> every per-word event, for replay
    POST /api/session           open a live session
    POST /api/session/{id}/word {word} -> one event, for live typing
    POST /api/score             run the official scorer, return the summary
"""
from __future__ import annotations

import json
import mimetypes
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from precog import index as idx                      # noqa: E402
from precog.session import Session                   # noqa: E402

WEB = ROOT / "web"
DEV = ROOT / "bench" / "dev.jsonl"
CAT = ROOT / "bench" / "catalogue.csv"

_sessions: dict[str, Session] = {}
_lock = threading.Lock()
_started = time.time()


def _dev_requests() -> list[dict]:
    if not DEV.exists():
        return []
    return [json.loads(line) for line in DEV.read_text(encoding="utf-8").splitlines() if line.strip()]


def _json(handler: BaseHTTPRequestHandler, obj, code: int = 200) -> None:
    body = json.dumps(obj, ensure_ascii=False).encode()
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def _file(handler: BaseHTTPRequestHandler, path: Path) -> None:
    if not path.exists() or not path.is_file():
        handler.send_error(404, "not found")
        return
    data = path.read_bytes()
    ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
    handler.send_response(200)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-cache")
    handler.end_headers()
    handler.wfile.write(data)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):        # keep the console clean on stage
        if os.environ.get("PRECOG_VERBOSE"):
            super().log_message(fmt, *args)

    # ------------------------------------------------------------------ GET

    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        if p in ("/", "/index.html"):
            return _file(self, WEB / "index.html")
        if p.startswith("/static/"):
            return _file(self, (WEB / "static" / p[len("/static/"):]).resolve())
        if p == "/api/health":
            cat = idx.load(str(CAT))
            from precog.rezolve import Rezolve
            rz = Rezolve().attach(cat.rows)
            return _json(self, {"ok": True, "uptime_s": round(time.time() - _started, 1),
                                "products": cat.n, "sessions": len(_sessions),
                                "python": sys.version.split()[0],
                                "rezolve": {"mode": rz.mode, "configured": rz.enabled,
                                            "capabilities": list(rz.status()["capabilities"])}})
        if p == "/api/ids":
            return _json(self, {"ids": idx.load(str(CAT)).ids})
        if p == "/api/dev":
            return _json(self, {"requests": _dev_requests()})
        if p == "/api/catalogue":
            cat = idx.load(str(CAT))
            q = (parse_qs(u.query).get("q", [""])[0] or "").lower()
            rows = [r for r in cat.rows if not q or q in r["title"].lower()][:40]
            return _json(self, {"rows": rows, "total": cat.n})
        return _json(self, {"error": "not found"}, 404)

    # ----------------------------------------------------------------- POST

    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return _json(self, {"error": "bad json"}, 400)

        if u.path == "/api/play":
            text = str(body.get("text", "")).strip()
            cap = body.get("cap") or None
            s = Session(session_id="replay", budget_cap=cap)
            s.start("replay")
            words = text.split()
            events = [s.feed(w) for w in words]
            final = s.finish()
            return _json(self, {"events": events, "final": final,
                                "oracle": body.get("oracle"),
                                "commit_at": next((e["commit"]["at_word"] for e in events
                                                   if e.get("commit")), None)})

        if u.path == "/api/session":
            sid = f"s{int(time.time() * 1000)}"
            s = Session(session_id=sid, budget_cap=body.get("cap") or None)
            with _lock:
                _sessions[sid] = s
            return _json(self, {"session_id": sid, **s.start(sid)})

        if u.path.startswith("/api/session/") and u.path.endswith("/word"):
            sid = u.path.split("/")[3]
            with _lock:
                s = _sessions.get(sid)
            if not s:
                return _json(self, {"error": "unknown session"}, 404)
            word = str(body.get("word", ""))
            return _json(self, s.feed(word) if word else s.finish())

        if u.path == "/api/capabilities":
            from precog.rezolve import Rezolve
            cat = idx.load(str(CAT))
            rz = Rezolve().attach(cat.rows)
            sentence = str(body.get("text") or
                           "olive jacket size XS under forty five hundred").strip()
            return _json(self, rz.self_check(sentence))

        if u.path == "/api/score":
            return _json(self, _score())

        return _json(self, {"error": "not found"}, 404)


def _score() -> dict:
    """Run the organisers' scorer in-process and return the summary."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("bench_eval", ROOT / "bench" / "evaluate.py")
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(ROOT / "bench"))
    spec.loader.exec_module(mod)
    reqs = _dev_requests()
    results, per_word = mod.run(mod.load_agent(str(ROOT / "agent_entry.py")), reqs)
    summary = mod.summarise(results)
    summary["p50_ms"] = round(1000 * sorted(per_word)[len(per_word) // 2], 3)
    summary["oracle_ceiling"] = round(100 * (0.4 + 0.6 * summary.get("oracle_share", 0)), 2)
    return summary


def main() -> None:
    port = int(os.environ.get("PORT", 8000))
    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"PRECOG on http://localhost:{port}  (catalogue {idx.load(str(CAT)).n} products)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
