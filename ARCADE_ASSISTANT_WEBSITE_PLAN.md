# ArcadeAssistant.com — Website Enhancement Plan

> **Domain:** arcadeassistant.com  
> **Current State:** Live landing page (static HTML on Hostinger)  
> **Created:** 2026-06-28  
> **Status:** PLANNING — to be worked on this week

---

## Current Site Inventory

The site already has a strong foundation with these sections:

| Section | Content | Status |
|---------|---------|--------|
| **Nav** | G&G Arcade logo + Early Access badge | ✅ Done |
| **Hero** | "The Smart Helper Inside Your Cabinet" + CTAs | ✅ Done |
| **Feature Icons** | Games, Controls, Sound, Display, System | ✅ Done |
| **Feature Cards** | Voice Control, LED Lighting, Score Tracking, Game Library, Controller Setup, Fleet Management | ✅ Done |
| **Who It's For** | Home Enthusiasts, Arcade Operators, Cabinet Builders | ✅ Done |
| **Early Access** | Email signup form | ✅ Done |
| **Footer** | © 2026, info@arcadeassistant.com | ✅ Done |

**Design:** Dark arcade theme, Orbitron + Inter fonts, neon cyan/purple/pink, starfield background, animated logo ring. Premium feel.

**AI Agents Featured:** LoRa (voice), Wiz (LEDs), Sam (scores), Dewey (games), Chuck (controllers), Gunner (fleet)

---

## Enhancement Ideas

### 🥉 Tier 1: Quick Wins (1-2 hours each)

1. **Live Vector Chat Widget**
   - Embed the Vector AI chat in the bottom-right corner
   - Visitors can talk to the AI assistant right on the site
   - Shows off the product in real-time — nothing sells AI like *using* AI
   - Could route leads directly into the CRM

2. **Connect Early Access Form to CRM**
   - Wire the "Notify Me" email signup to Vector's Supabase CRM
   - New signups become leads automatically
   - Vector can send them a welcome email from greg@arcadeassistant.com

3. **Demo Video Section**
   - Add a video showing the cabinet in action
   - Voice commands, LED reactions, game launching
   - Even a screen recording of Dewey/LoRa in action would work

4. **Fix Email Address**
   - Footer shows `info@arcadeassistant.com` — make sure this mailbox exists on Hostinger
   - Or redirect it to `greg@arcadeassistant.com`

---

### 🥈 Tier 2: Medium Effort (half-day each)

5. **Customer Portal / Login**
   - Existing customers can log in to:
     - View their arcade cabinet status
     - Chat with Vector
     - See their game library
     - Request support
   - Uses Supabase Auth (already in the stack)

6. **Pricing Page**
   - Three tiers: Home / Pro / Commercial
   - Feature comparison table
   - "Contact Us" or "Book a Demo" CTA

7. **Blog / Updates Section**
   - AI-generated content about arcade culture, cabinet builds, tech updates
   - SEO play — drives organic traffic to the domain
   - Dewey's knowledge base could auto-generate posts

---

### 🥇 Tier 3: Dream Tier (multi-day project)

8. **White-Label SaaS Product Page**
   - Position Arcade Assistant as a product other arcade/FEC owners can buy
   - arcadeassistant.com becomes the sales funnel
   - Demo → Trial → Subscription pipeline
   - Testimonials, case studies from G&G Arcade

9. **Interactive AI Demo**
   - A sandboxed version of the Arcade Assistant experience
   - Visitors can "try" voice commands in a simulated cabinet UI
   - Shows the full Dewey/LoRa/Wiz/Sam experience without needing hardware

10. **Customer Dashboard (Gunner Lite)**
    - Web-based version of the fleet management dashboard
    - Arcade operators can monitor their cabinets remotely
    - Real-time status, alerts, game stats

---

## Technical Notes

- **Hosting:** Currently on Hostinger (static HTML)
- **DNS:** Nameservers just switched to Hostinger (ns1/ns2.dns-parking.com) on 2026-06-28
- **Email:** SPF/DKIM/DMARC records configured in Hostinger DNS zone
- **Domain expires:** Jan 17, 2027 (registered on Squarespace, auto-renew $20/yr)
- **Related domains:** arcadessistant.com (misspelling, also on Hostinger), gandgarcade.net, ggarcade.online, customrarcade.com → ggarcadeai.com

---

## Recommended Priority

1. Connect Early Access form to CRM (immediate value)
2. Add Vector chat widget (wow factor)
3. Demo video (conversion booster)
4. Pricing page (when ready to sell)
5. Customer portal (when customer base grows)
