(async () => {
  const { esc, card, sortedRuns } = PIR;
  const D = await PIR.loadAll();
  const $ = (id) => document.getElementById(id);

  // Evidence stages, in the order they are added.
  const STAGES = [
    ["metadata", "1", "IMSLP metadata", ["100 documents from IMSLP (79 works, 21 single pieces)", "BM25 over raw vs. normalized metadata", "IMSLP site search as a baseline"]],
    ["wikipedia", "2", "Wikipedia (external evidence)", ["Each work’s Wikipedia article", "Works with no article are recorded", "Wikipedia alone vs. combined with metadata"]],
    ["multimodal", "3", "Multimodal (internal evidence)", ["A local vision model (gemma3) describes sampled score pages", "Run with and without the title", "Descriptions rated for accuracy"]],
    ["combined", "4", "All evidence", ["Every field in one BM25F run", "Compared with every earlier stage"]],
  ];
  const runsOf = (st) => Object.entries(D.meta.run_configs || {}).filter(([, c]) => c.stage === st).map(([n]) => n);
  $("stages").innerHTML = STAGES.map(([id, num, t, items]) => {
    const runs = runsOf(id);
    const ready = runs.filter((r) => D.runs[r]).length;
    const chip = runs.length && ready === runs.length ? `<span class="chip ok">results exported</span>`
      : ready ? `<span class="chip">${ready}/${runs.length} runs</span>` : `<span class="chip pending">not run yet</span>`;
    return `<div class="stage"><div class="grade">${num}</div><b>${t}</b> ${chip}<ul>${items.map((i) => `<li>${i}</li>`).join("")}</ul></div>`;
  }).join("");
  $("counts").textContent = D.meta.n_works ? `Dataset: ${D.meta.n_works} works · ${D.meta.n_queries} queries · ${D.meta.n_judged} judged pairs · ${D.meta.n_with_wiki} with a Wikipedia article.` : "";

  if (!D.queries.length || !Object.keys(D.runs).length) {
    $("qbtns").innerHTML = `<p class="muted">No exported results yet. Run <code>python -m pianoir search</code> then <code>export-site</code>.</p>`;
    return;
  }

  const runList = sortedRuns(D.runs);
  let curQ = null;
  let curRun = runList.find(([n]) => n === "bm25_meta_wiki")?.[0] || runList[0][0];

  $("qbtns").innerHTML = D.queries.map((q) =>
    `<button class="qbtn" data-q="${esc(q.id)}">${esc(q.query)}<span class="cat">${esc(q.category)}</span></button>`).join("");
  $("qbtns").addEventListener("click", (e) => {
    const b = e.target.closest(".qbtn"); if (!b) return;
    document.querySelectorAll(".qbtn").forEach((x) => x.classList.toggle("active", x === b));
    curQ = D.queries.find((q) => q.id === b.dataset.q);
    show(true);
  });

  $("runbar").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    curRun = b.dataset.run; show(true);
  });

  let timer = null;
  function show(animate) {
    const run = D.runs[curRun];
    const hits = (run.results[curQ.id] || []).slice(0, 8);
    $("demo-detail").hidden = false;
    $("runbar").innerHTML = `<span class="small muted">Run:</span>` + runList.map(([n, r]) =>
      `<button data-run="${esc(n)}" class="${n === curRun ? "active" : ""}" title="${esc(r.label)}"><span class="st">${esc(r.stage)}</span>${esc(n)}</button>`).join("");
    $("narr").innerHTML = `<b>Narrative (${esc(curQ.category)}).</b> ${esc(curQ.narrative)}`;
    const judged = D.qrels[curQ.id] || {};
    const ev = D.evalSummary.runs && D.evalSummary.runs[curRun] && D.evalSummary.runs[curRun].per_query[curQ.id];
    $("qstats").textContent = ev ? `${curRun}: nDCG@10 = ${ev["nDCG@10"].toFixed(3)} · P@10 = ${ev["P@10"].toFixed(2)} · judged@10 = ${ev["judged@10"].toFixed(2)}`
      : (Object.keys(judged).length ? "" : "This query hasn’t been judged yet, so results show as “unjudged”.");

    // fake terminal replay
    const cmd = `python -m pianoir search --query "${curQ.query}" --runs ${curRun}`;
    const lines = [`== ${curRun}  (${run.label})`].concat(hits.map((h, i) => {
      const w = D.byId[h.id] || {};
      const g = judged[h.id] ? `  [grade ${judged[h.id].grade}]` : "";
      return `${String(i + 1).padStart(2)}. ${h.score.toFixed(3).padStart(6)}  ${(w.title || h.id).slice(0, 38).padEnd(38)} ${w.composer || ""}${g}`;
    }));
    if (!hits.length) lines.push("(no document matched any query term)");
    const pre = $("term").querySelector("pre");
    clearInterval(timer);
    pre.innerHTML = `<span class="prompt">$</span> ${esc(cmd)}\n`;
    let i = 0;
    const step = () => { if (i < lines.length) pre.innerHTML += `<span class="${i ? "" : "dim"}">${esc(lines[i++])}</span>\n`; else clearInterval(timer); };
    if (animate && !matchMedia("(prefers-reduced-motion: reduce)").matches) timer = setInterval(step, 70);
    else while (i < lines.length) step();

    $("cards").innerHTML = hits.map((h) => card(D.byId[h.id], {
      rank: h.rank, score: h.score, judgment: judged[h.id], showUnjudged: true, explain: h.explain,
      mmName: (Object.keys(run.fields).find((f) => f.startsWith("mm_"))),
    })).join("");
  }
})();
