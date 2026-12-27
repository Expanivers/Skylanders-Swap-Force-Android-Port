# Plays with build\prof\wwhd.exe (tools\profile_build.ps1) and makes gen\game.profdata: how often each part of the game code runs. The counters of
# the PC's compiler are handed to the NDK's (older) one as text. Several at a time: -Map and -NoMerge each, then once without -Map.
param([string]$Map = '', [int]$To = 3600, [int]$Seconds = 230, [switch]$NoMerge)
$raw = 'C:\SwapPort\build\prof\raw'; New-Item -ItemType Directory -Force $raw | Out-Null
if ($Map) {
    . C:\SwapPort\tools\env.ps1 *> $null
    $n = ($Map -split '/')[-1]; $d = "C:\SwapPort\run\prof_$n"; $s = "C:\SwapPort\savetest\prof_$n"; New-Item -ItemType Directory -Force $d, $s | Out-Null
    Get-ChildItem env:WWHD_* | ForEach-Object { Remove-Item "env:$($_.Name)" }
    $env:WWHD_PRESS = '520-524:8000,580-584:8000,720-724:8000,750-754:2000,780-784:8000,' + ((900..$To | Where-Object { $_ % 60 -eq 0 } | ForEach-Object { "$_-$($_+4):2000,$($_+20)-$($_+24):8000,$($_+40)-$($_+44):4000" }) -join ',')
    $env:WWHD_TEST_LEVELS = $Map; $env:WWHD_TEST_LEVEL_FRAMES = '9000'; $env:WWHD_EXIT_AT_FRAME = "$To"; $env:WWHD_SETTINGS = "$d\settings.ini"; $env:WWHD_STATE_DIR = "$s\st"
    $env:WWHD_STICK = '1000-90000:0.3:1'; $env:WWHD_AUDIO_VOLUME = '0'; $env:WWHD_UNCAPPED = '1'; $env:WWHD_AUTO_SKIP = '1'; $env:LLVM_PROFILE_FILE = "$raw\$n.profraw"
    $p = Start-Process C:\SwapPort\build\prof\wwhd.exe -ArgumentList "--game C:\SwapPort\game --save $s" -WorkingDirectory $d -PassThru -RedirectStandardError "$d\err.txt" -RedirectStandardOutput "$d\out.txt"
    $null = $p.Handle; if (-not $p.WaitForExit($Seconds * 1000)) { $p.Kill() }
    "$n $((Get-Item "$raw\$n.profraw" -ErrorAction SilentlyContinue).Length) bytes, " + (Select-String "$d\err.txt" -Pattern 'frame \d+, ' | Select-Object -Last 1).Line
}
if ($NoMerge) { return }
$files = Get-ChildItem $raw -Filter *.profraw | Where-Object Length -gt 1000 | ForEach-Object FullName
& 'C:\Program Files\LLVM\bin\llvm-profdata.exe' merge -text -o C:\SwapPort\build\prof\pc.proftext $files
python C:\SwapPort\tools\profile_hashes.py C:\SwapPort\build\prof\pc.proftext C:\SwapPort\build\prof\game.proftext
$ndk = 'C:\Android\Sdk\ndk\30.0.16248370\toolchains\llvm\prebuilt\windows-x86_64\bin\llvm-profdata.exe'
& $ndk merge -o C:\SwapPort\gen\game.profdata C:\SwapPort\build\prof\game.proftext
& $ndk show C:\SwapPort\gen\game.profdata | Select-Object -Last 5
