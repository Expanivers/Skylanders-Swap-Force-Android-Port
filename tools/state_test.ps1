# Builds the PC version and tests the save states in two games at once, each with its own folders:
# a) many loads in one level   b) loads across a level change (must be refused, then work again).
param([switch]$NoBuild)
. C:\SwapPort\tools\env.ps1 *> $null
if (-not $NoBuild) {
    cmake --build C:/SwapPort/build/win --target wwhd -j 7 2>$null | Select-String 'error|FAILED|undefined' | Select-Object -First 24 | ForEach-Object { $_.Line }
    if ($LASTEXITCODE) { 'build failed'; exit 1 }
}
Get-ChildItem env:WWHD_* | ForEach-Object { Remove-Item "env:$($_.Name)" }
$press = '300-304:0100,320-324:0100,340-344:0100,380-384:8000,520-524:8000,580-584:8000,' +
    ((900..3600 | Where-Object { $_ % 60 -eq 0 } | ForEach-Object { "$_-$($_+4):2000,$($_+20)-$($_+24):8000,$($_+40)-$($_+44):1000" }) -join ',')
$loadsA = (0..19 | ForEach-Object { "$(1780 + $_ * 60):1" }) -join ','
$tests = @(
    @{ n = 'a'; e = @{ WWHD_TEST_LEVELS = 'tutorial/tutorial_b/tutorial_b'; WWHD_STATE_SAVE_AT = '1700:1'; WWHD_STATE_LOAD_AT = $loadsA; WWHD_EXIT_AT_FRAME = '3050'; WWHD_DUMP_FRAMES = '1701,1790,2990,3040' } },
    @{ n = 'b'; e = @{ WWHD_TEST_LEVELS = 'tutorial/tutorial_b/tutorial_b%wildwoods/ww1/ww1'; WWHD_TEST_LEVEL_FRAMES = '500'; WWHD_STATE_SAVE_AT = '1600:1,2700:2'; WWHD_STATE_LOAD_AT = '1700:1,1800:1,2600:1,2800:2,2900:2'; WWHD_EXIT_AT_FRAME = '3050'; WWHD_DUMP_FRAMES = '1601,1810,2690,2910' } })
foreach ($t in $tests) {
    $t.d = "C:\SwapPort\run\state_$($t.n)"; $s = "C:\SwapPort\savetest\state_$($t.n)"
    New-Item -ItemType Directory -Force $t.d, $s, "$s\st" | Out-Null
    $env:WWHD_PRESS = $press; $env:WWHD_STICK = '1000-90000:0.3:1'; $env:WWHD_SETTINGS = "$($t.d)\settings.ini"; $env:WWHD_STATE_DIR = "$s\st"
    foreach ($k in $t.e.Keys) { Set-Item "env:$k" $t.e[$k] }
    $t.p = Start-Process C:\SwapPort\build\win\wwhd.exe -ArgumentList "--game C:\SwapPort\game --save $s" -WorkingDirectory $t.d -PassThru -RedirectStandardError "$($t.d)\err.txt" -RedirectStandardOutput "$($t.d)\out.txt"
    $null = $t.p.Handle
    foreach ($k in $t.e.Keys) { Remove-Item "env:$k" }
}
$end = (Get-Date).AddSeconds(200)
foreach ($t in $tests) {
    $left = [int][Math]::Max(1, ($end - (Get-Date)).TotalMilliseconds)
    $r = if ($t.p.WaitForExit($left)) { "exit $($t.p.ExitCode)" } else { $t.p.Kill(); 'still running, stopped' }
    "== $($t.n): $r"
    Get-Content "$($t.d)\err.txt" | Where-Object { $_ -match '\[state\] slot \d+( loaded| not|:)|levels\].*loaded|CRASH|fatal' } | ForEach-Object { $_.Substring(0, [Math]::Min(210, $_.Length)) }
}
