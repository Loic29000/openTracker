param([string]$Scenario)
$ErrorActionPreference = "Continue"
$root = "C:\smoke dir"; New-Item -ItemType Directory -Force $root | Out-Null
$env:APPDATA = "$root\appdata"; New-Item -ItemType Directory -Force "$env:APPDATA\openTracker" | Out-Null
$hist = "$root\history"; New-Item -ItemType Directory -Force $hist | Out-Null
Copy-Item tests\fixtures\cash_6max.txt, tests\fixtures\winamax_real.txt, tests\fixtures\tournaments.txt $hist
$h = $hist.Replace("\", "\\")
Set-Content "$env:APPDATA\openTracker\config.json" "{`"history_dirs`": [`"$h`"], `"auto_update`": true, `"check_updates`": false}" -Encoding ascii
$env:QTWEBENGINE_REMOTE_DEBUGGING = "9333"
function Get-Rel($v) {
  curl.exe -sSL -o "$root\$v.zip" "https://github.com/Loic29000/openTracker/releases/download/v$v/openTracker-v$v-windows.zip"
  Expand-Archive "$root\$v.zip" "$root\$v"
}
function Look($label) {
  Write-Host "=== $label"
  Get-Process openTracker, QtWebEngineProcess, cmd, robocopy -ErrorAction SilentlyContinue | Format-Table Name, Id, StartTime, MainWindowTitle -AutoSize | Out-String | Write-Host
  python tools\smoke\page.py
  Write-Host "--- log"; Get-Content "$env:APPDATA\openTracker\opentracker.log" -Tail 25 -ErrorAction SilentlyContinue
  Write-Host "--- updates"; Get-ChildItem "$env:APPDATA\openTracker\updates" -ErrorAction SilentlyContinue | Format-Table Name, Length | Out-String | Write-Host
  Get-Content "$env:APPDATA\openTracker\updates\install.log" -Tail 8 -ErrorAction SilentlyContinue
}
if ($Scenario -eq "fresh") {
  Get-Rel "1.22.0"
  Start-Process "$root\1.22.0\openTracker\openTracker.exe"; Start-Sleep 35; Look "fresh 1.22.0"
} else {
  Get-Rel "1.21.0"; Get-Rel "1.22.0"
  $exe = "$root\1.21.0\openTracker\openTracker.exe"
  Start-Process $exe; Start-Sleep 30; Look "1.21.0 first run"
  Get-Process openTracker | Stop-Process -Force; Start-Sleep 3
  $u = "$env:APPDATA\openTracker\updates"; New-Item -ItemType Directory -Force $u | Out-Null
  Move-Item "$root\1.22.0" "$u\1.22.0"
  $d = "$u\1.22.0\openTracker".Replace("\", "\\"); $s = "$u\1.22.0".Replace("\", "\\")
  [IO.File]::WriteAllText("$u\ready.json", "{`"version`": `"v1.22.0`", `"dir`": `"$d`", `"stage`": `"$s`"}")
  if ($Scenario -eq "blocked") {
    # one program file that cannot be replaced (held open by another program)
    $lock = [IO.File]::Open("$root\1.21.0\openTracker\_internal\opentracker\web\static\index.html", "Open", "Read", "Read")
  }
  Start-Process $exe; Start-Sleep 60; Look "after the update ($Scenario)"
  Start-Sleep 25; Look "25 s later"
}
exit 0
