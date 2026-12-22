<h1 align="center">🎯 Competitor Tools for Hermes Agent</h1>

<p align="center">
  <strong>Turn Hermes Agent into a sharp competitor research partner in minutes.</strong><br/>
  Track up to 3 of your own brands, tear down rival websites and pricing, pull real customer reviews, and draw visual 2x2 market maps.
</p>

<p align="center">
  <a href="#-what-it-does">What It Does</a> •
  <a href="#-quick-install">Install</a> •
  <a href="#-start-in-2-minutes-no-api-keys-needed">Start Free</a> •
  <a href="#-optional-accounts--settings">Optional Accounts</a> •
  <a href="#-privacy--safety-disclosures">Privacy &amp; Safety</a>
</p>

---

Keeping tabs on competitors usually means bouncing between twenty tabs, scattered review pages, and half-finished docs.

We built **Competitor Tools** at [tuik.ai](https://tuik.ai) to give [Hermes Agent](https://github.com/NousResearch/hermes-agent) a clean, repeatable competitor research workflow. Start immediately with **zero extra API keys** to save your brands, inspect live competitor websites and pricing pages, and render crisp 2x2 positioning charts. Add optional accounts anytime to add deep company discovery, LinkedIn and X post breakdowns, and customer reviews from G2, Google Maps, Trustpilot, ProductHunt, and Reddit.

---

## 🧭 Quick Navigation

| I want to... | Go here |
|---|---|
| See everything this plugin lets Hermes do | [What It Does](#-what-it-does) |
| Install it in Hermes Agent | [Quick Install](#-quick-install) |
| Try it right away with zero extra keys | [Start in 2 Minutes](#-start-in-2-minutes-no-api-keys-needed) |
| Add social posts, discovery, and reviews | [Optional Accounts & Settings](#-optional-accounts--settings) |
| Read the privacy and safety disclosures | [Privacy & Safety Disclosures](#-privacy--safety-disclosures) |

---

## ✨ What It Does

Once installed, Hermes gains 6 competitor research tools and 5 built-in research playbooks so you can just ask in plain English:

### 🏷️ Keep up to 3 of your own brands neatly separated
- Save up to 3 of your own products or companies, pick which one you are focusing on, and track direct and indirect rivals separately for each brand.
- Includes a 5-step undo history so accidental edits are easy to reverse.

### 💰 Break down competitor websites and pricing
- Reads a competitor's public website to break down what they promise, how they price and package their plans, their calls to action, and the public tools running on their site (website platform, analytics, CRM, ad pixels).
- Works out of the box with zero extra keys, and pulls deeper site maps and brand styles when optional accounts are connected.

### 📊 Draw ready-to-share 2x2 market maps
- Synthesizes strengths, weaknesses, opportunities, and threats into a clear battlecard.
- Renders a crisp, high-contrast **2x2 competitive positioning chart** (`1080x1080` PNG) straight into your chat so you can drop it into a deck or share it with your team.

### 🔎 Discover rivals and check company details (Optional)
- Finds similar and competing companies and pulls team size, funding, headquarters, and hiring activity.

### 📣 Study social posts and marketing channels (Optional)
- Pulls recent LinkedIn and X posts from rivals along with marketing and ad signals so you can see which angles and hooks are working for them.

### ⭐ Mine real customer reviews (Optional)
- Pulls customer praise, recurring complaints, and reasons people switch across **G2, Google Maps, Trustpilot, ProductHunt, and Reddit**.

---

## 🚀 Quick Install

Install from the Hermes Plugin Catalog:

```bash
hermes plugins install competitor-tools
```

Or install directly from GitHub:

```bash
hermes plugins install https://github.com/Tuik-AI/hermes-competitor-tools
```

Requires Hermes Agent `>=0.23.0`. Automatically installs `pillow` for generating 2x2 positioning charts.

---

## ⚡ Start in 2 Minutes (No API Keys Needed)

You can run live website teardowns and positioning charts right away with **zero extra accounts**:

1. Tell Hermes your brand name and website, plus 2 or 3 competitors you want to track.
2. Ask Hermes to inspect their websites, pricing tiers, messaging, and public site tools.
3. Ask for a comparison battlecard and a **2x2 positioning chart** showing where you stand against them.

---

## 🔑 Optional Accounts & Settings

Add any of these optional keys in your Hermes profile settings (`hermes config` or your profile's `.env`) whenever you want deeper research:

| Setting | Optional? | What it adds |
|---|---|---|
| `TREG_TOKEN` | Optional | Company discovery, business details, LinkedIn and X post teardowns, and Trustpilot, ProductHunt, and Google Maps reviews via [treg.to](https://go.treg.to/marco). |
| `CONTEXT_DEV_API_KEY` | Optional | Lookalike company search, brand style guides, full site mapping, and G2 and Reddit reviews via [Context.dev](https://www.context.dev). |
| `COMP_API_CACHE_TTL_S` | Optional | How long external results stay cached in memory in seconds (default: `1200`, or 20 minutes) so repeat questions do not cost extra. |
| `COMP_MAX_PAID_CALLS_PER_TURN` | Optional | Hard limit on paid external lookups in a single turn (default: `16`). |
| `COMP_TURN_BUDGET_IDLE_S` | Optional | Quiet window in seconds before the per-turn lookup counter resets (default: `90`). |

---

## 🔒 Privacy & Safety Disclosures

In accordance with Hermes Plugin Catalog guidelines:

- **Where your data lives:** Your brand list, tracked competitors (with a 5-step undo history), and rendered 2x2 chart images are stored strictly inside your active Hermes profile's plugin folder (`<hermes-home>/plugin-data/competitor-tools/`).
- **External web requests (only when you ask):**
  - Public competitor websites (`http://` / `https://`) when you ask Hermes to analyze a site. Internal, private, and local network addresses and unsafe redirects are always blocked.
  - `treg.to`: only when `TREG_TOKEN` is set and you request discovery, social posts, or reviews (capped per turn and cached).
  - `api.context.dev`: only when `CONTEXT_DEV_API_KEY` is set and you request company search, brand styles, site maps, or G2/Reddit reviews (likewise capped and cached).
- **Content protection:** Public pages, social posts, and reviews are cleaned to strip hidden prompt-override instructions, and outputs hide any configured API keys.
- **No external shell commands, no tracking, no background daemons, no self-updating.**

---

## 👋 Want a Ready-to-Run Telegram Bot?

If you want a dedicated 24/7 Competitor Analysis Agent running on Telegram with one-tap menus and brand switching, check out the free self-hosted template at [tuik.ai/agents/competitor-analysis-agent](https://tuik.ai/agents/competitor-analysis-agent).

## License

MIT. See [LICENSE](LICENSE).
