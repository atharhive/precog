/* PRECOG demo client.
   Deliberately dependency-free: fetch, DOM, and one BigInt. The visual is the
   engine's own state, so nothing here computes a belief it was not given. */

const $ = (id) => document.getElementById(id);
const SPEED = 260;

const PRESETS = [
  { text: "get me olive size XS uh jacket by Urbanyx, for under forty five hundred please", earliest: 9 },
  { text: "can you find me 2XL olive jacket budget twenty five hundred for a wedding", earliest: 6 },
  { text: "show me maroon size M, oops, XS Tanaro kurta max 1500 for a wedding", earliest: 9 },
  { text: "mujhe like kaala Urbanyx jacket budget saadhe teen hazaar, M size milega?", earliest: 11 },
];

const QS = new URLSearchParams(location.search);
const SHOT = QS.get("shot");          // capture mode: paint the first N events, no timers
const SHOT_TEXT = QS.get("text");

let TOTAL = 1074;
let ID_INDEX = {};
let gridCells = [];
let branchState = new Map();   // branch_id -> { el, status }
let timer = null;
let running = false;

/* ------------------------------------------------------------------ setup */

async function boot() {
  try {
    const h = await fetch("/api/health").then((r) => r.json());
    TOTAL = h.products;
    $("f-products").textContent = TOTAL;
  } catch (e) { /* offline shell */ }

  try {
    const ids = await fetch("/api/ids").then((r) => r.json());
    (ids.ids || []).forEach((pid, i) => (ID_INDEX[pid] = i));
  } catch (e) { /* grid still works without speculation marks */ }
  buildGrid(TOTAL);
  buildPresets();
  verify();
  $("run").addEventListener("click", () => run($("input").value.trim()));
  $("input").addEventListener("keydown", (e) => { if (e.key === "Enter") run($("input").value.trim()); });
  $("score-btn").addEventListener("click", score);

  // capture mode exists so the film can be assembled frame by frame without
  // racing a setInterval; it paints exactly the first N events and stops.
  if (SHOT !== null && SHOT_TEXT) runShot(SHOT_TEXT, Number(SHOT) || 0);
}

async function loadShot(text) {
  const data = await fetch("/api/play", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ text }),
  }).then((r) => r.json());
  window.__data = data;
  window.__paintTo(0);
  return data.events.length;
}

// repaint to the first n events without reloading the page, so a recorder can
// step the demo at its own pace and capture true intermediate states
window.__paintTo = (n) => {
  const data = window.__data;
  if (!data) return;
  reset();
  buildTimeline(data.events.length, null);
  for (const ev of data.events.slice(0, n)) paint(ev);
  if (n >= data.events.length) settle(data);
  document.body.dataset.ready = "1";
};

window.__loadShot = loadShot;

async function runShot(text, n) {
  const data = await fetch("/api/play", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ text }),
  }).then((r) => r.json());
  reset();
  const events = data.events || [];
  buildTimeline(events.length, null);
  $("f-latency").textContent = (events.length
    ? events.reduce((a, e) => a + e.latency_ms, 0) / events.length : 0).toFixed(2);
  for (const ev of events.slice(0, n)) paint(ev);
  if (n >= events.length) settle(data);
  document.body.dataset.ready = "1";
}

function buildGrid(n) {
  const g = $("grid");
  g.innerHTML = "";
  gridCells = new Array(n);
  const frag = document.createDocumentFragment();
  for (let i = 0; i < n; i++) {
    const cell = document.createElement("i");
    gridCells[i] = cell;
    frag.appendChild(cell);
  }
  g.appendChild(frag);
}

function buildPresets() {
  const box = $("presets");
  PRESETS.forEach((p) => {
    const b = document.createElement("button");
    b.textContent = p.text.length > 46 ? p.text.slice(0, 44) + "…" : p.text;
    b.title = p.text;
    b.addEventListener("click", () => run(p.text, p.earliest));
    box.appendChild(b);
  });
}

/* -------------------------------------------------------------------- run */

async function run(text, earliest) {
  if (!text || running) return;
  running = true;
  $("run").disabled = true;
  reset();
  $("input").value = text;

  let data;
  try {
    data = await fetch("/api/play", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ text, oracle: earliest ?? null }),
    }).then((r) => r.json());
  } catch (e) {
    $("decision-text").textContent = "service unreachable — start service/app.py";
    running = false; $("run").disabled = false; return;
  }

  const events = data.events || [];
  $("f-latency").textContent = (events.length
    ? events.reduce((a, e) => a + e.latency_ms, 0) / events.length : 0).toFixed(2);
  buildTimeline(events.length, earliest ?? data.oracle);

  let i = 0;
  timer = setInterval(() => {
    if (i >= events.length) {
      clearInterval(timer);
      settle(data);
      return;
    }
    paint(events[i]);
    i++;
  }, SPEED);
}

