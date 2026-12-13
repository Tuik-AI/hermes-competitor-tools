---
name: competitor-product-pricing-tech
description: Use when analyzing a competitor's value proposition, pain points, desires, benefits, proof data, pricing structure, or website technographics.
---

# Competitor Product Value Proposition, Pricing & Technographics Teardown

Use this workflow when the user asks what problems a competitor solves, what desires they fulfill, what benefits/outcomes they deliver, what data they cite, how they price their product, or what technology stack powers their website.

## 1. Verify Active Focus Brand First
- Call `competitor_brand_focus(action="get")` if you haven't confirmed the user's active focus brand in this turn.
- If `focus_explicitly_set` is false, ask the user which of their saved brands (`1`, `2`, or `3`) is the focus before running the teardown.

## 2. Extract Website Intelligence & Technographics
- Call `competitor_analyze_website(competitor_name=..., competitor_domain=..., mode="all")` (or `mode="value_prop_and_pricing"` / `mode="technographics"`).
- If the homepage or pricing page needs deeper text extraction on a specific subpage discovered in `discovered_key_urls`, supplement with public web extraction if available.

## 3. Answer the 5 Core Value Proposition Questions
Structure your teardown with clear, skimmable bold-label bullets comparing the competitor against the user's **Active Focus Brand**:
1. **Problems & Pain Points Solved:** What specific customer frustrations, bottlenecks, or fears does their copy target?
2. **Desires Fulfilled:** What emotional or aspirational desires (status, speed, certainty, effortless control, cost savings) do they promise to fulfill?
3. **Benefits & Customer Outcomes:** What concrete "before vs. after" outcomes do customers get from using the product?
4. **Cited Data & Proof Points:** What exact numbers, percentages, ROI stats, benchmarks, customer counts, or named case studies do they cite to back their claims? *(Explicitly flag any bold claims they make without supporting data.)*
5. **Pricing Structure & Packaging:** How do they charge (free tier vs. free trial, seat-based vs. usage-based, tier names and price points, enterprise feature gates, and upsell triggers)?

## 4. Website Technographics Summary
Translate the detected technology stack (`technographics`) into plain business English:
- **Website & CMS:** What their site is built on (e.g., Next.js, Webflow, WordPress, Framer) and how fast they can ship landing pages.
- **Analytics & Product Tracking:** How they measure funnels and user behavior (e.g., PostHog, Segment, GA4, Mixpanel, Hotjar).
- **CRM, Support & Sales Motion:** Whether their stack points to self-serve PLG (Stripe, Intercom) or sales-led outbound (HubSpot, Drift, Salesforce).
- **Paid Ad Pixels Installed:** Which ad networks they are actively retargeting on (Meta Pixel, LinkedIn Insight Tag, Google Ads).
