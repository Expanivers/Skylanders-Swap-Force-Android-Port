# Saves in a level that was reached over other levels, starts the game anew and loads from the main menu:
# the threads' addresses then differ. Two games with different ways at once. -NoSave: only the second part.
param([switch]$NoSave, [switch]$NoBuild, [string]$Exe = 'C:\SwapPort\build\win\wwhd.exe', [int]$Loads = 2)
. C:\SwapPort\tools\env.ps1 *> $null
if (-not $NoBuild) {
    cmake --build C:/SwapPort/build/win --target wwhd -j 7 2>$null | Select-String 'error|FAILED|undefined' | Select-Object -First 24 | ForEach-Object { $_.Line }
    if ($LASTEXITCODE) { 'build failed'; exit 1 }
}
Get-ChildItem env:WWHD_* | ForEach-Object { Remove-Item "env:$($_.Name)" }
$press = '300-304:0100,320-324:0100,340-344:0100,380-384:8000,520-524:8000,580-584:8000,' +
    ((900..3900 | Where-Object { $_ % 60 -eq 0 } | ForEach-Object { "$_-$($_+4):2000,$($_+20)-$($_+24):8000,$($_+40)-$($_+44):1000" }) -join ',')
$ways = @{ a = 'tutorial/tutorial_b/tutorial_b%wildwoods/ww1/ww1'; b = 'wildwoods/ww1/ww1%tutorial/tutorial_b/tutorial_b' }
$at = @{ a = 2380; b = 2380 }
function Start-Game([string]$n, [string]$phase, [hashtable]$e) {
    $d = "C:\SwapPort\run\hist_$n"; $s = "C:\SwapPort\savetest\hist_$n"
    New-Item -ItemType Directory -Force $d, "$s\st" | Out-Null
    $e.WWHD_SETTINGS = "$d\settings.ini"; $e.WWHD_STATE_DIR = "$s\st"; $e.WWHD_AUDIO_VOLUME = '0'
    foreach ($k in $e.Keys) { Set-Item "env:$k" $e[$k] }
    $p = Start-Process $Exe -ArgumentList "--game C:\SwapPort\game --save $s" -WorkingDirectory $d -PassThru -RedirectStandardError "$d\$phase.txt" -RedirectStandardOutput "$d\out.txt"
    $null = $p.Handle
    foreach ($k in $e.Keys) { Remove-Item "env:$k" }
    @{ n = $n; p = $p; log = "$d\$phase.txt" }
}
function Wait-Games($games, [int]$sec) {
    $end = (Get-Date).AddSeconds($sec)
    foreach ($g in $games) {
        if (-not $g.p.WaitForExit([int][Math]::Max(1, ($end - (Get-Date)).TotalMilliseconds))) { $g.p.Kill(); "$($g.n): stopped after $sec s" }
        "== $($g.n): $(Split-Path $g.log -Leaf), exit $($g.p.ExitCode)"
        Get-Content $g.log | Where-Object { $_ -match '\[state\]|levels\].*loaded|CRASH|fatal' -and $_ -notmatch 'talks to the portal' } | Select-Object -Last 14 | ForEach-Object { $_.Substring(0, [Math]::Min(230, $_.Length)) }
    }
}
if (-not $NoSave) {
    Wait-Games @(foreach ($n in 'a', 'b') { Start-Game $n 'save' @{ WWHD_TEST_LEVELS = $ways[$n]; WWHD_TEST_LEVEL_FRAMES = '500'; WWHD_PRESS = $press; WWHD_STATE_SAVE_AT = "$($at[$n]):1"; WWHD_EXIT_AT_FRAME = "$($at[$n] + 120)"; WWHD_DUMP_FRAMES = "$($at[$n] + 1)" } }) 100
}
$l = (0..($Loads - 1) | ForEach-Object { "$(1000 + $_ * 900):1" }) -join ','
Wait-Games @(foreach ($n in 'a', 'b') { Start-Game $n 'load' @{ WWHD_PRESS = '300-304:0100,320-324:0100,340-344:0100,380-384:8000,520-524:8000,580-584:8000'; WWHD_STATE_LOAD_AT = $l; WWHD_EXIT_AT_FRAME = "$(1100 + $Loads * 900)"; WWHD_DUMP_FRAMES = "$(1050 + $Loads * 900)" } }) 130
