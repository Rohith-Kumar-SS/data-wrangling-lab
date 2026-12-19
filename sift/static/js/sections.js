/* Section renderers, part 1: page, content, links & media */
const SECTIONS = [];
const GROUPS = [
  ["page", "Page", "var(--L-audit)"], ["content", "Content", "var(--L-content)"], ["links", "Links & media", "var(--L-links)"],
  ["style", "Style", "var(--L-style)"], ["dom", "Structure", "var(--L-dom)"], ["data", "Data", "var(--L-data)"],
  ["net", "Network", "var(--L-net)"], ["out", "Export", "var(--L-source)"],
];
function section(key, group, label, count, render, when) { SECTIONS.push({ key, group, label, count, render, when }); }
const gColor = g => (GROUPS.find(x => x[0] === g) || [])[2];
const LIBS = (R, ...stages) => [...new Set(stages.flatMap(s => (R.libs || {})[s] || []))];

/* ---------------------------------------------------------------- overview */
section("overview", "page", "Overview", null, (R, el) => {
  const C = R.counts, m = R.meta, og = m.og || {};
  const shot = R.rendered ? `<div class="browser st" style="--d:1"><div class="chrome"><i></i><i></i><i></i><span>${esc(R.final_url)}</span></div><div class="shot" data-shot>${`<img src="/api/scan/${R.id}/screenshot.jpg" alt="Screenshot of the page">`}</div></div>` :
    `<div class="card og st" style="--d:1;padding:0;overflow:hidden">${og["og:image"] ? `<div class="img" style="background-image:url('${esc(proxied(og["og:image"], R.final_url))}')"></div>` : ""}<div class="body"><b>${esc(og["og:title"] || m.title || host(R.final_url))}</b><p>${esc(og["og:description"] || m.description || R.main.meta.description || "")}</p>
      <ul class="outline" style="margin-top:14px">${R.headings.items.filter(x => x.level <= 3 && x.text).slice(0, og["og:image"] ? 5 : 12).map(x => `<li style="--lv:${x.level}"><span class="lv">H${x.level}</span><span>${esc(x.text)}</span></li>`).join("")}</ul>
      <button type="button" class="btn small teal" data-shotjs style="margin-top:16px">Take a screenshot · run with JavaScript</button></div></div>`;
  const tl = R.timings || {}, total = Object.values(tl).reduce((a, b) => a + b, 0) || 1;
  let acc = 0;
  const wfColors = { fetch: "var(--L-source)", render: "var(--L-source)", parse: "var(--L-dom)", content: "var(--L-content)", style: "var(--L-style)", data: "var(--L-data)", site: "var(--L-net)", audit: "var(--L-audit)" };
  const wf = Object.entries(tl).map(([k, v]) => { const left = acc / total * 100; acc += v; return `<div class="wf"><span>${k}</span><span class="tr"><i style="left:${left}%;width:${Math.max(.6, v / total * 100)}%;--lc:${wfColors[k]}"></i></span><span class="v">${ms(v)}</span></div>`; }).join("");
  const pal = R.palette || [];
  const sid = R.id;
  el.innerHTML = secTitle("Overview", gColor("page")) + `
  <div class="ov-hero">${shot}
    <div class="stack">
      <div class="card st" style="--d:2"><h3>Palette <span class="act muted mono">${R.rendered ? "visible on screen" : "from stylesheets"}</span></h3>
        <div class="palette-strip">${pal.slice(0, 12).map(c => `<button type="button" data-copy="${c.hex}" style="--c:${c.hex};--w:${Math.max(1, Math.round(c.share * 100))};--fc:${fg(c.hex)}" title="${c.hex} · ${(c.share * 100).toFixed(1)}%"><span>${c.hex}</span></button>`).join("")}</div></div>
      <div class="card st" style="--d:3"><h3>Health</h3><div class="rings">${ring(R.audit.overall, "Audit", "var(--L-audit)")}${Object.entries(R.audit.scores).map(([k, v]) => ring(v, k, v >= 80 ? "var(--ok)" : v >= 60 ? "var(--warn)" : "var(--bad)", true)).join("")}</div></div>
      <div class="card st" style="--d:4"><h3>Built with <span class="cnt">${R.tech.length}</span></h3><div class="techchips">${R.tech.length ? R.tech.map(t => `<span class="chip"><b>${esc(t.name)}</b>${t.version ? " " + esc(t.version) : ""}</span>`).join("") : `<span class="muted">No known technology spotted</span>`}</div></div>
    </div>
  </div>
  <div class="stats" style="margin-top:16px">
    ${stat("Elements", C.elements, "var(--L-dom)", `#/scan/${sid}/tree`)}${stat("Words", C.words, "var(--L-content)", `#/scan/${sid}/text`)}${stat("Headings", C.headings, "var(--L-content)", `#/scan/${sid}/headings`)}
    ${stat("Paragraphs", C.paragraphs, "var(--L-content)", `#/scan/${sid}/text`)}${stat("Links", C.links, "var(--L-links)", `#/scan/${sid}/links`)}${stat("Images", C.images, "var(--L-links)", `#/scan/${sid}/images`)}
    ${stat("SVGs", C.svgs, "var(--L-links)", `#/scan/${sid}/images`)}${stat("Colours", C.colors, "var(--L-style)", `#/scan/${sid}/colors`)}${stat("Fonts", C.fonts, "var(--L-style)", `#/scan/${sid}/type`)}
    ${stat("CSS variables", C.variables, "var(--L-style)", `#/scan/${sid}/css`)}${stat("Tables", C.tables, "var(--L-content)", `#/scan/${sid}/tables`)}${stat("Forms", C.forms, "var(--L-content)", `#/scan/${sid}/forms`)}
    ${stat("Scripts", C.scripts, "var(--L-net)", `#/scan/${sid}/assets`)}${stat("Meta tags", C.meta, "var(--L-data)", `#/scan/${sid}/meta`)}${stat("Structured items", C.structured, "var(--L-data)", `#/scan/${sid}/structured`)}
    ${stat("Emails", C.emails, "var(--L-data)", `#/scan/${sid}/contacts`)}${stat("Social links", C.social, "var(--L-data)", `#/scan/${sid}/contacts`)}${R.rendered ? stat("Requests", C.requests, "var(--L-net)", `#/scan/${sid}/requests`) : ""}
  </div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card st" style="--d:5"><h3>Tags <span class="cnt">${R.dom.stats.unique_tags}</span></h3>${bars(R.dom.tags.slice(0, 12), "var(--L-dom)")}</div>
    <div class="card st" style="--d:6"><h3>Timeline <span class="act mono muted">${ms(total)}</span></h3><div class="waterfall">${wf}</div>
      <h3 style="margin-top:20px">Text</h3>${bars([["reading", R.text.stats.reading_min], ["sentences", R.text.stats.sentences], ["unique words", R.text.stats.unique_words]].filter(x => x[1]), "var(--L-content)")}</div>
  </div>`;
  const sj = $("[data-shotjs]", el);
  if (sj) sj.addEventListener("click", () => { const b = $("#rerender"); b && b.click(); });
  const s = $("[data-shot]", el);
  if (s) s.addEventListener("click", () => lightbox(`<div class="lb" style="grid-template-columns:1fr"><div class="im"><img src="/api/scan/${R.id}/screenshot.jpg" alt="Full page screenshot"></div></div>`));
});

/* ---------------------------------------------------------------- audit */
section("audit", "page", "Audit", R => R.audit.overall, (R, el) => {
  const A = R.audit, groups = Object.keys(A.groups);
  el.innerHTML = secTitle("Audit", gColor("page"), ["SEO", "Accessibility", "Performance", "Best practice"]) +
    `<div class="card st"><div class="rings">${ring(A.overall, "Overall", "var(--L-audit)")}${groups.map(g => ring(A.scores[g], g, A.scores[g] >= 80 ? "var(--ok)" : A.scores[g] >= 60 ? "var(--warn)" : "var(--bad)", true)).join("")}</div></div>
    <div class="grid g2" style="margin-top:16px">${groups.map((g, i) => `<div class="card st" style="--d:${i + 1}"><h3>${esc(g)} <span class="act"><span class="pill ok">${A.groups[g].pass}</span> <span class="pill gold">${A.groups[g].warn}</span> <span class="pill bad">${A.groups[g].fail}</span></span></h3>
      <div class="checks">${A.checks.filter(c => c.group === g).map(c => `<div class="check"><span class="s ${c.status}">${c.status === "pass" ? "✓" : c.status === "warn" ? "!" : "✕"}</span><span>${esc(c.title)}</span><span class="d" title="${esc(c.detail)}">${esc(c.detail)}</span></div>`).join("")}</div></div>`).join("")}</div>`;
});

/* ---------------------------------------------------------------- text */
section("text", "content", "Text", R => R.counts.words, (R, el) => {
  const S = R.text.stats, M = R.main;
  const kw = S.keywords || [];
  const kmax = kw.length ? Math.max(...kw.map(k => 1 / (k[1] + 1e-6))) : 1;
  el.innerHTML = secTitle("Text", gColor("content"), LIBS(R, "content").filter(x => /trafil|readab|lang|textstat|YAKE|selectolax/.test(x))) + `
  <div class="stats">${stat("Words", S.words, "var(--L-content)")}${stat("Article words", S.main_words, "var(--L-content)")}${stat("Unique words", S.unique_words, "var(--L-content)")}${stat("Sentences", S.sentences, "var(--L-content)")}
    ${stat("Reading", S.reading_min + " min", "var(--L-content)")}${stat("Speaking", S.speaking_min + " min", "var(--L-content)")}${stat("Language", (S.languages && S.languages[0] ? S.languages[0].name : "—"), "var(--L-content)")}${stat("Characters", S.chars, "var(--L-content)")}</div>
  <div style="margin-top:18px">${tabs([["article", "Article", M.markdown ? null : 0], ["paras", "Paragraphs", R.paragraphs.length], ["all", "All text"], ["analysis", "Analysis"]], "article")}</div>
  <div class="tabbody"></div>`;
  const body = $(".tabbody", el);
  const show = t => {
    if (t === "article") {
      const meta = Object.entries(M.meta || {}).filter(([k]) => k !== "image");
      body.innerHTML = `<div class="grid" style="grid-template-columns:minmax(0,1fr) 280px">
        <div class="card st">${M.markdown ? `<div class="prose">${md(M.markdown)}</div>` : `<div class="empty">No main article detected</div>`}</div>
        <div class="stack"><div class="card st"><h3>Article data <span class="act"><span class="pill">${esc(M.engine || "—")}</span></span></h3><div class="kvt">${meta.map(([k, v]) => `<div>${esc(k)}</div><div>${esc(v)}</div>`).join("") || `<div>—</div><div></div>`}</div></div>
        <div class="card st"><h3>Copy</h3><div class="chips"><button class="btn small line" data-copy-md>Markdown</button><button class="btn small line" data-copy-txt>Plain text</button></div></div></div></div>`;
      const cm = $("[data-copy-md]", body), ct = $("[data-copy-txt]", body);
      cm && cm.addEventListener("click", () => copy(M.markdown, "Markdown copied"));
      ct && ct.addEventListener("click", () => copy(M.text || R.text.all, "Text copied"));
    } else if (t === "paras") {
      body.innerHTML = `<div class="card st"><div class="tools"><label class="search"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg><input type="search" placeholder="Filter paragraphs" aria-label="Filter paragraphs"></label></div><div class="plist"></div></div>`;
      const list = $(".plist", body);
      const draw = q => { const ql = (q || "").toLowerCase(); list.innerHTML = R.paragraphs.map((p, i) => [p, i]).filter(([p]) => !ql || p.text.toLowerCase().includes(ql)).slice(0, 600).map(([p, i]) => `<div class="para"><span class="ix">${i + 1}</span><div>${esc(p.text)}<span class="w">${p.words}w</span></div></div>`).join("") || `<div class="empty">No paragraphs</div>`; };
      $("input", body).addEventListener("input", e => draw(e.target.value)); draw();
    } else if (t === "all") {
      body.innerHTML = `<div class="card st"><h3>Visible text <span class="act"><button class="ghost" data-copy-all><svg viewBox="0 0 24 24"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/></svg><span>Copy</span></button></span></h3><pre class="pre">${esc(R.text.all)}</pre></div>`;
      $("[data-copy-all]", body).addEventListener("click", () => copy(R.text.all, "Text copied"));
    } else {
      const rd = S.readability || {};
      body.innerHTML = `<div class="grid g2">
        <div class="card st"><h3>Keywords <span class="act"><span class="pill">YAKE</span></span></h3><div class="cloud">${kw.map(k => `<span style="font-size:${12 + 16 * Math.sqrt((1 / (k[1] + 1e-6)) / kmax)}px" title="score ${k[1]}">${esc(k[0])}</span>`).join("") || `<span class="muted">—</span>`}</div></div>
        <div class="card st"><h3>Readability <span class="act"><span class="pill">textstat</span></span></h3>${Object.keys(rd).length ? `<div class="kvt">${Object.entries(rd).map(([k, v]) => `<div>${esc(k)}</div><div><b>${esc(v)}</b></div>`).join("")}</div>` : `<div class="empty">English text only</div>`}
          ${S.languages && S.languages.length ? `<h3 style="margin-top:18px">Language</h3>${bars(S.languages.map(l => [l.name, l.p]), "var(--L-content)", { pct: true })}` : ""}</div>
        <div class="card st"><h3>Top words</h3>${bars((S.top_words || []).slice(0, 24), "var(--L-content)")}</div>
        <div class="card st"><h3>Top phrases</h3>${bars((S.top_phrases || []).slice(0, 24), "var(--teal)")}</div></div>`;
    }
  };
  wireTabs(el, show); show("article");
});

/* ---------------------------------------------------------------- headings */
section("headings", "content", "Headings", R => R.headings.items.length, (R, el) => {
  const H = R.headings;
  el.innerHTML = secTitle("Headings", gColor("content")) + `
    <div class="stats">${Object.entries(H.counts).map(([k, v]) => stat(k, v, "var(--L-content)")).join("")}</div>
    ${H.issues.length ? `<div class="chips st" style="margin-top:14px">${H.issues.map(i => `<span class="chip warn">${esc(i)}</span>`).join("")}</div>` : ""}
    <div class="card st" style="margin-top:16px"><h3>Outline</h3>${H.items.length ? `<ul class="outline">${H.items.map(x => `<li style="--lv:${x.level}"><span class="lv">H${x.level}</span><span>${esc(x.text) || `<i class="muted">empty</i>`}</span>${x.id ? `<span class="mono muted">#${esc(x.id)}</span>` : ""}</li>`).join("")}</ul>` : `<div class="empty">No headings</div>`}</div>`;
});

/* ---------------------------------------------------------------- tables */
section("tables", "content", "Tables", R => R.tables.total, (R, el) => {
  const T = R.tables.items;
  el.innerHTML = secTitle("Tables", gColor("content"), ["BeautifulSoup", "pandas (export)"]) + (T.length ? T.map((t, i) => `
    <div class="card st" style="--d:${i};margin-bottom:16px"><h3>Table ${i + 1} <span class="cnt">${t.row_count} × ${t.col_count}</span>${t.caption ? `<span class="muted" style="text-transform:none;letter-spacing:0">· ${esc(t.caption)}</span>` : ""}${t.layout ? `<span class="pill">layout</span>` : ""}
      <span class="act"><button class="ghost" data-csv="${i}"><svg viewBox="0 0 24 24"><path d="M12 4v11m0 0-4-4m4 4 4-4M5 20h14"/></svg><span>CSV</span></button></span></h3>
      <div class="tbl-wrap" style="max-height:420px"><table class="t">${t.headers.length ? `<thead><tr>${t.headers.map(x => `<th>${esc(x)}</th>`).join("")}</tr></thead>` : ""}<tbody>${t.rows.slice(0, 200).map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div></div>`).join("") : `<div class="empty">No tables on this page</div>`);
  el.addEventListener("click", e => {
    const b = e.target.closest("[data-csv]"); if (!b) return;
    const t = T[+b.dataset.csv], w = t.col_count, head = t.headers.length ? t.headers : Array.from({ length: w }, (_, j) => "col" + (j + 1));
    downloadCSV(t.rows.map(r => Object.fromEntries(head.map((hd, j) => ["c" + j, r[j]]))), head.map((hd, j) => ({ key: "c" + j, label: hd })), `table-${+b.dataset.csv + 1}`);
  });
});

/* ---------------------------------------------------------------- lists & blocks */
section("blocks", "content", "Lists & blocks", R => R.blocks.lists.length + R.blocks.quotes.length + R.blocks.code.length, (R, el) => {
  const B = R.blocks;
  const card = (title, n, inner, d) => `<div class="card st" style="--d:${d}"><h3>${title} <span class="cnt">${nf(n)}</span></h3>${n ? inner : `<div class="empty">None</div>`}</div>`;
  el.innerHTML = secTitle("Lists & blocks", gColor("content")) + `<div class="grid g2">
    ${card("Lists", B.lists.length, `<div style="max-height:520px;overflow:auto">${B.lists.slice(0, 80).map(l => `<div style="margin-bottom:14px"><div class="chips" style="margin-bottom:6px"><span class="pill">${l.type}</span><span class="pill">${l.count} items</span>${l.landmark ? `<span class="pill teal">${l.landmark}</span>` : ""}</div><${l.type} style="margin:0;padding-left:20px;font-size:13.5px">${l.items.slice(0, 30).map(x => `<li>${esc(x)}</li>`).join("")}</${l.type}></div>`).join("")}</div>`, 1)}
    ${card("Quotes", B.quotes.length, B.quotes.map(q => `<blockquote class="prose" style="margin:0 0 12px;border-left:3px solid var(--gold);padding-left:14px;font-size:14px">${esc(q.text)}${q.cite ? `<div class="mono muted">${esc(q.cite)}</div>` : ""}</blockquote>`).join(""), 2)}
    ${card("Code blocks", B.code.length, B.code.map(c => `<div style="margin-bottom:12px">${c.lang ? `<span class="pill violet">${esc(c.lang)}</span>` : ""}<pre class="pre" style="margin-top:6px;max-height:260px">${esc(c.code)}</pre></div>`).join(""), 3)}
    ${card("Definitions", B.definitions.length, B.definitions.map(d => `<div class="kvt" style="margin-bottom:12px">${d.map(([k, v]) => `<div>${esc(k)}</div><div>${esc(v)}</div>`).join("")}</div>`).join(""), 4)}
    ${card("Dates & times", B.times.length, `<div class="kvt">${B.times.map(t => `<div>${esc(t.datetime || "")}</div><div>${esc(t.text)}</div>`).join("")}</div>`, 5)}
    ${card("Expandable", B.details.length, B.details.map(d => `<details style="margin-bottom:8px"><summary style="font-weight:600;cursor:pointer">${esc(d.summary)}</summary><p style="font-size:13.5px;color:var(--ink-2)">${esc(d.text)}</p></details>`).join(""), 6)}
    ${card("Emphasis", B.emphasis.length, `<div class="cloud">${B.emphasis.map(([t, n]) => `<span style="font-size:${12 + Math.min(10, n * 2)}px">${esc(t)}</span>`).join("")}</div>`, 7)}
    ${card("Inline code · abbreviations · addresses", B.inline_code.length + B.abbr.length + B.addresses.length, `<div class="chips">${B.inline_code.map(([c]) => `<span class="chip">${esc(c)}</span>`).join("")}${B.abbr.map(a => `<span class="chip teal" title="${esc(a.title)}">${esc(a.abbr)}</span>`).join("")}</div>${B.addresses.map(a => `<p style="font-size:13.5px">${esc(a)}</p>`).join("")}`, 8)}
  </div>`;
});

/* ---------------------------------------------------------------- forms */
section("forms", "content", "Forms", R => R.forms.items.length, (R, el) => {
  const F = R.forms;
  el.innerHTML = secTitle("Forms", gColor("content")) + `<div class="stats">${stat("Forms", F.items.length, "var(--L-content)")}${stat("Fields", F.total_fields, "var(--L-content)")}${stat("Buttons", F.buttons.length, "var(--L-content)")}</div>
  <div class="stack" style="margin-top:16px">${F.items.map((f, i) => `<div class="card st" style="--d:${i}"><h3>${esc(f.role)} <span class="pill ${f.method === "POST" ? "gold" : ""}">${f.method}</span><span class="mono" style="text-transform:none;letter-spacing:0;color:var(--ink-2)">${esc(f.action)}</span></h3>
    <div class="tbl-wrap"><table class="t"><thead><tr><th>Field</th><th>Type</th><th>Name</th><th>Label / placeholder</th><th>Rules</th></tr></thead><tbody>${f.fields.map(x => `<tr><td><span class="pill violet">${esc(x.tag)}</span></td><td class="mono">${esc(x.type || "")}</td><td class="mono">${esc(x.name || x.id || "")}</td><td>${esc(x.label || x.placeholder || x.text || "")}${x.options ? `<div class="muted" style="font-size:12px">${esc(x.options.slice(0, 8).join(" · "))}${x.options.length > 8 ? " …" : ""}</div>` : ""}${x.value ? `<div class="mono muted">= ${esc(x.value)}</div>` : ""}</td><td>${x.required ? `<span class="pill bad">required</span>` : ""}${x.pattern ? `<span class="pill">pattern</span>` : ""}${x.autocomplete ? `<span class="pill">${esc(x.autocomplete)}</span>` : ""}</td></tr>`).join("")}</tbody></table></div></div>`).join("") || `<div class="empty">No forms</div>`}
  ${F.loose_fields.length ? `<div class="card st"><h3>Fields outside forms <span class="cnt">${F.loose_fields.length}</span></h3><div class="chips">${F.loose_fields.map(x => `<span class="chip">${esc(x.type)} ${esc(x.name || x.id || x.placeholder || "")}</span>`).join("")}</div></div>` : ""}
  ${F.buttons.length ? `<div class="card st"><h3>Buttons <span class="cnt">${F.buttons.length}</span></h3><div class="chips">${F.buttons.slice(0, 150).map(b => `<span class="chip">${esc(b)}</span>`).join("")}</div></div>` : ""}</div>`;
});

/* ---------------------------------------------------------------- links */
section("links", "links", "Links", R => R.links.total, (R, el) => {
  const L = R.links;
  el.innerHTML = secTitle("Links", gColor("links"), ["BeautifulSoup", "tldextract"]) + `
  <div class="stats">${stat("Total", L.total, "var(--L-links)")}${stat("Unique", L.unique, "var(--L-links)")}${stat("Internal", L.internal, "var(--L-links)")}${stat("External", L.external, "var(--L-links)")}${stat("Nofollow", L.nofollow, "var(--L-links)")}${stat("No text", L.empty_text, "var(--L-links)")}</div>
  <div class="grid" style="grid-template-columns:minmax(0,1fr) 300px;margin-top:16px">
    <div class="card st lt"></div>
    <div class="stack"><div class="card st"><h3>External domains <span class="cnt">${L.domains.length}</span></h3>${bars(L.domains.slice(0, 18), "var(--L-links)")}</div>
    <div class="card st"><h3>Kinds</h3>${bars(Object.entries(L.kinds).sort((a, b) => b[1] - a[1]), "var(--teal)")}</div></div></div>`;
  const kind = k => r => r.kind === k;
  dataTable($(".lt", el), {
    rows: L.items, csvName: "links",
    filters: [{ key: "all", label: "All", test: () => true }, { key: "int", label: "Internal", test: r => r.scope === "internal" }, { key: "ext", label: "External", test: r => r.scope === "external" },
      { key: "file", label: "Files", test: kind("file") }, { key: "email", label: "Email", test: kind("email") }, { key: "phone", label: "Phone", test: kind("phone") }, { key: "anchor", label: "Anchors", test: kind("anchor") }, { key: "nf", label: "Nofollow", test: r => r.nofollow }],
    searchKeys: ["url", "text", "host"],
    cols: [
      { key: "text", label: "Text", render: r => r.text ? esc(r.text) : `<span class="muted">${r.img ? "(image)" : "—"}</span>` },
      { key: "url", label: "URL", render: r => `<a class="mono trunc" style="max-width:360px" title="${esc(r.url)}" href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">${esc(r.url.replace(/^https?:\/\//, ""))}</a>` },
      { key: "kind", label: "Kind", render: r => `<span class="pill ${r.scope === "external" ? "gold" : r.scope === "internal" ? "teal" : ""}">${esc(r.kind)}${r.scope !== "—" ? " · " + r.scope.slice(0, 3) : ""}</span>` },
      { key: "landmark", label: "In", render: r => r.landmark ? `<span class="pill">${r.landmark}</span>` : "" },
      { key: "rel", label: "Rel", render: r => `<span class="mono muted">${esc(r.rel || "")}${r.target ? " " + esc(r.target) : ""}</span>` },
      { key: "times", label: "×", num: true },
      { key: "host", label: "Host", render: () => "" },
    ].filter(c => c.label !== "Host"),
  });
});

