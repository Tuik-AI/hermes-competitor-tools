"""2x2 Competitive Positioning Matrix PNG renderer for competitor-analysis-agent.

Uses Pillow (PIL) to render a crisp 1080x1080 dark-mode editorial 2x2 scatter plot PNG
comparing the user's Active Focus Brand against its tracked competitors, optimized for
mobile / phone viewing in Telegram.
"""

from __future__ import annotations

import contextlib
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .comp_http_utils import get_data_dir


def _charts_dir() -> Path:
    d = get_data_dir() / "charts"
    d.mkdir(parents=True, exist_ok=True)
    return d

# One user tap can drive two identical tool calls (or back-to-back SWOT + chart taps
# seconds later), leaving duplicate PNGs and burning a second render.
# Remember recent renders per input signature and per (brand, competitors) window.
_RECENT_RENDERS: dict[Any, tuple[str, float]] = {}
_RECENT_BRAND_RENDERS: dict[tuple[Any, ...], tuple[str, float]] = {}
_RENDER_REUSE_WINDOW_S = 120.0
_BRAND_DEDUP_WINDOW_S = 30.0


def _load_font(size: int, bold: bool = False):
    from PIL import ImageFont

    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/Library/Fonts/Arial Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/ubuntu/Ubuntu-R.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/Library/Fonts/Arial.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            with contextlib.suppress(Exception):
                return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _text_size(draw: Any, text: str, font: Any) -> tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return int(bbox[2] - bbox[0]), int(bbox[3] - bbox[1])


def _clean_axis_text(raw: str, default: str) -> str:
    text = (raw or default).strip()
    # Strip redundant leading "X-Axis:" / "Y-Axis (Vertical):" prefixes if provided
    text = re.sub(r"^(?:[xy]\s*[-–—]?\s*axis(?:\s*\([^)]*\))?\s*[:\-–—]\s*)", "", text, flags=re.IGNORECASE)
    # Normalize unicode arrows
    text = text.replace("←→", "<->").replace("↔", "<->").replace("→", "->").replace("←", "<-")
    text = re.sub(r"<-+\s*-+>", " -> ", text)
    text = re.sub(r"<->", " -> ", text)
    # Remove trailing arrows ("->") since we draw a crisp vector arrow next to the label
    text = re.sub(r"(?:\s*->)+\s*$", "", text).strip()
    # Clean internal arrows into spaced separator
    text = re.sub(r"\s*->\s*", "   ->   ", text)
    return text or default


def _fit_font_and_wrap_title(draw: Any, title: str, max_width: int) -> tuple[Any, list[str]]:
    clean = title.replace("→", "->").replace("←", "<-").strip()
    # Try single-line from 46px down to 36px
    for sz in (46, 42, 38, 36):
        f = _load_font(sz, bold=True)
        w, _ = _text_size(draw, clean, f)
        if w <= max_width:
            return f, [clean]

    # Wrap into 2 balanced lines at 38px (or 34px if very long)
    for sz in (38, 34, 30):
        f = _load_font(sz, bold=True)
        words = clean.split()
        if len(words) <= 1:
            return f, [clean]
        best_split = 1
        best_diff = 10**9
        for idx in range(1, len(words)):
            l1 = " ".join(words[:idx])
            l2 = " ".join(words[idx:])
            w1, _ = _text_size(draw, l1, f)
            w2, _ = _text_size(draw, l2, f)
            if max(w1, w2) <= max_width and abs(w1 - w2) < best_diff:
                best_diff = abs(w1 - w2)
                best_split = idx
        l1 = " ".join(words[:best_split])
        l2 = " ".join(words[best_split:])
        w1, _ = _text_size(draw, l1, f)
        w2, _ = _text_size(draw, l2, f)
        if max(w1, w2) <= max_width or sz == 30:
            return f, [l1, l2]

    return _load_font(34, bold=True), [clean]


def _fit_axis_font(draw: Any, text: str, max_span: int, start_size: int = 27, min_size: int = 19) -> Any:
    for sz in range(start_size, min_size - 1, -1):
        f = _load_font(sz, bold=True)
        w, _ = _text_size(draw, text, f)
        if w <= max_span:
            return f
    return _load_font(min_size, bold=True)


