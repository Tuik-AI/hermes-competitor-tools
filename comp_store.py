"""Persistent brand store for competitor-analysis-agent.

Enforces up to 3 user-owned brands (slots 1-3), an explicit active focus brand, and an
undo history. Competitor records live in :mod:`comp_competitors` and are re-exported here.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import threading
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

try:
    import fcntl as _fcntl
except ImportError:  # pragma: no cover - Windows fallback
    _fcntl = None

from .comp_http_utils import atomic_write_json, get_data_dir

MAX_BRANDS = 3
MAX_UNDO_HISTORY = 5
MAX_UNDO_STACK_BYTES = 65_536

_THREAD_LOCK = threading.RLock()
_LOCK_STATE = threading.local()


@contextlib.contextmanager
def _state_lock(path: Path | None = None):
    """Re-entrant cross-thread and (on POSIX) cross-process exclusive lock around brands_state.json."""
    target = path or _state_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    lock_path = target.with_name(f"{target.name}.lock")
    with _THREAD_LOCK:
        depth = getattr(_LOCK_STATE, "depth", 0)
        if depth > 0:
            _LOCK_STATE.depth = depth + 1
            try:
                yield
            finally:
                _LOCK_STATE.depth = depth
            return
        if _fcntl is None:
            _LOCK_STATE.depth = 1
            try:
                yield
            finally:
                _LOCK_STATE.depth = 0
            return
        with lock_path.open("a+", encoding="utf-8") as fh:
            _fcntl.flock(fh.fileno(), _fcntl.LOCK_EX)
            _LOCK_STATE.depth = 1
            try:
                yield
            finally:
                _LOCK_STATE.depth = 0
                with contextlib.suppress(Exception):
                    _fcntl.flock(fh.fileno(), _fcntl.LOCK_UN)


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _slugify(value: str, prefix: str = "item") -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", (value or "").strip().lower()).strip("_")
    return f"{prefix}_{cleaned[:32]}" if cleaned else f"{prefix}_unnamed"


def _normalize_domain(raw: str) -> str:
    val = (raw or "").strip().lower()
    if not val:
        return ""
    val = re.sub(r"^https?://", "", val)
    val = val.split("/", 1)[0].split("?", 1)[0].strip()
    if val.startswith("www."):
        val = val[4:]
    return val


def _norm_brand_key(raw: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (raw or "").strip().lower())


def _same_brand_stem(b_dom: str, c_dom: str, b_name: str, c_name: str) -> bool:
    """Brand-name / domain-stem equivalence, only when the two domains don't contradict."""
    if b_dom and c_dom and b_dom != c_dom:
        return False
    b_stem = _norm_brand_key(b_dom.split(".", 1)[0]) if b_dom else ""
    c_stem = _norm_brand_key(c_dom.split(".", 1)[0]) if c_dom else ""
    return bool((b_stem and c_name and b_stem == c_name) or (b_name and c_stem and b_name == c_stem))


def _is_same_brand(brand: dict[str, Any] | None, name: str = "", domain: str = "") -> bool:
    if not isinstance(brand, dict):
        return False
    b_dom = _normalize_domain(str(brand.get("domain") or ""))
    c_dom = _normalize_domain(domain)
    if not c_dom and "." in (name or "").strip():
        c_dom = _normalize_domain(name)
    if b_dom and c_dom and b_dom == c_dom:
        return True
    b_name = _norm_brand_key(str(brand.get("name") or ""))
    c_name = _norm_brand_key(name)
    if b_name and c_name and b_name == c_name:
        return True
    return _same_brand_stem(b_dom, c_dom, b_name, c_name)


def _default_state() -> dict[str, Any]:
    return {
        "active_brand_id": None,
        "brands": [],
        "undo_stack": [],
        "updated_at": _utc_now(),
    }


def _state_path() -> Path:
    override = os.environ.get("COMPETITOR_AGENT_STATE_FILE", "").strip()
    return Path(override) if override else (get_data_dir() / "brands_state.json")


def _read_state_unlocked(path: Path) -> dict[str, Any]:
    if not path.exists():
        return _default_state()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return _default_state()
    if not isinstance(data, dict):
        return _default_state()
    data.setdefault("active_brand_id", None)
    data.setdefault("brands", [])
    data.setdefault("undo_stack", [])
    data.setdefault("updated_at", _utc_now())
    return data


