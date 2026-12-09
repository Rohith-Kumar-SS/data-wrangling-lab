// Wrangle Lab front end. Every number on the page comes from the Python
// server (server.py → wrangle.py). This file only asks for data and draws it.
import * as C from "./charts.js";

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = C.esc;
const nf = new Intl.NumberFormat("en-US");
const n1 = (v) => (Number.isInteger(v) ? String(v) : v.toFixed(1));
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
const OFFLINE = "Could not reach the Python server. Start it with DataWranglingLab.bat (or python webapp\\server.py), then reload this page.";

const state = {
  ov: null,
  scripts: [],
  script: 0,
  mode: "inspect",
  pdFmt: "pandas_csv",
  ex: { gho: "WHOSIS_000001", year: 2012, sex: "BTSX", regions: [], incomes: [], q: "" },
  exData: null,
  rankMode: "top",
  table: { key: "value", dir: "desc", page: 0, size: 12 },
  cmp: { list: ["IND", "JPN", "LSO"], sex: "BTSX", slots: { IND: 0, JPN: 1, LSO: 2 } },
  countryCache: new Map(),
};

// ------------------------------------------------------------------ api
let lastTimer;
async function api(path, opts = {}) {
  const t0 = performance.now();
  let res;
  try {
    res = await fetch(path, opts);
  } catch (e) {
    if (e.name === "AbortError") throw e;
    setStatus(false);
    throw new Error(OFFLINE);
  }
  const ms = performance.now() - t0;
  const lc = $("#lastcall");
  lc.innerHTML = `<b>${esc(opts.method || "GET")}</b> ${esc(path.split("?")[0])} · ${ms.toFixed(0)} ms`;
  lc.classList.add("is-on");
  clearTimeout(lastTimer);
  lastTimer = setTimeout(() => lc.classList.remove("is-on"), 3200);
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try { msg = (await res.json()).detail || msg; } catch (e) {}
    throw new Error(msg);
  }
  return res.json();
}
const qs = (o) => new URLSearchParams(Object.entries(o).filter(([, v]) => v !== "" && v !== undefined && v !== null && !(Array.isArray(v) && !v.length)).map(([k, v]) => [k, Array.isArray(v) ? v.join(",") : v])).toString();
const errorBox = (node, e) => { node.innerHTML = `<div class="error">${esc(e.message || e)}</div>`; };

function setStatus(h) {
  const st = $("#status");
  st.classList.toggle("is-live", !!h);
  st.classList.toggle("is-down", !h);
  $(".status__text", st).textContent = h ? `Python ${h.python} · pandas ${h.pandas} · ${nf.format(h.api_calls)} calls` : "Python server offline";
}
async function pollHealth() {
  try { setStatus(await (await fetch("/api/health")).json()); } catch (e) { setStatus(false); }
}

// ------------------------------------------------------------------ hero: one record, three files
const FIELD_LABEL = {
  country: "Country", year: "Year", sex: "Sex", indicator: "Indicator", numeric: "Numeric", display: "Display value",
  region: "WHO region", income: "Income group", publish: "Publish state", low: "Low", high: "High", comments: "Comments",
};
const FIELD_WHY = {
  country: "CSV and JSON spell the name out. The XML keeps an ISO code and explains it once in <Metadata>.",
  year: "Text in the CSV, a real number in the JSON, an attribute string in the XML.",
  sex: "The XML uses codes: BTSX, FMLE and MLE.",
  indicator: "The XML refers to WHO's indicator code instead of repeating the long name.",
  numeric: "The measurement. JSON stores it as a number; the CSV and XML keep it as text.",
  display: "The rounded value shown to readers. Here it always equals Numeric.",
  region: "The XML stores the WHO region code.",
  income: "The XML stores the World Bank group code.",
  publish: "Identical in all 4,656 records, so it tells you nothing.",
  low: "Empty in every CSV and JSON record, and missing from the XML.",
  high: "Empty in every CSV and JSON record, and missing from the XML.",
  comments: "Empty in every CSV and JSON record, and missing from the XML.",
};
const CHIP_ORDER = ["country", "year", "sex", "indicator", "numeric", "display", "region", "income", "publish", "low", "high", "comments"];
let rosetta = null;
let sweepTimer = null;

function renderSegs(pre, segs, { dimPlain = false } = {}) {
  pre.textContent = "";
  for (const s of segs) {
    if (s.f) {
      const sp = document.createElement("span");
      sp.className = `s ${s.r === "label" ? "s-key" : "s-val"}`;
      sp.dataset.f = s.f;
      sp.textContent = s.t;
      pre.appendChild(sp);
    } else if (dimPlain && s.t.trim()) {
      const sp = document.createElement("span");
      sp.className = "dim";
      sp.textContent = s.t;
      pre.appendChild(sp);
    } else pre.appendChild(document.createTextNode(s.t));
  }
}

function highlight(f) {
  $$("#rosetta .s.hl").forEach((n) => n.classList.remove("hl"));
  $$("#rsChips .fchip").forEach((n) => n.classList.toggle("is-on", n.dataset.f === f));
  if (!f || !rosetta) { $("#rsReadout").textContent = ""; return; }
  $$(`#rosetta .s[data-f="${f}"]`).forEach((n) => n.classList.add("hl"));
  const pick = (segs) => segs.find((s) => s.f === f && s.r === "value")?.t;
  const csv = pick(rosetta.csv.row), json = pick(rosetta.json), xml = pick(rosetta.xml);
  const part = (fmt, v) => `<span class="fmt fmt--${fmt}">${fmt.toUpperCase()}</span> ${v === undefined ? "<i>not in file</i>" : `<span class="mono">${esc(v)}</span>`}`;
  $("#rsReadout").innerHTML = `<b>${esc(FIELD_LABEL[f])}</b> &nbsp;${part("csv", csv)} &nbsp;${part("json", json)} &nbsp;${part("xml", xml)}<br>${esc(FIELD_WHY[f])}`;
}
function stopSweep() { if (sweepTimer) { clearInterval(sweepTimer); sweepTimer = null; } }
function startSweep() {
  if (reduced) { highlight("country"); return; }
  const seq = ["country", "year", "sex", "numeric", "indicator", "country"];
  let i = 0;
  highlight(seq[0]);
  sweepTimer = setInterval(() => {
    i++;
    highlight(seq[i]);
    if (i >= seq.length - 1) stopSweep();
  }, 1500);
}

