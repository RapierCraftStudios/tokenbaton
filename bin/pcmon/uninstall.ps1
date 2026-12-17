# removes the baton monitor from this PC: the task, its trace session, its program and its logs (admin PowerShell)
$d = "$env:ProgramData\baton-pcmon"
Stop-ScheduledTask -TaskName baton-pcmon -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName baton-pcmon -Confirm:$false -ErrorAction SilentlyContinue
Get-Process pcmon -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq "$d\pcmon.exe" } | Stop-Process -Force
Start-Sleep 1
logman stop baton-pcmon -ets 2>&1 | Out-Null
Set-Location $env:SystemRoot
Remove-Item -Recurse -Force $d
"baton-pcmon removed"
