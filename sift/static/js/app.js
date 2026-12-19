/* Sift app shell: routing, home, live scan, results, history */
(() => {
  const views = { home: $("#viewHome"), scan: $("#viewScan"), result: $("#viewResult"), crawl: $("#viewCrawl") };
  const STAGE_INFO = [
    ["fetch", "Fetch", "var(--L-source)"], ["render", "Render JavaScript", "var(--L-source)"], ["parse", "Parse", "var(--L-dom)"],
    ["content", "Extract content", "var(--L-content)"], ["style", "Read styles", "var(--L-style)"], ["data", "Find data & tech", "var(--L-data)"],
    ["site", "Site files & security", "var(--L-net)"], ["audit", "Audit", "var(--L-audit)"],
  ];
  let mode = "page", current = null, es = null, phase = null;

  buildStrata($("#strata"));

  /* --------------------------------------------------------- view switching */
  function show(name, fn) {
    const apply = () => {
      Object.entries(views).forEach(([k, v]) => { v.hidden = k !== name; });
      document.body.classList.toggle("in-result", name === "result");
      $("#topForm").hidden = name === "home";
      fn && fn();
    };
    if (document.startViewTransition && !document.hidden && show.ready && !matchMedia("(prefers-reduced-motion: reduce)").matches) document.startViewTransition(apply).ready.catch(() => {});
    else apply();
  }
  addEventListener("scroll", () => document.body.classList.toggle("scrolled", scrollY > 8), { passive: true });

  /* --------------------------------------------------------- home controls */
  const seg = $(".seg"), ink = $(".seg-ink");
  const placeInk = () => { const on = $("button.on", seg); ink.style.left = on.offsetLeft + "px"; ink.style.width = on.offsetWidth + "px"; };
  seg.addEventListener("click", e => {
    const b = e.target.closest("button"); if (!b) return;
    mode = b.dataset.mode;
    $$("button", seg).forEach(x => { x.classList.toggle("on", x === b); x.setAttribute("aria-checked", x === b); });
    $("#crawlOpts").hidden = mode !== "crawl";
    $(".switch:has(#optRender)").hidden = mode === "crawl";
    $("#heroGo span").textContent = mode === "crawl" ? "Crawl" : "Sift";
    placeInk();
  });
  requestAnimationFrame(placeInk); document.fonts && document.fonts.ready.then(placeInk);

  const clean = v => v.trim().replace(/^https?:\/\//i, m => m.toLowerCase());
  const full = v => { v = clean(v); return /^https?:\/\//.test(v) ? v : "https://" + v; };
  const valid = v => { try { const u = new URL(full(v)); return /\./.test(u.hostname) || u.hostname === "localhost"; } catch { return false; } };

  $("#heroUrl").addEventListener("paste", e => {
    const t = (e.clipboardData || window.clipboardData).getData("text");
    if (/^https?:\/\//i.test(t.trim())) { e.preventDefault(); $("#heroUrl").value = t.trim().replace(/^https?:\/\//i, ""); }
  });
  $("#heroForm").addEventListener("submit", e => {
    e.preventDefault();
    const v = $("#heroUrl").value, err = $("#heroErr");
    if (!valid(v)) { err.textContent = "Enter a web address like example.com"; err.hidden = false; $("#heroUrl").focus(); return; }
    err.hidden = true;
    if (mode === "crawl") return goCrawl(full(v));
    startScan(full(v), $("#optRender").checked);
  });
  $("#topForm").addEventListener("submit", e => {
    e.preventDefault(); const v = $("#topUrl").value;
    if (!valid(v)) { toast("Enter a valid web address"); return; }
    startScan(full(v), current ? current.rendered : false);
  });
  $("#tryRow").addEventListener("click", e => {
    const b = e.target.closest("[data-try]"); if (!b) return;
    $("#heroUrl").value = b.dataset.try;
    if (mode === "page") $("#optRender").checked = !!b.dataset.render;
    $("#heroForm").requestSubmit();
  });

  /* --------------------------------------------------------- scanning */
  function startScan(url, render) {
    if (es) es.close();
    phase = "scan";
    location.hash = "#/scanning";
    $("#scanUrl").textContent = url.replace(/^https?:\/\//, "");
    $("#scanMode").textContent = render ? "Sifting · with JavaScript" : "Sifting";
    $("#scanErr").hidden = true; $("#scanActions").hidden = true;
    buildStrata($("#strataLive"), true);
    $("#stages").innerHTML = STAGE_INFO.filter(s => render || s[0] !== "render").map(([k, n, c]) => `<li class="stage" data-s="${k}" style="--lc:${c}"><span class="ic"></span><span><span class="nm">${n}</span><span class="info"></span></span><span class="ms"></span></li>`).join("");
    $("#stream").textContent = "";
    show("scan");
    es = new EventSource(`/api/scan/stream?url=${encodeURIComponent(url)}&render=${render ? 1 : 0}`);
    es.addEventListener("stage", e => {
      const d = JSON.parse(e.data), li = $(`.stage[data-s="${d.stage}"]`);
      strataStage($("#strataLive"), d.stage, d.phase, d);
      if (!li) return;
      if (d.phase === "start") li.classList.add("busy");
      if (d.phase === "error") { li.classList.remove("busy"); li.classList.add("fail"); $(".info", li).textContent = d.message; }
      if (d.phase === "done") {
        li.classList.remove("busy"); li.classList.add("done");
        $(".ms", li).textContent = ms(d.ms);
        $(".info", li).textContent = stageLine(d);
        if (d.preview) streamSource(d.preview);
      }
    });
    es.addEventListener("done", e => { es.close(); const { id } = JSON.parse(e.data); setTimeout(() => { location.hash = `#/scan/${id}/overview`; }, 450); });
    es.addEventListener("fail", e => {
      es.close(); const msg = JSON.parse(e.data).message;
      $$(".stage.busy").forEach(s => { s.classList.remove("busy"); s.classList.add("fail"); });
      $("#scanErr").textContent = msg; $("#scanErr").hidden = false; $("#scanActions").hidden = false;
    });
    es.onerror = () => { if (es.readyState === 2 && $("#scanErr").hidden && !$$(".stage.done").length) { $("#scanErr").textContent = "Lost the connection to the Sift server. Is it still running?"; $("#scanErr").hidden = false; $("#scanActions").hidden = false; } };
  }
  $("#scanBack").addEventListener("click", () => { location.hash = "#/"; });

  function stageLine(d) {
    switch (d.stage) {
      case "fetch": return `${d.status} · ${d.http} · ${kb(d.bytes)}${d.redirects ? ` · ${d.redirects} redirect${d.redirects > 1 ? "s" : ""}` : ""}`;
      case "render": return `${nf(d.requests)} requests · ${d.engine || ""}`;
      case "parse": return `${nf(d.elements)} elements · depth ${d.depth} · ${d.tags} tags`;
      case "content": return `${nf(d.words)} words · ${nf(d.links)} links · ${nf(d.images)} images`;
      case "style": return `${nf(d.colors)} colours · ${nf(d.fonts)} fonts · ${nf(d.rules)} rules`;
      case "data": return `${nf(d.tech)} technologies · ${nf(d.structured)} data items`;
      case "site": return `robots ${d.robots ? "✓" : "—"} · sitemap ${nf(d.sitemap)} · grade ${d.grade}`;
      case "audit": return `score ${d.score}/100`;
    }
    return "";
  }
  function streamSource(text) {
    const pre = $("#stream"); let i = 0;
    const chunk = () => {
      if (i >= text.length || views.scan.hidden) return;
      pre.innerHTML = esc(text.slice(Math.max(0, i - 900), i + 60)).replace(/&lt;(\/?[a-zA-Z][\w-]*)/g, "&lt;<b>$1</b>");
      i += 60; requestAnimationFrame(chunk);
    };
    chunk();
  }

  /* --------------------------------------------------------- results */
  async function openScan(id, key) {
    if (!current || current.id !== id) {
      const r = await fetch(`/api/scan/${id}`);
      if (!r.ok) { location.hash = "#/"; toast("That scan is no longer stored"); return; }
      current = await r.json();
      const visible = SECTIONS.filter(s => !s.when || s.when(current));
      show("result", () => { renderSide(visible); renderHead(); renderSection(key); });
    } else renderSection(key);
  }

  function renderSide(list) {
    const R = current;
    $("#side").innerHTML = GROUPS.map(([g, label, color]) => {
      const items = list.filter(s => s.group === g); if (!items.length) return "";
      return `<div class="grp" style="--lc:${color}"><p><i></i>${label}</p>${items.map(s => { let n = null; try { n = s.count ? s.count(R) : null; } catch { } return `<a href="#/scan/${R.id}/${s.key}" data-k="${s.key}" style="--lc:${color}"><span>${esc(s.label)}</span>${n != null ? `<span class="n">${typeof n === "number" && s.key === "source" ? kb(n) : nf(n)}</span>` : ""}</a>`; }).join("")}</div>`;
    }).join("");
  }

  function renderHead() {
    const R = current, m = R.meta, fav = (m.icons.find(i => /icon/.test(i.rel)) || m.icons[0] || {}).href;
    const st = R.response.status;
    $("#topUrl").value = R.final_url.replace(/^https?:\/\//, "");
    $("#paneHead").innerHTML = `<div class="site"><div class="fav">${fav ? imgTag(fav, "", R.final_url, 'style="opacity:1"') : `<img src="/static/img/kernels-mark.png" alt="">`}</div><div style="min-width:0"><h1>${esc(m.title || host(R.final_url))}</h1><div class="u"><a href="${esc(R.final_url)}" target="_blank" rel="noopener noreferrer">${esc(R.final_url)}</a></div></div></div>
      <div class="chips"><span class="chip ${st < 300 ? "ok" : st < 400 ? "warn" : "bad"}">${st}</span><span class="chip">${esc(R.response.http_version || "")}</span><span class="chip">${kb(R.response.bytes)}</span><span class="chip">${ms(Object.values(R.timings).reduce((a, b) => a + b, 0))}</span>${R.rendered ? `<span class="chip teal">JavaScript rendered</span>` : `<button type="button" class="chip teal" id="rerender" style="cursor:pointer">Run with JavaScript</button>`}<span class="chip">${esc(R.created.replace("T", " "))}</span></div>`;
    const rr = $("#rerender"); rr && rr.addEventListener("click", () => startScan(R.final_url, true));
  }

  function renderSection(key) {
    const R = current, list = SECTIONS.filter(s => !s.when || s.when(R));
    const sec = list.find(s => s.key === key) || list[0];
    $$("#side a").forEach(a => a.classList.toggle("on", a.dataset.k === sec.key));
    const onLink = $(`#side a[data-k="${sec.key}"]`); onLink && onLink.scrollIntoView({ block: "nearest" });
    const pane = $("#pane");
    pane.innerHTML = ""; pane.style.setProperty("--lc", gColor(sec.group));
    const box = document.createElement("div"); pane.appendChild(box);
    try { sec.render(R, box); }
    catch (err) { console.error(err); box.innerHTML = secTitle(sec.label, gColor(sec.group)) + `<div class="empty">This section could not be drawn: ${esc(err.message)}</div>`; }
    $$(".st", box).forEach((x, i) => { if (!x.style.getPropertyValue("--d")) x.style.setProperty("--d", Math.min(i, 14)); });
    runCounts(box); runRings(box);
    box.insertAdjacentHTML("beforeend", `<div class="pane-foot"><a class="powered" href="#/"><img src="/static/img/kernels-mark.png" alt="" width="18" height="18"><span>Powered by <b>Kernels</b></span></a></div>`);
    if (document.activeElement && document.activeElement.closest("#side")) pane.focus({ preventScroll: true });
    scrollTo({ top: 0, behavior: "instant" in window ? "instant" : "auto" });
    document.title = `${sec.label} · ${R.meta.title || host(R.final_url)} · Sift`;
  }

  /* --------------------------------------------------------- crawl */
  function goCrawl(url) {
    phase = "crawl";
    location.hash = "#/crawling";
    show("crawl", () => Crawl.start(views.crawl, url, { limit: +$("#optLimit").value || 25, depth: +$("#optDepth").value || 3, robots: $("#optRobots").checked }, u => startScan(u, false)));
  }

  /* --------------------------------------------------------- history */
  async function loadHistory() {
    const list = await fetch("/api/history").then(r => r.json()).catch(() => []);
    const card = (h, i) => `<a class="rcard" href="#/scan/${h.id}/overview" style="animation:blockIn .5s ${i * 40}ms var(--ease) both"><span class="host">${h.icon ? imgTag(h.icon, "", h.url, 'style="opacity:1"') : ""}${esc(host(h.url))}</span><span class="t">${esc(h.title || h.url)}</span>${h.rendered ? `<span class="tag">JS</span>` : ""}<span class="pal">${(h.palette || []).map(c => `<i style="background:${c}"></i>`).join("")}</span></a>`;
    $("#recent").hidden = !list.length;
    $("#recentRow").innerHTML = list.slice(0, 8).map(card).join("");
    $("#historyList").innerHTML = list.map((h, i) => `<div class="hitem" style="--d:${i}"><a href="#/scan/${h.id}/overview">${esc(h.title || host(h.url))}</a><span class="u">${esc(h.url)} · ${esc(h.created.replace("T", " "))}${h.rendered ? " · JS" : ""}</span><button class="ghost icon x" data-del="${h.id}" aria-label="Delete scan">✕</button><span class="pal">${(h.palette || []).map(c => `<i style="background:${c}"></i>`).join("")}</span></div>`).join("") || `<div class="empty">No scans yet</div>`;
  }
  $("#historyBtn").addEventListener("click", () => { loadHistory(); $("#drawer").hidden = false; });
  $("#drawer").addEventListener("click", async e => {
    if (e.target.closest("[data-close]") || e.target.closest(".hitem a")) { $("#drawer").hidden = true; return; }
    const d = e.target.closest("[data-del]");
    if (d) { await fetch(`/api/history/${d.dataset.del}`, { method: "DELETE" }); d.closest(".hitem").remove(); toast("Scan deleted"); loadHistory(); }
  });
  addEventListener("keydown", e => {
    if (e.key === "Escape" && !$("#drawer").hidden) $("#drawer").hidden = true;
    if (e.key === "/" && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) { e.preventDefault(); (views.home.hidden ? $("#topUrl") : $("#heroUrl")).focus(); }
  });

  /* --------------------------------------------------------- router */
  function route() {
    const h = location.hash.replace(/^#\/?/, "").split("/");
    if (h[0] === "scan" && h[1]) { phase = null; return openScan(h[1], h[2] || "overview"); }
    if (h[0] === "crawl" && h[1]) { if (views.crawl.hidden || !views.crawl.innerHTML) show("crawl", () => Crawl.open(views.crawl, h[1], u => startScan(u, false))); return; }
    if (h[0] === "scanning" || h[0] === "crawling") { if (!phase) location.hash = "#/"; return; }
    if (es) es.close(); Crawl.stop();
    phase = null; current = null; document.title = "Sift · web scraper";
    show("home", () => { loadHistory(); setTimeout(() => $("#heroUrl").focus(), 50); });
  }
  addEventListener("hashchange", route);
  route();
  setTimeout(() => { show.ready = true; }, 300);
})();