async function loadRosetta(params) {
  try {
    rosetta = await api("/api/rosetta?" + qs(params));
  } catch (e) { errorBox($("#rsCsv"), e); return; }
  const r = rosetta;
  renderSegs($("#rsCsv"), [...r.csv.header, { t: "\n" }, ...r.csv.row]);
  renderSegs($("#rsJson"), r.json);
  renderSegs($("#rsXml"), r.xml, { dimPlain: true });
  $("#rsCsvWhere").textContent = `data-text.csv · line 1 + line ${nf.format(r.line)}`;
  $("#rsJsonWhere").textContent = `data-text.json · object ${nf.format(r.index + 1)}`;
  $("#rsXmlWhere").textContent = `data-text.xml · FactID ${r.fact_id}`;
  // sync the picker to what was shown
  $("#pkCountry").value = r.key.iso3; $("#pkGho").value = r.key.gho; fillYears(); $("#pkYear").value = r.key.year; $("#pkSex").value = r.key.sex;
  const on = $("#rsChips .fchip.is-on");
  highlight(on ? on.dataset.f : "country");
}

function fillYears() {
  const g = state.ov.indicators.find((i) => i.code === $("#pkGho").value);
  const cur = +$("#pkYear").value;
  $("#pkYear").innerHTML = g.years.map((y) => `<option value="${y}">${y}</option>`).join("");
  $("#pkYear").value = g.years.includes(cur) ? cur : g.years[g.years.length - 1];
}

function initHero() {
  const ov = state.ov;
  $("#kRecords").textContent = nf.format(ov.records);
  $("#pkCountry").innerHTML = ov.countries_list.map((c) => `<option value="${c.iso3}">${esc(c.name)}</option>`).join("");
  $("#pkGho").innerHTML = ov.indicators.map((i) => `<option value="${i.code}">${esc(i.short)}</option>`).join("");
  $("#pkSex").innerHTML = ov.sexes.map((s) => `<option value="${s.code}">${esc(s.name)}</option>`).join("");
  $("#pkGho").value = "WHOSIS_000001"; fillYears(); $("#pkYear").value = 2012; $("#pkCountry").value = "IND"; $("#pkSex").value = "BTSX";
  const fromPicker = () => loadRosetta({ iso3: $("#pkCountry").value, gho: $("#pkGho").value, year: $("#pkYear").value, sex: $("#pkSex").value });
  $("#pkGho").addEventListener("change", () => { fillYears(); fromPicker(); });
  ["#pkCountry", "#pkYear", "#pkSex"].forEach((s) => $(s).addEventListener("change", fromPicker));
  $("#pkRandom").addEventListener("click", () => { stopSweep(); loadRosetta({ index: Math.floor(Math.random() * ov.records) }); });

  $("#rsChips").innerHTML = CHIP_ORDER.map((f) => `<button type="button" class="fchip" data-f="${f}">${esc(FIELD_LABEL[f])}</button>`).join("");
  const onField = (e) => { const t = e.target.closest("[data-f]"); if (t) { stopSweep(); highlight(t.dataset.f); } };
  $("#rosetta").addEventListener("pointerover", onField);
  $("#rosetta").addEventListener("focusin", onField);
  $("#rosetta").addEventListener("click", onField);

  const m = ov.files;
  const src = ov.source.asof ? new Date(ov.source.asof.replace(" ", "T")) : null;
  const created = ov.source.created ? new Date(ov.source.created) : null;
  const dfmt = (d) => d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  if (created) $("#srcDate").textContent = dfmt(created);
  $("#manifest").innerHTML = [
    `<span><b>${nf.format(ov.records)}</b>observations</span>`,
    `<span><b>${ov.countries}</b>countries</span>`,
    `<span><b>${ov.indicators.length}</b>indicators</span>`,
    `<span><b>${ov.years.join(", ")}</b></span>`,
    `<span><b>${ov.sexes.length}</b>sexes</span>`,
    `<span><b>${m.length}</b>files, ${(m.reduce((a, f) => a + f.bytes, 0) / 1048576).toFixed(1)} MB</span>`,
    src ? `<span>WHO data as of <b>${dfmt(src)}</b></span>` : "",
  ].join("");

  const title = $("#heroTitle");
  if (!reduced) {
    title.classList.add("is-raw");
    const go = () => requestAnimationFrame(() => { title.classList.add("is-animating"); title.classList.remove("is-raw"); });
    (document.fonts?.ready || Promise.resolve()).then(() => setTimeout(go, 350));
  }
}

// ------------------------------------------------------------------ step 1: files
async function initFiles() {
  const ov = state.ov;
  $("#xmlMetaLines").textContent = nf.format(ov.xml_metadata_lines);
  const maxB = Math.max(...ov.files.map((f) => f.bytes_per_record));
  const size = (b) => (b > 1048576 ? (b / 1048576).toFixed(2) + " MB" : (b / 1024).toFixed(0) + " KB");
  const csvB = ov.files.find((f) => f.format === "csv").bytes_per_record;
  $("#filesGrid").innerHTML = ov.files.map((f) => `
    <article class="file reveal" data-fmt="${f.format}">
      <div class="file__top">
        <div class="file__name"><b>${esc(f.name)}</b><span class="fmt fmt--${f.format}">${f.format.toUpperCase()}</span></div>
        <div class="file__facts">
          <div class="fact"><span>Size</span><b>${size(f.bytes)}</b></div>
          <div class="fact"><span>Lines</span><b>${nf.format(f.lines)}</b></div>
          <div class="fact"><span>Records</span><b>${nf.format(f.records)}</b></div>
        </div>
        <div class="weight">
          <div class="weight__label"><span>Bytes per record</span><span><b>${nf.format(Math.round(f.bytes_per_record))}</b>${f.format === "csv" ? "" : ` · ${(f.bytes_per_record / csvB).toFixed(1)}× the CSV`}</span></div>
          <div class="weight__track"><div class="weight__fill" data-w="${(f.bytes_per_record / maxB) * 100}"></div></div>
        </div>
      </div>
      <div class="file__raw">
        <div class="pane__head"><span class="pane__where" data-where>first lines</span>
          ${f.format === "xml" ? `<span class="mini-seg"><button type="button" aria-pressed="true" data-start="0">Metadata</button><button type="button" aria-pressed="false" data-start="${ov.xml_metadata_lines}">&lt;Data&gt;</button></span>` : ""}
        </div>
        <pre class="raw" data-pre></pre>
      </div>
    </article>`).join("");
  const load = async (card, start = 0) => {
    const fmt = card.dataset.fmt;
    try {
      const d = await api(`/api/files/${fmt}?start=${start}&lines=40`);
      const pre = $("[data-pre]", card);
      pre.innerHTML = d.lines.map((l, i) => `<span class="ln">${d.start + i + 1}</span>${esc(l)}`).join("\n");
      pre.scrollTop = 0;
      $("[data-where]", card).textContent = `lines ${nf.format(d.start + 1)}–${nf.format(d.start + d.lines.length)} of ${nf.format(d.total_lines)}`;
    } catch (e) { errorBox($("[data-pre]", card), e); }
  };
  $$("#filesGrid .file").forEach((card) => {
    load(card);
    $$(".mini-seg button", card).forEach((b) => b.addEventListener("click", () => {
      $$(".mini-seg button", card).forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      load(card, +b.dataset.start);
    }));
  });
}

