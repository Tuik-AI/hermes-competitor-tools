"""Deterministic HTML analysis: value proposition, proof metrics, key paths and technographics."""

from __future__ import annotations

import re
import urllib.parse
from collections.abc import Callable
from html.parser import HTMLParser
from typing import Any

from .comp_http_utils import sanitize_untrusted_text

_TECH_SIGNATURES: list[tuple[str, str, re.Pattern[str]]] = [
    ("Next.js", "Frontend / Framework", re.compile(r"/_next/static|__NEXT_DATA__", re.I)),
    ("Nuxt.js", "Frontend / Framework", re.compile(r"/_nuxt/|__NUXT__", re.I)),
    ("React", "Frontend / Framework", re.compile(r"react(?:\.production\.min\.js|-dom)", re.I)),
    ("Vue.js", "Frontend / Framework", re.compile(r"vue(?:\.runtime|\.global|\.min)?\.js", re.I)),
    ("SvelteKit", "Frontend / Framework", re.compile(r"__sveltekit", re.I)),
    ("Astro", "Frontend / Framework", re.compile(r"astro-island|data-astro-cid", re.I)),
    ("Webflow", "CMS / Website Builder", re.compile(r"data-wf-site| data-wf-page|webflow\.js", re.I)),
    ("Framer", "CMS / Website Builder", re.compile(r"framerusercontent\.com|data-framer-", re.I)),
    ("WordPress", "CMS / Website Builder", re.compile(r"/wp-content/|/wp-includes/", re.I)),
    ("Shopify", "E-Commerce / Storefront", re.compile(r"cdn\.shopify\.com|Shopify\.theme", re.I)),
    ("HubSpot", "CRM & Marketing Automation", re.compile(r"js\.hs-scripts\.com|hs-analytics|hbspt\.forms", re.I)),
    ("Intercom", "Customer Messaging & Support", re.compile(r"widget\.intercom\.io|intercomSettings", re.I)),
    ("Crisp Chat", "Customer Messaging & Support", re.compile(r"client\.crisp\.chat", re.I)),
    ("Zendesk", "Customer Messaging & Support", re.compile(r"static\.zdassets\.com", re.I)),
    ("Drift", "Customer Messaging & Support", re.compile(r"js\.driftt\.com", re.I)),
    ("Google Analytics 4 (GA4)", "Analytics & Attribution", re.compile(r"googletagmanager\.com/gtag/js|G-[A-Z0-9]{6,}", re.I)),
    ("Google Tag Manager", "Analytics & Attribution", re.compile(r"googletagmanager\.com/gtm\.js|GTM-[A-Z0-9]{4,}", re.I)),
    ("PostHog", "Product Analytics & Session Replay", re.compile(r"app\.posthog\.com|us\.i\.posthog\.com|posthog\.init", re.I)),
    ("Segment", "Customer Data Platform (CDP)", re.compile(r"cdn\.segment\.com/analytics\.js", re.I)),
    ("Mixpanel", "Product Analytics", re.compile(r"cdn\.mxpnl\.com|mixpanel\.init", re.I)),
    ("Amplitude", "Product Analytics", re.compile(r"cdn\.amplitude\.com", re.I)),
    ("Hotjar", "Heatmaps & Session Recording", re.compile(r"static\.hotjar\.com", re.I)),
    ("Microsoft Clarity", "Heatmaps & Session Recording", re.compile(r"clarity\.ms/tag/", re.I)),
    ("Stripe", "Payments & Billing", re.compile(r"js\.stripe\.com|checkout\.stripe\.com", re.I)),
    ("Paddle", "Payments & Billing", re.compile(r"cdn\.paddle\.com", re.I)),
    ("Chargebee", "Subscription Billing", re.compile(r"js\.chargebee\.com", re.I)),
    ("Meta Pixel", "Paid Ads & Retargeting Pixel", re.compile(r"connect\.facebook\.net/.*/fbevents\.js|fbq\(", re.I)),
    ("LinkedIn Insight Tag", "Paid Ads & Retargeting Pixel", re.compile(r"snap\.licdn\.com/li\.lms-analytics", re.I)),
    ("X / Twitter Pixel", "Paid Ads & Retargeting Pixel", re.compile(r"static\.ads-twitter\.com/uwt\.js", re.I)),
    ("TikTok Pixel", "Paid Ads & Retargeting Pixel", re.compile(r"analytics\.tiktok\.com", re.I)),
    ("Rewardful / FirstPromoter", "Affiliate & Referral Tracking", re.compile(r"r\.wdfl\.co|firstpromoter\.com|tolt\.io", re.I)),
    ("LaunchDarkly / Statsig", "Feature Flags & Experimentation", re.compile(r"launchdarkly\.com|statsig\.com|optimizely\.com", re.I)),
    ("Sentry", "Error Monitoring", re.compile(r"browser\.sentry-cdn\.com|sentry\.io", re.I)),
    ("Cloudflare", "CDN & Edge Security", re.compile(r"challenges\.cloudflare\.com|cloudflareinsights\.com", re.I)),
]

