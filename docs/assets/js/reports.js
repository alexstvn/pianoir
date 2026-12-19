(async () => {
  const { esc, sortedRuns } = PIR;
  const D = await PIR.loadAll();
  const $ = (id) => document.getElementById(id);

  const CAT_TEXT = {
    objective: "Answerable from catalogue facts like era, genre, form, or title words. Metadata should work well here.",
    "objective/abstract": "A checkable fact (period, composer) plus a stylistic label (“impressionist”). Partly in the metadata, partly not.",
    "abstract/objective": "A stylistic idea (“character piece”) with checkable signs (short, descriptive title).",
    abstract: "Mood or imagery (“water”, “stormy”, “funereal”). Rarely in the metadata, so outside text or the score itself is needed.",
  };
  const byCat = {};
  D.queries.forEach((q) => (byCat[q.category] = byCat[q.category] || []).push(q));
  $("cats").innerHTML = Object.entries(byCat).map(([c, qs]) =>
    `<div class="stage"><b>${esc(c)}</b> <span class="chip">${qs.length} queries</span>
      <p class="small muted">${CAT_TEXT[c] || ""}</p>
      <ul>${qs.map((q) => `<li>${esc(q.query)}</li>`).join("")}</ul></div>`).join("");

  // ---- metrics tables
  const ev = D.evalSummary.runs || {};
  const COLS = ["P@5", "P@10", "nDCG@5", "nDCG@10", "AP", "RR", "judged@10"];
  const names = sortedRuns(ev).map(([n]) => n);
  if (!names.length) {
    $("evaltable").innerHTML = `<div class="notice">No judgments yet. Pool, judge, and run <code>python -m pianoir evaluate</code>, then <code>export-site</code>.</div>`;
  } else {
    $("evalnote").textContent = `Relevant means grade ≥ ${D.evalSummary.relevant_threshold}. Unjudged documents count as not relevant; judged@10 shows how much of each run's top 10 has been judged. Averaged over ${D.evalSummary.n_judged_queries} judged queries.`;
    const best = {};
    COLS.forEach((c) => (best[c] = Math.max(...names.map((n) => ev[n].mean[c] || 0))));
    $("evaltable").innerHTML = `<table><thead><tr><th>run</th><th>stage</th>${COLS.map((c) => `<th class="num">${c}</th>`).join("")}</tr></thead><tbody>${
      names.map((n) => `<tr><td title="${esc(ev[n].label)}">${esc(n)}</td><td>${esc(ev[n].stage)}</td>${COLS.map((c) => {
        const v = ev[n].mean[c] || 0; return `<td class="num ${v === best[c] && c !== "judged@10" ? "best" : ""}">${v.toFixed(3)}</td>`;
      }).join("")}</tr>`).join("")}</tbody></table>`;
    const cats = Object.keys(byCat);
    $("cattable").innerHTML = `<table><thead><tr><th>run</th>${cats.map((c) => `<th class="num">${esc(c)}</th>`).join("")}</tr></thead><tbody>${
      names.map((n) => `<tr><td>${esc(n)}</td>${cats.map((c) => `<td class="num">${((ev[n].by_category[c] || {})["nDCG@10"] || 0).toFixed(3)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
  }

  // ---- per-query judgments
  const runs = D.runs;
  $("queries").innerHTML = D.queries.map((q) => {
    const judged = D.qrels[q.id] || {};
    const found = {};
    Object.entries(runs).forEach(([rn, r]) => (r.results[q.id] || []).slice(0, 10).forEach((h) => {
      (found[h.id] = found[h.id] || []).push(`${rn}#${h.rank}`);
    }));
    const ids = [...new Set([...Object.keys(judged), ...Object.keys(found)])];
    ids.sort((a, b) => ((judged[b] || {}).grade || 0) - ((judged[a] || {}).grade || 0));
    const nRel = Object.values(judged).filter((j) => j.grade >= (D.evalSummary.relevant_threshold || 3)).length;
    const perRun = names.map((n) => {
      const m = ev[n] && ev[n].per_query[q.id];
      return m ? `<span class="chip" title="${esc(n)}">${esc(n)} ${m["nDCG@10"].toFixed(2)}</span>` : "";
    }).join(" ");
    const rows = ids.map((id) => {
      const w = D.byId[id] || { title: id, composer: "" };
      const j = judged[id];
      return `<tr><td>${j ? `<span class="gpill ${PIR.gcls(j.grade)}">${j.grade}</span>` : `<span class="muted small">—</span>`}</td>
        <td><a href="${esc(w.imslp_url)}" target="_blank" rel="noopener">${esc(w.title)}</a><div class="small muted">${esc(w.composer)} · ${esc(w.era_bucket || "")}</div></td>
        <td class="small">${j ? esc(j.justification) : `<i class="muted">not judged yet</i>`}${j && j.description_check ? `<div class="muted">description check: ${esc(j.description_check)}</div>` : ""}${j && j.evidence_used ? `<div class="muted">evidence: ${esc(j.evidence_used)}</div>` : ""}</td>
        <td class="small mono">${esc((found[id] || []).join(" "))}</td></tr>`;
    }).join("");
    return `<details class="query"><summary><span class="qid">${esc(q.id)}</span><span class="qt">${esc(q.query)}</span>
        <span class="chip">${esc(q.category)}</span>${q.status === "draft" ? `<span class="chip pending">draft narrative</span>` : ""}
        <span class="small muted">${Object.keys(judged).length} judged · ${nRel} relevant · expected ${esc(q.expected_relevant || "5-10")}</span></summary>
      <div class="inner">
        <p class="narrative"><b>Narrative.</b> ${esc(q.narrative)}</p>
        ${perRun ? `<p class="small">nDCG@10 by run: ${perRun}</p>` : ""}
        <div class="tablewrap"><table><thead><tr><th>grade</th><th>work</th><th>justification</th><th>found by (run#rank)</th></tr></thead>
        <tbody>${rows || `<tr><td colspan="4" class="muted">No results pooled yet.</td></tr>`}</tbody></table></div>
      </div></details>`;
  }).join("");
})();
