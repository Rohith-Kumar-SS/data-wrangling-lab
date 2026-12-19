"""Headless browser rendering with Playwright.

Playwright runs on its own Proactor event loop in a background thread, so it works whatever
loop uvicorn picks on Windows. Uses the bundled Chromium if present, else installed Chrome/Edge.
"""
from __future__ import annotations

import asyncio
import io
import sys
import threading
import time

from PIL import Image

VIEWPORT = {"width": 1366, "height": 900}
MAX_SHOT_HEIGHT = 9000

COLLECT_JS = r"""
() => {
  const out = {colors: {}, pairs: {}, fonts: {}, sizes: {}, weights: {}, images: [], counts: {}};
  const els = document.querySelectorAll('body *');
  const lim = Math.min(els.length, 6000);
  const vw = innerWidth;
  const add = (map, key, w, prop) => {
    if (!key) return;
    const e = map[key] || (map[key] = {w: 0, n: 0, props: {}});
    e.w += w; e.n += 1; if (prop) e.props[prop] = (e.props[prop] || 0) + 1;
  };
  const transparent = c => !c || c === 'transparent' || /rgba\([^)]*,\s*0\)$/.test(c);
  const bgOf = el => {
    let p = el;
    while (p && p.nodeType === 1) {
      const b = getComputedStyle(p).backgroundColor;
      if (!transparent(b)) return b;
      p = p.parentElement;
    }
    return 'rgb(255, 255, 255)';
  };
  let visible = 0;
  for (let i = 0; i < lim; i++) {
    const el = els[i];
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none' || +cs.opacity === 0) continue;
    visible++;
    const area = Math.min(r.width, vw) * Math.min(r.height, 3000);
    if (!transparent(cs.backgroundColor)) add(out.colors, cs.backgroundColor, area, 'background');
    for (const s of ['Top','Right','Bottom','Left']) {
      if (parseFloat(cs['border' + s + 'Width']) > 0 && cs['border' + s + 'Style'] !== 'none' && !transparent(cs['border' + s + 'Color']))
        add(out.colors, cs['border' + s + 'Color'], parseFloat(cs['border' + s + 'Width']) * (s === 'Top' || s === 'Bottom' ? r.width : r.height), 'border');
    }
    if (el instanceof SVGElement) {
      if (cs.fill && cs.fill !== 'none' && cs.fill.startsWith('rgb')) add(out.colors, cs.fill, area * 0.5, 'fill');
      if (cs.stroke && cs.stroke !== 'none' && cs.stroke.startsWith('rgb')) add(out.colors, cs.stroke, area * 0.1, 'stroke');
    }
    let own = '';
    for (const n of el.childNodes) if (n.nodeType === 3) own += n.textContent;
    own = own.trim();
    if (own.length) {
      const fs = parseFloat(cs.fontSize) || 16;
      const w = own.length * fs;
      add(out.colors, cs.color, w, 'text');
      const fam = cs.fontFamily.split(',')[0].replace(/["']/g, '').trim();
      add(out.fonts, fam, own.length, null);
      add(out.sizes, Math.round(fs) + 'px', own.length, null);
      add(out.weights, cs.fontWeight, own.length, null);
      const bg = bgOf(el);
      const key = cs.color + '|' + bg;
      const p = out.pairs[key] || (out.pairs[key] = {fg: cs.color, bg, chars: 0, size: fs, weight: cs.fontWeight, sample: own.slice(0, 40)});
      p.chars += own.length; p.size = Math.min(p.size, fs);
    }
  }
  out.counts = {elements: document.querySelectorAll('*').length, visible};
  for (const img of document.images) {
    out.images.push({src: img.currentSrc || img.src, w: img.naturalWidth, h: img.naturalHeight,
      dw: Math.round(img.getBoundingClientRect().width), dh: Math.round(img.getBoundingClientRect().height), complete: img.complete});
  }
  const nav = performance.getEntriesByType('navigation')[0];
  out.timing = nav ? {
    dns: Math.round(nav.domainLookupEnd - nav.domainLookupStart),
    connect: Math.round(nav.connectEnd - nav.connectStart),
    ttfb: Math.round(nav.responseStart - nav.requestStart),
    download: Math.round(nav.responseEnd - nav.responseStart),
    dom_interactive: Math.round(nav.domInteractive),
    dom_content_loaded: Math.round(nav.domContentLoadedEventEnd),
    load: Math.round(nav.loadEventEnd),
    transfer: nav.transferSize, encoded: nav.encodedBodySize, decoded: nav.decodedBodySize,
    protocol: nav.nextHopProtocol,
  } : null;
  const paints = {};
  for (const p of performance.getEntriesByType('paint')) paints[p.name] = Math.round(p.startTime);
  out.paints = paints;
  out.page = {width: document.documentElement.scrollWidth, height: document.documentElement.scrollHeight, title: document.title};
  out.faces = [];
  try { document.fonts.forEach(f => out.faces.push({family: f.family.replace(/["']/g,''), weight: f.weight, style: f.style, status: f.status})); } catch (e) {}
  out.globals = Object.keys(window).filter(k => /^(React|__NEXT_DATA__|__NUXT__|Vue|angular|ng|jQuery|\$|_|Shopify|wp|gtag|dataLayer|ga|fbq|Stripe|Alpine|Ember|Backbone|Svelte|__remixContext|__APOLLO_STATE__|webpackChunk.*|__sveltekit.*|Turbo|htmx|bootstrap|THREE|gsap|Sentry|Intercom|hj|mixpanel|amplitude|posthog|clarity|_hsq|Drift|zE|grecaptcha|hcaptcha|turnstile|Webflow|Wix.*|Squarespace|__GATSBY.*|Gatsby.*|__INITIAL_STATE__)$/.test(k)).slice(0, 60);
  return out;
}
"""

