# Copies the demo screenshots from Downloads into docs\results\screenshots with clear names.
# Chrome names a full-page capture localhost_5173_applications_<application id>.png. When one page was
# captured twice, the older file is the first state (before review or before a fix) and the newer file the later one.
$dl  = Join-Path $env:USERPROFILE "Downloads"
$out = Join-Path (Split-Path -Parent $PSScriptRoot) "docs\results\screenshots"
New-Item -ItemType Directory -Force $out | Out-Null

function Pick([string]$id, [string]$which, [string]$name, [int]$minFiles = 1) {
    $files = @(Get-ChildItem $dl -Filter "*$id*.png" | Sort-Object LastWriteTime)
    if ($files.Count -eq 0) { Write-Host ("MISSING  {0}  (no file found for {1})" -f $name, $id); return }
    if ($files.Count -lt $minFiles) {
        # Not copied: with fewer captures than expected the file would show the wrong state under this name.
        Write-Host ("SKIPPED  {0}  (found {1} capture(s) for this page, need {2}: take the missing capture first)" -f $name, $files.Count, $minFiles)
        return
    }
    if ($which -eq "first") { $pick = $files[0] }
    elseif ($which -like "idx:*") { $pick = $files[[int]$which.Substring(4)] }   # 0-based position by capture time
    else { $pick = $files[$files.Count - 1] }
    Copy-Item $pick.FullName (Join-Path $out $name) -Force
    Write-Host ("ok       {0}  <-  {1}" -f $name, $pick.Name)
}

# light-damage case: routine check, then confirmed by the reviewer
Pick "bf51bb02-5931-47ad-93b5-591ab8c03a33" "first" "01-light-damage-routine-pending.png"
Pick "bf51bb02-5931-47ad-93b5-591ab8c03a33" "last"  "02-light-damage-confirmed-approved.png" 2
# heavy-damage case: urgent, then decided by the reviewer
Pick "c5382d79-a898-4c4c-a10b-c1e7626264fb" "first" "03-heavy-damage-urgent-pending.png"
Pick "c5382d79-a898-4c4c-a10b-c1e7626264fb" "last"  "04-heavy-damage-decided-rejected.png" 2
# clean APPROVE recommendation (smashed windshield photo, Demo Motors slip): then overridden by the reviewer
Pick "372252ae-8527-4c98-a61f-26e60fddccf2" "first" "05-clean-approve-pending.png"
Pick "372252ae-8527-4c98-a61f-26e60fddccf2" "last"  "06-clean-approve-overridden-rejected.png" 2
# no market comparables (own photo images.jpg)
Pick "5c572c85-815b-4815-be45-268e4c6f0392" "first" "07-no-comparables-pending.png"
# market service stopped on purpose: the NEWEST capture has the corrected photo badge ("Not used for pricing")
Pick "cdf950af-edc3-4352-9bdc-6d4b4e9c3175" "last"  "08-service-down-market-pending.png" 2
# bank statement with the document type left on "Not sure"
Pick "229afa40-303e-4bdc-98f9-085c98c10e65" "first" "09-bank-statement-auto-detect-pending.png"

# REJECT case (credit score 300, 3 delinquent accounts, no history): the file at position 1 is the capture after the page fixes
# (position 0 is an older capture from before them), position 2 is the capture after the reviewer confirmed the REJECT
Pick "f7b79c5a-3acf-46b2-85aa-54b700297caa" "idx:1" "12-reject-routine-pending.png" 2
Pick "f7b79c5a-3acf-46b2-85aa-54b700297caa" "idx:2" "13-reject-confirmed-rejected.png" 3

Write-Host ""
Write-Host "Files in $out :"
Get-ChildItem $out | Sort-Object Name | ForEach-Object { Write-Host ("  {0}  ({1} KB)" -f $_.Name, [math]::Round($_.Length / 1KB)) }
Write-Host ""
Write-Host "Still to save by hand: 10-queue-waiting.png and 11-queue-all.png"
