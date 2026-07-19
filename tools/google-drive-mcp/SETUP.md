# Google Drive MCP Setup

This MCP server lets Antigravity search Google Drive and read files through
Google Drive's readonly OAuth scope. Keep OAuth files outside the repo.

## Configured Paths

The Gemini MCP config points Google Drive credentials here:

```text
C:\Users\Dad's PC\.gemini\mcp-secrets\gdrive\gcp-oauth.keys.json
C:\Users\Dad's PC\.gemini\mcp-secrets\gdrive\credentials.json
```

Do not commit either file.

## One-Time Google Cloud Setup

1. Open Google Cloud Console and select or create the project Greg wants to use.
2. Enable the Google Drive API.
3. Configure an OAuth consent screen.
4. Add this OAuth scope:

```text
https://www.googleapis.com/auth/drive.readonly
```

5. Create an OAuth Client ID with application type `Desktop App`.
6. Download the OAuth client JSON.
7. Save it as:

```text
C:\Users\Dad's PC\.gemini\mcp-secrets\gdrive\gcp-oauth.keys.json
```

## One-Time Local Auth

Run this from PowerShell after the OAuth client file exists:

```powershell
$env:GDRIVE_OAUTH_PATH = "C:\Users\Dad's PC\.gemini\mcp-secrets\gdrive\gcp-oauth.keys.json"
$env:GDRIVE_CREDENTIALS_PATH = "C:\Users\Dad's PC\.gemini\mcp-secrets\gdrive\credentials.json"
npx -y @modelcontextprotocol/server-gdrive auth
```

Complete the browser consent flow. The server will save the resulting OAuth
credentials to `credentials.json` in the same user-local secret folder.

## MCP Tools

The package exposes:

- `search`: search Drive files by query.
- `gdrive:///<file_id>` resources: read files by ID.

Google Workspace files are exported by the server: Docs to Markdown, Sheets to
CSV, Slides to plain text, and Drawings to PNG.
