/* Shared by the workbench and the Press log: helpers, icons, header, footer, command palette. */
const LIB_COLORS = {
  pymupdf: "#00a6e6", pypdf: "#e6007e", pdfplumber: "#00a88f", reportlab: "#f26b1d", fpdf2: "#7a4dff",
  pandas: "#2f4bd8", openpyxl: "#1d8f4e", pytesseract: "#d49a00", opencv: "#e0323c", pdf2docx: "#2b6ceb",
  pillow: "#d6409f", transformers: "#ff9d00", pymupdf4llm: "#22a5d8", "python-docx": "#1e3a8a", stdlib: "#64748b",
};
const LIB_NAMES = {
  pymupdf: "PyMuPDF", pypdf: "pypdf", pdfplumber: "pdfplumber", reportlab: "ReportLab", fpdf2: "fpdf2", pandas: "pandas",
  openpyxl: "openpyxl", pytesseract: "pytesseract", opencv: "OpenCV", pdf2docx: "pdf2docx", pillow: "Pillow",
  transformers: "TrOCR", pymupdf4llm: "pymupdf4llm", "python-docx": "python-docx", stdlib: "stdlib",
};
const LIB_SHORT = {
  pymupdf: "Render, read, stamp, redact", pypdf: "Merge, split, rotate, encrypt", pdfplumber: "Tables and precise layout",
  reportlab: "Invoices and watermarks", fpdf2: "Reports and invoices", pandas: "Tables to CSV and Excel", openpyxl: "Styled Excel",
  pytesseract: "Printed-text OCR", opencv: "Scan clean-up and diffs", pdf2docx: "PDF to Word", pillow: "Images and thumbnails",
  transformers: "Handwriting OCR", pymupdf4llm: "PDF to Markdown", "python-docx": "Checks Word output", stdlib: "Regex, diff, zip",
};
const TASK_SHORT = {
  1: "Text", 2: "Images", 3: "Links", 4: "Tables", 5: "Metadata", 6: "Bookmarks", 7: "Text positions", 8: "Vector graphics",
  9: "Annotations", 10: "Reports & invoices", 11: "Add · remove · split · merge", 12: "Crop", 13: "Watermarks", 14: "Extract pages",
  15: "Rotate pages", 16: "Combine PDFs", 17: "Convert formats", 18: "Security", 19: "OCR", 20: "Receipts · forms · compress",
};
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function fmtBytes(n) {
  if (n == null) return "";
  const u = ["B", "KB", "MB", "GB"];
  let i = 0;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return i ? `${n.toFixed(1)} ${u[i]}` : `${n} B`;
}
function fmtMs(ms) { return ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${Math.round(ms)} ms`; }
function fmtTime(iso) { return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }); }
function fmtDay(iso) { return new Date(iso).toLocaleDateString([], { day: "numeric", month: "short" }); }
function libChip(key) {
  return `<span class="lib" style="--c:${LIB_COLORS[key] || "#64748b"}">${esc(LIB_NAMES[key] || key)}</span>`;
}
function libRow(keys) { return `<div class="lib-row">${(keys || []).map(libChip).join("")}</div>`; }
function libDots(keys) {
  return `<span class="ldots">${(keys || []).map((k) => `<i style="--c:${LIB_COLORS[k] || "#64748b"}" title="${esc(LIB_NAMES[k] || k)}"></i>`).join("")}</span>`;
}

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  let body = null;
  try { body = await res.json(); } catch { /* non-JSON */ }
  if (!res.ok) throw new Error((body && (body.error || body.detail)) || `Request failed (${res.status})`);
  return body;
}
const postJSON = (path, data) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data || {}) });

function toast(msg, bad = false) {
  const box = $("#toasts");
  if (!box) return;
  const el = document.createElement("div");
  el.className = "toast" + (bad ? " bad" : "");
  el.innerHTML = `<i>${bad ? "!" : "✓"}</i><span>${esc(msg)}</span>`;
  box.append(el);
  setTimeout(() => { el.classList.add("out"); setTimeout(() => el.remove(), 320); }, bad ? 6500 : 3000);
}

