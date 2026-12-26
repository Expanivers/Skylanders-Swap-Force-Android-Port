# Saves in two levels, starts the game anew and loads from the main menu, then twice more in the level.
param([string]$Map = 'wildwoods/ww1/ww1', [string]$Warp = '1950:-1162,-3263,450', [switch]$NoBuild)
$t = 'C:\SwapPort\tools\pair_test.ps1'; $nb = @{}; if ($NoBuild) { $nb.NoBuild = $true }
& $t @nb -A 'WWHD_STATE_SAVE_AT=2060:1' -B "WWHD_STATE_SAVE_AT=2100:1|WWHD_TEST_LEVELS=$Map|WWHD_AUTO_SKIP=1|WWHD_TEST_WARP=$Warp" -SaveB 'gate_1' -Stick '1950-2400:-0.3:1' -Frames '2050,2090,2150' -To 2160 -Match '\[state\] (slot|not)' -Lines 6
Copy-Item C:\SwapPort\run\pair_sheet.png C:\SwapPort\run\pair1.png
& $t -NoBuild -NoLevel -A 'WWHD_STATE_LOAD_AT=1300:1,2000:1,2200:1' -B 'WWHD_STATE_LOAD_AT=1000:1,1900:1,2200:1' -SaveB 'gate_1' -PressTo 900 -Frames '1500,1700,1890,2150,2500' -To 2520 -Match '\[state\] (slot|not)|levels\]' -Lines 14
