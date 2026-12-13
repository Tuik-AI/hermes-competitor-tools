---
name: competitor-reviews-sentiment
description: Use when finding good and bad reviews of competitors across G2, ProductHunt, Trustpilot, Google Maps, and Reddit.
---

# Competitor Reviews & Public Sentiment Mining

Use this workflow whenever the user asks for good and bad reviews, customer complaints, praise, or public sentiment for a competitor across **G2**, **ProductHunt**, **Trustpilot**, **Google Maps**, and **Reddit**.

## 1. Verify Active Focus Brand First
- Confirm the user's **Active Focus Brand** via `competitor_brand_focus(action="get")`.

## 2. Fetch Multi-Platform Reviews
- Call `competitor_fetch_reviews(competitor_name=..., competitor_domain=..., g2_slug=...)`.
- If you need additional reviews from a specific public review page, supplement with web search or public extraction if available.

## 3. Synthesize Good vs. Bad Reviews
Organize the findings into plain-English sections tailored to the user's **Active Focus Brand**:
1. **Overall Public Sentiment & Share of Voice:**
   - How customers rate them across platforms (G2, ProductHunt, Trustpilot, Google Maps, Reddit) and how visible/popular they are in the market.
2. **What Customers Love (4-5★ Good Reviews):**
   - Top 3 recurring strengths and features customers praise (with short real customer quote snippets).
   - What expectation this sets as the "baseline standard" in your market.
3. **What Customers Complain About (1-3★ Bad Reviews & Reddit Complaints):**
   - Top 3 recurring pain points, broken promises, pricing surprises, support delays, or product limitations customers complain about.
4. **Your Wedge: How Your Focused Brand Wins Their Unhappy Customers:**
   - 3 concrete ways the user's **Active Focus Brand** can position its product, onboarding, pricing, or messaging to directly solve those top complaints.
