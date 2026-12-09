// Small hand-written SVG charts. No libraries, so the page works offline.
// Every chart reads its colours from CSS custom properties at draw time and
// redraws on resize and on theme change.

const NS = "http://www.w3.org/2000/svg";

export const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function el(tag, attrs = {}, parent) {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null) n.setAttribute(k, v);
  if (parent) parent.appendChild(n);
  return n;
}
function text(parent, x, y, str, cls = "lbl", attrs = {}) {
  const t = el("text", { x, y, class: cls, ...attrs }, parent);
  t.textContent = str;
  return t;
}
function svgRoot(container, w, h, label) {
  container.innerHTML = "";
  const s = el("svg", { viewBox: `0 0 ${w} ${h}`, width: w, height: h, role: "img", "aria-label": label || "" });
  container.appendChild(s);
  return s;
}
const lin = (d0, d1, r0, r1) => (v) => r0 + ((v - d0) / (d1 - d0 || 1)) * (r1 - r0);

export function niceTicks(min, max, count = 5) {
  const span = max - min || 1;
  const raw = span / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= count) || 10 * mag;
  const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step;
  const ticks = [];
  for (let v = lo; v <= hi + step / 2; v += step) ticks.push(+v.toFixed(6));
  return { lo, hi, step, ticks };
}

const fmt1 = (v) => (Number.isInteger(v) ? String(v) : v.toFixed(1));

// rounded data-end, square at the baseline
function hbarPath(x0, x1, y, h, r = 4) {
  const w = x1 - x0;
  if (w <= 0) return "";
  r = Math.min(r, w, h / 2);
  return `M${x0},${y}H${x1 - r}Q${x1},${y} ${x1},${y + r}V${y + h - r}Q${x1},${y + h} ${x1 - r},${y + h}H${x0}Z`;
}
function vbarPath(x, w, y0, y1, r = 4) {
  const h = y0 - y1;
  if (h <= 0) return "";
  r = Math.min(r, h, w / 2);
  return `M${x},${y0}V${y1 + r}Q${x},${y1} ${x + r},${y1}H${x + w - r}Q${x + w},${y1} ${x + w},${y1 + r}V${y0}Z`;
}
function truncate(s, px, charPx = 6.9) {
  const max = Math.max(4, Math.floor(px / charPx));
  return s.length > max ? s.slice(0, max - 1) + "…" : s;
}

// ------------------------------------------------------------------ tooltip
const tip = () => document.getElementById("tooltip");
export function showTip(html, evt) {
  const t = tip();
  t.innerHTML = html;
  t.hidden = false;
  moveTip(evt);
}
export function moveTip(evt) {
  const t = tip();
  if (t.hidden || !evt) return;
  let x, y;
  if (evt.clientX !== undefined && evt.type !== "focus") { x = evt.clientX; y = evt.clientY; }
  else { const r = evt.target.getBoundingClientRect(); x = r.left + r.width / 2; y = r.top; }
  const w = t.offsetWidth, h = t.offsetHeight;
  let left = x + 14, top = y - h - 12;
  if (left + w > innerWidth - 8) left = x - w - 14;
  if (top < 8) top = y + 18;
  t.style.left = Math.max(8, left) + "px";
  t.style.top = top + "px";
}
export function hideTip() { tip().hidden = true; }
function bindTip(node, html) {
  node.addEventListener("pointerenter", (e) => showTip(typeof html === "function" ? html() : html, e));
  node.addEventListener("pointermove", moveTip);
  node.addEventListener("pointerleave", hideTip);
  node.addEventListener("focus", (e) => showTip(typeof html === "function" ? html() : html, e));
  node.addEventListener("blur", hideTip);
}

// ------------------------------------------------------------------ mount
// Keeps the last draw function per container and reruns it on resize/theme.
const draws = new Map();
const ro = new ResizeObserver((entries) => {
  for (const e of entries) {
    const d = draws.get(e.target);
    if (d && Math.abs(e.contentRect.width - d.w) > 1) { d.w = e.contentRect.width; requestAnimationFrame(() => d.fn()); }
  }
});
export function mount(container, fn) {
  const first = !draws.has(container);
  draws.set(container, { fn, w: container.clientWidth });
  if (first) ro.observe(container);
  fn();
}
export function redrawAll() { for (const d of draws.values()) d.fn(); }

