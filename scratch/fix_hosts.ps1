$hostsPath = "C:\Windows\System32\drivers\etc\hosts"
$content = Get-Content $hostsPath -Raw
$content = $content -replace '#\t127\.0\.0\.1       localhost', "`t127.0.0.1       localhost"
$content = $content -replace '#\t::1             localhost', "`t::1             localhost"
Set-Content -Path $hostsPath -Value $content -NoNewline
Write-Host "Hosts file updated. Verifying..."
Select-String -Path $hostsPath -Pattern "localhost"