def _rects_overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int], pad: int = 6) -> bool:
    return not (
        a[2] + pad < b[0]
        or a[0] - pad > b[2]
        or a[3] + pad < b[1]
        or a[1] - pad > b[3]
    )


def _draw_horizontal_arrow(draw: Any, x1: int, x2: int, y: int, color: tuple[int, int, int], width: int = 3) -> None:
    draw.line([(x1, y), (x2, y)], fill=color, width=width)
    ah = 8
    draw.polygon([(x2 + 2, y), (x2 - ah - 2, y - ah), (x2 - ah - 2, y + ah)], fill=color)


def _build_render_signatures(
    active_brand_name: str,
    active_brand_x: float,
    active_brand_y: float,
    competitors: list[dict[str, Any]],
    x_axis_label: str,
    y_axis_label: str,
    title: str,
) -> tuple[str, tuple[Any, ...], tuple[Any, ...]]:
    signature = (
        active_brand_name,
        float(active_brand_x),
        float(active_brand_y),
        tuple(
            sorted(
                (
                    str(c.get("name") or ""),
                    str(c.get("domain") or ""),
                    str(c.get("x")),
                    str(c.get("y")),
                )
                for c in competitors
            )
        ),
        x_axis_label,
        y_axis_label,
        title,
    )
    slug = re.sub(r"[^a-z0-9]+", "_", (active_brand_name or "brand").lower()).strip("_")[:24] or "brand"
    norm_x_axis = _clean_axis_text(x_axis_label, "Ease of Use & Speed").lower()
    norm_y_axis = _clean_axis_text(y_axis_label, "Depth & Customization").lower()
    comp_coords = tuple(
        sorted(
            (
                str(c.get("name") or "").strip().lower(),
                round(float(c.get("x", 50.0)), 1),
                round(float(c.get("y", 50.0)), 1),
            )
            for c in competitors
        )
    )
    brand_sig = (
        slug,
        round(float(active_brand_x), 1),
        round(float(active_brand_y), 1),
        norm_x_axis,
        norm_y_axis,
        comp_coords,
    )
    return slug, signature, brand_sig


def _reuse_response(
    cached_path: str,
    active_brand_name: str,
    competitors: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "ok": True,
        "chart_path": cached_path,
        "media_directive": f"MEDIA:{cached_path}",
        "active_brand": active_brand_name,
        "competitors_plotted": [c.get("name") for c in competitors[:8]],
        "reused": True,
    }


def _find_cached_render(
    signature: tuple[Any, ...],
    brand_sig: tuple[Any, ...],
    active_brand_name: str,
    competitors: list[dict[str, Any]],
) -> dict[str, Any] | None:
    now_mono = time.monotonic()
    for entry, window_s in (
        (_RECENT_RENDERS.get(signature), _RENDER_REUSE_WINDOW_S),
        (_RECENT_BRAND_RENDERS.get(brand_sig), _BRAND_DEDUP_WINDOW_S),
    ):
        if entry is None:
            continue
        cached_path, rendered_at = entry
        if now_mono - rendered_at < window_s and Path(cached_path).exists():
            return _reuse_response(cached_path, active_brand_name, competitors)
    return None


def _next_chart_path(slug: str) -> Path:
    charts_root = _charts_dir().resolve()
    ts = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    out_path = (charts_root / f"positioning_{slug}_{ts}.png").resolve()
    if out_path.exists():
        for idx in range(2, 100):
            candidate = (charts_root / f"positioning_{slug}_{ts}_{idx}.png").resolve()
            if not candidate.exists():
                out_path = candidate
                break
    if not out_path.is_relative_to(charts_root):
        raise ValueError("Resolved chart output path escapes charts directory.")
    return out_path


