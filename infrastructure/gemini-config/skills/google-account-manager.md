---
name: google-account-manager
description: "Manage and audit the user's Google account: Cloud credits, subscriptions, Developer Program Premium (grandfathered), certification bonus tracking, and billing health. ACTIVATE this skill when the user mentions Google account, credits, billing, subscriptions, Developer Program, certification bonus, or monthly credit check. REQUIRES /browser — remind the user to invoke /browser if it is not already active."
---

# Google Account Manager Skill

## Purpose
This skill automates the recurring management of the user's Google ecosystem — specifically the credits, subscriptions, and grandfathered benefits tied to the G&G Arcade / Arcade Assistant project.

## Pre-Flight (MANDATORY)
Before executing ANY checklist below:

1. **Verify browser is active.** If you do NOT have browser tools (`read_browser_page`, page interaction), STOP and tell the user:
   > "I need browser access for this. Please type `/browser` to activate it, then ask me again."
2. **Read the knowledge base.** Load the canonical source of truth:
   - `docs/Google-API-Credits-Knowledge-Base.md` in the AI-Hub workspace
   - This contains all account details, credit amounts, key dates, and action items
3. **Confirm context.** This skill is for the **Arcade Assistant** context (Supabase ref `zlkhsxacfyxsctqpvbsh`). NEVER access Website resources.

## Account Architecture (Quick Reference)
| Account | Type | Key Role |
|---------|------|----------|
| **G&G Arcade Workspace** | Google Workspace Business Plus | Admin console, AI Ultra Access, Google Voice |
| **Personal Google** | Consumer (Google One AI Pro) | Google Developer Program Premium, AI Studio |

### Billing Accounts
| Billing Account | Key Credit | Used By |
|-----------------|-----------|---------|
| **Firebase Payment** | $1,000 GenAI credit (expires March 24, 2027) | Arcade Assistant project |
| **My Billing Account** | $45/month Dev Program credit (accruing) | Other projects |

---

## Checklists

### 🔄 Monthly Credit Health Check (1st of Every Month)
Run this checklist when the user says: "monthly check", "credit check", "billing check", or similar.

**Steps:**
1. Navigate to the [Firebase Payment Credits Page](https://console.cloud.google.com/billing/018101-E41479-27C32C/credits/all)
2. Record the **remaining balance** of the $1,000 GenAI credit
3. Calculate the **monthly burn rate** (compare to last check if available)
4. Project the **exhaustion date** — will it last until March 24, 2027?
5. Check for any **new credits** that appeared
6. Navigate to [AI Studio Spend](https://aistudio.google.com/) and check spend trends
7. Verify **no unexpected charges** on either billing account
8. If burn rate exceeds **$95/month**, flag a WARNING to the user
9. **Check budget alerts** -- Navigate to Billing > Budgets & alerts and verify:
   - A $50/month spending alert exists
   - A $900 total credit alert exists (warns before $1,000 runs out)
   - If no alerts exist, WARN the user to set them up immediately
10. **Verify payment method** -- Check if a credit card is on file for Firebase Payment. If yes, remind the user that charges will hit their wallet when credits run out
11. **Drive duplication impact** -- If additional cabinets have been deployed since last check, recalculate burn rate and update projected exhaustion date

**Report Template:**
```
## Monthly Credit Report — [DATE]
- $1,000 Credit Remaining: $___
- Monthly Burn Rate: ~$___/mo
- Projected Exhaustion: [DATE] (vs. expiry March 24, 2027)
- New Credits Found: [Yes/No]
- Unexpected Charges: [Yes/No]
- Status: ✅ Healthy / ⚠️ Warning / 🚨 Critical
```

---

### 📋 Subscription Inventory Audit
Run this when the user says: "check subscriptions", "subscription audit", or similar.

**Workspace Subscriptions (Admin Console):**
1. Navigate to [Google Admin Console](https://admin.google.com/)
2. Go to Billing → Subscriptions
3. Verify each is active:
   - [ ] AI Ultra Access (NOTE: being discontinued July 7, 2026 → transitions to "AI Expanded Access")
   - [ ] Google Voice Premier
   - [ ] Google Workspace Additional Storage (100GB)
   - [ ] Google Workspace Business Plus (2 licenses)

**Personal Subscriptions:**
4. Check Google One status:
   - [ ] Google AI Pro (5 TB) — $19.99/month

**Developer Program:**
5. Navigate to [Developer Program Benefits](https://me.developers.google.com/benefits)
6. Verify **Google Developer Program Premium** is still active and grandfathered
7. Check current benefits:
   - [ ] $45/month Cloud credits accruing
   - [ ] 100 Skills credits/month available
   - [ ] Free certification voucher available
   - [ ] $500 bonus status (locked until Sept 23, 2026)

---

### 🎓 Certification Bonus Tracker ($500)
Run this when the user says: "certification", "cert bonus", "$500 bonus", or similar.

**Key Facts:**
- **Amount:** $500 one-time Cloud credit
- **Unlock Date:** September 23, 2026
- **Requirements:** Active Dev Program Premium subscription + completed Google Cloud certification exam
- **Certification Voucher:** Free (included with Dev Program Premium)
- **Study Resources:** 100 monthly Skills credits at cloudskillsboost.google

**Steps:**
1. Navigate to [Developer Program Benefits](https://me.developers.google.com/benefits)
2. Confirm subscription is still **Active (grandfathered)**
3. Navigate to [Developer Program Learning](https://me.developers.google.com/learning)
4. Check Skills credits balance (100/month)
5. Check certification exam status — has the user started studying?
6. Calculate **days remaining** until September 23, 2026
7. Provide a status report:

```
## Certification Bonus Status — [DATE]
- Dev Program Premium: ✅ Active (grandfathered)
- Days Until Unlock: ___
- Cert Exam Status: [Not Started / Studying / Scheduled / Completed]
- Skills Credits Available: ___/100
- Free Voucher: [Available / Used]
- Action Required: [Specific next step]
```

---

### 🗓️ Key Dates Calendar
Always reference these dates in any report:

| Date | Event | Action |
|------|-------|--------|
| **July 7, 2026** | AI Ultra Access discontinued | Verify auto-transition to AI Expanded Access |
| **September 23, 2026** | $500 cert bonus unlocks | Must have cert exam completed; claim credit |
| **February 2027** | 1 month before $1,000 credit expires | Evaluate remaining balance; plan next credit source |
| **March 24, 2027** | $1,000 GenAI credit expires | **HARD DEADLINE** — remaining balance forfeited |

---

## Post-Run Actions
After completing any checklist:

1. **Save findings** — Append a summary to `ROLLING_LOG.md` in the AI-Hub workspace
2. **Update the knowledge base** — If any facts changed (e.g., credit balance, subscription status), update `docs/Google-API-Credits-Knowledge-Base.md`
3. **NotebookLM write-back** — If significant changes found, create a note in the relevant notebook
4. **Alert on critical items** — If any credit is within 60 days of expiry, or burn rate is unsustainable, make it very clear to the user

## Rules for This Skill
1. **NEVER change billing account linkages** without explicit user approval
2. **NEVER disable or remove API keys** from the Arcade Assistant project
3. **Always verify credit balances** before recommending billing changes
4. **This is Arcade Assistant context** — STRICTLY FORBIDDEN from accessing G&G Arcade Website resources
5. **The $45/month Dev Program credit is NOT wasted** — it serves other projects on "My Billing Account"
6. **If burn rate exceeds $95/month**, alert immediately
