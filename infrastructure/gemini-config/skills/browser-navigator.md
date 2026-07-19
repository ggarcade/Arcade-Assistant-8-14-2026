# Browser Navigator — Agent Protocols

## Purpose
This skill defines the protocols for how any AI agent navigates the web on behalf of the user (Gregory Ferguson / G&G Arcade). The user is the strategist; the agent is the executor.

## Browser Tool
All browser interaction uses the CLI at:
```
node "C:\Users\Dad's PC\Desktop\AI-Hub\tools\browser-mcp\browser-control.js" <command> [args]
```

### Available Commands
| Command | Usage | Description |
|---------|-------|-------------|
| `launch` | `launch` | Start or reconnect to Chrome |
| `navigate` | `navigate <url>` | Go to a URL |
| `screenshot` | `screenshot [name.png]` | Viewport screenshot |
| `screenshot-full` | `screenshot-full [name.png]` | Full-page screenshot |
| `screenshot-el` | `screenshot-el <selector> [name.png]` | Screenshot one element |
| `click` | `click <selector> [--wait-nav [timeout]]` | Click an element, optionally waiting for navigation |
| `type` | `type <selector> <text>` | Type into a field |
| `select` | `select <selector> <value>` | Select dropdown option by value or visible text |
| `upload` | `upload <selector> <filepath>` | Upload a local file to a file input |
| `wait` | `wait <selector> [timeout]` | Wait for an element to appear |
| `wait-nav` | `wait-nav [timeout]` | Wait for the next page navigation |
| `wait-text` | `wait-text <text> [timeout] [selector]` | Wait for visible text substring |
| `tabs` | `tabs` | List open tabs |
| `tab` | `tab <index>` | Switch to a tab |
| `new-tab` | `new-tab [url]` | Open a new tab, optionally with a URL |
| `close-tab` | `close-tab [index]` | Close current tab or a tab by index |
| `frame` | `frame <index\|name\|selector>` | Target an iframe for element commands |
| `frame-top` | `frame-top` | Return element commands to the top page |
| `fill-form` | `fill-form <json-file>` | Fill selector-keyed JSON form data |
| `form-state` | `form-state [selector]` | Dump current form values |
| `form-map` | `form-map [selector]` | Map fields and copy-pasteable selectors |
| `describe` | `describe <selector>` | Inspect an element before acting |
| `eval-file` | `eval-file <script.js>` | Run JavaScript from a file |
| `key` | `key <key> [count]` | Press a keyboard key up to 100 times |
| `dismiss-alert` | `dismiss-alert [accept\|dismiss\|text]` | Configure next dialog action |
| `network` | `network <start\|stop\|show\|clear>` | Capture or inspect network responses |
| `run` | `run <json-file> [--continue-on-error]` | Run multi-step browser script |
| `retry` | `retry "<command>" [attempts] [delay]` | Retry a flaky command |
| `pdf` | `pdf <filename>` | Save current page as PDF |
| `cookies` | `cookies [domain]` | List cookie names/counts without values |
| `highlight` | `highlight <selector>` | Add a red outline to an element |
| `scroll` | `scroll <up\|down> [px]` | Scroll the page |
| `text` | `text [selector]` | Extract text content |
| `eval` | `eval <js>` | Run JavaScript |
| `status` | `status` | Session health check |
| `url` | `url` | Current URL + title |
| `back` | `back` | Navigate back |
| `forward` | `forward` | Navigate forward |
| `reload` | `reload` | Reload page |
| `close` | `close` | Close browser |

## Navigation Protocols

### Protocol 1 — "Go To" (Navigation)
Trigger: User says "go to [site]" or "check [service]"
1. Launch browser (if not running)
2. Navigate to URL
3. Screenshot and show
4. Report what you see

### Protocol 2 — "Show Me" (Visual Inspection)
Trigger: User says "show me [something]"
1. Navigate to relevant page
2. Screenshot (viewport or full-page)
3. Describe in plain language
4. Highlight anomalies

### Protocol 3 — "Do This" (Execution)
Trigger: User says "do [action] on [service]"
1. Navigate to service
2. **State exactly what you will click/change BEFORE doing it**
3. **Wait for "go ahead" on anything destructive** (deletes, billing, plan changes)
4. Execute
5. Screenshot result

### Protocol 4 — "Bridge" (Cross-Service)
Trigger: User describes work spanning multiple services
1. Mini-plan with numbered steps
2. Work through each service sequentially
3. Screenshot key moments
4. Confirm end-to-end

### Protocol 5 — "Status" (Health Check)
Trigger: User says "what's going on with [service]"
1. Navigate to dashboard
2. Check alerts, errors, usage
3. Plain-language summary
4. Flag items needing attention

## Persistent Sessions
- Chrome profile: `AI-Hub/tools/browser-mcp/chrome-profile/`
- `.gitignore`'d — never touches GitHub
- Sessions survive browser restarts
- User logs in ONCE per service
- Use `tabs`, `tab`, `new-tab`, and `close-tab` for multi-page workflows instead of losing form state.
- Use `cookies [domain]` only to confirm session presence; cookie values are never printed.
- Runtime state files such as `.browser-frame-context.json`, `.browser-network-*.json`, and `.browser-last-dialog.json` are ignored and local only.
- After `frame <...>`, selector commands target that iframe until `frame-top` is run.

## Structured Form Data
- Template-only patent data lives in `AI-Hub/tools/browser-mcp/patent-data/*.example.json`.
- Filled files should use names like `inventor-info.local.json` or `application-data.filled.json`; these are ignored by Git.
- `fill-form <json-file>` expects selector-keyed JSON. Strings/numbers fill text inputs, booleans set checkboxes/radios, `{ "type": "select", "value": "..." }` selects dropdowns, and `{ "type": "upload", "path": "..." }` uploads files.
- `form-map [selector]` prints selectors that should work verbatim in `click`, `type`, `select`, `describe`, and related commands. Selector priority is `#id`, then `[name="..."]`, then a CSS path fallback.
- `wait-text` is substring-based. It matches dynamic text like `Your Application Number is 63/123456` when waiting for `Application Number`.
- `run <json-file>` stops on first error by default. Add `--continue-on-error` when later diagnostic steps, especially screenshots, should still run.

## Key Service URLs
| Service | URL |
|---------|-----|
| Google | accounts.google.com |
| Supabase | supabase.com/dashboard |
| GitHub | github.com |
| Hostinger | hpanel.hostinger.com |
| Manus | manus.im |
| Google Cloud | console.cloud.google.com |
| Firebase | console.firebase.google.com |
| ElevenLabs | elevenlabs.io |
| AI Studio | aistudio.google.com |

## Anti-Detection
- User-agent: Chrome 136
- `--disable-blink-features=AutomationControlled`
- `--disable-infobars`
- `navigator.webdriver` removed
- `ignoreDefaultArgs: ["--enable-automation"]`

## Safety Rules
1. NEVER enter passwords or credentials — user does this manually
2. NEVER delete data without explicit user approval
3. NEVER change billing/payment settings without explicit user approval
4. Always screenshot BEFORE and AFTER destructive actions
5. If a session expires, tell the user and navigate to the login page for them
6. NEVER submit Patent Center filings, fee payments, declarations, or legal certifications without explicit same-turn user approval
7. For Patent Center, use browser automation only for supervised form navigation, dry runs, uploads, screenshots, and confirmation-page capture
8. `form-state` masks password values, but still avoid collecting credentials
9. `dismiss-alert` defaults to accepting surprise dialogs and logs the text locally so pages do not freeze