def load_state() -> dict[str, Any]:
    path = _state_path()
    with _state_lock(path):
        return _read_state_unlocked(path)


def _strip_intel_from_snapshot(entry: dict[str, Any]) -> dict[str, Any]:
    compact_brands: list[dict[str, Any]] = []
    for brand in entry.get("brands") or []:
        if not isinstance(brand, dict):
            continue
        b_copy = dict(brand)
        comps = b_copy.get("competitors")
        if isinstance(comps, list):
            b_copy["competitors"] = [
                {k: v for k, v in c.items() if k != "intel"} if isinstance(c, dict) else c
                for c in comps
            ]
        compact_brands.append(b_copy)
    return {
        "active_brand_id": entry.get("active_brand_id"),
        "brands": compact_brands,
        "saved_at": entry.get("saved_at") or _utc_now(),
    }


def _trim_undo_stack(stack: list[dict[str, Any]]) -> list[dict[str, Any]]:
    trimmed = [dict(item) for item in stack[-MAX_UNDO_HISTORY:] if isinstance(item, dict)]
    if not trimmed:
        return []
    def serialized_len(items: list[Any]) -> int:
        return len(json.dumps(items, ensure_ascii=False).encode("utf-8"))
    if serialized_len(trimmed) <= MAX_UNDO_STACK_BYTES:
        return trimmed
    # First compact bulky cached competitor intel from oldest snapshots forward.
    for idx in range(len(trimmed)):
        trimmed[idx] = _strip_intel_from_snapshot(trimmed[idx])
        if serialized_len(trimmed) <= MAX_UNDO_STACK_BYTES:
            return trimmed
    # If still over budget, drop oldest snapshots while retaining at least the latest entry.
    while len(trimmed) > 1 and serialized_len(trimmed) > MAX_UNDO_STACK_BYTES:
        trimmed.pop(0)
    return trimmed


def _snapshot_previous(state: dict[str, Any], path: Path) -> None:
    try:
        prev = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return
    if not isinstance(prev, dict):
        return
    prev_brands = prev.get("brands", [])
    if prev.get("active_brand_id") == state.get("active_brand_id") and prev_brands == state.get("brands", []):
        state["undo_stack"] = _trim_undo_stack(list(state.get("undo_stack") or prev.get("undo_stack") or []))
        return
    undo_stack = list(state.get("undo_stack") or prev.get("undo_stack") or [])
    undo_stack.append(
        {
            "active_brand_id": prev.get("active_brand_id"),
            "brands": deepcopy(prev_brands),
            "saved_at": prev.get("updated_at") or _utc_now(),
        }
    )
    state["undo_stack"] = _trim_undo_stack(undo_stack)


def save_state(state: dict[str, Any], *, record_undo: bool = True) -> dict[str, Any]:
    path = _state_path()
    with _state_lock(path):
        if record_undo and path.exists():
            _snapshot_previous(state, path)
        else:
            state["undo_stack"] = _trim_undo_stack(list(state.get("undo_stack") or []))
        state["updated_at"] = _utc_now()
        atomic_write_json(path, state)
        return state


def _domains_contradict(a_dom: str, b_dom: str) -> bool:
    return bool(a_dom and b_dom and a_dom != b_dom)


