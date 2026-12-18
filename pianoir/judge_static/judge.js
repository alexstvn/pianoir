/* PianoIR local judging app. Talks to pianoir/judge_server.py. */
"use strict";
let S = null;                       // state from /api/state
const UI = { tab: "relevance", rq: null, rw: null, page: 0, dw: null, grade: null };
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pref = (k, v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem("pirj-" + k)); localStorage.setItem("pirj-" + k, JSON.stringify(v)); } catch (e) { return null; } };
const hash = (s) => { let h = 2166136261; for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return h >>> 0; };
// colour classes g-1..g-5; on a 1-3 scale, 3 = green, 2 = amber, 1 = grey
const gc = (g) => (!g ? "g-none" : "g-" + (S && S.grade_max === 3 ? { 3: 5, 2: 3, 1: 1 }[g] : g));
const gpill = (g) => `<span class="gpill ${gc(g)}">${g || "–"}</span>`;
const DESC_LABELS = { tempo_markings: "Tempo markings", tempo_character: "Tempo", meter_and_rhythm: "Meter & rhythm",
  texture: "Texture", harmony_and_key: "Harmony & key", technical_demands: "Technique", difficulty: "Difficulty",
  mood_and_imagery: "Mood & imagery", style_period: "Period", genre_guess: "Genre", summary: "Summary" };
const EVIDENCE = ["score", "imslp metadata", "wikipedia", "listening", "prior knowledge"];

function flash(msg, bad) { const el = $("savestate"); el.textContent = msg; el.className = "small " + (bad ? "bad" : "ok"); clearTimeout(flash.t); flash.t = setTimeout(() => { el.textContent = ""; }, 2500); }
async function post(url, body) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const j = await r.json(); if (!r.ok) throw new Error(j.error || r.status); return j;
}
const grade = (q, w) => ((S.qrels[q] || {})[w] || {}).grade || null;
const grades = () => Array.from({ length: S.grade_max }, (_, i) => S.grade_max - i);

/* ------------------------------------------------------------------ setup */
async function init() {
  const t = pref("theme"); if (t) document.documentElement.dataset.theme = t;
  $("theme").onclick = () => {
    const cur = document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    const next = cur === "dark" ? "light" : "dark"; document.documentElement.dataset.theme = next; pref("theme", next);
  };
  S = await (await fetch("/api/state")).json();
  if (S.error) { $("loading").textContent = "Server error: " + S.error; return; }
  $("loading").remove();

  // relevance controls
  const stages = S.stages.filter((st) => S.pools[st].length);
  $("r-stage").innerHTML = stages.map((st) => `<option>${st}</option>`).join("");
  $("r-stage").value = stages.includes(pref("stage")) ? pref("stage") : stages[stages.length - 1];
  for (const id of ["r-hide-runs", "r-show-mm", "r-unjudged", "d-hide", "d-unreviewed"]) {
    const v = pref(id); if (v !== null) $(id).checked = v;
    $(id).onchange = () => { pref(id, $(id).checked); render(); };
  }
  $("r-stage").onchange = () => { pref("stage", $("r-stage").value); UI.rw = null; render(); };
  $("r-query").onchange = () => { UI.rq = $("r-query").value; UI.rw = null; render(); };
  UI.rq = S.queries[0] && S.queries[0].id;

  // description controls
  const mms = Object.keys(S.works[Object.keys(S.works)[0]].mm || {}).length ? [...new Set(Object.values(S.works).flatMap((w) => Object.keys(w.mm)))].sort() : [];
  $("d-a").innerHTML = $("d-b").innerHTML = mms.map((m) => `<option>${m}</option>`).join("");
  $("d-a").value = mms.includes("mm_ollama") ? "mm_ollama" : mms[0];
  $("d-b").value = mms.includes("mm_ollama_blind") ? "mm_ollama_blind" : (mms[1] || mms[0]);
  $("d-a").onchange = $("d-b").onchange = () => render();

  // rankings
  $("k-query").innerHTML = S.queries.map((q) => `<option value="${q.id}">${q.id} · ${esc(q.query)}</option>`).join("");
  $("k-query").onchange = () => render();
  $("k-thr").textContent = S.relevant_threshold;

  window.addEventListener("hashchange", () => showTab(location.hash.slice(1)));
  document.addEventListener("keydown", onKey);
  showTab(location.hash.slice(1) || "relevance");
}
function showTab(tab) {
  if (!["relevance", "descriptions", "rankings", "pages"].includes(tab)) tab = "relevance";
  UI.tab = tab;
  document.querySelectorAll(".tab").forEach((el) => (el.hidden = el.id !== "tab-" + tab));
  document.querySelectorAll("#tabs a").forEach((a) => a.classList.toggle("active", a.dataset.tab === tab));
  render();
}
function render() { if (!S) return; ({ relevance: renderRel, descriptions: renderDesc, rankings: renderRank, pages: renderPages })[UI.tab](); }

