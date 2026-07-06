# CODE_STANDARD.md
## The Human-Auditable Code Standard

**Binding on every agent — human or AI — that writes, changes, or reviews code in this repository.**

> **One rule above all: write code a stranger can audit.** Someday a human engineer who has
> never seen this project — maybe the owner six months from now, maybe a hired contractor,
> maybe a different AI — has to open a file *cold* and understand **what it does** and **why**,
> with nobody narrating. Everything below serves that.
>
> These rules **override convenience, cleverness, and speed.** If the fast way breaks a rule,
> take the slow way. "It works" is not the bar. **"It works, and the next person can see how
> and why"** is the bar.

---

### Plain-language vocabulary (so we all mean the same thing)
- **Auditable** — a person seeing this code for the first time can trace *what happens* and *why*, on their own.
- **Fail loud** — when something goes wrong, the code makes noise (a log + a visible error). The opposite is a *silent* failure that returns a fake "success."
- **Single source of truth** — each setting/value is defined in exactly ONE place; everything else reads from it.
- **The "why"** — the one-line reason a strange piece of code exists, usually the thing that broke and forced it.

---

## Rule 1 — Fail loud. Never hide a failure.
A silent wrong answer is worse than a loud error. Always.

**Forbidden:**
- ❌ Bare `except: pass` / `except Exception: pass` — swallowing an error with no log and no re-raise.
- ❌ `... or ""` / `or None` / `or []` used to paper over a failed call so it *looks* like it succeeded.
- ❌ Returning an empty/default value on error without logging it.
- ❌ A catch-all `try` wrapped around a huge block, so you can't tell what actually failed.

**Required:**
- ✅ Catch the *specific* error you expect; let the unexpected surface.
- ✅ On failure: `log` it with context (what you were doing, the inputs, the real error), THEN handle or re-raise.
- ✅ An operator/user-facing failure must be *visible* — never a blank screen, never a fake-OK `200`.

> **Real example from this repo:** Dewey returned HTTP 200 with an empty answer because
> `_extract_ai_text(result) or ""` turned a model failure into a fake-success empty string, and an
> `except Exception: pass` ate the trail. The appliance looked "fine" while saying nothing, and the
> next engineer chased a "401" that didn't exist. **That** is the bug this rule prevents.

---

## Rule 2 — Don't lie. The code and the repo must match what actually runs.
The most expensive bugs come from a repo that misrepresents reality.

**Required:**
- ✅ **One source of truth per value.** A model name, URL, port, or key lives in ONE place; everything else reads it.
- ✅ **Committed must equal deployed.** If you change a deployed edge function, secret, config, or env, commit it. The repo must never imply behavior production doesn't have — or vice-versa.
- ✅ Names mean what they say. No dead code posing as live; no comment that's no longer true.

**Forbidden:**
- ❌ Hardcoding a second copy of a value that already lives somewhere authoritative.
- ❌ Leaving a stale doc/comment/name that describes how it *used* to work.
- ❌ "I'll commit it later." Drift starts the moment you don't.

> **Real examples in this repo today:** the Dewey model is written **four different ways** across
> `.env` (`gemini-2.5-flash`), Supabase `panel_config` (`gemini-2.5-pro`), and two agent docs
> (`gemini-2.0-flash`). And the live `gemini-proxy` enforces auth while its committed source says
> `verify_jwt = false` with no auth code. Both are this rule being broken — fix them on sight.

---

## Rule 3 — Leave the why.
Ugly code that explains itself is auditable. Clever code that doesn't is a trap.

**Required:**
- ✅ Every workaround, magic number, regex, special-case, or non-obvious branch gets a **one-line comment saying WHY** — ideally naming what broke that forced it.
- ✅ Write the comment for the stranger reading it cold, not for yourself today.

```python
# ❌ unauditable — nobody knows why this exists
if ("brain" + "trust") in reply.lower():
    reply = media_reply

# ✅ auditable — same code, now legible
# Gemini sometimes echoes the literal phrase "brain trust" from the system prompt
# instead of answering; treat that as an empty reply and substitute media. (seen 2026-03)
if ("brain" + "trust") in reply.lower():
    reply = media_reply
```

The hack can stay. The *mystery* is what costs you, and removing the mystery is nearly free.

---

## Definition of Done — a change is NOT finished until ALL of these are true
- [ ] No new silent failure paths (no bare `except`, no swallowing `or`-default, no fake-OK return).
- [ ] Every failure path **logs with context**; user-facing errors are clean (no internal URLs, keys, or raw stack noise).
- [ ] Every value touched has a **single source of truth**.
- [ ] Anything **deployed is committed**; the repo matches reality.
- [ ] Every non-obvious line has its **"why."**
- [ ] You **actually ran/verified** the change and reported what you observed — including anything that failed. "Should work" is not verification.

---

## Session-end Git Discipline
At the end of every meaningful prompt or work session:
- Run `git status --short` and account for every changed file.
- Run focused tests for the touched subsystem.
- Run `git diff --check` before staging.
- Stage by subsystem or intent, not by convenience.
- Commit completed work before starting the next panel or feature pass.
- Keep generated `frontend/dist` assets in their own build commit.
- Do not commit local cabinet state, temporary tool output, secrets, or clone-hostile absolute paths.

---

## For AI agents specifically (read this twice)
Your built-in bias is **"make it work now / don't crash."** That exact bias is what produces hidden
failures and snowflake error messages. In this repo you **override it:**
- Prefer the **boring, standard, traceable** way over the clever shortcut. Standard errors are debuggable; clever ones aren't.
- If you *must* take a shortcut, **say so out loud** in your summary and mark it with a `# SHORTCUT:` comment so a human can find it.
- **Never claim "done" without verifying**, and never report success you didn't observe. If it failed, say it failed and show the output.
- When in doubt, make the failure **louder and the reason clearer** — never quieter.

*This standard exists because an arcade cabinet has to just work, and because the person who
maintains it next deserves to understand it without a guide. Honor both.*
