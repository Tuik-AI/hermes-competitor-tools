---
name: competitor-swot-positioning
description: Use when conducting a SWOT analysis, building a competitive differentiation playbook, or rendering a 2x2 positioning chart.
---

# Competitor SWOT Analysis, Differentiation Playbook & 2×2 Positioning Map

Use this workflow when the user asks for a SWOT analysis, a side-by-side comparison of their active brand against competitors, a differentiation strategy, or a visual 2×2 positioning chart.

## 1. Verify Active Focus Brand & Saved Intel
- Call `competitor_brand_focus(action="get_intel")` to load the active focus brand and all cached intelligence for its tracked competitors.
- If a competitor hasn't been researched yet, run a quick `competitor_discover` or `competitor_analyze_website` pass first so the SWOT is grounded in real data.

## 2. Conduct the SWOT Analysis
Present a crisp, structured SWOT comparing the competition against the user's **Active Focus Brand**:
- **Strengths (Where Competitors Are Strong):** Branding, marketing reach, product features, or customer journey advantages to respect.
- **Weaknesses (Where Competitors Fall Short):** Gaps in their product, pricing friction, bad review themes, slow support, or neglected segments.
- **Opportunities (Where Your Focused Brand Can Win):** Untapped customer niches, unaddressed pain points, underserved marketing channels, and pricing wedges.
- **Threats (What to Watch Out For):** Aggressive competitor ad spend, feature bundling, or market shifts that could squeeze your brand.

## 3. Differentiation Playbook
Answer these specifically for the user's **Active Focus Brand**:
- **Standout Value Proposition Formula:**
  *"We help [target customer] achieve [outcome/benefit] by offering [product/service], without [top competitor pain point/weakness]."*
- **Product & Pricing Wedge:** 2 features or packaging moves that immediately differentiate your brand.
- **Frictionless Customer Journey & Channel Gap:** One onboarding improvement and one marketing channel competitors are ignoring that your brand can own.

## 4. Visual 2×2 Competitive Positioning Chart (`MEDIA:`)
- If a 2×2 positioning chart for this exact active brand and competitor set was already rendered in the immediately preceding message, reference that chart instead of re-rendering a duplicate unless the user requested new axes or different competitors.
- Otherwise, choose two strategic axes (0-100 scale) that best highlight the focused brand's advantage (e.g., `x_axis_label="Ease of Use & Setup Speed →"`, `y_axis_label="Tailored Automation Depth →"`).
- Call `competitor_render_matrix(active_brand_x=..., active_brand_y=..., x_axis_label=..., y_axis_label=..., competitors=[...])`.
- Emit the exact `MEDIA:<chart_path>` directive returned by `competitor_render_matrix` **alone on its own line** so messaging gateways render the chart inline.