/* -------------------------------------------------------------- relevance */
function poolFor(qid) {
  const st = $("r-stage").value;
  let rows = S.pools[st].filter((r) => r[0] === qid).map(([q, w, found]) => ({ w, found }));
  if (UI.extra && UI.extra.q === qid && !rows.some((r) => r.w === UI.extra.w)) rows.push({ w: UI.extra.w, found: "(opened from Rankings)" });
  if ($("r-hide-runs").checked) rows.sort((a, b) => hash(qid + a.w) - hash(qid + b.w));
  return rows;
}
function queryOptions() {
  const st = $("r-stage").value;
  $("r-query").innerHTML = S.queries.map((q) => {
    const rows = S.pools[st].filter((r) => r[0] === q.id);
    const done = rows.filter((r) => grade(q.id, r[1])).length;
    return `<option value="${q.id}">${done === rows.length && rows.length ? "✓ " : ""}${q.id} · ${esc(q.query)} — ${done}/${rows.length}</option>`;
  }).join("");
  $("r-query").value = UI.rq;
}
function narrative(q) {
  return `<div><span class="qid">${q.id}</span> <b>${esc(q.query)}</b> <span class="chip">${esc(q.category)}</span>
    ${q.status === "draft" ? '<span class="chip pending" title="Rewrite the narrative in your own words, then set status to final in data/queries/queries.json">draft narrative</span>' : ""}</div>
    <p>${esc(q.narrative || "")}</p>`;
}
function renderRel() {
  queryOptions();
  const q = S.queries.find((x) => x.id === UI.rq); if (!q) return;
  $("r-narrative").innerHTML = narrative(q);
  let rows = poolFor(q.id);
  const all = rows;
  if ($("r-unjudged").checked) rows = rows.filter((r) => !grade(q.id, r.w) || r.w === UI.rw);
  if (!UI.rw || !all.some((r) => r.w === UI.rw)) UI.rw = (rows.find((r) => !grade(q.id, r.w)) || rows[0] || {}).w || null;
  $("r-list").innerHTML = `<div class="muted small listhead">${all.filter((r) => grade(q.id, r.w)).length}/${all.length} judged</div>` +
    rows.map((r, i) => { const w = S.works[r.w];
      return `<button class="item ${r.w === UI.rw ? "sel" : ""}" data-w="${r.w}">${gpill(grade(q.id, r.w))}
        <span><span class="t">${esc(w.title)}</span><span class="c">${esc(w.composer)}</span></span></button>`; }).join("") ||
    '<p class="muted small">Nothing left to judge for this query.</p>';
  $("r-list").querySelectorAll(".item").forEach((b) => (b.onclick = () => { UI.rw = b.dataset.w; UI.page = 0; renderRel(); }));
  renderRelDetail(q, all.find((r) => r.w === UI.rw));
}
function scoreViewer(wid, w, offset) {
  if (!w.has_pdf) return `<div class="pages"><div class="nopdf">${w.thumb ? `<img src="${w.thumb}" alt="">` : ""}<p class="muted small">No PDF in data/pdfs/. <a href="${esc(w.download_page)}" target="_blank">IMSLP download page</a></p></div></div>`;
  const p = Math.max(0, w.first_page + offset);
  return `<div class="pages"><div class="pagebar"><button class="ghost sm" data-pg="-1">← page</button>
    <span class="small muted">PDF page ${p + 1}${offset === 0 ? " (first music page)" : ""}</span>
    <button class="ghost sm" data-pg="1">page →</button> <a class="small" href="/pdf/${wid}.pdf#page=${p + 1}" target="_blank">open PDF</a></div>
    <img class="page" src="/page/${wid}/${p}.png" alt="score page ${p + 1}" loading="lazy" onerror="this.replaceWith(Object.assign(document.createElement('p'),{className:'muted small',textContent:'(no page ' + ${p + 1} + ')'}))"></div>`;
}
function descBlock(d) {
  return `<dl class="desc">${Object.entries(DESC_LABELS).filter(([k]) => d[k] !== undefined && d[k] !== "").map(([k, lab]) =>
    `<dt>${lab}</dt><dd>${esc(Array.isArray(d[k]) ? d[k].join(", ") : d[k])}</dd>`).join("")}</dl>`;
}
function renderRelDetail(q, row) {
  const el = $("r-detail");
  if (!row) { el.innerHTML = '<p class="muted">Pick a work on the left.</p>'; return; }
  const w = S.works[row.w], j = (S.qrels[q.id] || {})[row.w] || {};
  UI.grade = j.grade || null;
  const ev = (j.evidence_used || "").split(/\s*,\s*/).filter(Boolean);
  el.innerHTML = `
    <div class="dhead"><div><h2>${esc(w.title)}</h2><div class="muted">${esc(w.composer)} · ${esc(w.era)}${w.key ? " · " + esc(w.key) : ""}${w.year ? " · " + esc(w.year) : ""}${w.opus ? " · " + esc(w.opus) : ""}</div>
      ${w.part_of ? `<div class="small muted">one piece of <i>${esc(w.part_of)}</i>${w.pages_unset ? ' · <span class="bad">its pages in the PDF are not set yet (pdf_pages in the seed CSV), so the viewer opens the set</span>' : ""}</div>` : ""}</div>
      <div class="links small"><a href="${esc(w.imslp_url)}" target="_blank">IMSLP</a>${w.wiki_url ? ` <a href="${esc(w.wiki_url)}" target="_blank">Wikipedia</a>` : ""}</div></div>
    <div class="grader">
      <div class="gbtns" style="grid-template-columns:repeat(${S.grade_max},1fr)">${grades().map((g) => `<button class="gbtn ${UI.grade === g ? "on " + gc(g) : ""}" data-g="${g}" title="${esc(S.grade_scale[g] || "")}"><b>${g}</b><span>${esc(S.grade_scale[g] || "")}</span></button>`).join("")}</div>
      <textarea id="r-just" rows="2" placeholder="Justification (why this grade, in your words)">${esc(j.justification || "")}</textarea>
      <textarea id="r-check" rows="2" placeholder="Description check: quotes / metadata fields that support the grade">${esc(j.description_check || "")}</textarea>
      <div class="evid small">Evidence used: ${EVIDENCE.map((e) => `<label><input type="checkbox" value="${e}" ${ev.includes(e) ? "checked" : ""}> ${e}</label>`).join("")}</div>
      <div class="row"><button class="primary" id="r-save">Save &amp; next ↵</button> <button class="ghost" id="r-clear">Clear grade</button>
        ${$("r-hide-runs").checked ? "" : `<span class="muted small">found by: ${esc(row.found)}</span>`}</div>
    </div>
    <div class="cols">
      ${scoreViewer(row.w, w, UI.page)}
      <div class="info">
        ${w.movements ? `<h4>Movements</h4><p class="small">${esc(w.movements)}</p>` : ""}
        ${w.tags.length ? `<p class="small muted">${w.tags.map(esc).join(" · ")}</p>` : ""}
        ${w.wiki_extract ? `<details open><summary>Wikipedia</summary><p class="small">${esc(w.wiki_extract)}</p></details>` : ""}
        ${$("r-show-mm").checked ? Object.entries(w.mm).map(([n, m]) => `<details><summary>${esc(n)} (${esc(m.model)}${m.blind ? ", blind" : ""}) <span class="muted small">system evidence</span></summary>${descBlock(m.description)}</details>`).join("") : ""}
      </div>
    </div>`;
  el.querySelectorAll(".gbtn").forEach((b) => (b.onclick = () => setGrade(+b.dataset.g)));
  el.querySelectorAll("[data-pg]").forEach((b) => (b.onclick = () => { UI.page += +b.dataset.pg; renderRelDetail(q, row); }));
  $("r-save").onclick = () => saveRel(true);
  $("r-clear").onclick = () => { UI.grade = null; saveRel(false); };
}
function setGrade(g) {
  UI.grade = g;
  document.querySelectorAll("#r-detail .gbtn").forEach((b) => { const on = +b.dataset.g === g; b.className = "gbtn" + (on ? " on " + gc(g) : ""); });
}
async function saveRel(advance) {
  if (advance && !UI.grade) { flash("Pick a grade first (1–5)", true); return; }
  const ev = [...document.querySelectorAll("#r-detail .evid input:checked")].map((i) => i.value).join(", ");
  try {
    const r = await post("/api/judge", { query_id: UI.rq, work_id: UI.rw, grade: UI.grade, stage: $("r-stage").value,
      justification: $("r-just").value, description_check: $("r-check").value, evidence_used: ev });
    S.qrels = r.qrels; flash(UI.grade ? `Saved ${UI.rq} · grade ${UI.grade}` : "Grade cleared");
  } catch (e) { flash("Not saved: " + e.message, true); return; }
  if (advance) {
    const rows = poolFor(UI.rq), i = rows.findIndex((r) => r.w === UI.rw);
    const next = rows.slice(i + 1).find((r) => !grade(UI.rq, r.w)) || rows.find((r) => !grade(UI.rq, r.w));
    if (next) UI.rw = next.w; UI.page = 0;
  }
  renderRel();
}