function reset() {
  if (timer) clearInterval(timer);
  branchState.forEach((b) => b.el.remove());
  branchState = new Map();
  $("utterance").innerHTML = "";
  $("timeline").innerHTML = "";
  $("branches").innerHTML = '<div class="empty">Nothing pre-built yet.<br /><span>Branches appear the moment a candidate survives.</span></div>';
  document.querySelectorAll(".slot").forEach((s) => {
    s.className = "slot"; s.querySelector("span").textContent = "—";
  });
  gridCells.forEach((c) => (c.className = ""));
  $("candidates").textContent = TOTAL;
  $("bar").style.width = "100%";
  $("pos").textContent = `word 0 of 0`;
  $("decision").className = "decision";
  $("decision-text").textContent = "streaming";
  ["l-spec", "l-hit", "l-abort"].forEach((k) => ($(k).textContent = "0"));
  $("l-rate").textContent = "–"; $("l-waste").textContent = "0 ms";
  $("l-net").textContent = "0 ms"; $("l-cost").textContent = "₹0.0000";
  $("open-count").textContent = "0 open";
}

/* ------------------------------------------------------------------ paint */

function paint(ev) {
  const utt = $("utterance");
  utt.querySelectorAll(".w.now").forEach((n) => n.classList.remove("now"));

  const w = document.createElement("span");
  w.className = "w live now";
  w.textContent = ev.word + " ";
  if (ev.updates.some((u) => u.correction)) w.classList.add("rev");
  utt.appendChild(w);
  utt.appendChild(caret());
  while (utt.scrollHeight > utt.clientHeight + 6 && utt.firstChild) utt.removeChild(utt.firstChild);

  $("pos").textContent = `word ${ev.t} of ${ev.t + Math.max(0, 0)}`;

  // slots
  Object.entries(ev.slots || {}).forEach(([k, v]) => {
    const el = document.querySelector(`.slot[data-slot="${k}"]`);
    if (!el) return;
    const label = (v.values || []).join(" / ");
    const prev = el.querySelector("span").textContent;
    if (prev !== label) {
      el.querySelector("span").textContent = label;
      el.classList.add("on", "pop");
      setTimeout(() => el.classList.remove("pop"), 340);
      if (v.corrections) el.classList.add("rev");
    }
  });

  // posterior
  $("candidates").textContent = ev.candidates;
  $("bar").style.width = Math.max(1.5, (ev.candidates / TOTAL) * 100) + "%";
  $("candidates").classList.toggle("glow", ev.candidates <= 3);
  paintGrid(ev.mask_hex, ev.candidates, ev.branches);

  // decision
  const d = $("decision");
  const text = describe(ev.decision);
  d.className = "decision " + (ev.commit ? "commit" : ev.decision === "unique_in_catalogue" ? "commit" : isHold(ev.decision) ? "hold" : "wait");
  $("decision-text").textContent = text;

  paintBranches(ev);
  paintLedger(ev.ledger);
  const tick = $("timeline").children[ev.t - 1];
  if (tick) tick.classList.add("on");
}

function caret() {
  const c = document.createElement("span");
  c.className = "caret";
  return c;
}

function paintGrid(hex, alive, branches) {
  if (!hex) return;
  const m = BigInt("0x" + hex);
  const spec = new Set((branches || []).map((b) => b.product_id));
  for (let i = 0; i < gridCells.length; i++) {
    const bit = (m >> BigInt(i)) & 1n;
    const c = gridCells[i];
    c.className = bit ? "alive" : "";
  }
  // mark speculated branches by their position in the catalogue order
  spec.forEach((pid) => {
    const idx = ID_INDEX[pid];
    if (idx !== undefined && gridCells[idx]) gridCells[idx].className = "spec";
  });
}

function paintBranches(ev) {
  const box = $("branches");
  const live = new Map((ev.branches || []).map((b) => [b.branch_id, b]));
  $("open-count").textContent = `${live.size} open`;

  // anything that vanished is a dead branch
  branchState.forEach((rec, id) => {
    if (!live.has(id) && rec.status === "speculative") {
      rec.status = "aborted";
      rec.el.classList.add("aborted");
      const st = rec.el.querySelector(".b-state");
      if (st) st.textContent = "aborted";
    }
  });

  live.forEach((b, id) => {
    let rec = branchState.get(id);
    if (!rec) {
      if (!box.querySelector(".branch") && box.querySelector(".empty")) box.innerHTML = "";
      const el = renderBranch(b);
      box.appendChild(el);
      rec = { el, status: "speculative" };
      branchState.set(id, rec);
      while (box.children.length > 4) box.removeChild(box.firstChild);
    } else if (ev.commit && ev.commit.order && ev.commit.order.branch_id === id) {
      rec.status = "committed";
      rec.el.classList.add("committed");
      const st = rec.el.querySelector(".b-state");
      if (st) st.textContent = "committed";
    }
  });

  if (ev.commit && ev.commit.order) {
    const rec = branchState.get(ev.commit.order.branch_id);
    if (rec) {
      box.prepend(rec.el);              // the winner always goes to the top
      rec.status = "committed";
      rec.el.classList.add("committed");
      const st = rec.el.querySelector(".b-state");
      if (st) st.textContent = "committed";
    }
  }
}

