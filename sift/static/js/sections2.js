/* Section renderers, part 2: style, structure, data, network, export */

/* ---------------------------------------------------------------- colours */
section("colors", "style", "Colours", R => R.counts.colors, (R, el) => {
  const C = R.css.colors, V = (R.render || {}).visible_colors || [], P = R.palette || [];
  const pairs = (R.render || {}).contrast || [], shotPal = (R.render || {}).screenshot_palette || [];
  let fmt = "hex";
  const groups = ["all", "text", "background", "border", "fill", "shadow", "variable", "other"];
  const gCount = g => g === "all" ? C.length : C.filter(c => c.props[g]).length;
  el.innerHTML = secTitle("Colours", gColor("style"), LIBS(R, "style").concat(R.rendered ? ["computed styles"] : [])) + `
  <div class="card st"><h3>Palette <span class="act mono muted">${R.rendered ? "weighted by area on screen" : "grouped from CSS"}</span></h3>
    <div class="bigpal">${P.map((c, i) => `<button type="button" style="--c:${c.hex};--fc:${fg(c.hex)};--d:${i}" data-copy="${c.hex}">${c.hex}<small>${(c.share * 100).toFixed(1)}% · ${c.members.length} shade${c.members.length > 1 ? "s" : ""}</small></button>`).join("")}</div></div>
  ${shotPal.length ? `<div class="card st" style="margin-top:16px"><h3>From the screenshot <span class="act"><span class="pill">Pillow median-cut</span></span></h3><div class="palette-strip">${shotPal.map(c => `<button type="button" data-copy="${c.hex}" style="--c:${c.hex};--w:${Math.max(1, Math.round(c.share * 100))};--fc:${fg(c.hex)}"><span>${c.hex}</span></button>`).join("")}</div></div>` : ""}
  ${pairs.length ? `<div class="card st" style="margin-top:16px"><h3>Text contrast <span class="cnt">${pairs.length}</span> <span class="act"><span class="pill ok">${pairs.filter(p => p.aa).length} AA</span> <span class="pill bad">${pairs.filter(p => !p.aa).length} fail</span></span></h3>
    <div class="pairs">${pairs.slice(0, 24).map(p => `<div class="pair"><div class="s" style="background:${p.bg};color:${p.fg};font-size:${Math.min(22, Math.max(13, p.size))}px;font-weight:${p.weight}">${esc(p.sample || "Aa")}</div><div class="d"><span>${p.fg} / ${p.bg}</span><span class="pill ${p.aaa ? "ok" : p.aa ? "teal" : "bad"}">${p.ratio}:1 ${p.aaa ? "AAA" : p.aa ? "AA" : "fail"}</span></div></div>`).join("")}</div></div>` : ""}
  ${V.length ? `<div class="card st" style="margin-top:16px"><h3>Visible colours <span class="cnt">${V.length}</span></h3>${bars(V.slice(0, 16).map(c => [c.hex + "  " + Object.keys(c.props).join(" · "), c.share]), "var(--L-style)", { pct: true })}</div>` : ""}
  <div class="card st" style="margin-top:16px"><h3>Every colour in the code <span class="cnt">${C.length}</span><span class="act"><span class="filt fmt"><button type="button" class="on" data-fmt="hex">HEX</button><button type="button" data-fmt="rgb">RGB</button><button type="button" data-fmt="hsl">HSL</button></span></span></h3>
    <div class="filt grp" style="margin-bottom:14px">${groups.map(g => `<button type="button" data-g="${g}" class="${g === "all" ? "on" : ""}">${g}<span class="n">${gCount(g)}</span></button>`).join("")}</div>
    <div class="swatches"></div></div>
  ${R.css.gradients.length ? `<div class="card st" style="margin-top:16px"><h3>Gradients <span class="cnt">${R.css.gradients.length}</span></h3><div class="grid g3">${R.css.gradients.map(([g, n]) => `<div><div class="grad" style="background:${esc(g)}"></div><div class="mono muted" style="font-size:10px;margin-top:4px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis" title="${esc(g)}">${esc(g)}</div></div>`).join("")}</div></div>` : ""}`;
  const box = $(".swatches", el);
  let grp = "all";
  const draw = () => {
    const rows = C.filter(c => grp === "all" || c.props[grp]).slice(0, 400);
    box.innerHTML = rows.map((c, i) => `<div class="swatch" style="--c:${c.hex};--fc:${fg(c.hex)};--d:${Math.min(i, 60)}" data-copy="${c[fmt]}" title="${esc(c.raw.join("  "))}"><div class="c"><b>${c.count}×</b></div><div class="i"><div class="hx">${esc(c[fmt])}</div><div class="sub">${esc(c.name)}${c.alpha < 1 ? " · α " + c.alpha : ""}</div><div class="use">${Object.keys(c.props).map(p => `<span class="pill">${p}</span>`).join("")}</div></div></div>`).join("") || `<div class="empty">None</div>`;
  };
  $(".grp", el).addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; grp = b.dataset.g; $$(".grp button", el).forEach(x => x.classList.toggle("on", x === b)); draw(); });
  $(".fmt", el).addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; fmt = b.dataset.fmt; $$(".fmt button", el).forEach(x => x.classList.toggle("on", x === b)); draw(); });
  draw();
});

