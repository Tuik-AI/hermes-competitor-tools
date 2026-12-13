"""Hermes plugin registering Competitor Tools (6 tools + 5 bundled skills)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .comp_http_utils import clear_api_cache, reset_turn_budget  # noqa: F401
from .comp_tool_handlers import (
    handle_analyze_website,
    handle_brand_focus,
    handle_discover,
    handle_fetch_reviews,
    handle_render_matrix,
    handle_social_and_channels,
)
from .comp_tool_schemas import (
    ANALYZE_WEBSITE_SCHEMA,
    BRAND_FOCUS_SCHEMA,
    DISCOVER_SCHEMA,
    FETCH_REVIEWS_SCHEMA,
    RENDER_MATRIX_SCHEMA,
    SOCIAL_CHANNELS_SCHEMA,
)

TOOLSET = "competitor_tools"
_PLUGIN_DIR = Path(__file__).resolve().parent

BUNDLED_SKILLS: tuple[tuple[str, str], ...] = (
    (
        "brand-setup-and-discovery",
        "Use when setting up the user's 1-3 brands, switching brand focus, or discovering competitors and their business structures.",
    ),
    (
        "competitor-product-pricing-tech",
        "Use when analyzing a competitor's value proposition, pain points, desires, benefits, proof data, pricing structure, or website technographics.",
    ),
    (
        "competitor-marketing-social-brand",
        "Use when finding or reverse-engineering competitors' LinkedIn and X posts, auditing marketing channels/ads, or evaluating brand identity and customer journey.",
    ),
    (
        "competitor-reviews-sentiment",
        "Use when finding good and bad reviews of competitors across G2, ProductHunt, Trustpilot, Google Maps, and Reddit.",
    ),
    (
        "competitor-swot-positioning",
        "Use when conducting a SWOT analysis, building a competitive differentiation playbook, or rendering a 2x2 positioning chart.",
    ),
)


def register(ctx: Any) -> None:
    for schema, handler in (
        (BRAND_FOCUS_SCHEMA, handle_brand_focus),
        (DISCOVER_SCHEMA, handle_discover),
        (ANALYZE_WEBSITE_SCHEMA, handle_analyze_website),
        (SOCIAL_CHANNELS_SCHEMA, handle_social_and_channels),
        (FETCH_REVIEWS_SCHEMA, handle_fetch_reviews),
        (RENDER_MATRIX_SCHEMA, handle_render_matrix),
    ):
        ctx.register_tool(
            name=schema["name"],
            toolset=TOOLSET,
            schema=schema,
            handler=handler,
            check_fn=lambda: True,
            description=schema.get("description", ""),
        )
    if hasattr(ctx, "register_skill"):
        for skill_name, skill_desc in BUNDLED_SKILLS:
            skill_file = _PLUGIN_DIR / "skills" / skill_name / "SKILL.md"
            if skill_file.is_file():
                ctx.register_skill(skill_name, skill_file, description=skill_desc)
