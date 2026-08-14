# Start Arcade Assistant MCP bridge for cloud Grok connectors.
# - Local stdio MCP: tools/aa-mcp-bridge/server.py
# - Public transport: mcp-proxy Streamable HTTP (/mcp) + SSE (/sse)
# - Tunnel: mcp-proxy --tunnel (tunnel.gla.ma)
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\start-aa-mcp-bridge.ps1
#   powershell -File scripts\start-aa-mcp-bridge.ps1 -Port 8010
#
# Then in https://grok.com/connectors :
#   New Connector → Custom → paste <public>/mcp
#   Add header X-API-Key: <key from tools/aa-mcp-bridge/.api_key>

param(
    [int]$Port = 8010,
    [string]$BackendUrl = $(if ($env:AA_BACKEND_URL) { $env:AA_BACKEND_URL } else { "http://127.0.0.1:8000" }),
    [switch]$NoTunnel
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Server = Join-Path $Root "tools\aa-mcp-bridge\server.py"
$KeyFile = Join-Path $Root "tools\aa-mcp-bridge\.api_key"
$Python = (Get-Command python -ErrorAction Stop).Source

if (-not (Test-Path $Server)) {
    throw "MCP server missing: $Server"
}

# Persist a stable API key for the connector (not committed).
if (-not (Test-Path $KeyFile)) {
    $bytes = New-Object byte[] 24
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $key = ([Convert]::ToBase64String($bytes) -replace '[^a-zA-Z0-9]', 'x')
    Set-Content -Path $KeyFile -Value $key -Encoding ascii -NoNewline
    Write-Host "Created API key at $KeyFile"
}
$ApiKey = (Get-Content -Path $KeyFile -Raw).Trim()
if (-not $ApiKey) { throw "Empty API key file: $KeyFile" }

Write-Host "Checking backend at $BackendUrl/api/health ..."
try {
    $health = Invoke-RestMethod -Uri "$BackendUrl/api/health" -TimeoutSec 5
    Write-Host "Backend OK: status=$($health.status)"
} catch {
    Write-Warning "Backend health check failed. Bridge will start, but tools may error until backend is up."
    Write-Warning $_.Exception.Message
}

$env:AA_BACKEND_URL = $BackendUrl
$env:AA_MCP_TIMEOUT = $(if ($env:AA_MCP_TIMEOUT) { $env:AA_MCP_TIMEOUT } else { "30" })

$proxyArgs = @(
    "-y", "mcp-proxy",
    "--port", "$Port",
    "--host", "127.0.0.1",
    "--apiKey", $ApiKey,
    "--server", "stream"
)

if (-not $NoTunnel) {
    $proxyArgs += "--tunnel"
}

# Spawn: mcp-proxy ... -- python server.py
$proxyArgs += "--"
$proxyArgs += @($Python, $Server)

Write-Host ""
Write-Host "Starting mcp-proxy on 127.0.0.1:$Port"
Write-Host "Streamable HTTP endpoint (local): http://127.0.0.1:$Port/mcp"
Write-Host "API key header: X-API-Key: $ApiKey"
Write-Host "Grok Connectors: https://grok.com/connectors → New Connector → Custom"
Write-Host "Paste the PUBLIC https URL printed below, then append /mcp if missing."
Write-Host ""

Set-Location $Root
& npx @proxyArgs
