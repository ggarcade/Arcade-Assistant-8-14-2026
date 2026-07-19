# Codex Task: Fix Dewey Empty Responses + Resilience

## Context

Dewey chat is partially working. The auth issue is fixed. The
`panel_config` table has the correct model (`gemini-2.5-pro`). The
full request chain works:

    Frontend → Gateway:8787 → FastAPI:8000 → Supabase gemini-proxy → Gemini API

But Dewey frequently returns **empty responses**. When the user sends
"What year was Space Invaders released?", the backend returns:
```json
{"done": true}
```
No text. The user sees "I'm having trouble connecting."

## Root Cause

`gemini-2.5-pro` uses internal "thinking" tokens that consume part of
the `max_tokens` budget before generating visible output. With
`max_tokens=1024` (current default), the model may spend all 1024
tokens on thinking and produce 0 visible output tokens.

When the AI returns empty text, `_call_gemini_custom` raises:
```python
raise ValueError("Gemini proxy returned an empty Dewey response")
```
This propagates to the `/chat` endpoint as an HTTP 500, which the
frontend displays as "I'm having trouble connecting."

## Codebase Location

All files are at:
```
W:\Arcade Assistant Master Build\Arcade Assistant Local\
```

Do NOT modify files in `c:\Users\Dad's PC\Desktop\AI-Hub\` — that is
the development checkout, not the live runtime.

---

## Changes Required

### Change 1: Increase max_tokens defaults

**File**: `backend/routers/dewey_chat.py`

Find and update these constants (around line 310):
```python
# BEFORE:
_DEWEY_CHAT_DEFAULT_MAX_TOKENS = 1024

# AFTER:
# gemini-2.5-pro uses internal thinking tokens that consume budget
# before generating visible text. 4096 gives enough headroom for
# both thinking and a substantive response.
_DEWEY_CHAT_DEFAULT_MAX_TOKENS = 4096
```

Also update `_DEWEY_INTENT_MAX_TOKENS` (same area):
```python
# BEFORE:
_DEWEY_INTENT_MAX_TOKENS = 1024

# AFTER:
# Intent classification is short but still needs thinking headroom
_DEWEY_INTENT_MAX_TOKENS = 2048
```

### Change 2: Add retry-on-empty in _call_gemini_custom

**File**: `backend/routers/dewey_chat.py`

Find `_call_gemini_custom` (around line 1305) and add a single retry
when the response is empty:

```python
# BEFORE:
def _call_gemini_custom(
    messages: List[Dict[str, str]],
    *,
    max_tokens: int = _DEWEY_CHAT_DEFAULT_MAX_TOKENS,
    temperature: float = 0.1,
) -> str:
    """Call Dewey's Gemini-backed AI path and return visible assistant text."""
    client = SecureAIClient()
    cabinet_id = os.environ.get("AA_DEVICE_ID") or client.cabinet_id or "unknown-cabinet"
    result = client.call_ai(
        panel="dewey",
        messages=messages,
        cabinet_id=cabinet_id,
        max_tokens=max_tokens,
        temperature=temperature,
    )
    reply = _extract_ai_text(result)
    if not reply:
        raise ValueError("Gemini proxy returned an empty Dewey response")
    return reply

# AFTER:
def _call_gemini_custom(
    messages: List[Dict[str, str]],
    *,
    max_tokens: int = _DEWEY_CHAT_DEFAULT_MAX_TOKENS,
    temperature: float = 0.1,
) -> str:
    """Call Dewey's Gemini-backed AI path and return visible assistant text.

    gemini-2.5-pro sometimes consumes the entire max_tokens budget on
    internal thinking and produces zero visible output. When this
    happens, retry once with a larger budget before giving up.
    """
    client = SecureAIClient()
    cabinet_id = os.environ.get("AA_DEVICE_ID") or client.cabinet_id or "unknown-cabinet"

    # First attempt
    result = client.call_ai(
        panel="dewey",
        messages=messages,
        cabinet_id=cabinet_id,
        max_tokens=max_tokens,
        temperature=temperature,
    )
    reply = _extract_ai_text(result)
    if reply:
        return reply

    # Retry with doubled budget if first attempt produced empty text
    logger.warning(
        "[Dewey] Empty response on first attempt (max_tokens=%d), "
        "retrying with doubled budget",
        max_tokens,
    )
    retry_budget = min(max_tokens * 2, 8192)
    result = client.call_ai(
        panel="dewey",
        messages=messages,
        cabinet_id=cabinet_id,
        max_tokens=retry_budget,
        temperature=temperature,
    )
    reply = _extract_ai_text(result)
    if reply:
        return reply

    raise ValueError("Gemini proxy returned empty Dewey response after retry")
