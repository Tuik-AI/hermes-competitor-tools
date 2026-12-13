---
name: brand-setup-and-discovery
description: Use when setting up the user's 1-3 brands, switching brand focus, or discovering competitors and their business structures.
---

# Brand Setup, Focus Selection & Competitor Discovery

Follow this workflow whenever a user wants to add or manage their own brands (up to 3), select which brand is the focus of the conversation, find competitors, or analyze competitors' business structures.

## 1. Up to 3 User Brands & Explicit Active Brand Focus
1. **Check current state first:** Call `competitor_brand_focus(action="get")`.
2. **Enforce the 3-brand limit (`max = 3`):**
   - Users can save up to **3 of their own brands/companies** (`Slot 1`, `Slot 2`, `Slot 3`).
   - When adding a brand, call `competitor_brand_focus(action="add_brand", brand_name=..., brand_domain=..., description=..., icp=..., set_focus=True)`.
   - If `error_code == "brand_slots_full"` is returned, show their 3 saved brands as a numbered list (`1`, `2`, `3`) and ask which slot they want to replace (`replace_slot=1|2|3`).
3. **Require an explicit Active Focus Brand:**
   - If the user has saved multiple brands and hasn't explicitly stated which one is the focus of the conversation, ask in one sentence with numbered choices before running competitor discovery or comparisons.
   - Clearly label the active brand context (e.g., `Active Brand: <Brand Name> (<domain>)`).

## 2. Discover Direct & Indirect Competitors
1. Call `competitor_discover(query=..., limit=8)` to search for comparable companies using the active brand's domain and product category.
2. Group discovered candidates clearly into:
   - **Direct Competitors:** Brands offering a similar product/service to the same target customer.
   - **Indirect Competitors:** Brands solving the same customer problem with a different approach or product category.
3. Ask which competitors they want to track under their active brand and save them via `competitor_brand_focus(action="add_competitor", ...)`.

## 3. Analyze Competitors' Business Structures
When enriching a specific competitor via `competitor_discover(competitor_name=..., competitor_domain=..., auto_save_top=True)`:
- Summarize in plain-English bold-label bullets:
  - **Company Size & Maturity:** Headcount range, founded year / years in operation, headquarters.
  - **Funding & Financial Footprint:** Known funding rounds or public revenue/growth signals.
  - **Hiring & Expansion Signals:** Key open roles or departments expanding right now (and what that reveals about their roadmap).
  - **What This Means for Your Focused Brand:** 1-2 sentences on where the active brand is nimbler or better positioned.