/* ----------------------------------------------------------- descriptions */
function descWorks() {
  const a = $("d-a").value, b = $("d-b").value;
  return Object.keys(S.works).filter((id) => S.works[id].mm[a] && S.works[id].mm[b]).sort();
}
function reviewed(id) { return !!S.mm_review[id]; }
function renderDesc() {
  const a = $("d-a").value, b = $("d-b").value;
  let ids = descWorks(); const all = ids;
  if ($("d-unreviewed").checked) ids = ids.filter((id) => !reviewed(id) || id === UI.dw);
  if (!UI.dw || !all.includes(UI.dw)) UI.dw = ids.find((id) => !reviewed(id)) || ids[0] || null;
  $("d-progress").textContent = `${all.filter(reviewed).length}/${all.length} reviewed`;
  $("d-list").innerHTML = ids.map((id) => `<button class="item ${id === UI.dw ? "sel" : ""}" data-w="${id}">
    <span class="chk">${reviewed(id) ? "✓" : ""}</span><span><span class="t">${esc(S.works[id].title)}</span><span class="c">${esc(S.works[id].composer)}</span></span></button>`).join("") ||
    '<p class="muted small">No works have both descriptions.</p>';
  $("d-list").querySelectorAll(".item").forEach((x) => (x.onclick = () => { UI.dw = x.dataset.w; UI.page = 0; renderDesc(); }));
  renderDescDetail(a, b);
  renderDescSummary(a, b);
}
function renderDescDetail(a, b) {
  const el = $("d-detail"), id = UI.dw;
  if (!id) { el.innerHTML = ""; return; }
  const w = S.works[id], saved = S.mm_review[id] || { reviews: {} };
  const order = hash(id) % 2 ? [a, b] : [b, a];
  const hide = $("d-hide").checked && !reviewed(id);
  const card = (n, label) => {
    const m = w.mm[n], r = saved.reviews[n] || {};
    const scale = (k) => `<div class="scale" data-k="${k}">${[1, 2, 3, 4, 5].map((v) => `<button class="sbtn ${+r[k] === v ? "on" : ""}" data-v="${v}">${v}</button>`).join("")}</div>`;
    return `<div class="dcard" data-n="${n}">
      <div class="dlabel"><b>${label}</b> ${hide ? "" : `<span class="chip">${esc(n)} · ${esc(m.model)}${m.blind ? " · blind" : " · title given"}</span>`}</div>
      ${descBlock(m.description)}
      <div class="rubric small">
        <div>Accuracy ${scale("accuracy")}</div><div>Specificity ${scale("specificity")}</div>
        <div>Hallucination <div class="scale" data-k="hallucination">${["no", "yes"].map((v) => `<button class="sbtn ${r.hallucination === v ? "on" : ""}" data-v="${v}">${v}</button>`).join("")}</div></div>
        <input type="text" class="notes" placeholder="What's wrong / right?" value="${esc(r.notes || "")}">
      </div></div>`;
  };
  el.innerHTML = `
    <div class="dhead"><div><h2>${esc(w.title)}</h2><div class="muted">${esc(w.composer)} · ${esc(w.era)}${w.key ? " · " + esc(w.key) : ""}</div></div>
      <div class="links small"><a href="${esc(w.imslp_url)}" target="_blank">IMSLP</a></div></div>
    <p class="muted small">PDF pages the model saw: ${[a, b].map((n) => `<b>${esc(n)}</b>: ${(w.mm[n].pages || []).map((p) =>
      `<a href="#" class="jump" data-p="${p}">${p}</a>`).join(", ")}`).join(" · ")} <span>(click a number to show that page)</span></p>
    <div class="cols three">
      <div>${scoreViewer(id, w, UI.page)}</div>
      ${card(order[0], "A")}${card(order[1], "B")}
    </div>
    <div class="row overall">Preferred:
      ${["A", "B", "tie", "neither"].map((v) => { const val = v === "A" ? order[0] : v === "B" ? order[1] : v;
        return `<label><input type="radio" name="pref" value="${val}" ${saved.preferred === val ? "checked" : ""}> ${v}</label>`; }).join("")}
      <input type="text" id="d-notes" placeholder="Overall notes" value="${esc(saved.notes || "")}">
      <button class="primary" id="d-save">Save &amp; next ↵</button></div>`;
  el.querySelectorAll(".scale").forEach((sc) => sc.querySelectorAll(".sbtn").forEach((btn) => (btn.onclick = () => {
    sc.querySelectorAll(".sbtn").forEach((x) => x.classList.toggle("on", x === btn)); })));
  el.querySelectorAll("[data-pg]").forEach((x) => (x.onclick = () => { UI.page += +x.dataset.pg; renderDescDetail(a, b); }));
  el.querySelectorAll(".jump").forEach((x) => (x.onclick = (e) => { e.preventDefault(); UI.page = +x.dataset.p - 1 - w.first_page; renderDescDetail(a, b); }));
  $("d-save").onclick = saveDesc;
}
async function saveDesc() {
  const reviews = {};
  document.querySelectorAll("#d-detail .dcard").forEach((c) => {
    const r = {};
    c.querySelectorAll(".scale").forEach((sc) => { const on = sc.querySelector(".sbtn.on"); r[sc.dataset.k] = on ? on.dataset.v : ""; });
    r.notes = c.querySelector(".notes").value; reviews[c.dataset.n] = r;
  });
  const prefEl = document.querySelector('#d-detail input[name="pref"]:checked');
  try {
    const r = await post("/api/mm_review", { work_id: UI.dw, reviews, preferred: prefEl ? prefEl.value : "", notes: $("d-notes").value });
    S.mm_review = r.mm_review; flash("Review saved");
  } catch (e) { flash("Not saved: " + e.message, true); return; }
  const ids = descWorks(), i = ids.indexOf(UI.dw);
  UI.dw = ids.slice(i + 1).find((id) => !reviewed(id)) || ids.find((id) => !reviewed(id)) || UI.dw; UI.page = 0;
  renderDesc();
}
function renderDescSummary(a, b) {
  const stat = (n) => {
    const rs = Object.values(S.mm_review).map((r) => r.reviews[n]).filter(Boolean);
    const mean = (k) => { const v = rs.map((r) => +r[k]).filter((x) => x); return v.length ? (v.reduce((s, x) => s + x, 0) / v.length).toFixed(2) : "–"; };
    const h = rs.filter((r) => r.hallucination);
    const pref = Object.values(S.mm_review).filter((r) => r.preferred === n).length;
    return `<tr><td>${esc(n)}</td><td class="num">${rs.length}</td><td class="num">${mean("accuracy")}</td><td class="num">${mean("specificity")}</td>
      <td class="num">${h.length ? Math.round(100 * h.filter((r) => r.hallucination === "yes").length / h.length) + "%" : "–"}</td><td class="num">${pref}</td></tr>`;
  };
  $("d-summary").innerHTML = `<h3>Your ratings so far</h3><div class="tablewrap"><table><thead><tr><th>descriptions</th><th class="num">rated</th>
    <th class="num">accuracy</th><th class="num">specificity</th><th class="num">hallucinates</th><th class="num">preferred</th></tr></thead>
    <tbody>${stat(a)}${a !== b ? stat(b) : ""}</tbody></table></div><p class="muted small">Saved to <code>data/judgments/mm_review.json</code> and <code>mm_review.csv</code>.</p>`;
}

