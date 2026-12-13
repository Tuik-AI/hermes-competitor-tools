---
name: competitor-marketing-social-brand
description: Use when finding or reverse-engineering competitors' LinkedIn and X posts, auditing marketing channels/ads, or evaluating brand identity and customer journey.
---

# Competitor LinkedIn & X Reverse-Engineering, Marketing Channels & Brand Journey Audit

Use this workflow when the user wants to find a competitor's posts on LinkedIn and X, reverse-engineer their social media posts, examine their marketing channels/ads/affiliates, audit their brand identity, or walk through their customer journey.

## 1. Verify Active Focus Brand First
- Confirm the user's **Active Focus Brand** via `competitor_brand_focus(action="get")`.

## 2. Pull LinkedIn & X Posts + Marketing Channels
- Call `competitor_social_and_channels(competitor_name=..., competitor_domain=..., linkedin_url=..., x_handle=...)`.
- For brand identity and customer journey touchpoints, also call `competitor_analyze_website(competitor_name=..., competitor_domain=..., mode="brand_and_journey")` if not already cached.

## 3. Reverse-Engineer Competitors' LinkedIn & X Posts
Do not just list raw posts — **reverse-engineer why their top posts work** and how the active brand can outperform them:
- **Top Posts & Engagement Breakdown:** Show their top 3-5 LinkedIn and X posts with likes, comments, reposts, and opening hook lines.
- **Hook Formula & Structure:** Explain the mechanics behind their best hooks (contrarian industry take, founder story, concrete metric/proof, product launch demo, or customer teardown).
- **Content Format & Cadence:** Note whether they rely on founder-led posts vs. company page posts, short punchy text vs. long lists, or video/carousel demos.
- **Audience Reactions & Buyer Questions:** Summarize what prospects ask, praise, or push back on in the comment threads.
- **Counter-Content Angles for Your Focused Brand:** Give 3 specific post angles the active brand can publish to counter their narrative.

## 4. Evaluate Marketing Efforts & Channels
Answer each of these clearly:
- **Organic Marketing Channels & Content Types:** Where they publish (blog, YouTube, newsletter, templates, ebooks, free tools, reports) and which topics drive their organic SEO traffic.
- **Paid Advertising Presence:** What active ads they are running across Meta, Google, and LinkedIn (and what offers/landing pages they push).
- **Influencer, Affiliate & Ambassador Programs:** Whether they use creator partnerships, customer referral links, or affiliate commissions to drive word-of-mouth.

## 5. Audit Brand Identity & Customer Journey
- **Brand Identity:**
  - *If this company were a person:* Describe its personality in one vivid sentence.
  - *Voice, Values & Visuals:* Key phrases/tone, communicated values, visual color/font style, and the core emotion they evoke.
- **Customer Journey Touchpoints & Friction:**
  - *Touchpoints & CTAs:* How a visitor moves from first visit → primary CTA → signup/demo.
  - *Ease vs. Friction:* What makes moving forward easy, and what creates friction (forced sales call, credit card upfront, confusing tier gates).
  - *Post-Purchase / Community:* Onboarding, customer support, upsells, and community access.
