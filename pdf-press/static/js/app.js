/* PDF Press workbench */
const S = { meta: null, files: [], active: null, plate: "all", q: "", tool: null, running: false, getters: [] };
const PLATE_INK = { extract: "cyan", pages: "magenta", create: "yellow", smart: "key" };
const SAMPLE_INK = { report: "#00a6e6", scan: "#e6007e", handwriting: "#d49a00", invoice: "#14161f", receipt: "#f26b1d", form: "#7a4dff", logo: "#0f2147" };
const BOX_COLORS = { words: "#00a6e6", word: "#00a6e6", lines: "#e6007e", blocks: "#d49a00", chars: "#00a6e6", link: "#e6007e", table: "#00a6e6",
  table2: "#e6007e", annot: "#e6007e", vector: "#7a4dff", hit: "#d49a00" };
const reduced = REDUCED;
const SAMPLE_ICON = { report: "report", scan: "ocr", handwriting: "pen", invoice: "invoice", receipt: "receipt", form: "fill_form", logo: "extract_images" };
const SAMPLE_SHORT = { report: "Report", scan: "Scan", handwriting: "Handwriting", invoice: "Invoice", receipt: "Receipt", form: "Form", logo: "Logo" };

const activeFile = () => S.files.find((f) => f.fid === S.active) || null;
const pdfFiles = () => S.files.filter((f) => f.kind === "pdf");
const imageFiles = () => S.files.filter((f) => f.kind === "image");
const pageImg = (fid, n, w = 300) => `/api/files/${fid}/page/${n}.png?w=${w}`;
const swap = (fn) => {
  if (document.startViewTransition && !reduced) return document.startViewTransition(fn);
  fn();
  return null;
};

/* ------------------------------------------------------------------ boot */
async function boot() {
  try {
    S.meta = await api("/api/meta");
  } catch (e) {
    renderChrome("bench", null);
    toast("Can't reach the PDF Press server.", true);
    return;
  }
  renderChrome("bench", S.meta.status);
  initPalette(S.meta.tools, S.meta.plates, (id) => openTool(id));
  const reqCount = S.meta.requirements.filter((r) => r.tools.length).length;
  $("#heroFacts").innerHTML = [[S.meta.tools.length, "tools"], [S.meta.libraries.length, "libraries"], [reqCount, "tasks", "/20"]]
    .map(([n, t, of]) => `<li><b><span data-count="${n}">0</span>${of ? `<small>${of}</small>` : ""}</b><span>${t}</span></li>`).join("");
  setTimeout(() => countUp($("#heroFacts")), 700);
  $("#sampleChips").innerHTML = S.meta.samples.map((s, i) =>
    `<button class="sample-chip" type="button" data-sample="${s.id}" title="${esc(s.label)} — ${esc(s.about)}" style="--c:${SAMPLE_INK[s.id] || "#00a6e6"};--n:${i}">${icon(SAMPLE_ICON[s.id] || "upload")}${esc(SAMPLE_SHORT[s.id] || s.label)}</button>`).join("");
  $("#shelfEmpty").innerHTML = `${icon("tray")}<span>No files yet</span>`;
  $("#clearShelf").innerHTML = icon("trash");
  renderTabs();
  renderTools(true);
  await loadFiles();
  const qs = new URLSearchParams(location.search);
  if (qs.get("file") && S.files.some((f) => f.fid === qs.get("file"))) setActive(qs.get("file"), false);
  if (qs.get("tool")) openTool(qs.get("tool"), false);
  wireUpload();
  wireGrid();
  reveal();
}

/* ------------------------------------------------------------------ shelf */
async function loadFiles(selectFid) {
  S.files = await api("/api/files");
  if (selectFid) S.active = selectFid;
  if (!S.files.some((f) => f.fid === S.active)) {
    const pdfs = pdfFiles();
    S.active = pdfs.length ? pdfs[pdfs.length - 1].fid : (S.files[0] || {}).fid || null;
  }
  renderShelf();
  document.body.classList.toggle("has-files", S.files.length > 0);
}

function originTag(f) {
  if (f.origin === "upload") return `<span class="file-tag">upload</span>`;
  if ((f.origin || "").startsWith("sample:")) return `<span class="file-tag sample">sample</span>`;
  const tool = (f.origin || "").startsWith("tool:") ? S.meta.tools.find((t) => t.id === f.origin.slice(5)) : null;
  return `<span class="file-tag made" title="Made by ${esc(tool ? tool.name : "a tool")}">output</span>`;
}

function renderShelf() {
  const list = $("#shelfList");
  $("#shelfEmpty").hidden = S.files.length > 0;
  $("#clearShelf").hidden = S.files.length === 0;
  $("#shelfCount").hidden = S.files.length === 0;
  $("#shelfCount").textContent = S.files.length;
  list.innerHTML = [...S.files].reverse().map((f, i) => {
    const thumb = f.kind === "image" ? `<div class="thumb img" style="background-image:url('${pageImg(f.fid, 1, 160)}')"></div>`
      : `<div class="thumb${f.locked ? " locked" : ""}" style="${f.locked ? "" : `background-image:url('${pageImg(f.fid, 1, 120)}')`}"></div>`;
    const meta = f.kind === "image" ? `${f.width}×${f.height} · ${fmtBytes(f.bytes)}` : `${f.locked ? "locked" : `${f.pages} p`} · ${fmtBytes(f.bytes)}${f.kind === "pdf" && !f.has_text && !f.locked ? " · scan" : ""}`;
    return `<li class="file-card${f.fid === S.active ? " active" : ""}" data-fid="${f.fid}" tabindex="0" style="animation-delay:${Math.min(i, 8) * 40}ms" aria-label="${esc(f.name)}">
      ${thumb}
      <div class="file-body"><div class="file-name" title="${esc(f.name)}">${esc(f.name)}</div><div class="file-meta">${meta} ${originTag(f)}</div></div>
      <div class="file-actions">
        <a class="icon-btn" href="/api/files/${f.fid}/download?inline=1" target="_blank" rel="noopener" title="Open" aria-label="Open ${esc(f.name)}">${icon("open")}</a>
        <a class="icon-btn" href="/api/files/${f.fid}/download" title="Download" aria-label="Download ${esc(f.name)}">${icon("download")}</a>
        <button class="icon-btn" type="button" data-del="${f.fid}" title="Remove" aria-label="Remove ${esc(f.name)}">${icon("close")}</button>
      </div></li>`;
  }).join("");
}

function setActive(fid, rerender = true) {
  S.active = fid;
  renderShelf();
  if (rerender && S.tool) renderToolView(S.tool, true);
}

