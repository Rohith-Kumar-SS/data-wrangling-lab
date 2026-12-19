"""Technology fingerprinting from headers, cookies, meta tags, script URLs, markup and JS globals."""
from __future__ import annotations

import re

# name, category, rules. Rule keys: header {name: regex}, cookie regex, meta regex (generator), script regex,
# html regex, global (exact window key), link regex (stylesheet/link href)
SIGS: list[tuple[str, str, dict]] = [
    ("WordPress", "CMS", {"meta": r"WordPress ?([\d.]+)?", "html": r"/wp-(?:content|includes)/", "header": {"link": r"api\.w\.org"}}),
    ("Drupal", "CMS", {"meta": r"Drupal ?([\d.]+)?", "header": {"x-generator": r"Drupal", "x-drupal-cache": r""}, "html": r"/sites/(?:default|all)/files/"}),
    ("Joomla", "CMS", {"meta": r"Joomla", "html": r"/media/jui/|com_content"}),
    ("Ghost", "CMS", {"meta": r"Ghost ?([\d.]+)?", "header": {"x-ghost-cache-status": r""}}),
    ("Wix", "Site builder", {"meta": r"Wix\.com", "html": r"static\.wixstatic\.com|wix-bolt", "header": {"x-wix-request-id": r""}}),
    ("Squarespace", "Site builder", {"html": r"static1\.squarespace\.com|assets\.squarespace\.com", "global": "Squarespace"}),
    ("Webflow", "Site builder", {"meta": r"Webflow", "html": r"data-wf-page|assets\.website-files\.com", "global": "Webflow"}),
    ("Framer", "Site builder", {"html": r"framerusercontent\.com|__framer", "meta": r"Framer"}),
    ("Shopify", "E-commerce", {"html": r"cdn\.shopify\.com|Shopify\.theme", "header": {"x-shopid": r"", "x-shopify-stage": r""}, "global": "Shopify"}),
    ("WooCommerce", "E-commerce", {"html": r"/plugins/woocommerce/|class=\"[^\"]*\bwoocommerce-(?:page|cart|checkout|product)|wc-block-", "meta": r"WooCommerce"}),
    ("Magento", "E-commerce", {"html": r"Mage\.Cookies|/static/version\d+/frontend/", "cookie": r"^X-Magento"}),
    ("BigCommerce", "E-commerce", {"html": r"cdn\d*\.bigcommerce\.com"}),
    ("Next.js", "Framework", {"html": r"__NEXT_DATA__|/_next/static/", "header": {"x-powered-by": r"Next\.js ?([\d.]+)?"}, "global": "__NEXT_DATA__"}),
    ("Nuxt", "Framework", {"html": r"__NUXT__|/_nuxt/", "global": "__NUXT__"}),
    ("Gatsby", "Framework", {"html": r"___gatsby|/page-data/", "meta": r"Gatsby ?([\d.]+)?"}),
    ("Remix", "Framework", {"html": r"__remixContext", "global": "__remixContext"}),
    ("SvelteKit", "Framework", {"html": r"__sveltekit|data-sveltekit"}),
    ("Astro", "Framework", {"html": r"astro-island|data-astro-cid", "meta": r"Astro ?v?([\d.]+)?"}),
    ("Angular", "JS framework", {"html": r"ng-version=\"([\d.]+)\"|\sng-app[\s=>]|_nghost-[a-z]{2,}-|\sng-controller=", "global": "ng"}),
    ("React", "JS framework", {"html": r"data-reactroot|data-reactid|react-dom(?:\.production)?(?:\.min)?\.js|__reactContainer", "global": "React"}),
    ("Vue.js", "JS framework", {"html": r"data-v-[0-9a-f]{8}|vue(?:\.runtime)?(?:\.global)?(?:\.prod)?(?:\.min)?\.js|id=\"app\" data-v-app", "global": "Vue"}),
    ("Svelte", "JS framework", {"html": r"svelte-[a-z0-9]{5,}"}),
    ("Alpine.js", "JS framework", {"html": r"x-data=|alpine(?:\.min)?\.js", "global": "Alpine"}),
    ("htmx", "JS library", {"html": r"hx-(?:get|post|target|swap)=|htmx(?:\.min)?\.js", "global": "htmx"}),
    ("Ember.js", "JS framework", {"html": r"ember-application|ember(?:\.min)?\.js", "global": "Ember"}),
    ("Backbone.js", "JS library", {"script": r"backbone(?:-min|\.min)?\.js", "global": "Backbone"}),
    ("jQuery", "JS library", {"script": r"jquery(?:[.-]([\d.]+))?(?:\.min)?\.js", "global": "jQuery"}),
    ("jQuery UI", "JS library", {"script": r"jquery-ui(?:[.-]([\d.]+))?(?:\.min)?\.js"}),
    ("Lodash", "JS library", {"script": r"lodash(?:\.min)?\.js"}),
    ("GSAP", "Animation", {"script": r"gsap(?:\.min)?\.js|TweenMax", "global": "gsap"}),
    ("Three.js", "3D", {"script": r"three(?:\.module)?(?:\.min)?\.js", "global": "THREE"}),
    ("Lottie", "Animation", {"script": r"lottie(?:-web|-player)?(?:\.min)?\.js|lottie-player"}),
    ("Swiper", "UI library", {"html": r"swiper-(?:container|wrapper|slide)", "script": r"swiper"}),
    ("Slick", "UI library", {"html": r"slick-slider|slick-track"}),
    ("Bootstrap", "CSS framework", {"html": r"bootstrap(?:\.min)?\.(?:css|js)|class=\"[^\"]*\b(?:col-(?:md|lg|sm)-\d+|navbar-expand)", "global": "bootstrap"}),
    ("Tailwind CSS", "CSS framework", {"html": r"class=\"[^\"]*\b(?:(?:sm|md|lg|xl):[a-z]+-|px-\d+ py-\d+|text-(?:gray|slate|zinc)-\d{3}|bg-(?:white|gray-\d{3}))", "link": r"tailwind"}),
    ("Bulma", "CSS framework", {"link": r"bulma(?:\.min)?\.css"}),
    ("Foundation", "CSS framework", {"link": r"foundation(?:\.min)?\.css"}),
    ("Font Awesome", "Font / icons", {"html": r"font-?awesome|class=\"[^\"]*\bfa[srlb]? fa-", "link": r"font-?awesome"}),
    ("Google Fonts", "Font / icons", {"link": r"fonts\.(?:googleapis|gstatic)\.com"}),
    ("Adobe Fonts", "Font / icons", {"link": r"use\.typekit\.net|p\.typekit\.net"}),
    ("Material Icons", "Font / icons", {"link": r"Material\+(?:Icons|Symbols)", "html": r"material-(?:icons|symbols)"}),
    ("Google Analytics", "Analytics", {"script": r"google-analytics\.com/(?:ga|analytics)\.js|googletagmanager\.com/gtag/js", "global": "gtag", "cookie": r"^_ga"}),
    ("Google Tag Manager", "Tag manager", {"script": r"googletagmanager\.com/gtm\.js", "html": r"GTM-[A-Z0-9]{4,}"}),
    ("Meta Pixel", "Advertising", {"script": r"connect\.facebook\.net/[^/]+/fbevents\.js", "global": "fbq"}),
    ("Google Ads", "Advertising", {"script": r"googleadservices\.com|googlesyndication\.com|doubleclick\.net"}),
    ("Hotjar", "Analytics", {"script": r"static\.hotjar\.com", "global": "hj"}),
    ("Microsoft Clarity", "Analytics", {"script": r"clarity\.ms", "global": "clarity"}),
    ("Mixpanel", "Analytics", {"script": r"cdn\.mxpnl\.com|mixpanel", "global": "mixpanel"}),
    ("Segment", "Analytics", {"script": r"cdn\.segment\.com"}),
    ("Amplitude", "Analytics", {"script": r"amplitude", "global": "amplitude"}),
    ("PostHog", "Analytics", {"script": r"posthog", "global": "posthog"}),
    ("Plausible", "Analytics", {"script": r"plausible\.io/js"}),
    ("Matomo", "Analytics", {"script": r"matomo\.js|piwik\.js", "html": r"_paq\.push"}),
    ("HubSpot", "Marketing", {"script": r"js\.hs-scripts\.com|js\.hsforms\.net|hs-analytics", "global": "_hsq"}),
    ("Intercom", "Support chat", {"script": r"widget\.intercom\.io", "global": "Intercom"}),
    ("Zendesk", "Support chat", {"script": r"static\.zdassets\.com|zopim", "global": "zE"}),
    ("Drift", "Support chat", {"script": r"js\.driftt\.com", "global": "Drift"}),
    ("Tawk.to", "Support chat", {"script": r"embed\.tawk\.to"}),
    ("Crisp", "Support chat", {"script": r"client\.crisp\.chat"}),
    ("Stripe", "Payments", {"script": r"js\.stripe\.com", "global": "Stripe"}),
    ("PayPal", "Payments", {"script": r"paypal\.com/sdk|paypalobjects\.com"}),
    ("Razorpay", "Payments", {"script": r"checkout\.razorpay\.com"}),
    ("reCAPTCHA", "Security", {"script": r"google\.com/recaptcha|gstatic\.com/recaptcha", "global": "grecaptcha"}),
    ("hCaptcha", "Security", {"script": r"hcaptcha\.com", "global": "hcaptcha"}),
    ("Cloudflare Turnstile", "Security", {"script": r"challenges\.cloudflare\.com/turnstile", "global": "turnstile"}),
    ("Sentry", "Monitoring", {"script": r"browser\.sentry-cdn\.com|sentry", "global": "Sentry"}),
    ("New Relic", "Monitoring", {"html": r"NREUM|newrelic", "script": r"js-agent\.newrelic\.com"}),
    ("Cloudflare", "CDN", {"header": {"server": r"cloudflare", "cf-ray": r""}, "cookie": r"^__cf"}),
    ("Akamai", "CDN", {"header": {"x-akamai-transformed": r"", "server": r"AkamaiGHost|AkamaiNetStorage"}}),
    ("Fastly", "CDN", {"header": {"x-served-by": r"cache-", "x-fastly-request-id": r"", "via": r"varnish"}}),
    ("Amazon CloudFront", "CDN", {"header": {"x-amz-cf-id": r"", "via": r"CloudFront"}}),
    ("Amazon S3", "Hosting", {"header": {"server": r"AmazonS3"}}),
    ("Vercel", "Hosting", {"header": {"server": r"Vercel", "x-vercel-id": r""}}),
    ("Netlify", "Hosting", {"header": {"server": r"Netlify", "x-nf-request-id": r""}}),
    ("GitHub Pages", "Hosting", {"header": {"server": r"GitHub\.com"}}),
    ("Firebase Hosting", "Hosting", {"header": {"x-firebase-hosting": r""}, "html": r"firebaseapp\.com|__/firebase/"}),
    ("Heroku", "Hosting", {"header": {"via": r"vegur"}}),
    ("Render", "Hosting", {"header": {"x-render-origin-server": r"", "rndr-id": r""}}),
    ("Google Cloud", "Hosting", {"header": {"server": r"Google Frontend|gws|ESF", "via": r"1\.1 google"}}),
    ("Microsoft IIS", "Web server", {"header": {"server": r"Microsoft-IIS(?:/([\d.]+))?"}}),
    ("ASP.NET", "Backend", {"header": {"x-aspnet-version": r"([\d.]+)", "x-powered-by": r"ASP\.NET"}, "html": r"__VIEWSTATE", "cookie": r"^ASP\.NET_SessionId"}),
    ("nginx", "Web server", {"header": {"server": r"nginx(?:/([\d.]+))?"}}),
    ("Apache", "Web server", {"header": {"server": r"Apache(?:/([\d.]+))?"}}),
    ("LiteSpeed", "Web server", {"header": {"server": r"LiteSpeed"}}),
    ("Caddy", "Web server", {"header": {"server": r"Caddy"}}),
    ("Envoy", "Web server", {"header": {"server": r"envoy"}}),
    ("PHP", "Backend", {"header": {"x-powered-by": r"PHP(?:/([\d.]+))?"}, "cookie": r"^PHPSESSID"}),
    ("Express", "Backend", {"header": {"x-powered-by": r"Express"}}),
    ("Django", "Backend", {"cookie": r"^(?:csrftoken|django_language)$", "html": r"csrfmiddlewaretoken"}),
    ("Laravel", "Backend", {"cookie": r"^(?:laravel_session|XSRF-TOKEN)$"}),
    ("Ruby on Rails", "Backend", {"html": r"csrf-param\" content=\"authenticity_token", "header": {"x-runtime": r""}}),
    ("Java", "Backend", {"cookie": r"^JSESSIONID"}),
    ("Varnish", "Cache", {"header": {"x-varnish": r"", "via": r"varnish"}}),
    ("HTTP/3", "Protocol", {"header": {"alt-svc": r"h3"}}),
    ("OneTrust", "Consent", {"script": r"cdn\.cookielaw\.org|onetrust"}),
    ("Cookiebot", "Consent", {"script": r"consent\.cookiebot\.com"}),
    ("YouTube embed", "Video", {"html": r"youtube(?:-nocookie)?\.com/embed/"}),
    ("Vimeo embed", "Video", {"html": r"player\.vimeo\.com"}),
    ("Google Maps", "Maps", {"html": r"maps\.googleapis\.com|google\.com/maps/embed"}),
    ("Mapbox", "Maps", {"script": r"api\.mapbox\.com|mapbox-gl"}),
    ("Leaflet", "Maps", {"script": r"leaflet(?:\.min)?\.js", "link": r"leaflet(?:\.min)?\.css"}),
    ("Chart.js", "Charts", {"script": r"chart(?:\.umd)?(?:\.min)?\.js"}),
    ("D3.js", "Charts", {"script": r"\bd3(?:\.v\d)?(?:\.min)?\.js"}),
    ("Highcharts", "Charts", {"script": r"highcharts"}),
    ("Supabase", "Backend service", {"html": r"[a-z0-9]{20}\.supabase\.co"}),
    ("Firebase", "Backend service", {"script": r"gstatic\.com/firebasejs|/firebase-app(?:-compat)?\.js"}),
    ("jsDelivr", "CDN", {"script": r"cdn\.jsdelivr\.net", "link": r"cdn\.jsdelivr\.net"}),
    ("cdnjs", "CDN", {"script": r"cdnjs\.cloudflare\.com", "link": r"cdnjs\.cloudflare\.com"}),
    ("unpkg", "CDN", {"script": r"unpkg\.com"}),
    ("Open Graph", "SEO", {"html": r"property=\"og:"}),
    ("Schema.org", "SEO", {"html": r"itemtype=\"https?://schema\.org|\"@context\"\s*:\s*\"https?://schema\.org"}),
    ("PWA manifest", "PWA", {"html": r"rel=\"manifest\""}),
    ("Service worker", "PWA", {"html": r"serviceWorker\.register"}),
    ("AMP", "Framework", {"html": r"<html[^>]+(?:amp|⚡)"}),
]


