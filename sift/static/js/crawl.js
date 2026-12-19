/* Whole-site crawl: live force graph (canvas + d3-force) and page table */
const Crawl = (() => {
  const STATUS = s => s === "blocked" ? "#8592a8" : !s ? "#d4483b" : s >= 400 ? "#d4483b" : s >= 300 ? "#eda21a" : "#0b97a4";
  let sim = null, es = null;

  function view(el, title) {
    el.innerHTML = `<div class="crawl-head"><div><p class="eyebrow cstate"><span class="live-dot"></span>Crawling</p><h1>${esc(title)}</h1></div><div class="chips cstats"></div></div>
      <div class="crawl-graph"><canvas></canvas><div class="legend"><span><i style="background:#0b97a4"></i>200</span><span><i style="background:#eda21a"></i>3xx</span><span><i style="background:#d4483b"></i>error</span><span><i style="background:#8592a8"></i>robots</span><span><i style="background:#0e2344"></i>start</span></div><div class="tip"></div></div>
      <div class="card st ctable" style="margin-top:16px"></div>`;
    return { canvas: $("canvas", el), tip: $(".tip", el), stats: $(".cstats", el), table: $(".ctable", el), state: $(".cstate", el) };
  }

  function graph(ui, onOpen) {
    const canvas = ui.canvas, ctx = canvas.getContext("2d"), dpr = devicePixelRatio || 1;
    let W, H;
    const resize = () => { W = canvas.clientWidth; H = canvas.clientHeight; canvas.width = W * dpr; canvas.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); };
    resize(); addEventListener("resize", resize);
    const nodes = [], links = [], byUrl = new Map();
    let transform = d3.zoomIdentity;
    if (sim) sim.stop();
    sim = d3.forceSimulation(nodes).force("charge", d3.forceManyBody().strength(-160)).force("link", d3.forceLink(links).id(d => d.url).distance(70).strength(.08))
      .force("center", d3.forceCenter(0, 0)).force("collide", d3.forceCollide(d => r(d) + 3)).alphaDecay(.02).on("tick", draw);
    let maxIn = 1;
    const r = d => Math.max(d.depth === 0 ? 9 : 4, 4 + 11 * Math.sqrt((d.inbound || 0) / maxIn));
    function draw() {
      ctx.save(); ctx.clearRect(0, 0, W, H); ctx.translate(W / 2 + transform.x, H / 2 + transform.y); ctx.scale(transform.k, transform.k);
      ctx.strokeStyle = "rgba(14,35,68,.12)"; ctx.lineWidth = 1 / transform.k;
      ctx.beginPath(); links.forEach(l => { if (l.source.x == null) return; ctx.moveTo(l.source.x, l.source.y); ctx.lineTo(l.target.x, l.target.y); }); ctx.stroke();
      nodes.forEach(n => {
        const age = Math.min(1, (performance.now() - n.born) / 600);
        ctx.beginPath(); ctx.arc(n.x, n.y, r(n) * (0.4 + 0.6 * age), 0, 2 * Math.PI);
        ctx.fillStyle = n.depth === 0 ? "#0e2344" : STATUS(n.status); ctx.globalAlpha = .25 + .75 * age; ctx.fill();
        ctx.globalAlpha = 1; ctx.lineWidth = 2 / transform.k; ctx.strokeStyle = "#fff"; ctx.stroke();
        if (n === hover) { ctx.lineWidth = 3 / transform.k; ctx.strokeStyle = "#eda21a"; ctx.stroke(); }
      });
      if (transform.k > 1.4) { ctx.fillStyle = "#44546f"; ctx.font = `${10 / transform.k * 1.2}px Martian Mono, monospace`; nodes.forEach(n => ctx.fillText(n.path, n.x + r(n) + 3, n.y + 3)); }
      ctx.restore();
    }
    let hover = null;
    const pick = e => {
      const rect = canvas.getBoundingClientRect(), x = (e.clientX - rect.left - W / 2 - transform.x) / transform.k, y = (e.clientY - rect.top - H / 2 - transform.y) / transform.k;
      return nodes.find(n => (n.x - x) ** 2 + (n.y - y) ** 2 < (r(n) + 3) ** 2);
    };
    d3.select(canvas).call(d3.zoom().scaleExtent([.2, 6]).on("zoom", e => { transform = e.transform; draw(); }));
    canvas.addEventListener("mousemove", e => {
      const n = pick(e); hover = n || null; canvas.style.cursor = n ? "pointer" : "grab";
      if (n) { ui.tip.style.opacity = 1; ui.tip.style.left = e.offsetX + "px"; ui.tip.style.top = e.offsetY + "px"; ui.tip.innerHTML = `<b>${esc(n.title || n.path)}</b><small>${esc(n.url)}</small><small>${n.status} · ${ms(n.ms)} · ${nf(n.words || 0)} words · ${n.inbound || 0} in-links</small>`; }
      else ui.tip.style.opacity = 0;
      draw();
    });
    canvas.addEventListener("click", e => { const n = pick(e); if (n) onOpen(n.url); });
    return {
      add(p) {
        if (byUrl.has(p.url)) { Object.assign(byUrl.get(p.url), p); return; }
        const parent = p.parent && byUrl.get(p.parent);
        const n = { ...p, path: (() => { try { const u = new URL(p.url); return u.pathname + u.search || "/"; } catch { return p.url; } })(), born: performance.now(), x: parent ? parent.x + (Math.random() - .5) * 30 : 0, y: parent ? parent.y + (Math.random() - .5) * 30 : 0 };
        nodes.push(n); byUrl.set(p.url, n);
        if (parent) { links.push({ source: parent.url, target: p.url }); parent.inbound = (parent.inbound || 0); }
        sim.nodes(nodes); sim.force("link").links(links); sim.alpha(.6).restart();
      },
      edges(list) {
        list.forEach(([a, b]) => { if (a !== b && byUrl.has(a) && byUrl.has(b) && !links.some(l => (l.source.url || l.source) === a && (l.target.url || l.target) === b)) links.push({ source: a, target: b }); });
        nodes.forEach(n => n.inbound = 0); links.forEach(l => { const t = byUrl.get(l.target.url || l.target); if (t) t.inbound++; });
        maxIn = Math.max(1, ...nodes.map(n => n.inbound));
        sim.force("link").links(links); sim.alpha(.5).restart();
      },
    };
  }

  function table(el, pages, onOpen) {
    dataTable(el, { rows: pages, csvName: "crawl", searchKeys: ["url", "title", "h1"],
      filters: [{ key: "all", label: "All", test: () => true }, { key: "ok", label: "OK", test: p => p.status === 200 }, { key: "err", label: "Errors", test: p => p.status === 0 || p.status >= 400 }, { key: "noi", label: "noindex", test: p => p.noindex }, { key: "notitle", label: "No title", test: p => p.status === 200 && !p.title }],
      cols: [{ key: "depth", label: "Depth", num: true },
        { key: "status", label: "Status", render: p => `<span class="pill ${p.status === 200 ? "ok" : p.status === "blocked" ? "" : "bad"}">${esc(p.status)}</span>` },
        { key: "title", label: "Page", render: p => `<b>${esc(p.title || "—")}</b><div class="mono muted trunc" style="max-width:520px">${esc(p.url)}</div>` },
        { key: "words", label: "Words", num: true, render: p => nf(p.words) }, { key: "links_internal", label: "Links", num: true, render: p => nf(p.links_internal) },
        { key: "inbound", label: "In", num: true, render: p => nf(p.inbound) }, { key: "ms", label: "Time", num: true, render: p => ms(p.ms) },
        { key: "url", label: "", render: p => `<button class="btn small line" data-open="${esc(p.url)}">Sift</button>` }] });
    el.addEventListener("click", e => { const b = e.target.closest("[data-open]"); if (b) onOpen(b.dataset.open); });
  }

  function start(el, url, opts, onOpen) {
    const ui = view(el, host(url));
    const G = graph(ui, onOpen);
    const pages = [];
    if (es) es.close();
    const t0 = performance.now();
    es = new EventSource(`/api/crawl/stream?url=${encodeURIComponent(url)}&limit=${opts.limit}&depth=${opts.depth}&robots=${opts.robots ? 1 : 0}`);
    const stats = (done) => {
      const ok = pages.filter(p => p.status === 200).length, err = pages.filter(p => p.status === 0 || p.status >= 400).length;
      ui.stats.innerHTML = `<span class="chip teal">${pages.length} / ${opts.limit} pages</span><span class="chip ok">${ok} ok</span>${err ? `<span class="chip bad">${err} errors</span>` : ""}<span class="chip">${ms(performance.now() - t0)}</span>${done ? `<a class="chip" href="/api/crawl/${done}/export/csv">CSV</a><a class="chip" href="/api/crawl/${done}/export/json">JSON</a>` : ""}`;
    };
    ui.table.innerHTML = `<div class="empty">Waiting for the first page…</div>`;
    es.addEventListener("page", e => { const p = JSON.parse(e.data); pages.push(p); G.add(p); stats(); if (pages.length % 5 === 1) table(ui.table, pages, onOpen); });
    es.addEventListener("done", async e => {
      es.close(); const { id } = JSON.parse(e.data);
      const full = await fetch(`/api/crawl/${id}`).then(r => r.json());
      G.edges(full.edges);
      pages.splice(0, pages.length, ...full.pages);
      ui.state.innerHTML = `Crawled · ${nf(full.pages.length)} pages · ${nf(full.discovered)} discovered`;
      stats(id); table(ui.table, pages, onOpen);
      history.replaceState(null, "", `#/crawl/${id}`);
    });
    es.addEventListener("fail", e => { es.close(); ui.state.innerHTML = `<span style="color:var(--bad)">${esc(JSON.parse(e.data).message)}</span>`; });
    es.onerror = () => { if (es.readyState === 2) return; };
  }

  async function open(el, id, onOpen) {
    const r = await fetch(`/api/crawl/${id}`); if (!r.ok) { el.innerHTML = `<div class="empty">Crawl not found</div>`; return; }
    const full = await r.json();
    const ui = view(el, full.host);
    ui.state.textContent = `Crawled · ${nf(full.pages.length)} pages · ${nf(full.discovered)} discovered`;
    ui.stats.innerHTML = `<span class="chip teal">${full.pages.length} pages</span><span class="chip">${ms(full.ms)}</span><a class="chip" href="/api/crawl/${id}/export/csv">CSV</a><a class="chip" href="/api/crawl/${id}/export/json">JSON</a>`;
    const G = graph(ui, onOpen);
    const sorted = [...full.pages].sort((a, b) => a.depth - b.depth);
    sorted.forEach((p, i) => setTimeout(() => G.add(p), i * 18));
    setTimeout(() => G.edges(full.edges), sorted.length * 18 + 50);
    table(ui.table, full.pages, onOpen);
  }
  return { start, open, stop: () => { if (es) es.close(); if (sim) sim.stop(); } };
})();
