# compare.ps1 <min|edge|chrome> <seconds> <url>: the same page, the same client (uia.exe va), without baton's app
param([string]$What, [int]$Secs, [string]$Url)
Set-Location $PSScriptRoot; $env:FREEZE_URL = $Url; New-Item -ItemType Directory -Force "runs\cmp-$What" | Out-Null
$prof = "$PSScriptRoot\prof-$What"
switch ($What) { "min" { $exe = "app-min\batonmin.exe"; $a = "."; $n = "batonmin" }
  "edge" { $exe = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"; $n = "msedge" }
  "chrome" { $exe = "$env:ProgramFiles\Google\Chrome\Application\chrome.exe"; $n = "chrome" } }
$p = if ($What -eq "min") { Start-Process $exe -PassThru } else { Start-Process $exe "--user-data-dir=`"$prof`" --no-first-run --no-default-browser-check --window-size=1880,1000 $Url" -PassThru }
Start-Sleep 20; $c = (Get-Process -Id $p.Id).CPU
Start-Process .\uia.exe "$Secs va runs\cmp-$What\uia.log $n" -Wait -NoNewWindow
$q = Get-Process -Id $p.Id; "== $What main cpu={0:n1}s priv={1}MB" -f ($q.CPU - $c), [int]($q.PrivateMemorySize64 / 1MB); Get-Content "runs\cmp-$What\uia.log" | select -Last 1
Get-CimInstance Win32_Process -Filter "Name='$n.exe'" | ? { $_.ProcessId -eq $p.Id -or $_.ParentProcessId -eq $p.Id } | % { Stop-Process -Force -Id $_.ProcessId -EA 0 }
