(async () => {
  const { esc, card } = PIR;
  const $ = (id) => document.getElementById(id);
  const existing = new Set(((await PIR.load("works")) || []).map((w) => w.imslp_page || w.id));
  const existingIds = new Set(((await PIR.load("works")) || []).map((w) => w.id));
  let cur = null, ranked = [];

  $("f").addEventListener("submit", async (e) => {
    e.preventDefault();
    const q = $("q").value.trim(); if (!q) return;
    $("hits").innerHTML = `<li class="muted">Searching…</li>`;
    try {
      const hits = (await IMSLPJS.search(q)).filter((h) => !/^(Category:|List of)/.test(h.title));
      $("hits").innerHTML = hits.map((h) => `<li data-t="${esc(h.title)}">${esc(h.title)}${
        /#REDIRECT/i.test(h.snippet) ? ` <span class="chip">redirect</span>` : ""}</li>`).join("")
        || `<li class="muted">No results. Try fewer words.</li>`;
    } catch (err) { $("hits").innerHTML = `<li class="notice">${esc(err.message)}</li>`; }
  });

  $("hits").addEventListener("click", async (e) => {
    const li = e.target.closest("li[data-t]"); if (!li) return;
    document.querySelectorAll("#hits li").forEach((x) => x.classList.toggle("sel", x === li));
    $("detail").hidden = false;
    $("card").innerHTML = `<p class="muted">Loading the IMSLP page…</p>`;
    try {
      ({ rec: cur, ranked } = await IMSLPJS.fetchWork(li.dataset.t));
      $("wid").value = cur.id;
      const ERA = { Baroque: "Baroque", Classical: "Classical", Romantic: "Romantic",
        "Early 20th century": "20th Century", Modern: "20th Century", Impressionist: "Late Romantic/Impressionist" };
      if (ERA[cur.era]) $("era").value = ERA[cur.era];
      render();
    } catch (err) { $("card").innerHTML = `<div class="notice">${esc(err.message)}</div>`; }
  });

  function render() {
    if (!cur) return;
    cur.id = $("wid").value.trim() || cur.id;
    cur.era_bucket = $("era").value;
    const sc = cur.score || {};
    $("card").innerHTML = card({ ...cur, thumb: sc.thumb_url || sc.preview_url || "", wiki: null,
      score: sc, era_bucket: cur.era_bucket }, {});
    $("scores").innerHTML = ranked.length ? `<table><thead><tr><th></th><th>file</th><th class="num">downloads</th><th>type</th></tr></thead><tbody>${
      ranked.slice(0, 8).map((f, i) => `<tr><td><input type="radio" name="sc" value="${i}" ${f === sc ? "checked" : ""}></td>
        <td class="small">#${f.file_index} ${esc(f.description)}<div class="muted">${esc(f.editor || f.publisher).slice(0, 70)}</div></td>
        <td class="num">${f.downloads}</td><td class="small">${esc(f.image_type)}<br>${esc(f.selection || "")}</td></tr>`).join("")}</tbody></table>`
      : `<div class="notice">No score files found in the Sheet Music section.</div>`;
    const warns = [];
    if (!cur.is_solo_piano) warns.push("IMSLP doesn’t tag this as solo piano; check the instrumentation.");
    if (existing.has(cur.imslp_page)) warns.push("This work is already in the dataset.");
    else if (existingIds.has(cur.id)) warns.push("That work id is already taken; choose another.");
    if (sc && sc.quality && !sc.quality.printed) warns.push("The best remaining choice looks like a manuscript or facsimile, which is harder to read for people and for vision models.");
    $("warn").innerHTML = warns.map((w) => `<div class="notice">${esc(w)}</div>`).join("");
    $("pdf").href = sc.download_page || cur.imslp_url;
    $("howto").innerHTML = `<b>Pairing:</b> save the JSON as <code>${esc(cur.id)}.json</code> and the PDF as
      <code>${esc(cur.id)}.pdf</code> in the same folder (IMSLP will show its disclaimer when you download), then run<br>
      <code>python -m pianoir add-record path/to/${esc(cur.id)}.json</code><br>The PDF is copied to <code>data/pdfs/</code> automatically.`;
    $("json").value = JSON.stringify(payload(), null, 2);
  }
  function payload() {
    return { seed: { id: cur.id, composer: cur.composer, query: cur.title, imslp_page: cur.imslp_page, era_bucket: cur.era_bucket, notes: "added via site" },
      record: cur, pdf_filename: `${cur.id}.pdf`, exported: new Date().toISOString() };
  }
  $("scores").addEventListener("change", (e) => {
    if (e.target.name !== "sc") return;
    const chosen = ranked[+e.target.value];
    cur.score = chosen; cur.alt_scores = ranked.filter((f) => f !== chosen).slice(0, 3);
    render();
  });
  $("wid").addEventListener("change", render);
  $("era").addEventListener("change", render);
  $("dl").addEventListener("click", () => {
    const blob = new Blob([JSON.stringify(payload(), null, 2)], { type: "application/json" });
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: `${cur.id}.json` });
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });
  $("csv").addEventListener("click", async () => {
    const cells = [cur.id, cur.composer, cur.title, cur.imslp_page, cur.era_bucket, "added via site"]
      .map((c) => /[",]/.test(c) ? `"${c.replace(/"/g, '""')}"` : c);
    try { await navigator.clipboard.writeText(cells.join(",")); $("csv").textContent = "Copied ✓"; }
    catch (e) { prompt("Copy this line:", cells.join(",")); }
    setTimeout(() => ($("csv").textContent = "Copy seed CSV line"), 1500);
  });
})();
