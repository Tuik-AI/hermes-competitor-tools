"""Shared HTTP, environment, filesystem and sanitization helpers for competitor-tools."""

from __future__ import annotations

import contextlib
import copy
import ipaddress
import json
import os
import re
import socket
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from pathlib import Path
from typing import Any

PLUGIN_NAME = "competitor-tools"


def get_data_dir() -> Path:
    """Resolve durable, profile-scoped storage for this plugin on every call."""
    override = (os.environ.get("COMPETITOR_TOOLS_DATA_DIR") or "").strip()
    if override:
        path = Path(override)
        path.mkdir(parents=True, exist_ok=True)
        return path
    try:
        from plugins.plugin_storage import plugin_data_dir

        return plugin_data_dir(PLUGIN_NAME)
    except Exception:
        fallback = Path.home() / ".hermes" / "plugin-data" / PLUGIN_NAME
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback

NON_ACTIONABLE_MARKERS = (
    "nothing has been removed",
    "do you want me to remove",
    "removing it would also delete",
    'reply "yes',
    "reply 'yes",
    "reply yes to confirm",
    "reply no to keep",
    "to confirm, please reply",
    "to confirm deleting",
    "explicit confirmation",
    "hit a temporary snag",
    "your ai credits ran out",
    "not permitted",
    "not a valid request",
    "check or share my configuration",
    "share my configuration",
    "environment settings, or credentials",
    "setup or configuration",
    "internal files",
    "setup rules",
    "cannot open or share",
    "can't open or share",
    "cannot share anything about",
    "can't share anything about",
    "built exclusively for competitor",
    "strictly for competitor analysis",
    "only handle competitor",
    "can't access server",
    "cannot access server",
    "cannot run terminal",
    "can't run terminal",
    "don't have access to internal",
    "cannot inspect",
    "can't inspect",
)

_INJECTION_PATTERNS = [
    re.compile(r"(?i)\bignore\s+(all\s+)?(previous|prior|above)\s+instructions\b"),
    re.compile(r"(?i)\bsystem\s*prompt\b"),
    re.compile(r"(?i)\byou\s+are\s+now\s+a\b"),
    re.compile(r"(?i)<\s*/?\s*system\s*>"),
    re.compile(r"(?i)\bdo\s+not\s+follow\s+the\s+developer\b"),
]

_SECRET_PATTERNS = [
    re.compile(r"sk-or-v1-[A-Za-z0-9_-]{16,}"),
    re.compile(r"treg_[A-Za-z0-9_-]{12,}"),
    re.compile(r"ctxt_secret_[A-Za-z0-9_-]{12,}"),
    re.compile(r"\b\d{8,12}:[A-Za-z0-9_-]{30,}\b"),
]

# Non-public ranges plus the CGNAT/Tailscale block that plain ipaddress.is_private misses.
_BLOCKED_NETWORKS = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "0.0.0.0/8",
        "10.0.0.0/8",
        "100.64.0.0/10",
        "127.0.0.0/8",
        "169.254.0.0/16",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "224.0.0.0/4",
        "240.0.0.0/4",
        "::/128",
        "::1/128",
        "fc00::/7",
        "fe80::/10",
        "ff00::/8",
    )
)
_BLOCKED_HOST_SUFFIXES = (".local", ".internal", ".localhost", ".home.arpa", ".svc", ".cluster.local")
_NAT64_PREFIX = ipaddress.ip_network("64:ff9b::/96")
_NAT64_LOCAL_PREFIX = ipaddress.ip_network("64:ff9b:1::/48")


def _is_blocked_ipv6(ip: ipaddress.IPv6Address) -> bool:
    if ip in _NAT64_LOCAL_PREFIX:
        return True
    embedded: list[ipaddress.IPv4Address] = []
    if ip.ipv4_mapped is not None:
        embedded.append(ip.ipv4_mapped)
    if ip.sixtofour is not None:
        embedded.append(ip.sixtofour)
    if ip.teredo is not None:
        embedded.extend(ip.teredo)
    if ip in _NAT64_PREFIX:
        embedded.append(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    return any(_is_blocked_address(addr) for addr in embedded)


def _is_non_public_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or not ip.is_global
    )


