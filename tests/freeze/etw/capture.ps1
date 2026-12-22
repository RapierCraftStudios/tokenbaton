param([int]$Seconds = 75, [string]$Out = "$env:USERPROFILE\baton-hang")
# one-off: a snapshot of baton's processes, then one ETW CPU trace (sampled stacks, context switches, UI delays)
$ErrorActionPreference = "Continue"
New-Item -ItemType Directory -Force $Out | Out-Null
$info = "$Out\info.txt"
& {
  "== $(Get-Date -Format o) admin=$(([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(544))"
  "== os"; (Get-CimInstance Win32_OperatingSystem | select Caption, BuildNumber, LastBootUpTime, TotalVisibleMemorySize, FreePhysicalMemory | fl | Out-String).Trim()
  "== baton processes"
  Get-CimInstance Win32_Process -Filter "Name='baton.exe'" | % { $p = Get-Process -Id $_.ProcessId -EA 0
    "{0} parent={1} start={2} cpu={3:n0}s priv={4}MB ws={5}MB handles={6} threads={7} prio={8}`n   {9}" -f $_.ProcessId, $_.ParentProcessId, $_.CreationDate, ($p.CPU), [int]($p.PrivateMemorySize64/1MB), [int]($p.WorkingSet64/1MB), $p.HandleCount, $p.Threads.Count, $p.PriorityClass, $_.CommandLine }
  "== assistive tech and UI Automation clients (processes with UIAutomationCore.dll loaded)"
  Get-Process | ? { $_.Name -match 'voiceaccess|narrator|magnify|nvda|jfw|speech|livecaptions|powertoys|autohotkey|flow|wispr|textinputhost' } | % { "$($_.Id) $($_.Name)" }
  tasklist /m UIAutomationCore.dll /fo csv /nh
  foreach ($d in (Get-ChildItem C:\Users -Directory | % { "$($_.FullName)\AppData\Roaming\baton" } | ? { Test-Path $_ })) {
    "== $d"
    foreach ($f in 'config.json','window.json','popouts.json') { if (Test-Path "$d\$f") { "-- $f"; Get-Content "$d\$f" -Raw } }
    foreach ($s in 'Local Storage','IndexedDB','Cache','Code Cache','GPUCache','Service Worker','Session Storage') { if (Test-Path "$d\$s") { $m = Get-ChildItem "$d\$s" -Recurse -File -EA 0 | measure Length -Sum; "{0}: {1} files {2:n1} MB" -f $s, $m.Count, ($m.Sum/1MB) } }
  }
  "== event log: baton"
  Get-WinEvent -FilterHashtable @{LogName='Application'; StartTime=(Get-Date).AddDays(-10)} -EA 0 | ? { $_.Message -match 'baton\.exe' } | select -First 40 | % { "$($_.TimeCreated.ToString('s')) $($_.ProviderName) $($_.Id) $(($_.Message -split "`n" | select -First 12) -join ' | ')" }
} 2>&1 | Out-File $info -Encoding utf8 -Width 4000
$PSDefaultParameterValues['Add-Content:Encoding'] = 'utf8'
if (-not ((wpr -status 2>&1 | Out-String) -match 'not recording')) { "a WPR trace is already running here: left alone, no capture" | Tee-Object -Append $info; exit 3 }
if ((Get-PSDrive C).Free -lt 15GB) { "under 15 GB free: no capture" | Tee-Object -Append $info; exit 4 }
(Get-Process -Id $PID).PriorityClass = 'BelowNormal'
"== trace start $(Get-Date -Format o)" | Add-Content $info
wpr -start CPU.Verbose -filemode -recordtempto $Out 2>&1 | Add-Content $info
Start-Sleep $Seconds
wpr -stop "$Out\hang.etl" -skipPdbGen 2>&1 | Add-Content $info
"== trace end $(Get-Date -Format o)" | Add-Content $info
Add-Type -AssemblyName System.IO.Compression.FileSystem
$z = [IO.Compression.ZipFile]::Open("$Out\hang.zip", 'Create'); [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($z, "$Out\hang.etl", 'hang.etl', 'Fastest'); $z.Dispose()
Get-ChildItem $Out | % { "$($_.Name) $([int]($_.Length/1MB)) MB" }
