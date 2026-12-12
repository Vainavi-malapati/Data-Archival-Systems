<#
.SYNOPSIS
  Start ArchivalIQ locally and make sure the demonstration dataset exists (idempotent).

.DESCRIPTION
  1. Creates .env from .env.example with a random local password ONLY if .env is missing.
  2. Builds and starts the Docker Compose stack (db, migrate, api, worker).
  3. Waits for /api/v1/health/ready.
  4. If no dataset is loaded, generates the seeded synthetic demo dataset, trains the
     forecasting model and generates recommendations (existing data is never overwritten).

.PARAMETER Reset
  Delete ONLY demonstration data (datasets flagged as demo) before step 4. Asks for confirmation.

.PARAMETER SkipBuild
  Start containers without rebuilding images.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\demo.ps1
#>
param([switch]$Reset, [switch]$SkipBuild)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$base = "http://127.0.0.1:8000"

if (-not (Test-Path ".env")) {
    $bytes = New-Object byte[] 24
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $pw = ($bytes | ForEach-Object { $_.ToString("x2") }) -join ""
    $content = (Get-Content ".env.example" -Raw) -replace "replace-with-a-locally-generated-password", $pw
    [IO.File]::WriteAllText((Join-Path $root ".env"), $content, [Text.UTF8Encoding]::new($false))
    Write-Host "Created .env with a generated local database password."
}

Write-Host "Starting Docker Compose stack..."
$composeArgs = @("compose", "up", "-d")
if (-not $SkipBuild) { $composeArgs += "--build" }
$p = Start-Process -FilePath docker -ArgumentList $composeArgs -NoNewWindow -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "docker compose failed (exit $($p.ExitCode)). Is Docker Desktop running?" }

Write-Host "Waiting for readiness..."
$deadline = (Get-Date).AddMinutes(4)
$ready = $false
while ((Get-Date) -lt $deadline) {
    try {
        $r = Invoke-WebRequest "$base/api/v1/health/ready" -UseBasicParsing -TimeoutSec 5
        if ($r.StatusCode -eq 200) { $ready = $true; break }
    } catch { Start-Sleep -Seconds 3 }
}
if (-not $ready) { throw "API did not become ready. Run: docker compose logs api worker" }
Write-Host "API ready."

if ($Reset) {
    $answer = Read-Host "Type RESET to delete demonstration data (imported datasets and audit log are kept)"
    if ($answer -eq "RESET") {
        $res = Invoke-RestMethod -Method Post "$base/api/v1/datasets/reset-demo" -ContentType "application/json" -Body '{"confirm":"RESET"}'
        Write-Host "Deleted $($res.datasets_deleted) demo dataset(s)."
    } else { Write-Host "Reset skipped." }
}

$summary = Invoke-RestMethod "$base/api/v1/dashboard/summary"
if ($null -eq $summary.dataset) {
    Write-Host "No dataset loaded: generating synthetic demo dataset (seed 20261212, 300 objects, 180 days)..."
    $job = Invoke-RestMethod -Method Post "$base/api/v1/datasets/demo" -ContentType "application/json" -Body '{"seed":20261212,"num_objects":300,"days":180,"train":true}'
    do {
        Start-Sleep -Seconds 2
        $j = Invoke-RestMethod "$base/api/v1/jobs/$($job.job_id)"
        Write-Host "  job $($j.status)"
    } while ($j.status -in @("queued", "running", "failed"))
    if ($j.status -ne "succeeded") { throw "Demo generation failed: $($j.last_error)" }
    Write-Host "Generated $($j.result.objects) objects, $($j.result.events) events; model $($j.result.model.version)."
} else {
    Write-Host "Dataset already loaded: $($summary.dataset.name) ($($summary.objects) objects). Not modified."
}

Write-Host ""
Write-Host "ArchivalIQ is running:  $base/app/overview.html"
Write-Host "Demo guide:             docs/DEMO_GUIDE.md"
