# Codex Task: Gemini Model Upgrade + Centralized Configuration

## Emergency Context

Google has sunset the `gemini-2.0-flash` model. It now returns HTTP 404:
> "This model models/gemini-2.0-flash is no longer available to new users."

This breaks ALL AI chat across Arcade Assistant. Every panel that calls
Gemini is down. Verified via live API test: `gemini-2.5-pro` returns
200 OK through our Supabase Edge Function proxy. All 2.0 variants
return 404.

---

## Code Quality Contract (MANDATORY — READ BEFORE WRITING ANY CODE)

Every line of code you produce MUST meet these standards. Violations
will be rejected on review.

### Readability

- Every variable name must describe its purpose. No single-letter names.
  No abbreviations unless they are universally understood (e.g., `url`,
  `id`, `config`).
- Every function must have a docstring or JSDoc comment explaining what
  it does, what it takes, and what it returns.
- Every import must be on its own line. No wildcard imports.
- No magic strings. If a string appears more than once, it must be a
  named constant.
- No deeply nested logic. Maximum 3 levels of indentation. If you need
  more, extract a helper function.
- Use blank lines to separate logical sections within a function.

### Auditability

- Every change must be traceable. If you move a value from one file to
  another, add a comment in the consuming file that says where the value
  comes from (e.g., `# Source of truth: backend/services/ai_config.py`).
- Do not silently change behavior. If a file previously used a different
  model string, add a comment noting the upgrade (e.g.,
  `# Upgraded from gemini-2.0-flash on 2026-05-31`).
- Preserve every existing comment and docstring that is unrelated to the
  model string change. Do not delete, rephrase, or move them.

### Safety

- Every import must be verified to work. Do not import from a module
  path that does not exist.
- Do not introduce circular imports. `ai_config.py` must import ONLY
  from the Python standard library (os, typing, etc.). It must NOT
  import from any other `backend/` module.
- Do not change function signatures in a way that breaks callers. If a
  function currently accepts `model: str = "gemini-2.0-flash"`, change
  the default value but keep the parameter name and type.
- Do not remove parameters, rename parameters, or change return types.
- Do not add new dependencies. Use only modules already imported in
  each file.

### Style

- Match the existing code style of each file exactly: same quote style
  (single vs double), same indentation (spaces vs tabs), same trailing
  newline convention.
- Python: follow PEP 8. Use double quotes for strings if the file uses
  double quotes. Use single quotes if the file uses single quotes.
- JavaScript: match the file's existing quote style and semicolon usage.
- No emojis anywhere — not in code, not in comments, not in strings,
  not in commit messages.
- No Unicode characters beyond basic ASCII in code or comments.
- No trailing whitespace on any line.

### Anti-Patterns (DO NOT DO THESE)

- Do NOT use `*` imports (`from module import *`)
- Do NOT inline model strings — always reference the constant
- Do NOT add try/except blocks around imports "just in case"
- Do NOT add TODO comments — this is a complete implementation
- Do NOT add print statements for debugging
- Do NOT modify any file not listed in the manifest
- Do NOT create test files — verification commands are provided
- Do NOT refactor or "improve" code beyond the scope of this task
- Do NOT change the behavior of any endpoint, only the model it uses
- Do NOT add type: ignore or noqa comments

---

## Objective

Two phases in one commit:

**Phase 1**: Replace every deprecated model string with `gemini-2.5-pro`
**Phase 2**: Centralize model config so future upgrades require changing
ONE line in ONE file

---

## Phase 2A: Create the Central Config (Do This First)

Create `backend/services/ai_config.py` — the single source of truth for
AI model configuration across the entire Python backend.

Write this file EXACTLY as specified. Do not add to it, do not subtract
from it, do not rearrange it:

```python
"""
Centralized AI model configuration for Arcade Assistant.

This module is the single source of truth for the Gemini model name
used by all backend services and routers. Every Python file that needs
a Gemini model string imports from here.

To upgrade the fleet to a new model:
  1. Change the default value of GEMINI_MODEL below, OR
  2. Set the GEMINI_MODEL environment variable at runtime.

History:
  2026-05-31  gemini-2.5-pro   (initial centralization, replacing
              gemini-2.0-flash which Google sunset with 404)
"""

import os

# ---------------------------------------------------------------------------
# Gemini Model — Single Source of Truth
# ---------------------------------------------------------------------------
# All backend services and routers import this constant instead of
# hardcoding a model string. The GEMINI_MODEL env var overrides at
# runtime without a code change.
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-pro")

# Derived endpoint for services that call Gemini directly (not via the
# Supabase Edge Function proxy). Constructed from GEMINI_MODEL so it
# stays in sync automatically.
GEMINI_ENDPOINT: str = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent"
)
```

---

## Phase 1 + 2B: Update Every Consumer

For each file below, make ONLY the changes described. Do not touch any
other lines. Match the existing style of each file.

---

### File 1 of 14: `backend/services/drive_a_ai_client.py`

**What to change:**

Add this import after the existing imports (after line 9):
```python
from backend.services.ai_config import GEMINI_MODEL
```

At line 132, change the default parameter value:
```python
# BEFORE:
        model: str = "gemini-2.0-flash",
# AFTER:
        model: str = GEMINI_MODEL,
```

Do not change anything else in this file. The function signature, the
docstring, the rest of the method body — all stay exactly as they are.

---

### File 2 of 14: `backend/services/engineering_bay/ai.py`

**What to change:**

Add this import after the existing imports:
```python
from backend.services.ai_config import GEMINI_MODEL, GEMINI_ENDPOINT
```

At lines 43-44, replace the local model variables:
```python
# BEFORE:
_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
_GEMINI_ENDPOINT = f"https://generativelanguage.googleapis.com/v1beta/models/{_GEMINI_MODEL}:generateContent"

# AFTER:
# Model config: source of truth is backend/services/ai_config.py
_GEMINI_MODEL = GEMINI_MODEL
_GEMINI_ENDPOINT = GEMINI_ENDPOINT
```

Do not remove the `os` import even if it appears unused after this
change — other code in the file may use it.

---

### File 3 of 14: `backend/services/score_announcer.py`

**What to change:**

Add this import after the existing imports:
```python
from backend.services.ai_config import GEMINI_MODEL, GEMINI_ENDPOINT
```

At lines 43-44, replace the hardcoded values:
```python
# BEFORE:
        self.gemini_model = "gemini-2.0-flash"
        self.gemini_endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{self.gemini_model}:generateContent"

# AFTER:
        # Model config: source of truth is backend/services/ai_config.py
        self.gemini_model = GEMINI_MODEL
        self.gemini_endpoint = GEMINI_ENDPOINT
```

---

### File 4 of 14: `backend/services/vision_score_service.py`

**What to change:**

Add this import after the existing imports:
```python
from backend.services.ai_config import GEMINI_MODEL, GEMINI_ENDPOINT
```

At lines 66-67, replace the hardcoded values:
```python
# BEFORE:
        self.gemini_model = "gemini-2.0-flash-exp"  # Fast vision model
        self.gemini_endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{self.gemini_model}:generateContent"

# AFTER:
        # Model config: source of truth is backend/services/ai_config.py
        # Upgraded from gemini-2.0-flash-exp on 2026-05-31
        self.gemini_model = GEMINI_MODEL
        self.gemini_endpoint = GEMINI_ENDPOINT
```

---

### File 5 of 14: `backend/services/remediation.py`

**What to change:**

Add this import after the existing imports:
```python
from backend.services.ai_config import GEMINI_MODEL
```

At line 150, replace the hardcoded model in the payload dict:
```python
# BEFORE:
        "model": "gemini-2.0-flash",

# AFTER:
        "model": GEMINI_MODEL,
```

---