function renderBranch(b) {
  const el = document.createElement("div");
  el.className = "branch";
  el.innerHTML = `
    <div class="b-top">
      <span class="b-id">${b.product_id} · built at word ${b.built_at_word}</span>
      <span class="b-state">speculative</span>
    </div>
    <div class="b-title">${escapeHtml(b.title)}</div>
    <div class="b-rows">
      <span>price</span><b>₹${b.price.toLocaleString("en-IN")}</b>
      <span>coupon ${b.coupon || "—"}</span><b>−₹${b.discount}</b>
      <span>shipping</span><b>${b.shipping ? "₹" + b.shipping : "free"}</b>
      <span>delivery</span><b>${b.eta_city} · ${b.eta_days}d</b>
      <span>stock held</span><b>${b.stock_held}</b>
    </div>
    <div class="b-total"><span>${b.mandate_cap ? "within mandate ₹" + b.mandate_cap : "total"}</span><b>₹${b.total.toLocaleString("en-IN")}</b></div>`;
  return el;
}

function paintLedger(l) {
  if (!l) return;
  $("l-spec").textContent = l.speculated;
  $("l-hit").textContent = l.committed;
  $("l-abort").textContent = l.aborted;
  $("l-rate").textContent = l.branches ? Math.round(l.hit_rate * 100) + "%" : "–";
  $("l-waste").textContent = l.wasted_ms.toFixed(1) + " ms";
  $("l-net").textContent = l.net_ms_saved.toFixed(0) + " ms";
  $("l-cost").textContent = "₹" + (l.wasted_inr || 0).toFixed(4);
}

function buildTimeline(n, earliest) {
  const t = $("timeline");
  t.innerHTML = "";
  for (let i = 0; i < n; i++) t.appendChild(document.createElement("i"));
  if (earliest && t.children[earliest - 1]) t.children[earliest - 1].classList.add("oracle");
}

function settle(data) {
  running = false;
  $("run").disabled = false;
  const evs = data.events;
  const commitEv = evs.find((e) => e.commit);
  if (commitEv) {
    const tick = $("timeline").children[commitEv.commit.at_word - 1];
    if (tick) tick.classList.add("commit");
    $("decision").className = "decision commit";
    $("decision-text").textContent =
      `committed ${commitEv.commit.product_id} at word ${commitEv.commit.at_word} of ${evs.length} — ${evs.length - commitEv.commit.at_word} words early`;
  } else {
    $("decision").className = "decision wait";
    $("decision-text").textContent = `final answer ${data.final.final} after the sentence ended`;
  }
  $("pos").textContent = `word ${evs.length} of ${evs.length}`;
}

/* ---------------------------------------------------------------- helpers */

function isHold(d) {
  return ["freshest_blocked", "revision_in_flight", "quiet_window", "revision_prone_slot"].includes(d);
}

function describe(d) {
  return {
    ambiguous: "holding — several products still match",
    inconsistent: "no product matches yet — waiting for a revision",
    thin_evidence: "holding — too little of the sentence to act on",
    unique_in_catalogue: "exactly one product matches — safe to commit",
    freshest_blocked: "safe, but holding: the newest detail is the one shoppers revise",
    revision_in_flight: "a revision cue just landed — holding one word",
    quiet_window: "holding through the revision window",
    revision_prone_slot: "holding on a revision-prone slot",
    already_committed: "committed",
  }[d] || d || "waiting";
}

async function score() {
  const b = $("score-btn");
  b.disabled = true;
  b.textContent = "scoring…";
  try {
    const s = await fetch("/api/score", { method: "POST" }).then((r) => r.json());
    $("f-score").textContent = s.score.toFixed(1);
    $("f-latency").textContent = (s.p50_ms || 0).toFixed(2);
    b.textContent = `${(s.accuracy * 100).toFixed(1)}% · ${s.wrong_commits} wrong · ceiling ${s.oracle_ceiling}`;
  } catch (e) {
    b.textContent = "scorer unavailable";
  }
  setTimeout(() => { b.disabled = false; }, 1500);
}

function verify() { /* health check already covers liveness */ }

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

boot();
