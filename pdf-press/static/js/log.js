/* PDF Press — Press log */
const L = { meta: null, entries: [], sig: "", open: new Set(), shown: 120, seen: new Set() };
const toolName = (id) => (L.meta.tools.find((t) => t.id === id) || {}).name || id;

async function boot() {
  try { L.meta = await api("/api/meta"); } catch { renderChrome("log", null); toast("Can't reach the PDF Press server.", true); return; }
  renderChrome("log", L.meta.status);
  initPalette(L.meta.tools, L.meta.plates, (id) => { location.href = `/?tool=${id}`; });
  $("#selftestBtn").innerHTML = `${icon("play")}<span>Run self-test</span>`;
  $("#clearLog").innerHTML = `${icon("trash")}<span>Clear</span>`;
  $("#flib").innerHTML += L.meta.libraries.map((l) => `<option value="${l.key}">${esc(l.name)}</option>`).join("");
  $("#fq").addEventListener("input", renderEntries);
  $("#flib").addEventListener("change", renderEntries);
  $$('input[name="fstatus"]').forEach((r) => r.addEventListener("change", renderEntries));
  $("#entries").addEventListener("click", (e) => {
    const b = e.target.closest("[data-entry]");
    if (b) { const id = b.dataset.entry; L.open.has(id) ? L.open.delete(id) : L.open.add(id); renderEntries(); }
    if (e.target.closest("[data-more]")) { L.shown += 200; renderEntries(); }
  });
  $("#clearLog").addEventListener("click", async () => {
    if (!confirm("Clear the whole log? Files on the shelf stay.")) return;
    await api("/api/log", { method: "DELETE" });
    L.sig = "";
    await refresh(true);
    toast("Log cleared");
  });
  $("#selftestBtn").addEventListener("click", startSelftest);
  buildStatic();
  await refresh(true);
  reveal();
  const st = await api("/api/selftest");
  if (st.running) pollSelftest();
  setInterval(() => { if (!document.hidden) refresh(); }, 4000);
}

/* ------------------------------------------------------------------ static structure, built once */
function buildStatic() {
  const m = L.meta;
  const TK = [["jobs", "Jobs", "var(--ink)"], ["ok", "Passed", "var(--ok)"], ["fail", "Failed", "var(--bad)"],
    ["libs", "Libraries", "var(--cyan)", m.libraries.length], ["tasks", "Tasks", "var(--magenta)", 20], ["files", "Files made", "var(--yellow)"]];
  $("#ticket").innerHTML = TK.map(([k, l, c, of]) => `<div class="tk" style="--c:${c}"><span>${l}</span><b><span data-k="${k}">0</span>${of ? `<small>/${of}</small>` : ""}</b></div>`).join("");

  $("#taskList").innerHTML = m.requirements.map((r, i) => `<li class="task" style="--i:${i}" data-n="${r.n}" title="${esc(r.text)}">
      <span class="num">${r.n}</span><span class="st-dot"></span>
      <b class="nm">${esc(TASK_SHORT[r.n] || r.text)}</b>
      <span class="t-foot">${libDots(r.libs)}</span>
      <span class="tools">${r.tools.map((t) => `<a href="/?tool=${t}">${esc(toolName(t))}</a>`).join("")}</span></li>`).join("");

  const bonus = m.tools.filter((t) => !t.reqs.length);
  const head = `<thead><tr><th></th>${m.requirements.map((r) => `<th title="${esc(r.text)}">${r.n}</th>`).join("")}<th title="Extra tools">+</th></tr></thead>`;
  const body = m.libraries.map((l) => {
    const cell = (has, pair, tip) => has ? `<td title="${esc(tip)}"><i class="dot" data-pair="${pair}" style="--c:${LIB_COLORS[l.key]}"></i></td>` : "<td></td>";
    const cells = m.requirements.map((r) => cell(r.libs.includes(l.key), `${l.key}:${r.n}`,
      `${l.name} → ${TASK_SHORT[r.n]}: ${m.tools.filter((t) => t.reqs.includes(r.n) && t.libs.includes(l.key)).map((t) => t.name).join(", ")}`)).join("");
    const b = bonus.filter((t) => t.libs.includes(l.key));
    return `<tr><th>${esc(l.name)}${l.required ? "" : "<small>extra</small>"}</th>${cells}${cell(b.length, `${l.key}:bonus`, `${l.name} → ${b.map((t) => t.name).join(", ")}`)}</tr>`;
  }).join("");
  $("#matrix").innerHTML = head + `<tbody>${body}</tbody>`;

  $("#libCards").innerHTML = m.libraries.map((l, i) => `<article class="lib-card" style="--c:${LIB_COLORS[l.key]};--i:${i}" data-lib="${l.key}" title="${esc(l.role)}">
      <header><h3>${esc(l.name)}</h3><span class="ver">${l.version ? `v${esc(l.version)}` : "missing"}</span><span class="tag${l.required ? "" : " extra"}">${l.required ? "required" : "extra"}</span></header>
      <p class="role">${esc(LIB_SHORT[l.key] || "")}</p>
      <div class="usage"><div><i style="width:0%"></i></div><span><span data-k="n">0</span> jobs</span></div>
      <details><summary>Calls</summary><ul class="calls"></ul></details>
      <span class="unused">Not used yet</span>
    </article>`).join("");
}