/* ------------------------------------------------------------------ motion helpers */
function setCount(el, to, dur = 900) {
  if (!el) return;
  const from = Number(el.dataset.now || 0);
  el.dataset.now = to;
  if (REDUCED || from === to) { el.textContent = to; return; }
  const t0 = performance.now();
  const step = (t) => {
    const k = Math.min(1, (t - t0) / dur);
    el.textContent = Math.round(from + (to - from) * (1 - Math.pow(1 - k, 3)));
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
function countUp(root = document) { $$("[data-count]", root).forEach((el) => setCount(el, Number(el.dataset.count))); }

let _io = null;
function reveal(root = document) {
  const els = $$(".reveal:not(.in)", root);
  if (REDUCED || !("IntersectionObserver" in window)) { els.forEach((e) => e.classList.add("in")); return; }
  _io = _io || new IntersectionObserver((ents) => ents.forEach((en) => {
    if (en.isIntersecting) { en.target.classList.add("in"); _io.unobserve(en.target); }
  }), { rootMargin: "0px 0px -6% 0px" });
  els.forEach((e) => _io.observe(e));
}

/* pointer-following glow on .spot cards */
document.addEventListener("pointermove", (e) => {
  const el = e.target.closest && e.target.closest(".spot");
  if (!el) return;
  const r = el.getBoundingClientRect();
  el.style.setProperty("--mx", `${e.clientX - r.left}px`);
  el.style.setProperty("--my", `${e.clientY - r.top}px`);
}, { passive: true });
addEventListener("scroll", () => { const t = $("#top"); if (t) t.classList.toggle("scrolled", scrollY > 8); }, { passive: true });

/* ------------------------------------------------------------------ icons (24px stroke set) */
const DOC = `<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/>`;
const ICON_PATHS = {
  extract_text: `<path d="M5 7V5h14v2M12 5v14M9 19h6"/>`,
  extract_images: `<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/>`,
  extract_links: `<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>`,
  extract_tables: `<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M3 15h18M9 4v16M15 4v16"/>`,
  metadata: `<path d="M3 4v7.6a1 1 0 0 0 .3.7l8.4 8.4a1 1 0 0 0 1.4 0l7.6-7.6a1 1 0 0 0 0-1.4L12.3 3.3a1 1 0 0 0-.7-.3H4a1 1 0 0 0-1 1z"/><circle cx="7.5" cy="7.5" r="1.5"/>`,
  edit_metadata: `<path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16z"/><path d="m13.5 6.5 4 4"/>`,
  toc: `<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r="1"/><circle cx="4.5" cy="12" r="1"/><circle cx="4.5" cy="18" r="1"/>`,
  auto_bookmarks: `<path d="M6 3h8a1 1 0 0 1 1 1v17l-5-3.6L5 21V4a1 1 0 0 1 1-1z"/><path d="M19 3v5M16.5 5.5h5"/>`,
  coords: `<path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3"/><path d="M9 12h6M12 9v6"/>`,
  vectors: `<path d="M4.5 17.5C8 6 16 18 19.5 6.5"/><rect x="2.5" y="16" width="4" height="4" rx="1"/><rect x="17.5" y="4" width="4" height="4" rx="1"/>`,
  annotations: `<path d="M4 4h16a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1h-9l-5 4v-4H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z"/><path d="M8 9h8M8 12.5h5"/>`,
  fonts: `<path d="M3 19 8 5l5 14M4.8 14h6.4"/><path d="M20.5 19v-6a2.5 2.5 0 0 0-4.6-1.3M20.5 15.5c-3.6-.4-5.5.6-5.5 2 0 1 .9 1.6 2 1.6 2 0 3.5-1.4 3.5-3.6"/>`,
  search_highlight: `<circle cx="10.5" cy="10.5" r="6.5"/><path d="m20 20-4.8-4.8M7.5 10.5h6"/>`,
  organize: `<rect x="3" y="3" width="7.5" height="7.5" rx="1.5"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="1.5"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="1.5"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="1.5"/>`,
  add_pages: `${DOC}<path d="M12 11v6M9 14h6"/>`,
  remove_pages: `${DOC}<path d="M9 14h6"/>`,
  split: `<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M20 4 8.1 15.9M14.5 14.5 20 20M8.1 8.1 12 12"/>`,
  merge: `<path d="M6 3v5a6 6 0 0 0 6 6 6 6 0 0 0 6-6V3M12 14v7M9 18l3 3 3-3"/>`,
  extract_pages: `${DOC}<path d="M12 18v-6M9.5 14.5 12 12l2.5 2.5"/>`,
  rotate: `<path d="M20 12a8 8 0 1 1-2.3-5.7"/><path d="M20 4v5h-5"/>`,
  combine: `<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/>`,
  crop: `<path d="M6 2v14a2 2 0 0 0 2 2h14"/><path d="M18 22V8a2 2 0 0 0-2-2H2"/>`,
  watermark: `<path d="M12 3s7 7.2 7 12a7 7 0 0 1-14 0c0-4.8 7-12 7-12z"/><path d="M9 15a3 3 0 0 0 3 3"/>`,
  page_numbers: `<path d="M5 9h14M5 15h14M10 4 8 20M16 4l-2 16"/>`,
  redact: `<rect x="3" y="9.5" width="18" height="5" rx="1" fill="currentColor"/><path d="M3 5.5h11M3 18.5h15"/>`,
  invoice: `${DOC}<path d="M9 11.5h6M9 14h6M11 11.5c2.6 0 2.6 2.5 0 2.5H9l4 4"/>`,
  report: `<path d="M3 3v18h18"/><path d="M7.5 16v-4M12 16V8M16.5 16v-6"/>`,
  convert: `<path d="M4 8h14l-3.5-3.5M20 16H6l3.5 3.5"/>`,
  images_to_pdf: `<rect x="2.5" y="5" width="9" height="8" rx="1.5"/><path d="m2.5 11 2.5-2.5 3.5 3.5"/><path d="M15.5 6H18l3 3v10a1 1 0 0 1-1 1h-4.5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1z"/><path d="M7 17.5h4.5M10 16l1.5 1.5L10 19"/>`,
  protect: `<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>`,
  unlock: `<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 7.8-1.2"/>`,
  ocr: `<path d="M3 7V5a2 2 0 0 1 2-2h2M17 3h2a2 2 0 0 1 2 2v2M21 17v2a2 2 0 0 1-2 2h-2M7 21H5a2 2 0 0 1-2-2v-2"/><path d="M7.5 9h9M7.5 12h9M7.5 15h5"/>`,
  receipt: `<path d="M5 3h14v18l-2.3-1.5-2.4 1.5-2.3-1.5-2.3 1.5-2.4-1.5L5 21z"/><path d="M9 8h6M9 11.5h6M9 15h3"/>`,
  tables_excel: `<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M9 21V9"/><path d="m13 13 4 4m0-4-4 4"/>`,
  fill_form: `<rect x="3" y="4" width="18" height="16" rx="2"/><path d="m7 9.5 1.5 1.5L11 8.5M7 15h.01M13.5 10h4M13.5 15h4"/>`,
  compress: `<path d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7"/>`,
  compare: `<rect x="3" y="4" width="7.5" height="16" rx="1.5"/><rect x="13.5" y="4" width="7.5" height="16" rx="1.5"/><path d="M5.5 8h2.5M5.5 11h2.5M16 8h2.5M16 11h2.5M16 14h2.5"/>`,
  search: `<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.4-4.4"/>`,
  back: `<path d="M19 12H5M11 18l-6-6 6-6"/>`,
  upload: `${DOC}<path d="M12 18v-6M9.5 14.5 12 12l2.5 2.5"/>`,
  tray: `<path d="M3 13h5l1.5 3h5L16 13h5"/><path d="M5.5 5h13L21 13v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-5z"/>`,
  spark: `<path d="M12 3v4M12 17v4M3 12h4M17 12h4M5.6 5.6l2.8 2.8M15.6 15.6l2.8 2.8M18.4 5.6l-2.8 2.8M8.4 15.6l-2.8 2.8"/>`,
  play: `<path d="M7 4.5v15a1 1 0 0 0 1.5.9l12-7.5a1 1 0 0 0 0-1.8l-12-7.5A1 1 0 0 0 7 4.5z"/>`,
  trash: `<path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/>`,
  open: `<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>`,
  download: `<path d="M12 4v11M7 10.5l5 5 5-5M5 20h14"/>`,
  close: `<path d="M6 6l12 12M18 6 6 18"/>`,
  pen: `<path d="M3 21c3-1 5.5-3 8-6l7-7a2.1 2.1 0 0 0-3-3l-7 7c-3 2.5-5 5-6 8z"/>`,
  arrow: `<path d="M5 12h14M13 6l6 6-6 6"/>`,
};
function icon(name, cls = "") {
  const d = ICON_PATHS[name] || ICON_PATHS.spark;
  return `<svg class="ic ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
}

const REG_MARK = `<svg viewBox="0 0 40 40" aria-hidden="true">
  <circle cx="20" cy="20" r="11.5" fill="none" stroke="#14161f" stroke-width="2.4"/>
  <circle cx="20" cy="20" r="5.2" fill="#14161f"/>
  <path d="M20 2v36M2 20h36" stroke="#14161f" stroke-width="2.2"/>
  <circle cx="20" cy="20" r="5.2" fill="none" stroke="#00a6e6" stroke-width="1.6" transform="translate(-1.6 -1.1)" opacity=".9"/>
  <circle cx="20" cy="20" r="5.2" fill="none" stroke="#e6007e" stroke-width="1.6" transform="translate(1.4 .9)" opacity=".9"/>
</svg>`;

/* ------------------------------------------------------------------ header + footer */
function renderChrome(page, status) {
  const top = $("#top");
  if (top) {
    const ok = status && status.tesseract && status.trocr;
    const tip = status ? `Tesseract ${status.tesseract || "missing"} · TrOCR ${status.trocr ? (status.gpu ? "on GPU" : "on CPU") : "not downloaded"}` : "";
    top.innerHTML = `
      <a class="brand" href="/" aria-label="PDF Press home">${REG_MARK}<b>PDF Press</b></a>
      <nav class="nav" aria-label="Main">
        <a href="/" ${page === "bench" ? 'aria-current="page"' : ""}>Workbench</a>
        <a href="/log" ${page === "log" ? 'aria-current="page"' : ""}>Log</a>
      </nav>
      <div class="top-right">
        <button class="cmdk" type="button" data-palette aria-label="Search tools">${icon("search")}<span>Search</span><kbd>Ctrl K</kbd></button>
        ${status ? `<span class="engines${ok ? "" : " off"}" title="${esc(tip)}"><i></i>OCR${status.gpu ? " · GPU" : ""}</span>` : ""}
        <a class="by-kernels" href="#foot" title="Powered by Kernels"><img src="/static/img/kernels-mark.png" alt="Kernels"></a>
      </div>`;
  }
  const foot = $("#foot");
  if (foot) {
    foot.innerHTML = `
      <a class="powered" href="#top" aria-label="Powered by Kernels">
        <img src="/static/img/kernels.png" alt="Kernels logo">
        <span><small>Powered by</small><b>KERNELS</b></span>
      </a>
      <div class="foot-links"><span class="local"><i></i>Runs locally</span><a href="/">Workbench</a><a href="/log">Log</a><a href="/api/docs">API</a></div>`;
  }
}

/* ------------------------------------------------------------------ command palette (Ctrl K) */
function initPalette(tools, plates, onPick) {
  const plateName = Object.fromEntries((plates || []).map((p) => [p.id, p.name]));
  const el = document.createElement("div");
  el.className = "palette";
  el.hidden = true;
  el.innerHTML = `<div class="pal-box" role="dialog" aria-modal="true" aria-label="Find a tool">
      <label class="pal-in">${icon("search")}<input type="text" placeholder="Search ${tools.length} tools" aria-label="Search tools" autocomplete="off" spellcheck="false"><kbd>Esc</kbd></label>
      <ul class="pal-list" role="listbox"></ul></div>`;
  document.body.append(el);
  const input = $("input", el);
  const list = $(".pal-list", el);
  let items = [], at = 0, back = null;
  const draw = () => {
    const q = input.value.trim().toLowerCase();
    items = tools.filter((t) => !q || [t.name, t.blurb, t.id, plateName[t.plate], ...t.libs.map((l) => LIB_NAMES[l] || l), ...t.reqs.map((r) => `#${r}`)]
      .join(" ").toLowerCase().includes(q));
    at = Math.max(0, Math.min(at, items.length - 1));
    list.innerHTML = items.map((t, i) => `<li role="option" data-id="${t.id}" data-plate="${t.plate}" aria-selected="${i === at}">
        <span class="pal-ic">${icon(t.id)}</span><b>${esc(t.name)}</b><span class="pal-plate">${esc(plateName[t.plate] || "")}</span></li>`).join("")
      || `<li class="pal-empty">No tool matches</li>`;
  };
  const mark = () => $$("li[data-id]", list).forEach((li, i) => {
    li.setAttribute("aria-selected", i === at);
    if (i === at) li.scrollIntoView({ block: "nearest" });
  });
  const open = () => {
    if (!el.hidden) return;
    back = document.activeElement;
    el.hidden = false;
    input.value = "";
    at = 0;
    draw();
    requestAnimationFrame(() => el.classList.add("open"));
    input.focus();
  };
  const close = () => {
    el.classList.remove("open");
    setTimeout(() => { el.hidden = true; }, 180);
    if (back && back.focus) back.focus();
  };
  const pick = (id) => { close(); if (id) onPick(id); };
  input.addEventListener("input", () => { at = 0; draw(); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); at = Math.min(items.length - 1, at + 1); mark(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); at = Math.max(0, at - 1); mark(); }
    else if (e.key === "Enter") { e.preventDefault(); pick(items[at] && items[at].id); }
    else if (e.key === "Escape") { e.preventDefault(); close(); }
  });
  list.addEventListener("click", (e) => { const li = e.target.closest("[data-id]"); if (li) pick(li.dataset.id); });
  list.addEventListener("mousemove", (e) => {
    const li = e.target.closest("[data-id]");
    if (!li) return;
    const i = $$("li[data-id]", list).indexOf(li);
    if (i !== at) { at = i; $$("li[data-id]", list).forEach((x, k) => x.setAttribute("aria-selected", k === at)); }
  });
  el.addEventListener("mousedown", (e) => { if (e.target === el) close(); });
  document.addEventListener("click", (e) => { if (e.target.closest("[data-palette]")) open(); });
  addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); el.hidden ? open() : close(); }
    else if (e.key === "/" && el.hidden && !e.target.closest("input, textarea, select, [contenteditable]")) { e.preventDefault(); open(); }
  });
  return { open, close };
}