/* ---------------------------------------------------------------- typography */
section("type", "style", "Typography", R => R.counts.fonts, (R, el) => {
  const F = R.fonts, G = R.google_fonts || [];
  // load detected Google Fonts so specimens render in the real face
  G.slice(0, 8).forEach(g => { if (!document.querySelector(`link[data-gf="${CSS.escape(g.family)}"]`)) { const l = document.createElement("link"); l.rel = "stylesheet"; l.dataset.gf = g.family; l.href = `https://fonts.googleapis.com/css2?family=${encodeURIComponent(g.family)}&display=swap`; document.head.appendChild(l); } });
  const fams = (F.rendered || F.declared.filter(f => !f.generic).map(f => ({ family: f.family, count: f.count }))).slice(0, 12);
  const px0 = s => /rem|em/.test(s) ? parseFloat(s) * 16 : parseFloat(s);
  const sizes = (F.rendered_sizes || F.sizes.filter(([s]) => /^[\d.]+(px|rem|em)$/.test(s.trim()))).slice().sort((a, b) => px0(b[0]) - px0(a[0])).slice(0, 14);
  const px = s => /rem|em/.test(s) ? parseFloat(s) * 16 : parseFloat(s);
  el.innerHTML = secTitle("Typography", gColor("style"), ["tinycss2"].concat(R.rendered ? ["computed styles", "document.fonts"] : [])) + `
  <div class="fonts">${fams.map((f, i) => `<div class="font-card st" style="--d:${i}"><div class="spec" style="font-family:'${esc(f.family)}',var(--f-body)">Aa</div><div class="nm">${esc(f.family)}</div><div class="mono muted" style="font-size:11px">${f.share != null ? (f.share * 100).toFixed(1) + "% of text" : f.count + " declarations"}</div><div class="sample" style="font-family:'${esc(f.family)}',var(--f-body)">The quick brown fox jumps over the lazy dog</div></div>`).join("") || `<div class="empty">No fonts</div>`}</div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card st"><h3>Size scale</h3><div class="scale">${sizes.slice(0, 12).map(([s, v]) => `<div><span>${esc(s)}${typeof v === "number" && v < 1 ? " · " + (v * 100).toFixed(0) + "%" : " · " + v + "×"}</span><span style="font-size:${Math.min(56, Math.max(9, px(s) || 14))}px;line-height:1.15">Sift</span></div>`).join("") || `<span class="muted">—</span>`}</div></div>
    <div class="stack"><div class="card st"><h3>Weights</h3>${bars((F.rendered_weights || F.weights).map(([k, v]) => [k, v]), "var(--L-style)", { pct: !!F.rendered_weights })}</div>
      <div class="card st"><h3>Declared families <span class="cnt">${F.declared.length}</span></h3>${bars(F.declared.slice(0, 14).map(f => [f.family, f.count]), "var(--L-style)")}</div>
      ${F.line_heights.length ? `<div class="card st"><h3>Line heights</h3>${bars(F.line_heights.slice(0, 10), "var(--L-style)")}</div>` : ""}</div>
    ${G.length ? `<div class="card st"><h3>Google Fonts <span class="cnt">${G.length}</span></h3>${G.map(g => `<div style="padding:6px 0;border-bottom:1px solid #eef1f6"><b>${esc(g.family)}</b> <span class="mono muted">${esc(g.spec)}</span></div>`).join("")}</div>` : ""}
    ${F.loaded_faces ? `<div class="card st"><h3>Loaded by the browser <span class="cnt">${F.loaded_faces.length}</span></h3>${F.loaded_faces.map(f => `<div style="padding:6px 0;border-bottom:1px solid #eef1f6"><b>${esc(f.family)}</b> <span class="mono muted">${esc(f.variants.join(", "))}</span></div>`).join("")}</div>` : ""}
    <div class="card st full"><h3>@font-face <span class="cnt">${F.faces.length}</span></h3>${F.faces.length ? `<div class="tbl-wrap" style="max-height:360px"><table class="t"><thead><tr><th>Family</th><th>Weight</th><th>Style</th><th>Display</th><th>Formats</th><th>Source</th></tr></thead><tbody>${F.faces.map(f => `<tr><td><b>${esc(f.family)}</b></td><td class="mono">${esc(f.weight)}</td><td class="mono">${esc(f.style)}</td><td class="mono">${esc(f.display)}</td><td>${f.formats.map(x => `<span class="pill">${esc(x)}</span>`).join(" ")}</td><td class="mono muted trunc" style="max-width:320px">${esc(f.src[0] || "")}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">No @font-face rules</div>`}</div>
  </div>`;
});

/* ---------------------------------------------------------------- css */
section("css", "style", "CSS", R => R.css.stats.rules, (R, el) => {
  const S = R.css, st = S.stats;
  const bps = S.breakpoints.map(([k]) => +k.match(/\d+/)[0]).filter((v, i, a) => a.indexOf(v) === i);
  const maxBp = Math.max(1600, ...bps);
  el.innerHTML = secTitle("CSS", gColor("style"), ["tinycss2", "curl_cffi"]) + `
  <div class="stats">${stat("Files", S.files.length, "var(--L-style)")}${stat("Rules", st.rules, "var(--L-style)")}${stat("Selectors", st.selectors, "var(--L-style)")}${stat("Declarations", st.declarations, "var(--L-style)")}${stat("Properties", st.unique_properties, "var(--L-style)")}${stat("Variables", S.variable_count, "var(--L-style)")}${stat("!important", st.important, "var(--L-style)")}${stat("Animations", S.keyframes.length, "var(--L-style)")}</div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card st full"><h3>Breakpoints <span class="cnt">${bps.length}</span></h3>${bps.length ? `<div class="bp">${bps.map(b => `<i style="left:${(b / maxBp * 100).toFixed(2)}%"><span>${b}px</span></i>`).join("")}</div><div class="mono muted" style="display:flex;justify-content:space-between;font-size:10px;margin-top:4px"><span>0</span><span>${maxBp}px</span></div>` : `<div class="empty">No width media queries</div>`}</div>
    <div class="card st"><h3>Stylesheets</h3>${S.files.length ? S.files.map(f => `<div style="padding:7px 0;border-bottom:1px solid #eef1f6;font-size:12.5px"><div class="mono trunc"><a href="${esc(f.url)}" target="_blank" rel="noopener noreferrer">${esc(f.url)}</a></div><div class="chips" style="margin-top:4px"><span class="pill ${f.status === 200 ? "ok" : "bad"}">${f.status || "error"}</span><span class="pill">${kb(f.bytes)}</span>${f.rules != null ? `<span class="pill">${nf(f.rules)} rules</span><span class="pill">${nf(f.new_colors)} new colours</span>` : ""}</div></div>`).join("") : `<div class="empty">Only inline CSS</div>`}</div>
    <div class="card st"><h3>Top properties</h3>${bars(S.properties.slice(0, 16), "var(--L-style)")}</div>
    <div class="card st full vt"></div>
    <div class="card st"><h3>Shadows <span class="cnt">${S.shadows.length}</span></h3><div class="grid g2">${S.shadows.slice(0, 10).map(([s]) => `<div class="shadow-box" style="box-shadow:${esc(s)}" title="${esc(s)}">${esc(s.slice(0, 40))}</div>`).join("") || `<span class="muted">—</span>`}</div></div>
    <div class="card st"><h3>Corner radii <span class="cnt">${S.radii.length}</span></h3><div style="display:flex;flex-wrap:wrap;gap:14px">${S.radii.slice(0, 12).map(([r, n]) => `<div style="text-align:center"><div class="radius-box" style="border-radius:${esc(r)}"></div><div class="mono muted" style="font-size:10px;margin-top:4px">${esc(r)} ×${n}</div></div>`).join("") || `<span class="muted">—</span>`}</div></div>
    <div class="card st"><h3>Keyframes <span class="cnt">${S.keyframes.length}</span></h3><div class="chips">${S.keyframes.map(k => `<span class="chip">${esc(k)}</span>`).join("") || `<span class="muted">—</span>`}</div>
      <h3 style="margin-top:18px">z-index</h3><div class="chips">${S.z_index.map(([z, n]) => `<span class="chip">${esc(z)} <b>×${n}</b></span>`).join("") || `<span class="muted">—</span>`}</div></div>
    <div class="card st"><h3>Media queries <span class="cnt">${S.media.length}</span></h3>${bars(S.media.slice(0, 14), "var(--L-style)")}</div>
    <div class="card st full"><h3>At-rules</h3><div class="chips">${Object.entries(st.at_rules).map(([k, v]) => `<span class="chip">@${esc(k)} <b>${v}</b></span>`).join("") || `<span class="muted">—</span>`}${S.imports.map(i => `<span class="chip teal">@import ${esc(i)}</span>`).join("")}</div></div>
  </div>`;
  const vt = $(".vt", el);
  vt.innerHTML = `<h3>Custom properties <span class="cnt">${S.variable_count}</span></h3><div></div>`;
  dataTable($("div", vt), { rows: S.variables, csvName: "css-variables", empty: "No CSS variables",
    cols: [{ key: "name", label: "Variable", render: r => `<span class="mono">${esc(r.name)}</span>` },
      { key: "value", label: "Value", render: r => `${r.color ? `<i class="sw" style="display:inline-block;width:14px;height:14px;border-radius:4px;vertical-align:-2px;margin-right:6px;background:${r.color};box-shadow:inset 0 0 0 1px rgba(0,0,0,.1)"></i>` : ""}<span class="mono">${esc(r.value)}</span>` },
      { key: "count", label: "Defined", num: true }] });
});

/* ---------------------------------------------------------------- parsers */
section("parsers", "dom", "Parsers", R => R.parsers.rows.length, (R, el) => {
  const P = R.parsers, E = R.parse_errors;
  const maxMs = Math.max(...P.rows.map(r => r.ms)) || 1;
  el.innerHTML = secTitle("Parsers", gColor("dom"), P.rows.map(r => r.lib)) + `
  <div class="card st"><h3>Same HTML, five parsers <span class="act mono muted">${kb(P.bytes)}</span></h3>
    <div class="tbl-wrap"><table class="t"><thead><tr><th>Parser</th><th>Time</th><th></th><th>Elements</th><th>Depth</th><th>Text chars</th><th>&lt;body&gt;</th></tr></thead><tbody>
    ${P.rows.map(r => `<tr><td><b>${esc(r.parser)}</b>${r.parser === P.fastest ? ` <span class="pill ok">fastest</span>` : ""}<div class="mono muted" style="font-size:10.5px">${esc(r.lib)}</div></td><td class="num">${r.ms} ms</td><td style="width:30%"><div class="barrow" style="grid-template-columns:1fr;--lc:var(--L-dom)"><span class="b"><i style="width:${(r.ms / maxMs * 100).toFixed(1)}%"></i></span></div></td><td class="num">${nf(r.elements)}</td><td class="num">${r.depth ?? "—"}</td><td class="num">${nf(r.text)}</td><td>${r.has_body ? "✓" : "—"}</td></tr>`).join("")}</tbody></table></div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card st"><h3>Where they disagree <span class="cnt">${P.diffs.length}</span></h3>${P.diffs.length ? `<div class="tbl-wrap" style="max-height:420px"><table class="t"><thead><tr><th>Tag</th>${P.rows.map(r => `<th>${esc(r.parser.replace("BeautifulSoup · ", "bs4 · "))}</th>`).join("")}</tr></thead><tbody>${P.diffs.map(d => `<tr><td class="mono"><b>${esc(d.tag)}</b></td>${P.rows.map(r => `<td class="num">${d.counts[r.parser] ?? 0}</td>`).join("")}</tr>`).join("")}</tbody></table></div>` : `<div class="empty">All parsers built identical trees</div>`}</div>
    <div class="card st"><h3>HTML5 parse errors <span class="cnt">${nf(E.total)}</span> <span class="act"><span class="pill">html5lib</span></span></h3>${E.by_code.length ? bars(E.by_code, "var(--bad)") : `<div class="empty">${E.skipped ? "Page too large to validate" : "Clean: no spec parse errors"}</div>`}</div>
    ${E.errors.length ? `<div class="card st full"><h3>Error log</h3><div class="tbl-wrap" style="max-height:440px"><table class="t"><thead><tr><th>Line</th><th>Col</th><th>Error</th><th>Context</th></tr></thead><tbody>${E.errors.map(x => `<tr><td class="num">${x.line}</td><td class="num">${x.col}</td><td>${esc(x.message)}<div class="mono muted" style="font-size:10px">${esc(x.code)}</div></td><td class="mono" style="font-size:11px">${esc(x.context)}</td></tr>`).join("")}</tbody></table></div></div>` : ""}
  </div>`;
});

/* ---------------------------------------------------------------- query */
const PRESETS = {
  css: ["a[href]", "img[src]", "h1, h2, h3", "meta[property^='og:']", "[class*='price']", "table tr", "button", "nav a", "script[src]", "[data-testid]"],
  xpath: ["//a/@href", "//img/@src", "//h1//text()", "count(//*)", "//meta/@name", "//*[@id]/@id", "//p[string-length(normalize-space()) > 120]", "//link[@rel='stylesheet']/@href"],
  regex: ["https?://[^\\s\"'<>]+", "[\\w.+-]+@[\\w-]+\\.[\\w.]+", "(?:₹|\\$|€|£)\\s?\\d[\\d,]*(?:\\.\\d+)?", "\\b\\d{4}-\\d{2}-\\d{2}\\b", "#[0-9a-fA-F]{6}\\b", "<!--[\\s\\S]*?-->"],
  parsel: ["a::attr(href)", "h1::text", "img::attr(alt)", "xpath://title/text()", "meta[name='description']::attr(content)", "li::text"],
};
section("query", "dom", "Query", null, (R, el) => {
  let mode = "css";
  el.innerHTML = secTitle("Query", gColor("dom"), ["soupsieve", "lxml XPath", "re", "parsel"]) + `
  <div class="card st">
    <div class="qbar">${tabs([["css", "CSS"], ["xpath", "XPath"], ["regex", "Regex"], ["parsel", "parsel"]], "css")}
      ${R.rendered ? `<label class="switch mini" style="margin-left:auto"><input type="checkbox" id="qRaw"><span class="track"><span class="knob"></span></span><span>Original HTML (before JS)</span></label>` : ""}</div>
    <form class="qbar qform"><div class="qin"><input id="qExpr" spellcheck="false" autocomplete="off" aria-label="Selector" placeholder="a[href]"><span class="flags" hidden><label class="mono muted" style="font-size:11px;margin-right:8px"><input type="checkbox" value="i" checked> i</label><label class="mono muted" style="font-size:11px;margin-right:8px"><input type="checkbox" value="t"> text only</label></span></div><button class="btn" type="submit">Run</button></form>
    <div class="presets"></div>
    <div class="qinfo mono muted" style="font-size:11.5px;margin-bottom:10px"></div>
    <div class="qres"></div></div>`;
  const presets = $(".presets", el), input = $("#qExpr", el), res = $(".qres", el), info = $(".qinfo", el), flags = $(".flags", el);
  const drawPresets = () => { presets.innerHTML = PRESETS[mode].map(p => `<button type="button">${esc(p)}</button>`).join(""); flags.hidden = mode !== "regex"; input.placeholder = PRESETS[mode][0]; };
  wireTabs(el, t => { mode = t; drawPresets(); res.innerHTML = ""; info.textContent = ""; input.focus(); });
  presets.addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; input.value = b.textContent; run(); });
  $(".qform", el).addEventListener("submit", e => { e.preventDefault(); run(); });
  async function run() {
    const expr = input.value.trim(); if (!expr) return;
    info.textContent = "Running…";
    const fl = $$(".flags input:checked", el).map(i => i.value).join("");
    const raw = $("#qRaw", el);
    try {
      const r = await fetch(`/api/scan/${R.id}/query`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode, expr, flags: fl, which: raw && raw.checked ? "raw" : "page" }) }).then(x => x.json());
      if (!r.ok) { info.innerHTML = `<span style="color:var(--bad)">${esc(r.error)}</span>`; res.innerHTML = ""; return; }
      info.textContent = r.kind === "value" ? `${r.lib} · ${r.ms} ms` : `${nf(r.total)} ${r.kind} · ${r.ms} ms · ${r.lib}${r.capped ? " · first 500 shown" : ""}`;
      if (r.kind === "value") { res.innerHTML = `<div class="qitem"><div style="font:600 34px var(--f-display)">${esc(r.value)}</div></div>`; return; }
      res.innerHTML = r.rows.slice(0, 300).map((x, i) => x.tag ? `<div class="qitem" style="--d:${Math.min(i, 20)}"><div class="top2"><span class="pill violet">${esc(x.tag)}</span><span class="trunc" title="${esc(x.path)}">${esc(x.path)}</span><button class="ghost" style="margin-left:auto;height:26px" data-copy="${esc(x.path)}">Copy path</button></div>${x.text ? `<div style="font-size:13.5px">${esc(x.text)}</div>` : ""}<pre>${esc(x.html)}</pre></div>`
        : x.before != null ? `<div class="qitem" style="--d:${Math.min(i, 20)}"><div class="ctx">…${esc(x.before)}<mark>${esc(x.value)}</mark>${esc(x.after)}…</div>${x.groups.length ? `<div class="chips" style="margin-top:6px">${x.groups.map((g, j) => `<span class="chip">$${j + 1} ${esc(g ?? "")}</span>`).join("")}</div>` : ""}</div>`
        : `<div class="qitem" style="--d:${Math.min(i, 20)}"><div class="mono" style="font-size:12.5px;overflow-wrap:anywhere">${/^https?:/.test(x.value) ? `<a href="${esc(x.value)}" target="_blank" rel="noopener noreferrer">${esc(x.value)}</a>` : esc(x.value)}</div></div>`).join("") || `<div class="empty">No matches</div>`;
    } catch (err) { info.textContent = "Query failed: " + err.message; }
  }
  drawPresets();
  const pre = sessionStorage.getItem("sift-q");
  if (pre) { sessionStorage.removeItem("sift-q"); input.value = pre; run(); }
});

/* ---------------------------------------------------------------- source */
section("source", "dom", "Source", R => R.response.bytes, (R, el) => {
  el.innerHTML = secTitle("Source", gColor("dom")) + `
  <div class="tools st">${R.rendered ? tabs([["page", "After JavaScript"], ["raw", "As served"]], "page") : ""}
    <label class="search"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg><input type="search" placeholder="Find in source" aria-label="Find in source"></label>
    <span class="mono muted srcinfo" style="font-size:11px"></span>
    <a class="ghost" style="margin-left:auto" href="/api/scan/${R.id}/export/html"><svg viewBox="0 0 24 24"><path d="M12 4v11m0 0-4-4m4 4 4-4M5 20h14"/></svg><span>Download</span></a></div>
  <div class="code st" tabindex="0" aria-label="HTML source"></div>`;
  const box = $(".code", el), info = $(".srcinfo", el);
  let lines = [];
  const load = async which => {
    box.innerHTML = `<span class="l muted">Loading…</span>`;
    const txt = await fetch(`/api/scan/${R.id}/source?which=${which}`).then(r => r.text());
    lines = txt.split("\n");
    const cap = 12000;
    box.innerHTML = lines.slice(0, cap).map(l => `<span class="l">${highlightLine(l.length > 3000 ? l.slice(0, 3000) + " …" : l)}</span>`).join("");
    info.textContent = `${nf(lines.length)} lines · ${kb(txt.length)}${lines.length > cap ? " · first " + nf(cap) + " lines shown" : ""}`;
  };
  if (R.rendered) wireTabs(el, load);
  let t;
  $("input", el).addEventListener("input", e => {
    clearTimeout(t); t = setTimeout(() => {
      const q = e.target.value.toLowerCase(); const ls = $$(".l", box);
      ls.forEach(l => l.classList.remove("hit"));
      if (!q) { info.textContent = info.textContent.split(" · found")[0]; return; }
      let first = null, n = 0;
      lines.slice(0, ls.length).forEach((l, i) => { if (l.toLowerCase().includes(q)) { ls[i].classList.add("hit"); n++; first = first || ls[i]; } });
      info.textContent = info.textContent.split(" · found")[0] + ` · found on ${n} lines`;
      if (first) first.scrollIntoView({ block: "center", behavior: "smooth" });
    }, 220);
  });
  load("page");
});

/* ---------------------------------------------------------------- meta & seo */
section("meta", "data", "Meta & SEO", R => R.counts.meta, (R, el) => {
  const m = R.meta, og = m.og, tw = m.twitter, fav = (m.icons[0] || {}).href;
  const title = m.title || "", desc = m.description || "";
  const kv = obj => Object.entries(obj).map(([k, v]) => `<div>${esc(k)}</div><div>${/^https?:/.test(v) ? `<a href="${esc(v)}" target="_blank" rel="noopener noreferrer">${esc(v)}</a>` : esc(v)}</div>`).join("");
  el.innerHTML = secTitle("Meta & SEO", gColor("data")) + `
  <div class="grid g2">
    <div class="card st"><h3>Search result preview</h3><div class="serp"><div class="s1">${fav ? imgTag(fav, "", R.final_url, 'style="opacity:1"') : `<img alt="">`}<div>${esc(host(R.final_url))}<small>${esc(R.final_url)}</small></div></div><div class="s2">${esc(title.length > 60 ? title.slice(0, 60) + "…" : title || "(no title)")}</div><div class="s3">${esc(desc.length > 160 ? desc.slice(0, 160) + "…" : desc || "(no description)")}</div></div>
      <div class="chips" style="margin-top:14px"><span class="chip ${title.length >= 10 && title.length <= 60 ? "ok" : "warn"}">title ${title.length}</span><span class="chip ${desc.length >= 50 && desc.length <= 160 ? "ok" : "warn"}">description ${desc.length}</span></div></div>
    <div class="card st"><h3>Social card</h3><div class="social">${og["og:image"] || tw["twitter:image"] ? `<div class="img" style="background-image:url('${esc(proxied(og["og:image"] || tw["twitter:image"], R.final_url))}')"></div>` : ""}<div class="b"><small>${esc(host(R.final_url))}</small><b>${esc(og["og:title"] || tw["twitter:title"] || title)}</b><p>${esc((og["og:description"] || tw["twitter:description"] || desc).slice(0, 140))}</p></div></div></div>
    <div class="card st"><h3>Essentials</h3><div class="kvt">${kv(Object.fromEntries([["title", m.title], ["description", m.description], ["lang", m.lang], ["charset", m.charset], ["viewport", m.viewport], ["robots", m.robots], ["canonical", m.canonical], ["generator", m.generator], ["author", m.author], ["keywords", m.keywords], ["theme-color", m.theme_color], ["manifest", m.manifest], ["base", m.base_href]].filter(x => x[1])))}</div></div>
    <div class="card st"><h3>Open Graph <span class="cnt">${Object.keys(og).length}</span></h3>${Object.keys(og).length ? `<div class="kvt">${kv(og)}</div>` : `<div class="empty">No og: tags</div>`}
      <h3 style="margin-top:18px">Twitter <span class="cnt">${Object.keys(tw).length}</span></h3>${Object.keys(tw).length ? `<div class="kvt">${kv(tw)}</div>` : `<div class="empty">No twitter: tags</div>`}</div>
    ${m.alternates.length || m.feeds.length ? `<div class="card st"><h3>Languages & feeds</h3><div class="kvt">${m.alternates.map(a => `<div>${esc(a.hreflang)}</div><div class="mono">${esc(a.href)}</div>`).join("")}${m.feeds.map(f => `<div>${esc(f.type)}</div><div class="mono">${esc(f.href)}</div>`).join("")}</div></div>` : ""}
    ${m.resource_hints.length ? `<div class="card st"><h3>Resource hints <span class="cnt">${m.resource_hints.length}</span></h3><div class="kvt">${m.resource_hints.map(x => `<div>${esc(x.rel)}${x.as ? " · " + esc(x.as) : ""}</div><div class="mono">${esc(x.href)}</div>`).join("")}</div></div>` : ""}
    <div class="card st full mt"></div><div class="card st full lt2"></div>
  </div>`;
  const mt = $(".mt", el);
  mt.innerHTML = `<h3>All meta tags <span class="cnt">${m.meta_tags.length}</span></h3><div></div>`;
  dataTable($("div", mt), { rows: m.meta_tags.map(t => ({ key: t.name || t.property || t["http-equiv"] || t.itemprop || (t.charset ? "charset" : ""), value: t.content || t.charset || "", attrs: Object.keys(t).join(" ") })), csvName: "meta-tags",
    cols: [{ key: "key", label: "Name", render: r => `<span class="mono">${esc(r.key)}</span>` }, { key: "value", label: "Content" }, { key: "attrs", label: "Attributes", render: r => `<span class="mono muted">${esc(r.attrs)}</span>` }] });
  const lt = $(".lt2", el);
  lt.innerHTML = `<h3>&lt;link&gt; tags <span class="cnt">${m.link_tags.length}</span></h3><div></div>`;
  dataTable($("div", lt), { rows: m.link_tags, csvName: "link-tags",
    cols: [{ key: "rel", label: "rel", render: r => `<span class="pill teal">${esc(r.rel || "")}</span>` }, { key: "href", label: "href", render: r => `<span class="mono">${esc(r.href || "")}</span>` }, { key: "type", label: "type" }, { key: "sizes", label: "sizes" }] });
});

/* ---------------------------------------------------------------- structured data */
section("structured", "data", "Structured data", R => R.counts.structured, (R, el) => {
  const S = R.structured, D = S.data || {};
  const keys = Object.keys(D).filter(k => Array.isArray(D[k]) && D[k].length);
  el.innerHTML = secTitle("Structured data", gColor("data"), ["extruct"]) + `
  <div class="stats">${Object.entries(S.counts).map(([k, v]) => stat(k, v, "var(--L-data)")).join("")}</div>
  ${S.types.length ? `<div class="chips st" style="margin:14px 0">${S.types.map(([t, n]) => `<span class="chip teal">${esc(t)} <b>${n}</b></span>`).join("")}</div>` : ""}
  ${keys.length ? tabs(keys.map(k => [k, k, D[k].length]), keys[0]) + `<div class="card st json tb"></div>` : `<div class="empty" style="margin-top:16px">No JSON-LD, microdata, RDFa or microformats</div>`}`;
  const tb = $(".tb", el);
  const show = k => { tb.innerHTML = D[k].map((x, i) => `<div style="padding:8px 0;border-bottom:1px solid #eef1f6">${jsonView(x, `#${i + 1}`)}</div>`).join(""); };
  if (keys.length) { wireTabs(el, show); show(keys[0]); }
});

/* ---------------------------------------------------------------- tech */
section("tech", "data", "Technology", R => R.tech.length, (R, el) => {
  const T = R.tech, cats = {};
  T.forEach(t => (cats[t.category] = cats[t.category] || []).push(t));
  el.innerHTML = secTitle("Technology", gColor("data"), ["header + markup fingerprints"]) + (T.length ? `<div class="grid g3">${Object.entries(cats).map(([c, list], i) => `<div class="card st" style="--d:${i}"><h3>${esc(c)} <span class="cnt">${list.length}</span></h3>${list.map(t => `<div style="padding:8px 0;border-bottom:1px solid #eef1f6"><div style="display:flex;justify-content:space-between;gap:8px"><b>${esc(t.name)}${t.version ? ` <span class="pill">${esc(t.version)}</span>` : ""}</b><span class="mono muted" style="font-size:10.5px">${t.confidence}%</span></div><div class="mono muted" style="font-size:10.5px;margin-top:3px">${t.evidence.map(esc).join(" · ")}</div></div>`).join("")}</div>`).join("")}</div>` : `<div class="empty">No known technology spotted</div>`) +
  (R.render && R.render.globals.length ? `<div class="card st" style="margin-top:16px"><h3>JavaScript globals</h3><div class="chips">${R.render.globals.map(g => `<span class="chip">window.${esc(g)}</span>`).join("")}</div></div>` : "");
});

/* ---------------------------------------------------------------- contacts */
section("contacts", "data", "Contacts", R => R.counts.emails + R.counts.phones + R.counts.social, (R, el) => {
  const C = R.contacts;
  el.innerHTML = secTitle("Contacts", gColor("data")) + `<div class="stats">${stat("Emails", C.emails.length, "var(--L-data)")}${stat("Phones", C.phones.length, "var(--L-data)")}${stat("Social profiles", C.social.length, "var(--L-data)")}</div>
  <div class="grid g3" style="margin-top:16px">
    <div class="card st"><h3>Emails</h3>${C.emails.map(e => `<div style="padding:7px 0;border-bottom:1px solid #eef1f6;display:flex;justify-content:space-between;gap:8px"><a class="mono" href="mailto:${esc(e.value)}">${esc(e.value)}</a><span class="pill">${esc(e.found)}</span></div>`).join("") || `<div class="empty">None</div>`}</div>
    <div class="card st"><h3>Phones</h3>${C.phones.map(p => `<div style="padding:7px 0;border-bottom:1px solid #eef1f6;display:flex;justify-content:space-between;gap:8px"><span class="mono copyable" data-copy="${esc(p.value)}">${esc(p.value)}</span><span class="pill">${esc(p.found)}</span></div>`).join("") || `<div class="empty">None</div>`}</div>
    <div class="card st"><h3>Social</h3>${C.social.map(s => `<div style="padding:7px 0;border-bottom:1px solid #eef1f6"><span class="pill teal">${esc(s.network)}</span> <a class="mono" style="font-size:11.5px" href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.url.replace(/^https?:\/\/(www\.)?/, ""))}</a></div>`).join("") || `<div class="empty">None</div>`}</div>
    ${R.blocks.addresses.length ? `<div class="card st full"><h3>Addresses</h3>${R.blocks.addresses.map(a => `<p>${esc(a)}</p>`).join("")}</div>` : ""}
  </div>`;
});

/* ---------------------------------------------------------------- response */
section("response", "net", "Response", R => R.response.status, (R, el) => {
  const P = R.response, T = (R.render || {}).timing;
  el.innerHTML = secTitle("Response", gColor("net"), ["curl_cffi"]) + `
  <div class="stats">${stat("Status", P.status + " " + (P.reason || ""), "var(--L-net)")}${stat("Protocol", P.http_version, "var(--L-net)")}${stat("Size", kb(P.bytes), "var(--L-net)")}${stat("Time to first byte", ms(P.ttfb_ms), "var(--L-net)")}${stat("Total", ms(P.elapsed_ms), "var(--L-net)")}${stat("Encoding", P.encoding || "—", "var(--L-net)")}${stat("Compression", P.compression || "none", "var(--L-net)")}${stat("Server IP", P.ip || "—", "var(--L-net)")}</div>
  <div class="card st" style="margin-top:16px"><h3>Redirects <span class="cnt">${P.redirects.length - 1}</span></h3><div class="hops">${P.redirects.map((r, i) => `${i ? `<span class="arrow">→</span>` : ""}<div class="hop ${i < P.redirects.length - 1 ? "r" : "f"}"><b>${r.status}</b>${esc(r.url)} <span class="muted">${ms(r.ms)}</span></div>`).join("")}</div></div>
  ${T ? `<div class="card st" style="margin-top:16px"><h3>Browser timing</h3><div class="stats">${[["DNS", T.dns], ["Connect", T.connect], ["TTFB", T.ttfb], ["Download", T.download], ["Interactive", T.dom_interactive], ["DOM ready", T.dom_content_loaded], ["Load", T.load], ...Object.entries(R.render.paints || {})].map(([k, v]) => stat(k, ms(v), "var(--L-net)")).join("")}</div></div>` : ""}
  <div class="grid g2" style="margin-top:16px">${Object.entries(P.groups).filter(([, v]) => v.length).map(([g, list]) => `<div class="card st"><h3>${esc(g)} <span class="cnt">${list.length}</span></h3><div class="kvt">${list.map(([k, v]) => `<div>${esc(k)}</div><div class="mono" style="font-size:11.5px">${esc(v)}</div>`).join("")}</div></div>`).join("")}</div>`;
});

/* ---------------------------------------------------------------- security */
section("security", "net", "Security", R => R.security.grade, (R, el) => {
  const S = R.security;
  const gc = { A: "var(--ok)", B: "var(--teal)", C: "var(--warn)", D: "var(--bad)", E: "var(--bad)" }[S.grade];
  el.innerHTML = secTitle("Security", gColor("net")) + `
  <div class="card st" style="display:flex;gap:26px;align-items:center;flex-wrap:wrap"><div class="ring" style="--lc:${gc}"><svg viewBox="0 0 112 112"><circle class="bg" cx="56" cy="56" r="46"/><circle class="fg" cx="56" cy="56" r="46" stroke-dasharray="289" stroke-dashoffset="289" data-off="${289 * (1 - S.score / 100)}"/></svg><b>${S.grade}</b></div>
    <div class="chips"><span class="chip ${S.https ? "ok" : "bad"}">${S.https ? "HTTPS" : "No HTTPS"}</span><span class="chip ${S.mixed.length ? "bad" : "ok"}">${S.mixed.length} mixed content</span><span class="chip ${S.leaks.length ? "warn" : "ok"}">${S.leaks.length} version leaks</span><span class="chip">${S.third_party_scripts} third-party scripts</span><span class="chip ${S.sri_missing.length ? "warn" : "ok"}">${S.sri_missing.length} without SRI</span><span class="chip ${S.blank_without_noopener ? "warn" : "ok"}">${S.blank_without_noopener} _blank without noopener</span>${S.tls_warning ? `<span class="chip bad">invalid TLS certificate</span>` : ""}</div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card st"><h3>Security headers</h3><div class="checks">${S.headers.map(x => `<div class="check"><span class="s ${x.ok ? "pass" : "warn"}">${x.ok ? "✓" : "!"}</span><span title="${esc(x.why)}">${esc(x.header)}<div class="muted" style="font-size:12px">${esc(x.why)}</div></span><span class="d" title="${esc(x.value || "")}">${esc(x.value || "missing")}</span></div>`).join("")}</div></div>
    <div class="card st"><h3>Cookies <span class="cnt">${S.cookies.length}</span></h3>${S.cookies.length ? `<div class="tbl-wrap"><table class="t"><thead><tr><th>Name</th><th>Flags</th><th>Expires</th></tr></thead><tbody>${S.cookies.map(c => `<tr><td class="mono">${esc(c.name)}</td><td>${c.secure ? `<span class="pill ok">Secure</span>` : `<span class="pill bad">not Secure</span>`} ${c.httponly ? `<span class="pill ok">HttpOnly</span>` : `<span class="pill gold">JS-readable</span>`} ${c.samesite ? `<span class="pill">${esc(c.samesite)}</span>` : ""}</td><td class="mono" style="font-size:11px">${esc(c.session ? "session" : (c.expires || c.max_age + "s"))}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">No cookies set by the page response</div>`}</div>
    ${S.csp.length ? `<div class="card st full"><h3>Content-Security-Policy <span class="cnt">${S.csp.length}</span></h3><div class="kvt">${S.csp.map(d => `<div>${esc(d.directive)}</div><div>${d.sources.map(s => `<span class="pill" style="margin:0 3px 3px 0">${esc(s)}</span>`).join("")}</div>`).join("")}</div></div>` : ""}
    ${S.leaks.length ? `<div class="card st"><h3>Server details exposed</h3><div class="kvt">${S.leaks.map(l => `<div>${esc(l.header)}</div><div class="mono">${esc(l.value)}</div>`).join("")}</div></div>` : ""}
    ${S.mixed.length ? `<div class="card st"><h3>Mixed content</h3>${S.mixed.map(x => `<div class="mono" style="font-size:11.5px;padding:4px 0"><span class="pill bad">${esc(x.kind)}</span> ${esc(x.url)}</div>`).join("")}</div>` : ""}
    ${S.sri_missing.length ? `<div class="card st"><h3>Third-party scripts without integrity</h3>${S.sri_missing.map(u => `<div class="mono trunc" style="font-size:11.5px;padding:3px 0">${esc(u)}</div>`).join("")}</div>` : ""}
  </div>`;
});

/* ---------------------------------------------------------------- scripts & assets */
section("assets", "net", "Scripts & styles", R => R.counts.scripts + R.counts.stylesheets, (R, el) => {
  const S = R.scripts;
  el.innerHTML = secTitle("Scripts & styles", gColor("net")) + `<div class="stats">${stat("External JS", S.external.length, "var(--L-net)")}${stat("Inline JS", S.inline.length, "var(--L-net)")}${stat("Inline JS size", kb(S.inline_js_chars), "var(--L-net)")}${stat("JSON blocks", S.data.length, "var(--L-net)")}${stat("Stylesheets", S.stylesheets.length, "var(--L-style)")}${stat("<style> blocks", S.style_blocks.length, "var(--L-style)")}${stat("Inline CSS size", kb(S.inline_css_chars), "var(--L-style)")}${stat("noscript", S.noscript, "var(--L-net)")}</div>
  <div class="card st ext" style="margin-top:16px"></div>
  <div class="grid g2" style="margin-top:16px"><div class="card st"><h3>Third-party hosts</h3>${bars(S.third_party_hosts, "var(--L-net)")}</div>
    <div class="card st"><h3>Inline scripts <span class="cnt">${S.inline.length}</span></h3><div style="max-height:420px;overflow:auto">${S.inline.map(s => `<div style="margin-bottom:10px"><span class="pill">${esc(s.type)}</span> <span class="mono muted">${kb(s.chars)}</span><pre class="pre" style="margin-top:4px;max-height:120px">${esc(s.preview)}</pre></div>`).join("") || `<div class="empty">None</div>`}</div></div>
    ${S.data.length ? `<div class="card st full"><h3>Embedded JSON <span class="cnt">${S.data.length}</span></h3>${S.data.map(d => `<div style="margin-bottom:10px"><span class="pill teal">${esc(d.type)}</span> <span class="mono">${esc(d.id || "")}</span> <span class="mono muted">${kb(d.chars)}</span><pre class="pre" style="margin-top:4px;max-height:160px">${esc(d.preview)}</pre></div>`).join("")}</div>` : ""}</div>`;
  const ext = $(".ext", el);
  ext.innerHTML = `<h3>External scripts</h3><div></div>`;
  dataTable($("div", ext), { rows: S.external, csvName: "scripts", empty: "No external scripts",
    filters: [{ key: "all", label: "All", test: () => true }, { key: "3p", label: "Third-party", test: r => r.third_party }, { key: "block", label: "Render-blocking", test: r => r.in_head && !(r.async || r.defer || r.module) }],
    cols: [{ key: "url", label: "Script", render: r => `<a class="mono trunc" style="max-width:520px" href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">${esc(r.url)}</a>` },
      { key: "host", label: "Host", render: r => `<span class="pill ${r.third_party ? "gold" : "teal"}">${esc(r.host)}</span>` },
      { key: "async", label: "Loading", render: r => [r.async && "async", r.defer && "defer", r.module && "module", r.nomodule && "nomodule"].filter(Boolean).map(x => `<span class="pill">${x}</span>`).join(" ") || (r.in_head ? `<span class="pill bad">blocking</span>` : "") },
      { key: "integrity", label: "SRI", render: r => r.integrity ? "✓" : "" }] });
});