$("#shelfList").addEventListener("click", async (e) => {
  const del = e.target.closest("[data-del]");
  if (del) {
    e.stopPropagation();
    await api(`/api/files/${del.dataset.del}`, { method: "DELETE" });
    await loadFiles();
    if (S.tool) renderToolView(S.tool, true);
    return;
  }
  if (e.target.closest("a")) return;
  const card = e.target.closest(".file-card");
  if (card) setActive(card.dataset.fid);
});
$("#shelfList").addEventListener("keydown", (e) => {
  const card = e.target.closest(".file-card");
  if (card && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); setActive(card.dataset.fid); }
});
$("#clearShelf").addEventListener("click", async () => {
  if (!confirm("Remove every file from the shelf?")) return;
  await api("/api/files", { method: "DELETE" });
  await loadFiles();
  if (S.tool) renderToolView(S.tool, true);
});

/* ------------------------------------------------------------------ upload */
async function upload(fileList) {
  const files = [...fileList];
  if (!files.length) return;
  const fd = new FormData();
  files.forEach((f) => fd.append("files", f));
  const sheet = $("#drop");
  sheet.classList.add("feeding");
  setTimeout(() => sheet.classList.remove("feeding"), 700);
  try {
    const res = await api("/api/files", { method: "POST", body: fd });
    res.errors.forEach((m) => toast(m, true));
    if (res.added.length) {
      const pdf = res.added.filter((f) => f.kind === "pdf").pop();
      await loadFiles(pdf ? pdf.fid : undefined);
      toast(`Added ${res.added.length} file${res.added.length > 1 ? "s" : ""}`);
      if (S.tool) renderToolView(S.tool, true);
      else $("#bench").scrollIntoView({ behavior: reduced ? "auto" : "smooth" });
    }
  } catch (e) { toast(e.message, true); }
}

function wireUpload() {
  const sheet = $("#drop");
  const input = $("#fileInput");
  input.addEventListener("change", () => { upload(input.files); input.value = ""; });
  sheet.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.click(); } });
  let depth = 0;
  addEventListener("dragenter", (e) => { if ([...(e.dataTransfer?.types || [])].includes("Files")) { depth++; sheet.classList.add("over"); } });
  addEventListener("dragleave", () => { depth = Math.max(0, depth - 1); if (!depth) sheet.classList.remove("over"); });
  addEventListener("dragover", (e) => { if ([...(e.dataTransfer?.types || [])].includes("Files")) e.preventDefault(); });
  addEventListener("drop", (e) => {
    if (!e.dataTransfer?.files?.length) return;
    e.preventDefault(); depth = 0; sheet.classList.remove("over");
    upload(e.dataTransfer.files);
  });
  $("#sampleChips").addEventListener("click", async (e) => {
    const b = e.target.closest("[data-sample]");
    if (!b) return;
    try {
      const meta = await postJSON(`/api/samples/${b.dataset.sample}`);
      await loadFiles(meta.kind === "pdf" ? meta.fid : undefined);
      toast(`${b.textContent.trim()} sample loaded`);
      if (S.tool) renderToolView(S.tool, true);
      else $("#bench").scrollIntoView({ behavior: reduced ? "auto" : "smooth" });
    } catch (err) { toast(err.message, true); }
  });
}

/* ------------------------------------------------------------------ tool grid */
function renderTabs() {
  const count = (id) => S.meta.tools.filter((t) => id === "all" || t.plate === id).length;
  const tabs = [{ id: "all", name: "All", ink: "all" }, ...S.meta.plates];
  $("#plateTabs").innerHTML = `<span class="tab-ink" aria-hidden="true"></span>` + tabs.map((p) =>
    `<button class="plate-tab" role="tab" data-plate="${p.id}" data-ink="${p.ink}" aria-selected="${S.plate === p.id}"><i></i>${esc(p.name)}<small>${count(p.id)}</small></button>`).join("");
  moveInk();
  document.fonts && document.fonts.ready.then(moveInk);
  addEventListener("resize", moveInk);
}

function moveInk() {
  const sel = $('.plate-tab[aria-selected="true"]');
  const ink = $(".tab-ink");
  if (!sel || !ink) return;
  ink.style.width = `${sel.offsetWidth}px`;
  ink.style.transform = `translateX(${sel.offsetLeft}px)`;
  ink.dataset.ink = sel.dataset.ink;
}

function toolCard(t, i) {
  const reqs = t.reqs.length ? t.reqs.map((r) => `#${r}`).join(" ") : "extra";
  return `<button class="tool-card spot" type="button" data-tool="${t.id}" data-plate="${t.plate}" style="--i:${i};view-transition-name:tc-${t.id}" aria-label="${esc(t.name)}. ${esc(t.blurb)}">
    <span class="t-top"><span class="t-icon">${icon(t.id)}</span><span class="req${t.reqs.length ? "" : " bonus"}">${reqs}</span></span>
    <span class="t-name">${esc(t.name)}</span>
    <span class="t-foot">${libDots(t.libs)}<span class="t-blurb">${esc(t.blurb)}</span></span>
    <span class="t-go">${icon("arrow")}</span></button>`;
}

function renderTools(animate = false) {
  const q = S.q.trim().toLowerCase();
  const match = (t) => !q || [t.name, t.blurb, t.id, ...t.libs.map((l) => LIB_NAMES[l] || l), ...t.reqs.map((r) => `#${r}`)].join(" ").toLowerCase().includes(q.replace(/^task\s*/, "#"));
  const tools = S.meta.tools.filter((t) => (S.plate === "all" || t.plate === S.plate) && match(t));
  const grid = $("#toolGrid");
  grid.classList.toggle("animate", animate);
  if (!tools.length) { grid.innerHTML = `<div class="no-tools">${icon("search")}<span>No match for “${esc(S.q)}”</span></div>`; return; }
  if (S.plate === "all" && !q) {
    let i = 0;
    grid.innerHTML = S.meta.plates.map((p) => {
      const list = tools.filter((t) => t.plate === p.id);
      return `<section class="plate-group"><h3 class="plate-head" style="--pc:var(--${p.ink})"><i></i>${esc(p.name)}<small>${list.length}</small></h3>
        <div class="cards">${list.map((t) => toolCard(t, i++)).join("")}</div></section>`;
    }).join("");
  } else {
    grid.innerHTML = `<div class="cards">${tools.map(toolCard).join("")}</div>`;
  }
}

