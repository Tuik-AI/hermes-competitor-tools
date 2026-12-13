"""Competitor records stored under a user's active focus brand."""

from __future__ import annotations

from typing import Any

from .comp_store import (
    _is_same_brand,
    _match_brand,
    _match_entity,
    _normalize_domain,
    _public_brand_summary,
    _reassign_slots,
    _slugify,
    _state_lock,
    _utc_now,
    load_state,
    resolve_active_brand,
    save_state,
)

_VALID_CATEGORIES = {"direct", "indirect"}


def _match_competitor(competitors: list[dict[str, Any]], ref: str, *, allow_fuzzy: bool = True) -> dict[str, Any] | None:
    ref_str = (ref or "").strip()
    if not ref_str:
        return None
    return _match_entity(competitors, ref_str, allow_fuzzy=allow_fuzzy)


def _target_brand(
    brand_ref: str,
) -> tuple[tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]] | None, dict[str, Any] | None]:
    """Resolve the active brand record, returning ``((state, brands, target), None)`` on success."""
    resolved = resolve_active_brand(brand_ref)
    if not resolved.get("ok"):
        return None, resolved
    state = load_state()
    brands = _reassign_slots(state.get("brands") or [])
    target = _match_brand(brands, resolved["brand"]["id"])
    if target is None:
        return None, {
            "ok": False,
            "error_code": "brand_not_found",
            "message": "That saved brand is no longer available. Ask the user to pick a focus brand again.",
        }
    return (state, brands, target), None


def _competitor_summary(comp: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": comp["id"],
        "name": comp["name"],
        "domain": comp.get("domain", ""),
        "category": comp.get("category", "direct"),
        "linkedin_url": comp.get("linkedin_url", ""),
        "x_handle": comp.get("x_handle", ""),
    }


def _new_competitor(
    name: str,
    domain: str,
    linkedin_url: str,
    x_handle: str,
    category: str,
    notes: str,
) -> dict[str, Any]:
    return {
        "id": _slugify(name, prefix="comp"),
        "name": name,
        "domain": domain,
        "linkedin_url": linkedin_url.strip(),
        "x_handle": x_handle.strip().lstrip("@"),
        "category": category,
        "notes": notes.strip(),
        "intel": {},
        "created_at": _utc_now(),
        "updated_at": _utc_now(),
    }


def _apply_competitor_fields(
    comp: dict[str, Any],
    *,
    domain: str,
    linkedin_url: str,
    x_handle: str,
    category: str | None,
    notes: str,
) -> None:
    if domain:
        comp["domain"] = domain
    if linkedin_url.strip():
        comp["linkedin_url"] = linkedin_url.strip()
    if x_handle.strip():
        comp["x_handle"] = x_handle.strip().lstrip("@")
    if category:
        comp["category"] = category
    if notes.strip():
        comp["notes"] = notes.strip()
    comp["updated_at"] = _utc_now()


def _clean_category(category: str) -> str:
    clean = (category or "").strip().lower()
    return clean if clean in _VALID_CATEGORIES else "direct"


def _self_competitor_error(brand: dict[str, Any]) -> dict[str, Any]:
    return {
        "ok": False,
        "error_code": "cannot_add_self_as_competitor",
        "message": f"'{brand.get('name')}' is your active focus brand and cannot be tracked as its own competitor.",
    }