/* ------------------------------------------------------------------ data refresh */
async function refresh(force = false) {
  const { entries } = await api("/api/log");
  const sig = `${entries.length}:${entries.length ? entries[entries.length - 1].id : ""}`;
  if (!force && sig === L.sig) return;
  L.sig = sig;
  L.entries = entries;
  updateTicket();
  updateTasks();
  updateMatrix();
  updateLibCards();
  renderEntries();
}

function updateTicket() {
  const e = L.entries;
  const ok = e.filter((x) => x.ok);
  const vals = {
    jobs: e.length, ok: ok.length, fail: e.length - ok.length,
    libs: new Set(ok.flatMap((x) => x.libs || [])).size, tasks: new Set(ok.flatMap((x) => x.reqs || [])).size,
    files: ok.reduce((a, x) => a + (x.outputs || []).length, 0),
  };
  for (const [k, v] of Object.entries(vals)) setCount($(`#ticket [data-k="${k}"]`), v);
}

function updateTasks() {
  let ran = 0;
  for (const li of $$("#taskList .task")) {
    const n = +li.dataset.n;
    const r = L.meta.requirements.find((x) => x.n === n);
    const runs = L.entries.filter((x) => (x.reqs || []).includes(n));
    const ok = runs.some((x) => x.ok);
    const last = runs[runs.length - 1];
    if (ok) ran++;
    li.classList.toggle("ran", ok);
    li.classList.toggle("bad", !!last && !last.ok);
    li.title = `${r.text}\n${runs.length ? `Ran ${runs.length}×` : "Not run yet"}`;
  }
  const pill = $("#tasksPill");
  pill.textContent = `${ran}/20 run`;
  pill.classList.toggle("ok", ran === 20);
}

function updateMatrix() {
  const ran = new Set();
  for (const e of L.entries) {
    if (!e.ok) continue;
    for (const lib of e.libs || []) {
      for (const n of e.reqs || []) ran.add(`${lib}:${n}`);
      if (!(e.reqs || []).length) ran.add(`${lib}:bonus`);
    }
  }
  $$("#matrix .dot").forEach((d) => d.classList.toggle("ran", ran.has(d.dataset.pair)));
}

function updateLibCards() {
  const runs = {}, calls = {};
  for (const e of L.entries) {
    for (const lib of new Set(e.libs || [])) runs[lib] = (runs[lib] || 0) + 1;
    for (const s of e.steps || []) {
      calls[s.lib] = calls[s.lib] || {};
      const key = s.call.replace(/'[^']*\.(pdf|png|jpg)'/gi, "'…'");
      calls[s.lib][key] = (calls[s.lib][key] || 0) + 1;
    }
  }
  const max = Math.max(1, ...Object.values(runs));
  let used = 0;
  for (const card of $$("#libCards .lib-card")) {
    const k = card.dataset.lib;
    const n = runs[k] || 0;
    if (n) used++;
    $(".usage i", card).style.width = `${(n / max) * 100}%`;
    setCount($('[data-k="n"]', card), n);
    const list = Object.entries(calls[k] || {}).sort((a, b) => b[1] - a[1]);
    $("details", card).hidden = !list.length;
    $(".unused", card).hidden = !!list.length;
    $("summary", card).textContent = `${list.length} call${list.length === 1 ? "" : "s"}`;
    $(".calls", card).innerHTML = list.slice(0, 40).map(([c, x]) => `<li><span>${esc(c)}</span><b>×${x}</b></li>`).join("");
  }
  $("#libsPill").textContent = `${used}/${L.meta.libraries.length} used`;
  $("#libsPill").classList.toggle("ok", used === L.meta.libraries.length);
}

