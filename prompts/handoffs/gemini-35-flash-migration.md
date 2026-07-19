# Handoff: Gemini 3.5 Flash Migration & Credit Strategy

**From**: Antigravity (Session `e1255a32-aa77-4e85-a17b-675c6ac13b9f`)  
**To**: Antigravity (Next Session)  
**Date**: 2026-06-22  
**Project**: Arcade Assistant (`gandg-arcade-reborn`)  
**Branch**: `master`

---

## Context Declaration

I am in `AI-Hub`. I am linking to Supabase Project `zlkhsxacfyxsctqpvbsh` (Arcade Assistant Backend) and preparing to sync to branch `master`.

---

## What Happened This Session

The owner of G&G Arcade (a registered business) initiated a billing audit of his Google Cloud credits and it cascaded into a full cost architecture review and model migration. Here's the complete chain of events:

### 1. Billing Audit
- **Billing Account**: `018101-E41479-27C32C` ("Firebase Payment")
- **Project**: `gandg-arcade-reborn` (project number `1066157131695`)
- **$1,000 GenAI App Builder Credit**: 100% remaining, but **scoped only to Vertex AI Search/Agent Builder SKUs** — does NOT cover standard Gemini API calls
- **Budget**: $25/month with threshold alerts at 50%, 90%, 100%
- **Current spend**: ~$25-50/month per cabinet on `gemini-2.5-pro`

### 2. Credit Strategy Resolution (Via Grok Deep Research)
After extensive research (including a deep research query to Grok), we established definitively:

| Credit | Covers | Doesn't Cover |
|---|---|---|
| $1,000 GenAI App Builder | Vertex AI Search queries, Grounded Generation on data stores, Agent Builder runtime | Direct Gemini API, standard Vertex AI inference |
| Developer Program (~$500/year + $50/mo) | General GCP including Gemini inference via Vertex | — |

**The path forward**: Rebuild the AI layer to route heavy services (Dewey, Engineering Bay, LoRa) through **Vertex AI Agent Builder** with data stores containing game manuals. This makes the $1,000 credit cover search/grounding costs, and Developer Program credits cover model tokens.

**Estimated savings**: $13-26/cabinet/month (mostly credit-covered) vs $25-50 out of pocket.

### 3. Model Migration: gemini-2.5-pro to gemini-3.5-flash

**Why**: 
- `gemini-2.0-flash` was already **sunset June 1, 2026** (returns 404)
- `gemini-2.5-pro` and `gemini-2.5-flash` sunset **no earlier than October 16, 2026**
- `gemini-3.5-flash` is the current stable model (released May 19, 2026) — "Frontier intelligence optimized for speed"
- Lower latency = better arcade cabinet UX
- Cheaper than Pro tier
- Credits transfer to 3.x series on Vertex/Agent Builder path

**What changed**: ALL 18 model references across 15 files were updated from `gemini-2.5-pro` to `gemini-3.5-flash`.

### Files Modified (Model String Changes)

**Backend Services:**
| File | Line(s) | Change |
|---|---|---|
| `backend/services/score_announcer.py` | 43 | `gemini-2.5-pro` to `gemini-3.5-flash` |
| `backend/services/vision_score_service.py` | 66 | Same |
| `backend/services/launch_remediation.py` | 33 | Same |
| `backend/services/engineering_bay/ai.py` | 43 | Same |
| `backend/services/remediation.py` | 150 | Same |
| `backend/services/drive_a_ai_client.py` | 132 | Same |

**Backend Routers:**
| File | Line(s) | Change |
|---|---|---|
| `backend/routers/dewey.py` | 183, 752 | Same |
| `backend/routers/dewey_chat.py` | 446 | Same |

**Edge Function:**
| File | Line(s) | Change |
|---|---|---|
| `supabase/functions/gemini-proxy/index.ts` | 292 | Same |

**Frontend:**
| File | Line(s) | Change |
|---|---|---|
| `frontend/src/services/controllerAI.js` | 56 | Same |

**Gateway:**
| File | Line(s) | Change |
|---|---|---|
| `gateway/adapters/gemini.js` | 33, 143 | Same |
| `gateway/gems/aa-lora/tool_loop.js` | 73 | Same |
| `gateway/routes/aiHealth.js` | 34 | Same |
| `gateway/routes/launchboxAI.js` | 896, 1011 | Same |
| `gateway/services/remote_config.js` | 21, 127 | Same |

