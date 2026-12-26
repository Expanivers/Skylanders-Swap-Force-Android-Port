"""Cuts the logo out of the game's title picture and writes portraits as PNG for icon.ps1."""
import sys, zlib
sys.path.insert(0, "C:/SwapPort/tools")
from collections import deque
from portraits import png, FIG, SIZE
from tga import tga
w, h, p = tga("C:/SwapPort/game/meta/bootTvTex.tga")
navy = lambda i: p[i] < 62 and p[i + 1] < 92 and p[i + 2] < 150
x0, y0, x1, y1 = 225, 150, 1062, 560
W, H = x1 - x0, y1 - y0
out = bytearray(W * H * 4)
seen = bytearray(W * H)
q = deque()
for x in range(W): q += [(x, 0), (x, H - 1)]
for y in range(H): q += [(0, y), (W - 1, y)]
while q:  # everything reachable from the edge without crossing the dark outline is background
    x, y = q.popleft()
    if x < 0 or y < 0 or x >= W or y >= H or seen[y * W + x]: continue
    if navy(((y + y0) * w + x + x0) * 4): continue
    seen[y * W + x] = 1
    q += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
for y in range(H):
    for x in range(W):
        i, o = ((y + y0) * w + x + x0) * 4, (y * W + x) * 4
        n = sum(seen[min(H - 1, max(0, y + dy)) * W + min(W - 1, max(0, x + dx))] for dy in (-1, 0, 1) for dx in (-1, 0, 1))
        a = 0 if seen[y * W + x] else 255 - n * 22
        c = (20, 46, 98) if n and a else p[i:i + 3]
        out[o:o + 4] = bytes(c) + bytes((max(0, a),))
png("C:/SwapPort/run/logo.png", W, H, bytes(out))
raw = zlib.decompress(open("C:/SwapPort/gen/portraits.bin", "rb").read())
ids = list(FIG)
for name, k in (("wash", 2015), ("blast", 2004), ("magna", 2010), ("spyro", 16)):
    i = ids.index(k); n = SIZE * SIZE * 4
    png("C:/SwapPort/run/face_%s.png" % name, SIZE, SIZE, raw[i * n:(i + 1) * n])
print("ok", W, H)