/* ------------------------------------------------------------------ job list */
function renderEntries() {
  const q = $("#fq").value.trim().toLowerCase();
  const lib = $("#flib").value;
  const st = ($('input[name="fstatus"]:checked') || {}).value || "";
  const list = [...L.entries].reverse().filter((e) =>
    (!q || [e.name, e.file, e.summary, e.tool].join(" ").toLowerCase().includes(q)) &&
    (!lib || (e.libs || []).includes(lib)) && (!st || (st === "ok" ? e.ok : !e.ok)));
  $("#jobsPill").textContent = list.length !== L.entries.length ? `${list.length} of ${L.entries.length}` : `${list.length}`;
  if (!L.entries.length) {
    $("#entries").innerHTML = `<li class="empty-log">${icon("tray")}<b>No jobs yet</b><span>Run a tool or the self-test</span></li>`;
    return;
  }
  $("#entries").innerHTML = list.slice(0, L.shown).map((e) => {
    const open = L.open.has(e.id);
    const fresh = !L.seen.has(e.id);
    const detail = open ? `<div class="detail">
      <p class="summary-line">${esc(e.ok ? e.summary : e.error)}</p>
      <h5>Steps</h5><ol class="trace">${(e.steps || []).map((s, i) => `<li style="--c:${LIB_COLORS[s.lib] || "#64748b"};--i:${i}"><div>${libChip(s.lib)}<code>${esc(s.call)}</code>${s.detail ? `<span class="det">${esc(s.detail)}</span>` : ""}<span class="why">${esc(s.why)}</span></div><span class="t">${s.ms ? fmtMs(s.ms) : ""}</span></li>`).join("")}</ol>
      ${Object.keys(e.params || {}).length ? `<h5>Options</h5><pre class="params">${esc(JSON.stringify(e.params, null, 1))}</pre>` : ""}
      ${(e.outputs || []).length ? `<h5>Files</h5><div class="outputs">${e.outputs.map((o, i) => `<a class="out-btn" style="--i:${i}" href="${o.url}?dl=1"><span class="ext">${esc(o.url.split(".").pop())}</span>${esc(o.label)} <small>${fmtBytes(o.bytes)}</small>${icon("download")}</a>`).join("")}</div>` : ""}
      <p style="margin:14px 0 0"><a class="mini-btn" href="/?tool=${e.tool}">Open ${esc(e.name)} ${icon("arrow")}</a></p></div>` : "";
    return `<li class="entry${e.ok ? "" : " fail"}${fresh ? " new" : ""}${open ? " open" : ""}"><button type="button" data-entry="${e.id}" aria-expanded="${open}">
      <span class="st" aria-label="${e.ok ? "passed" : "failed"}"></span>
      <span class="nm"><b>${esc(e.name)}</b><small>${esc(e.file || "—")}</small></span>
      <span class="sm">${esc(e.ok ? e.summary || "" : e.error || "")}</span>
      ${libDots(e.libs)}
      <span class="ms">${fmtMs(e.ms)}</span>
      <time datetime="${e.ts}" title="${esc(fmtDay(e.ts))}">${fmtTime(e.ts)}</time>
      <span class="chev" aria-hidden="true"></span></button>${detail}</li>`;
  }).join("") + (list.length > L.shown ? `<li><button class="btn" type="button" data-more>Show more</button></li>` : "");
  L.entries.forEach((e) => L.seen.add(e.id));
}

/* ------------------------------------------------------------------ self-test */
async function startSelftest() {
  try {
    await postJSON("/api/selftest");
    toast("Self-test started");
    pollSelftest();
  } catch (e) { toast(e.message, true); }
}

async function pollSelftest() {
  const box = $("#selftest");
  const btn = $("#selftestBtn");
  box.hidden = false;
  btn.disabled = true;
  $("span", btn).textContent = "Running…";
  const st = await api("/api/selftest");
  $(".bar i", box).style.width = `${(st.done / st.total) * 100}%`;
  const fails = st.results.filter((r) => !r.ok).length;
  $(":scope > span", box).textContent = st.running
    ? `${st.done}/${st.total} · ${toolName(st.current || "")}${fails ? ` · ${fails} failed` : ""}`
    : `${st.results.length - fails}/${st.results.length} passed`;
  refresh();
  if (st.running) { setTimeout(pollSelftest, 1500); return; }
  btn.disabled = false;
  $("span", btn).textContent = "Run again";
  toast(fails ? `Self-test: ${fails} failed` : `Self-test: all ${st.results.length} passed`, !!fails);
  refresh(true);
}

boot();