def _word_boundary_match(needle: str, haystack: str) -> bool:
    return bool(needle and haystack and re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", haystack))


def _match_exact(items: list[dict[str, Any]], ref_low: str, ref_dom: str) -> dict[str, Any] | None:
    for item in items:
        if str(item.get("id", "")).lower() == ref_low:
            return item
        if str(item.get("name", "")).strip().lower() == ref_low:
            return item
        item_dom = _normalize_domain(str(item.get("domain", "")))
        if item_dom and ref_dom and item_dom == ref_dom:
            return item
    return None


def _match_norm_key(items: list[dict[str, Any]], ref_key: str, ref_dom: str) -> dict[str, Any] | None:
    if len(ref_key) < 2:
        return None
    for item in items:
        if _domains_contradict(_normalize_domain(str(item.get("domain", ""))), ref_dom):
            continue
        item_key = _norm_brand_key(str(item.get("name", "")))
        if item_key and item_key == ref_key:
            return item
    return None


def _match_fuzzy(items: list[dict[str, Any]], ref_low: str, ref_dom: str) -> dict[str, Any] | None:
    candidates: list[dict[str, Any]] = []
    for item in items:
        if _domains_contradict(_normalize_domain(str(item.get("domain", ""))), ref_dom):
            continue
        name_low = str(item.get("name", "")).strip().lower()
        if not name_low:
            continue
        if (len(ref_low) >= 4 and _word_boundary_match(ref_low, name_low)) or (
            len(name_low) >= 4 and _word_boundary_match(name_low, ref_low)
        ):
            candidates.append(item)
    return candidates[0] if len(candidates) == 1 else None


def _match_entity(items: list[dict[str, Any]], ref_str: str, *, allow_fuzzy: bool = True) -> dict[str, Any] | None:
    ref_low = ref_str.lower()
    ref_dom = _normalize_domain(ref_str) if "." in ref_str else ""
    matched = _match_exact(items, ref_low, ref_dom) or _match_norm_key(items, _norm_brand_key(ref_str), ref_dom)
    if matched is not None or not allow_fuzzy:
        return matched
    return _match_fuzzy(items, ref_low, ref_dom)


def _match_brand(brands: list[dict[str, Any]], ref: Any, *, allow_fuzzy: bool = True) -> dict[str, Any] | None:
    if ref is None:
        return None
    ref_str = str(ref).strip()
    if not ref_str:
        return None
    if ref_str in {"1", "2", "3"}:
        slot = int(ref_str)
        for brand in brands:
            if int(brand.get("slot", 0)) == slot:
                return brand
    return _match_entity(brands, ref_str, allow_fuzzy=allow_fuzzy)


def _reassign_slots(brands: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(brands, key=lambda x: int(x.get("slot", 99)))[:MAX_BRANDS]
    for idx, brand in enumerate(ordered, start=1):
        brand["slot"] = idx
    return ordered


def _public_brand_summary(brand: dict[str, Any], active_id: str | None) -> dict[str, Any]:
    comps = brand.get("competitors") or []
    return {
        "slot": brand.get("slot"),
        "id": brand.get("id"),
        "name": brand.get("name"),
        "domain": brand.get("domain", ""),
        "description": brand.get("description", ""),
        "icp": brand.get("icp", ""),
        "linkedin_url": brand.get("linkedin_url", ""),
        "x_handle": brand.get("x_handle", ""),
        "is_active_focus": bool(active_id and brand.get("id") == active_id),
        "competitor_count": len(comps),
        "competitors": [
            {
                "id": c.get("id"),
                "name": c.get("name"),
                "domain": c.get("domain", ""),
                "category": c.get("category", "direct"),
                "linkedin_url": c.get("linkedin_url", ""),
                "x_handle": c.get("x_handle", ""),
                "intel_sections": sorted((c.get("intel") or {}).keys()),
            }
            for c in comps
        ],
    }


def get_overview() -> dict[str, Any]:
    state = load_state()
    brands = _reassign_slots(state.get("brands") or [])
    active_id = state.get("active_brand_id")
    active_brand = _match_brand(brands, active_id) if active_id else None
    if not active_brand and active_id:
        active_id = None
    return {
        "ok": True,
        "max_brands": MAX_BRANDS,
        "brand_count": len(brands),
        "slots_remaining": max(0, MAX_BRANDS - len(brands)),
        "active_brand_id": active_id,
        "active_brand": _public_brand_summary(active_brand, active_id) if active_brand else None,
        "focus_explicitly_set": active_brand is not None,
        "brands": [_public_brand_summary(b, active_id) for b in brands],
        "updated_at": state.get("updated_at"),
    }


def _no_brands_error() -> dict[str, Any]:
    return {
        "ok": False,
        "error_code": "no_brands_configured",
        "message": (
            "No brands are saved yet. Ask the user for the first brand/company they want to "
            "analyze competitors against (up to 3 brands total) and save it via competitor_brand_focus."
        ),
        "brands": [],
    }


def resolve_active_brand(brand_ref: str = "") -> dict[str, Any]:
    """Return the focused brand, or a structured prompt when no focus is set yet."""
    with _state_lock():
        state = load_state()
        brands = _reassign_slots(state.get("brands") or [])
        if not brands:
            return _no_brands_error()

        if brand_ref and str(brand_ref).strip():
            matched = _match_brand(brands, brand_ref)
            if matched:
                if state.get("active_brand_id") != matched["id"]:
                    state["active_brand_id"] = matched["id"]
                    save_state(state, record_undo=False)
                return {
                    "ok": True,
                    "brand": matched,
                    "summary": _public_brand_summary(matched, matched["id"]),
                }

        active_id = state.get("active_brand_id")
        active = _match_brand(brands, active_id, allow_fuzzy=False) if active_id else None
        if active:
            return {
                "ok": True,
                "brand": active,
                "summary": _public_brand_summary(active, active["id"]),
            }

        return {
            "ok": False,
            "error_code": "focus_brand_required",
            "message": (
                "Multiple brands are saved, or no active focus brand has been explicitly selected yet. "
                "Ask the user which of their brands is the focus of this conversation before proceeding."
            ),
            "brands": [_public_brand_summary(b, None) for b in brands],
        }


def set_active_brand(brand_ref: str | int) -> dict[str, Any]:
    with _state_lock():
        state = load_state()
        brands = _reassign_slots(state.get("brands") or [])
        if not brands:
            return {
                "ok": False,
                "error_code": "no_brands_configured",
                "message": "You haven't added any brands yet. Add your first brand (up to 3) to get started.",
            }
        target = _match_brand(brands, brand_ref)
        if not target:
            return {
                "ok": False,
                "error_code": "brand_not_found",
                "message": f"Could not find a saved brand matching '{brand_ref}'.",
                "brands": [_public_brand_summary(b, state.get("active_brand_id")) for b in brands],
            }
        state["brands"] = brands
        state["active_brand_id"] = target["id"]
        save_state(state)
        return {
            "ok": True,
            "message": f"Active focus set to {target['name']} (Slot {target['slot']}).",
            "active_brand": _public_brand_summary(target, target["id"]),
            "brands": [_public_brand_summary(b, target["id"]) for b in brands],
        }


def _brand_summaries(brands: list[dict[str, Any]], active_id: str | None) -> list[dict[str, Any]]:
    return [_public_brand_summary(b, active_id) for b in brands]


def _apply_brand_fields(
    brand: dict[str, Any],
    *,
    domain: str,
    description: str,
    icp: str,
    linkedin_url: str,
    x_handle: str,
) -> None:
    if domain:
        brand["domain"] = domain
    if description.strip():
        brand["description"] = description.strip()
    if icp.strip():
        brand["icp"] = icp.strip()
    if linkedin_url.strip():
        brand["linkedin_url"] = linkedin_url.strip()
    if x_handle.strip():
        brand["x_handle"] = x_handle.strip().lstrip("@")
    brand["updated_at"] = _utc_now()


def _new_brand(
    name: str,
    domain: str,
    description: str,
    icp: str,
    linkedin_url: str,
    x_handle: str,
) -> dict[str, Any]:
    return {
        "slot": 0,
        "id": _slugify(name, prefix="brand"),
        "name": name,
        "domain": domain,
        "description": description.strip(),
        "icp": icp.strip(),
        "linkedin_url": linkedin_url.strip(),
        "x_handle": x_handle.strip().lstrip("@"),
        "competitors": [],
        "created_at": _utc_now(),
        "updated_at": _utc_now(),
    }


def _clean_brand_name(name: str, domain: str) -> str:
    clean_name = (name or "").strip()
    if not clean_name and domain:
        clean_name = domain.split(".")[0].capitalize()
    return clean_name


def add_or_update_brand(
    name: str,
    domain: str = "",
    description: str = "",
    icp: str = "",
    linkedin_url: str = "",
    x_handle: str = "",
    replace_slot: int | None = None,
    set_focus: bool = True,
) -> dict[str, Any]:
    clean_dom = _normalize_domain(domain)
    clean_name = _clean_brand_name(name, clean_dom)
    if not clean_name:
        return {
            "ok": False,
            "error_code": "missing_brand_name",
            "message": "Please provide a brand or company name.",
        }

    with _state_lock():
        state = load_state()
        brands = _reassign_slots(state.get("brands") or [])

        existing = (
            _match_brand(brands, clean_name, allow_fuzzy=False)
            or (_match_brand(brands, clean_dom, allow_fuzzy=False) if clean_dom else None)
            or next((b for b in brands if _is_same_brand(b, clean_name, clean_dom)), None)
        )
        if existing:
            _apply_brand_fields(
                existing,
                domain=clean_dom,
                description=description,
                icp=icp,
                linkedin_url=linkedin_url,
                x_handle=x_handle,
            )
            if set_focus or not state.get("active_brand_id"):
                state["active_brand_id"] = existing["id"]
            state["brands"] = brands
            save_state(state)
            return {
                "ok": True,
                "action": "updated_brand",
                "brand": _public_brand_summary(existing, state.get("active_brand_id")),
                "brands": _brand_summaries(brands, state.get("active_brand_id")),
            }

        if len(brands) >= MAX_BRANDS and replace_slot not in (1, 2, 3):
            return {
                "ok": False,
                "error_code": "brand_slots_full",
                "max_brands": MAX_BRANDS,
                "message": (
                    f"You already have the maximum of {MAX_BRANDS} brands saved. "
                    "Please choose which slot (1, 2, or 3) to replace."
                ),
                "brands": _brand_summaries(brands, state.get("active_brand_id")),
            }

        new_brand = _new_brand(clean_name, clean_dom, description, icp, linkedin_url, x_handle)
        slot_num = int(replace_slot) if replace_slot in (1, 2, 3) else 0
        replacing = slot_num > 0 and len(brands) >= slot_num
        if replacing:
            idx = slot_num - 1
            replaced_id = brands[idx].get("id")
            new_brand["slot"] = slot_num
            brands[idx] = new_brand
            if state.get("active_brand_id") == replaced_id or set_focus:
                state["active_brand_id"] = new_brand["id"]
        else:
            new_brand["slot"] = len(brands) + 1
            brands.append(new_brand)
            brands = _reassign_slots(brands)
            if set_focus or len(brands) == 1:
                state["active_brand_id"] = new_brand["id"]

        state["brands"] = brands
        save_state(state)
        return {
            "ok": True,
            "action": "added_brand",
            "brand": _public_brand_summary(new_brand, state.get("active_brand_id")),
            "brands": _brand_summaries(brands, state.get("active_brand_id")),
        }


def remove_brand(brand_ref: str | int) -> dict[str, Any]:
    with _state_lock():
        state = load_state()
        brands = _reassign_slots(state.get("brands") or [])
        target = _match_brand(brands, brand_ref)
        if not target:
            return {
                "ok": False,
                "error_code": "brand_not_found",
                "message": f"No saved brand matches '{brand_ref}'.",
            }
        removed_name = target["name"]
        removed_id = target["id"]
        brands = _reassign_slots([b for b in brands if b.get("id") != removed_id])
        if state.get("active_brand_id") == removed_id:
            state["active_brand_id"] = brands[0]["id"] if len(brands) == 1 else None
        state["brands"] = brands
        save_state(state)
        return {
            "ok": True,
            "action": "removed_brand",
            "removed_brand": removed_name,
            "active_brand_id": state.get("active_brand_id"),
            "brands": _brand_summaries(brands, state.get("active_brand_id")),
        }


def undo_last_change() -> dict[str, Any]:
    with _state_lock():
        state = load_state()
        stack = list(state.get("undo_stack") or [])
        if not stack:
            return {
                "ok": False,
                "error_code": "nothing_to_undo",
                "message": "There are no recent brand or competitor changes to undo.",
            }
        prev = stack.pop()
        state["active_brand_id"] = prev.get("active_brand_id")
        state["brands"] = prev.get("brands", [])
        state["undo_stack"] = stack
        save_state(state, record_undo=False)
        return {
            "ok": True,
            "action": "undid_last_change",
            "overview": get_overview(),
        }


# Competitor records build on this module's primitives; re-exported here so callers keep one import.
from .comp_competitors import (  # noqa: E402, F401
    add_or_update_competitor,
    get_competitor_intel,
    remove_competitor,
    save_competitor_intel,
)