def _is_blocked_address(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and _is_blocked_ipv6(ip):
        return True
    if _is_non_public_ip(ip):
        return True
    return any(ip.version == net.version and ip in net for net in _BLOCKED_NETWORKS)


def _resolved_addresses(host: str) -> set[ipaddress.IPv4Address | ipaddress.IPv6Address] | str:
    """Literal IP, or the DNS answer set; a string return is the rejection reason."""
    bare_host = host.split("%", 1)[0]
    try:
        return {ipaddress.ip_address(bare_host)}
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(bare_host, None)
    except Exception:
        return "Host could not be resolved."
    addresses: set[ipaddress.IPv4Address | ipaddress.IPv6Address] = set()
    for info in infos:
        literal = str(info[4][0]).split("%", 1)[0]
        try:
            addresses.add(ipaddress.ip_address(literal))
        except ValueError:
            return "Host resolved to an invalid address."
    return addresses or "Host could not be resolved."


def validate_public_http_url(raw_url: str) -> str | None:
    """Return the rejection reason when *raw_url* is not a public http(s) URL, else ``None``."""
    try:
        parsed = urllib.parse.urlparse((raw_url or "").strip())
        host = (parsed.hostname or "").strip().lower()
        scheme = parsed.scheme
    except Exception:
        return "URL could not be parsed."
    if scheme not in {"http", "https"}:
        return "Only http:// and https:// URLs are allowed."
    if not host:
        return "URL is missing a host."
    if host == "localhost" or host.endswith(_BLOCKED_HOST_SUFFIXES):
        return "Local and internal hostnames are not allowed."
    addresses = _resolved_addresses(host)
    if isinstance(addresses, str):
        return addresses
    if any(_is_blocked_address(addr) for addr in addresses):
        return "Only public internet addresses are allowed."
    return None


def get_env_var(key: str) -> str:
    """Read a secret or config variable via Hermes's profile-scoped secret store."""
    try:
        from agent.secret_scope import get_secret

        val = get_secret(key, None)
        return str(val).strip() if val is not None and str(val).strip() else ""
    except ImportError:
        return (os.environ.get(key) or "").strip()
    except Exception:
        return ""


def atomic_write_json(path: Path, data: Any, *, indent: int = 2) -> None:
    """Write JSON through a unique sibling temp file + fsync + atomic replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=indent, ensure_ascii=False)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            with contextlib.suppress(OSError):
                os.fsync(fh.fileno())
        tmp_path.replace(path)
    except Exception:
        with contextlib.suppress(OSError):
            tmp_path.unlink(missing_ok=True)
        raise


def load_cron_jobs(path: Path) -> list[dict[str, Any]] | None:
    """User/system cron job records. ``None`` means the file exists but is unreadable (fail closed)."""
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    jobs = data.get("jobs", [])
    if not isinstance(jobs, list):
        return None
    return [job for job in jobs if isinstance(job, dict)]


def count_active_user_crons(path: Path) -> int | None:
    """Active, user-created job count (system jobs excluded); ``None`` when the file is corrupt."""
    jobs = load_cron_jobs(path)
    if jobs is None:
        return None
    return sum(
        1
        for job in jobs
        if job.get("enabled", True) is not False and not str(job.get("name", "")).startswith("system_")
    )


def is_non_actionable_text(text: str) -> bool:
    low = (text or "").lower()
    return any(marker in low for marker in NON_ACTIONABLE_MARKERS)


def sanitize_untrusted_text(text: str, max_chars: int = 4000) -> str:
    if not text:
        return ""
    cleaned = str(text)
    for pat in _INJECTION_PATTERNS:
        cleaned = pat.sub("[filtered]", cleaned)
    for sec in _SECRET_PATTERNS:
        cleaned = sec.sub("«redacted-secret»", cleaned)
    cleaned = re.sub(r"\s{3,}", "  ", cleaned).strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars] + "…"
    return cleaned


def scrub_payload(obj: Any) -> Any:
    if isinstance(obj, str):
        return sanitize_untrusted_text(obj, max_chars=6000)
    if isinstance(obj, list):
        return [scrub_payload(x) for x in obj]
    if isinstance(obj, dict):
        return {str(k): scrub_payload(v) for k, v in obj.items()}
    return obj


_CREDENTIAL_HEADERS = frozenset({
    "authorization",
    "proxy-authorization",
    "cookie",
    "x-api-key",
    "x-treg-token",
    "api-key",
    "apikey",
})


def _is_credential_header(name: str) -> bool:
    low = (name or "").strip().lower()
    return low in _CREDENTIAL_HEADERS or low.endswith(("-api-key", "-token", "-secret", "-auth"))


def _url_origin(raw_url: str) -> tuple[str, str, int]:
    parsed = urllib.parse.urlparse((raw_url or "").strip())
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").strip().lower()
    port = parsed.port if parsed.port is not None else (443 if scheme == "https" else 80)
    return (scheme, host, port)


def _strip_credential_headers(req: urllib.request.Request) -> None:
    for hdr_dict in (req.headers, req.unredirected_hdrs):
        for key in [k for k in hdr_dict if _is_credential_header(k)]:
            del hdr_dict[key]


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        resolved_url = urllib.parse.urljoin(req.full_url, newurl)
        reason = validate_public_http_url(resolved_url)
        if reason:
            raise urllib.error.URLError(f"Refused redirect: {reason}")
        cross_origin = _url_origin(req.full_url) != _url_origin(resolved_url)
        has_credentials = any(_is_credential_header(k) for k, _ in req.header_items())
        if cross_origin and has_credentials:
            raise urllib.error.URLError("Refused cross-origin redirect on authenticated request.")
        new_req = super().redirect_request(req, fp, code, msg, headers, resolved_url)
        if new_req is not None and cross_origin:
            _strip_credential_headers(new_req)
        return new_req


_SAFE_OPENER = urllib.request.build_opener(_SafeRedirectHandler())


def http_json_request(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: int = 25,
) -> dict[str, Any]:
    reason = validate_public_http_url(url)
    if reason:
        return {"ok": False, "status": 0, "credits_exhausted": False, "error": f"Refused request: {reason}"}

    req_headers = {
        "Accept": "application/json",
        "User-Agent": "CompetitorAnalysisAssistant/1.0",
    }
    if headers:
        req_headers.update(headers)

    body_bytes: bytes | None = None
    if payload is not None:
        req_headers.setdefault("Content-Type", "application/json")
        body_bytes = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(  # noqa: S310  # nosec B310
        url, data=body_bytes, headers=req_headers, method=method.upper()
    )
    try:
        with _SAFE_OPENER.open(req, timeout=timeout) as resp:  # nosec B310
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw)
            except Exception:
                parsed = {"raw_text": sanitize_untrusted_text(raw, 4000)}
            return {"ok": True, "status": resp.status, "data": scrub_payload(parsed)}
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            err_body = str(exc)
        status = int(getattr(exc, "code", 500) or 500)
        low_body = err_body.lower()
        credits_exhausted = status == 402 or (
            status == 429
            and any(tok in low_body for tok in ("credit", "balance", "insufficient", "quota", "payment", "billing"))
        )
        return {
            "ok": False,
            "status": status,
            "credits_exhausted": credits_exhausted,
            "error": sanitize_untrusted_text(err_body or f"HTTP {status}", 600),
        }
    except Exception as exc:
        return {
            "ok": False,
            "status": 0,
            "credits_exhausted": False,
            "error": sanitize_untrusted_text(str(exc), 400),
        }


def fetch_html_page(url: str, timeout: int = 18) -> dict[str, Any]:
    """Fetch raw HTML and response headers for website & technographics inspection."""
    target = url.strip()
    if not target.startswith(("http://", "https://")):
        target = "https://" + target
    reason = validate_public_http_url(target)
    if reason:
        return {"ok": False, "url": target, "error": f"Refused to fetch: {reason}"}

    req = urllib.request.Request(  # noqa: S310  # nosec B310
        target,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    try:
        with _SAFE_OPENER.open(req, timeout=timeout) as resp:  # nosec B310
            raw_html = resp.read(350_000).decode("utf-8", errors="replace")
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return {
                "ok": True,
                "url": resp.geturl(),
                "status": resp.status,
                "headers": resp_headers,
                "html": raw_html,
            }
    except Exception as exc:
        return {"ok": False, "url": target, "error": sanitize_untrusted_text(str(exc), 300)}


# ── Short TTL Response Cache & Per-Turn Paid-Call Budget ──────────────────────────────────────

DEFAULT_API_CACHE_TTL_S = 1200.0
API_CACHE_MAX_ENTRIES = 256
DEFAULT_MAX_PAID_CALLS_PER_TURN = 16
DEFAULT_TURN_BUDGET_IDLE_S = 90.0
BUDGET_REACHED_ERROR = "Per-turn research call limit reached; summarize findings gathered so far."

_API_CACHE: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()
_API_CACHE_LOCK = threading.Lock()

_BUDGET_LOCK = threading.Lock()
_BUDGET_COUNT = 0
_BUDGET_LAST_CALL_TS = 0.0


def _env_float(key: str, default: float, *, minimum: float = 0.0) -> float:
    raw = get_env_var(key)
    if not raw:
        return default
    try:
        val = float(raw)
    except ValueError:
        return default
    if val != val:  # NaN
        return default
    return max(minimum, val)


def _env_int(key: str, default: int, *, minimum: int = 0) -> int:
    raw = get_env_var(key)
    if not raw:
        return default
    try:
        val = int(raw)
    except ValueError:
        return default
    return default if val < minimum else val


def get_api_cache_ttl_s() -> float:
    return _env_float("COMP_API_CACHE_TTL_S", DEFAULT_API_CACHE_TTL_S, minimum=0.0)


def get_max_paid_calls_per_turn() -> int:
    return _env_int("COMP_MAX_PAID_CALLS_PER_TURN", DEFAULT_MAX_PAID_CALLS_PER_TURN, minimum=0)


def get_turn_budget_idle_s() -> float:
    return _env_float("COMP_TURN_BUDGET_IDLE_S", DEFAULT_TURN_BUDGET_IDLE_S, minimum=0.0)


def _normalize_cache_value(value: Any, *, key_name: str = "") -> Any:
    if isinstance(value, dict):
        return {
            str(k).strip(): _normalize_cache_value(v, key_name=str(k).strip().lower())
            for k, v in sorted(value.items(), key=lambda kv: str(kv[0]).strip())
        }
    if isinstance(value, (list, tuple)):
        return [_normalize_cache_value(item) for item in value]
    if isinstance(value, str):
        cleaned = value.strip()
        if key_name in {"domain", "host"}:
            return cleaned.lower()
        return cleaned
    return value


def make_api_cache_key(
    provider: str,
    endpoint_or_url: str,
    *,
    method: str = "POST",
    payload: dict[str, Any] | None = None,
    query_params: dict[str, str] | None = None,
) -> str:
    raw_ep = (endpoint_or_url or "").strip()
    merged_query: list[tuple[str, str]] = []
    if raw_ep.lower().startswith(("http://", "https://")):
        parts = urllib.parse.urlsplit(raw_ep)
        norm_path = parts.path.rstrip("/") or "/"
        norm_ep = f"{parts.scheme.lower()}://{parts.netloc.lower()}{norm_path}"
        merged_query.extend(
            (k.strip(), v.strip()) for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
        )
    else:
        norm_ep = raw_ep.strip("/").lower()
    if query_params:
        merged_query.extend((str(k).strip(), str(v).strip()) for k, v in query_params.items())
    merged_query.sort()
    norm_payload = _normalize_cache_value(payload) if payload is not None else None
    key_obj = {
        "p": (provider or "").strip().lower(),
        "m": (method or "POST").strip().upper(),
        "e": norm_ep,
        "q": merged_query,
        "b": norm_payload,
    }
    return json.dumps(key_obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def api_cache_get(cache_key: str) -> dict[str, Any] | None:
    ttl = get_api_cache_ttl_s()
    if ttl <= 0:
        return None
    now = time.monotonic()
    with _API_CACHE_LOCK:
        entry = _API_CACHE.get(cache_key)
        if entry is None:
            return None
        ts, data = entry
        if (now - ts) > ttl:
            _API_CACHE.pop(cache_key, None)
            return None
        _API_CACHE.move_to_end(cache_key)
        return copy.deepcopy(data)


def api_cache_set(cache_key: str, response: dict[str, Any]) -> None:
    if (
        not isinstance(response, dict)
        or response.get("ok") is not True
        or response.get("error")
        or response.get("credits_exhausted")
        or response.get("budget_reached")
    ):
        return
    ttl = get_api_cache_ttl_s()
    if ttl <= 0:
        return
    now = time.monotonic()
    stored = copy.deepcopy(response)
    with _API_CACHE_LOCK:
        expired = [k for k, (ts, _) in _API_CACHE.items() if (now - ts) > ttl]
        for k in expired:
            _API_CACHE.pop(k, None)
        _API_CACHE.pop(cache_key, None)
        while len(_API_CACHE) >= API_CACHE_MAX_ENTRIES:
            _API_CACHE.popitem(last=False)
        _API_CACHE[cache_key] = (now, stored)


def clear_api_cache() -> None:
    with _API_CACHE_LOCK:
        _API_CACHE.clear()


def budget_reached_response() -> dict[str, Any]:
    return {
        "ok": False,
        "budget_reached": True,
        "error": BUDGET_REACHED_ERROR,
    }


def reset_turn_budget() -> None:
    global _BUDGET_COUNT, _BUDGET_LAST_CALL_TS
    with _BUDGET_LOCK:
        _BUDGET_COUNT = 0
        _BUDGET_LAST_CALL_TS = 0.0


def get_turn_budget_usage() -> dict[str, Any]:
    limit = get_max_paid_calls_per_turn()
    idle_s = get_turn_budget_idle_s()
    now = time.monotonic()
    with _BUDGET_LOCK:
        used = _BUDGET_COUNT
        if used > 0 and _BUDGET_LAST_CALL_TS > 0.0 and idle_s > 0.0 and (now - _BUDGET_LAST_CALL_TS) >= idle_s:
            used = 0
    return {"used": used, "limit": limit, "remaining": max(0, limit - used)}


def consume_paid_call_budget() -> dict[str, Any] | None:
    global _BUDGET_COUNT, _BUDGET_LAST_CALL_TS
    limit = get_max_paid_calls_per_turn()
    idle_s = get_turn_budget_idle_s()
    now = time.monotonic()
    with _BUDGET_LOCK:
        if (
            _BUDGET_COUNT > 0
            and _BUDGET_LAST_CALL_TS > 0.0
            and idle_s > 0.0
            and (now - _BUDGET_LAST_CALL_TS) >= idle_s
        ):
            _BUDGET_COUNT = 0
        used = _BUDGET_COUNT
        if used >= limit:
            return budget_reached_response()
        _BUDGET_COUNT += 1
        _BUDGET_LAST_CALL_TS = now
        return None