// ------------------------------------------------------------------ ranked dots
// rows: [{country, iso3, value, region, income, rank}]
export function dotRank(container, rows, { domain, mean, unit = "years", note } = {}) {
  mount(container, () => {
    const W = Math.max(300, container.clientWidth);
    const rowH = 24, top = 30, bottom = 8;
    const labelW = Math.min(180, Math.round(W * 0.36));
    const valW = 40;
    const H = top + rows.length * rowH + bottom;
    const s = svgRoot(container, W, H, `Dot plot of ${rows.length} countries`);
    if (!rows.length) { container.innerHTML = `<div class="empty">No countries match these filters.</div>`; return; }
    const { lo, hi, ticks } = niceTicks(domain[0], domain[1], W < 480 ? 4 : 6);
    const x = lin(lo, hi, labelW + 8, W - valW);
    const ax = el("g", { class: "ax" }, s);
    for (const t of ticks) {
      el("line", { x1: x(t), x2: x(t), y1: top - 6, y2: H - bottom, class: "gridline" }, ax);
      text(ax, x(t), top - 12, t, "lbl", { "text-anchor": "middle" });
    }
    if (mean !== undefined) {
      el("line", { x1: x(mean), x2: x(mean), y1: top - 4, y2: H - bottom, stroke: cssVar("--ink-2"), "stroke-width": 1.5 }, s);
    }
    const surface = cssVar("--surface"), c1 = cssVar("--series-1"), stem = cssVar("--rule-strong");
    rows.forEach((r, i) => {
      const y = top + i * rowH + rowH / 2;
      const g = el("g", { class: "row-hover", tabindex: 0, role: "listitem", "aria-label": `${r.country}: ${r.value} ${unit}` }, s);
      el("rect", { x: 0, y: y - rowH / 2, width: W, height: rowH, rx: 4, class: "hover-bg" }, g);
      text(g, labelW, y + 4, truncate(r.country, labelW - 34), "lbl lbl--body lbl--ink", { "text-anchor": "end" });
      text(g, 0, y + 4, r.rank ?? i + 1, "lbl");
      el("line", { x1: x(lo), x2: x(r.value), y1: y, y2: y, stroke: stem, "stroke-width": 2, "stroke-linecap": "round" }, g);
      el("circle", { cx: x(r.value), cy: y, r: 5.5, fill: c1, stroke: surface, "stroke-width": 2 }, g);
      text(g, W - valW + 8, y + 4, fmt1(r.value), "lbl lbl--ink lbl--strong");
      bindTip(g, () => `<b>${esc(r.country)}</b> <span class="t-sub">${esc(r.iso3)}</span><br>${fmt1(r.value)} ${unit}${mean !== undefined ? ` <span class="t-sub">(${r.value - mean >= 0 ? "+" : ""}${(r.value - mean).toFixed(1)} vs mean)</span>` : ""}<br><span class="t-sub">${esc(r.region)} · ${esc(r.income)}</span>`);
    });
    if (mean !== undefined) {
      const lx = x(mean);
      const t = text(s, lx + 5, top - 12, `mean ${fmt1(mean)}`, "lbl lbl--ink2");
      if (lx > W - valW - 70) { t.setAttribute("x", lx - 5); t.setAttribute("text-anchor", "end"); }
      // hide tick labels that collide with the mean label
      ax.querySelectorAll("text").forEach((n) => { const dx = +n.getAttribute("x") - lx; if (dx > -28 && dx < 96) n.remove(); });
    }
  });
}

// ------------------------------------------------------------------ heatmap
const RAMP_LIGHT = ["#cde2fb", "#b7d3f6", "#9ec5f4", "#86b6ef", "#6da7ec", "#5598e7", "#3987e5", "#2a78d6", "#256abf", "#1c5cab", "#184f95", "#104281", "#0d366b"];
const RAMP_DARK = ["#184f95", "#1c5cab", "#256abf", "#2a78d6", "#3987e5", "#5598e7", "#6da7ec", "#86b6ef", "#9ec5f4", "#b7d3f6", "#cde2fb"];
function isDark() { return cssVar("color-scheme") === "dark" || getComputedStyle(document.documentElement).colorScheme === "dark"; }
function rampColor(t) {
  const ramp = isDark() ? RAMP_DARK : RAMP_LIGHT;
  const i = Math.max(0, Math.min(ramp.length - 1, Math.round(t * (ramp.length - 1))));
  return ramp[i];
}
function inkOn(hex) {
  const n = parseInt(hex.slice(1), 16), r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
  const L = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
  return L > 0.55 ? "#0b0b0b" : "#ffffff";
}
const INCOME_SHORT = { WB_LI: "Low", WB_LMI: "Lower-mid", WB_UMI: "Upper-mid", WB_HI: "High" };
const REGION_SHORT = { "Eastern Mediterranean": "E. Mediterranean", "Western Pacific": "W. Pacific", "South-East Asia": "S-E Asia" };