/* ---------------------------------------------------------------- network requests (rendered) */
section("requests", "net", "Network", R => R.counts.requests, (R, el) => {
  const N = R.render;
  el.innerHTML = secTitle("Network", gColor("net"), ["Playwright"]) + `<div class="stats">${stat("Requests", N.requests.length, "var(--L-net)")}${stat("Hosts", N.request_hosts.length, "var(--L-net)")}${stat("Failed", N.request_types.reduce((a, b) => a + b.failed, 0), "var(--bad)")}${stat("DOM before JS", N.elements_raw, "var(--L-dom)")}${stat("DOM after JS", N.elements_rendered, "var(--L-dom)")}${stat("Visible elements", N.elements_visible, "var(--L-dom)")}${stat("Render time", ms(N.ms), "var(--L-net)")}</div>
  <div class="grid g2" style="margin-top:16px"><div class="card st"><h3>By type</h3>${bars(N.request_types.map(t => [t.type, t.count]), "var(--L-net)")}</div><div class="card st"><h3>Hosts</h3>${bars(N.request_hosts.slice(0, 14), "var(--L-net)")}</div></div>
  <div class="card st rq" style="margin-top:16px"></div>
  ${N.console.length ? `<div class="card st" style="margin-top:16px"><h3>Console <span class="cnt">${N.console.length}</span></h3>${N.console.map(c => `<div class="mono" style="font-size:11.5px;padding:5px 0;border-bottom:1px solid #eef1f6"><span class="pill ${/error/.test(c.type) ? "bad" : c.type === "warning" ? "gold" : ""}">${esc(c.type)}</span> ${esc(c.text)}</div>`).join("")}</div>` : ""}`;
  const types = [...new Set(N.requests.map(r => r.type))];
  dataTable($(".rq", el), { rows: N.requests, csvName: "requests",
    filters: [{ key: "all", label: "All", test: () => true }, ...types.slice(0, 7).map(t => ({ key: t, label: t, test: r => r.type === t })), { key: "fail", label: "Failed", test: r => !r.status || r.status >= 400 }],
    cols: [{ key: "ms", label: "At", num: true, render: r => ms(r.ms) }, { key: "status", label: "Status", render: r => `<span class="pill ${!r.status || r.status >= 400 ? "bad" : r.status >= 300 ? "gold" : "ok"}">${r.status || "fail"}</span>` },
      { key: "type", label: "Type", render: r => `<span class="pill">${esc(r.type)}</span>` }, { key: "url", label: "URL", render: r => `<span class="mono trunc" style="max-width:560px" title="${esc(r.url)}">${esc(r.url)}</span>` },
      { key: "mime", label: "MIME", render: r => `<span class="mono muted">${esc(r.mime)}</span>` }, { key: "size", label: "Size", num: true, render: r => r.size ? kb(r.size) : "" }] });
}, R => R.rendered);

