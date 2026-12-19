/* DOM tree: collapsible outline, zoomable graph (d3), node inspector, DOM statistics */
(function () {
  function label(n) {
    if (n.x != null) return `<span class="tx">“${esc(n.x)}”</span>`;
    if (n.m != null) return `<span class="cm">&lt;!-- ${esc(n.m)} --&gt;</span>`;
    if (n.more != null) return `<span class="muted">… ${nf(n.more)} more elements</span>`;
    const a = n.a || {};
    const id = a.id ? ` <span class="at">id</span>=<span class="av">"${esc(a.id)}"</span>` : "";
    const cls = a.class ? ` <span class="at">class</span>=<span class="av">"${esc(a.class.length > 50 ? a.class.slice(0, 50) + "…" : a.class)}"</span>` : "";
    const other = ["href", "src", "name", "type", "rel", "role"].filter(k => a[k]).slice(0, 2).map(k => ` <span class="at">${k}</span>=<span class="av">"${esc(String(a[k]).slice(0, 40))}"</span>`).join("");
    return `<span class="tg">&lt;${esc(n.t)}</span>${id}${cls}${other}<span class="tg">&gt;</span>${n.d ? ` <span class="dc">${nf(n.d)}</span>` : ""}`;
  }

  function cssPath(path) {
    const parts = [];
    for (let i = path.length - 1; i >= 0; i--) {
      const { node, parent } = path[i];
      if (!node.t) continue;
      if (node.a && node.a.id) { parts.unshift(`${node.t}#${CSS.escape(node.a.id)}`); break; }
      if (parent && parent.c) {
        const same = parent.c.filter(c => c.t === node.t);
        parts.unshift(same.length > 1 ? `${node.t}:nth-of-type(${same.indexOf(node) + 1})` : node.t);
      } else parts.unshift(node.t);
    }
    return parts.join(" > ");
  }
  function xPath(path) {
    return "/" + path.filter(p => p.node.t).map(({ node, parent }) => {
      if (!parent || !parent.c) return node.t;
      const same = parent.c.filter(c => c.t === node.t);
      return same.length > 1 ? `${node.t}[${same.indexOf(node) + 1}]` : node.t;
    }).join("/");
  }

  section("tree", "dom", "DOM tree", R => R.counts.elements, (R, el) => {
    const D = R.dom, root = D.tree;
    el.innerHTML = secTitle("DOM tree", gColor("dom"), ["BeautifulSoup", "lxml", "d3-hierarchy"]) + `
    <div class="stats">${stat("Elements", D.stats.elements, "var(--L-dom)")}${stat("Text nodes", D.stats.text_nodes, "var(--L-dom)")}${stat("Max depth", D.stats.max_depth, "var(--L-dom)")}${stat("Avg depth", D.stats.avg_depth, "var(--L-dom)")}${stat("Tag types", D.stats.unique_tags, "var(--L-dom)")}${stat("Attributes", D.stats.attributes, "var(--L-dom)")}${stat("Classes", D.stats.unique_classes, "var(--L-dom)")}${stat("Comments", D.stats.comments, "var(--L-dom)")}</div>
    <div style="margin-top:18px">${tabs([["outline", "Outline"], ["graph", "Graph"], ["stats", "Statistics"], ["comments", "Comments", D.comments.length]], "outline")}</div>
    <div class="tabbody"></div>`;
    const body = $(".tabbody", el);
    const show = t => {
      if (t === "outline") outline(body, R, root);
      else if (t === "graph") graph(body, root);
      else if (t === "stats") statsView(body, D);
      else body.innerHTML = `<div class="card st">${D.comments.length ? D.comments.map(c => `<pre class="pre" style="margin-bottom:8px;max-height:160px">&lt;!-- ${esc(c)} --&gt;</pre>`).join("") : `<div class="empty">No HTML comments</div>`}</div>`;
    };
    wireTabs(el, show); show("outline");
  });

  // move the tree to the front of its group
  const ti = SECTIONS.findIndex(s => s.key === "tree"), pi = SECTIONS.findIndex(s => s.key === "parsers");
  if (ti > pi && pi >= 0) SECTIONS.splice(pi, 0, SECTIONS.splice(ti, 1)[0]);

  function outline(body, R, root) {
    body.innerHTML = `<div class="tree-wrap"><div><div class="tools"><label class="search"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg><input type="search" placeholder="Find tag, id, class or text" aria-label="Find in tree"></label><button class="ghost" data-act="expand">Expand 3 levels</button><button class="ghost" data-act="collapse">Collapse</button><span class="mono muted fi" style="font-size:11px"></span></div><div class="tree" role="tree"></div></div><div class="card inspector"><h3>Node</h3><div class="ins"><div class="empty">Select a node</div></div></div></div>`;
    const treeEl = $(".tree", body), ins = $(".ins", body);
    const index = new Map(); let uid = 0;
    const kids = n => (n.c || []);
    function li(n, path) {
      const id = ++uid; index.set(id, { n, path });
      const has = kids(n).length > 0;
      return `<li data-id="${id}" role="treeitem" ${has ? 'aria-expanded="false"' : ""}><div class="row"><span class="tw">${has ? "▶" : ""}</span><span class="lb">${label(n)}</span></div>${has ? "<ul></ul>" : ""}</li>`;
    }
    function open(liEl, yes = true) {
      const rec = index.get(+liEl.dataset.id); if (!rec) return;
      const ul = liEl.querySelector(":scope > ul"); if (!ul) return;
      if (yes && !ul.dataset.built) {
        const parentPath = rec.path;
        ul.innerHTML = kids(rec.n).map(c => li(c, [...parentPath, { node: c, parent: rec.n }])).join("");
        ul.dataset.built = 1;
      }
      liEl.classList.toggle("open", yes); liEl.setAttribute("aria-expanded", yes);
    }
    treeEl.innerHTML = `<ul>${li(root, [{ node: root, parent: null }])}</ul>`;
    const expandTo = (lvl) => { const walk = (liEl, d) => { if (d >= lvl) return; open(liEl, true); $$(":scope > ul > li", liEl).forEach(c => walk(c, d + 1)); }; walk($("li", treeEl), 0); };
    expandTo(2);
    treeEl.addEventListener("click", e => {
      const row = e.target.closest(".row"); if (!row) return;
      const liEl = row.parentElement;
      if (e.target.closest(".tw") || !liEl.classList.contains("open")) open(liEl, !liEl.classList.contains("open"));
      $$(".row.sel", treeEl).forEach(r => r.classList.remove("sel")); row.classList.add("sel");
      inspect(index.get(+liEl.dataset.id));
    });
    function inspect({ n, path }) {
      if (!n.t) { ins.innerHTML = `<div class="prose" style="font-size:14px">${esc(n.x || n.m || "")}</div>`; return; }
      const cp = cssPath(path), xp = xPath(path);
      const a = n.a || {};
      ins.innerHTML = `<div style="font:600 22px var(--f-display);color:var(--L-dom);margin-bottom:12px">&lt;${esc(n.t)}&gt;</div>
        <dl class="kv"><dt>Children</dt><dd>${kids(n).filter(c => c.t).length} elements · ${kids(n).filter(c => c.x != null).length} text</dd><dt>Descendants</dt><dd>${nf(n.d || 0)}</dd><dt>Depth</dt><dd>${path.length - 1}</dd>
        <dt>CSS</dt><dd><span class="mono copyable" data-copy="${esc(cp)}">${esc(cp)}</span></dd><dt>XPath</dt><dd><span class="mono copyable" data-copy="${esc(xp)}">${esc(xp)}</span></dd></dl>
        ${Object.keys(a).length ? `<h3 class="h3" style="margin-top:16px">Attributes</h3><dl class="kv">${Object.entries(a).map(([k, v]) => `<dt style="text-transform:none">${esc(k)}</dt><dd class="mono" style="font-size:11.5px">${esc(v)}</dd>`).join("")}</dl>` : ""}
        ${kids(n).some(c => c.x) ? `<h3 class="h3" style="margin-top:16px">Text</h3><div style="font-size:13.5px">${kids(n).filter(c => c.x).map(c => esc(c.x)).join(" ")}</div>` : ""}
        <div class="chips" style="margin-top:16px"><button class="btn small" data-q="${esc(cp)}">Query this</button><button class="btn small line" data-copy="${esc(cp)}">Copy selector</button></div>`;
      const q = $("[data-q]", ins);
      q.addEventListener("click", () => { sessionStorage.setItem("sift-q", q.dataset.q); location.hash = `#/scan/${R.id}/query`; });
    }
    $("[data-act=expand]", body).addEventListener("click", () => expandTo(4));
    $("[data-act=collapse]", body).addEventListener("click", () => { $$("li.open", treeEl).forEach(l => l.classList.remove("open")); open($("li", treeEl), true); });
    let t;
    $("input", body).addEventListener("input", e => {
      clearTimeout(t); t = setTimeout(() => find(e.target.value.trim().toLowerCase()), 250);
    });
    function find(q) {
      const info = $(".fi", body);
      if (!q) { info.textContent = ""; return; }
      // search the data, then open the path to the first hits
      const hits = [];
      const walk = (n, path) => {
        if (hits.length >= 60) return;
        const a = n.a || {};
        const hay = (n.t || "") + " " + (a.id || "") + " " + (a.class || "") + " " + (n.x || "");
        if (hay.toLowerCase().includes(q)) hits.push(path);
        kids(n).forEach(c => walk(c, [...path, c]));
      };
      walk(root, [root]);
      info.textContent = hits.length ? `${hits.length >= 60 ? "60+" : hits.length} matches` : "No match";
      $$("mark", treeEl).forEach(m => m.replaceWith(...m.childNodes));
      hits.slice(0, 25).forEach((path, hi) => {
        let liEl = $("li", treeEl);
        for (let i = 1; i < path.length; i++) {
          open(liEl, true);
          const childIdx = kids(path[i - 1]).indexOf(path[i]);
          liEl = $$(":scope > ul > li", liEl)[childIdx];
          if (!liEl) return;
        }
        const row = $(".row", liEl); row.classList.add("sel");
        if (hi === 0) { $$(".row.sel", treeEl).forEach(r => r !== row && r.classList.remove("sel")); row.scrollIntoView({ block: "center", behavior: "smooth" }); }
      });
    }
  }

  function graph(body, root) {
    body.innerHTML = `<div class="graph st"><div class="gtools"><button class="ghost" data-g="tidy" style="background:#fff;border-color:var(--line)">Tidy</button><button class="ghost" data-g="radial" style="background:#fff;border-color:var(--line)">Radial</button><button class="ghost" data-g="fit" style="background:#fff;border-color:var(--line)">Fit</button></div><svg></svg><div class="hint">Scroll to zoom · drag to pan · click a node to open or close it</div></div>`;
    const svgEl = $("svg", body), W = svgEl.clientWidth || 900, H = svgEl.clientHeight || 600;
    const svg = d3.select(svgEl), g = svg.append("g");
    const zoom = d3.zoom().scaleExtent([0.05, 4]).on("zoom", e => g.attr("transform", e.transform));
    svg.call(zoom);
    const tagColor = t => ({ html: "#0e2344", head: "#5b6b86", body: "#0e2344", div: "#6b54d6", span: "#9a8ae6", a: "#0b97a4", img: "#2f6fdb", p: "#0e2344", ul: "#e39b12", ol: "#e39b12", li: "#f0b84a", script: "#df5d48", style: "#df5d48", link: "#df5d48", meta: "#df5d48", svg: "#2f6fdb", path: "#8fb0ec", section: "#6b54d6", header: "#1a9a64", footer: "#1a9a64", nav: "#1a9a64", main: "#1a9a64", button: "#0b97a4", input: "#0b97a4", form: "#0b97a4" }[t] || "#a3adbf");
    const CAP = 40;
    const kidsOf = n => { const k = (n.c || []).filter(c => c.t || c.more != null); if (k.length <= CAP) return k.map(c => c.more != null ? { t: "…", d: c.more } : c); const rest = k.slice(CAP).reduce((a, c) => a + 1 + (c.d || c.more || 0), 0); return k.slice(0, CAP).map(c => c.more != null ? { t: "…", d: c.more } : c).concat([{ t: "…", d: rest }]); };
    const data = d3.hierarchy(root, kidsOf);
    data.descendants().forEach(d => { if (d.depth >= 2 && d.children) { d._children = d.children; d.children = null; } });
    let mode = "tidy";
    function update(src) {
      const nodes = data.descendants();
      if (mode === "tidy") d3.tree().nodeSize([16, 150])(data);
      else d3.tree().size([2 * Math.PI, Math.max(260, Math.sqrt(nodes.length) * 34)]).separation((a, b) => (a.parent === b.parent ? 1 : 2) / Math.max(1, a.depth))(data);
      const pos = d => mode === "tidy" ? [d.y, d.x] : [d.y * Math.cos(d.x - Math.PI / 2), d.y * Math.sin(d.x - Math.PI / 2)];
      const t = svg.transition().duration(450).ease(d3.easeCubicOut);
      const link = g.selectAll("path.lnk").data(data.links(), d => d.target.data.__id || (d.target.data.__id = Math.random()));
      const linkGen = mode === "tidy" ? d3.linkHorizontal().x(d => d.y).y(d => d.x) : d3.linkRadial().angle(d => d.x).radius(d => d.y);
      link.enter().append("path").attr("class", "lnk").attr("d", () => { const o = { x: src.x0 ?? 0, y: src.y0 ?? 0 }; return linkGen({ source: o, target: o }); })
        .merge(link).transition(t).attr("d", linkGen);
      link.exit().remove();
      const node = g.selectAll("g.nd").data(nodes, d => d.data.__nid || (d.data.__nid = Math.random()));
      const ne = node.enter().append("g").attr("class", "nd").attr("transform", () => { const [x, y] = src.p0 || [0, 0]; return `translate(${x},${y})`; })
        .on("click", (e, d) => { if (d.children) { d._children = d.children; d.children = null; } else if (d._children) { d.children = d._children; d._children = null; } src = d; update(d); });
      ne.append("circle").attr("r", 0);
      ne.append("text").attr("dy", "0.32em");
      const all = ne.merge(node);
      all.transition(t).attr("transform", d => { const [x, y] = pos(d); d.p0 = [x, y]; return `translate(${x},${y})`; });
      all.select("circle").transition(t).attr("r", d => d._children ? 6 : 4.2).attr("fill", d => d._children ? tagColor(d.data.t) : "#fff").attr("stroke", d => tagColor(d.data.t)).attr("stroke-width", 2);
      all.select("text").attr("x", d => mode === "tidy" ? (d.children ? -9 : 9) : 9).attr("text-anchor", d => mode === "tidy" && d.children ? "end" : "start")
        .text(d => { const a = d.data.a || {}; return d.data.t + (a.id ? "#" + a.id : a.class ? "." + String(a.class).split(" ")[0] : "") + (d._children ? ` (${d.data.d || d._children.length})` : ""); });
      node.exit().remove();
    }
    function fit() {
      const b = g.node().getBBox(); if (!b.width) return;
      const s = Math.max(0.45, Math.min(1.6, 0.9 / Math.max(b.width / W, b.height / H)));
      const fits = s * b.height <= H * 1.02 && s * b.width <= W * 1.02;
      const tx = fits ? W / 2 - s * (b.x + b.width / 2) : (mode === "tidy" ? 60 : W / 2), ty = fits ? H / 2 - s * (b.y + b.height / 2) : H / 2;
      svg.transition().duration(600).call(zoom.transform, d3.zoomIdentity.translate(tx, ty).scale(s));
    }
    update(data); setTimeout(fit, 480);
    $(".gtools", body).addEventListener("click", e => {
      const b = e.target.closest("button"); if (!b) return;
      if (b.dataset.g === "fit") return fit();
      mode = b.dataset.g; g.selectAll("*").remove(); data.descendants().forEach(d => { d.data.__id = d.data.__nid = null; }); update(data); setTimeout(fit, 480);
    });
  }

  function statsView(body, D) {
    body.innerHTML = `<div class="grid g2">
      <div class="card st"><h3>Tags <span class="cnt">${D.tags.length}</span></h3><div style="max-height:520px;overflow:auto">${bars(D.tags, "var(--L-dom)")}</div></div>
      <div class="stack"><div class="card st"><h3>Depth histogram</h3>${bars(D.depth_histogram.map(([d, n]) => ["depth " + d, n]), "var(--L-dom)")}</div>
        <div class="card st"><h3>Attributes</h3>${bars(D.attributes.slice(0, 16), "var(--teal)")}</div></div>
      <div class="card st"><h3>Classes <span class="cnt">${D.stats.unique_classes}</span></h3><div class="cloud">${D.classes.map(([c, n]) => `<span class="mono" style="font-size:${10 + Math.min(14, Math.sqrt(n) * 2)}px;font-weight:500" title="${n}×">.${esc(c)}</span>`).join("") || "—"}</div></div>
      <div class="card st"><h3>IDs <span class="cnt">${D.ids.length}</span>${D.duplicate_ids.length ? ` <span class="pill bad">${D.duplicate_ids.length} duplicated</span>` : ""}</h3><div class="chips" style="max-height:300px;overflow:auto">${D.duplicate_ids.map(([i, n]) => `<span class="chip bad">#${esc(i)} ×${n}</span>`).join("")}${D.ids.slice(0, 300).map(i => `<span class="chip">#${esc(i)}</span>`).join("")}</div></div>
      <div class="card st"><h3>data-* attributes</h3>${bars(D.data_attributes.slice(0, 16), "var(--L-data)")}</div>
      <div class="card st"><h3>ARIA & roles</h3>${bars(D.aria.slice(0, 10).concat(D.roles.slice(0, 8).map(([r, n]) => ["role=" + r, n])), "var(--L-audit)")}</div>
      ${D.custom_elements.length ? `<div class="card st"><h3>Custom elements</h3>${bars(D.custom_elements.slice(0, 14), "var(--L-dom)")}</div>` : ""}
      ${D.events.length || D.deprecated.length ? `<div class="card st"><h3>Inline events & deprecated tags</h3><div class="chips">${D.events.map(([k, n]) => `<span class="chip warn">${esc(k)} ×${n}</span>`).join("")}${D.deprecated.map(([k, n]) => `<span class="chip bad">&lt;${esc(k)}&gt; ×${n}</span>`).join("")}</div></div>` : ""}
    </div>`;
  }
})();