// ------------------------------------------------------------------ step 2: parse lab
function highlightPython(src) {
  const re = /(b?"""[\s\S]*?"""|b?'''[\s\S]*?'''|b?'(?:\\.|[^'\\\n])*'|b?"(?:\\.|[^"\\\n])*"|#[^\n]*|\b\d+(?:\.\d+)?\b|\b(?:import|from|as|for|in|if|else|elif|def|return|with|not|and|or|None|True|False)\b|\b[A-Za-z_]\w*(?=\())/g;
  let out = "", last = 0, m;
  while ((m = re.exec(src))) {
    out += esc(src.slice(last, m.index));
    const t = m[0];
    const cls = t.startsWith("#") ? "com" : /^b?["']/.test(t) ? "str" : /^\d/.test(t) ? "num" : /^(import|from|as|for|in|if|else|elif|def|return|with|not|and|or|None|True|False)$/.test(t) ? "k" : "fn";
    out += t.split("\n").map((p) => `<span class="${cls}">${esc(p)}</span>`).join("\n");
    last = m.index + t.length;
  }
  return out + esc(src.slice(last));
}

const METHOD = { "import_csv_data.py": "csv_reader", "import_csv_dict_data.py": "csv_dictreader", "import_json_data.py": "json_loads", "import_xml_data.py": "xml_etree" };

function renderScript() {
  const sc = state.scripts[state.script];
  $$("#scriptTabs .tab").forEach((t, i) => t.setAttribute("aria-selected", String(i === state.script)));
  $("#codeName").textContent = sc.name;
  const lines = sc.source.replace(/\n$/, "").split("\n");
  $("#codeMeta").textContent = `${lines.length} lines · ${sc.summary.split(".")[0].toLowerCase()}`;
  const noteAt = new Map(sc.notes.map((n) => [n.line, n]));
  $("#codeView").innerHTML = highlightPython(sc.source.replace(/\n$/, "")).split("\n")
    .map((h, i) => `<span class="line${noteAt.has(i + 1) ? " has-note" : ""}" data-line="${i + 1}"><span class="ln">${i + 1}</span>${h || " "}</span>`).join("");
  $("#codeNotes").innerHTML = sc.notes.map((n) => `<li data-line="${n.line}"><span class="ln-ref">line ${n.line}</span><span>${esc(n.text)}</span></li>`).join("");
  $("#pdFmt").hidden = sc.format !== "all" || state.mode !== "inspect";
  $("#runBtn").textContent = state.mode === "inspect" ? "Inspect in Python" : `Run ${sc.name}`;
  if (state.mode === "inspect") runLab();
  else $("#labOut").innerHTML = `<div class="empty">Runs <code>python ${esc(sc.name)}</code> inside D:\\DataWrangling and captures what it prints.<br>Select <b>Run ${esc(sc.name)}</b> to start it.</div>`;
}

function hotLine(n, on) {
  $$(`#codeView .line[data-line="${n}"], #codeNotes li[data-line="${n}"]`).forEach((x) => x.classList.toggle("is-hot", on));
}

function typeBadge(t) {
  const cls = /^(int|float|int64|float64|int32|bool)$/.test(t) ? "type--num" : /NaN/.test(t) ? "type--nan" : t === "missing" ? "type--missing" : "";
  return `<span class="type ${cls}">${esc(t)}</span>`;
}
const pyRepr = (v) => (typeof v === "string" ? `'${v}'` : v === null ? "None" : String(v));

function renderInspect(d, sc) {
  const warnRe = /CÃ´te|fails|Fails/;
  let html = `<div class="out__meta">
      <span class="pill"><b>${esc(d.container)}</b></span>
      <span class="pill">${nf.format(d.count)} items</span>
      <span class="pill">${d.elapsed_ms} ms in Python</span>
    </div>
    <ul class="findings">${d.notes.map((n) => `<li class="${warnRe.test(n) ? "warn" : ""}">${esc(n)}</li>`).join("")}</ul>`;
  const s0 = d.sample[0];
  if (s0.kind === "frame") {
    html += `<div class="table-scroll"><table><thead><tr><th>column</th><th>dtype</th><th class="num">NaN</th><th class="num">''</th><th class="num">unique</th></tr></thead><tbody>${
      s0.columns.map((c) => `<tr><td class="mono">${esc(c.name)}</td><td>${typeBadge(c.dtype)}</td><td class="num">${nf.format(c.nulls)}</td><td class="num">${nf.format(c.empty)}</td><td class="num">${nf.format(c.unique)}</td></tr>`).join("")
    }</tbody></table></div>
    <p class="hint">${s0.memory_kb} KB in memory. First ${s0.rows.length} rows:</p>
    <div class="table-scroll"><table class="data"><thead><tr>${s0.columns.map((c) => `<th>${esc(c.name)}</th>`).join("")}</tr></thead><tbody>${
      s0.rows.map((r) => `<tr>${r.map((v) => `<td class="${v === null ? "na" : ""}">${v === null ? "NaN" : esc(v === "" ? "''" : v)}</td>`).join("")}</tr>`).join("")
    }</tbody></table></div>`;
  } else {
    const label = (i) => d.method === "csv_reader" ? `rows[${i}]${i === 0 ? " · the header" : ""}` : d.method === "json_loads" || d.method === "xml_etree" ? `data[${i}]` : `row ${i + 1}`;
    html += `<div class="records">${d.sample.map((rec, i) => `
      <div class="rec"><div class="rec__head">${esc(label(i))} · ${rec.kind === "list" ? "list" : "dict"} of ${rec.items.length}</div>
      <div class="kv ${rec.kind === "list" ? "kv--list" : ""}">${rec.items.map((it, j) => `
        <span class="k">${rec.kind === "list" ? j : esc(pyRepr(it.k))}</span><span class="v">${esc(pyRepr(it.v))}</span>${typeBadge(it.t)}`).join("")}
      </div></div>`).join("")}</div>`;
  }
  return html;
}

