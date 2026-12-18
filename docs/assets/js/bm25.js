/* BM25F in the browser -- a line-for-line port of pianoir/text.py + pianoir/bm25.py
   so the Explore tab reproduces the Python rankings with no server. */
const BM25 = (() => {
  const STOP = new Set(`a an and are as at be but by for from has have in into is it its of on or that the
their there these this to was were will with without which who whom whose what when
where why how than then so such very can could should would may might must also
piece pieces work works music musical piano solo composition compositions`.split(/\s+/));

  const fold = (s) => s.normalize("NFKD").replace(/[̀-ͯ]/g, "");

  function stem(t) {
    if (t.length > 4 && t.endsWith("ies")) return t.slice(0, -3) + "y";
    if (t.length > 3 && t.endsWith("s") && !t.endsWith("ss")) return t.slice(0, -1);
    return t;
  }

  function tokenize(text) {
    const toks = fold(String(text || "")).toLowerCase().replace(/'/g, " ").match(/[a-z0-9_]+/g) || [];
    return toks.filter((t) => !STOP.has(t)).map(stem);
  }

  class BM25F {
    constructor(docs, weights, k1 = 1.2, b = 0.75) {
      // docs: {id: {field: text}}
      this.k1 = k1; this.b = b; this.w = weights; this.ids = Object.keys(docs);
      this.tf = {}; this.len = {};
      const tot = {}, df = new Map();
      for (const f in weights) tot[f] = 0;
      for (const d of this.ids) {
        this.tf[d] = {}; this.len[d] = {};
        const seen = new Set();
        for (const f in weights) {
          const toks = tokenize((docs[d] || {})[f] || "");
          const c = new Map();
          for (const t of toks) { c.set(t, (c.get(t) || 0) + 1); seen.add(t); }
          this.tf[d][f] = c; this.len[d][f] = toks.length; tot[f] += toks.length;
        }
        for (const t of seen) df.set(t, (df.get(t) || 0) + 1);
      }
      const n = Math.max(this.ids.length, 1);
      this.avg = {}; for (const f in weights) this.avg[f] = tot[f] / n || 1;
      this.idf = new Map(); for (const [t, c] of df) this.idf.set(t, Math.log(1 + (n - c + 0.5) / (c + 0.5)));
    }
    tfTilde(d, t) {
      let s = 0; const parts = {};
      for (const f in this.w) {
        const c = this.tf[d][f].get(t) || 0;
        if (c) { const v = this.w[f] * c / (1 - this.b + this.b * this.len[d][f] / this.avg[f]); parts[f] = v; s += v; }
      }
      return [s, parts];
    }
    search(query, k = 10) {
      const q = tokenize(query);
      const out = [];
      for (const d of this.ids) {
        let s = 0; const explain = {};
        for (const t of q) {
          if (!this.idf.has(t)) continue;
          const [tt, parts] = this.tfTilde(d, t);
          if (tt) {
            const c = this.idf.get(t) * tt / (this.k1 + tt); s += c;
            explain[t] = { idf: +this.idf.get(t).toFixed(3), contribution: +c.toFixed(3),
              fields: Object.fromEntries(Object.entries(parts).map(([f, v]) => [f, +v.toFixed(3)])) };
          }
        }
        if (s > 0) out.push({ id: d, score: s, explain });
      }
      out.sort((a, b) => b.score - a.score || (a.id < b.id ? -1 : 1));
      return out.slice(0, k);
    }
  }
  return { tokenize, BM25F };
})();
