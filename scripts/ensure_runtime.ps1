# Ensure NosePrints real HTTPS runtime is healthy (API + Vite tunnel preview + Cloudflared).
# Usage (from repo root, elevated only needed to restart Cloudflared):
#   powershell -ExecutionPolicy Bypass -File .\scripts\ensure_runtime.ps1

$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"

function Test-Url([string]$Url) {
  try {
    $r = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 12
    return @{ ok = $true; code = [int]$r.StatusCode; body = $r.Content }
  } catch {
    $code = $null
    if ($_.Exception.Response) { $code = [int]$_.Exception.Response.StatusCode }
    return @{ ok = $false; code = $code; body = $_.Exception.Message }
  }
}

Write-Host "=== NosePrints runtime check ===" -ForegroundColor Cyan

# Cloudflared
$cf = Get-Service Cloudflared -ErrorAction SilentlyContinue
if (-not $cf) {
  Write-Host "FAIL: Cloudflared service not installed" -ForegroundColor Red
} elseif ($cf.Status -ne "Running") {
  Write-Host "Cloudflared is $($cf.Status) — attempting start..." -ForegroundColor Yellow
  try {
    Start-Service Cloudflared -ErrorAction Stop
    Start-Sleep -Seconds 3
    $cf = Get-Service Cloudflared
  } catch {
    Write-Host "FAIL: Could not start Cloudflared (run PowerShell as Admin): $($_.Exception.Message)" -ForegroundColor Red
  }
}
Write-Host ("Cloudflared: " + ($(if ($cf) { $cf.Status } else { "missing" })))

# Local API
$api = Test-Url "http://127.0.0.1:8000/health"
if (-not $api.ok) {
  Write-Host "API down — starting uvicorn..." -ForegroundColor Yellow
  $py = Join-Path $Backend "venv\Scripts\uvicorn.exe"
  if (-not (Test-Path $py)) { Write-Host "FAIL: missing $py" -ForegroundColor Red }
  else {
    Start-Process -FilePath $py -ArgumentList "app.main:app","--reload","--host","0.0.0.0","--port","8000" -WorkingDirectory $Backend -WindowStyle Minimized
    Start-Sleep -Seconds 8
    $api = Test-Url "http://127.0.0.1:8000/health"
  }
}
if ($api.ok) {
  Write-Host "API local: OK $($api.body.Substring(0, [Math]::Min(160, $api.body.Length)))..." -ForegroundColor Green
  if ($api.body -notmatch '"embedding_mode"\s*:\s*"real"') {
    Write-Host "WARN: embedding_mode is not real" -ForegroundColor Yellow
  }
} else {
  Write-Host "FAIL: API local still down ($($api.body))" -ForegroundColor Red
}

# Frontend tunnel preview on 5173
$fe = Test-Url "http://127.0.0.1:5173/"
if (-not $fe.ok) {
  Write-Host "Frontend :5173 down — starting npm run tunnel..." -ForegroundColor Yellow
  Start-Process -FilePath "npm.cmd" -ArgumentList "run","tunnel" -WorkingDirectory $Frontend -WindowStyle Minimized
  Start-Sleep -Seconds 25
  $fe = Test-Url "http://127.0.0.1:5173/"
}
if ($fe.ok) { Write-Host "Frontend local: OK" -ForegroundColor Green }
else { Write-Host "FAIL: Frontend still down ($($fe.body))" -ForegroundColor Red }

# Public HTTPS
$pub = Test-Url "https://noseprints.farhanbuilds.in/health"
if ($pub.ok -and $pub.body -match '"status"\s*:\s*"healthy"' -and $pub.body -match '"database"\s*:\s*"connected"') {
  Write-Host "PUBLIC health: OK (DB connected, models real)" -ForegroundColor Green
  Write-Host $pub.body
  exit 0
}

if ($pub.ok -and $pub.body -match '"database"\s*:\s*"disconnected"') {
  Write-Host "PUBLIC reachable but DATABASE DISCONNECTED" -ForegroundColor Red
  Write-Host "Resume Supabase project or switch DATABASE_URL to local docker pgvector — see docs/RUNTIME_HEALTH.md"
  Write-Host $pub.body
  exit 2
}

Write-Host "PUBLIC health: FAIL code=$($pub.code) $($pub.body)" -ForegroundColor Red
Write-Host "If Cloudflared needs Admin restart: Restart-Service Cloudflared"
exit 1