function renderRun(d) {
  const ok = d.returncode === 0;
  const markMoji = (s) => esc(s).replace(/CÃ´te/g, "<mark>CÃ´te</mark>");
  let body = `<span class="prompt">PS D:\\DataWrangling&gt; python ${esc(d.name)}</span>\n`;
  body += d.stdout_head.map((l) => markMoji(l.text) + (l.more ? `<span class="more"> … ${nf.format(l.more)} more characters on this line</span>` : "")).join("\n");
  if (d.stdout_rest) body += `\n<span class="more">… ${nf.format(d.stdout_rest)} more lines</span>`;
  if (d.stderr) body += `\n<span class="err">${esc(d.stderr)}</span>`;
  let html = `<div class="out__meta">
    <span class="pill ${ok ? "pill--ok" : "pill--bad"}">${ok ? "Finished · exit code 0" : `Failed · exit code ${d.returncode ?? "–"}`}</span>
    <span class="pill">${nf.format(Math.round(d.elapsed_ms))} ms</span>
    <span class="pill">${nf.format(d.stdout_lines)} lines · ${(d.stdout_bytes / 1024).toFixed(0)} KB printed</span>
  </div>`;
  if (d.diagnosis) html += `<div class="callout callout--bad"><b>Why it failed</b><span>${esc(d.diagnosis)}</span></div>`;
  if (d.mojibake) html += `<div class="callout callout--warn"><b>${nf.format(d.mojibake)} lines print “CÃ´te d'Ivoire”</b><span>The file is UTF-8, but <code>open()</code> without <code>encoding=</code> uses this PC's default (cp1252), so “ô” turns into “Ã´”. Add <code>encoding='utf-8'</code> to the <code>open()</code> call.</span></div>`;
  html += `<div class="console"><pre>${body}</pre></div>`;
  return html;
}

let labSeq = 0;
async function runLab() {
  const sc = state.scripts[state.script];
  const seq = ++labSeq;
  const btn = $("#runBtn");
  btn.disabled = true;
  $("#labOut").innerHTML = `<div class="skeleton" style="width:60%"></div><div class="skeleton"></div><div class="skeleton" style="width:80%"></div>`;
  try {
    let html;
    if (state.mode === "inspect") {
      const method = METHOD[sc.name] || state.pdFmt;
      html = renderInspect(await api(`/api/inspect/${method}?n=2`), sc);
    } else {
      html = renderRun(await api(`/api/scripts/${encodeURIComponent(sc.name)}/run`, { method: "POST" }));
      pollHealth();
    }
    if (seq === labSeq) $("#labOut").innerHTML = html;
  } catch (e) { if (seq === labSeq) errorBox($("#labOut"), e); }
  finally { if (seq === labSeq) btn.disabled = false; }
}

function initParse() {
  $("#scriptTabs").innerHTML = state.scripts.map((s, i) => `<button class="tab" role="tab" type="button" aria-selected="${i === 0}" data-i="${i}"><span class="fmt fmt--${s.format}">${s.format === "all" ? "ALL" : s.format.toUpperCase()}</span>${esc(s.name)}</button>`).join("");
  $("#scriptTabs").addEventListener("click", (e) => { const t = e.target.closest(".tab"); if (t) { state.script = +t.dataset.i; renderScript(); } });
  $$("#parse .lab__actions > .seg button").forEach((b) => b.addEventListener("click", () => {
    state.mode = b.dataset.mode;
    $$("#parse .lab__actions > .seg button").forEach((x) => x.setAttribute("aria-checked", String(x === b)));
    renderScript();
  }));
  $$("#pdFmt button").forEach((b) => b.addEventListener("click", () => {
    state.pdFmt = b.dataset.fmt;
    $$("#pdFmt button").forEach((x) => x.setAttribute("aria-checked", String(x === b)));
    runLab();
  }));
  $("#runBtn").addEventListener("click", runLab);
  const over = (e) => { const l = e.target.closest("[data-line]"); $$("#parse .is-hot").forEach((x) => x.classList.remove("is-hot")); if (l) hotLine(l.dataset.line, true); };
  $("#codeView").addEventListener("pointerover", over);
  $("#codeNotes").addEventListener("pointerover", over);
  $(".lab__code").addEventListener("pointerleave", () => $$("#parse .is-hot").forEach((x) => x.classList.remove("is-hot")));
  renderScript();
}

