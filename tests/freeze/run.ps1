# one freeze run on Windows: the app from app\ (Electron renamed batontest.exe), its own profile, beside uia.exe
#   -Use: soak.mjs uses the page meanwhile. -Heap: heap snapshots of the main process at these minutes
#   -Ax off: config.json "accessibility": "off"
#   -App, -Exe, -Profile2, -Port: another copy of the app beside it (its main.js with that profile name)
#   run.ps1 <name> <seconds> <probe|va|scan|none> [-Pop] [-AppArgs "--x --y"] [-Etw] [-Use] [-Heap 0,30,120] [-Url http://…]      results in runs\<name>\
param([string]$Name, [int]$Secs, [string]$Mode, [switch]$Pop, [string]$AppArgs = "", [string]$Url, [int]$Warm = 20, [switch]$Etw, [switch]$Use, [string]$Heap = "", [string]$App = "app", [string]$Exe = "batontest", [string]$Profile2 = "baton", [int]$Port = 9333, [string]$Ax = "")
Set-Location $PSScriptRoot; $ErrorActionPreference = "Stop"
$prof = "$env:APPDATA\$Profile2"; $out = "$PSScriptRoot\runs\$Name"; New-Item -ItemType Directory -Force $prof, $out | Out-Null
Get-Process $Exe -EA 0 | ? { $_.Path -like "$PSScriptRoot\*" } | Stop-Process -Force; Start-Sleep 1
if (Test-Path "$prof\diag") { Remove-Item -Recurse -Force "$prof\diag" }
$enc = New-Object Text.UTF8Encoding $false
[IO.File]::WriteAllText("$prof\config.json", ($(if ($Ax) { @{ url = $Url; accessibility = $Ax } } else { @{ url = $Url } }) | ConvertTo-Json), $enc)
[IO.File]::WriteAllText("$prof\popouts.json", $(if ($Pop) { '{"tab:t2":{"x":60,"y":60,"width":1500,"height":850,"open":true}}' } else { '{}' }), $enc)
[IO.File]::WriteAllText("$prof\window.json", '{"width":1880,"height":1000}', $enc)
$env:BATON_DIAG_HEAP = $Heap; if ($Use) { $AppArgs = ("$AppArgs --remote-debugging-port=$Port").Trim() }
$p = if ($AppArgs) { Start-Process $App\$Exe.exe $AppArgs -PassThru -WindowStyle Normal } else { Start-Process $App\$Exe.exe -PassThru -WindowStyle Normal }
Start-Sleep $Warm
if ($Etw) { wpr -start CPU.Verbose -filemode | Out-Null; Set-Content "$out\main.pid" $p.Id }
if ($Use) { $soak = Start-Process node "soak.mjs $Secs $Port" -PassThru -NoNewWindow -RedirectStandardOutput "$out\soak.log" -RedirectStandardError "$out\soak.err" }
$cpu0 = @{}; Get-Process $Exe | % { $cpu0[$_.Id] = $_.CPU }
if ($Mode -ne "none") { Start-Process .\uia.exe "$Secs $Mode `"$out\uia.log`" $Exe" -Wait -NoNewWindow } else { Start-Sleep $Secs }
if ($Etw) { wpr -stop "$out\run.etl" -skipPdbGen | Out-Null }
if ($Use) { $soak | Wait-Process -Timeout 20 -EA 0 }
$rows = Get-Process $Exe | % { "{0}{1} cpu={2:n1}s priv={3}MB ws={4}MB" -f $_.Id, $(if ($_.Id -eq $p.Id) { " MAIN" } else { "" }), ($_.CPU - $cpu0[$_.Id]), [int]($_.PrivateMemorySize64 / 1MB), [int]($_.WorkingSet64 / 1MB) }
$rows | Set-Content "$out\procs.txt"
Copy-Item "$prof\diag\diag.jsonl" $out -EA 0; Get-ChildItem "$prof\diag" -File -EA 0 | ? Name -ne diag.jsonl | Copy-Item -Destination $out
Get-Process $Exe -EA 0 | ? { $_.Path -like "$PSScriptRoot\*" } | Stop-Process -Force
"== $Name"; if ($Use) { Get-Content "$out\soak.log", "$out\soak.err" -EA 0 }; if (Test-Path "$out\uia.log") { Get-Content "$out\uia.log" | Select -Last 1 }; $rows
if (Test-Path "$out\diag.jsonl") { $e = Get-Content "$out\diag.jsonl" | % { $_ | ConvertFrom-Json }; $b = $e | ? e -eq end; "diag: blocks=$(@($b).Count) longest=$(($b | measure ms -Max).Maximum) ax=$((($e | ? e -eq stat | select -Last 1).ax) -join '+')" }
