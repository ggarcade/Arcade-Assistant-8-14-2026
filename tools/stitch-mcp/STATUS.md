# Stitch MCP Status

Date: 2026-06-24

## Scope

- Read-only verification of the existing `StitchMCP` entry in `C:\Users\Dad's PC\.gemini\config\mcp_config.json`.
- No Stitch config values were changed.
- API keys and headers were not printed or copied into this report.

## Reference Check

- Google Stitch Antigravity codelab: https://codelabs.developers.google.com/design-to-code-with-antigravity-stitch
- The codelab confirms the expected setup shape: use the Stitch MCP server, provide a Stitch API key, and verify by listing Stitch projects from the client.

## Inspector Result

Direct Inspector run against the configured file failed before launching the server:

```text
Invalid JSON in config file: Unexpected token U+FEFF
```

The existing MCP config starts with a UTF-8 BOM. PowerShell JSON parsing accepts it, but the MCP Inspector CLI rejects it.

To keep the configured file unchanged, the follow-up test used a temporary BOM-free copy with the same server entries. That reached the `StitchMCP` server, but `tools/list` failed:

```text
Failed to list tools: can't resolve reference #/$defs/ScreenInstance from id #
```

## Current Status

- Connection status: partial. The server can be launched through Inspector when the config is supplied without a BOM.
- Available tools: not returned because `tools/list` failed on the schema reference above.
- API-key validity: not conclusively verified. There was no explicit invalid-key or unauthorized response, but the schema failure stopped the inspection before a project-list call could be attempted.
- Config action: none. The current `StitchMCP` config was left as-is.

## Follow-Up

- If Inspector compatibility is required, remove the BOM from `mcp_config.json` or run Inspector against a generated BOM-free copy.
- If `tools/list` must work in Inspector, check whether the installed Stitch MCP server version emits MCP schemas with unresolved `$defs` references for `ScreenInstance`.