// ------------------------------------------------------------------ step 3: verify
const STEP_LABELS = ["Read CSV", "Read JSON", "Read XML", "Decode XML codes", "Normalise", "Compare"];
const tick = `<svg viewBox="0 0 16 16" width="11" height="11" aria-hidden="true"><path d="m3.5 8.5 3 3 6-7" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
async function runVerify() {
  const btn = $("#verifyBtn");
  btn.disabled = true;
  $("#verdict").hidden = true;
  $("#pipeline").innerHTML = STEP_LABELS.map((l, i) => `<li class="pstep ${i === 0 ? "is-run" : ""}"><div class="pstep__top"><span class="pstep__label">${l}</span><span class="pstep__tick"></span></div><span class="pstep__ms">waiting</span><span class="pstep__detail"></span></li>`).join("");
  try {
    const d = await api("/api/verify");
    const steps = $$("#pipeline .pstep");
    for (let i = 0; i < d.steps.length; i++) {
      const s = d.steps[i], node = steps[i];
      node.classList.remove("is-run"); node.classList.add("is-done");
      $(".pstep__tick", node).innerHTML = tick;
      $(".pstep__ms", node).textContent = `${s.ms} ms`;
      $(".pstep__detail", node).textContent = s.detail;
      if (steps[i + 1]) steps[i + 1].classList.add("is-run");
      if (!reduced) await new Promise((r) => setTimeout(r, 240));
    }
    const box = (title, c, right) => `<div class="cmp"><div class="cmp__title"><span class="fmt fmt--csv">CSV</span> against <span class="fmt fmt--${right}">${right.toUpperCase()}</span></div>
      <div class="cmp__nums"><div><span>identical</span><b>${nf.format(c.identical)}</b></div><div><span>different</span><b>${c.different}</b></div><div><span>only in CSV</span><b>${c.only_left}</b></div><div><span>only in ${right.toUpperCase()}</span><b>${c.only_right}</b></div></div></div>`;
    const v = $("#verdict");
    v.innerHTML = `<div class="verdict__big ${d.agree ? "" : "is-bad"}"><b>${nf.format(d.csv_vs_xml.identical)} / ${nf.format(d.records)}</b><span>${d.agree ? "records identical in all three files" : "records match. See the differences."}</span></div>
      ${box("", d.csv_vs_json, "json")}${box("", d.csv_vs_xml, "xml")}`;
    v.hidden = false;
    const m = d.matrix;
    $("#matrixRecord").textContent = m.record;
    $("#matrix").innerHTML = `<thead><tr><th>Field</th>${m.readers.map((r) => `<th>${esc(r)}</th>`).join("")}</tr></thead><tbody>${
      m.rows.map((r) => `<tr><td>${esc(r.field)}</td>${r.cells.map((c) => `<td><span class="cell"><span>${esc(c.repr)}</span>${typeBadge(c.type)}</span></td>`).join("")}</tr>`).join("")}</tbody>`;
    pollHealth();
  } catch (e) { errorBox($("#pipeline"), e); }
  finally { btn.disabled = false; btn.textContent = "Run the check again"; }
}

// ------------------------------------------------------------------ step 4: tidy
async function loadQuality() {
  try {
    const q = await api("/api/quality");
    $("#profile").innerHTML = `<thead><tr><th>Column</th><th>pandas dtype</th><th class="num">Empty</th><th class="num">Unique</th><th>Example</th><th>Decision</th></tr></thead><tbody>${
      q.profile.map((p) => `<tr class="${p.verdict === "drop" ? "is-drop" : ""}"><td class="col">${esc(p.column)}</td><td>${typeBadge(p.dtype)}</td><td class="num">${nf.format(p.nulls)}</td><td class="num">${nf.format(p.unique)}</td><td>${p.example === null ? `<span class="na">NaN</span>` : esc(String(p.example).length > 20 ? String(p.example).slice(0, 19) + "…" : p.example)}</td>
        <td><span class="verdict-tag verdict-tag--${p.verdict}">${p.verdict}</span> <span class="h3__sub">${esc(p.reason)}</span></td></tr>`).join("")}</tbody>`;
    const shape = (s) => `${nf.format(s[0])} × ${s[1]}`;
    $("#shapeSteps").innerHTML = `<li><b>Raw CSV</b><span>${q.duplicates === 0 ? "No duplicate keys" : q.duplicates + " duplicate keys"}</span><span class="shape">${shape([q.rows, q.columns])}</span></li>` +
      q.steps.map((s) => `<li><b>${esc(s.label)}</b><span>${esc(s.detail)}</span><span class="shape">${shape(s.shape)}</span></li>`).join("");
    const mx = Math.max(q.memory_kb.before, q.memory_kb.after);
    $("#memory").innerHTML = `<h3 class="h3">Memory in pandas</h3>
      <div class="memory__row"><span>Raw</span><div class="memory__bar memory__bar--before" data-w="${(q.memory_kb.before / mx) * 100}"></div><span class="num">${nf.format(q.memory_kb.before)} KB</span></div>
      <div class="memory__row"><span>Tidy</span><div class="memory__bar" data-w="${(q.memory_kb.after / mx) * 100}"></div><span class="num">${nf.format(q.memory_kb.after)} KB</span></div>
      <p class="hint" style="margin:0">${(q.memory_kb.before / q.memory_kb.after).toFixed(1)}× smaller, even with five code columns added. Repeated text stored as <code>category</code> is kept once and referenced by number.</p>`;
    requestAnimationFrame(() => $$("#memory [data-w]").forEach((b) => (b.style.width = b.dataset.w + "%")));
    const w = q.wide;
    $("#wideShape").textContent = `${nf.format(w.shape[0])} rows × ${w.shape[1]} columns, from a pandas pivot_table`;
    $("#wideTable").innerHTML = `<thead><tr>${w.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${
      w.preview.map((r) => `<tr>${r.map((v) => (v === null ? `<td class="na">NaN</td>` : `<td class="${typeof v === "number" ? "num" : ""}">${esc(v)}</td>`)).join("")}</tr>`).join("")}</tbody>`;
    $("#wideHint").textContent = `${nf.format(w.missing)} cells in the HALE column are NaN: WHO published healthy life expectancy for 2000 and 2012 only, so every 1990 row has a gap.`;
  } catch (e) { errorBox($("#profile"), e); }
}

// ------------------------------------------------------------------ explore
const SHORT_GHO = { WHOSIS_000001: "At birth", WHOSIS_000015: "At age 60", WHOSIS_000002: "Healthy (HALE)" };
function seg(container, items, current, onPick, { disabled = () => false } = {}) {
  container.innerHTML = items.map((it) => `<button type="button" role="radio" aria-checked="${String(it.v) === String(current)}" data-v="${esc(it.v)}" ${disabled(it.v) ? "disabled" : ""}>${esc(it.label)}</button>`).join("");
  container.onclick = (e) => { const b = e.target.closest("button"); if (b && !b.disabled) onPick(b.dataset.v); };
}
function chips(container, items, selected, onToggle) {
  container.innerHTML = items.map((it) => `<button type="button" class="chip" aria-pressed="${selected.includes(it.v)}" data-v="${esc(it.v)}">${esc(it.label)}</button>`).join("");
  container.onclick = (e) => { const b = e.target.closest("button"); if (b) onToggle(b.dataset.v); };
}
function renderFilters() {
  const ov = state.ov, ex = state.ex;
  const g = ov.indicators.find((i) => i.code === ex.gho);
  seg($("#fGho"), ov.indicators.map((i) => ({ v: i.code, label: SHORT_GHO[i.code] })), ex.gho, (v) => {
    ex.gho = v;
    const yrs = ov.indicators.find((i) => i.code === v).years;
    if (!yrs.includes(ex.year)) ex.year = yrs[yrs.length - 1];
    renderFilters(); loadExplore();
  });
  seg($("#fYear"), ov.years.map((y) => ({ v: y, label: y })), ex.year, (v) => { ex.year = +v; renderFilters(); loadExplore(); }, { disabled: (y) => !g.years.includes(+y) });
  seg($("#fSex"), ov.sexes.map((s) => ({ v: s.code, label: s.name })), ex.sex, (v) => { ex.sex = v; renderFilters(); loadExplore(); });
  const toggle = (arr, v) => (arr.includes(v) ? arr.filter((x) => x !== v) : [...arr, v]);
  chips($("#fRegion"), ov.regions.map((r) => ({ v: r.code, label: r.name })), ex.regions, (v) => { ex.regions = toggle(ex.regions, v); renderFilters(); loadExplore(); });
  chips($("#fIncome"), ov.incomes.map((r) => ({ v: r.code, label: r.name.replace("-income", "") })), ex.incomes, (v) => { ex.incomes = toggle(ex.incomes, v); renderFilters(); loadExplore(); });
}

let exCtrl;
async function loadExplore() {
  exCtrl?.abort();
  exCtrl = new AbortController();
  const ex = state.ex;
  const p = qs({ gho: ex.gho, year: ex.year, sex: ex.sex, regions: ex.regions, incomes: ex.incomes, q: ex.q });
  $("#dlCsv").href = `/api/export?fmt=csv&${p}`;
  $("#dlJson").href = `/api/export?fmt=json&${p}`;
  try {
    const d = await api("/api/explore?" + p, { signal: exCtrl.signal });
    state.exData = d;
    state.table.page = 0;
    renderExplore();
  } catch (e) { if (e.name !== "AbortError") errorBox($("#stats"), e); }
}

function renderExplore() {
  const d = state.exData, st = d.stats;
  $("#fQuery").innerHTML = `<b>pandas ›</b> ${esc(d.pandas)} · ${d.count} of ${d.total} rows · ${d.elapsed_ms} ms on the server`;
  if (!st) {
    $("#stats").innerHTML = `<div class="empty" style="grid-column:1/-1">No countries match. Clear a filter or change the search.</div>`;
  } else {
    const diff = st.mean - st.global_mean;
    $("#stats").innerHTML = [
      ["Countries", d.count, `of ${d.total}`],
      ["Mean", n1(st.mean), d.count < d.total ? `${diff >= 0 ? "+" : ""}${diff.toFixed(1)} vs all (${n1(st.global_mean)})` : `std ${st.std}`],
      ["Median", n1(st.median), "years"],
      ["Lowest", n1(st.min.value), st.min.country],
      ["Highest", n1(st.max.value), st.max.country],
    ].map(([l, v, s]) => `<div class="stat"><span>${esc(l)}</span><b>${esc(v)}</b><small title="${esc(s)}">${esc(s)}</small></div>`).join("");
  }
  renderRank();
  const hm = d.heatmap;
  C.heatmap($("#heatChart"), hm, { selected: { regions: state.ex.regions, incomes: state.ex.incomes }, onCell: (r, i) => {
    const same = state.ex.regions.length === 1 && state.ex.incomes.length === 1 && state.ex.regions[0] === r && state.ex.incomes[0] === i;
    state.ex.regions = same ? [] : [r];
    state.ex.incomes = same ? [] : [i];
    renderFilters(); loadExplore();
  } });
  $("#histLegend").innerHTML = `<span><i style="background:var(--series-1)"></i>Selected</span><span><i style="background:var(--rule-strong)"></i>All ${d.total} countries</span>`;
  C.histogram($("#histChart"), d.histogram);
  renderTable();
}

function renderRank() {
  const d = state.exData;
  if (!d) return;
  const rows = d.rows.map((r, i) => ({ ...r, rank: i + 1 }));
  const mode = state.rankMode;
  const pick = mode === "top" ? rows.slice(0, 15) : mode === "bottom" ? rows.slice(-15).reverse() : rows;
  $("#rankTitle").textContent = mode === "top" ? "Highest 15" : mode === "bottom" ? "Lowest 15" : `All ${rows.length} countries`;
  // the axis spans the unfiltered slice, so it stays put while filters change
  const edges = d.histogram ? d.histogram.edges : [0, 100];
  C.dotRank($("#rankChart"), pick, { domain: [edges[0], edges[edges.length - 1]], mean: d.stats?.global_mean });
}

function renderTable() {
  const d = state.exData, t = state.table;
  const rows = d.rows.map((r, i) => ({ ...r, rank: i + 1 }));
  const dir = t.dir === "asc" ? 1 : -1;
  rows.sort((a, b) => (a[t.key] < b[t.key] ? -dir : a[t.key] > b[t.key] ? dir : a.rank - b.rank));
  const pages = Math.max(1, Math.ceil(rows.length / t.size));
  t.page = Math.min(t.page, pages - 1);
  const view = rows.slice(t.page * t.size, (t.page + 1) * t.size);
  const cols = [["rank", "Rank", true], ["country", "Country"], ["iso3", "ISO3"], ["region", "WHO region"], ["income", "Income group"], ["value", "Years", true]];
  $("#tableCount").textContent = `${rows.length} ${rows.length === 1 ? "country" : "countries"}`;
  $("#exploreTable").innerHTML = `<thead><tr>${cols.map(([k, l, num]) => `<th class="${num ? "num" : ""}" data-k="${k}" ${t.key === k ? `aria-sort="${t.dir === "asc" ? "ascending" : "descending"}"` : ""} tabindex="0" scope="col">${l}</th>`).join("")}</tr></thead>
    <tbody>${view.length ? view.map((r) => `<tr><td class="num">${r.rank}</td><td>${esc(r.country)}</td><td class="mono">${esc(r.iso3)}</td><td>${esc(r.region)}</td><td>${esc(r.income)}</td><td class="num"><b>${n1(r.value)}</b></td></tr>`).join("") : `<tr><td colspan="6" class="na">No rows</td></tr>`}</tbody>`;
  $("#pager").innerHTML = `<span>Page ${t.page + 1} of ${pages}</span><span class="btn-row"><button class="btn btn--ghost" type="button" data-p="-1" ${t.page === 0 ? "disabled" : ""}>Previous</button><button class="btn btn--ghost" type="button" data-p="1" ${t.page >= pages - 1 ? "disabled" : ""}>Next</button></span>`;
}

function initExplore() {
  renderFilters();
  let qTimer;
  $("#fQ").addEventListener("input", (e) => { clearTimeout(qTimer); qTimer = setTimeout(() => { state.ex.q = e.target.value.trim(); loadExplore(); }, 180); });
  $("#fReset").addEventListener("click", () => { Object.assign(state.ex, { regions: [], incomes: [], q: "" }); $("#fQ").value = ""; renderFilters(); loadExplore(); });
  $$("#rankMode button").forEach((b) => b.addEventListener("click", () => {
    state.rankMode = b.dataset.mode;
    $$("#rankMode button").forEach((x) => x.setAttribute("aria-checked", String(x === b)));
    renderRank();
  }));
  const sortBy = (th) => {
    const k = th.dataset.k, t = state.table;
    t.dir = t.key === k ? (t.dir === "asc" ? "desc" : "asc") : ["value", "rank"].includes(k) ? (k === "rank" ? "asc" : "desc") : "asc";
    t.key = k; t.page = 0; renderTable();
  };
  $("#exploreTable").addEventListener("click", (e) => { const th = e.target.closest("th"); if (th) sortBy(th); });
  $("#exploreTable").addEventListener("keydown", (e) => { const th = e.target.closest("th"); if (th && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); sortBy(th); } });
  $("#pager").addEventListener("click", (e) => { const b = e.target.closest("[data-p]"); if (b) { state.table.page += +b.dataset.p; renderTable(); } });
  loadExplore();
}

// ------------------------------------------------------------------ compare
const SLOT = ["--series-1", "--series-2", "--series-3", "--series-4"];
const slotColor = (iso) => C.cssVar(SLOT[state.cmp.slots[iso]]);
async function country(iso) {
  if (!state.countryCache.has(iso)) state.countryCache.set(iso, await api(`/api/country/${iso}`));
  return state.countryCache.get(iso);
}
function renderCmpControls() {
  const ov = state.ov, cmp = state.cmp;
  const byRegion = ov.regions.map((r) => `<optgroup label="${esc(r.name)}">${ov.countries_list.filter((c) => c.region === r.code).map((c) => `<option value="${c.iso3}" ${cmp.list.includes(c.iso3) ? "disabled" : ""}>${esc(c.name)}</option>`).join("")}</optgroup>`).join("");
  const sel = $("#cmpAdd");
  sel.innerHTML = `<option value="">${cmp.list.length >= 4 ? "Remove one to add another" : "Choose…"}</option>` + byRegion;
  sel.disabled = cmp.list.length >= 4;
  $("#cmpChips").innerHTML = cmp.list.map((iso) => `<button type="button" class="chip" data-iso="${iso}" aria-label="Remove ${esc(ov.countries_list.find((c) => c.iso3 === iso)?.name || iso)}"><span class="chip__sw" style="background:${slotColor(iso)}"></span>${esc(ov.countries_list.find((c) => c.iso3 === iso)?.name || iso)}<span class="chip__x" aria-hidden="true">×</span></button>`).join("");
  seg($("#cmpSex"), ov.sexes.map((s) => ({ v: s.code, label: s.name })), cmp.sex, (v) => { cmp.sex = v; renderCmpControls(); renderCompare(); });
}
async function renderCompare() {
  const cmp = state.cmp, ov = state.ov;
  if (!cmp.list.length) {
    $("#cmpLegend").innerHTML = "";
    $("#cmpCharts").innerHTML = `<div class="empty" style="grid-column:1/-1">Add a country to start comparing.</div>`;
    $("#cmpProfiles").innerHTML = "";
    return;
  }
  let data;
  try { data = await Promise.all(cmp.list.map(country)); } catch (e) { errorBox($("#cmpCharts"), e); return; }
  $("#cmpLegend").innerHTML = data.map((c) => `<span><i class="line" style="background:${slotColor(c.iso3)}"></i>${esc(c.name)}</span>`).join("");
  $("#cmpCharts").innerHTML = ov.indicators.map((g) => `<div class="card"><h3>${esc(g.short)}</h3><p class="card__note">${g.years.length < 3 ? "WHO has no 1990 value for this one." : "Years of life"}</p><div class="chart" data-g="${g.code}"></div></div>`).join("");
  ov.indicators.forEach((g) => {
    const series = data.map((c) => ({ name: c.name, label: c.iso3, color: slotColor(c.iso3), points: c.series[g.code][cmp.sex] }));
    C.lineChart($(`#cmpCharts [data-g="${g.code}"]`), series, { years: ov.years, labelW: 64, height: 220, ariaLabel: `${g.short} for ${data.map((c) => c.name).join(", ")}` });
  });
  $("#cmpProfiles").innerHTML = data.map((c) => `<div class="profile-card">
      <div class="profile-card__head"><span class="profile-card__sw" style="background:${slotColor(c.iso3)}"></span><b>${esc(c.name)}</b><span class="fmt fmt--xml">${esc(c.iso3)}</span></div>
      <p class="rank">Ranks <b>${c.rank_2012.rank}</b> of ${c.rank_2012.of} for life expectancy at birth in 2012${c.rank_2012.tied > 1 ? ` (tied with ${c.rank_2012.tied - 1} other${c.rank_2012.tied > 2 ? "s" : ""})` : ""}.</p>
      <dl>${Object.entries(c.meta).filter(([, v]) => v && v.trim()).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v.trim())}</dd>`).join("")}</dl>
    </div>`).join("");
}
function initCompare() {
  const cmp = state.cmp;
  $("#cmpAdd").addEventListener("change", (e) => {
    const iso = e.target.value;
    if (!iso || cmp.list.includes(iso) || cmp.list.length >= 4) return;
    const used = new Set(Object.values(cmp.slots));
    cmp.slots[iso] = [0, 1, 2, 3].find((i) => !used.has(i));
    cmp.list.push(iso);
    renderCmpControls(); renderCompare();
  });
  $("#cmpChips").addEventListener("click", (e) => {
    const b = e.target.closest("[data-iso]");
    if (!b) return;
    cmp.list = cmp.list.filter((x) => x !== b.dataset.iso);
    delete cmp.slots[b.dataset.iso];
    renderCmpControls(); renderCompare();
  });
  renderCmpControls();
  renderCompare();
}

// ------------------------------------------------------------------ insights
const INCOME_RAMP_LIGHT = ["#86b6ef", "#3987e5", "#1c5cab", "#0d366b"];
const INCOME_RAMP_DARK = ["#256abf", "#3987e5", "#6da7ec", "#b7d3f6"];
let insightsData = null;
function renderInsights() {
  const d = insightsData;
  if (!d) return;
  const c1 = C.cssVar("--series-1"), c2 = C.cssVar("--series-2"), grey = C.cssVar("--muted-mark");
  $("#insGainHead").textContent = `${d.improved} of ${d.countries} countries gained years. ${d.declined} lost them, most in southern Africa.`;
  $("#insGainLegend").innerHTML = `<span><i class="dot" style="background:${grey}"></i>1990</span><span><i class="dot" style="background:${c1}"></i>2012</span><span>· number = change in years</span>`;
  const row = (r) => ({ label: r.country, a: r.y1990, b: r.y2012, delta: r.gain, extra: `2000: ${r.y2000}` });
  C.dumbbell($("#insGain"), [{ title: "Biggest gains", rows: d.gains.map(row) }, { title: "Declines", rows: d.losses.map(row) }], { a: { label: "1990", color: grey }, b: { label: "2012", color: c1 } });

  const g = d.gap;
  $("#insGapHead").textContent = `Women outlive men by ${n1(g.median)} years in the median country.`;
  $("#insGapLegend").innerHTML = `<span><i class="dot" style="background:${c1}"></i>Men</span><span><i class="dot" style="background:${c2}"></i>Women</span><span>· number = women minus men</span>`;
  const gr = (r) => ({ label: r.country, a: r.male, b: r.female, delta: r.gap });
  const groups = [{ title: "Largest gaps", rows: g.top.map(gr) }];
  if (g.men_longer.length) groups.push({ title: "Men live longer", rows: g.men_longer.map(gr) });
  C.dumbbell($("#insGap"), groups, { a: { label: "Men", color: c1 }, b: { label: "Women", color: c2 } });
  $("#insGapNote").textContent = `Mean gap ${g.mean} years. Women and men have the same value in ${g.equal} countries.`;

  const lost = d.healthy.map((h) => h.lost);
  $("#insHaleHead").textContent = `Every region spends ${n1(Math.min(...lost))} to ${n1(Math.max(...lost))} years in poor health.`;
  $("#insHaleLegend").innerHTML = `<span><i style="background:${c1}"></i>Healthy years (HALE)</span><span><i style="background:${c2}"></i>Years in poor health</span>`;
  C.stackedBars($("#insHale"), d.healthy.map((h) => ({ label: h.region, total: h.le, parts: [
    { key: "hale", label: "Healthy years (HALE)", value: h.hale, color: c1 },
    { key: "lost", label: "Years in poor health", value: +(h.le - h.hale).toFixed(1), color: c2 }] })));

  const dark = getComputedStyle(document.documentElement).colorScheme === "dark";
  const ramp = dark ? INCOME_RAMP_DARK : INCOME_RAMP_LIGHT;
  const SHORT = { WB_LI: "Low", WB_LMI: "Lower-mid", WB_UMI: "Upper-mid", WB_HI: "High" };
  const gap = d.income_gap;
  $("#insIncHead").textContent = `High-income countries lead by ${gap["2012"]} years, down from ${gap["2000"]} in 2000.`;
  $("#insIncLegend").innerHTML = d.income.map((s, i) => `<span><i class="line" style="background:${ramp[i]}"></i>${esc(s.name)}</span>`).join("");
  C.lineChart($("#insInc"), d.income.map((s, i) => ({ name: s.name, label: SHORT[s.code], color: ramp[i], points: s.points })), { years: state.ov.years, labelW: 104, height: 250, ariaLabel: "Average life expectancy at birth by income group" });
}
async function loadInsights() {
  try { insightsData = await api("/api/insights"); renderInsights(); } catch (e) { errorBox($("#insGain"), e); }
}

// ------------------------------------------------------------------ how it works
const ENDPOINTS = [
  ["GET", "/api/health", "Python, pandas and FastAPI versions, call count"],
  ["GET", "/api/overview", "Counts, code lists and file sizes"],
  ["GET", "/api/files/xml?start=12190&lines=20", "Raw lines of any file"],
  ["GET", "/api/rosetta?iso3=IND&year=2012&sex=BTSX&gho=WHOSIS_000001", "One record in all three formats, split into fields"],
  ["GET", "/api/scripts", "The five scripts with line notes"],
  ["POST", "/api/scripts/{name}/run", "Runs a script for real and captures its output"],
  ["GET", "/api/inspect/json_loads?n=2", "Parses a file in-process and reports types"],
  ["GET", "/api/verify", "Reads all three files and compares every record"],
  ["GET", "/api/quality", "Column profile, tidy steps and the wide table"],
  ["GET", "/api/explore?gho=WHOSIS_000001&year=2012&sex=FMLE&regions=AFR", "A filtered slice with stats, heatmap and histogram"],
  ["GET", "/api/export?fmt=csv&year=2012", "Downloads the current slice as CSV or JSON"],
  ["GET", "/api/country/JPN", "Every series for one country plus its XML profile"],
  ["GET", "/api/insights", "The four findings above"],
  ["GET", "/docs", "Interactive API docs generated by FastAPI"],
];
function initHow() {
  $("#endpoints").innerHTML = ENDPOINTS.map(([v, p, d]) => `<li><span class="verb ${v === "POST" ? "verb--post" : ""}">${v}</span>${v === "GET" ? `<a href="${esc(p)}" target="_blank" rel="noopener">${esc(p)}</a>` : `<span class="path">${esc(p)}</span>`}<span>${esc(d)}</span></li>`).join("");
}

// ------------------------------------------------------------------ page plumbing
function lazy(selector, fn) {
  const node = $(selector);
  const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { io.disconnect(); fn(); } }, { rootMargin: "300px 0px" });
  io.observe(node);
}
function navSpy() {
  const links = new Map($$(".nav a").map((a) => [a.getAttribute("href").slice(1), a]));
  const io = new IntersectionObserver((es) => {
    es.forEach((e) => { if (e.isIntersecting) { links.forEach((a) => a.classList.remove("is-active")); links.get(e.target.id)?.classList.add("is-active"); } });
  }, { rootMargin: "-45% 0px -50% 0px" });
  $$("main section[id]").forEach((s) => io.observe(s));
}
function reveals() {
  const io = new IntersectionObserver((es) => es.forEach((e) => {
    if (!e.isIntersecting) return;
    e.target.classList.add("is-in");
    $$("[data-w]", e.target).forEach((b) => (b.style.width = b.dataset.w + "%"));
    io.unobserve(e.target);
  }), { rootMargin: "0px 0px -8% 0px" });
  $$(".reveal").forEach((n) => io.observe(n));
}
function initTheme() {
  $("#themeBtn").addEventListener("click", () => {
    const dark = getComputedStyle(document.documentElement).colorScheme === "dark";
    const next = dark ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("wl-theme", next); } catch (e) {}
    themeChanged();
  });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", themeChanged);
}
function themeChanged() {
  C.redrawAll();
  renderInsights();
  if (state.cmp && state.ov) { renderCmpControls(); renderCompare(); }
}

async function boot() {
  initTheme();
  initHow();
  pollHealth();
  setInterval(pollHealth, 15000);
  try {
    const [ov, scripts] = await Promise.all([api("/api/overview"), api("/api/scripts")]);
    state.ov = ov;
    state.scripts = scripts;
  } catch (e) {
    $("#rsReadout").textContent = e.message;
    document.querySelector("#files .files").innerHTML = `<div class="error">${esc(e.message)}</div>`;
    return;
  }
  initHero();
  await loadRosetta({ iso3: "IND", year: 2012, sex: "BTSX", gho: "WHOSIS_000001" });
  startSweep();
  initFiles();
  initParse();
  lazy("#verify", runVerify);
  $("#verifyBtn").addEventListener("click", runVerify);
  lazy("#tidy", loadQuality);
  lazy("#explore", initExplore);
  lazy("#compare", initCompare);
  lazy("#insights", loadInsights);
  navSpy();
  $$(".section__head, .card, .profile-card, .flow__node").forEach((n) => n.classList.add("reveal"));
  reveals();
}
boot();