function wireGrid() {
  $("#plateTabs").addEventListener("click", (e) => {
    const b = e.target.closest("[data-plate]");
    if (!b || b.dataset.plate === S.plate) return;
    S.plate = b.dataset.plate;
    $$(".plate-tab").forEach((t) => t.setAttribute("aria-selected", t === b));
    moveInk();
    swap(() => renderTools());
  });
  let qt = null;
  $("#toolSearch").addEventListener("input", (e) => {
    S.q = e.target.value;
    clearTimeout(qt);
    qt = setTimeout(() => swap(() => renderTools()), 90);
  });
  $("#toolGrid").addEventListener("click", (e) => {
    const c = e.target.closest("[data-tool]");
    if (c) openTool(c.dataset.tool);
  });
  addEventListener("keydown", (e) => {
    if (e.key === "Escape" && S.tool && !S.running && !e.target.closest("input, textarea, select") && !$(".palette:not([hidden])")) closeTool();
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && S.tool) { e.preventDefault(); run(); }
  });
  addEventListener("popstate", () => {
    const t = new URLSearchParams(location.search).get("tool");
    if (t) openTool(t, false); else closeTool(false);
  });
}

/* the card's icon and name morph into the tool header (shared-element view transition) */
function nameCard(card, on) {
  if (!card) return;
  $(".t-icon", card).style.viewTransitionName = on ? "tool-icon" : "";
  $(".t-name", card).style.viewTransitionName = on ? "tool-name" : "";
}

function openTool(id, push = true) {
  const tool = S.meta.tools.find((t) => t.id === id);
  if (!tool) return;
  const from = S.tool ? null : $(`.tool-card[data-tool="${id}"]`);
  S.tool = tool;
  if (push) history.pushState({}, "", `?tool=${id}`);
  nameCard(from, true);
  document.body.classList.add("in-tool");
  swap(() => {
    nameCard(from, false);
    $("#gridView").hidden = true;
    $("#toolView").hidden = false;
    renderToolView(tool);
  });
  const top = $("#bench").getBoundingClientRect().top + scrollY - 76;
  if (scrollY > top || scrollY < top - 400) scrollTo({ top, behavior: reduced ? "auto" : "smooth" });
}

function closeTool(push = true) {
  const id = S.tool && S.tool.id;
  S.tool = null;
  if (push) history.pushState({}, "", location.pathname);
  let card = null;
  const vt = swap(() => {
    $("#toolView").hidden = true;
    $("#gridView").hidden = false;
    document.body.classList.remove("in-tool");
    renderTools();
    card = id && $(`.tool-card[data-tool="${id}"]`);
    nameCard(card, true);
  });
  const clear = () => nameCard(card, false);
  if (vt) vt.finished.then(clear, clear); else clear();
}

/* ------------------------------------------------------------------ tool view + forms */
function renderToolView(tool, keepResults = false) {
  const view = $("#toolView");
  const oldResults = keepResults ? $("#results")?.innerHTML : null;
  const f = activeFile();
  const needsPdf = tool.input === "pdf";
  let target = "";
  if (needsPdf) {
    if (f && f.kind === "pdf") {
      target = `<div class="target"><div class="thumb${f.locked ? " locked" : ""}" style="${f.locked ? "" : `background-image:url('${pageImg(f.fid, 1, 100)}')`}"></div>
        <div><b title="${esc(f.name)}">${esc(f.name)}</b><span>${f.locked ? "Locked" : `${f.pages} page${f.pages === 1 ? "" : "s"}`} · ${fmtBytes(f.bytes)}</span></div></div>`;
    } else {
      target = `<div class="target missing">${icon("upload")}<span>Pick a PDF on the shelf</span></div>`;
    }
  }
  view.innerHTML = `
    <div class="tv-head" data-plate="${tool.plate}">
      <button class="back" type="button" id="backBtn" aria-label="All tools" title="All tools (Esc)">${icon("back")}</button>
      <span class="t-icon tv-icon">${icon(tool.id)}</span>
      <div class="tv-title"><div class="tt"><h2>${esc(tool.name)}</h2>${tool.reqs.length ? `<span class="req" title="Assignment task">${tool.reqs.map((r) => `#${r}`).join(" ")}</span>` : ""}</div><p>${esc(tool.blurb)}</p></div>
      <div class="tv-meta">${libRow(tool.libs)}</div>
    </div>
    <div class="tv-grid">
      <form class="card form-card" id="toolForm" novalidate>
        ${target}
        <div id="fields" class="fields"></div>
        <button class="run-btn" type="submit" id="runBtn"><span class="rb-label">Run</span><kbd>Ctrl ↵</kbd><i class="rb-bar"></i></button>
      </form>
      <div class="results" id="results" aria-live="polite">${oldResults || placeholder()}</div>
    </div>`;
  wireResult($("#results"));
  $("#backBtn").addEventListener("click", () => closeTool());
  $("#toolForm").addEventListener("submit", (e) => { e.preventDefault(); run(); });
  buildFields(tool);
}

function placeholder() {
  return `<div class="placeholder"><span class="ph-orb">${icon("spark")}</span><b>Results appear here</b></div>`;
}

function buildFields(tool) {
  const box = $("#fields");
  S.getters = [];
  const fields = [];
  for (const p of tool.params) {
    const wrap = document.createElement("div");
    wrap.className = "field";
    wrap.dataset.key = p.key;
    box.append(wrap);
    const get = FIELD[p.type] ? FIELD[p.type](wrap, p) : FIELD.text(wrap, p);
    S.getters.push({ p, get, wrap });
    fields.push(wrap);
  }
  const refresh = () => {
    const vals = Object.fromEntries(S.getters.map(({ p, get }) => [p.key, safeGet(get)]));
    for (const { p, wrap } of S.getters) {
      if (!p.show_if) continue;
      const ok = Object.entries(p.show_if).every(([k, v]) => (Array.isArray(v) ? v.map(String).includes(String(vals[k])) : String(vals[k]) === String(v)));
      wrap.hidden = !ok;
    }
  };
  box.addEventListener("input", refresh);
  box.addEventListener("change", refresh);
  refresh();
  if (tool.prefill === "docinfo" && S.active && activeFile()?.kind === "pdf") {
    api(`/api/files/${S.active}/docinfo`).then((info) => {
      for (const [k, v] of Object.entries(info)) {
        const inp = $(`[data-key="${k}"] input`, box);
        if (inp && !inp.value) inp.value = v || "";
      }
    }).catch(() => {});
  }
}
function safeGet(get) { try { return get(); } catch { return undefined; } }