def detect(headers: list[list[str]], cookies: list[str], generator: str | None, script_urls: list[str],
           link_urls: list[str], html: str, js_globals: list[str] | None = None) -> list[dict]:
    hmap: dict[str, str] = {}
    for k, v in headers:
        hmap[k.lower()] = (hmap.get(k.lower(), "") + " " + v).strip()
    cookie_names = [c.split("=", 1)[0].strip() for c in cookies]
    scripts = "\n".join(script_urls)
    links = "\n".join(link_urls)
    html_s = html[:3_000_000]
    globals_ = set(js_globals or [])
    found: list[dict] = []
    for name, cat, rules in SIGS:
        evidence = []
        version = None
        for hk, rx in (rules.get("header") or {}).items():
            if hk in hmap:
                m = re.search(rx, hmap[hk], re.I) if rx else True
                if m:
                    evidence.append(f"header {hk}")
                    if m is not True and m.groups() and m.group(1):
                        version = version or m.group(1)
        if rules.get("cookie"):
            for c in cookie_names:
                if re.search(rules["cookie"], c, re.I):
                    evidence.append(f"cookie {c}")
                    break
        if rules.get("meta") and generator:
            m = re.search(rules["meta"], generator, re.I)
            if m:
                evidence.append("meta generator")
                if m.groups() and m.group(1):
                    version = version or m.group(1)
        if rules.get("script"):
            m = re.search(rules["script"], scripts, re.I)
            if m:
                evidence.append("script " + _short_url(scripts, m))
                if m.groups() and m.group(1):
                    version = version or m.group(1)
        if rules.get("link"):
            m = re.search(rules["link"], links, re.I)
            if m:
                evidence.append("stylesheet / link")
        if rules.get("html") and not evidence:
            m = re.search(rules["html"], html_s, re.I)
            if m:
                evidence.append("markup “" + m.group(0)[:40] + "”")
                if m.groups() and m.group(1):
                    version = version or m.group(1)
        if rules.get("global") and rules["global"] in globals_:
            evidence.append(f"window.{rules['global']}")
        if evidence:
            found.append({"name": name, "category": cat, "version": version, "evidence": evidence[:4],
                          "confidence": min(100, 40 + 30 * len(evidence))})
    names = {f["name"] for f in found}
    for src, (dst, cat) in IMPLIES.items():
        if src in names and dst not in names:
            found.append({"name": dst, "category": cat, "version": None, "evidence": [f"implied by {src}"], "confidence": 70})
            names.add(dst)
    return found


IMPLIES = {"Next.js": ("React", "JS framework"), "Gatsby": ("React", "JS framework"), "Remix": ("React", "JS framework"),
           "Nuxt": ("Vue.js", "JS framework"), "SvelteKit": ("Svelte", "JS framework"), "WooCommerce": ("WordPress", "CMS"),
           "Laravel": ("PHP", "Backend"), "WordPress": ("PHP", "Backend"), "Drupal": ("PHP", "Backend"), "Django": ("Python", "Backend")}


def _short_url(blob: str, m) -> str:
    start = blob.rfind("\n", 0, m.start()) + 1
    end = blob.find("\n", m.end())
    line = blob[start: end if end != -1 else None]
    return line.split("/")[-1][:60] or line[:60]