export function heatmap(container, hm, { selected = { regions: [], incomes: [] }, onCell } = {}) {
  mount(container, () => {
    const W = Math.max(300, container.clientWidth);
    const narrow = W < 460;
    const labelW = narrow ? 104 : 150, headH = 26, gap = 2;
    const cols = hm.incomes.length, rows = hm.regions.length;
    const cellW = (W - labelW) / cols, cellH = narrow ? 40 : 44;
    const H = headH + rows * cellH + 34;
    const s = svgRoot(container, W, H, "Heatmap of the average by WHO region and income group");
    const cells = new Map(hm.cells.map((c) => [c.region + "|" + c.income, c]));
    const NARROW_INCOME = { WB_LI: "Low", WB_LMI: "L-mid", WB_UMI: "U-mid", WB_HI: "High" };
    hm.incomes.forEach((inc, j) => text(s, labelW + j * cellW + cellW / 2, 16, (narrow ? NARROW_INCOME : INCOME_SHORT)[inc.code] || inc.name, "lbl lbl--ink2", { "text-anchor": "middle" }));
    const span = hm.max - hm.min || 1;
    const empty = cssVar("--surface-2");
    hm.regions.forEach((reg, i) => {
      const y = headH + i * cellH;
      text(s, labelW - 10, y + cellH / 2 + 4, narrow ? (REGION_SHORT[reg.name] || reg.name) : reg.name, "lbl lbl--body lbl--ink", { "text-anchor": "end" });
      hm.incomes.forEach((inc, j) => {
        const x = labelW + j * cellW;
        const c = cells.get(reg.code + "|" + inc.code);
        const g = el("g", {}, s);
        if (!c) {
          el("rect", { x: x + gap / 2, y: y + gap / 2, width: cellW - gap, height: cellH - gap, rx: 4, fill: empty }, g);
          text(g, x + cellW / 2, y + cellH / 2 + 4, "—", "lbl", { "text-anchor": "middle" });
          return;
        }
        const fill = rampColor((c.mean - hm.min) / span);
        const ink = inkOn(fill);
        const rect = el("rect", { x: x + gap / 2, y: y + gap / 2, width: cellW - gap, height: cellH - gap, rx: 4, fill, class: "cell-rect", tabindex: 0, role: "button",
          "aria-label": `${reg.name}, ${inc.name}: average ${c.mean} from ${c.count} countries` }, g);
        text(g, x + cellW / 2, y + cellH / 2 + (narrow ? 4 : 1), fmt1(c.mean), "lbl lbl--strong", { "text-anchor": "middle", fill: ink, style: "fill:" + ink + ";font-size:12.5px", "pointer-events": "none" });
        if (!narrow) text(g, x + cellW / 2, y + cellH / 2 + 15, `n=${c.count}`, "lbl", { "text-anchor": "middle", style: "fill:" + ink + ";opacity:.8;font-size:10px", "pointer-events": "none" });
        const isSel = selected.regions.length === 1 && selected.incomes.length === 1 && selected.regions[0] === reg.code && selected.incomes[0] === inc.code;
        if (isSel) el("rect", { x: x + gap / 2 + 1.5, y: y + gap / 2 + 1.5, width: cellW - gap - 3, height: cellH - gap - 3, rx: 3, class: "cell-sel", "pointer-events": "none" }, g);
        bindTip(rect, `<b>${esc(reg.name)}</b> · ${esc(inc.name)}<br>Average ${fmt1(c.mean)} years<br><span class="t-sub">${c.count} ${c.count === 1 ? "country" : "countries"} · select to filter</span>`);
        const go = () => { hideTip(); onCell && onCell(reg.code, inc.code); };
        rect.addEventListener("click", go);
        rect.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
      });
    });
    // ramp legend
    const ly = headH + rows * cellH + 14, lw = Math.min(220, W - labelW - 80), lx = labelW;
    const steps = 24;
    for (let k = 0; k < steps; k++) el("rect", { x: lx + (k * lw) / steps, y: ly, width: lw / steps + 0.5, height: 8, fill: rampColor(k / (steps - 1)) }, s);
    text(s, lx - 6, ly + 8, fmt1(hm.min), "lbl", { "text-anchor": "end" });
    text(s, lx + lw + 6, ly + 8, fmt1(hm.max) + " years", "lbl");
  });
}