/* ---------------------------------------------------------------- images */
section("images", "links", "Images", R => R.images.total + R.images.svg_total, (R, el) => {
  const I = R.images, bg = R.css.bg_images || [], icons = R.meta.icons || [];
  el.innerHTML = secTitle("Images", gColor("links")) + `
  <div class="stats">${stat("Images", I.total, "var(--L-links)")}${stat("Unique", I.unique, "var(--L-links)")}${stat("Inline SVG", I.svg_total, "var(--L-links)")}${stat("CSS backgrounds", bg.length, "var(--L-style)")}${stat("Missing alt", I.missing_alt, "var(--bad)")}${stat("Lazy", I.lazy, "var(--L-links)")}</div>
  <div class="chips st" style="margin:14px 0">${I.formats.map(([f, n]) => `<span class="chip">${esc(f)} <b>${n}</b></span>`).join("")}</div>
  ${tabs([["img", "Images", I.total], ["svg", "SVG", I.svg_total], ["bg", "CSS backgrounds", bg.length], ["icons", "Icons & social", icons.length + (R.meta.og["og:image"] ? 1 : 0)], ["list", "Table"]], "img")}
  <div class="tabbody"></div>`;
  const body = $(".tabbody", el);
  const show = t => {
    if (t === "img") {
      body.innerHTML = I.items.length ? `<div class="masonry">${I.items.slice(0, 400).map((x, i) => `<figure class="imgcard st" style="--d:${Math.min(i, 30)}" data-i="${i}"><div class="ph" ${x.format === "svg" ? 'style="padding:22px 30%"' : ""}>${imgTag(x.url, x.alt, R.final_url)}</div><figcaption class="meta"><div class="alt">${x.alt ? esc(x.alt) : x.alt === "" ? `<span class="muted">empty alt (decorative)</span>` : `<span style="color:var(--bad)">no alt text</span>`}</div><div class="tags"><span class="pill">${esc(x.format)}</span>${x.natural ? `<span class="pill">${x.natural[0]}×${x.natural[1]}</span>` : x.width ? `<span class="pill">${esc(x.width)}×${esc(x.height || "?")}</span>` : ""}${x.lazy ? `<span class="pill teal">lazy</span>` : ""}${x.srcset.length ? `<span class="pill gold">srcset ${x.srcset.length}</span>` : ""}</div></figcaption></figure>`).join("")}</div>` : `<div class="empty">No &lt;img&gt; tags</div>`;
    } else if (t === "svg") {
      body.innerHTML = I.svgs.length ? `<div class="icons-grid">${I.svgs.map((s, i) => `<div class="icon-tile st" style="--d:${Math.min(i, 40)}" title="${esc(s.title || s.label || "")} · ${s.chars} chars" data-svg="${i}">${s.markup ? `<img alt="" src="data:image/svg+xml;charset=utf-8,${encodeURIComponent(s.markup.includes("xmlns") ? s.markup : s.markup.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"'))}">` : `<span class="mono muted">${kb(s.chars)}</span>`}</div>`).join("")}</div>` : `<div class="empty">No inline SVG</div>`;
    } else if (t === "bg") {
      body.innerHTML = bg.length ? `<div class="masonry">${bg.slice(0, 300).map((b, i) => `<figure class="imgcard st" style="--d:${Math.min(i, 30)}"><div class="ph">${imgTag(b.url, "", R.final_url)}</div><figcaption class="meta"><div class="tags"><span class="pill gold">${esc(b.prop)}</span><span class="pill">${esc(b.source)}</span></div></figcaption></figure>`).join("")}</div>` : `<div class="empty">No background images in CSS</div>`;
    } else if (t === "icons") {
      const og = R.meta.og["og:image"], tw = R.meta.twitter["twitter:image"];
      body.innerHTML = `<div class="icons-grid">${icons.map(ic => `<a class="icon-tile st" href="${esc(ic.href)}" target="_blank" rel="noopener noreferrer" title="${esc(ic.rel)} ${esc(ic.sizes || "")}">${imgTag(ic.href, ic.rel, R.final_url)}</a>`).join("")}</div>
        ${og || tw ? `<div class="grid g2" style="margin-top:16px">${og ? `<div class="card st"><h3>og:image</h3>${imgTag(og, "Open Graph image", R.final_url, 'style="max-width:100%;border-radius:10px"')}</div>` : ""}${tw ? `<div class="card st"><h3>twitter:image</h3>${imgTag(tw, "Twitter image", R.final_url, 'style="max-width:100%;border-radius:10px"')}</div>` : ""}</div>` : ""}`;
    } else {
      body.innerHTML = `<div class="card st"></div>`;
      dataTable($(".card", body), {
        rows: I.items, csvName: "images", searchKeys: ["url", "alt"],
        filters: [{ key: "all", label: "All", test: () => true }, { key: "noalt", label: "No alt", test: r => r.alt_missing }, { key: "lazy", label: "Lazy", test: r => r.lazy }, { key: "nodim", label: "No size", test: r => !(r.width && r.height) }],
        cols: [{ key: "url", label: "Image", render: r => `<div style="display:flex;gap:10px;align-items:center"><span style="width:44px;height:44px;flex:none;border-radius:8px;overflow:hidden;background:var(--paper-2);display:grid;place-items:center">${imgTag(r.url, "", R.final_url, 'style="max-width:44px;max-height:44px;opacity:1"')}</span><a class="mono trunc" style="max-width:380px" href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">${esc(r.is_data ? "data:" + r.format : r.url)}</a></div>` },
          { key: "alt", label: "Alt", render: r => r.alt_missing ? `<span class="pill bad">missing</span>` : esc(r.alt) },
          { key: "format", label: "Format" }, { key: "width", label: "Size", render: r => r.natural ? `${r.natural[0]}×${r.natural[1]}` : r.width ? `${esc(r.width)}×${esc(r.height || "?")}` : "—" },
          { key: "loading", label: "Loading" }, { key: "landmark", label: "In" }],
      });
    }
  };
  wireTabs(el, show); show("img");
  el.addEventListener("click", e => {
    const c = e.target.closest(".imgcard[data-i]"); if (!c) return;
    const x = I.items[+c.dataset.i];
    lightbox(`<div class="lb"><div class="im">${imgTag(x.url, x.alt, R.final_url, 'style="opacity:1"')}</div><div class="inf"><h3 class="h3">Image</h3><div class="kvt">${[["alt", x.alt ?? "(missing)"], ["format", x.format], ["natural", x.natural ? x.natural.join("×") : "—"], ["displayed", x.displayed ? x.displayed.join("×") : "—"], ["attrs", (x.width || "?") + "×" + (x.height || "?")], ["loading", x.loading || "—"], ["caption", x.caption || "—"], ["srcset", x.srcset.map(s => s.descriptor).join(", ") || "—"]].map(([k, v]) => `<div>${k}</div><div>${esc(v)}</div>`).join("")}</div><p class="mono" style="font-size:11px;overflow-wrap:anywhere;margin-top:14px">${esc(x.is_data ? "inline data URI" : x.url)}</p><div class="chips">${x.is_data ? "" : `<a class="btn small" href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">Open</a><button class="btn small line" data-copy="${esc(x.url)}">Copy URL</button>`}<button class="btn small line" data-close>Close</button></div></div></div>`);
  });
});

/* ---------------------------------------------------------------- media */
section("media", "links", "Media & embeds", R => R.counts.media, (R, el) => {
  const M = R.media;
  const list = (rows, f) => rows.length ? rows.map(f).join("") : `<div class="empty">None</div>`;
  el.innerHTML = secTitle("Media & embeds", gColor("links")) + `<div class="stats">${stat("Videos", M.videos.length, "var(--L-links)")}${stat("Audio", M.audios.length, "var(--L-links)")}${stat("Iframes", M.iframes.length, "var(--L-links)")}${stat("Embeds", M.embeds.length, "var(--L-links)")}${stat("Canvas", M.canvas, "var(--L-links)")}</div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card st"><h3>Iframes</h3>${list(M.iframes, f => `<div style="padding:8px 0;border-bottom:1px solid #eef1f6"><span class="pill teal">${esc(f.kind)}</span> <span>${esc(f.title || "")}</span><div class="mono muted trunc"><a href="${esc(f.src)}" target="_blank" rel="noopener noreferrer">${esc(f.src || "(no src)")}</a></div></div>`)}</div>
    <div class="card st"><h3>Video</h3>${list(M.videos, v => `<div style="padding:8px 0;border-bottom:1px solid #eef1f6">${v.poster ? imgTag(v.poster, "poster", R.final_url, 'style="max-width:160px;border-radius:8px;opacity:1"') : ""}<div class="chips" style="margin:6px 0">${["autoplay", "muted", "loop", "controls"].filter(k => v[k]).map(k => `<span class="pill">${k}</span>`).join("")}</div>${v.sources.map(s => `<div class="mono trunc"><a href="${esc(s)}" target="_blank" rel="noopener noreferrer">${esc(s)}</a></div>`).join("")}</div>`)}</div>
    <div class="card st"><h3>Audio</h3>${list(M.audios, a => a.sources.map(s => `<div class="mono trunc"><a href="${esc(s)}" target="_blank" rel="noopener noreferrer">${esc(s)}</a></div>`).join(""))}</div>
    <div class="card st"><h3>Embed & object</h3>${list(M.embeds, e => `<div class="mono trunc">${esc(e.tag)} ${esc(e.type || "")} ${esc(e.src || "")}</div>`)}</div></div>`;
});