_CTA_HINTS = (
    "start",
    "try",
    "book",
    "demo",
    "free",
    "sign up",
    "pricing",
    "get",
    "buy",
    "contact",
    "talk",
)
_KEY_PATH_LABELS = (
    ("pricing", "pricing"),
    ("customers", "customer"),
    ("case_studies", "case-stud"),
    ("careers", "career"),
    ("jobs", "jobs"),
    ("affiliate", "affiliate"),
    ("partners", "partner"),
    ("blog", "blog"),
    ("docs", "docs"),
)
_IGNORED_HEX = {"#FFFFFF", "#000000", "#F5F5F5", "#EEEEEE", "#333333"}
_METRIC_RE = re.compile(
    r"(?<!\w)(?:\d+(?:\.\d+)?%|\d+(?:\.\d+)?x|\$?\d+(?:,\d{3})+(?:\+)?(?:\s*(?:customers|teams|companies|users))?"
    r"|\d+\+?\s*(?:customers|teams|companies|users|hours|days|minutes))(?=\s|[.,;:!?)]|$)",
    flags=re.I,
)


class _HTMLSummaryParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._in_tag: str | None = None
        self.title: str = ""
        self.meta: dict[str, str] = {}
        self.headings: list[str] = []
        self.paragraphs: list[str] = []
        self.ctas: list[str] = []
        self.links: list[str] = []
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if t == "meta":
            name = (attr_map.get("name") or attr_map.get("property") or "").lower()
            content = attr_map.get("content") or ""
            if name and content:
                self.meta[name] = content[:400]
            return
        if t == "a":
            href = attr_map.get("href") or ""
            if href:
                self.links.append(href)
        if t in {"a", "title", "h1", "h2", "h3", "p", "li", "button"}:
            self._in_tag = t
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._in_tag:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if self._in_tag != t:
            return
        text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
        if text:
            self._absorb(t, text)
        self._in_tag = None
        self._buf = []

    def _absorb(self, tag: str, text: str) -> None:
        if tag == "title" and not self.title:
            self.title = text[:200]
        elif tag in {"h1", "h2", "h3"} and len(self.headings) < 30:
            self.headings.append(f"{tag.upper()}: {text[:220]}")
        elif tag in {"p", "li"} and len(text) >= 25 and len(self.paragraphs) < 40:
            self.paragraphs.append(text[:350])
        elif tag in {"button", "a"} and self._is_cta(text) and text not in self.ctas:
            self.ctas.append(text)

    @staticmethod
    def _is_cta(text: str) -> bool:
        if not 2 <= len(text) <= 45:
            return False
        low = text.lower()
        return any(word in low for word in _CTA_HINTS)


def _detect_technologies(html: str, headers: dict[str, str]) -> list[dict[str, str]]:
    detected: list[dict[str, str]] = []
    seen: set[str] = set()
    for name, category, pattern in _TECH_SIGNATURES:
        if pattern.search(html):
            detected.append({"name": name, "category": category})
            seen.add(name)
    server = str(headers.get("server") or "").lower()
    powered_by = str(headers.get("x-powered-by") or "").lower()
    if ("cloudflare" in server or "cloudflareinsights" in html) and "Cloudflare" not in seen:
        detected.append({"name": "Cloudflare", "category": "CDN & Edge Security"})
    if "vercel" in server or "x-vercel-id" in headers:
        detected.append({"name": "Vercel", "category": "Cloud Hosting & Edge"})
    if "netlify" in server or "x-nf-request-id" in headers:
        detected.append({"name": "Netlify", "category": "Cloud Hosting & Edge"})
    if "nextjs" in powered_by and "Next.js" not in seen:
        detected.append({"name": "Next.js", "category": "Frontend / Framework"})
    return detected


def _extract_metrics(text: str) -> list[str]:
    unique: list[str] = []
    for match in _METRIC_RE.findall(text):
        clean = match.strip()
        if clean and clean not in unique:
            unique.append(clean)
        if len(unique) >= 15:
            break
    return unique


def _extract_key_paths(links: list[str], base_url: str) -> dict[str, str]:
    key_paths: dict[str, str] = {}
    for href in links:
        low_href = href.lower()
        for label, pattern in _KEY_PATH_LABELS:
            if pattern in low_href and label not in key_paths:
                key_paths[label] = urllib.parse.urljoin(base_url, href)
    return key_paths


def _extract_hex_colors(html: str) -> list[str]:
    colors: list[str] = []
    for color in re.findall(r"#[0-9a-fA-F]{6}\b", html):
        upper = color.upper()
        if upper not in _IGNORED_HEX and upper not in colors:
            colors.append(upper)
        if len(colors) >= 8:
            break
    return colors


def analyze_site(domain_or_url: str, fetcher: Callable[..., dict[str, Any]]) -> dict[str, Any]:
    """Inspect a competitor homepage using *fetcher* (injectable for tests)."""
    page = fetcher(domain_or_url)
    if not page.get("ok"):
        return page

    html = str(page.get("html") or "")
    headers = page.get("headers") or {}
    parser = _HTMLSummaryParser()
    parser.feed(html)

    searchable = " ".join([parser.title, parser.meta.get("description", "")] + parser.headings + parser.paragraphs)
    base_url = str(page.get("url") or domain_or_url)
    return {
        "ok": True,
        "url": base_url,
        "title": sanitize_untrusted_text(parser.title, 200),
        "meta_description": sanitize_untrusted_text(
            parser.meta.get("description") or parser.meta.get("og:description") or "",
            400,
        ),
        "headings": [sanitize_untrusted_text(h, 220) for h in parser.headings[:20]],
        "copy_blocks": [sanitize_untrusted_text(p, 350) for p in parser.paragraphs[:25]],
        "calls_to_action": [sanitize_untrusted_text(c, 60) for c in parser.ctas[:12]],
        "cited_metrics_and_proof": _extract_metrics(searchable),
        "discovered_key_urls": _extract_key_paths(parser.links, base_url),
        "detected_technologies": _detect_technologies(html, headers),
        "brand_hex_colors": _extract_hex_colors(html),
    }