/* ---------------------------------------------------------------- site files */
section("sitefiles", "net", "Site files", R => (R.site.files || []).filter(f => f.ok).length, (R, el) => {
  const S = R.site, rb = S.robots, sm = S.sitemap;
  const smUrls = sm ? (sm.urls.length ? sm.urls : (sm.child || {}).urls || []) : [];
  el.innerHTML = secTitle("Site files", gColor("net"), ["urllib.robotparser", "lxml.etree"]) + `
  <div class="card st"><h3>Well-known files</h3><div class="chips">${S.files.map(f => `<a class="chip ${f.ok ? "ok" : ""}" href="${esc(f.url)}" target="_blank" rel="noopener noreferrer">${f.ok ? "✓" : "✕"} ${esc(f.path)}</a>`).join("")}</div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card st"><h3>robots.txt</h3>${rb ? `<div class="chips" style="margin-bottom:12px">${Object.entries(rb.can_fetch).map(([ua, ok]) => `<span class="chip ${ok ? "ok" : "bad"}">${esc(ua)} ${ok ? "allowed" : "blocked"}</span>`).join("")}</div><pre class="pre" style="max-height:380px">${esc(rb.text)}</pre>` : `<div class="empty">No robots.txt</div>`}</div>
    <div class="card st"><h3>Sitemap ${sm ? `<span class="cnt">${nf(sm.total)}</span>` : ""}</h3>${sm ? `<div class="mono muted" style="font-size:11px;margin-bottom:8px">${esc(sm.url)} · ${esc(sm.kind)}</div>${sm.sitemaps.length ? `<div style="max-height:160px;overflow:auto;margin-bottom:10px">${sm.sitemaps.map(s => `<div class="mono trunc" style="font-size:11.5px">${esc(s.loc)}</div>`).join("")}</div>` : ""}<div class="smt"></div>` : `<div class="empty">No sitemap found</div>`}</div>
    ${S.manifest ? `<div class="card st json"><h3>Web app manifest</h3>${jsonView(S.manifest)}</div>` : ""}
    ${S.security_txt ? `<div class="card st"><h3>security.txt</h3><pre class="pre">${esc(S.security_txt)}</pre></div>` : ""}
    ${S.llms_txt ? `<div class="card st"><h3>llms.txt</h3><pre class="pre">${esc(S.llms_txt)}</pre></div>` : ""}
    ${S.humans_txt ? `<div class="card st"><h3>humans.txt</h3><pre class="pre">${esc(S.humans_txt)}</pre></div>` : ""}
    ${S.ads_txt ? `<div class="card st"><h3>ads.txt</h3><pre class="pre">${esc(S.ads_txt)}</pre></div>` : ""}
  </div>`;
  const smt = $(".smt", el);
  if (smt && smUrls.length) dataTable(smt, { rows: smUrls, csvName: "sitemap", pageSize: 60,
    cols: [{ key: "loc", label: "URL", render: r => `<a class="mono trunc" style="max-width:340px" href="${esc(r.loc)}" target="_blank" rel="noopener noreferrer">${esc(r.loc)}</a>` }, { key: "lastmod", label: "Modified", render: r => `<span class="mono muted">${esc((r.lastmod || "").slice(0, 10))}</span>` }] });
});

