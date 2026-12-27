# Builds the PC version: build\win\wwhd.exe. Log: build\win.log
param([int]$Jobs = 7)
. C:\SwapPort\tools\env.ps1 *> $null
cmake --build C:/SwapPort/build/win --target wwhd -j $Jobs *> C:\SwapPort\build\win.log
"build exit $LASTEXITCODE"
if ($LASTEXITCODE) { Select-String C:\SwapPort\build\win.log -Pattern 'error|undefined symbol' | Select-Object -First 30 | ForEach-Object { $_.Line }; exit 1 }
