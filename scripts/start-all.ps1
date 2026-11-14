# Starts the five Python services and the backend, each in its own PowerShell window,
# then checks GET /health on every one. Safe to re-run: a service that already answers is skipped.
#   .\scripts\start-all.ps1            start everything and check health
#   .\scripts\start-all.ps1 -Stop      close the windows this script opened and stop anything still listening on the service ports
param(
    [switch]$Stop,
    [int]$WaitSeconds = 90   # the damage service loads and warms up its model at start-up
)

$ErrorActionPreference = "Stop"
$root    = Split-Path -Parent $PSScriptRoot
$ml      = Join-Path $root "ml-services"
$backend = Join-Path $root "backend"
$py      = Join-Path $ml ".venv\Scripts\python.exe"
$pidFile = Join-Path $PSScriptRoot ".pids"

if ($Stop) {
    $ErrorActionPreference = "Continue"   # a window that is already gone must not abort the clean-up
    # 1. Windows this script opened. A pid is only killed while it is still a PowerShell window titled omnirisk-*,
    #    because Windows can reuse a pid for an unrelated program after the window has closed.
    if (Test-Path $pidFile) {
        foreach ($line in Get-Content $pidFile) {
            $parts = $line -split ","
            $proc = Get-Process -Id ([int]$parts[1]) -ErrorAction SilentlyContinue
            if ($proc -and $proc.ProcessName -eq "powershell" -and $proc.MainWindowTitle -like "omnirisk-*") {
                Write-Host ("Closing window {0} (pid {1})" -f $parts[0], $parts[1])
                & taskkill.exe /PID $parts[1] /T /F 2>&1 | Out-Null
            } else {
                Write-Host ("Skipping {0} (pid {1}): that window is already gone" -f $parts[0], $parts[1])
            }
        }
        Remove-Item $pidFile -ErrorAction SilentlyContinue
    } else {
        Write-Host "No .pids file."
    }
    # 2. Anything still listening on a service port (for example after a window was closed by hand).
    foreach ($port in 8001, 8002, 8003, 8004, 8005, 4000) {
        foreach ($c in @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) {
            $p = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
            if ($p) {
                Write-Host ("Stopping what listens on port {0}: {1} (pid {2})" -f $port, $p.ProcessName, $p.Id)
                Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
            }
        }
    }
    Write-Host "Done. Nothing from OmniRisk should be listening on 8001-8005 or 4000 now."
    return
}

if (-not (Test-Path $py)) { throw "Python venv not found at $py (create ml-services\.venv first)." }

$services = @(
    @{ Name = "damage";       Port = 8001; Dir = $ml;      Cmd = "& '$py' -m uvicorn src.damage.api:app --port 8001" },
    @{ Name = "documents";    Port = 8002; Dir = $ml;      Cmd = "& '$py' -m uvicorn src.documents.api:app --port 8002" },
    @{ Name = "default-risk"; Port = 8003; Dir = $ml;      Cmd = "& '$py' -m uvicorn src.default_risk.api:app --port 8003" },
    @{ Name = "decision";     Port = 8004; Dir = $ml;      Cmd = "& '$py' -m uvicorn src.decision.api:app --port 8004" },
    @{ Name = "market";       Port = 8005; Dir = $ml;      Cmd = "& '$py' -m uvicorn src.market.api:app --port 8005" },
    @{ Name = "backend";      Port = 4000; Dir = $backend; Cmd = "npm run dev" }
)

function Get-Health($port) {
    try {
        # 127.0.0.1 on purpose: uvicorn binds IPv4 and "localhost" can try IPv6 first.
        return Invoke-RestMethod -Uri "http://127.0.0.1:$port/health" -TimeoutSec 3
    } catch { return $null }
}

$started = @()
$pids = @()
foreach ($s in $services) {
    if (Get-Health $s.Port) {
        Write-Host ("{0,-13} port {1}: already running, skipped" -f $s.Name, $s.Port)
        continue
    }
    $title = "omnirisk-" + $s.Name
    $command = "`$host.UI.RawUI.WindowTitle = '$title'; Set-Location '$($s.Dir)'; $($s.Cmd)"
    $p = Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoExit", "-Command", $command) -PassThru
    $pids += ("{0},{1}" -f $s.Name, $p.Id)
    $started += $s
    Write-Host ("{0,-13} port {1}: starting in window '{2}'" -f $s.Name, $s.Port, $title)
}
if ($pids.Count -gt 0) { Add-Content -Path $pidFile -Value $pids -Encoding ascii }

Write-Host ""
Write-Host "Waiting for /health (up to $WaitSeconds s) ..."
$deadline = (Get-Date).AddSeconds($WaitSeconds)
$results = @{}
while ((Get-Date) -lt $deadline) {
    $pending = 0
    foreach ($s in $services) {
        if ($results.ContainsKey($s.Name)) { continue }
        $h = Get-Health $s.Port
        if ($h) { $results[$s.Name] = $h } else { $pending++ }
    }
    if ($pending -eq 0) { break }
    Start-Sleep -Seconds 2
}

Write-Host ""
$allUp = $true
foreach ($s in $services) {
    if ($results.ContainsKey($s.Name)) {
        $h = $results[$s.Name]
        $ver = if ($h.modelVersion) { $h.modelVersion } else { "-" }
        Write-Host ("{0,-13} {1}  UP    {2}" -f $s.Name, $s.Port, $ver)
    } else {
        $allUp = $false
        Write-Host ("{0,-13} {1}  DOWN  (check the window 'omnirisk-{0}' for the error)" -f $s.Name, $s.Port)
    }
}
Write-Host ""
if ($allUp) { Write-Host "All services healthy." } else { Write-Host "Some services are down."; exit 1 }
