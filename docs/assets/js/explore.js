(async () => {
  const { esc, card } = PIR;
  const D = await PIR.loadAll();
  const $ = (id) => document.getElementById(id);

  const FIELD_INFO = {
    title: "Title", composer: "Composer", meta_raw: "IMSLP metadata (raw)", meta_norm: "Normalized metadata + glosses",
    wiki: "Wikipedia (work)", wiki_composer: "Wikipedia (composer)",
  };
  const present = new Set();
  D.works.forEach((w) => Object.keys(w.fields || {}).forEach((f) => present.add(f)));
  const fields = [...present].sort((a, b) => Object.keys(FIELD_INFO).indexOf(a) - Object.keys(FIELD_INFO).indexOf(b));
  const DEFAULT = { title: 3, composer: 2, meta_norm: 1, wiki: 1, wiki_composer: 0.3 };

  $("fields").innerHTML = `<span>Fields &amp; weights:</span>` + fields.map((f) =>
    `<label><input type="checkbox" data-f="${f}" ${DEFAULT[f] ? "checked" : ""}> ${esc(FIELD_INFO[f] || f.replace("mm_", "model: "))}
     <input type="number" data-w="${f}" step="0.1" min="0" value="${DEFAULT[f] || 1}"></label>`).join("");

  const cfg = D.meta.run_configs || {};
  $("preset").innerHTML = `<option value="">custom</option>` + Object.entries(cfg).filter(([, c]) => c.ready)
    .map(([n, c]) => `<option value="${esc(n)}">${esc(n)} (${esc(c.stage)})</option>`).join("");
  $("preset").addEventListener("change", () => {
    const c = cfg[$("preset").value]; if (!c) return;
    document.querySelectorAll("[data-f]").forEach((el) => { el.checked = el.dataset.f in c.fields; });
    document.querySelectorAll("[data-w]").forEach((el) => { if (el.dataset.w in c.fields) el.value = c.fields[el.dataset.w]; });
    go();
  });
  const eras = [...new Set(D.works.map((w) => w.era_bucket).filter(Boolean))];
  $("era").innerHTML += eras.map((e) => `<option>${esc(e)}</option>`).join("");

  let index = null, sig = "";
  function weights() {
    const w = {};
    document.querySelectorAll("[data-f]").forEach((el) => {
      if (el.checked) w[el.dataset.f] = parseFloat(document.querySelector(`[data-w="${el.dataset.f}"]`).value) || 0;
    });
    return w;
  }
  function go() {
    const q = $("q").value.trim();
    const w = weights();
    const k1 = parseFloat($("k1").value) || 1.2, b = parseFloat($("b").value) || 0.75;
    const era = $("era").value;
    const docs = {};
    D.works.filter((x) => !era || x.era_bucket === era).forEach((x) => { docs[x.id] = x.fields || {}; });
    const s = JSON.stringify([w, k1, b, era]);
    if (s !== sig) { index = new BM25.BM25F(docs, w, k1, b); sig = s; }
    if (!q) { $("cards").innerHTML = ""; $("info").textContent = `${Object.keys(docs).length} works indexed.`; return; }
    const t0 = performance.now();
    const hits = index.search(q, 24);
    $("info").innerHTML = `${hits.length} results in ${(performance.now() - t0).toFixed(1)} ms · query terms after processing: <code>${esc(BM25.tokenize(q).join(" "))}</code>`;
    const mm = Object.keys(w).find((f) => f.startsWith("mm_"));
    $("cards").innerHTML = hits.map((h, i) => card(D.byId[h.id], { rank: i + 1, score: h.score, explain: h.explain, mmName: mm })).join("")
      || `<p class="muted">Nothing matched. Try turning on the Wikipedia field for descriptive queries.</p>`;
  }
  $("f").addEventListener("submit", (e) => { e.preventDefault(); go(); });
  document.querySelectorAll("[data-f],[data-w],#k1,#b,#era").forEach((el) => el.addEventListener("change", () => { $("preset").value = ""; go(); }));
  const qs = new URLSearchParams(location.search).get("q");
  if (qs) $("q").value = qs;
  go();
})();