def _draw_header_and_legend(draw: Any, active_brand_name: str, title: str, canvas_w: int) -> int:
    raw_title = title.strip() or f"{active_brand_name}: Competitive Positioning"
    font_title, title_lines = _fit_font_and_wrap_title(draw, raw_title, max_width=canvas_w - 100)

    curr_y = 28
    for line in title_lines:
        draw.text((52, curr_y), line, fill=(248, 250, 252), font=font_title)
        _, lh = _text_size(draw, line, font_title)
        curr_y += lh + 8

    font_legend = _load_font(23, bold=True)
    legend_y = curr_y + 6
    dot_r = 10
    lx = 56
    cy_leg = legend_y + 14
    draw.ellipse([lx - 2, cy_leg - dot_r - 2, lx + dot_r * 2 + 2, cy_leg + dot_r + 2], fill=(248, 250, 252))
    draw.ellipse([lx, cy_leg - dot_r, lx + dot_r * 2, cy_leg + dot_r], fill=(16, 185, 129))
    focus_leg_text = f"{active_brand_name} (Focus)"
    draw.text((lx + dot_r * 2 + 12, legend_y), focus_leg_text, fill=(226, 232, 240), font=font_legend)
    fw, _ = _text_size(draw, focus_leg_text, font=font_legend)

    lx2 = lx + dot_r * 2 + 12 + fw + 36
    draw.ellipse([lx2 - 2, cy_leg - dot_r - 2, lx2 + dot_r * 2 + 2, cy_leg + dot_r + 2], fill=(248, 250, 252))
    draw.ellipse([lx2, cy_leg - dot_r, lx2 + dot_r * 2, cy_leg + dot_r], fill=(244, 63, 94))
    draw.text((lx2 + dot_r * 2 + 12, legend_y), "Tracked Competitors", fill=(203, 213, 225), font=font_legend)
    return legend_y


def _draw_plot_canvas(draw: Any, bounds: tuple[int, int, int, int]) -> list[tuple[int, int, int, int]]:
    left, top, right, bottom = bounds
    mid_x = (left + right) // 2
    mid_y = (top + bottom) // 2

    draw.rounded_rectangle([left, top, right, bottom], radius=18, fill=(30, 41, 59), outline=(71, 85, 105), width=2)
    for pct in (0.25, 0.75):
        gx = int(left + (right - left) * pct)
        gy = int(top + (bottom - top) * pct)
        draw.line([(gx, top + 2), (gx, bottom - 2)], fill=(45, 58, 79), width=1)
        draw.line([(left + 2, gy), (right - 2, gy)], fill=(45, 58, 79), width=1)

    draw.line([(mid_x, top + 2), (mid_x, bottom - 2)], fill=(100, 116, 139), width=2)
    draw.line([(left + 2, mid_y), (right - 2, mid_y)], fill=(100, 116, 139), width=2)

    font_quad = _load_font(19, bold=True)
    occupied_rects: list[tuple[int, int, int, int]] = []
    quad_specs = (
        ("NICHE / SPECIALISTS", "tl", (148, 163, 184), (15, 23, 42, 190)),
        ("HIGH VALUE / LEADERS", "tr", (56, 189, 248), (15, 23, 42, 210)),
        ("LEGACY / LAGGING", "bl", (148, 163, 184), (15, 23, 42, 190)),
        ("FAST / LIGHTWEIGHT", "br", (148, 163, 184), (15, 23, 42, 190)),
    )
    for q_text, pos, q_fg, q_bg in quad_specs:
        qw, qh = _text_size(draw, q_text, font_quad)
        pad_x, pad_y = 14, 8
        bw, bh = qw + pad_x * 2, qh + pad_y * 2
        bx1 = (left + 18) if pos in ("tl", "bl") else (right - bw - 18)
        by1 = (top + 16) if pos in ("tl", "tr") else (bottom - bh - 16)
        bx2, by2 = bx1 + bw, by1 + bh
        draw.rounded_rectangle([bx1, by1, bx2, by2], radius=8, fill=q_bg, outline=(51, 65, 85), width=1)
        draw.text((bx1 + pad_x, by1 + pad_y - 2), q_text, fill=q_fg, font=font_quad)
        occupied_rects.append((bx1, by1, bx2, by2))
    return occupied_rects