```

### Change 3: Add fallback in _resolve_panel_config

**File**: `backend/services/drive_a_ai_client.py`

Find `_resolve_panel_config` (around line 182). Currently the except
block raises `PanelConfigNotFound`. Add a fallback that uses local
defaults when Supabase is unreachable:

```python
# BEFORE (in the except block):
        except Exception as exc:
            logger.exception(
                "Failed resolving panel_config for panel=%s cabinet_id=%s",
                panel,
                cabinet_id,
            )
            raise PanelConfigNotFound(panel, cabinet_id) from exc

# AFTER:
        except Exception as exc:
            logger.warning(
                "panel_config lookup failed for panel=%s cabinet_id=%s, "
                "falling back to local defaults: %s",
                panel,
                cabinet_id,
                exc,
            )
            # Fallback: use centralized model config when Supabase
            # is unreachable. This keeps Dewey (and other panels)
            # working during network outages.
            from backend.services.ai_config import GEMINI_MODEL
            fallback = {
                "panel": panel,
                "provider": "gemini",
                "model": GEMINI_MODEL,
                "enabled": True,
            }
            with self._cache_lock:
                self._panel_config_cache[default_key] = dict(fallback)
            return dict(fallback)
```

Note: The import is inside the except block to avoid circular imports.

### Change 4: Sanitize error messages in /chat endpoint

**File**: `backend/routers/dewey_chat.py`

Find the except block in the `/chat` endpoint (around line 1660):

```python
# BEFORE:
    except Exception as exc:
        logger.exception("Dewey chat failed")
        raise HTTPException(status_code=500, detail=f"Dewey chat failed: {exc}") from exc

# AFTER:
    except Exception as exc:
        logger.exception("Dewey chat failed")
        # Never expose internal URLs or error details to the user
        raise HTTPException(
            status_code=500,
            detail="Dewey chat is temporarily unavailable. Please try again in a moment.",
        ) from exc
```

---

## DO NOT TOUCH

- Any files outside `backend/routers/dewey_chat.py` and
  `backend/services/drive_a_ai_client.py`
- Any other panel's code
- The gateway or frontend
- Edge Functions or Supabase migrations
- ROLLING_LOG.md, logs/, docs/

## Code Quality Rules

- Every variable name must describe its purpose
- Every function must have a docstring
- Every import on its own line
- No magic strings — use named constants
- Match existing code style (quotes, indentation, spacing)
- No emojis in code or comments
- Add a comment explaining WHY for every changed line

## Verification

1. Python syntax check:
```bash
python -c "import py_compile; py_compile.compile('backend/routers/dewey_chat.py', doraise=True); py_compile.compile('backend/services/drive_a_ai_client.py', doraise=True); print('PASS')"
```

2. Direct backend test (must return text, not empty):
```bash
curl -X POST http://localhost:8000/api/local/dewey/chat \
  -H "X-Scope: state" \
  -H "Content-Type: application/json" \
  -d '{"message":"What year was Pac-Man released?","user_name":"Test"}' \
  --max-time 60
```

3. Verify no empty response path:
```bash
grep -n "Gemini proxy returned an empty" backend/routers/dewey_chat.py
```
Should show the retry version, not the original.

## Commit

Single commit:
`Dewey: increase max_tokens for gemini-2.5-pro thinking, add retry-on-empty, fallback config, sanitize errors`
