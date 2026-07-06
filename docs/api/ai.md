# AI Chat API

Legacy compatibility route. Current persona traffic should prefer
`/api/local/{persona}/chat` instead of this generic gateway endpoint.
This route is disabled by default and only available when
`AA_LEGACY_AI_CHAT_ENABLED=true`.

Path: POST /api/ai/chat

Status
- Legacy compatibility surface
- Disabled by default
- Enable only with `AA_LEGACY_AI_CHAT_ENABLED=true`
- Preferred replacements include:
  - `/api/local/dewey/chat`
  - `/api/local/chuck/chat`
  - `/api/local/vicky/chat`

Headers
- Content-Type: application/json
- x-scope: state (preferred for legacy callers)

Request Body
{
  "provider": "claude" | "gpt",
  "messages": [
    { "role": "system" | "user" | "assistant", "content": "..." }
  ],
  "temperature": 0.0,
  "max_tokens": 1024,
  "timeout_ms": 20000,
  "metadata": { "panel": "legacy-api", "requestId": "..." }
}

Response 200 (normalized)
{
  "id": "chat_01H...",
  "provider": "claude",
  "created": 1738000000,
  "message": { "role": "assistant", "content": "..." },
  "usage": { "prompt_tokens": 123, "completion_tokens": 456, "total_tokens": 579 }
}

Errors (JSON)
- 410 { "code":"LEGACY_AI_CHAT_DISABLED", "message":"Legacy AI chat route is disabled.", "guidance": { ... } }
- 400 { "code":"BAD_REQUEST", "message":"...", "details": { ... } }
- 401 { "code":"UNAUTHORIZED", "message":"Missing or invalid credentials" }
- 429 { "code":"RATE_LIMITED", "message":"...", "retry_after_ms": 5000 }
- 500 { "code":"PROVIDER_ERROR", "message":"Upstream error", "request_id":"rqd_..." }
- 501 { "code":"NOT_CONFIGURED", "message":"Provider not configured" }

Rate limits & timeouts
- Per-request timeout_ms is clamped to [3000, AI_TIMEOUT_MS_MAX].
- Exponential backoff on 429 (base AI_RETRY_BASE_MS, up to AI_RETRY_MAX_ATTEMPTS).

Redaction policy
- Never log API keys, Authorization headers, or full prompts.
- Redact email/phone/IP with `***` in traces.
- Keep request_id, provider, latency, token counts.

Streaming (legacy compatibility)
- GET /api/ai/chat/stream (SSE) - legacy generic stream surface; disabled by default unless `AA_LEGACY_AI_CHAT_ENABLED=true`.
