/* Browser port of pianoir/imslp.py. Uses JSONP (MediaWiki `callback=`) because
   IMSLP's API does not send CORS headers; that works fine on GitHub Pages. */
const IMSLPJS = (() => {
  const API = "https://imslp.org/api.php";
  let n = 0;
  function jsonp(params) {
    return new Promise((resolve, reject) => {
      const cb = `__imslp_cb_${Date.now()}_${n++}`;
      const s = document.createElement("script");
      const qs = new URLSearchParams({ ...params, format: "json", callback: cb });
      const t = setTimeout(() => { cleanup(); reject(new Error("IMSLP request timed out")); }, 30000);
      function cleanup() { clearTimeout(t); delete window[cb]; s.remove(); }
      window[cb] = (data) => { cleanup(); resolve(data); };
      s.onerror = () => { cleanup(); reject(new Error("IMSLP request failed")); };
      s.src = `${API}?${qs}`;
      document.head.append(s);
    });
  }
  async function search(q, limit = 15) {
    const d = await jsonp({ action: "query", list: "search", srsearch: q, srnamespace: 0, srlimit: limit });
    return (d.query && d.query.search) || [];
  }
  async function parse(page, prop) {
    const d = await jsonp({ action: "parse", page, prop, redirects: 1 });
    if (d.error) throw new Error(d.error.info);
    return [d.parse.title, d.parse[prop]["*"]];
  }

  const fold = (s) => s.normalize("NFKD").replace(/[̀-ͯ]/g, "");
  const unescape = (s) => { const t = document.createElement("textarea"); t.innerHTML = s; return t.value; };
  const KEYS = { c: "C", d: "D", e: "E", f: "F", g: "G", a: "A", b: "B" };

  function keyName(code) {
    code = code.trim();
    if (!code || !(code[0].toLowerCase() in KEYS)) return code;
    const letter = code[0], rest = code.slice(1).toLowerCase().replace(/-/g, "");
    let acc = "";
    if (/^(b|flat|es)/.test(rest)) acc = "-flat"; else if (/^(#|s|sharp|is)/.test(rest)) acc = "-sharp";
    return `${KEYS[letter.toLowerCase()]}${acc} ${letter === letter.toLowerCase() ? "minor" : "major"}`;
  }
  function clean(s) {
    if (!s) return "";
    s = s.replace(/<!--[\s\S]*?-->/g, "");
    s = s.replace(/\{\{Key\|([^}|]+)\}\}/g, (_, k) => keyName(k));
    s = s.replace(/\{\{Link\w*\|([^|}]*)\|([^|}]*)[^}]*\}\}/g, "$1 $2");
    s = s.replace(/\{\{wp\|[^|}]*:([^|}]+)[^}]*\}\}/g, "Wikipedia: $1");
    for (let i = 0; i < 3; i++) s = s.replace(/\{\{[^{}]*\}\}/g, "");
    s = s.replace(/\[\[(?:[^|\]]*\|)?([^\]]+)\]\]/g, "$1").replace(/\[https?:\/\/\S+\s+([^\]]+)\]/g, "$1");
    s = s.replace(/<br\s*\/?>/g, "; ").replace(/<[^>]+>/g, "").replace(/'''/g, "").replace(/''/g, "");
    return unescape(s).replace(/\s+/g, " ").trim().replace(/^[ ;]+|[ ;]+$/g, "");
  }
  function workInfo(wt) {
    const i = wt.indexOf("*****WORK INFO*****"); if (i < 0) return {};
    const j = wt.indexOf("*****COMMENTS*****", i);
    const block = wt.slice(i, j > 0 ? j : undefined);
    const out = {};
    for (const m of block.matchAll(/^\|([^=\n|]+)=([\s\S]*?)(?=^\||(?![\s\S]))/gm)) out[m[1].trim()] = m[2].trim();
    return out;
  }
  const normFn = (fn) => { let d = unescape(fn); try { d = decodeURIComponent(d); } catch (e) {} return fold(d).replace(/ /g, "_").trim().toLowerCase(); };
  function imageTypes(wt) {
    const out = {};
    for (const [, blk] of wt.matchAll(/\{\{#fte:imslpfile([\s\S]*?)\n\}\}/g)) {
      const it = (blk.match(/\|Image Type=([^\n|]*)/) || [, ""])[1].trim();
      for (const [, fn] of blk.matchAll(/\|File Name \d+=([^\n|]+)/g)) out[normFn(fn)] = it;
    }
    return out;
  }
  const abs = (u) => !u ? "" : u.startsWith("//") ? "https:" + u : u.startsWith("/") ? "https://imslp.org" + u : u;
  const text = (s) => unescape(s.replace(/<[^>]+>/g, " ")).replace(/\s+/g, " ").trim();

  function section(html, starts, ends) {
    const heads = [...html.matchAll(/<span class="mw-headline" id="([^"]+)"/g)].map((m) => [m.index, m[1]]);
    const st = heads.find(([, id]) => starts.includes(id)); if (!st) return "";
    const en = heads.find(([p, id]) => p > st[0] && ends.includes(id));
    return html.slice(st[0], en ? en[0] : undefined);
  }
  function scoreFiles(html, itypes) {
    const sheet = section(html, ["Sheet_Music", "Scores"], ["Arrangements_and_Transcriptions", "Arrangements", "General_Information", "Navigation_etc."]);
    const files = [];
    for (const ed of sheet.split('<div class="we">').slice(1)) {
      const info = {};
      for (const [, th, td] of ed.matchAll(/<th>([\s\S]*?)<\/th>\s*<td>([\s\S]*?)<\/td>/g)) info[text(th).replace(/\s+/g, "")] = text(td);
      const thumb = ed.match(/<div class="we_thumb">[\s\S]*?<img[^>]+src="([^"]+)"/);
      for (const m of ed.matchAll(/<div id="IMSLP(\d+)" class="we_file[\s\S]*?(?=<div id="IMSLP\d+"|<table class="we_edition_info|(?![\s\S]))/g)) {
        const blk = m[0], idx = +m[1];
        const g = (re) => blk.match(re);
        const desc = g(/<span title="Download this file">([\s\S]*?)<\/span><\/a>/);
        const pdf = g(/<span class="hidden"><a href="(\/images\/[^"]+)"/);
        const prev = g(/\(<a href="(\/images\/[^"]+)"[^>]*>Preview<\/a>\)/);
        const size = g(/#\d+<\/a>\s*-\s*([\d.]+)(MB|KB),\s*(\d+)\s*pp/);
        const dls = g(/Total number of downloads:\s*(\d+)/);
        const rating = g(/current-rating-\d+'[^>]*>([\d.]+)\/10/);
        const nrat = g(/num-of-ratings-\d+'>([^<]*)</);
        const fn = pdf ? normFn(pdf[1].split("/").pop()) : "";
        files.push({
          file_index: idx, description: desc ? text(desc[1]) : "",
          pages: size ? +size[3] : null, size_mb: size ? +size[1] / (size[2] === "MB" ? 1 : 1024) : null,
          downloads: dls ? +dls[1] : 0, rating: rating ? +rating[1] : null,
          num_ratings: nrat && /^\d+$/.test(nrat[1].trim()) ? +nrat[1] : 0,
          image_type: itypes[fn] || "", editor: info["Editor"] || "", publisher: info["Publisher.Info."] || "",
          misc_notes: (info["Misc.Notes"] || "").slice(0, 300),
          pdf_url: pdf ? abs(pdf[1]) : "", preview_url: prev ? abs(prev[1]) : "", thumb_url: thumb ? abs(thumb[1]) : "",
          download_page: `https://imslp.org/wiki/Special:ImagefromIndex/${idx}`,
        });
      }
    }
    return files;
  }
  // Mirrors pianoir/imslp.py score_quality + choose_best_score (PREFER_MODERN_EDITIONS on, 1850 cutoff).
  // IMSLP ratings are filled in by JavaScript on imslp.org, so parsed ratings are always 0 -- not used.
  const MANUSCRIPT = /manuscript|autograph|holograph|facsimile|stichvorlage|copyist|\bin ms\b|\bmss?\b/i;
  const MODERN_YEAR = 1850;
  function scoreQuality(f) {
    const itype = (f.image_type || "").toLowerCase();
    let fname = (f.pdf_url || "").split("/").pop(); try { fname = decodeURIComponent(fname); } catch (e) {}
    const txt = [f.description, f.publisher, f.misc_notes, fname].join(" ");
    const manuscript = itype.includes("manuscript") || MANUSCRIPT.test(txt);
    const typeset = itype.startsWith("typeset") || itype.startsWith("tyepset");
    const pub = (f.publisher || "").replace(/\bPlates?\b[^;]*/g, "");
    const ym = pub.match(/\b(1[5-9]\d\d|20[0-2]\d)\b/); const year = ym ? +ym[1] : null;
    const modern = typeset || (year && year >= MODERN_YEAR) ? 2 : year === null ? 1 : 0;
    const complete = /complete score/i.test(f.description) && !/\bpart\b|selections?|\bnos?\.\s*\d/i.test(f.description);
    return { complete, printed: !manuscript, modern, typeset, year };
  }
  function rankScores(files) {
    for (const f of files) {
      const q = (f.quality = scoreQuality(f));
      f.selection = [q.complete ? "complete" : "partial", q.printed ? "printed" : "manuscript",
        q.modern === 2 ? (q.typeset ? "typeset" : `modern print (${q.year})`) : q.modern === 1 ? "year unknown" : `older print (${q.year})`,
        `${f.downloads} downloads`].join(", ");
    }
    const key = (f) => [+f.quality.complete, +f.quality.printed, f.quality.modern, f.downloads];
    return [...files].sort((a, b) => { const ka = key(a), kb = key(b); for (let i = 0; i < 4; i++) if (ka[i] !== kb[i]) return kb[i] - ka[i]; return 0; });
  }
  function composerFromTitle(t) {
    const m = t.match(/\(([^()]+)\)\s*$/); if (!m) return "";
    const p = m[1].split(",").map((x) => x.trim()); return p.length === 2 ? `${p[1]} ${p[0]}` : m[1];
  }
  function slug(s) { return fold(s).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 60).replace(/-$/, ""); }

  async function fetchWork(page) {
    const [title, wt] = await parse(page, "wikitext");
    const [, html] = await parse(title, "text");
    const wi = workInfo(wt);
    const ranked = rankScores(scoreFiles(html, imageTypes(wt)));
    const instr = clean(wi["Instrumentation"] || "");
    const tags = clean(wi["Tags"] || "").split(";").map((t) => t.trim()).filter(Boolean);
    const core = instr.replace(/\(.*?\)/g, "") + " " + tags.join(" ");
    const solo = /piano|keyboard|harpsichord|clavichord|clavier|\bpf\b|\bhpd\b|\bkbd\b/i.test(core) &&
      !/4 hands|four hands|2 pianos|two pianos|orchestra|violin|voice|for 2 players/i.test(core);
    const composer = composerFromTitle(title);
    const rec = {
      imslp_page: title, imslp_url: "https://imslp.org/wiki/" + title.replace(/ /g, "_"),
      title: clean(wi["Work Title"] || "") || title.split(" (")[0], alt_title: clean(wi["Alternative Title"] || ""),
      composer, opus: clean(wi["Opus/Catalogue Number"] || ""), key: clean(wi["Key"] || ""),
      movements: clean(wi["Movements/Sections"] || wi["Number of Movements/Sections"] || ""),
      year: clean(wi["Year/Date of Composition"] || ""),
      first_pub: clean(wi["Year of First Publication"] || wi["First Publication"] || ""),
      dedication: clean(wi["Dedication"] || ""), duration: clean(wi["Average Duration"] || ""),
      era: clean(wi["Piece Style"] || ""), instrumentation: instr, tags, is_solo_piano: solo,
      wikipedia_links: [...(wi["External Links"] || "").matchAll(/\{\{wp\|(\w+):([^|}]+)/g)].map((m) => ({ lang: m[1], title: m[2].trim() })),
      n_score_files: ranked.length, score: ranked[0] || null, alt_scores: ranked.slice(1, 4),
    };
    rec.id = slug(`${composer.split(" ").pop()}-${rec.title}-${rec.opus.split(";")[0]}`);
    return { rec, ranked };
  }
  return { search, fetchWork };
})();
