"""JSON schemas for the six competitor-analysis-agent tools."""

from __future__ import annotations

BRAND_FOCUS_SCHEMA = {
    "name": "competitor_brand_focus",
    "description": (
        "Manage the user's up to 3 brands (Slot 1, Slot 2, Slot 3), explicitly set or check which brand "
        "is the active focus of the conversation, and manage tracked competitors under the active brand. "
        "Always call with action='get' first if unsure which brand is in focus."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": [
                    "get",
                    "add_brand",
                    "set_focus",
                    "remove_brand",
                    "add_competitor",
                    "remove_competitor",
                    "get_intel",
                    "undo",
                ],
                "description": "Operation to perform on the brand/competitor workspace state.",
            },
            "brand_name": {
                "type": "string",
                "description": "Name of the user's brand (or slot '1', '2', '3') when adding, focusing, or removing a brand.",
            },
            "brand_domain": {
                "type": "string",
                "description": "Website domain of the user's brand (e.g. 'tuik.ai').",
            },
            "description": {
                "type": "string",
                "description": "Short 1-sentence summary of what the user's brand offers.",
            },
            "icp": {
                "type": "string",
                "description": "Target customer / ideal customer profile for the user's brand.",
            },
            "replace_slot": {
                "type": "integer",
                "enum": [1, 2, 3],
                "description": "When all 3 brand slots are full, pass 1, 2, or 3 to replace that brand slot.",
            },
            "set_focus": {
                "type": "boolean",
                "description": "Whether to immediately set this brand as the active focus of the conversation (default true).",
            },
            "competitor_name": {
                "type": "string",
                "description": "Competitor name when adding, removing, or inspecting a competitor under the active brand.",
            },
            "competitor_domain": {
                "type": "string",
                "description": "Competitor website domain (e.g. 'lindy.ai').",
            },
            "linkedin_url": {
                "type": "string",
                "description": "LinkedIn company or founder URL.",
            },
            "x_handle": {
                "type": "string",
                "description": "X (Twitter) handle without @.",
            },
            "category": {
                "type": "string",
                "enum": ["direct", "indirect"],
                "description": "Whether the competitor is a direct or indirect competitor.",
            },
            "confirmed": {
                "type": "boolean",
                "description": "Required true ONLY after asking the user in plain chat and receiving explicit confirmation in a separate follow-up turn before remove_brand or remove_competitor.",
            },
        },
        "required": ["action"],
    },
}

DISCOVER_SCHEMA = {
    "name": "competitor_discover",
    "description": (
        "Find direct and indirect competitors for the user's active focus brand using treg.to and Context.dev, "
        "and/or enrich a specific competitor's business structure (company size, years in operation, funding, "
        "HQ, social profiles, brand identity colors/logos). Requires an active focus brand."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Optional product category, niche, or keyword query to find competitors.",
            },
            "competitor_domain": {
                "type": "string",
                "description": "Optional specific competitor domain to enrich structure & lookalikes for.",
            },
            "competitor_name": {
                "type": "string",
                "description": "Optional specific competitor name to enrich structure for.",
            },
            "auto_save_top": {
                "type": "boolean",
                "description": "If true and enriching a specific competitor, automatically add/update it under the active brand.",
            },
            "limit": {
                "type": "integer",
                "description": "Maximum number of competitor candidates to return (default 8).",
            },
        },
    },
}

ANALYZE_WEBSITE_SCHEMA = {
    "name": "competitor_analyze_website",
    "description": (
        "Analyze a competitor's website for the active focus brand. Extracts: "
        "(1) Value proposition, pain points solved, desires fulfilled, customer benefits, and cited proof/data; "
        "(2) Pricing structure & tiers; "
        "(3) Website technographics (CMS, frameworks, analytics, CRM, billing, ad pixels); "
        "(4) Brand visual styleguide & customer journey touchpoints/CTAs."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "competitor_name": {
                "type": "string",
                "description": "Name of the competitor being analyzed.",
            },
            "competitor_domain": {
                "type": "string",
                "description": "Competitor's website domain or URL (e.g. 'lindy.ai').",
            },
            "mode": {
                "type": "string",
                "enum": ["all", "value_prop_and_pricing", "technographics", "brand_and_journey"],
                "description": "Which aspect of the website to focus on (default 'all').",
            },
        },
        "required": ["competitor_domain"],
    },
}

SOCIAL_CHANNELS_SCHEMA = {
    "name": "competitor_social_and_channels",
    "description": (
        "Fetch a competitor's recent LinkedIn and X (Twitter) posts (sorted by engagement with opening hooks "
        "for reverse-engineering) AND examine their marketing channels (active Meta, Google, and LinkedIn paid ads, "
        "SEO keyword overview, and affiliate/partner URLs)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "competitor_name": {
                "type": "string",
                "description": "Name of the competitor.",
            },
            "competitor_domain": {
                "type": "string",
                "description": "Competitor's website domain (e.g. 'lindy.ai').",
            },
            "linkedin_url": {
                "type": "string",
                "description": "Optional LinkedIn company or founder URL.",
            },
            "x_handle": {
                "type": "string",
                "description": "Optional X (Twitter) username without @.",
            },
            "limit": {
                "type": "integer",
                "description": "Max posts per platform to retrieve (default 8).",
            },
        },
        "required": ["competitor_name"],
    },
}

FETCH_REVIEWS_SCHEMA = {
    "name": "competitor_fetch_reviews",
    "description": (
        "Fetch good (4-5 star) and bad (1-3 star) customer reviews for a competitor across "
        "G2, ProductHunt, Trustpilot, Google Maps, and Reddit using Context.dev and treg.to."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "competitor_name": {
                "type": "string",
                "description": "Name of the competitor.",
            },
            "competitor_domain": {
                "type": "string",
                "description": "Competitor's website domain (e.g. 'lindy.ai').",
            },
            "g2_slug": {
                "type": "string",
                "description": "Optional G2 product slug if known.",
            },
        },
        "required": ["competitor_name"],
    },
}

RENDER_MATRIX_SCHEMA = {
    "name": "competitor_render_matrix",
    "description": (
        "Render a 1080x1080 2x2 Competitive Positioning Chart PNG plotting the user's Active Focus Brand "
        "against its tracked competitors on two strategic axes (0-100 scale). Returns a MEDIA:<path> line "
        "to include on its own line in your response."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "active_brand_x": {
                "type": "number",
                "description": "X-axis score (0-100) for the user's active focus brand.",
            },
            "active_brand_y": {
                "type": "number",
                "description": "Y-axis score (0-100) for the user's active focus brand.",
            },
            "x_axis_label": {
                "type": "string",
                "description": "Label for the horizontal axis (e.g. 'Ease of Use & Speed →').",
            },
            "y_axis_label": {
                "type": "string",
                "description": "Label for the vertical axis (e.g. 'Automation Depth →').",
            },
            "competitors": {
                "type": "array",
                "description": "Competitors to plot on the 2x2 chart.",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "x": {"type": "number"},
                        "y": {"type": "number"},
                    },
                    "required": ["name", "x", "y"],
                },
            },
            "title": {
                "type": "string",
                "description": "Optional chart title.",
            },
        },
        "required": ["active_brand_x", "active_brand_y", "competitors"],
    },
}