def add_or_update_competitor(
    name: str,
    domain: str = "",
    linkedin_url: str = "",
    x_handle: str = "",
    category: str = "direct",
    notes: str = "",
    brand_ref: str = "",
) -> dict[str, Any]:
    with _state_lock():
        resolved, error = _target_brand(brand_ref)
        if resolved is None:
            return error or {}
        state, brands, target_brand = resolved

        clean_dom = _normalize_domain(domain)
        clean_name = (name or "").strip() or (clean_dom.split(".")[0].capitalize() if clean_dom else "")
        if not clean_name:
            return {
                "ok": False,
                "error_code": "missing_competitor_name",
                "message": "Please provide the competitor's name or domain.",
            }
        if _is_same_brand(target_brand, clean_name, clean_dom):
            return _self_competitor_error(target_brand)

        comps: list[dict[str, Any]] = target_brand.setdefault("competitors", [])
        existing = (
            _match_competitor(comps, clean_name, allow_fuzzy=False)
            or (_match_competitor(comps, clean_dom, allow_fuzzy=False) if clean_dom else None)
            or next((c for c in comps if _is_same_brand(c, clean_name, clean_dom)), None)
        )
        category_value = _clean_category(category)

        if existing:
            _apply_competitor_fields(
                existing,
                domain=clean_dom,
                linkedin_url=linkedin_url,
                x_handle=x_handle,
                category=category_value if category else None,
                notes=notes,
            )
            comp_obj = existing
            action = "updated_competitor"
        else:
            comp_obj = _new_competitor(clean_name, clean_dom, linkedin_url, x_handle, category_value, notes)
            comps.append(comp_obj)
            action = "added_competitor"

        state["brands"] = brands
        save_state(state)
        return {
            "ok": True,
            "action": action,
            "active_brand": _public_brand_summary(target_brand, state.get("active_brand_id")),
            "competitor": _competitor_summary(comp_obj),
        }


def remove_competitor(competitor_ref: str, brand_ref: str = "") -> dict[str, Any]:
    with _state_lock():
        resolved, error = _target_brand(brand_ref)
        if resolved is None:
            return error or {}
        state, brands, target_brand = resolved

        comps: list[dict[str, Any]] = target_brand.get("competitors") or []
        matched = _match_competitor(comps, competitor_ref)
        if not matched:
            return {
                "ok": False,
                "error_code": "competitor_not_found",
                "message": f"No competitor matching '{competitor_ref}' is saved under {target_brand['name']}.",
            }

        target_brand["competitors"] = [c for c in comps if c.get("id") != matched.get("id")]
        state["brands"] = brands
        save_state(state)
        return {
            "ok": True,
            "action": "removed_competitor",
            "removed_competitor": matched["name"],
            "active_brand": _public_brand_summary(target_brand, state.get("active_brand_id")),
        }


def save_competitor_intel(
    competitor_name_or_domain: str,
    section: str,
    payload: dict[str, Any],
    brand_ref: str = "",
) -> dict[str, Any]:
    """Attach a structured intel section (``website``, ``reviews``, ``swot``, ...) to a competitor."""
    with _state_lock():
        resolved, error = _target_brand(brand_ref)
        if resolved is None:
            return error or {}
        state, brands, target_brand = resolved

        dom_guess = _normalize_domain(competitor_name_or_domain) if "." in competitor_name_or_domain else ""
        if _is_same_brand(target_brand, competitor_name_or_domain, dom_guess):
            return _self_competitor_error(target_brand)

        comps: list[dict[str, Any]] = target_brand.setdefault("competitors", [])
        comp = _match_competitor(comps, competitor_name_or_domain)
        if not comp:
            comp = _new_competitor(
                competitor_name_or_domain.strip(),
                dom_guess,
                "",
                "",
                "direct",
                "",
            )
            comps.append(comp)

        intel = comp.setdefault("intel", {})
        intel[section] = {"data": payload, "updated_at": _utc_now()}
        comp["updated_at"] = _utc_now()
        state["brands"] = brands
        save_state(state, record_undo=False)
        return {
            "ok": True,
            "active_brand": target_brand["name"],
            "competitor": comp["name"],
            "section": section,
        }


def get_competitor_intel(competitor_ref: str = "", brand_ref: str = "") -> dict[str, Any]:
    resolved = resolve_active_brand(brand_ref)
    if not resolved.get("ok"):
        return resolved
    brand = resolved["brand"]
    comps = brand.get("competitors") or []
    if competitor_ref:
        comp = _match_competitor(comps, competitor_ref)
        if not comp:
            return {
                "ok": False,
                "error_code": "competitor_not_found",
                "message": f"Competitor '{competitor_ref}' not found under {brand['name']}.",
            }
        return {
            "ok": True,
            "active_brand": _public_brand_summary(brand, brand["id"]),
            "competitor": comp,
        }
    return {
        "ok": True,
        "active_brand": _public_brand_summary(brand, brand["id"]),
        "competitors": comps,
    }
