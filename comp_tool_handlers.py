"""Tool handler implementations for competitor-analysis-agent."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable
from typing import Any

from .comp_context_dev_client import (
    fetch_reviews_context_dev,
    fetch_styleguide_context_dev,
    inspect_website_and_tech_from_html,
    map_domain_urls_context_dev,
    retrieve_brand_context_dev,
    search_companies_context_dev,
)
from .comp_http_utils import scrub_payload
from .comp_matrix_plotter import render_positioning_matrix
from .comp_store import (
    _is_same_brand,
    _normalize_domain,
    add_or_update_brand,
    add_or_update_competitor,
    get_competitor_intel,
    get_overview,
    remove_brand,
    remove_competitor,
    resolve_active_brand,
    save_competitor_intel,
    set_active_brand,
    undo_last_change,
)
from .comp_treg_client import (
    enrich_company_via_treg,
    extract_technographics_via_treg,
    fetch_reviews_via_treg,
    fetch_social_and_channels_via_treg,
    find_similar_via_treg,
)


def _json_out(data: dict[str, Any]) -> str:
    return json.dumps(scrub_payload(data), indent=2, ensure_ascii=False)


def _brand_ref(args: dict[str, Any]) -> str:
    return str(args.get("brand_name") or args.get("brand_domain") or args.get("replace_slot") or "")


def _brand_get(_args: dict[str, Any]) -> dict[str, Any]:
    return get_overview()


def _brand_set_focus(args: dict[str, Any]) -> dict[str, Any]:
    return set_active_brand(_brand_ref(args))


def _brand_add(args: dict[str, Any]) -> dict[str, Any]:
    return add_or_update_brand(
        name=str(args.get("brand_name") or ""),
        domain=str(args.get("brand_domain") or ""),
        description=str(args.get("description") or ""),
        icp=str(args.get("icp") or ""),
        linkedin_url=str(args.get("linkedin_url") or ""),
        x_handle=str(args.get("x_handle") or ""),
        replace_slot=args.get("replace_slot"),
        set_focus=bool(args.get("set_focus", True)),
    )


def _brand_remove(args: dict[str, Any]) -> dict[str, Any]:
    return remove_brand(_brand_ref(args))


def _competitor_ref(args: dict[str, Any]) -> str:
    return str(args.get("competitor_name") or args.get("competitor_domain") or "")


def _brand_add_competitor(args: dict[str, Any]) -> dict[str, Any]:
    return add_or_update_competitor(
        name=str(args.get("competitor_name") or ""),
        domain=str(args.get("competitor_domain") or ""),
        linkedin_url=str(args.get("linkedin_url") or ""),
        x_handle=str(args.get("x_handle") or ""),
        category=str(args.get("category") or "direct"),
        brand_ref=str(args.get("brand_name") or ""),
    )


def _brand_remove_competitor(args: dict[str, Any]) -> dict[str, Any]:
    return remove_competitor(competitor_ref=_competitor_ref(args), brand_ref=str(args.get("brand_name") or ""))


def _brand_get_intel(args: dict[str, Any]) -> dict[str, Any]:
    return get_competitor_intel(competitor_ref=_competitor_ref(args), brand_ref=str(args.get("brand_name") or ""))


_BRAND_ACTIONS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "get": _brand_get,
    "set_focus": _brand_set_focus,
    "add_brand": _brand_add,
    "remove_brand": _brand_remove,
    "add_competitor": _brand_add_competitor,
    "remove_competitor": _brand_remove_competitor,
    "get_intel": _brand_get_intel,
    "undo": lambda _args: undo_last_change(),
}


def handle_brand_focus(args: dict[str, Any], **_: Any) -> str:
    action = str(args.get("action") or "get").strip()
    handler = _BRAND_ACTIONS.get(action)
    if handler is None:
        return _json_out({"ok": False, "error": f"Unknown action '{action}'."})
    return _json_out(handler(args))


def _merge_candidates(active_brand: dict[str, Any], sources: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in sources:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        domain = _normalize_domain(str(item.get("domain") or ""))
        if _is_same_brand(active_brand, name, domain):
            continue
        key = domain or name.lower()
        if key and key not in seen:
            seen.add(key)
            merged.append(item)
    return merged[:limit]


def _enrich_competitor(comp_dom: str, comp_name: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
    enrichment: dict[str, Any] = {}
    treg_enrich = enrich_company_via_treg(domain=comp_dom, company_name=comp_name)
    if treg_enrich.get("credits_exhausted"):
        return enrichment, treg_enrich
    if treg_enrich.get("budget_reached") and not treg_enrich.get("ok"):
        return enrichment, treg_enrich
    enrichment["company_structure"] = treg_enrich.get("company_structure") or {}
    if treg_enrich.get("budget_reached"):
        return enrichment, {"budget_reached": True, "error": treg_enrich.get("budget_notice", "")}
    if comp_dom:
        ctx_brand = retrieve_brand_context_dev(comp_dom)
        if ctx_brand.get("credits_exhausted"):
            return enrichment, ctx_brand
        if ctx_brand.get("budget_reached"):
            return enrichment, ctx_brand
        if ctx_brand.get("ok"):
            enrichment["brand_identity"] = ctx_brand.get("brand")
    return enrichment, None


def _save_enriched(active_brand: dict[str, Any], comp_dom: str, comp_name: str, enrichment: dict[str, Any]) -> None:
    structure = enrichment.get("company_structure") or {}
    save_name = comp_name or structure.get("name") or comp_dom
    save_dom = comp_dom or structure.get("domain") or ""
    if _is_same_brand(active_brand, save_name, save_dom):
        return
    add_or_update_competitor(
        name=save_name,
        domain=save_dom,
        linkedin_url=str(structure.get("linkedin_url") or ""),
        x_handle=str(structure.get("x_handle") or ""),
    )
    save_competitor_intel(comp_name or comp_dom, "structure", enrichment)


def _budget_notice_text(res: dict[str, Any]) -> str:
    return str(res.get("budget_notice") or res.get("error") or "")


def _discover_raw_candidates(
    seed_domain: str,
    seed_query: str,
    limit: int,
) -> tuple[list[dict[str, Any]], str, dict[str, Any] | None]:
    treg_sim = find_similar_via_treg(domain=seed_domain, query=seed_query, limit=limit)
    if treg_sim.get("credits_exhausted") or (treg_sim.get("budget_reached") and not treg_sim.get("ok")):
        return [], "", treg_sim
    budget_notice = _budget_notice_text(treg_sim) if treg_sim.get("budget_reached") else ""
    treg_cands = treg_sim.get("candidates") or []
    if budget_notice:
        return treg_cands, budget_notice, None

    ctx_sim = search_companies_context_dev(query=seed_query or f"companies similar to {seed_domain}", limit=limit)
    if ctx_sim.get("credits_exhausted"):
        return [], "", ctx_sim
    if ctx_sim.get("budget_reached"):
        if not treg_cands:
            return [], "", ctx_sim
        budget_notice = _budget_notice_text(ctx_sim)
    return treg_cands + (ctx_sim.get("candidates") or []), budget_notice, None


def _discover_enrichment(
    active_brand: dict[str, Any],
    comp_dom: str,
    comp_name: str,
    has_candidates: bool,
    auto_save: bool,
) -> tuple[dict[str, Any], str, dict[str, Any] | None]:
    enrichment, stop_res = _enrich_competitor(comp_dom, comp_name)
    budget_notice = ""
    if stop_res is not None:
        if stop_res.get("credits_exhausted"):
            return {}, "", stop_res
        if stop_res.get("budget_reached"):
            if not has_candidates and not enrichment.get("company_structure"):
                return {}, "", stop_res
            budget_notice = _budget_notice_text(stop_res)
    if enrichment and auto_save:
        _save_enriched(active_brand, comp_dom, comp_name, enrichment)
    return enrichment, budget_notice, None


def handle_discover(args: dict[str, Any], **_: Any) -> str:
    resolved = resolve_active_brand()
    if not resolved.get("ok"):
        return _json_out(resolved)

    active_brand = resolved["brand"]
    comp_dom = _normalize_domain(str(args.get("competitor_domain") or ""))
    comp_name = str(args.get("competitor_name") or "").strip()
    limit = max(3, min(15, int(args.get("limit") or 8)))
    seed_domain = comp_dom or _normalize_domain(active_brand.get("domain", ""))
    seed_query = (
        str(args.get("query") or "").strip()
        or active_brand.get("description")
        or active_brand.get("name")
        or ""
    )

    raw_candidates, budget_notice, early = _discover_raw_candidates(seed_domain, seed_query, limit)
    if early is not None:
        return _json_out(early)
    candidates = _merge_candidates(active_brand, raw_candidates, limit)

    enrichment: dict[str, Any] = {}
    if (comp_dom or comp_name) and not budget_notice:
        enrichment, enrich_notice, early_enrich = _discover_enrichment(
            active_brand, comp_dom, comp_name, bool(candidates), bool(args.get("auto_save_top", True))
        )
        if early_enrich is not None:
            return _json_out(early_enrich)
        budget_notice = enrich_notice

    payload: dict[str, Any] = {
        "ok": True,
        "active_brand": resolved["summary"],
        "discovered_competitors": candidates,
        "enriched_competitor": enrichment or None,
    }
    if budget_notice:
        payload["budget_reached"] = True
        payload["budget_notice"] = budget_notice
    return _json_out(payload)


def _homepage_payload(home_inspect: dict[str, Any], discovered_urls: dict[str, str]) -> dict[str, Any]:
    return {
        "title": home_inspect.get("title", ""),
        "meta_description": home_inspect.get("meta_description", ""),
        "headings": home_inspect.get("headings", []),
        "copy_blocks": home_inspect.get("copy_blocks", []),
        "calls_to_action": home_inspect.get("calls_to_action", []),
        "cited_metrics_and_proof": home_inspect.get("cited_metrics_and_proof", []),
        "discovered_key_urls": discovered_urls,
    }


def _pricing_payload(comp_dom: str, discovered_urls: dict[str, str]) -> dict[str, Any] | None:
    pricing_url = discovered_urls.get("pricing") or f"https://{comp_dom}/pricing"
    pricing_inspect = inspect_website_and_tech_from_html(pricing_url)
    if not pricing_inspect.get("ok"):
        return None
    return {
        "url": pricing_inspect.get("url"),
        "title": pricing_inspect.get("title"),
        "headings": pricing_inspect.get("headings", [])[:15],
        "pricing_copy_blocks": pricing_inspect.get("copy_blocks", [])[:20],
        "calls_to_action": pricing_inspect.get("calls_to_action", []),
    }


def _run_paid_section_call(
    call: Callable[[], dict[str, Any]],
    budget_notice: str,
) -> tuple[dict[str, Any], str, dict[str, Any] | None]:
    if budget_notice:
        return {}, budget_notice, None
    res = call()
    if res.get("credits_exhausted"):
        return {}, "", res
    if res.get("budget_reached"):
        return res, str(res.get("error") or ""), None
    return res, "", None


def _populate_value_prop_section(
    result: dict[str, Any],
    comp_dom: str,
    home_inspect: dict[str, Any],
    discovered_urls: dict[str, str],
    budget_notice: str,
) -> tuple[str, dict[str, Any] | None]:
    result["homepage_analysis"] = _homepage_payload(home_inspect, discovered_urls)
    pricing = _pricing_payload(comp_dom, discovered_urls)
    if pricing:
        result["pricing_page_analysis"] = pricing
    sitemap, budget_notice, early = _run_paid_section_call(
        lambda: map_domain_urls_context_dev(comp_dom), budget_notice
    )
    if early is not None:
        return "", early
    if sitemap.get("ok"):
        result["sitemap_urls"] = sitemap.get("data")
    return budget_notice, None


def _populate_technographics_section(
    result: dict[str, Any],
    comp_dom: str,
    home_inspect: dict[str, Any],
    budget_notice: str,
) -> tuple[str, dict[str, Any] | None]:
    treg_tech, budget_notice, early = _run_paid_section_call(
        lambda: extract_technographics_via_treg(comp_dom), budget_notice
    )
    if early is not None:
        return "", early
    result["technographics"] = {
        "html_detected_stack": home_inspect.get("detected_technologies", []),
        "treg_technographics": treg_tech.get("technologies", []) if treg_tech.get("ok") else [],
    }
    return budget_notice, None


def _populate_brand_journey_section(
    result: dict[str, Any],
    comp_dom: str,
    home_inspect: dict[str, Any],
    discovered_urls: dict[str, str],
    budget_notice: str,
) -> tuple[str, dict[str, Any] | None]:
    brand_res, budget_notice, early = _run_paid_section_call(
        lambda: retrieve_brand_context_dev(comp_dom), budget_notice
    )
    if early is not None:
        return "", early
    style_res, budget_notice, early = _run_paid_section_call(
        lambda: fetch_styleguide_context_dev(comp_dom), budget_notice
    )
    if early is not None:
        return "", early
    result["brand_identity_and_journey"] = {
        "brand_hex_colors": home_inspect.get("brand_hex_colors", []),
        "primary_ctas": home_inspect.get("calls_to_action", []),
        "key_journey_urls": discovered_urls,
        "context_dev_brand": brand_res.get("brand") if brand_res.get("ok") else None,
        "context_dev_styleguide": style_res.get("data") if style_res.get("ok") else None,
    }
    return budget_notice, None


def handle_analyze_website(args: dict[str, Any], **_: Any) -> str:
    resolved = resolve_active_brand()
    if not resolved.get("ok"):
        return _json_out(resolved)

    comp_dom = _normalize_domain(str(args.get("competitor_domain") or ""))
    comp_name = str(args.get("competitor_name") or comp_dom).strip()
    mode = str(args.get("mode") or "all").strip()
    if not comp_dom:
        return _json_out({"ok": False, "error": "Please provide a valid competitor_domain."})

    result: dict[str, Any] = {
        "ok": True,
        "active_brand": resolved["summary"],
        "competitor_name": comp_name,
        "competitor_domain": comp_dom,
        "mode": mode,
    }
    home_inspect = inspect_website_and_tech_from_html(comp_dom)
    discovered_urls = (home_inspect.get("discovered_key_urls") or {}) if home_inspect.get("ok") else {}
    budget_notice = ""

    if mode in ("all", "value_prop_and_pricing", "brand_and_journey"):
        budget_notice, early = _populate_value_prop_section(
            result, comp_dom, home_inspect, discovered_urls, budget_notice
        )
        if early is not None:
            return _json_out(early)

    if mode in ("all", "technographics"):
        budget_notice, early = _populate_technographics_section(result, comp_dom, home_inspect, budget_notice)
        if early is not None:
            return _json_out(early)

    if mode in ("all", "brand_and_journey"):
        budget_notice, early = _populate_brand_journey_section(
            result, comp_dom, home_inspect, discovered_urls, budget_notice
        )
        if early is not None:
            return _json_out(early)

    if budget_notice:
        result["budget_reached"] = True
        result["budget_notice"] = budget_notice

    if _is_same_brand(resolved["brand"], comp_name, comp_dom):
        result["is_focus_brand"] = True
    else:
        add_or_update_competitor(name=comp_name, domain=comp_dom)
        save_competitor_intel(comp_name or comp_dom, "website", result)
    return _json_out(result)


def _saved_handles(brand: dict[str, Any], comp_name: str, comp_dom: str) -> tuple[str, str, str]:
    """Fill omitted social handles/domain from the stored competitor record."""
    for comp in brand.get("competitors") or []:
        same_name = comp.get("name", "").lower() == comp_name.lower()
        if same_name or (comp_dom and comp.get("domain") == comp_dom):
            return (
                comp_dom or comp.get("domain", ""),
                comp.get("linkedin_url", ""),
                comp.get("x_handle", ""),
            )
    return comp_dom, "", ""


def handle_social_and_channels(args: dict[str, Any], **_: Any) -> str:
    resolved = resolve_active_brand()
    if not resolved.get("ok"):
        return _json_out(resolved)

    comp_name = str(args.get("competitor_name") or "").strip()
    comp_dom = _normalize_domain(str(args.get("competitor_domain") or ""))
    li_url = str(args.get("linkedin_url") or "").strip()
    x_handle = str(args.get("x_handle") or "").strip().lstrip("@")
    limit = max(3, min(15, int(args.get("limit") or 8)))

    saved_dom, saved_li, saved_x = _saved_handles(resolved["brand"], comp_name, comp_dom)
    comp_dom = comp_dom or saved_dom
    li_url = li_url or saved_li
    x_handle = x_handle or saved_x

    res = fetch_social_and_channels_via_treg(
        company_name=comp_name,
        domain=comp_dom,
        linkedin_url=li_url,
        x_handle=x_handle,
        limit=limit,
        include_channels=True,
    )
    if res.get("credits_exhausted"):
        return _json_out(res)
    if res.get("budget_reached") and not res.get("ok"):
        return _json_out(res)

    payload: dict[str, Any] = {
        "ok": True,
        "active_brand": resolved["summary"],
        "competitor_name": comp_name,
        "competitor_domain": comp_dom,
        "sources_used": res.get("sources_used", []),
        "linkedin_posts_ranked": res.get("linkedin_posts", []),
        "x_posts_ranked": res.get("x_posts", []),
        "marketing_channels_and_ads": res.get("marketing_channels", {}),
    }
    if res.get("budget_reached"):
        payload["budget_reached"] = True
        payload["budget_notice"] = str(res.get("budget_notice") or res.get("error") or "")
    if _is_same_brand(resolved["brand"], comp_name, comp_dom):
        payload["is_focus_brand"] = True
    else:
        add_or_update_competitor(name=comp_name, domain=comp_dom, linkedin_url=li_url, x_handle=x_handle)
        save_competitor_intel(comp_name, "social_and_channels", payload)
    return _json_out(payload)


def _parse_rating(raw: Any) -> float | None:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        score = float(raw)
        return None if math.isnan(score) or math.isinf(score) else score
    text = str(raw).strip()
    if not text:
        return None
    try:
        score = float(text)
    except ValueError:
        match = re.match(r"^(\d+(?:\.\d+)?)", text)
        if not match:
            return None
        score = float(match.group(1))
    return None if math.isnan(score) or math.isinf(score) else score


def _split_reviews(reviews: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    positive: list[dict[str, Any]] = []
    negative: list[dict[str, Any]] = []
    unrated: list[dict[str, Any]] = []
    for review in reviews:
        score = _parse_rating(review.get("rating"))
        if score is None:
            unrated.append(review)
        elif score >= 4.0:
            positive.append(review)
        else:
            negative.append(review)
    return positive, negative, unrated


def _collect_review_sources(
    comp_name: str,
    comp_dom: str,
    g2_slug: str,
) -> tuple[dict[str, Any], dict[str, Any], str, dict[str, Any] | None]:
    ctx_rev = fetch_reviews_context_dev(company_name=comp_name, domain=comp_dom, g2_slug=g2_slug)
    if ctx_rev.get("credits_exhausted") or (ctx_rev.get("budget_reached") and not ctx_rev.get("ok")):
        return {}, {}, "", ctx_rev
    budget_notice = _budget_notice_text(ctx_rev) if ctx_rev.get("budget_reached") else ""
    if budget_notice:
        return ctx_rev, {}, budget_notice, None

    treg_rev = fetch_reviews_via_treg(company_name=comp_name, domain=comp_dom)
    if treg_rev.get("credits_exhausted"):
        return {}, {}, "", treg_rev
    if treg_rev.get("budget_reached"):
        if not (ctx_rev.get("reviews") or []) and not treg_rev.get("ok"):
            return {}, {}, "", treg_rev
        budget_notice = _budget_notice_text(treg_rev)
    return ctx_rev, treg_rev, budget_notice, None


def handle_fetch_reviews(args: dict[str, Any], **_: Any) -> str:
    resolved = resolve_active_brand()
    if not resolved.get("ok"):
        return _json_out(resolved)

    comp_name = str(args.get("competitor_name") or "").strip()
    comp_dom = _normalize_domain(str(args.get("competitor_domain") or ""))
    g2_slug = str(args.get("g2_slug") or "").strip()
    saved_dom, _, _ = _saved_handles(resolved["brand"], comp_name, comp_dom)
    comp_dom = comp_dom or saved_dom

    ctx_rev, treg_rev, budget_notice, early = _collect_review_sources(comp_name, comp_dom, g2_slug)
    if early is not None:
        return _json_out(early)

    all_reviews = (ctx_rev.get("reviews") or []) + (treg_rev.get("reviews") or [])
    positive, negative, unrated = _split_reviews(all_reviews)
    payload: dict[str, Any] = {
        "ok": True,
        "active_brand": resolved["summary"],
        "competitor_name": comp_name,
        "competitor_domain": comp_dom,
        "sources_used": (ctx_rev.get("sources_used") or []) + (treg_rev.get("sources_used") or []),
        "total_reviews_collected": len(all_reviews),
        "good_reviews_4_to_5_stars": positive[:15],
        "bad_reviews_1_to_3_stars": negative[:15],
        "community_discussions": unrated[:10],
    }
    if budget_notice:
        payload["budget_reached"] = True
        payload["budget_notice"] = budget_notice
    if _is_same_brand(resolved["brand"], comp_name, comp_dom):
        payload["is_focus_brand"] = True
    else:
        add_or_update_competitor(name=comp_name, domain=comp_dom)
        save_competitor_intel(comp_name, "reviews", payload)
    return _json_out(payload)


def handle_render_matrix(args: dict[str, Any], **_: Any) -> str:
    resolved = resolve_active_brand()
    if not resolved.get("ok"):
        return _json_out(resolved)
    active_brand = resolved["brand"]
    filtered_comps = [
        comp
        for comp in (args.get("competitors") or [])
        if isinstance(comp, dict) and not _is_same_brand(active_brand, str(comp.get("name") or ""), str(comp.get("domain") or ""))
    ]
    res = render_positioning_matrix(
        active_brand_name=active_brand["name"],
        active_brand_x=float(args.get("active_brand_x", 75)),
        active_brand_y=float(args.get("active_brand_y", 75)),
        competitors=filtered_comps,
        x_axis_label=str(args.get("x_axis_label") or "Ease of Use & Speed →"),
        y_axis_label=str(args.get("y_axis_label") or "Product Depth & Power →"),
        title=str(args.get("title") or ""),
    )
    return _json_out(res)