/* --------------------------------------------------------------- rankings */
const gain = (g) => 2 ** (g - 1) - 1;
const dcg = (gs) => gs.reduce((s, g, i) => s + gain(g) / Math.log2(i + 2), 0);
function metrics(ranked, judged, k = 10) {
  const top = ranked.slice(0, k), vals = Object.values(judged);
  const rel = (d) => (judged[d] || 0) >= S.relevant_threshold;
  const idcg = dcg(vals.sort((x, y) => y - x).slice(0, k));
  return { p: top.filter(rel).length / k, ndcg: idcg ? dcg(top.map((d) => judged[d] || 1)) / idcg : 0,
    judged: top.length ? top.filter((d) => d in judged).length / top.length : 0 };
}
function judgedMap(qid) { const o = {}; for (const [w, j] of Object.entries(S.qrels[qid] || {})) o[w] = j.grade; return o; }
function renderRank() {
  const qid = $("k-query").value || S.queries[0].id, q = S.queries.find((x) => x.id === qid);
  $("k-narrative").innerHTML = narrative(q);
  const runs = S.runs, J = judgedMap(qid);
  const short = (s) => (s.length > 26 ? s.slice(0, 25) + "…" : s);
  let html = `<table class="rank"><thead><tr><th>#</th>${runs.map((r) => `<th title="${esc(r.label)}"><span class="st">${esc(r.stage)}</span><br>${esc(r.run)}</th>`).join("")}</tr></thead><tbody>`;
  for (let i = 0; i < S.pool_depth; i++) {
    html += `<tr><td class="num muted">${i + 1}</td>` + runs.map((r) => {
      const id = (r.results[qid] || [])[i]; if (!id) return "<td></td>";
      const g = J[id], w = S.works[id];
      return `<td><button class="cell ${gc(g)}" data-w="${id}" title="${esc(w.title)} — ${esc(w.composer)}${g ? " · grade " + g : " · not judged"}">${esc(short(w.title))}<small>${esc(w.composer.split(" ").pop())}</small></button></td>`;
    }).join("") + "</tr>";
  }
  const m = runs.map((r) => metrics(r.results[qid] || [], J));
  const row = (lab, f) => `<tr class="mrow"><td>${lab}</td>${m.map((x) => `<td class="num">${f(x)}</td>`).join("")}</tr>`;
  html += row("P@10", (x) => x.p.toFixed(2)) + row("nDCG@10", (x) => x.ndcg.toFixed(3)) + row("judged@10", (x) => Math.round(x.judged * 100) + "%");
  $("k-table").innerHTML = html + "</tbody></table>";
  $("k-table").querySelectorAll(".cell").forEach((c) => (c.onclick = () => {
    UI.rq = qid; UI.rw = c.dataset.w; UI.page = 0; UI.extra = { q: qid, w: c.dataset.w };
    location.hash = "relevance";
  }));
  // summary over judged queries, overall + per category
  const judgedQ = S.queries.filter((x) => Object.keys(S.qrels[x.id] || {}).length);
  const cats = ["all", ...new Set(S.queries.map((x) => x.category))];
  const body = runs.map((r) => {
    const cells = cats.map((c) => {
      const qs = judgedQ.filter((x) => c === "all" || x.category === c);
      if (!qs.length) return '<td class="num muted">–</td><td class="num muted">–</td>';
      const ms = qs.map((x) => metrics(r.results[x.id] || [], judgedMap(x.id)));
      const avg = (k) => ms.reduce((s, x) => s + x[k], 0) / ms.length;
      return `<td class="num">${avg("ndcg").toFixed(3)}</td><td class="num">${avg("p").toFixed(2)}</td>`;
    }).join("");
    return `<tr><td><span class="st">${esc(r.stage)}</span> ${esc(r.run)}</td>${cells}</tr>`;
  }).join("");
  $("k-summary").innerHTML = `<table><thead><tr><th rowspan="2">run</th>${cats.map((c) => `<th colspan="2">${esc(c)} (${judgedQ.filter((x) => c === "all" || x.category === c).length}q)</th>`).join("")}</tr>
    <tr>${cats.map(() => '<th class="num">nDCG@10</th><th class="num">P@10</th>').join("")}</tr></thead><tbody>${body}</tbody></table>`;
}