// ------------------------------------------------------------------ histogram
export function histogram(container, h, { unit = "years" } = {}) {
  mount(container, () => {
    if (!h) { container.innerHTML = `<div class="empty">No values to plot.</div>`; return; }
    const W = Math.max(280, container.clientWidth), H = 190;
    const m = { l: 30, r: 6, t: 10, b: 26 };
    const s = svgRoot(container, W, H, "Histogram of values");
    const n = h.counts.length;
    const maxC = Math.max(...h.base, 1);
    const { hi, ticks } = niceTicks(0, maxC, 4);
    const y = lin(0, hi, H - m.b, m.t);
    const bw = (W - m.l - m.r) / n;
    const ax = el("g", { class: "ax" }, s);
    ticks.forEach((t) => { el("line", { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), class: "gridline" }, ax); text(ax, m.l - 6, y(t) + 4, t, "lbl", { "text-anchor": "end" }); });
    el("line", { x1: m.l, x2: W - m.r, y1: H - m.b, y2: H - m.b, class: "baseline" }, s);
    const every = Math.ceil(n / (W < 420 ? 5 : 9));
    const grey = cssVar("--rule-strong"), c1 = cssVar("--series-1");
    h.counts.forEach((c, i) => {
      const x = m.l + i * bw + 1, w = Math.max(1, bw - 2);
      const g = el("g", {}, s);
      if (h.base[i]) el("path", { d: vbarPath(x, w, y(0), y(h.base[i]), Math.min(4, w / 2)), fill: grey }, g);
      if (c) el("path", { d: vbarPath(x, w, y(0), y(c), Math.min(4, w / 2)), fill: c1 }, g);
      const hit = el("rect", { x: x - 1, y: m.t, width: bw, height: H - m.b - m.t, class: "hit" }, g);
      const lo = h.edges[i], hi2 = h.edges[i + 1];
      bindTip(hit, `<b>${lo}–${hi2} ${unit}</b><br>${c} selected<br><span class="t-sub">${h.base[i]} of all countries</span>`);
      if (i % every === 0) text(s, m.l + i * bw, H - 8, lo, "lbl", { "text-anchor": "middle" });
    });
    text(s, W - m.r, H - 8, h.edges[n], "lbl", { "text-anchor": "end" });
  });
}

