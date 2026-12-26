#!/usr/bin/env python3
"""Makes gen/hats.bin and gen/hats.c: the pictures of the hats of the user's own game for the figure editor.
usage: hat_pictures.py [--out FOLDER] [--sheet FILE.png]   (needs the game content in C:/SwapPort/game)

hats.bin: zlib( for every hat: SIZE x SIZE RGBA ); the ids are the game's (kTfbSpyroTag_Hat_*)"""
import os, re, struct, sys, zlib
sys.path.insert(0, os.environ.get("SWAP_TOOLS", os.path.dirname(os.path.abspath(__file__))))
from portraits import load, tiled, bc3, png

ARC = "C:/SwapPort/game/content/archives/"
SRC, SIZE = 160, 128


def hat_ids():  # the names of the enum kTfbSpyroTag_HatType, from the program
    from bind import S, word, text
    names, values = 0x1011D4F8, 0x1011E818
    return {text(word(names + 4 * i)): word(values + 4 * i) for i in range(0x9B)}


def picture(data):
    d = data[struct.unpack(">I", data[0x48:0x4C])[0] + 0x2000:]
    px, blocks = bytearray(SRC * SRC * 4), SRC // 4
    for by in range(blocks):
        for bx in range(blocks):
            o = tiled(bx, by, blocks)
            blk = d[o:o + 16]
            if len(blk) < 16:
                continue
            for i, c in enumerate(bc3(blk)):
                q = ((SRC - 1 - by * 4 - i // 4) * SRC + bx * 4 + i % 4) * 4
                px[q:q + 4] = bytes(c)
    return px


def shrink(px):  # box filter weighted by alpha
    out, f = bytearray(SIZE * SIZE * 4), SRC / SIZE
    spans = []
    for x in range(SIZE):
        a, b = x * f, (x + 1) * f
        spans.append([(s, min(s + 1, b) - max(s, a)) for s in range(int(a), min(SRC, int(b - 1e-6) + 1))])
    for y, sy in enumerate(spans):
        for x, sx in enumerate(spans):
            r = g = b = asum = 0.0
            for v, wy in sy:
                for u, wx in sx:
                    q = (v * SRC + u) * 4
                    a = px[q + 3] * wy * wx
                    asum += a
                    r += px[q] * a
                    g += px[q + 1] * a
                    b += px[q + 2] * a
            if asum:
                out[(y * SIZE + x) * 4:(y * SIZE + x) * 4 + 4] = bytes(min(255, round(v)) for v in (r / asum, g / asum, b / asum, asum / (f * f)))
    return out


def one(job):
    return job[0], bytes(shrink(picture(job[1])))


def main():
    from multiprocessing import Pool
    ids = hat_ids()
    trackers = load(ARC + "permanent.pak")["data/collectibletrackers.igx"].decode("utf-8")
    icons = load(ARC + "collectibleicons.pak")
    jobs = []
    for m in re.finditer(r'type="CHatCollectibleTracker"[^>]*>(.*?)</object>', trackers, re.S):
        icon = re.search(r'_iconJuiceMaterial" ref="([^."]+)', m[1])
        hat = re.search(r'_hatId" value="([^"]+)"', m[1])
        mat = icon and icons.get("materialinstances/%s.igz" % icon[1].lower())
        if not mat or not hat:
            print("no picture:", m[0][:200])
            continue
        tex = re.search(rb"textures:/([^\0]*?\.igz)", mat)[1].decode().lower()
        jobs.append((ids[hat[1]], icons["textures/" + tex]))
    jobs.sort()
    with Pool(6) as pool:
        done = pool.map(one, jobs, 4)
    gen = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "C:/SwapPort/gen"
    blob = zlib.compress(b"".join(d for _, d in done), 9)
    open(gen + "/hats.bin", "wb").write(blob)
    with open(gen + "/hats.c", "w") as f:
        f.write("// made by tools/hat_pictures.py from the user's own game\n"
                "const unsigned char swap_hats[] = {\n#embed \"hats.bin\"\n};\n"
                "const unsigned swap_hats_size = sizeof swap_hats;\n"
                "const unsigned short swap_hat_ids[] = {%s};\n" % ", ".join(str(i) for i, _ in done) +
                "const unsigned swap_hat_count = %d, swap_hat_px = %d;\n" % (len(done), SIZE))
    print("%d pictures, %d KB" % (len(done), len(blob) // 1024))
    if "--sheet" in sys.argv:
        cols, n = 14, SIZE
        rows = (len(done) + cols - 1) // cols
        w = bytearray(b"\x30\x40\x60\xff" * (cols * n * rows * n))
        for k, (_, d) in enumerate(done):
            for y in range(n):
                for x in range(n):
                    s, o = (y * n + x) * 4, ((k // cols * n + y) * cols * n + k % cols * n + x) * 4
                    for c in range(3):
                        w[o + c] = (d[s + c] * d[s + 3] + w[o + c] * (255 - d[s + 3])) // 255
        png(sys.argv[sys.argv.index("--sheet") + 1], cols * n, rows * n, bytes(w))


if __name__ == "__main__":
    main()