### File 6 of 14: `backend/services/launch_remediation.py`

**What to change:**

Add this import after the existing imports:
```python
from backend.services.ai_config import GEMINI_MODEL, GEMINI_ENDPOINT
```

At lines 33-34, remove the local definitions and replace with comments:
```python
# BEFORE:
GEMINI_MODEL = "gemini-2.0-flash"
GEMINI_ENDPOINT = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"

# AFTER:
# GEMINI_MODEL and GEMINI_ENDPOINT imported from backend.services.ai_config
# (removed local definitions to centralize model configuration)
```

Because this file already uses the names `GEMINI_MODEL` and
`GEMINI_ENDPOINT` throughout its body, the import replaces the local
definitions with zero changes to any other line. Verify this is the
case — grep the file for `GEMINI_MODEL` and `GEMINI_ENDPOINT` usage
to confirm no breakage.

---

### File 7 of 14: `backend/routers/dewey.py`

**What to change:**

Add this import after the existing imports (near line 28):
```python
from backend.services.ai_config import GEMINI_MODEL
```

At line 183, change the default parameter value:
```python
# BEFORE:
    model: str = "gemini-2.0-flash",

# AFTER:
    model: str = GEMINI_MODEL,
```

At line 752, change the hardcoded model in the function call:
```python
# BEFORE:
            model="gemini-2.0-flash",

# AFTER:
            model=GEMINI_MODEL,
```

---

### File 8 of 14: `backend/routers/dewey_chat.py`

**What to change:**

Add this import after the existing imports:
```python
from backend.services.ai_config import GEMINI_MODEL
```

At line 397, change the env var fallback:
```python
# BEFORE:
        model=os.getenv("DEWEY_GEMINI_MODEL", "gemini-2.0-flash"),

# AFTER:
        model=os.getenv("DEWEY_GEMINI_MODEL", GEMINI_MODEL),
```

This preserves the per-panel env var override (`DEWEY_GEMINI_MODEL`)
while using the centralized default as the fallback.

---

### File 9 of 14: `gateway/services/remote_config.js`

**What to change:**

At line 21, update the DEFAULT_CONFIG fallback:
```javascript
// BEFORE:
        : 'gemini-2.0-flash',

// AFTER:
        : 'gemini-2.5-pro',
```

At line 127, update the JSDoc example:
```javascript
// BEFORE:
 * @returns {Promise<string>} Model identifier (e.g., 'gemini-2.0-flash')

// AFTER:
 * @returns {Promise<string>} Model identifier (e.g., 'gemini-2.5-pro')
```

---

### File 10 of 14: `gateway/adapters/gemini.js`

**What to change:**

At line 33:
```javascript
// BEFORE:
        model: process.env.GEMINI_MODEL || 'gemini-2.0-flash',

// AFTER:
        model: process.env.GEMINI_MODEL || 'gemini-2.5-pro',
```

At line 137:
```javascript
// BEFORE:
            model: process.env.GEMINI_MODEL || 'gemini-2.0-flash',

// AFTER:
            model: process.env.GEMINI_MODEL || 'gemini-2.5-pro',
```

---

### File 11 of 14: `gateway/routes/launchboxAI.js`

**What to change:**

At line 868:
```javascript
// BEFORE:
          model: result.model || 'gemini-2.0-flash',

// AFTER:
          model: result.model || 'gemini-2.5-pro',
```

At line 980:
```javascript
// BEFORE:
  const geminiModel = process.env.GEMINI_MODEL || 'gemini-2.0-flash';

// AFTER:
  const geminiModel = process.env.GEMINI_MODEL || 'gemini-2.5-pro';
```

---

### File 12 of 14: `gateway/routes/aiHealth.js`

**What to change:**

At line 34:
```javascript
// BEFORE:
  if (provider === 'gemini') return process.env.GEMINI_MODEL || 'gemini-2.0-flash';

// AFTER:
  if (provider === 'gemini') return process.env.GEMINI_MODEL || 'gemini-2.5-pro';
```