**NOT touched** (intentionally):
- `scripts/run_gem_migration.js` — historical DB migration SQL
- `prompts/handoffs/gemini-model-upgrade-to-pro.md` — documentation
- `CLAUDE.md` — agent config

### 4. Agent Platform Setup
- Enabled `discoveryengine.googleapis.com` on `gandg-arcade-reborn`
- Enabled all Agent Platform required APIs via console
- Confirmed `gemini-3.5-flash` and `gemini-3.1-pro-preview` are available in the Agent Platform console
- User switched to correct project (`gandg-arcade-reborn`, not `gen-lang-client-*`)

### 5. Google for Startups
- User applied to Google for Startups Cloud (startup.google.com/cloud)
- Potential for $100K-$350K in credits over 2 years
- Realistic expectation: may get a smaller package as a solo dev

---

## What Has NOT Been Done Yet

### Immediate (Next Session)
1. **Re-authenticate gcloud** — session expired, need `gcloud auth login`
2. **Test gemini-3.5-flash via API** — confirm it responds through both:
   - `generativelanguage.googleapis.com` (current path)
   - `us-central1-aiplatform.googleapis.com` (Vertex path for credits)
3. **Test on the actual cabinet** — deploy and verify Dewey, Engineering Bay, scores all work with 3.5 Flash
4. **Git commit and push** — all changes are local only right now

### Short-Term (This Week)
5. **Send billing support message** — template ready in session artifacts
6. **Check billing reports** — 10 test queries were sent through Vertex AI endpoint during this session; verify which SKU they billed under after 24-48h
7. **Verify gemini-3.5-flash availability on generativelanguage.googleapis.com** — confirmed on Vertex but not yet tested on AI Studio endpoint

### Medium-Term (Agent Builder Migration — 3-4 Sessions)
8. **Phase 1**: Create one data store with sample game docs, one grounded call, verify billing
9. **Phase 2**: Migrate Dewey, Engineering Bay, LoRa to Agent Builder
10. **Phase 3**: Monitor costs, prepare golden drive for cabinet duplication

---

## Architecture Overview

```
CURRENT (what is deployed now — all changes are local):
  Cabinet -> Supabase Edge -> generativelanguage.googleapis.com (gemini-3.5-flash)
  Credits: NOT applied

PLANNED (after Agent Builder migration):
  Cabinet -> Supabase Edge -> discoveryengine.googleapis.com (Agent Builder)
                              |-- Dewey Agent (grounded in game knowledge)
                              |-- Engineering Bay Agents (per-persona)
                              +-- LoRa Agent (crash patterns)
  Credits: $1,000 GenAI + Developer Program credits APPLY

  Lightweight tasks (scores, vision OCR) stay on direct Vertex:
  Cabinet -> Supabase Edge -> aiplatform.googleapis.com (gemini-3.5-flash)
  Credits: Developer Program credits APPLY
```

---

## Key Business Context

- G&G Arcade is a **registered business** (LLC/sole prop)
- Currently 1 test cabinet in office, preparing for duplication
- Each cabinet expected to cost $30-50/month in AI if using Pro models
- The $1,000 credit was the original reason for choosing Gemini
- User is open to GLM-5.2 (Zhipu AI, 744B, MIT license, $1.40/$4.40 per M tokens) as fallback if Google credits cannot be made to work
- User prefers American models but will follow the economics
- The rebuild to Agent Builder also **improves quality** (grounded responses from actual game manuals)

---

## Important Notes

1. **The comment on line 42 of engineering_bay/ai.py** still says "2.5 Flash for better instruction following" — should be updated to reflect 3.5 Flash
2. **GEMINI_MODEL env var** takes precedence everywhere via os.getenv() or process.env — the hardcoded values are fallback defaults
3. **The org policy** on gandgarcade.net (org 982358286576) blocks API key creation — does not matter for Agent Builder path (uses service account auth) but may need fixing if direct API keys are needed
4. **gemini-2.0-flash references** in scripts/run_gem_migration.js line 30 are in a SQL DEFAULT — this is a DB migration script and should be updated in a proper migration if the DB schema needs updating

---

## One-Line Status

All model references migrated to gemini-3.5-flash. Credit strategy verified via deep research. Agent Builder migration planned but not started — pending billing verification. Changes are local, not yet committed/pushed.
