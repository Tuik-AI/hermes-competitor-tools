"""treg.to review retrieval across Trustpilot, ProductHunt and Google Maps."""

from __future__ import annotations

from typing import Any

from .comp_http_utils import sanitize_untrusted_text
from .comp_treg_client import _first, _unwrap_items, call_treg


def _review(platform: str, item: dict[str, Any], *, default_rating: Any = None) -> dict[str, Any]:
    return {
        "platform": platform,
        "rating": _first(item, "rating", "stars", "score", default=default_rating),
        "title": sanitize_untrusted_text(str(_first(item, "title")), 200),
        "text": sanitize_untrusted_text(str(_first(item, "text", "content", "review", "snippet")), 700),
        "author": _first(item, "author", "reviewer", "user"),
        "date": _first(item, "date", "created_at"),
    }


def _trustpilot(domain: str, limit: int, reviews: list[dict[str, Any]], sources: list[str]) -> dict[str, Any] | None:
    if not domain:
        return None
    res = call_treg("crawl4ai.trustpilot.business.reviews", {"domain": domain, "limit": limit})
    if res.get("credits_exhausted") or res.get("budget_reached"):
        return res
    if res.get("ok"):
        sources.append("crawl4ai.trustpilot.business.reviews")
        reviews.extend(_review("trustpilot", item) for item in _unwrap_items(res.get("data")))
    return None


def _producthunt(company_name: str, reviews: list[dict[str, Any]], sources: list[str]) -> dict[str, Any] | None:
    if not company_name:
        return None
    slug = company_name.strip().lower().replace(" ", "-")
    res = call_treg("crawl4ai.producthunt.product.detail", {"slug": slug})
    if res.get("credits_exhausted") or res.get("budget_reached"):
        return res
    if not res.get("ok"):
        return None
    sources.append("crawl4ai.producthunt.product.detail")
    for item in _unwrap_items(res.get("data")):
        # ProductHunt comments are unrated unless an explicit rating field is present; never force 5★.
        review = _review("producthunt", item, default_rating=None)
        review["title"] = review["title"] or "ProductHunt Launch Feedback"
        reviews.append(review)
    return None


def _google_maps(company_name: str, limit: int, reviews: list[dict[str, Any]], sources: list[str]) -> dict[str, Any] | None:
    if not company_name:
        return None
    res = call_treg("treg.google.maps.reviews", {"query": company_name, "limit": limit})
    if res.get("credits_exhausted") or res.get("budget_reached"):
        return res
    if not res.get("ok"):
        return None
    sources.append("treg.google.maps.reviews")
    reviews.extend(_review("google_maps", item) for item in _unwrap_items(res.get("data")))
    return None


def fetch_reviews_via_treg(company_name: str, domain: str = "", limit: int = 10) -> dict[str, Any]:
    reviews: list[dict[str, Any]] = []
    sources_used: list[str] = []
    for step in (
        lambda: _trustpilot(domain, limit, reviews, sources_used),
        lambda: _producthunt(company_name, reviews, sources_used),
        lambda: _google_maps(company_name, limit, reviews, sources_used),
    ):
        stop_res = step()
        if stop_res:
            if stop_res.get("budget_reached") and reviews:
                return {
                    "ok": True,
                    "sources_used": sources_used,
                    "reviews": reviews,
                    "budget_reached": True,
                    "budget_notice": stop_res.get("error", ""),
                }
            return stop_res
    return {"ok": True, "sources_used": sources_used, "reviews": reviews}