/* ------------------------------------------------------------------ pages */
const P = { id: null, sel: [], count: {} };
function renderPages() {
  const show = $("p-show") ? $("p-show").value : (pref("p-show") || "unset");
  const all = Object.keys(S.works).sort((a, b) => {
    const wa = S.works[a], wb = S.works[b];   // pieces of sets first (they need pages), then whole works
    return (wa.role === "excerpt" ? 0 : 1) - (wb.role === "excerpt" ? 0 : 1) || (wa.pdf_id || a).localeCompare(wb.pdf_id || b) || a.localeCompare(b);
  });
  const ids = all.filter((id) => show === "all" || (show === "unset" ? !S.works[id].pdf_pages || id === P.id
    : show === "excerpt" ? S.works[id].role === "excerpt" : S.works[id].role !== "excerpt"));
  if (!P.id || !all.includes(P.id)) P.id = ids.find((id) => !S.works[id].pdf_pages && S.works[id].has_pdf) || ids[0];
  const n = (f) => all.filter(f).length, isEx = (id) => S.works[id].role === "excerpt";
  $("p-list").innerHTML = `<div class="listhead small"><select id="p-show">
      <option value="unset">Not set yet</option><option value="all">All documents</option>
      <option value="excerpt">Pieces of sets</option><option value="work">Whole works</option></select>
    <div class="muted">pieces of sets ${n((id) => isEx(id) && S.works[id].pdf_pages)}/${n(isEx)} ·
      whole works ${n((id) => !isEx(id) && S.works[id].pdf_pages)}/${n((id) => !isEx(id))}</div></div>` +
    ids.map((id) => { const w = S.works[id];
      return `<button class="item ${id === P.id ? "sel" : ""}" data-w="${id}"><span class="chk">${w.pdf_pages ? "✓" : ""}</span>
        <span><span class="t">${esc(w.title)}</span><span class="c">${esc(w.composer.split(" ").pop())} · ${esc(w.pdf_pages ? "pages " + w.pdf_pages : w.has_pdf ? "not set" : "PDF missing")}${isEx(id) ? " · piece of a set" : ""}</span></span></button>`; }).join("");
  $("p-show").value = show;
  $("p-show").onchange = () => { pref("p-show", $("p-show").value); P.id = null; renderPages(); };
  $("p-list").querySelectorAll(".item").forEach((b) => (b.onclick = () => { P.id = b.dataset.w; P.sel = []; renderPages(); }));
  renderPagesDetail();
}
async function renderPagesDetail() {
  const id = P.id, w = S.works[id], el = $("p-detail");
  if (!id) { el.innerHTML = ""; return; }
  const what = w.role === "excerpt" ? `one piece of <i>${esc(w.part_of)}</i>` : "whole work: mark where the music starts and ends (skip covers, prefaces, notes)";
  const head = `<div class="dhead"><div><h2>${esc(w.title)}</h2><div class="muted">${esc(w.composer)} · ${what}
    ${w.movements ? " · IMSLP: " + esc(w.movements) : ""}</div></div><div class="links small"><a href="${esc(w.imslp_url)}" target="_blank">IMSLP</a></div></div>`;
  if (!w.has_pdf) { el.innerHTML = head + `<p class="notice">The PDF (<code>${esc(w.pdf_id || id)}.pdf</code>) isn't downloaded yet. Run <code>download-pdfs</code> / <code>import-pdfs</code> first.</p>`; return; }
  if (P.count[id] === undefined) P.count[id] = (await (await fetch("/api/pagecount/" + id)).json()).pages;
  const n = P.count[id];
  if (!P.sel.length && w.pdf_pages) P.sel = w.pdf_pages.split("-").map(Number);
  const [a, b] = P.sel.length === 2 ? [Math.min(...P.sel), Math.max(...P.sel)] : [P.sel[0], P.sel[0]];
  const label = !P.sel.length ? (w.role !== "excerpt" && !w.pdf_pages ? `click the first page of music (guess: page ${w.first_page + 1})` : "click the first page") : P.sel.length === 1 ? `starts on ${P.sel[0]}: now click the last page` : (a === b ? `page ${a}` : `pages ${a}-${b}`);
  el.innerHTML = head + `<div class="row"><b>${label}</b> <button class="primary" id="p-save" ${P.sel.length ? "" : "disabled"}>Save</button>
    <button class="ghost" id="p-clear">Clear</button> <span class="muted small">${n} pages in the PDF</span></div>
    <div class="pgrid">${Array.from({ length: n }, (_, i) => i + 1).map((p) => `<button class="pthumb ${P.sel.length && p >= a && p <= b ? "in" : ""}" data-p="${p}">
      <img src="/thumbpage/${id}/${p - 1}.jpg" loading="lazy" alt=""><span>${p}</span></button>`).join("")}</div>`;
  el.querySelectorAll(".pthumb").forEach((t) => (t.onclick = () => { P.sel = P.sel.length === 1 ? [P.sel[0], +t.dataset.p] : [+t.dataset.p]; renderPagesDetail(); }));
  el.querySelectorAll(".pthumb img").forEach((im) => (im.ondblclick = (e) => { e.stopPropagation(); window.open(`/page/${id}/${+im.closest(".pthumb").dataset.p - 1}.png`); }));
  $("p-clear").onclick = () => { P.sel = []; renderPagesDetail(); };
  $("p-save").onclick = async () => {
    const pages = P.sel.length === 1 || a === b ? String(a) : `${a}-${b}`;
    try { await post("/api/pdf_pages", { work_id: id, pdf_pages: pages }); w.pdf_pages = pages; w.pages_unset = false; w.first_page = a - 1;
      flash(`Saved ${id}: pages ${pages}`); P.sel = []; P.id = null; renderPages(); }  // next unset document
    catch (e) { flash("Not saved: " + e.message, true); }
  };
}