function collect() {
  const params = {};
  for (const { p, get, wrap } of S.getters) {
    if (wrap.hidden) continue;
    const v = get();
    if (v && v.__spread) Object.assign(params, v.__spread);
    else params[p.key] = v;
  }
  return params;
}

const label = (p, id) => `<label for="${id}">${esc(p.label)}</label>`;
let uid = 0;
const nid = () => `f${++uid}`;

const FIELD = {
  text(w, p, type = "text") {
    const id = nid();
    w.innerHTML = `${label(p, id)}<input class="input" id="${id}" type="${type}" value="${esc(p.default ?? "")}" placeholder="${esc(p.placeholder || "")}" ${type === "password" ? 'autocomplete="new-password"' : ""}>${p.help ? `<span class="help">${esc(p.help)}</span>` : ""}`;
    const inp = $("input", w);
    return () => inp.value;
  },
  password(w, p) { return FIELD.text(w, p, "password"); },
  number(w, p) {
    const id = nid();
    w.innerHTML = `${label(p, id)}<input class="input" id="${id}" type="number" value="${esc(p.default ?? "")}" ${p.min != null ? `min="${p.min}"` : ""} ${p.max != null ? `max="${p.max}"` : ""} step="${p.step || 1}">`;
    const inp = $("input", w);
    return () => (inp.value === "" ? null : Number(inp.value));
  },
  textarea(w, p) {
    const id = nid();
    w.innerHTML = `${label(p, id)}<textarea id="${id}" placeholder="${esc(p.placeholder || "")}">${esc(p.default ?? "")}</textarea>`;
    const t = $("textarea", w);
    return () => t.value;
  },
  select(w, p) {
    const id = nid();
    w.innerHTML = `${label(p, id)}<select id="${id}">${p.options.map(([v, l]) => `<option value="${esc(v)}" ${String(v) === String(p.default) ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
    const s = $("select", w);
    return () => s.value;
  },
  segmented(w, p) {
    const name = nid();
    w.innerHTML = `<span class="flabel" id="${name}l">${esc(p.label)}</span><div class="seg" role="radiogroup" aria-labelledby="${name}l">${p.options.map(([v, l]) =>
      `<label><input type="radio" name="${name}" value="${esc(v)}" ${String(v) === String(p.default) ? "checked" : ""}><span>${esc(l)}</span></label>`).join("")}</div>`;
    return () => ($("input:checked", w) || {}).value;
  },
  toggle(w, p) {
    w.innerHTML = `<label class="switch"><span>${esc(p.label)}</span><input type="checkbox" ${p.default ? "checked" : ""}><i></i></label>`;
    const c = $("input", w);
    return () => c.checked;
  },
  color(w, p) {
    const id = nid();
    w.innerHTML = `${label(p, id)}<div class="color-row"><input id="${id}" type="color" value="${esc(p.default || "#e6007e")}"><code>${esc(p.default || "#e6007e")}</code></div>`;
    const c = $("input", w);
    c.addEventListener("input", () => { $("code", w).textContent = c.value; });
    return () => c.value;
  },
  range(w, p) {
    const id = nid();
    w.innerHTML = `${label(p, id)}<div class="range"><input id="${id}" type="range" min="${p.min}" max="${p.max}" step="${p.step || 1}" value="${p.default}"><output>${p.default}${esc(p.unit || "")}</output></div>`;
    const r = $("input", w);
    r.addEventListener("input", () => { $("output", w).textContent = `${r.value}${p.unit || ""}`; });
    return () => Number(r.value);
  },
  formats(w, p) {
    const name = nid();
    w.innerHTML = `<span class="flabel">${esc(p.label)}</span><div class="formats" role="radiogroup">${p.options.map(([v, l, lib]) =>
      `<label><input type="radio" name="${name}" value="${v}" ${v === p.default ? "checked" : ""}><span>${esc(l)}<small>${esc(lib)}</small></span></label>`).join("")}</div>`;
    return () => ($("input:checked", w) || {}).value;
  },
  pages(w, p) {
    const id = nid();
    const f = activeFile();
    const n = f && f.kind === "pdf" ? f.pages : 0;
    w.innerHTML = `${label(p, id)}<div class="page-picker"><div class="pp-row"><span class="pp-in"><input class="input" id="${id}" value="${esc(p.default ?? "")}" placeholder="1-3, 5, last" title="${esc(p.help || "")}">${n ? `<small>/ ${n}</small>` : ""}</span>
      ${n ? `<button class="mini-btn" type="button" title="Pick pages from thumbnails">${icon("organize")}Pick</button>` : ""}</div><div class="strip" hidden></div></div>`;
    const inp = $("input", w);
    const strip = $(".strip", w);
    const sync = () => {
      const set = specToSet(inp.value, n);
      $$("button", strip).forEach((b) => b.classList.toggle("on", set.has(+b.dataset.n)));
    };
    $(".mini-btn", w)?.addEventListener("click", () => {
      if (!strip.childElementCount) {
        strip.innerHTML = Array.from({ length: Math.min(n, 150) }, (_, i) =>
          `<button type="button" data-n="${i + 1}" aria-label="Page ${i + 1}"><img loading="lazy" src="${pageImg(f.fid, i + 1, 120)}" alt=""><span>${i + 1}</span></button>`).join("");
      }
      strip.hidden = !strip.hidden;
      sync();
    });
    strip.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      const set = specToSet(inp.value === "all" && p.default === "all" ? "all" : inp.value, n);
      if (!inp.value.trim()) set.clear();
      const k = +b.dataset.n;
      set.has(k) ? set.delete(k) : set.add(k);
      inp.value = setToSpec(set, n);
      sync();
      inp.dispatchEvent(new Event("input", { bubbles: true }));
    });
    inp.addEventListener("input", sync);
    return () => inp.value;
  },
  file(w, p) {
    const id = nid();
    const others = pdfFiles();
    const pick = others.find((f) => f.fid !== S.active) || others[0];
    w.innerHTML = `${label(p, id)}${others.length ? `<select id="${id}">${others.map((f) => `<option value="${f.fid}" ${pick && f.fid === pick.fid ? "selected" : ""}>${esc(f.name)}${f.fid === S.active ? " (this file)" : ""}</option>`).join("")}</select>`
      : `<span class="help">Add another PDF to the shelf</span>`}`;
    return () => ($("select", w) || {}).value || null;
  },
  files(w, p) { return listBuilder(w, p, pdfFiles, true); },
  images(w, p) { return listBuilder(w, p, imageFiles, false); },
  items(w, p) {
    let rows = (p.default || []).map((r) => ({ ...r }));
    const draw = () => {
      const sub = rows.reduce((a, r) => a + (Number(r.qty) || 0) * (Number(r.price) || 0), 0);
      w.innerHTML = `<span class="flabel">${esc(p.label)}</span><table class="items-table"><thead><tr><th style="width:56%">Description</th><th>Qty</th><th>Price</th><th></th></tr></thead><tbody>
        ${rows.map((r, i) => `<tr data-i="${i}"><td><input data-k="desc" value="${esc(r.desc)}" aria-label="Description"></td><td><input data-k="qty" type="number" min="0" step="any" value="${esc(r.qty)}" aria-label="Quantity"></td>
        <td><input data-k="price" type="number" min="0" step="any" value="${esc(r.price)}" aria-label="Unit price"></td><td><button class="icon-btn" type="button" data-rm="${i}" aria-label="Remove line">✕</button></td></tr>`).join("")}
        </tbody></table><div style="display:flex;justify-content:space-between;align-items:center;margin-top:6px"><button class="mini-btn" type="button" data-add>+ Add line</button>
        <span class="items-total">Subtotal ${sub.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span></div>`;
    };
    draw();
    w.addEventListener("input", (e) => {
      const tr = e.target.closest("tr[data-i]");
      if (!tr) return;
      rows[+tr.dataset.i][e.target.dataset.k] = e.target.value;
      const sub = rows.reduce((a, r) => a + (Number(r.qty) || 0) * (Number(r.price) || 0), 0);
      $(".items-total", w).textContent = `Subtotal ${sub.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    });
    w.addEventListener("click", (e) => {
      if (e.target.closest("[data-add]")) { rows.push({ desc: "", qty: 1, price: 0 }); draw(); $$("tr[data-i] input", w).slice(-3)[0]?.focus(); }
      const rm = e.target.closest("[data-rm]");
      if (rm) { rows.splice(+rm.dataset.rm, 1); draw(); }
    });
    return () => rows;
  },
  fields(w, p) {
    const f = activeFile();
    w.innerHTML = `<span class="flabel">${esc(p.label)}</span><div class="help">Reading the form…</div>`;
    let fields = [];
    if (!f || f.kind !== "pdf") { w.innerHTML = `<span class="help">Pick a PDF first</span>`; return () => ({}); }
    api(`/api/files/${f.fid}/fields`).then((res) => {
      fields = res.fields;
      if (!fields.length) { w.innerHTML = `<div class="note info">No form fields here — try the Form sample.</div>`; return; }
      w.innerHTML = `<span class="flabel">${fields.length} field${fields.length > 1 ? "s" : ""}</span>` + fields.map((fd, i) => {
        const id = `ff${i}`;
        const lbl = `<label for="${id}">${esc(fd.label)} <small style="color:var(--muted);font-weight:400">· ${esc(fd.type)}, p${fd.page}</small></label>`;
        if (fd.type === "CheckBox") return `<div class="field"><label class="switch"><span>${esc(fd.label)}</span><input id="${id}" data-name="${esc(fd.name)}" type="checkbox" ${fd.value ? "checked" : ""}><i></i></label></div>`;
        if (fd.options && fd.options.length) return `<div class="field">${lbl}<select id="${id}" data-name="${esc(fd.name)}">${fd.options.map((o) => `<option ${o === fd.value ? "selected" : ""}>${esc(o)}</option>`).join("")}</select></div>`;
        return `<div class="field">${lbl}<input class="input" id="${id}" data-name="${esc(fd.name)}" value="${esc(fd.value || "")}"></div>`;
      }).join("");
    }).catch((e) => { w.innerHTML = `<span class="help">${esc(e.message)}</span>`; });
    return () => Object.fromEntries($$("[data-name]", w).map((el) => [el.dataset.name, el.type === "checkbox" ? el.checked : el.value]));
  },
  organizer(w, p) {
    const f = activeFile();
    if (!f || f.kind !== "pdf" || f.locked) { w.innerHTML = `<span class="help">Pick a PDF first</span>`; return () => []; }
    let pages = Array.from({ length: f.pages }, (_, i) => ({ p: i + 1, r: 0, gone: false }));
    const draw = () => {
      w.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center"><span class="flabel">Drag to reorder</span><button class="mini-btn" type="button" data-reset>Reset</button></div>
        <div class="organizer">${pages.map((pg, i) => `<div class="org-page${pg.gone ? " removed" : ""}" draggable="true" data-i="${i}">
          <img loading="lazy" src="${pageImg(f.fid, pg.p, 150)}" alt="Page ${pg.p}" style="transform:rotate(${pg.r}deg)">
          <b>p${pg.p}${pg.r ? ` · ${pg.r}°` : ""}</b>
          <div class="ops"><button type="button" data-op="l" aria-label="Turn page ${pg.p} left">↺</button><button type="button" data-op="r" aria-label="Turn page ${pg.p} right">↻</button><button type="button" data-op="x" aria-label="${pg.gone ? "Keep" : "Drop"} page ${pg.p}">${pg.gone ? "↩" : "✕"}</button></div></div>`).join("")}</div>`;
    };
    draw();
    let dragI = null;
    w.addEventListener("click", (e) => {
      if (e.target.closest("[data-reset]")) { pages = pages.map((x) => x).sort((a, b) => a.p - b.p).map((x) => ({ ...x, r: 0, gone: false })); draw(); return; }
      const op = e.target.closest("[data-op]");
      if (!op) return;
      const i = +op.closest(".org-page").dataset.i;
      if (op.dataset.op === "x") pages[i].gone = !pages[i].gone;
      else pages[i].r = (pages[i].r + (op.dataset.op === "r" ? 90 : 270)) % 360;
      draw();
    });
    w.addEventListener("dragstart", (e) => { const el = e.target.closest(".org-page"); if (!el) return; dragI = +el.dataset.i; el.classList.add("dragging"); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", "page"); });
    w.addEventListener("dragend", () => { dragI = null; $$(".org-page", w).forEach((x) => x.classList.remove("dragging", "drop-before")); });
    w.addEventListener("dragover", (e) => { const el = e.target.closest(".org-page"); if (dragI == null || !el) return; e.preventDefault(); e.stopPropagation(); $$(".org-page", w).forEach((x) => x.classList.toggle("drop-before", x === el)); });
    w.addEventListener("drop", (e) => {
      const el = e.target.closest(".org-page");
      if (dragI == null || !el) return;
      e.preventDefault(); e.stopPropagation();
      const to = +el.dataset.i;
      const [moved] = pages.splice(dragI, 1);
      pages.splice(to > dragI ? to - 1 : to, 0, moved);
      dragI = null;
      swap(draw);
    });
    return () => pages.filter((x) => !x.gone).map(({ p, r }) => ({ p, r }));
  },
  picks(w, p) {
    const pdfs = pdfFiles();
    let rows = S.active && activeFile()?.kind === "pdf" ? [{ fid: S.active, pages: "1" }] : [];
    const draw = () => {
      w.innerHTML = `<span class="flabel">Pages, in order</span><div class="list-builder">${rows.map((r, i) => `<div class="pick-row" data-i="${i}">
        <select data-k="fid" aria-label="File">${pdfs.map((f) => `<option value="${f.fid}" ${f.fid === r.fid ? "selected" : ""}>${esc(f.name)} (${f.pages}p)</option>`).join("")}</select>
        <input class="input" data-k="pages" value="${esc(r.pages)}" aria-label="Pages" placeholder="1-3">
        <span class="lb-ops" style="display:flex;gap:2px"><button class="icon-btn" type="button" data-up="${i}" aria-label="Move up">↑</button><button class="icon-btn" type="button" data-rm="${i}" aria-label="Remove">✕</button></span></div>`).join("")}</div>
        ${pdfs.length ? `<button class="mini-btn" type="button" data-add>+ Add pages</button>` : `<span class="help">Add PDFs to the shelf first</span>`}`;
    };
    draw();
    w.addEventListener("input", (e) => { const row = e.target.closest("[data-i]"); if (row) rows[+row.dataset.i][e.target.dataset.k] = e.target.value; });
    w.addEventListener("change", (e) => { const row = e.target.closest("[data-i]"); if (row) rows[+row.dataset.i][e.target.dataset.k] = e.target.value; });
    w.addEventListener("click", (e) => {
      if (e.target.closest("[data-add]")) { const other = pdfs.find((f) => !rows.some((r) => r.fid === f.fid)) || pdfs[0]; rows.push({ fid: other.fid, pages: "1" }); draw(); }
      const up = e.target.closest("[data-up]");
      if (up && +up.dataset.up > 0) { const i = +up.dataset.up; [rows[i - 1], rows[i]] = [rows[i], rows[i - 1]]; draw(); }
      const rm = e.target.closest("[data-rm]");
      if (rm) { rows.splice(+rm.dataset.rm, 1); draw(); }
    });
    return () => rows;
  },
  margins(w, p) {
    const f = activeFile();
    const vals = { top: 6, right: 8, bottom: 6, left: 8 };
    w.innerHTML = `<span class="flabel">${esc(p.label)}</span><div class="margins-box"><div style="display:grid;gap:6px">${Object.keys(vals).map((k) =>
      `<div class="range"><input type="range" min="0" max="45" value="${vals[k]}" data-m="${k}" aria-label="${k} margin"><output>${k[0].toUpperCase()}${k.slice(1)} ${vals[k]}%</output></div>`).join("")}</div>
      ${f && f.kind === "pdf" && !f.locked ? `<div class="crop-preview"><img src="${pageImg(f.fid, 1, 240)}" alt="Page 1 preview"><div class="win"></div></div>` : ""}</div>`;
    const place = () => {
      const win = $(".win", w);
      if (win) Object.assign(win.style, { top: `${vals.top}%`, right: `${vals.right}%`, bottom: `${vals.bottom}%`, left: `${vals.left}%` });
    };
    w.addEventListener("input", (e) => {
      const k = e.target.dataset.m;
      if (!k) return;
      vals[k] = +e.target.value;
      e.target.nextElementSibling.textContent = `${k[0].toUpperCase()}${k.slice(1)} ${vals[k]}%`;
      place();
    });
    place();
    return () => ({ __spread: { ...vals } });
  },
};

function listBuilder(w, p, source, prefill) {
  const items = source();
  let chosen = prefill ? (items.length <= 4 ? items.map((f) => f.fid) : [S.active].filter(Boolean)) : items.map((f) => f.fid).slice(0, 6);
  const draw = () => {
    const name = (fid) => (S.files.find((f) => f.fid === fid) || {}).name || "?";
    const left = items.filter((f) => !chosen.includes(f.fid));
    w.innerHTML = `<span class="flabel">${esc(p.label)}</span><div class="list-builder">${chosen.map((fid, i) => `<div class="lb-item"><b>${i + 1}</b><span>${esc(name(fid))}</span>
      <span class="lb-ops"><button type="button" data-up="${i}" aria-label="Move up">↑</button><button type="button" data-rm="${i}" aria-label="Remove">✕</button></span></div>`).join("") || `<span class="help">Nothing chosen</span>`}</div>
      ${left.length ? `<div class="lb-add"><select aria-label="Add a file">${left.map((f) => `<option value="${f.fid}">${esc(f.name)}</option>`).join("")}</select><button class="mini-btn" type="button" data-add>Add</button></div>`
        : items.length ? "" : `<span class="help">Add ${source === imageFiles ? "images" : "PDFs"} to the shelf first</span>`}`;
  };
  draw();
  w.addEventListener("click", (e) => {
    if (e.target.closest("[data-add]")) { chosen.push($("select", w).value); draw(); }
    const up = e.target.closest("[data-up]");
    if (up && +up.dataset.up > 0) { const i = +up.dataset.up; [chosen[i - 1], chosen[i]] = [chosen[i], chosen[i - 1]]; draw(); }
    const rm = e.target.closest("[data-rm]");
    if (rm) { chosen.splice(+rm.dataset.rm, 1); draw(); }
  });
  return () => chosen;
}

/* ------------------------------------------------------------------ run */
async function run() {
  const tool = S.tool;
  if (!tool || S.running) return;
  if (tool.input === "pdf" && !(activeFile() && activeFile().kind === "pdf")) { toast("Pick a PDF on the shelf first", true); return; }
  const params = collect();
  S.running = true;
  const btn = $("#runBtn");
  btn.disabled = true;
  btn.classList.add("busy");
  $(".rb-label", btn).textContent = "Running";
  const res = $("#results");
  const libs = tool.libs;
  const libTag = (l) => `<span class="lib" style="--c:${LIB_COLORS[l] || "#64748b"}">${esc(LIB_NAMES[l] || l)}</span>`;
  res.innerHTML = `<div class="press card"><div class="press-bars"><i></i><i></i><i></i><i></i></div><span id="pressMsg">${libTag(libs[0])}</span></div>`;
  let k = 0;
  const tick = setInterval(() => { const m = $("#pressMsg"); if (m) m.innerHTML = libTag(libs[++k % libs.length]); }, 1000);
  try {
    const out = await postJSON(`/api/run/${tool.id}`, { file: tool.input === "pdf" ? S.active : null, params });
    clearInterval(tick);
    if (out.outputs.some((o) => o.fid)) await loadFiles();
    renderResult(out);
  } catch (e) {
    clearInterval(tick);
    renderResult({ ok: false, error: e.message, views: [], outputs: [], steps: [], ms: 0 });
  } finally {
    S.running = false;
    const b = $("#runBtn");
    if (b) { b.disabled = false; b.classList.remove("busy"); $(".rb-label", b).textContent = "Run"; }
  }
}

const CHECK = `<svg viewBox="0 0 24 24" aria-hidden="true"><path class="draw" d="M5 12.5 10 17.5 19 7" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>`;

function pipeline(steps) {
  const seq = [];
  for (const s of steps) if (seq[seq.length - 1] !== s.lib) seq.push(s.lib);
  return seq.map((l, i) => `<span class="pstep" style="--i:${i}">${i ? `<i class="arr" aria-hidden="true"></i>` : ""}<span class="lib" style="--c:${LIB_COLORS[l] || "#64748b"}">${esc(LIB_NAMES[l] || l)}</span></span>`).join("");
}

function renderResult(r) {
  const box = $("#results");
  if (!box) return;
  const parts = [];
  parts.push(`<div class="summary${r.ok ? "" : " fail"}"><span class="mark">${r.ok ? CHECK : "!"}</span><p>${esc(r.ok ? r.summary : r.error)}</p><span class="ms">${r.ms ? fmtMs(r.ms) : ""}</span></div>`);
  const outs = (r.outputs || []).filter((o) => !o.hidden);
  if (outs.length) {
    parts.push(`<div class="outputs">${outs.map((o, i) => {
      const dl = `<a class="out-btn" href="${o.url}?dl=1" download style="--i:${i}"><span class="ext">${esc(o.ext)}</span>${esc(o.label)} <small>${fmtBytes(o.bytes)}</small>${icon("download")}</a>`;
      if (o.ext === "pdf" && o.fid) return dl + `<button class="out-btn shelf-btn" type="button" data-work="${o.fid}">Use this PDF ${icon("arrow")}</button>`;
      if (o.ext === "pdf") return dl + `<button class="out-btn shelf-btn" type="button" data-shelve="${o.url}">Add to shelf</button>`;
      if (["html", "svg", "txt", "md", "json", "csv"].includes(o.ext)) return dl + `<a class="out-btn" href="${o.url}" target="_blank" rel="noopener">Open ${icon("open")}</a>`;
      return dl;
    }).join("")}</div>`);
  }
  if (r.steps && r.steps.length) {
    parts.push(`<details class="view trace-box"><summary><span class="tb-title">How it was done</span><span class="pipe">${pipeline(r.steps)}</span><span class="tb-n">${r.steps.length} steps</span></summary>
      <ol class="trace">${r.steps.map((s, i) =>
      `<li style="--c:${LIB_COLORS[s.lib] || "#64748b"};--i:${i}"><div>${libChip(s.lib)}<code>${esc(s.call)}</code>${s.detail ? `<span class="det">${esc(s.detail)}</span>` : ""}<span class="why">${esc(s.why)}</span></div><span class="t">${s.ms ? fmtMs(s.ms) : ""}</span></li>`).join("")}</ol></details>`);
  }
  (r.views || []).forEach((v, i) => parts.push(VIEW[v.type] ? VIEW[v.type](v, i, r) : ""));
  box.innerHTML = parts.join("");
  wireResult(box);
}

const VIEW = {
  stats: (v) => `<div class="stats">${v.items.map((s) => `<div class="stat"><span>${esc(s.label)}</span><b>${esc(s.value)}</b></div>`).join("")}</div>`,
  kv: (v, i) => `<section class="view" style="--i:${i}"><h4>${esc(v.title)}</h4><dl class="kv">${v.items.map(([k, val]) => `<dt>${esc(k)}</dt><dd>${esc(val)}</dd>`).join("")}</dl></section>`,
  note: (v) => `<div class="note ${v.tone || "info"}">${esc(v.text)}</div>`,
  table: (v, i) => `<section class="view" style="--i:${i}"><h4>${esc(v.title)}</h4><div class="tbl-wrap"><table class="data"><thead><tr>${v.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead>
    <tbody>${v.rows.map((row) => `<tr>${row.map((c) => `<td${typeof c === "number" ? ' class="num"' : ""}>${esc(typeof c === "number" ? (Number.isInteger(c) ? c : +c.toFixed(2)) : c)}</td>`).join("")}</tr>`).join("") || `<tr><td colspan="${v.columns.length}">No rows.</td></tr>`}</tbody></table></div>${v.note ? `<p class="tbl-note">${esc(v.note)}</p>` : ""}</section>`,
  text: (v, i) => {
    const tabs = v.pages.length > 1 ? `<div class="tabs" role="tablist">${v.pages.map((p, k) => `<button type="button" role="tab" data-tab="${k}" aria-selected="${k === 0}">${esc(p.label)}</button>`).join("")}</div>` : "";
    return `<section class="view text-view" style="--i:${i}"><h4>${esc(v.title)} <button class="mini-btn copy" type="button" data-copy>Copy</button></h4>${tabs}<pre class="text" data-pages='${esc(JSON.stringify(v.pages.map((p) => p.text)))}'>${esc(v.pages[0]?.text || "")}</pre></section>`;
  },
  gallery: (v, i) => {
    if (v.list) return `<section class="view" style="--i:${i}"><h4>${esc(v.title)}</h4><div class="lines-list">${v.items.map((g) => `<div class="line-item"><img src="${g.src}" alt="" loading="lazy"><b>${esc(g.caption)}</b></div>`).join("")}</div></section>`;
    const wide = v.items.some((g) => g.wide);
    return `<section class="view" style="--i:${i}"><h4>${esc(v.title)}</h4><div class="gallery${wide ? " wide" : ""}">${v.items.map((g) => `<figure><a href="${g.href || g.src}" target="_blank" rel="noopener">${g.src ? `<img src="${g.src}" alt="${esc(g.caption)}" loading="lazy">` : `<span style="display:grid;place-items:center;height:150px;color:var(--muted)">no preview</span>`}</a><figcaption>${esc(g.caption)}</figcaption></figure>`).join("")}</div></section>`;
  },
  tree: (v, i) => `<section class="view" style="--i:${i}"><h4>${esc(v.title)}</h4><ul class="tree">${v.items.map((t) => `<li class="l${Math.min(t.level, 3)}" style="padding-left:${8 + (t.level - 1) * 22}px">${esc(t.title)}<span class="pg">p${t.page}</span></li>`).join("")}</ul></section>`,
  overlay: (v, i) => {
    if (!v.pages.length) return "";
    const tabs = v.pages.length > 1 ? `<div class="tabs" role="tablist">${v.pages.map((p, k) => `<button type="button" role="tab" data-ov="${k}" aria-selected="${k === 0}">Page ${p.page} · ${p.boxes.length}</button>`).join("")}</div>` : "";
    return `<section class="view overlay-view" style="--i:${i}" data-ovpages='${esc(JSON.stringify(v.pages))}'><h4>${esc(v.title)}</h4>${tabs}
      <div class="overlay-wrap"><div class="overlay-tools"><label class="switch" style="gap:8px"><input type="checkbox" checked data-boxes><i></i><span>Show boxes</span></label><span class="hover-tip">Hover a box…</span></div>
      <div class="overlay">${overlayInner(v.pages[0])}</div></div></section>`;
  },
  swatches: (v, i) => v.items.length ? `<section class="view" style="--i:${i}"><h4>${esc(v.title)}</h4><div class="swatches">${v.items.map((s) => `<span class="swatch"><i style="background:${s.hex}"></i>${s.hex} · ${s.count}</span>`).join("")}</div></section>` : "",
  pdf: (v, i, r) => {
    const o = (r.outputs || []).find((x) => x.fid === v.fid);
    const f = S.files.find((x) => x.fid === v.fid) || (o && o.shelf) || {};
    const n = Math.min(f.pages || 1, 10);
    if (f.locked) return `<section class="view" style="--i:${i}"><h4>Result</h4><div class="note info">Encrypted — download it to open with the password.</div></section>`;
    return `<section class="view" style="--i:${i}"><h4>Result · ${esc(f.name || "new PDF")} <a class="mini-btn copy" href="/api/files/${v.fid}/download?inline=1" target="_blank" rel="noopener">Open ↗</a></h4>
      <div class="pdf-prev">${Array.from({ length: n }, (_, k) => `<a href="/api/files/${v.fid}/download?inline=1" target="_blank" rel="noopener"><img loading="lazy" src="${pageImg(v.fid, k + 1, 260)}" alt="Page ${k + 1}"><span>${k + 1}</span></a>`).join("")}</div>
      ${(f.pages || 0) > 10 ? `<p class="tbl-note">First 10 of ${f.pages} pages.</p>` : ""}</section>`;
  },
  frame: (v, i) => `<section class="view" style="--i:${i}"><h4>${esc(v.title)}</h4><iframe class="frame" src="${v.src}" title="${esc(v.title)}" sandbox></iframe></section>`,
  diff: (v, i) => `<section class="view" style="--i:${i}"><h4>${esc(v.title)}</h4><div class="diff">${v.lines.map((l) => `<div class="${l.kind}">${l.kind === "hunk" ? `Page ${l.page} ${esc(l.text)}` : esc(l.text)}</div>`).join("")}</div></section>`,
  meter: (v, i) => {
    const pct = Math.max(2, (v.after / v.before) * 100);
    return `<section class="view" style="--i:${i}"><h4>File size</h4><div class="meter"><div class="meter-row"><span>Before</span><div><i style="width:100%"></i></div><b>${esc(v.before_label)}</b></div>
      <div class="meter-row after"><span>After</span><div><i style="width:${pct}%"></i></div><b>${esc(v.after_label)}</b></div></div></section>`;
  },
};

function overlayInner(pg) {
  return `<img src="${pg.img}" alt="Page ${pg.page}">` + pg.boxes.map((b) => {
    const [x0, y0, x1, y1, lbl, kind] = b;
    const s = `left:${(x0 / pg.w) * 100}%;top:${(y0 / pg.h) * 100}%;width:${Math.max(0.15, ((x1 - x0) / pg.w) * 100)}%;height:${Math.max(0.15, ((y1 - y0) / pg.h) * 100)}%;--bc:${BOX_COLORS[kind] || "#e6007e"}`;
    return `<span class="box" style="${s}" data-tip="${esc(`${lbl}  [${x0.toFixed(1)}, ${y0.toFixed(1)}, ${x1.toFixed(1)}, ${y1.toFixed(1)}]`)}"></span>`;
  }).join("");
}

function wireResult(box) {
  if (box.dataset.wired) return;
  box.dataset.wired = "1";
  box.addEventListener("click", async (e) => {
    const work = e.target.closest("[data-work]");
    if (work) { setActive(work.dataset.work); toast("Switched to the new PDF"); return; }
    const sh = e.target.closest("[data-shelve]");
    if (sh) {
      try { const m = await api(sh.dataset.shelve, { method: "POST" }); await loadFiles(); sh.outerHTML = `<button class="out-btn shelf-btn" type="button" data-work="${m.fid}">Use this PDF ${icon("arrow")}</button>`; toast(`${m.name} added`); }
      catch (err) { toast(err.message, true); }
      return;
    }
    const tab = e.target.closest("[data-tab]");
    if (tab) {
      const sec = tab.closest(".text-view");
      const pages = JSON.parse($("pre", sec).dataset.pages);
      $$("[data-tab]", sec).forEach((b) => b.setAttribute("aria-selected", b === tab));
      $("pre", sec).textContent = pages[+tab.dataset.tab];
      return;
    }
    const cp = e.target.closest("[data-copy]");
    if (cp) { await navigator.clipboard.writeText($("pre", cp.closest("section")).textContent); cp.textContent = "Copied"; setTimeout(() => (cp.textContent = "Copy"), 1400); return; }
    const ov = e.target.closest("[data-ov]");
    if (ov) {
      const sec = ov.closest(".overlay-view");
      const pages = JSON.parse(sec.dataset.ovpages);
      $$("[data-ov]", sec).forEach((b) => b.setAttribute("aria-selected", b === ov));
      $(".overlay", sec).innerHTML = overlayInner(pages[+ov.dataset.ov]);
    }
  });
  box.addEventListener("change", (e) => {
    if (e.target.matches("[data-boxes]")) e.target.closest(".overlay-view").querySelector(".overlay").classList.toggle("hide-boxes", !e.target.checked);
  });
  box.addEventListener("mouseover", (e) => {
    const b = e.target.closest(".box");
    if (b) b.closest(".overlay-view").querySelector(".hover-tip").textContent = b.dataset.tip;
  });
}

boot();