// ------------------------------------------------------------------ lines
// series: [{name, label, color, points:[{year,value}]}]
export function lineChart(container, series, { years = [1990, 2000, 2012], domain, height = 230, labelW = 70, valueSuffix = "", ariaLabel = "Line chart" } = {}) {
  mount(container, () => {
    const W = Math.max(260, container.clientWidth), H = height;
    const m = { l: 30, r: labelW, t: 12, b: 26 };
    const s = svgRoot(container, W, H, ariaLabel);
    const vals = series.flatMap((d) => d.points.map((p) => p.value));
    if (!vals.length) { container.innerHTML = `<div class="empty">No data.</div>`; return; }
    const [d0, d1] = domain || [Math.min(...vals), Math.max(...vals)];
    const { lo, hi, ticks } = niceTicks(d0 - 1, d1 + 1, 4);
    const x = lin(years[0], years[years.length - 1], m.l + 10, W - m.r - 6);
    const y = lin(lo, hi, H - m.b, m.t);
    const ax = el("g", { class: "ax" }, s);
    ticks.forEach((t) => { el("line", { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), class: "gridline" }, ax); text(ax, m.l - 6, y(t) + 4, t, "lbl", { "text-anchor": "end" }); });
    years.forEach((yr) => text(ax, x(yr), H - 8, yr, "lbl", { "text-anchor": "middle" }));
    const surface = cssVar("--surface");
    const ends = [];
    series.forEach((d) => {
      const pts = d.points.filter((p) => p.value !== null && p.value !== undefined);
      if (!pts.length) return;
      el("path", { d: pts.map((p, i) => `${i ? "L" : "M"}${x(p.year)},${y(p.value)}`).join(""), fill: "none", stroke: d.color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, s);
      pts.forEach((p) => el("circle", { cx: x(p.year), cy: y(p.value), r: 4.5, fill: d.color, stroke: surface, "stroke-width": 2 }, s));
      const last = pts[pts.length - 1];
      ends.push({ y: y(last.value), y0: y(last.value), x: x(last.year), text: `${d.label ?? d.name} ${fmt1(last.value)}${valueSuffix}`, color: d.color });
    });
    // end labels: keep 13px apart, draw a leader when a label had to move
    ends.sort((a, b) => a.y - b.y);
    for (let i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 13) ends[i].y = ends[i - 1].y + 13;
    const overflow = ends.length ? ends[ends.length - 1].y - (H - m.b) : 0;
    if (overflow > 0) ends.forEach((e) => (e.y -= overflow));
    ends.forEach((e) => {
      const lx = e.x + 10;
      if (Math.abs(e.y - e.y0) > 2) el("path", { d: `M${e.x + 5},${e.y0}L${lx - 2},${e.y}`, stroke: cssVar("--rule-strong"), "stroke-width": 1, fill: "none" }, s);
      text(s, lx, e.y + 4, e.text, "lbl lbl--ink2");
    });
    // crosshair + tooltip on the nearest year
    const cross = el("line", { y1: m.t, y2: H - m.b, stroke: cssVar("--axis"), "stroke-width": 1, visibility: "hidden" }, s);
    const hit = el("rect", { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, class: "hit", style: "cursor:crosshair" }, s);
    const html = (yr) => `<b>${yr}</b>` + series.map((d) => {
      const p = d.points.find((q) => q.year === yr);
      return `<div class="t-row"><span class="t-sw" style="background:${d.color}"></span>${esc(d.name)}: ${p ? fmt1(p.value) + valueSuffix : "no data"}</div>`;
    }).join("");
    const nearest = (evt) => {
      const r = s.getBoundingClientRect();
      const px = ((evt.clientX - r.left) / r.width) * W;
      return years.reduce((a, b) => (Math.abs(x(b) - px) < Math.abs(x(a) - px) ? b : a));
    };
    hit.addEventListener("pointermove", (e) => { const yr = nearest(e); cross.setAttribute("x1", x(yr)); cross.setAttribute("x2", x(yr)); cross.setAttribute("visibility", "visible"); showTip(html(yr), e); });
    hit.addEventListener("pointerleave", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
  });
}

// ------------------------------------------------------------------ dumbbells
// groups: [{title, rows:[{label, a, b, delta}]}], a/b: {label, color}
export function dumbbell(container, groups, { a, b, domain, deltaLabel = (d) => (d > 0 ? "+" : "") + fmt1(d) } = {}) {
  mount(container, () => {
    const W = Math.max(280, container.clientWidth);
    const rowH = 24, groupH = 26;
    const labelW = Math.min(150, Math.round(W * 0.34)), valW = 46;
    const nRows = groups.reduce((n, g) => n + g.rows.length, 0);
    const H = 24 + nRows * rowH + groups.length * groupH + 4;
    const s = svgRoot(container, W, H, "Dumbbell chart");
    const all = groups.flatMap((g) => g.rows.flatMap((r) => [r.a, r.b]));
    const { lo, hi, ticks } = niceTicks(domain ? domain[0] : Math.min(...all), domain ? domain[1] : Math.max(...all), W < 420 ? 4 : 5);
    const x = lin(lo, hi, labelW + 10, W - valW - 6);
    const ax = el("g", { class: "ax" }, s);
    ticks.forEach((t) => { el("line", { x1: x(t), x2: x(t), y1: 18, y2: H - 2, class: "gridline" }, ax); text(ax, x(t), 12, t, "lbl", { "text-anchor": "middle" }); });
    const surface = cssVar("--surface"), stem = cssVar("--rule-strong");
    let y = 24;
    groups.forEach((g) => {
      text(s, 0, y + 17, g.title, "lbl lbl--strong lbl--ink2");
      y += groupH;
      g.rows.forEach((r) => {
        const cy = y + rowH / 2;
        const row = el("g", { class: "row-hover", tabindex: 0 }, s);
        el("rect", { x: 0, y, width: W, height: rowH, rx: 4, class: "hover-bg" }, row);
        text(row, labelW, cy + 4, truncate(r.label, labelW - 6), "lbl lbl--body lbl--ink", { "text-anchor": "end" });
        el("line", { x1: x(r.a), x2: x(r.b), y1: cy, y2: cy, stroke: stem, "stroke-width": 2 }, row);
        el("circle", { cx: x(r.a), cy, r: 5, fill: a.color, stroke: surface, "stroke-width": 2 }, row);
        el("circle", { cx: x(r.b), cy, r: 5, fill: b.color, stroke: surface, "stroke-width": 2 }, row);
        text(row, W - valW + 6, cy + 4, deltaLabel(r.delta), "lbl lbl--ink lbl--strong");
        bindTip(row, `<b>${esc(r.label)}</b><div class="t-row"><span class="t-sw" style="background:${a.color}"></span>${esc(a.label)}: ${fmt1(r.a)}</div><div class="t-row"><span class="t-sw" style="background:${b.color}"></span>${esc(b.label)}: ${fmt1(r.b)}</div>${r.extra ? `<span class="t-sub">${esc(r.extra)}</span>` : ""}`);
        y += rowH;
      });
    });
  });
}

// ------------------------------------------------------------------ stacked bars
// rows: [{label, parts:[{key,label,value,color}], total}]
export function stackedBars(container, rows, { domain } = {}) {
  mount(container, () => {
    const W = Math.max(280, container.clientWidth);
    const rowH = 36, barH = 22, top = 6, axisH = 24;
    const labelW = Math.min(150, Math.round(W * 0.32)), valW = 40;
    const H = top + rows.length * rowH + axisH;
    const s = svgRoot(container, W, H, "Stacked bar chart");
    const { hi, ticks } = niceTicks(0, domain ? domain[1] : Math.max(...rows.map((r) => r.total)), 4);
    const x = lin(0, hi, labelW + 8, W - valW);
    const ax = el("g", { class: "ax" }, s);
    ticks.forEach((t) => { el("line", { x1: x(t), x2: x(t), y1: top, y2: H - axisH + 4, class: "gridline" }, ax); text(ax, x(t), H - 6, t, "lbl", { "text-anchor": "middle" }); });
    const surface = cssVar("--surface");
    rows.forEach((r, i) => {
      const y = top + i * rowH + (rowH - barH) / 2;
      text(s, labelW, y + barH / 2 + 4, truncate(REGION_SHORT[r.label] && W < 460 ? REGION_SHORT[r.label] : r.label, labelW - 4), "lbl lbl--body lbl--ink", { "text-anchor": "end" });
      let acc = 0;
      r.parts.forEach((p, k) => {
        const x0 = x(acc) + (k ? 1 : 0), x1 = x(acc + p.value) - (k < r.parts.length - 1 ? 1 : 0);
        acc += p.value;
        const last = k === r.parts.length - 1;
        const d = last ? hbarPath(x0, x1, y, barH) : `M${x0},${y}H${x1}V${y + barH}H${x0}Z`;
        const seg = el("path", { d, fill: p.color, tabindex: 0 }, s);
        const label = fmt1(p.value);
        if (x1 - x0 > label.length * 7 + 12) text(s, x0 + 7, y + barH / 2 + 4, label, "lbl lbl--strong", { style: `fill:${inkOn(p.color)}`, "pointer-events": "none" });
        bindTip(seg, `<b>${esc(r.label)}</b><div class="t-row"><span class="t-sw" style="background:${p.color}"></span>${esc(p.label)}: ${fmt1(p.value)} years</div><span class="t-sub">Total life expectancy ${fmt1(r.total)}</span>`);
      });
      text(s, x(r.total) + 6, y + barH / 2 + 4, fmt1(r.total), "lbl lbl--ink lbl--strong");
      void surface;
    });
  });
}
