<#
.SYNOPSIS
  Publish the locally running ArchivalIQ at a free public HTTPS URL (Cloudflare Quick Tunnel).

.DESCRIPTION
  Zero cost, no account, no AWS. Downloads cloudflared (user folder) on first use, starts an
  outbound-only tunnel to http://127.0.0.1:8000 and prints the https://*.trycloudflare.com URL.
  The site is reachable only while this laptop, Docker and the tunnel are running; the URL
  changes every time the tunnel restarts. Sign-in is required for all console pages.

.PARAMETER Stop
  Stop a running tunnel.
#>
param([switch]$Stop)
$ErrorActionPreference = "Stop"
$dir = Join-Path $env:LOCALAPPDATA "ArchivalIQ"
$exe = Join-Path $dir "cloudflared.exe"
$log = Join-Path $dir "tunnel.log"
New-Item -ItemType Directory -Force $dir | Out-Null

Get-Process cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force
if ($Stop) { Write-Host "Tunnel stopped."; return }

if (-not (Test-Path $exe)) {
    Write-Host "Downloading cloudflared (official GitHub release)..."
    Invoke-WebRequest "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" -OutFile $exe -UseBasicParsing
}
try { Invoke-WebRequest "http://127.0.0.1:8000/api/v1/health/live" -UseBasicParsing -TimeoutSec 5 | Out-Null }
catch { throw "ArchivalIQ is not running. Start it first: powershell -ExecutionPolicy Bypass -File scripts\demo.ps1" }

Remove-Item $log -ErrorAction SilentlyContinue
Start-Process -FilePath $exe -ArgumentList @("tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:8000", "--logfile", $log) -WindowStyle Hidden
$url = $null
for ($i = 0; $i -lt 60 -and -not $url; $i++) {
    Start-Sleep -Seconds 1
    if (Test-Path $log) {
        $m = Select-String -Path $log -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" | Select-Object -First 1
        if ($m) { $url = $m.Matches[0].Value }
    }
}
if (-not $url) { throw "Tunnel did not start; see $log" }
Write-Host ""
Write-Host "Public URL:  $url/app/login.html"
Write-Host "Stop with:   powershell -ExecutionPolicy Bypass -File scripts\public.ps1 -Stop"