SCROLL_JS = r"""
async () => {
  const step = innerHeight * 0.9; let y = 0; const maxY = Math.min(document.documentElement.scrollHeight, 20000);
  while (y < maxY) { y += step; window.scrollTo(0, y); await new Promise(r => setTimeout(r, 120)); }
  window.scrollTo(0, 0); await new Promise(r => setTimeout(r, 250));
}
"""


class Renderer:
    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._pw = None
        self._browser = None
        self.engine = None
        self._lock = threading.Lock()

    def _start(self) -> None:
        with self._lock:
            if self._loop:
                return
            if sys.platform == "win32":
                loop = asyncio.ProactorEventLoop()
            else:
                loop = asyncio.new_event_loop()
            self._loop = loop
            t = threading.Thread(target=loop.run_forever, name="sift-render", daemon=True)
            t.start()
            self._thread = t

    async def _browser_get(self):
        if self._browser and self._browser.is_connected():
            return self._browser
        from playwright.async_api import async_playwright
        if not self._pw:
            self._pw = await async_playwright().start()
        last = None
        for kw, name in (({}, "Chromium"), ({"channel": "chrome"}, "Chrome"), ({"channel": "msedge"}, "Edge")):
            try:
                self._browser = await self._pw.chromium.launch(headless=True, **kw)
                self.engine = f"{name} {self._browser.version}"
                return self._browser
            except Exception as e:  # noqa: BLE001
                last = e
        raise RuntimeError(f"No browser could start: {last}")

    async def _render(self, url: str, timeout: float = 35) -> dict:
        browser = await self._browser_get()
        ctx = await browser.new_context(viewport=VIEWPORT, ignore_https_errors=True, locale="en-US",
                                        device_scale_factor=1)
        page = await ctx.new_page()
        reqs: list[dict] = []
        console: list[dict] = []
        started = time.perf_counter()

        def on_response(resp):
            try:
                req = resp.request
                h = resp.headers
                reqs.append({
                    "url": resp.url[:2000], "type": req.resource_type, "method": req.method, "status": resp.status,
                    "mime": (h.get("content-type") or "").split(";")[0],
                    "size": int(h.get("content-length") or 0),
                    "ms": round((time.perf_counter() - started) * 1000),
                })
            except Exception:  # noqa: BLE001
                pass

        def on_failed(req):
            reqs.append({"url": req.url[:2000], "type": req.resource_type, "method": req.method, "status": 0,
                         "mime": "", "size": 0, "ms": round((time.perf_counter() - started) * 1000),
                         "error": (req.failure or "failed")})

        page.on("response", on_response)
        page.on("requestfailed", on_failed)
        page.on("console", lambda m: console.append({"type": m.type, "text": m.text[:400]}))
        page.on("pageerror", lambda e: console.append({"type": "pageerror", "text": str(e)[:400]}))
        try:
            resp = await page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
            try:
                await page.wait_for_load_state("networkidle", timeout=8000)
            except Exception:  # noqa: BLE001
                pass
            try:
                await asyncio.wait_for(page.evaluate(SCROLL_JS), 12)
                await page.wait_for_load_state("networkidle", timeout=3000)
            except Exception:  # noqa: BLE001
                pass
            html = await page.content()
            data = await page.evaluate(COLLECT_JS)
            height = min(int(data.get("page", {}).get("height") or 900), MAX_SHOT_HEIGHT)
            shot = await page.screenshot(full_page=True, type="jpeg", quality=72,
                                         clip={"x": 0, "y": 0, "width": VIEWPORT["width"], "height": max(height, 300)})
            final_url = page.url
            status = resp.status if resp else None
        finally:
            await ctx.close()
        return {
            "html": html, "final_url": final_url, "status": status, "requests": reqs, "console": console[:300],
            "collected": data, "screenshot": shot, "engine": self.engine,
            "ms": round((time.perf_counter() - started) * 1000),
        }

    async def render(self, url: str, timeout: float = 35) -> dict:
        self._start()
        fut = asyncio.run_coroutine_threadsafe(self._render(url, timeout), self._loop)
        return await asyncio.wrap_future(fut)

    async def shutdown(self) -> None:
        if not self._loop:
            return

        async def _close():
            try:
                if self._browser:
                    await self._browser.close()
                if self._pw:
                    await self._pw.stop()
            except Exception:  # noqa: BLE001
                pass

        try:
            await asyncio.wait_for(asyncio.wrap_future(asyncio.run_coroutine_threadsafe(_close(), self._loop)), 8)
        except Exception:  # noqa: BLE001
            pass
        self._loop.call_soon_threadsafe(self._loop.stop)


def screenshot_palette(jpeg: bytes, k: int = 10) -> list[dict]:
    """Dominant colours of the rendered page, from the screenshot pixels."""
    im = Image.open(io.BytesIO(jpeg)).convert("RGB")
    im.thumbnail((320, 320 * im.height // max(im.width, 1)))
    q = im.quantize(colors=k, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette() or []
    counts = sorted(q.getcolors() or [], reverse=True)
    total = sum(c for c, _ in counts) or 1
    out = []
    for c, idx in counts:
        r, g, b = pal[idx * 3: idx * 3 + 3]
        out.append({"hex": "#%02x%02x%02x" % (r, g, b), "share": round(c / total, 4)})
    return out


RENDERER = Renderer()
