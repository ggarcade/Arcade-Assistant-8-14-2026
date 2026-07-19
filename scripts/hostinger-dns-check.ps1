<#
.SYNOPSIS
    Hostinger DNS Check - Verifies DNS, SSL, and HTTP status for project domains.

.DESCRIPTION
    Pure CLI diagnostic (no browser needed) that checks:
    - DNS resolution (A records, CNAME, MX)
    - SSL certificate status
    - HTTP response codes
    - Response times

    Designed for quick domain troubleshooting without consuming tokens
    on browser automation.

.EXAMPLE
    .\scripts\hostinger-dns-check.ps1
#>

$ErrorActionPreference = "Continue"

$domains = @(
    @{ Name = "gandgarcade.net"; Purpose = "Community Hub - WordPress on Hostinger" },
    @{ Name = "www.gandgarcade.net"; Purpose = "WWW redirect" },
    @{ Name = "ggarcadeai.com"; Purpose = "Sales Funnel - React app" },
    @{ Name = "www.ggarcadeai.com"; Purpose = "WWW redirect" }
)

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  HOSTINGER DNS & HEALTH CHECK" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
Write-Host ""

foreach ($domain in $domains) {
    Write-Host "--- $($domain.Name) ---" -ForegroundColor Yellow
    Write-Host "  Purpose: $($domain.Purpose)" -ForegroundColor DarkGray
    
    # DNS Resolution
    try {
        $dns = Resolve-DnsName $domain.Name -Type A -ErrorAction Stop 2>$null
        foreach ($record in $dns) {
            if ($record.Type -eq "A") {
                Write-Host "  DNS A     : $($record.IPAddress)" -ForegroundColor Green
            } elseif ($record.Type -eq "CNAME") {
                Write-Host "  DNS CNAME : $($record.NameHost)" -ForegroundColor Green
            }
        }
    } catch {
        Write-Host "  DNS       : RESOLUTION FAILED" -ForegroundColor Red
    }
    
    # SSL Check (port 443)
    try {
        $tcp = New-Object System.Net.Sockets.TcpClient
        $tcp.ConnectAsync($domain.Name, 443).Wait(3000) | Out-Null
        if ($tcp.Connected) {
            $ssl = New-Object System.Net.Security.SslStream($tcp.GetStream(), $false)
            try {
                $ssl.AuthenticateAsClient($domain.Name)
                $cert = $ssl.RemoteCertificate
                if ($cert) {
                    $expiry = [DateTime]::Parse($cert.GetExpirationDateString())
                    $daysLeft = ($expiry - (Get-Date)).Days
                    $color = if ($daysLeft -gt 30) { "Green" } elseif ($daysLeft -gt 7) { "Yellow" } else { "Red" }
                    Write-Host "  SSL       : Valid, expires $($expiry.ToString('yyyy-MM-dd')) ($daysLeft days)" -ForegroundColor $color
                }
            } catch {
                Write-Host "  SSL       : HANDSHAKE FAILED" -ForegroundColor Red
            }
            $ssl.Dispose()
        } else {
            Write-Host "  SSL       : PORT 443 UNREACHABLE" -ForegroundColor Red
        }
        $tcp.Dispose()
    } catch {
        Write-Host "  SSL       : CONNECTION FAILED" -ForegroundColor Red
    }
    
    # HTTP Check
    try {
        $stopwatch = [System.Diagnostics.Stopwatch]::StartNew()
        $response = Invoke-WebRequest -Uri "https://$($domain.Name)" -UseBasicParsing -TimeoutSec 10 -MaximumRedirection 0 -ErrorAction Stop 2>$null
        $stopwatch.Stop()
        Write-Host "  HTTP      : $($response.StatusCode) ($($stopwatch.ElapsedMilliseconds)ms)" -ForegroundColor Green
    } catch {
        if ($_.Exception.Response) {
            $status = [int]$_.Exception.Response.StatusCode
            Write-Host "  HTTP      : $status (redirect or error)" -ForegroundColor $(if ($status -ge 300 -and $status -lt 400) { "Yellow" } else { "Red" })
        } else {
            Write-Host "  HTTP      : UNREACHABLE" -ForegroundColor Red
        }
    }
    
    # MX Records (only for primary domains)
    if ($domain.Name -notmatch '^www\.') {
        try {
            $mx = Resolve-DnsName $domain.Name -Type MX -ErrorAction Stop 2>$null
            foreach ($record in $mx) {
                if ($record.Type -eq "MX") {
                    Write-Host "  MX        : $($record.NameExchange) (priority: $($record.Preference))" -ForegroundColor DarkCyan
                }
            }
        } catch {
            Write-Host "  MX        : No MX records" -ForegroundColor DarkGray
        }
    }
    
    Write-Host ""
}

Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  CHECK COMPLETE" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""