---

### File 13 of 14: `gateway/gems/aa-lora/tool_loop.js`

**What to change:**

At line 73:
```javascript
// BEFORE:
    let lastModel = 'gemini-2.0-flash';

// AFTER:
    let lastModel = 'gemini-2.5-pro';
```

---

### File 14 of 14: `supabase/functions/gemini-proxy/index.ts`

**What to change:**

At line 240:
```javascript
// BEFORE:
        const model = body.model || "gemini-2.0-flash";

// AFTER:
        const model = body.model || "gemini-2.5-pro";
```

---

### File 15 of 15: `frontend/src/services/controllerAI.js`

**What to change:**

At line 56:
```javascript
// BEFORE:
      model: 'gemini-2.0-flash',

// AFTER:
      model: 'gemini-2.5-pro',
```

---

## DO NOT TOUCH — Protected Files

These files must not be opened, read, or modified:

- `supabase/migrations/*.sql` — historical migrations
- `ROLLING_LOG.md` — historical session record
- `logs/*.md` — session logs
- `docs/` — reference documentation
- `prompts/handoffs/` — this prompt and others
- `.env` / `.env.example` / `.env.template` — environment files
- `backend/services/model_router.py` — Anthropic model router (separate concern)
- Any file in `node_modules/`, `dist/`, `__pycache__/`, or `.git/`
- Any file not explicitly listed in the manifest above

---

## Verification (Run ALL — Every Check Must Pass)

### Check 1: Python syntax (all 9 Python files must compile)
```bash
python -c "
import py_compile
files = [
    'backend/services/ai_config.py',
    'backend/services/drive_a_ai_client.py',
    'backend/services/engineering_bay/ai.py',
    'backend/services/score_announcer.py',
    'backend/services/vision_score_service.py',
    'backend/services/remediation.py',
    'backend/services/launch_remediation.py',
    'backend/routers/dewey.py',
    'backend/routers/dewey_chat.py',
]
for f in files:
    py_compile.compile(f, doraise=True)
    print(f'PASS: {f}')
print('All Python files compile successfully.')
"
```

### Check 2: Frontend build (must pass with zero errors)
```bash
cd frontend && npx vite build
```

### Check 3: Zero deprecated model references
```bash
grep -rn "gemini-2\.0" \
  backend/ gateway/ frontend/src/ supabase/functions/ \
  --include="*.py" --include="*.js" --include="*.jsx" --include="*.ts" \
  | grep -v node_modules | grep -v dist | grep -v __pycache__
```
Expected: ZERO results.

### Check 4: Zero gemini-2.5-flash references
```bash
grep -rn "gemini-2\.5-flash" \
  backend/ gateway/ frontend/src/ supabase/functions/ \
  --include="*.py" --include="*.js" --include="*.jsx" --include="*.ts" \
  | grep -v node_modules | grep -v dist | grep -v __pycache__
```
Expected: ZERO results.

### Check 5: Centralization audit — Python backend
```bash
grep -rn "gemini-2\.5-pro" \
  backend/ \
  --include="*.py" \
  | grep -v __pycache__
```
Expected: The string `gemini-2.5-pro` appears ONLY in
`backend/services/ai_config.py`. All other Python files must reference
the `GEMINI_MODEL` constant, not the raw string.

### Check 6: Import chain — no circular imports
```bash
python -c "from backend.services.ai_config import GEMINI_MODEL, GEMINI_ENDPOINT; print(f'Model: {GEMINI_MODEL}'); print(f'Endpoint: {GEMINI_ENDPOINT}')"
```
Must print the model and endpoint without any import errors.

---

## Commit

Single commit with this exact message:
```
Model upgrade: gemini-2.0-flash to 2.5-pro + centralize config in ai_config.py (15 files)
```

Do not create multiple commits. Do not amend existing commits. One
clean commit with all changes.
