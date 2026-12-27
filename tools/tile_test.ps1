# Do the savings of gfx/vulkan (tile_passes) change the picture? Every other frame is drawn with them; neighbours (old against new) must differ
# no more than frames two apart (same way of drawing, twice the movement).
param([string]$Map = 'tutorial/tutorial_b/tutorial_b', [int[]]$At = @(2700, 3100), [string]$Res = '1', [string]$Mode = '2', [string]$Name = 'tile', [int]$Seconds = 100, [string]$Env = '')
. C:\SwapPort\tools\env.ps1 *> $null
$d = "C:\SwapPort\run\$Name"; $s = "C:\SwapPort\savetest\$Name"; New-Item -ItemType Directory -Force $d, $s | Out-Null
Get-ChildItem env:WWHD_* | ForEach-Object { Remove-Item "env:$($_.Name)" }
Remove-Item "$d\frame_*.png", "$d\err.txt" -ErrorAction SilentlyContinue
$f = $At | ForEach-Object { $b = $_; 0..5 | ForEach-Object { $b + $_ * 2 } }
$env:WWHD_PRESS = '520-524:8000,580-584:8000,720-724:8000,750-754:2000,780-784:8000,' + ((900..1600 | Where-Object { $_ % 60 -eq 0 } | ForEach-Object { "$_-$($_+4):2000,$($_+20)-$($_+24):8000" }) -join ',')
$env:WWHD_TEST_LEVELS = $Map; $env:WWHD_TEST_LEVEL_FRAMES = '9000'; $env:WWHD_EXIT_AT_FRAME = "$($f[-1] + 8)"; $env:WWHD_SETTINGS = "$d\settings.ini"; $env:WWHD_STATE_DIR = "$s\st"
$env:WWHD_DUMP_FRAMES = $f -join ','; $env:WWHD_RES_SCALE = $Res; $env:WWHD_VK_NARROW_BARRIERS = '1'; $env:WWHD_VK_TILE_PASSES = $Mode; $env:WWHD_VK_STATS = '1'; $env:WWHD_AUDIO_VOLUME = '0'; $env:WWHD_UNCAPPED = '1'; $env:WWHD_AUTO_SKIP = '1'
foreach ($kv in $Env -split '\|') { if ($kv) { $k, $v = $kv -split '=', 2; Set-Item "env:$k" $v } }
$p = Start-Process C:\SwapPort\build\win\wwhd.exe -ArgumentList "--game C:\SwapPort\game --save $s" -WorkingDirectory $d -PassThru -RedirectStandardError "$d\err.txt" -RedirectStandardOutput "$d\out.txt"
$null = $p.Handle; if (-not $p.WaitForExit($Seconds * 1000)) { $p.Kill(); 'stopped by the time limit' }
Add-Type -AssemblyName System.Drawing
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System; using System.Drawing; using System.Drawing.Imaging; using System.Runtime.InteropServices;
public static class PicDiff {
  static byte[] L(string f, out int w, out int h) { using (var b = new Bitmap(f)) { w = b.Width; h = b.Height; var d = b.LockBits(new Rectangle(0,0,w,h), ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb); var r = new byte[d.Stride*h]; Marshal.Copy(d.Scan0, r, 0, r.Length); b.UnlockBits(d); return r; } }
  public static double[] D(string a, string b) { int w,h,x,y; var p = L(a, out w, out h); var q = L(b, out x, out y); long s = 0, n = 0; for (int i = 0; i < p.Length; i++) { if (i%4 == 3) continue; int d = Math.Abs(p[i]-q[i]); s += d; if (d > 24) n++; } return new double[]{ s/(p.Length*0.75), n*100.0/(p.Length*0.75) }; } }
'@
foreach ($b in $At) {
    $q = 0..5 | ForEach-Object { "$d\frame_$($b + $_ * 2).png" } | Where-Object { Test-Path $_ }
    if ($q.Count -lt 6) { "$Map $b missing pictures ($($q.Count))"; continue }
    $one = 0..4 | ForEach-Object { , [PicDiff]::D($q[$_], $q[$_ + 1]) }; $two = 0..3 | ForEach-Object { , [PicDiff]::D($q[$_], $q[$_ + 2]) }
    '{0} {1}: old/new mean {2}  over24 {3} %   |   same way mean {4}  over24 {5} %' -f $Map, $b, (($one | % { $_[0].ToString('0.00') }) -join ' '), (($one | % { $_[1].ToString('0.0') }) -join ' '), (($two | % { $_[0].ToString('0.00') }) -join ' '), (($two | % { $_[1].ToString('0.0') }) -join ' ')
}
Select-String "$d\err.txt" -Pattern 'fatal|crash|VK_ERROR|exception|passes/frame' | Select-Object -Last 2 | ForEach-Object { $_.Line }
