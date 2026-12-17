# run on the PC by pcmon.sh install (an admin account)
$ErrorActionPreference = "Stop"
$src = $PSScriptRoot; $d = "$env:ProgramData\baton-pcmon"; $exe = "$d\pcmon.exe"
Stop-ScheduledTask -TaskName baton-pcmon -ErrorAction SilentlyContinue
Get-Process pcmon -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe } | Stop-Process -Force
Start-Sleep 1
New-Item -ItemType Directory -Force $d | Out-Null
# it runs elevated (kernel process events), so only administrators may change what is in its folder
icacls $d /inheritance:r /grant "*S-1-5-32-544:(OI)(CI)F" "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-545:(OI)(CI)RX" /Q | Out-Null
Copy-Item "$src\uninstall.ps1", "$src\pcmon.cs" $d -Force
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /optimize /platform:x64 /target:winexe /codepage:65001 /r:System.Core.dll /out:$exe "$d\pcmon.cs"
if ($LASTEXITCODE) { exit 1 }
$a = New-ScheduledTaskAction -Execute $exe -Argument "--dir `"$d`" --push @PUSH@" -WorkingDirectory $d
$p = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType S4U -RunLevel Highest
$s = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
  -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -Hidden
$s.Priority = 7      # below normal
Register-ScheduledTask -TaskName baton-pcmon -Force -Description "baton monitor: CPU/RAM/GPU, process starts, SSH logins. Remove: $d\uninstall.ps1" `
  -Action $a -Trigger (New-ScheduledTaskTrigger -AtStartup) -Principal $p -Settings $s | Out-Null
Start-ScheduledTask -TaskName baton-pcmon
Start-Sleep 3
Get-Process pcmon | ForEach-Object { "running: pid $($_.Id), priority $($_.PriorityClass), session $($_.SessionId)" }