/* page spec helpers: "1-3, 5" <-> [1,2,3,5] (1-based) */
function specToSet(spec, n) {
  const s = String(spec || "").trim().toLowerCase();
  const out = new Set();
  if (!s || s === "all") { for (let i = 1; i <= n; i++) out.add(i); return out; }
  if (s === "odd") { for (let i = 1; i <= n; i += 2) out.add(i); return out; }
  if (s === "even") { for (let i = 2; i <= n; i += 2) out.add(i); return out; }
  for (const part of s.replace(/last/g, String(n)).split(/[,;\s]+/)) {
    const m = part.match(/^(\d*)-(\d*)$/);
    if (m) {
      let a = +(m[1] || 1), b = +(m[2] || n);
      if (a > b) [a, b] = [b, a];
      for (let i = a; i <= Math.min(b, n); i++) out.add(i);
    } else if (/^\d+$/.test(part) && +part <= n) out.add(+part);
  }
  return out;
}
function setToSpec(set, n) {
  const arr = [...set].sort((a, b) => a - b);
  if (!arr.length) return "";
  if (arr.length === n && n > 1) return "all";
  const parts = [];
  let a = arr[0], prev = arr[0];
  for (const x of arr.slice(1).concat([null])) {
    if (x !== null && x === prev + 1) { prev = x; continue; }
    parts.push(a === prev ? `${a}` : `${a}-${prev}`);
    if (x !== null) a = prev = x;
  }
  return parts.join(", ");
}