/* ---------------------------------------------------------------- export */
section("export", "out", "Export", null, (R, el) => {
  const items = [
    ["xlsx", "XLS", "Excel workbook", "every table as a sheet", "var(--ok)"], ["json", "{ }", "Full JSON", "the complete scrape", "var(--L-dom)"],
    ["md", "MD", "Article as Markdown", "trafilatura output", "var(--L-content)"], ["txt", "TXT", "Visible text", "all readable text", "var(--L-content)"],
    ["html", "</>", "HTML source", R.rendered ? "after JavaScript" : "as served", "var(--L-source)"], ["images", "ZIP", "All images", "img, CSS, icons, SVG", "var(--L-links)"],
  ];
  el.innerHTML = secTitle("Export", gColor("out"), ["pandas", "openpyxl", "zipfile"]) + `<div class="exports">${items.map(([k, ic, t, s, c], i) => `<a class="exp st" style="--d:${i};--lc:${c}" href="/api/scan/${R.id}/export/${k}" data-exp="${k}"><span class="ico">${esc(ic)}</span><b>${esc(t)}</b><span>${esc(s)}</span></a>`).join("")}
  ${R.rendered ? `<a class="exp st" style="--d:7;--lc:var(--L-net)" href="/api/scan/${R.id}/screenshot.jpg" download="screenshot.jpg"><span class="ico">JPG</span><b>Screenshot</b><span>full page</span></a>` : ""}</div>`;
  el.addEventListener("click", e => {
    const a = e.target.closest("[data-exp]"); if (!a) return;
    if (a.dataset.exp === "images" || a.dataset.exp === "xlsx") { a.classList.add("busy"); toast(a.dataset.exp === "images" ? "Downloading images…" : "Building workbook…"); setTimeout(() => a.classList.remove("busy"), 6000); }
  });
});
