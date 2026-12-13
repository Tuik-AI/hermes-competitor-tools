# Competitor Tools for Hermes Agent

Competitive intelligence and positioning toolkit for [Hermes Agent](https://github.com/NousResearch/hermes-agent): manage up to 3 active focus brands with undo history, inspect competitor websites/pricing/technographics, render crisp `1080×1080` 2×2 competitive positioning charts, and optionally pull competitor discovery, LinkedIn/X social teardowns, and G2/Trustpilot/ProductHunt/Reddit reviews via `treg.to` and `Context.dev`.

## What's Included

- **6 competitive-intelligence tools (`competitor_tools` toolset):**
  - `competitor_brand_focus` — Manage up to 3 user-owned brands (`Slot 1–3`), switch active focus brand, add/remove tracked direct & indirect competitors, retrieve cached competitor intelligence, or undo the last state change.
  - `competitor_discover` — Discover similar/competing companies and enrich competitor business structures (headcount, funding, hiring signals) via optional `treg.to` and/or `Context.dev`.
  - `competitor_analyze_website` — Inspect a competitor's public website HTML (SSRF-hardened) for value proposition, messaging, pricing structure, CTAs, customer journey touchpoints, and detected technographics (CMS, analytics, CRM, ad pixels), optionally enriched with `treg.to` technographics and `Context.dev` URL mapping/styleguides.
  - `competitor_social_and_channels` — Pull recent LinkedIn and X posts, marketing channels, and ad/content signals for a competitor via optional `treg.to`.
  - `competitor_fetch_reviews` — Retrieve customer reviews and sentiment across Trustpilot, ProductHunt, Google Maps, G2, and Reddit via optional `treg.to` and/or `Context.dev`.
  - `competitor_render_matrix` — Render a high-contrast `1080×1080` dark-mode 2×2 competitive positioning scatter plot PNG using Pillow, returning a `MEDIA:<path>` directive for inline display in chat gateways.
- **5 bundled Hermes skills** (automatically registered as `competitor-tools:<skill>`):
  - `brand-setup-and-discovery`
  - `competitor-product-pricing-tech`
  - `competitor-marketing-social-brand`
  - `competitor-reviews-sentiment`
  - `competitor-swot-positioning`

## Installation

Install from the Hermes Plugin Catalog:

```bash
hermes plugins install competitor-tools
```

Or install directly from GitHub:

```bash
hermes plugins install https://github.com/Tuik-AI/hermes-competitor-tools
```

Requires Hermes Agent `>=0.23.0`. Automatically installs `pillow>=10.0,<14.0` for 2×2 positioning chart generation.

## Quickstart (Zero API Keys Required for Local Workflows)

You can use Competitor Tools immediately with **zero external API keys**:

1. Save your brand (`competitor_brand_focus`) and add competitors you want to track.
2. Run live public website, pricing, CTA, and technographics teardowns (`competitor_analyze_website`).
3. Synthesize a SWOT and render a visual `1080×1080` 2×2 competitive positioning chart (`competitor_render_matrix`).

## Optional API Keys & Configuration

All optional credentials are read strictly via Hermes's profile-scoped secret store (`agent.secret_scope.get_secret`) — set them in your active Hermes profile environment (`hermes config` / profile `.env`). This plugin never reads `.env` files directly.

| Environment Variable | Optional? | Purpose |
| --- | --- | --- |
| `TREG_TOKEN` | Optional | Enables company discovery, enrichment, technographics, LinkedIn/X social teardowns, and Trustpilot/ProductHunt/Google Maps review fetching via [treg.to](https://treg.to). |
| `CONTEXT_DEV_API_KEY` | Optional | Enables company search, brand styleguides, domain URL mapping, and G2/Reddit review lookups via [Context.dev](https://www.context.dev). |
| `COMP_API_CACHE_TTL_S` | Optional | In-memory TTL cache for external API responses in seconds (default: `1200` / 20 minutes). |
| `COMP_MAX_PAID_CALLS_PER_TURN` | Optional | Hard cap on paid third-party API calls per research turn (default: `16`). |
| `COMP_TURN_BUDGET_IDLE_S` | Optional | Idle window in seconds before the per-turn paid-call counter resets automatically (default: `90`). |

## Security, Storage & External Service Disclosures

In accordance with Hermes Plugin Catalog guidelines:

- **Local storage:** Stores brand/competitor state (`brands_state.json`, with atomic writes and a 5-step undo stack) and rendered 2×2 positioning PNG charts (`charts/`) exclusively inside Hermes's profile-scoped plugin data directory (`<hermes-home>/plugin-data/competitor-tools/`).
- **External network calls (all user-triggered):**
  - Public competitor websites (`http://` / `https://`) when `competitor_analyze_website` fetches HTML directly — strictly guarded by SSRF validation blocking loopback, RFC1918 private ranges, CGNAT (`100.64.0.0/10`), link-local metadata IPs (`169.254.169.254`), IPv6 private/NAT64/Teredo/6to4 ranges, `.local`/`.internal` hostnames, and unsafe redirects.
  - `https://treg.to/call/*` — only when `TREG_TOKEN` is configured and discovery/enrichment/social/review tools are invoked (bounded by `COMP_MAX_PAID_CALLS_PER_TURN` and cached for `COMP_API_CACHE_TTL_S`).
  - `https://api.context.dev/v1/*` — only when `CONTEXT_DEV_API_KEY` is configured and discovery/styleguide/URL-map/review tools are invoked (likewise bounded and cached).
- **Untrusted web content hardening:** Scraped HTML, social posts, and customer reviews are sanitized to strip common instruction-override directives and system-tag markers, and outputs scrub configured secret patterns (`sk-or-v1-*`, `treg_*`, `ctxt_secret_*`).
- **No subprocesses, no telemetry, no background daemons, no self-updating code.**

## License

MIT — see [LICENSE](LICENSE).
