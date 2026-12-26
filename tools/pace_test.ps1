# Starts the game on the phone with env settings, goes into the level and measures picture times while running about.
param([string]$Env = '', [int]$Seconds = 24, [string]$Apk = '')
$adb = 'C:\Android\Sdk\platform-tools\adb.exe'; $d = 'PHONE-IP:5555'
$files = '/sdcard/Android/data/org.swapport.swapforce/files'
if ($Apk) { & $adb -s $d install -r $Apk | Select-Object -Last 1 }
& $adb -s $d shell am force-stop org.swapport.swapforce
[IO.File]::WriteAllText('C:\SwapPort\run\env.txt', (($Env -split ';' | Where-Object { $_ }) -join "`n") + "`n")
& $adb -s $d push C:\SwapPort\run\env.txt "$files/env.txt" 2>$null | Out-Null
& $adb -s $d logcat -c
& $adb -s $d shell am start -n org.swapport.swapforce/org.wwhdrecomp.wwhd.StartActivity | Out-Null
powershell -NoProfile -ExecutionPolicy Bypass -File C:\SwapPort\tools\play.ps1 -Do 'wait 10;B;wait 1;DDOWN;DDOWN;DDOWN;A;wait 5;A;X;wait 5;A;X;wait 5;A;wait 5;A;wait 5;A;wait 4;A;wait 6;X;wait 3;X;wait 9;A;wait 2;A;wait 2;A' -Tail 0 | Out-Null
$job = Start-Process python -ArgumentList "C:\SwapPort\tools\pace.py $Seconds $d" -RedirectStandardOutput C:\SwapPort\run\pace.txt -NoNewWindow -PassThru
powershell -NoProfile -ExecutionPolicy Bypass -File C:\SwapPort\tools\play.ps1 -Do 'up 1500;right 1200;down 1500;left 1200;up 1500;right 1200;down 1500;left 1200;up 1200;shot' -Tail 0 -Out C:\SwapPort\run\pace_end.png | Out-Null
$job.WaitForExit(60000) | Out-Null
"== $Env"
Get-Content C:\SwapPort\run\pace.txt
& $adb -s $d logcat -d -s wwhd:* AndroidRuntime:E libc:F > C:\SwapPort\run\pace_log.txt
Get-Content C:\SwapPort\run\pace_log.txt | Where-Object { $_ -match 'pacing\]|of the last 600|FATAL|CRASH' } | Select-Object -Last 8 | ForEach-Object { $_.Substring([Math]::Min(41, $_.Length)) }
$h = @(Get-Content C:\SwapPort\run\pace_log.txt | Where-Object { $_ -match '\[hitch\] frame' })
"hitches in all: $($h.Count)"; $h | Select-Object -Last 14 | ForEach-Object { $_.Substring([Math]::Min(41, $_.Length)) }
& $adb -s $d shell rm -f "$files/env.txt"
