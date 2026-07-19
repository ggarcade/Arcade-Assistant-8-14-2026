param(
  [Parameter(ValueFromRemainingArguments = $true)]
  [string[]]$BrowserArgs
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $PSCommandPath
node (Join-Path $ScriptDir "browser-control.js") @BrowserArgs
exit $LASTEXITCODE