/* --------------------------------------------------------------- keyboard */
function onKey(e) {
  const typing = /^(TEXTAREA|INPUT|SELECT)$/.test(document.activeElement.tagName) && document.activeElement.type !== "checkbox" && document.activeElement.type !== "radio";
  if (UI.tab === "relevance") {
    if (e.key === "Enter" && (!typing || e.metaKey || e.ctrlKey)) { e.preventDefault(); saveRel(true); return; }
    if (typing) return;
    if (/^[1-9]$/.test(e.key) && +e.key <= S.grade_max) setGrade(+e.key);
    else if (e.key === "j" || e.key === "k") {
      const rows = poolFor(UI.rq), i = rows.findIndex((r) => r.w === UI.rw), n = rows[i + (e.key === "j" ? 1 : -1)];
      if (n) { UI.rw = n.w; UI.page = 0; renderRel(); }
    } else if (e.key === "ArrowLeft" || e.key === "ArrowRight") { UI.page += e.key === "ArrowRight" ? 1 : -1; renderRel(); }
  } else if (UI.tab === "descriptions") {
    if (e.key === "Enter" && (!typing || e.metaKey || e.ctrlKey)) { e.preventDefault(); saveDesc(); }
  }
}
init().catch((e) => { $("loading").textContent = "Could not load: " + e.message; });
