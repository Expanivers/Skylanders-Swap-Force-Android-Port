# Patches, builds the x86_64 app and installs it in the emulator (port 5580 only).
$py = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
& $py C:\SwapPort\tools\patch_runtime.py C:\SwapPort\wwhd C:\SwapPort\swap | Select-Object -Last 1
if ($LASTEXITCODE) { exit 1 }
powershell -NoProfile -ExecutionPolicy Bypass -File C:\SwapPort\swap\android\build_native.ps1 -Abi x86_64 -Jobs 6 *> C:\SwapPort\run\native_x86.txt
"native $LASTEXITCODE"
if ($LASTEXITCODE) { Select-String C:\SwapPort\build\android\game-x86_64.log -Pattern 'error:' | Select-Object -First 8 | ForEach-Object { $_.Line }; exit 1 }
$env:JAVA_HOME = 'C:\Program Files\Microsoft\jdk-17.0.21.103-hotspot'; $env:ANDROID_HOME = 'C:\Android\Sdk'
Set-Location C:\SwapPort\swap\android
.\gradlew.bat --no-daemon assembleRelease -PtestAbi=x86_64 *> C:\SwapPort\run\gradle.txt
"gradle $LASTEXITCODE"
if ($LASTEXITCODE) { exit 1 }
Copy-Item app\build\outputs\apk\release\app-release.apk C:\SwapPort\run\test-x86.apk -Force
& C:\Android\Sdk\platform-tools\adb.exe -s emulator-5580 install -r C:\SwapPort\run\test-x86.apk
