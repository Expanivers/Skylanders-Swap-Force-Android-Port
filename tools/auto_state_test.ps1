# Automatic states while playing (every 10 s) with an empty shader cache, then a new start that loads them.
# Two games at once. Look for: blocks prepared, game stopped for, [hitch] caches, and the pictures shot after loading.
. C:\SwapPort\tools\env.ps1 *> $null
Get-ChildItem env:WWHD_* | ForEach-Object { Remove-Item "env:$($_.Name)" }
$start = '300-304:0100,320-324:0100,340-344:0100,380-384:8000,520-524:8000,580-584:8000'
$press = "$start," + ((900..2700 | Where-Object { $_ % 60 -eq 0 } | ForEach-Object { "$_-$($_+4):2000,$($_+20)-$($_+24):8000,$($_+40)-$($_+44):1000" }) -join ',')
# over another level first: started directly, these two stay black or drop the player into nothing
$ways = @{ a = 'tutorial/tutorial_b/tutorial_b%wildwoods/ww1/ww1'; b = 'wildwoods/ww1/ww1%tutorial/tutorial_b/tutorial_b' }
function Start-Game([string]$n, [string]$phase, [hashtable]$e) {
    $d = "C:\SwapPort\run\auto_$n"; $s = "C:\SwapPort\savetest\auto_$n"
    New-Item -ItemType Directory -Force $d, "$s\st" | Out-Null
    $e.WWHD_SETTINGS = "$d\settings.ini"; $e.WWHD_STATE_DIR = "$s\st"; $e.WWHD_AUDIO_VOLUME = '0'; $e.WWHD_HITCH_LOG = '1'; $e.WWHD_SHADER_CACHE = "$d\shaders.bin"
    foreach ($k in $e.Keys) { Set-Item "env:$k" $e[$k] }
    $p = Start-Process C:\SwapPort\build\win\wwhd.exe -ArgumentList "--game C:\SwapPort\game --save $s" -WorkingDirectory $d -PassThru -RedirectStandardError "$d\$phase.txt" -RedirectStandardOutput "$d\out.txt"
    $null = $p.Handle; foreach ($k in $e.Keys) { Remove-Item "env:$k" }
    @{ n = $n; p = $p; log = "$d\$phase.txt" }
}
function Wait-Games($games, [int]$sec) {
    $end = (Get-Date).AddSeconds($sec)
    foreach ($g in $games) {
        if (-not $g.p.WaitForExit([int][Math]::Max(1, ($end - (Get-Date)).TotalMilliseconds))) { $g.p.Kill(); "$($g.n): stopped after $sec s" }
        "== $($g.n) $(Split-Path $g.log -Leaf), exit $($g.p.ExitCode)"
        Get-Content $g.log | Where-Object { $_ -match '\[state\]|CRASH|fatal|save skipped' } | Select-Object -Last 14 | ForEach-Object { $_.Substring(0, [Math]::Min(200, $_.Length)) }
    }
}
Get-ChildItem C:\SwapPort\run\auto_a, C:\SwapPort\run\auto_b -Filter 'frame_*.png' -ErrorAction SilentlyContinue | Remove-Item
Get-ChildItem C:\SwapPort\run\auto_a, C:\SwapPort\run\auto_b -Filter 'shaders.bin*' -Recurse -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
Wait-Games @(foreach ($n in 'a', 'b') { Start-Game $n 'save' @{ WWHD_TEST_LEVELS = $ways[$n]; WWHD_TEST_LEVEL_FRAMES = '500'; WWHD_PRESS = $press; WWHD_AUTO_STATE_SECONDS = '6'; WWHD_EXIT_AT_FRAME = '2400'; WWHD_DUMP_FRAMES = '2100,2200,2300,2390' } }) 105
Wait-Games @(foreach ($n in 'a', 'b') { Start-Game $n 'load' @{ WWHD_PRESS = $start; WWHD_STATE_LOAD_AT = '900:5'; WWHD_EXIT_AT_FRAME = '1800'; WWHD_DUMP_FRAMES = '1500,1600,1700,1790' } }) 75
