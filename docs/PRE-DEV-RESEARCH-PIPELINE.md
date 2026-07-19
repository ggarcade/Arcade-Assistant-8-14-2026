# Pre-Development Research Pipeline

> **"That workflow that worked really well for us for applications."**
> Created: June 20, 2026 — Late night flow state session with Antigravity IDE.

## What This Is

A repeatable process that turns a vague application idea into a production-ready technical specification before any code is written. Uses multiple AI tools, each for what it's best at, to eliminate bad architecture decisions and wasted iterations.

## Why It Exists

The Arcade Assistant went through **seven iterations** before the current version. Most of those could have been avoided if the right architecture had been chosen on day one. This pipeline ensures the architecture is right before a single line of code is written.

---

## The Pipeline

```
Step 1: You have a vague idea
    ↓
Step 2: Query the Gem (backed by grounded notebooks)
    ↓
Step 3: Gem returns an architectural spec in proper terms
    ↓
Step 4: (Optional) 2-3 follow-up questions to close gaps
    ↓
Step 5: Hand the spec to your coding agent
    ↓
Step 6: Discuss only the remaining particulars
    ↓
Step 7: Build — with Ponytail on the code, Stitch on the UI
    ↓
Clean first iteration. No seven versions.
```

---

## How To Build The Notebooks

### Notebook 1: Architecture Fundamentals
**Purpose:** Patterns, structure, data design, engineering principles.

**How it was built:**
- Started with 58 curated search terms covering: architecture patterns, database design, API design, code principles, frontend patterns, operations, and scale.
- Each term loaded into NotebookLM as a web-sourced entry.
- Expanded to ~80 sources total.

**Reference file:** The original 58 terms are documented in [architecture_search_terms.md](file:///C:/Users/Dad%27s%20PC/.gemini/antigravity-ide/brain/27caf0a1-9193-46f6-8cf1-f8e0a5e642b7/architecture_search_terms.md)

### Notebook 2: Supabase Fundamentals
**Purpose:** RLS, Auth, Edge Functions, Realtime, migrations, storage, database patterns specific to the Supabase platform.

**How it was built:**
- Used an existing ChatGPT custom GPT that specializes in Supabase.
- Asked the GPT to generate **100 questions** about Supabase fundamentals.
- Grouped questions by category.
- Fed them into NotebookLM in batches of **10 questions at a time**.
- Each batch pulled ~7 websites as sources.
- Result: ~150 grounded, cited sources.

### Notebook 3: Authentication & Authorization
**Purpose:** RBAC, permissions, JWT, session management, access control patterns.

**How it was built:** Similar question-generation approach, focused specifically on auth patterns.

---

## How To Use The Notebooks

### Option A: Quick Spec (Single Notebook)
1. Open the Architecture Fundamentals notebook in NotebookLM.
2. Paste your vague idea as a question.
3. Take the output — it'll be a solid 80% architectural spec.
4. Ask 2-3 follow-up questions to close gaps.
5. Bring the result to your coding agent.

### Option B: Full Spec (Multi-Notebook Gem + Deep Research)
1. Create a Gemini Gem linked to all three notebooks.
2. Open a Gemini conversation with the Gem active.
3. Combine all notebook sources in the same conversation.
4. Paste your vague idea.
5. Run it as **Deep Research**.
6. The output will be a production-grade spec with:
   - Full database schema (DDL-ready)
   - Working SQL queries
   - RLS policies
   - API endpoint definitions
   - Real-time architecture
   - Hardware recommendations (if applicable)
   - Cited sources (20+ references)
7. Hand the spec to your coding agent — almost zero clarification needed.

---

## The Question-Generation Trick

The most powerful part of this workflow is using one AI to generate questions for another:

```
ChatGPT (domain expert GPT)
    → "Give me 100 questions about [topic] fundamentals"
        → Group by category
            → Feed 10 at a time into NotebookLM
                → NotebookLM pulls ~7 real websites per batch
                    → 70-150 grounded sources per notebook
```

This is how you build deep, citable knowledge bases fast. Each tool does what it's best at:

| Tool | Role |
|------|------|
| **ChatGPT custom GPT** | Knows the domain — generates the right questions you wouldn't think to ask |
| **NotebookLM** | Grounds AI-generated questions in real, citable web sources — removes hallucination |
| **Gemini Deep Research** | Synthesizes 150+ grounded sources into a single coherent specification |

---

## Results (Tested June 20, 2026)

**Test prompt (intentionally vague):**
> "I want to build an app that keeps track of all the machines in my arcade. When a machine goes down, the staff needs to know about it right away..."

| Run | Notebooks Used | Output Quality |
|-----|---------------|----------------|
| Run 1 | Architecture only | Solid architecture, correct pattern (monolithic MVC), clean schema. Missing: auth, specific endpoints. |
| Run 2 | Architecture only (re-run) | Consistent. Proved reliability. Same gaps. |
| Run 3 | Architecture only (refined) | API routes appeared (`GET`, `PATCH`, `POST`). Revenue metric improved. Supabase named. |
| **Run 4** | **All 3 notebooks + Gem + Deep Research** | **Production-grade spec: full DDL, working SQL with window functions, RLS policy matrix, Discord webhook trigger, tablet hardware comparison, zero-downtime migration patterns, 21 cited sources.** |

---

## Rules For Using This Pipeline

1. **Always run the pipeline before building.** No exceptions for new applications.
2. **The vague prompt is intentional.** Don't try to be technical — let the notebooks translate.
3. **Follow up 2-3 times** to close gaps, especially around auth and platform-specific details.
4. **The output is a starting point, not gospel.** Your coding agent will refine the particulars.
5. **Keep the notebooks updated.** When you learn something new (a pattern, a Supabase feature, a gotcha), add it as a source.

---

## Pairing With Other Standards

| Standard | When It Applies |
|----------|----------------|
| **This pipeline** | Before any new application — architecture and spec |
| **Ponytail (Lazy Senior Dev)** | During development — keeps backend code lean |
| **Stitch** | During development — handles GUI/visual design |
| **AGENTS.md protocols** | Always — security, RLS, sync, rolling logs |
