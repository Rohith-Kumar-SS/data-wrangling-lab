/* The layer stack: a page pulled apart into strata. Used on the hero and as the live scan visual. */
const STRATA = [
  { key: "source", label: "Source", color: "var(--L-source)", art: "code" },
  { key: "dom", label: "DOM", color: "var(--L-dom)", art: "nodes" },
  { key: "content", label: "Text", color: "var(--L-content)", art: "lines" },
  { key: "links", label: "Links · media", color: "var(--L-links)", art: "grid" },
  { key: "style", label: "Style", color: "var(--L-style)", art: "swatch" },
  { key: "data", label: "Data", color: "var(--L-data)", art: "score" },
];
const STAGE_LAYER = { fetch: "source", render: "source", parse: "dom", content: ["content", "links"], style: "style", data: "data", site: "data", audit: "data" };
const CODE_SAMPLE = `<!doctype html>\n<html lang="en">\n <head>\n  <meta charset="utf-8">\n  <title>…</title>\n  <link rel="stylesheet">\n </head>\n <body>\n  <header><nav>\n   <a href="/">Home</a>\n  </nav></header>\n  <main>\n   <h1>Hello</h1>\n   <p>Lorem…</p>\n   <img src="…">\n  </main>\n </body>\n</html>`;

function strataArt(kind) {
  if (kind === "code") return `<div class="art code">${esc(CODE_SAMPLE)}</div>`;
  if (kind === "lines") return `<div class="art lines">${[92, 70, 84, 40, 88, 62, 76, 30].map(w => `<i style="width:${w}%"></i>`).join("")}</div>`;
  if (kind === "grid") return `<div class="art grid">${"<i></i>".repeat(8)}</div>`;
  if (kind === "swatch") return `<div class="art swatch">${["#0e2344", "#0b97a4", "#eda21a", "#df5d48", "#6b54d6", "#e2f4f5", "#f5f7fa", "#2f6fdb"].map(c => `<i style="background:${c}"></i>`).join("")}</div>`;
  if (kind === "nodes") return `<div class="art nodes"><svg viewBox="0 0 200 150"><g>${[[100, 14, 50, 58], [100, 14, 150, 58], [50, 58, 22, 104], [50, 58, 72, 104], [150, 58, 126, 104], [150, 58, 176, 104], [72, 104, 60, 140], [72, 104, 88, 140]].map(([a, b, c, d]) => `<path d="M${a} ${b} L${c} ${d}"/>`).join("")}${[[100, 14], [50, 58], [150, 58], [22, 104], [72, 104], [126, 104], [176, 104], [60, 140], [88, 140]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="6" fill="#fff"/>`).join("")}</g></svg></div>`;
  return `<div class="art score">A</div>`;
}

function buildStrata(el, live) {
  el.innerHTML = STRATA.map((s, i) => `<div class="layer" data-k="${s.key}" style="--i:${i};--lc:${s.color}">${strataArt(s.art)}<div class="lab">${esc(s.label)}<b data-v></b></div></div>`).join("");
  if (live) $$(".layer", el).forEach(l => l.classList.remove("on", "busy"));
}

function strataStage(el, stage, status, info) {
  const keys = [].concat(STAGE_LAYER[stage] || []);
  keys.forEach(k => {
    const l = $(`.layer[data-k="${k}"]`, el); if (!l) return;
    if (status === "start") l.classList.add("busy");
    if (status === "done") { l.classList.remove("busy"); l.classList.add("on"); }
    const v = $("[data-v]", l);
    let val = null;
    if (status === "done") {
      if (stage === "fetch") val = kb(info.bytes);
      if (stage === "parse") val = nf(info.elements) + " nodes";
      if (stage === "content" && k === "content") val = nf(info.words) + " words";
      if (stage === "content" && k === "links") val = nf(info.links + info.images);
      if (stage === "style") val = nf(info.colors) + " colours";
      if (stage === "audit") { val = info.score + "/100"; const a = $(".art.score", l); if (a) a.textContent = info.score; }
      if (stage === "data") val = nf(info.tech) + " tech";
    }
    if (val != null) v.textContent = val;
  });
}