def _draw_axis_labels(
    img: Any,
    draw: Any,
    bounds: tuple[int, int, int, int],
    x_axis_label: str,
    y_axis_label: str,
) -> None:
    from PIL import Image, ImageDraw

    left, top, right, bottom = bounds
    mid_x = (left + right) // 2
    mid_y = (top + bottom) // 2

    clean_x = _clean_axis_text(x_axis_label, "Ease of Use & Speed")
    arrow_span_x = 54
    font_x = _fit_axis_font(draw, clean_x, max_span=(right - left) - arrow_span_x - 36, start_size=27, min_size=19)
    xw, xh = _text_size(draw, clean_x, font_x)
    total_x_w = xw + 18 + arrow_span_x
    x_start = mid_x - total_x_w // 2
    x_label_y = bottom + 42
    draw.text((x_start, x_label_y), clean_x, fill=(241, 245, 249), font=font_x)
    _draw_horizontal_arrow(
        draw,
        x_start + xw + 16,
        x_start + total_x_w,
        x_label_y + xh // 2 + 2,
        color=(56, 189, 248),
        width=4,
    )

    clean_y = _clean_axis_text(y_axis_label, "Depth & Customization")
    arrow_span_y = 54
    font_y = _fit_axis_font(draw, clean_y, max_span=(bottom - top) - arrow_span_y - 36, start_size=27, min_size=19)
    yw, yh = _text_size(draw, clean_y, font_y)
    total_y_w = yw + 18 + arrow_span_y

    y_strip = Image.new("RGBA", (total_y_w + 24, yh + 28), (0, 0, 0, 0))
    y_draw = ImageDraw.Draw(y_strip)
    y_draw.text((8, 10), clean_y, fill=(241, 245, 249, 255), font=font_y)
    _draw_horizontal_arrow(
        y_draw,
        8 + yw + 16,
        8 + total_y_w,
        10 + yh // 2 + 2,
        color=(56, 189, 248, 255),
        width=4,
    )
    y_rotated = y_strip.transpose(Image.Transpose.ROTATE_90)
    rot_w, rot_h = y_rotated.size
    img.alpha_composite(y_rotated, dest=(max(14, (left - rot_w) // 2), mid_y - rot_h // 2))


def _score_to_px(score_x: float, score_y: float, bounds: tuple[int, int, int, int]) -> tuple[int, int]:
    left, top, right, bottom = bounds
    sx = max(7.0, min(93.0, float(score_x)))
    sy = max(7.0, min(93.0, float(score_y)))
    return (
        int(left + (sx / 100.0) * (right - left)),
        int(bottom - (sy / 100.0) * (bottom - top)),
    )


def _build_plot_nodes(
    active_brand_name: str,
    active_brand_x: float,
    active_brand_y: float,
    competitors: list[dict[str, Any]],
    bounds: tuple[int, int, int, int],
) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    for item in competitors[:8]:
        c_name = str(item.get("name") or "Competitor").strip()[:24]
        cx, cy = _score_to_px(float(item.get("x", 50.0)), float(item.get("y", 50.0)), bounds)
        nodes.append(
            {
                "px": cx,
                "py": cy,
                "label": c_name,
                "fill_rgb": (244, 63, 94),
                "badge_bg": (51, 65, 85),
                "r": 16,
                "is_focus": False,
            }
        )
    bx, by = _score_to_px(float(active_brand_x), float(active_brand_y), bounds)
    nodes.append(
        {
            "px": bx,
            "py": by,
            "label": f"★ {active_brand_name[:20]} (Focus)",
            "fill_rgb": (16, 185, 129),
            "badge_bg": (6, 78, 59),
            "r": 20,
            "is_focus": True,
        }
    )
    return nodes


def _pick_pill_rect(
    node: dict[str, Any],
    pw: int,
    ph: int,
    bounds: tuple[int, int, int, int],
    occupied_rects: list[tuple[int, int, int, int]],
) -> tuple[int, int, int, int]:
    left, top, right, bottom = bounds
    px, py, r = node["px"], node["py"], node["r"]
    candidates = (
        (px - pw // 2, py - r - ph - 12),
        (px - pw // 2, py + r + 12),
        (px - r - pw - 12, py - ph // 2),
        (px + r + 12, py - ph // 2),
    )
    for cx1, cy1 in candidates:
        bx1 = max(left + 12, min(right - pw - 12, cx1))
        by1 = max(top + 12, min(bottom - ph - 12, cy1))
        rect = (bx1, by1, bx1 + pw, by1 + ph)
        if not any(_rects_overlap(rect, occ, pad=6) for occ in occupied_rects):
            return rect
    cx1, cy1 = candidates[0]
    bx1 = max(left + 12, min(right - pw - 12, cx1))
    by1 = max(top + 12, min(bottom - ph - 12, cy1))
    return (bx1, by1, bx1 + pw, by1 + ph)


def _draw_nodes_and_pills(
    draw: Any,
    nodes: list[dict[str, Any]],
    bounds: tuple[int, int, int, int],
    occupied_rects: list[tuple[int, int, int, int]],
) -> None:
    font_label = _load_font(24, bold=True)
    for node in nodes:
        px, py, r = node["px"], node["py"], node["r"]
        occupied_rects.append((px - r - 6, py - r - 6, px + r + 6, py + r + 6))
        draw.ellipse([px - r - 4, py - r - 4, px + r + 4, py + r + 4], fill=(248, 250, 252))
        draw.ellipse([px - r, py - r, px + r, py + r], fill=node["fill_rgb"])

    ordered_for_pills = sorted(nodes, key=lambda item: (0 if item["is_focus"] else 1))
    pill_placements: list[tuple[dict[str, Any], int, int, int, int, int, int]] = []
    for node in ordered_for_pills:
        tw, th = _text_size(draw, node["label"], font_label)
        pad_x, pad_y = 16, 9
        rect = _pick_pill_rect(node, tw + pad_x * 2, th + pad_y * 2, bounds, occupied_rects)
        occupied_rects.append(rect)
        pill_placements.append((node, rect[0], rect[1], rect[2], rect[3], pad_x, pad_y))

    for node, bx1, by1, bx2, by2, pad_x, pad_y in sorted(
        pill_placements, key=lambda item: (1 if item[0]["is_focus"] else 0)
    ):
        draw.rounded_rectangle(
            [bx1, by1, bx2, by2],
            radius=10,
            fill=node["badge_bg"],
            outline=node["fill_rgb"],
            width=2,
        )
        draw.text((bx1 + pad_x, by1 + pad_y - 2), node["label"], fill=(248, 250, 252), font=font_label)


def _cleanup_old_charts(slug: str, out_path: Path) -> None:
    cutoff_wall = time.time() - 8.0
    for old_png in _charts_dir().glob(f"positioning_{slug}_*.png"):
        if old_png.resolve() == out_path.resolve():
            continue
        with contextlib.suppress(OSError):
            if old_png.stat().st_mtime < cutoff_wall:
                old_png.unlink()


def render_positioning_matrix(
    active_brand_name: str,
    active_brand_x: float,
    active_brand_y: float,
    competitors: list[dict[str, Any]],
    x_axis_label: str = "Ease of Use & Speed ->",
    y_axis_label: str = "Depth & Customization ->",
    title: str = "",
) -> dict[str, Any]:
    """Render a 1080x1080 2x2 competitive positioning scatter plot PNG using Pillow."""
    try:
        from PIL import Image, ImageDraw
    except Exception as exc:
        return {"ok": False, "error": f"Image renderer unavailable: {exc}"}

    _charts_dir()
    slug, signature, brand_sig = _build_render_signatures(
        active_brand_name, active_brand_x, active_brand_y, competitors, x_axis_label, y_axis_label, title
    )
    cached = _find_cached_render(signature, brand_sig, active_brand_name, competitors)
    if cached is not None:
        return cached

    out_path = _next_chart_path(slug)
    canvas_w, canvas_h = 1080, 1080
    img = Image.new("RGBA", (canvas_w, canvas_h), (15, 23, 42, 255))
    draw = ImageDraw.Draw(img)

    legend_y = _draw_header_and_legend(draw, active_brand_name, title, canvas_w)
    bounds = (128, max(154, legend_y + 46), 1028, 948)
    occupied_rects = _draw_plot_canvas(draw, bounds)
    _draw_axis_labels(img, draw, bounds, x_axis_label, y_axis_label)
    nodes = _build_plot_nodes(active_brand_name, active_brand_x, active_brand_y, competitors, bounds)
    _draw_nodes_and_pills(draw, nodes, bounds, occupied_rects)

    img.convert("RGB").save(out_path, format="PNG")
    now_mono = time.monotonic()
    _RECENT_RENDERS[signature] = (str(out_path), now_mono)
    _RECENT_BRAND_RENDERS[brand_sig] = (str(out_path), now_mono)
    _cleanup_old_charts(slug, out_path)
    return {
        "ok": True,
        "chart_path": str(out_path),
        "media_directive": f"MEDIA:{out_path}",
        "active_brand": active_brand_name,
        "competitors_plotted": [c.get("name") for c in competitors[:8]],
    }
