/* Sift UI helpers */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nf = n => (n == null || n === "" ? "—" : typeof n === "number" ? n.toLocaleString("en-US") : n);
const kb = b => b == null ? "—" : b < 1024 ? b + " B" : b < 1048576 ? (b / 1024).toFixed(1) + " KB" : (b / 1048576).toFixed(2) + " MB";
const ms = v => v == null ? "—" : v < 1000 ? Math.round(v) + " ms" : (v / 1000).toFixed(2) + " s";
const host = u => { try { return new URL(u).host; } catch { return u; } };
const LC = { source: "var(--L-source)", dom: "var(--L-dom)", content: "var(--L-content)", links: "var(--L-links)", style: "var(--L-style)", data: "var(--L-data)", net: "var(--L-net)", audit: "var(--L-audit)" };

function h(html) { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstElementChild; }

function toast(msg, color) {
  const t = $("#toast");
  t.innerHTML = (color ? `<i style="background:${esc(color)}"></i>` : "") + esc(msg);
  t.classList.add("on");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.remove("on"), 1800);
}
async function copy(text, label) {
  try { await navigator.clipboard.writeText(text); toast((label || "Copied") + (label ? "" : ": " + String(text).slice(0, 40)), /^#[0-9a-f]{3,8}$/i.test(text) ? text : null); }
  catch { toast("Copy blocked by the browser"); }
}
document.addEventListener("click", e => {
  const c = e.target.closest("[data-copy]");
  if (c) { e.preventDefault(); copy(c.dataset.copy); }
});

function countUp(el, to, dur = 900) {
  if (typeof to !== "number" || matchMedia("(prefers-reduced-motion: reduce)").matches) { el.textContent = nf(to); return; }
  const t0 = performance.now();
  const step = t => {
    const p = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - p, 3);
    el.textContent = nf(Math.round(to * e));
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
function runCounts(root) { $$("[data-count]", root).forEach(el => countUp(el, +el.dataset.count)); }

function fg(hex) {
  const m = /^#?([0-9a-f]{6})/i.exec(hex || ""); if (!m) return "#0e2344";
  const n = parseInt(m[1], 16), r = n >> 16, g = (n >> 8) & 255, b = n & 255;
  return (0.299 * r + 0.587 * g + 0.114 * b) > 150 ? "#0e2344" : "#ffffff";
}

function stat(label, value, color, href) {
  const tag = href ? "a" : "div";
  return `<${tag} class="stat st" ${href ? `href="${href}"` : ""} style="--lc:${color || "var(--line-2)"}"><b ${typeof value === "number" ? `data-count="${value}"` : ""}>${typeof value === "number" ? "0" : esc(value)}</b><span>${esc(label)}</span></${tag}>`;
}

function bars(rows, color, opts = {}) {
  if (!rows || !rows.length) return `<div class="empty">Nothing found</div>`;
  const max = Math.max(...rows.map(r => r[1])) || 1;
  return `<div class="bars" style="--lc:${color || "var(--teal)"}">` + rows.map((r, i) =>
    `<div class="barrow" style="--d:${i}"><span class="k" title="${esc(r[0])}">${esc(r[0])}</span><span class="b"><i style="width:${(100 * r[1] / max).toFixed(1)}%"></i></span><span class="v">${opts.pct ? (100 * r[1]).toFixed(1) + "%" : nf(r[1])}</span></div>`).join("") + `</div>`;
}

function ring(value, label, color, small) {
  const r = 46, c = 2 * Math.PI * r, off = c * (1 - Math.max(0, Math.min(100, value)) / 100);
  return `<figure><div class="ring ${small ? "sm" : ""}" style="--lc:${color}"><svg viewBox="0 0 112 112"><circle class="bg" cx="56" cy="56" r="${r}"/><circle class="fg" cx="56" cy="56" r="${r}" stroke-dasharray="${c}" stroke-dashoffset="${c}" data-off="${off}"/></svg><b data-count="${value}">0</b></div>${label ? `<figcaption>${esc(label)}</figcaption>` : ""}</figure>`;
}
function runRings(root) { requestAnimationFrame(() => requestAnimationFrame(() => $$(".ring .fg", root).forEach(c => c.style.strokeDashoffset = c.dataset.off))); }

function secTitle(title, color, libs) {
  return `<div class="sec-title st"><span class="bar" style="--lc:${color}"></span><h2>${esc(title)}</h2>${libs && libs.length ? `<div class="lib">${libs.map(l => `<span>${esc(l)}</span>`).join("")}</div>` : ""}</div>`;
}

function tabs(items, active) {
  return `<div class="tabs st" role="tablist">` + items.filter(Boolean).map(([k, label, n]) => `<button type="button" role="tab" data-tab="${k}" class="${k === active ? "on" : ""}" aria-selected="${k === active}">${esc(label)}${n != null ? `<span class="n">${nf(n)}</span>` : ""}</button>`).join("") + `</div>`;
}
function wireTabs(root, onChange) {
  root.addEventListener("click", e => {
    const b = e.target.closest(".tabs button"); if (!b || !root.contains(b)) return;
    $$("button", b.parentElement).forEach(x => { x.classList.toggle("on", x === b); x.setAttribute("aria-selected", x === b); });
    onChange(b.dataset.tab);
  });
}

/* Generic data table with search, sort, filters, CSV and incremental rendering */
function dataTable(container, { rows, cols, filters, searchKeys, csvName, pageSize = 150, empty = "Nothing found" }) {
  let q = "", filt = filters ? filters[0].key : null, sortKey = null, asc = false, shown = pageSize;
  const filtCounts = filters ? Object.fromEntries(filters.map(f => [f.key, rows.filter(f.test).length])) : {};
  container.innerHTML = `
    <div class="tools">
      <label class="search"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg><input type="search" placeholder="Filter" aria-label="Filter rows"></label>
      ${filters ? `<div class="filt">${filters.map(f => `<button type="button" data-f="${f.key}" class="${f.key === filt ? "on" : ""}">${esc(f.label)}<span class="n">${nf(filtCounts[f.key])}</span></button>`).join("")}</div>` : ""}
      ${csvName ? `<button type="button" class="ghost csv" style="margin-left:auto"><svg viewBox="0 0 24 24"><path d="M12 4v11m0 0-4-4m4 4 4-4M5 20h14"/></svg><span>CSV</span></button>` : ""}
    </div>
    <div class="tbl-wrap"><table class="t"><thead><tr>${cols.map((c, i) => `<th data-i="${i}" scope="col">${esc(c.label)}</th>`).join("")}</tr></thead><tbody></tbody></table></div>
    <div class="tbl-foot"><span class="cnt"></span><button type="button" class="more" hidden>Show more</button></div>`;
  const tbody = $("tbody", container), cnt = $(".cnt", container), more = $(".more", container);
  const view = () => {
    let r = rows;
    if (filt && filters) r = r.filter(filters.find(f => f.key === filt).test);
    if (q) { const ql = q.toLowerCase(); r = r.filter(x => (searchKeys || cols.map(c => c.key)).some(k => String(x[k] ?? "").toLowerCase().includes(ql))); }
    if (sortKey != null) {
      const c = cols[sortKey], k = c.sort || c.key;
      r = [...r].sort((a, b) => { const va = typeof k === "function" ? k(a) : a[k], vb = typeof k === "function" ? k(b) : b[k]; return (va > vb ? 1 : va < vb ? -1 : 0) * (asc ? 1 : -1); });
    }
    return r;
  };
  const draw = () => {
    const r = view();
    tbody.innerHTML = r.slice(0, shown).map(x => `<tr>${cols.map(c => `<td class="${c.num ? "num" : ""}">${c.render ? c.render(x) : esc(x[c.key] ?? "")}</td>`).join("")}</tr>`).join("") ||
      `<tr><td colspan="${cols.length}"><div class="empty" style="border:0">${esc(empty)}</div></td></tr>`;
    cnt.textContent = `${nf(Math.min(shown, r.length))} of ${nf(r.length)}`;
    more.hidden = r.length <= shown;
  };
  $("input", container).addEventListener("input", e => { q = e.target.value.trim(); shown = pageSize; draw(); });
  if (filters) $(".filt", container).addEventListener("click", e => {
    const b = e.target.closest("button"); if (!b) return;
    filt = b.dataset.f; $$(".filt button", container).forEach(x => x.classList.toggle("on", x === b)); shown = pageSize; draw();
  });
  $("thead", container).addEventListener("click", e => {
    const th = e.target.closest("th"); if (!th) return;
    const i = +th.dataset.i; if (sortKey === i) asc = !asc; else { sortKey = i; asc = false; }
    $$("th", container).forEach(t => t.classList.remove("sorted", "asc")); th.classList.add("sorted"); if (asc) th.classList.add("asc"); draw();
  });
  more.addEventListener("click", () => { shown += pageSize * 2; draw(); });
  if (csvName) $(".csv", container).addEventListener("click", () => downloadCSV(view(), cols, csvName));
  draw();
}

function downloadCSV(rows, cols, name) {
  const cell = v => { v = v == null ? "" : typeof v === "object" ? JSON.stringify(v) : String(v); return /[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v; };
  const keys = cols.filter(c => typeof c.key === "string");
  const csv = "\ufeff" + keys.map(c => cell(c.label)).join(",") + "\n" + rows.map(r => keys.map(c => cell(r[c.key])).join(",")).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  a.download = name + ".csv"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  toast("Saved " + name + ".csv");
}

function proxied(url, ref) { return `/api/proxy?url=${encodeURIComponent(url)}${ref ? "&ref=" + encodeURIComponent(ref) : ""}`; }
/* image that falls back to the server proxy when hotlinking is blocked */
function imgTag(url, alt, ref, extra = "") {
  if (!url) return "";
  const safe = url.startsWith("data:") ? url : url;
  return `<img src="${esc(safe)}" alt="${esc(alt || "")}" loading="lazy" decoding="async" referrerpolicy="no-referrer" ${extra} data-ref="${esc(ref || "")}" onload="this.classList.add('ld')" onerror="if(!this.dataset.p&&!this.src.startsWith('data:')){this.dataset.p=1;this.src=proxied(this.getAttribute('src'),this.dataset.ref)}else{this.classList.add('ld');this.style.opacity=.25}">`;
}

/* simple, safe HTML highlighter for the source view */
function highlightLine(line) {
  return esc(line)
    .replace(/(&lt;!--.*?(--&gt;|$))/g, '<span class="hl-c">$1</span>')
    .replace(/(&lt;!DOCTYPE[^&]*&gt;)/gi, '<span class="hl-d">$1</span>')
    .replace(/(&lt;\/?)([a-zA-Z][\w:-]*)/g, '$1<span class="hl-t">$2</span>')
    .replace(/\s([a-zA-Z_:@][\w:.@-]*)=(&quot;.*?&quot;|&#39;.*?&#39;)/g, ' <span class="hl-a">$1</span>=<span class="hl-v">$2</span>');
}

/* minimal markdown → HTML for trafilatura output (escaped first) */
function md(src) {
  src = (src || "").replace(/<sup>[\s\S]*?<\/sup>/gi, "").replace(/<\/?(?:sub|span|br|small|abbr)[^>]*>/gi, "").replace(/\\([\[\]()*_#`>|-])/g, "$1");
  const lines = esc(src).split("\n"); let out = "", inList = null, inTable = false;
  const inline = s => s.replace(/!\[([^\]]*)\]\(([^)\s]+)[^)]*\)/g, (m, a, u) => imgTag(u.replace(/&amp;/g, "&"), a))
    .replace(/\[([^\]]+)\]\(([^)\s]+)[^)]*\)/g, (m, t, u) => /^(https?:|\/|#)/.test(u) ? `<a href="${u}" target="_blank" rel="noopener noreferrer">${t}</a>` : t)
    .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").replace(/(^|\W)\*([^*]+)\*(?=\W|$)/g, "$1<i>$2</i>").replace(/`([^`]+)`/g, "<code>$1</code>");
  const close = () => { if (inList) { out += `</${inList}>`; inList = null; } if (inTable) { out += "</table>"; inTable = false; } };
  for (const l of lines) {
    let m;
    if ((m = /^(#{1,6})\s+(.*)/.exec(l))) { close(); const n = Math.min(4, m[1].length + 1); out += `<h${n}>${inline(m[2])}</h${n}>`; }
    else if ((m = /^\s*[-*+]\s+(.*)/.exec(l))) { if (inList !== "ul") { close(); out += "<ul>"; inList = "ul"; } out += `<li>${inline(m[1])}</li>`; }
    else if ((m = /^\s*\d+[.)]\s+(.*)/.exec(l))) { if (inList !== "ol") { close(); out += "<ol>"; inList = "ol"; } out += `<li>${inline(m[1])}</li>`; }
    else if (/^\s*\|.*\|\s*$/.test(l)) { if (/^\s*\|[\s:|-]+\|\s*$/.test(l)) continue; if (!inTable) { close(); out += "<table>"; inTable = true; } out += "<tr>" + l.trim().slice(1, -1).split("|").map(c => `<td>${inline(c.trim())}</td>`).join("") + "</tr>"; }
    else if ((m = /^&gt;\s?(.*)/.exec(l))) { close(); out += `<blockquote>${inline(m[1])}</blockquote>`; }
    else if (!l.trim()) close();
    else { close(); out += `<p>${inline(l)}</p>`; }
  }
  close(); return out;
}

/* collapsible JSON viewer */
function jsonView(v, key, depth = 0) {
  const k = key != null ? `<span class="k">${esc(key)}</span>: ` : "";
  if (v === null) return `<div class="row">${k}<span class="b">null</span></div>`;
  if (Array.isArray(v) || typeof v === "object") {
    const entries = Array.isArray(v) ? v.map((x, i) => [i, x]) : Object.entries(v);
    const label = Array.isArray(v) ? `[${entries.length}]` : `{${entries.length}}`;
    const type = !Array.isArray(v) && v["@type"] ? ` <span class="pill teal">${esc([].concat(v["@type"]).join(", ").split("/").pop())}</span>` : "";
    return `<details ${depth < 2 ? "open" : ""}><summary>${k}<span class="muted">${label}</span>${type}</summary>${entries.slice(0, 400).map(([kk, x]) => jsonView(x, kk, depth + 1)).join("")}</details>`;
  }
  if (typeof v === "string") {
    const s = v.length > 600 ? v.slice(0, 600) + "…" : v;
    return `<div class="row">${k}<span class="s">${/^https?:\/\//.test(v) ? `<a href="${esc(v)}" target="_blank" rel="noopener noreferrer">${esc(s)}</a>` : `"${esc(s)}"`}</span></div>`;
  }
  return `<div class="row">${k}<span class="${typeof v === "number" ? "n" : "b"}">${esc(String(v))}</span></div>`;
}

function lightbox(html) {
  const lb = $("#lightbox");
  lb.innerHTML = html; lb.hidden = false;
  const close = e => { if (e.type === "keydown" ? e.key === "Escape" : (e.target === lb || e.target.closest("[data-close]"))) { lb.hidden = true; lb.innerHTML = ""; document.removeEventListener("keydown", close); lb.removeEventListener("click", close); } };
  document.addEventListener("keydown", close); lb.addEventListener("click", close);
}
