"""Context.dev API client plus the deterministic site analyzer entry points."""

from __future__ import annotations

import re
import urllib.parse
from typing import Any

from . import comp_http_utils
from .comp_http_utils import (
    fetch_html_page,
    get_env_var,
    http_json_request,
    sanitize_untrusted_text,
)
from .comp_site_analyzer import analyze_site

CONTEXT_DEV_BASE_URL = "https://api.context.dev/v1"
CONTEXT_DEV_BILLING_URL = "https://www.context.dev"


def _first(item: dict[str, Any], *keys: str, default: Any = "") -> Any:
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return value
    return default


def has_context_dev_key() -> bool:
    return bool(get_env_var("CONTEXT_DEV_API_KEY"))


def call_context_dev(
    path: str,
    *,
    method: str = "POST",
    payload: dict[str, Any] | None = None,
    query_params: dict[str, str] | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    api_key = get_env_var("CONTEXT_DEV_API_KEY")
    if not api_key:
        return {
            "ok": False,
            "error_code": "missing_context_dev_key",
            "message": "CONTEXT_DEV_API_KEY is not configured.",
        }
    url = f"{CONTEXT_DEV_BASE_URL}/{path.lstrip('/')}"
    if query_params:
        url = f"{url}?{urllib.parse.urlencode(query_params)}"
    cache_key = comp_http_utils.make_api_cache_key(
        "context_dev",
        path,
        method=method,
        payload=payload,
        query_params=query_params,
    )
    cached = comp_http_utils.api_cache_get(cache_key)
    if cached is not None:
        return cached
    budget_err = comp_http_utils.consume_paid_call_budget()
    if budget_err is not None:
        return budget_err
    resp = http_json_request(
        url,
        method=method,
        headers={"X-API-Key": api_key},
        payload=payload,
        timeout=timeout,
    )
    if resp.get("ok"):
        data = resp.get("data")
        if isinstance(data, dict) and (
            data.get("ok") is False
            or data.get("success") is False
            or (bool(data.get("error")) and len(data) <= 2 and "data" not in data)
        ):
            return {
                "ok": False,
                "status": resp.get("status", 200),
                "error": sanitize_untrusted_text(
                    str(data.get("error") or data.get("message") or "Context.dev request failed"),
                    400,
                ),
            }
        result = {"ok": True, "data": data}
        comp_http_utils.api_cache_set(cache_key, result)
        return result
    if resp.get("credits_exhausted"):
        return {
            "ok": False,
            "credits_exhausted": True,
            "provider": "Context.dev",
            "billing_url": CONTEXT_DEV_BILLING_URL,
            "message": f"Scraping credits on Context.dev are exhausted. Top up at {CONTEXT_DEV_BILLING_URL}",
        }
    return {
        "ok": False,
        "status": resp.get("status", 0),
        "error": resp.get("error", "Context.dev request failed"),
    }


def search_companies_context_dev(query: str, limit: int = 8) -> dict[str, Any]:
    if not has_context_dev_key():
        return {"ok": False, "skipped": True}
    res = call_context_dev(
        "/company/search",
        method="POST",
        payload={"query": query, "mode": "ultra", "limit": min(limit, 20)},
    )
    if not res.get("ok"):
        return res
    raw = res.get("data") or {}
    companies = raw.get("companies") if isinstance(raw, dict) else []
    out: list[dict[str, Any]] = []
    if isinstance(companies, list):
        for company in companies[:limit]:
            if not isinstance(company, dict):
                continue
            out.append(
                {
                    "name": _first(company, "name"),
                    "domain": _first(company, "domain"),
                    "description": sanitize_untrusted_text(str(_first(company, "description")), 350),
                    "employee_range": _first(company, "size_range", "employee_count"),
                    "founded_year": _first(company, "founded_year"),
                    "funding_total": _first(company, "total_funding"),
                    "linkedin_url": _first(company, "linkedin_url"),
                }
            )
    return {"ok": True, "source": "context.dev:/v1/company/search", "candidates": out}


def retrieve_brand_context_dev(domain: str) -> dict[str, Any]:
    if not has_context_dev_key() or not domain:
        return {"ok": False, "skipped": True}
    res = call_context_dev("/brand/retrieve", method="POST", payload={"domain": domain})
    if not res.get("ok"):
        return res
    data = res.get("data") or {}
    brand = data.get("brand") if isinstance(data, dict) and isinstance(data.get("brand"), dict) else data
    return {"ok": True, "source": "context.dev:/v1/brand/retrieve", "brand": brand}


def fetch_styleguide_context_dev(url: str) -> dict[str, Any]:
    if not has_context_dev_key() or not url:
        return {"ok": False, "skipped": True}
    target = url if url.startswith(("http://", "https://")) else f"https://{url}"
    return call_context_dev("/web/styleguide", method="GET", query_params={"url": target})


def map_domain_urls_context_dev(domain: str, search: str = "") -> dict[str, Any]:
    if not has_context_dev_key() or not domain:
        return {"ok": False, "skipped": True}
    target = domain if domain.startswith(("http://", "https://")) else f"https://{domain}"
    params = {"url": target}
    if search:
        params["search"] = search
    return call_context_dev("/web/urls", method="GET", query_params=params)


def _review_item(item: dict[str, Any], platform: str) -> dict[str, Any]:
    return {
        "platform": platform,
        "rating": _first(item, "rating", "stars", "score", default=None),
        "title": sanitize_untrusted_text(str(_first(item, "title")), 200),
        "text": sanitize_untrusted_text(
            str(_first(item, "text", "body", "review", "likes", "dislikes", "snippet")),
            700,
        ),
        "author": _first(item, "author", "reviewer", "user"),
        "date": _first(item, "date", "created_at", "published_at"),
    }


def _scrape_g2(company_name: str, g2_slug: str, reviews: list[dict[str, Any]], sources: list[str]) -> dict[str, Any] | None:
    slug = g2_slug.strip() or re.sub(r"[^a-z0-9-]+", "-", company_name.strip().lower()).strip("-")
    if not slug:
        return None
    res = call_context_dev(
        "/web/scrape",
        method="POST",
        payload={
            "url": f"https://www.g2.com/products/{slug}/reviews",
            "parseParams": {"type": "prebuilt", "parser": "g2-reviews"},
        },
    )
    if res.get("credits_exhausted") or res.get("budget_reached"):
        return res
    if not res.get("ok"):
        return None
    sources.append("context.dev:g2-reviews")
    raw = res.get("data") or {}
    items = raw.get("data") or raw.get("reviews") or []
    if not items and isinstance(raw.get("json"), dict):
        items = raw["json"].get("reviews") or []
    for item in items[:15] if isinstance(items, list) else []:
        if isinstance(item, dict):
            reviews.append(
                {
                    **_review_item(item, "g2"),
                    "pros": sanitize_untrusted_text(str(_first(item, "likes", "pros")), 350),
                    "cons": sanitize_untrusted_text(str(_first(item, "dislikes", "cons")), 350),
                }
            )
    return None


def _scrape_google_maps(query: str, reviews: list[dict[str, Any]], sources: list[str]) -> dict[str, Any] | None:
    if not query:
        return None
    url = f"https://www.google.com/maps/search/{urllib.parse.quote(query)}"
    res = call_context_dev(
        "/web/scrape",
        method="POST",
        payload={
            "url": url,
            "parseParams": {
                "type": "prebuilt",
                "parser": "google-maps-reviews",
                "options": {"limit": 20, "sortBy": "rating"},
            },
        },
    )
    if res.get("credits_exhausted") or res.get("budget_reached"):
        return res
    if not res.get("ok"):
        return None
    sources.append("context.dev:google-maps-reviews")
    raw = res.get("data") or {}
    items = raw.get("data") or raw.get("reviews") or []
    for item in items[:15] if isinstance(items, list) else []:
        if isinstance(item, dict):
            reviews.append(_review_item(item, "google_maps"))
    return None


def _scrape_reddit(company_name: str, reviews: list[dict[str, Any]], sources: list[str]) -> dict[str, Any] | None:
    if not company_name:
        return None
    query = f"{company_name} review OR alternative OR pricing"
    res = call_context_dev(
        "/web/scrape",
        method="POST",
        payload={
            "url": f"https://www.reddit.com/search/?q={urllib.parse.quote(query)}",
            "parseParams": {"type": "prebuilt", "parser": "reddit-search"},
        },
    )
    if res.get("credits_exhausted") or res.get("budget_reached"):
        return res
    if not res.get("ok"):
        return None
    sources.append("context.dev:reddit-search")
    raw = res.get("data") or {}
    items = raw.get("data") or raw.get("posts") or []
    for item in items[:10] if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        reviews.append(
            {
                "platform": "reddit",
                "rating": None,
                "title": sanitize_untrusted_text(str(_first(item, "title")), 220),
                "text": sanitize_untrusted_text(str(_first(item, "text", "selftext", "snippet")), 600),
                "url": _first(item, "url"),
            }
        )
    return None


def fetch_reviews_context_dev(
    company_name: str,
    domain: str = "",
    g2_slug: str = "",
    google_maps_query: str = "",
    include_reddit: bool = True,
) -> dict[str, Any]:
    if not has_context_dev_key():
        return {"ok": False, "skipped": True}

    reviews: list[dict[str, Any]] = []
    sources: list[str] = []
    for step in (
        lambda: _scrape_g2(company_name, g2_slug, reviews, sources),
        lambda: _scrape_google_maps(google_maps_query.strip() or company_name.strip(), reviews, sources),
        *((lambda: _scrape_reddit(company_name, reviews, sources),) if include_reddit else ()),
    ):
        stop_res = step()
        if stop_res:
            if stop_res.get("budget_reached") and reviews:
                return {
                    "ok": True,
                    "sources_used": sources,
                    "reviews": reviews,
                    "budget_reached": True,
                    "budget_notice": stop_res.get("error", ""),
                }
            return stop_res
    return {"ok": True, "sources_used": sources, "reviews": reviews}


def inspect_website_and_tech_from_html(domain_or_url: str) -> dict[str, Any]:
    """Deterministic HTML inspection (delegates to the analyzer with this module's fetcher)."""
    return analyze_site(domain_or_url, fetcher=fetch_html_page)
