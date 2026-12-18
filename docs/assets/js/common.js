/* Shared helpers: layout chrome, data loading, result cards. */
const PIR = (() => {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const PAGES = [
    ["index.html", "Home"],
    ["explore.html", "Explore"],
    ["reports.html", "Reports"],
    ["add.html", "Add a score"],
  ];

  function chrome() {
    const here = location.pathname.split("/").pop() || "index.html";
    const header = document.createElement("header");
    header.className = "site";
    header.innerHTML = `<div class="wrap">
      <a class="brand" href="index.html">Piano<span>IR</span></a>
      <nav class="main">${PAGES.map(([h, t]) => `<a href="${h}" class="${h === here ? "active" : ""}">${t}</a>`).join("")}</nav>
      <button class="theme-toggle" type="button" aria-label="Toggle color theme">◐ theme</button>
    </div>`;
    document.body.prepend(header);
    const footer = document.createElement("footer");
    footer.className = "site";
    footer.innerHTML = `<div class="wrap">CS 6200 final project · Alexandria Stevenson ·
      scores and metadata from <a href="https://imslp.org">IMSLP</a>, text from <a href="https://wikipedia.org">Wikipedia</a> (CC BY-SA).
      <span id="pir-generated"></span></div>`;
    document.body.append(footer);
    const btn = header.querySelector(".theme-toggle");
    try { const t = localStorage.getItem("pir-theme"); if (t) document.documentElement.dataset.theme = t; } catch (e) {}
    btn.addEventListener("click", () => {
      const cur = document.documentElement.dataset.theme ||
        (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
      const next = cur === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem("pir-theme", next); } catch (e) {}
    });
  }

  const cache = {};
  async function load(name) {
    if (!cache[name]) {
      cache[name] = fetch(`data/${name}.json`, { cache: "no-cache" }).then((r) => {
        if (!r.ok) throw new Error(`data/${name}.json: ${r.status}`);
        return r.json();
      }).catch((e) => { console.warn(e); return null; });
    }
    return cache[name];
  }

  async function loadAll() {
    const [works, queries, runs, qrels, evalSummary, meta] = await Promise.all(
      ["works", "queries", "runs", "qrels", "eval", "meta"].map(load));
    const byId = Object.fromEntries((works || []).map((w) => [w.id, w]));
    if (meta) {
      const g = document.getElementById("pir-generated");
      if (g) g.textContent = ` · data exported ${meta.generated}`;
    }
    return { works: works || [], byId, queries: (queries && queries.queries) || [], runs: runs || {},
      qrels: qrels || {}, evalSummary: evalSummary || {}, meta: meta || {} };
  }

  // Grades are 1-3 (3 very relevant, 2 somewhat, 1 not) -- keep in sync with GRADE_MAX in pianoir/config.py.
  const GRADE_MAX = 3;
  const gcls = (g) => "g-" + (GRADE_MAX === 3 ? ({ 3: 5, 2: 3, 1: 1 }[g] || g) : g);

  function card(w, opt = {}) {
    if (!w) return "";
    const j = opt.judgment;
    const g = j ? `<span class="gbadge ${gcls(j.grade)}" title="relevance grade (1-${GRADE_MAX})">${j.grade}/${GRADE_MAX}</span>`
      : (opt.showUnjudged ? `<span class="gbadge g-none" title="not judged yet">unjudged</span>` : "");
    const thumb = w.thumb ? `style="background-image:url('${esc(w.thumb)}')"` : "";
    const sc = w.score || {};
    const meta = [w.era || w.era_bucket, w.year && w.year.slice(0, 24), w.key].filter(Boolean).map(esc).join(" · ");
    const extra = [];
    if (opt.mmName && w.mm && w.mm[opt.mmName]) extra.push(`<i>${esc(w.mm[opt.mmName].summary)}</i>`);
    const explain = opt.explain ? `<details><summary>why this rank?</summary><pre>${esc(
      Object.entries(opt.explain).map(([t, e]) => `${t}: +${e.contribution}  (idf ${e.idf}; ${Object.entries(e.fields).map(([f, v]) => `${f} ${v}`).join(", ")})`).join("\n"))}</pre></details>` : "";
    return `<article class="card">
      <div class="thumb" ${thumb}>${w.thumb ? "" : "𝄞"}</div>
      ${opt.rank ? `<span class="rank">#${opt.rank}${opt.score != null ? ` · ${(+opt.score).toFixed(2)}` : ""}</span>` : ""}
      ${g}
      <div class="body">
        <div class="t">${esc(w.title)}</div>
        <div class="c">${esc(w.composer)}${w.opus ? ` · ${esc(w.opus)}` : ""}</div>
        <div class="meta">${meta}</div>
        ${extra.map((x) => `<div class="meta">${x}</div>`).join("")}
        ${j && j.justification ? `<div class="just">${esc(j.justification)}</div>` : ""}
        ${explain}
        <div class="links">
          <a href="${esc(w.imslp_url)}" target="_blank" rel="noopener">IMSLP page</a>
          ${sc.download_page ? `<a href="${esc(sc.download_page)}" target="_blank" rel="noopener" title="${esc(sc.description || "")} - ${sc.downloads || 0} downloads">score PDF</a>` : ""}
          ${w.wiki && w.wiki.url ? `<a href="${esc(w.wiki.url)}" target="_blank" rel="noopener">Wikipedia</a>` : ""}
        </div>
      </div>
    </article>`;
  }

  function gradeColor(g) { return gcls(g); }

  const STAGE_ORDER = ["metadata", "wikipedia", "multimodal", "combined"];
  function sortedRuns(runs) {
    return Object.entries(runs).sort((a, b) =>
      STAGE_ORDER.indexOf(a[1].stage) - STAGE_ORDER.indexOf(b[1].stage) || a[0].localeCompare(b[0]));
  }

  chrome();
  return { esc, load, loadAll, card, gradeColor, gcls, GRADE_MAX, sortedRuns, STAGE_ORDER };
})();
