#!/usr/bin/env python3
"""Makes gen/portraits.bin and gen/portraits.c: the toy collection pictures of the user's own game for the
figure menu. usage: portraits.py [--sheet FILE.png]   (needs the game content in C:/SwapPort/game)

portraits.bin: zlib( for every figure of FIG, then of VARIANT: SIZE x SIZE RGBA )"""
import os, re, struct, sys, zlib

ARC = "C:/SwapPort/game/content/archives/toycollectionimages.pak"
GEN = "C:/SwapPort/gen"
SRC, SIZE = 192, 192
# our figure id -> the game's name of its picture (materialinstances/toycollection/collection_<name>)
FIG = {2000: "body_aviator", 2001: "body_stormbird", 2002: "body_miner", 2003: "body_statue", 2004: "body_fireknight",
       2005: "body_fireworks", 2006: "body_ninja", 2007: "body_gorilla", 2008: "body_fortune", 2009: "body_panther",
       2010: "body_magnet", 2011: "body_spyder", 2012: "body_vampire", 2013: "body_cowboy", 2014: "body_freeze", 2015: "body_pirate",
       3000: "catgryphon", 3001: "puffer", 3002: "lockjaw", 3003: "scorpion", 3004: "fryno", 3005: "sungirl", 3006: "beetree",
       3007: "shaman", 3008: "dunebug", 3009: "fangirl", 3010: "dabomb", 3011: "windup", 3012: "topsyderby", 3013: "reaper", 3014: "swordfish", 3015: "eelgirl", 100: "jetvac", 101: "swarm", 102: "crusher",
       103: "flashwing", 104: "hothead", 105: "hotdog", 106: "chill", 107: "thumpback", 108: "popfizz", 109: "ninjini",
       110: "bouncer", 111: "sprocket", 112: "treerex", 113: "shroomboom", 114: "eyebrawl", 115: "frightrider",
       0: "whirlwind", 1: "sonicboom", 2: "warnado", 3: "lightningrod", 4: "bash", 5: "terrafin", 6: "dinorang",
       7: "prismbreak", 8: "sunburn", 9: "eruptor", 10: "ignitor", 11: "flameslinger", 12: "zap", 13: "whamshell",
       14: "gillgrunt", 15: "slambam", 16: "spyro", 17: "voodood", 18: "doubletrouble", 19: "triggerhappy", 20: "drobot",
       21: "drillsergeant", 22: "boomer", 23: "wreckingball", 24: "camo", 25: "zook", 26: "stealthelf", 27: "stumpsmash",
       28: "darkspyro", 29: "hex", 30: "chopchop", 31: "ghostroaster", 32: "cynder", 200: "magicitem_anvilrain",
       201: "magicitem_hiddentreasure", 202: "magicitem_healingelixir", 203: "magicitem_ghostpirateswords",
       204: "magicitem_hourglass", 205: "expansion_skyironshield", 206: "expansion_wingedboots", 207: "expansion_sparxthedragonfly",
       208: "magicitem_cannonsilver", 209: "magicitem_catapult",
       404: "bash_legendary", 416: "spyro_legendary", 419: "triggerhappy_legendary", 430: "chopchop_legendary",
       505: "pet_terrabite", 514: "pet_gillrunt", 519: "pet_triggersnappy", 526: "pet_whisperelf", 540: "pet_liltreerex",
       541: "pet_lilthumpback", 542: "pet_lilninjini", 543: "pet_lileyebrawl", 3200: "magicitem_hammer",
       3201: "magicitem_diamond", 3202: "expansion_sheep", 3203: "magicitem_gramaphone", 300: "magicitem_dragonspeak",
       301: "magicitem_empireofice", 302: "expansion_pirateship", 303: "magicitem_darklightcrypt", 304: "expansion_volcanicvault",
       3300: "expansion_sheepwreckisland", 3301: "expansion_clocktower", 3302: "expansion_mulcanforge", 3303: "magicitem_ballista"}
# (id, variant) -> picture, as toydata.pak names it; a variant that is not here has none of its own
VARIANT = {(0, 0x1801): "whirlwind_reposed", (0, 0x1C02): "whirlwind_artdeco", (0, 0x2805): "whirlwind_reposed2013",
           (1, 0x1801): "sonicboom_reposed", (2, 0x2206): "warnado_lightcore", (3, 0x1801): "lightningrod_reposed",
           (4, 0x1801): "bash_reposed", (5, 0x1801): "terrafin_reposed", (5, 0x2805): "terrafin_reposed2013",
           (7, 0x1206): "prismbreak_lightcore", (7, 0x1801): "prismbreak_reposed", (7, 0x2805): "prismbreak_reposed2013",
           (9, 0x1206): "eruptor_lightcore", (9, 0x1801): "eruptor_reposed", (9, 0x2805): "eruptor_reposed2013",
           (9, 0x2C02): "eruptor_molten", (10, 0x1801): "ignitor_reposed", (10, 0x1C03): "ignitor_legendary",
           (11, 0x1801): "flameslinger_reposed", (12, 0x1801): "zap_reposed", (13, 0x2206): "whamshell_lightcore",
           (14, 0x1801): "gillgrunt_reposed", (14, 0x2805): "gillgrunt_reposed2013", (15, 0x1801): "slambam_reposed",
           (15, 0x1C03): "slambam_legendary", (16, 0x1801): "spyro_reposed", (16, 0x2805): "spyro_reposed2013",
           (16, 0x2C02): "darkspyro_reposed2013", (18, 0x1801): "doubletrouble_reposed", (18, 0x1C02): "doubletrouble_royal",
           (19, 0x1801): "triggerhappy_reposed", (19, 0x2805): "triggerhappy_reposed2013",
           (19, 0x2C02): "triggerhappy_easterholiday", (20, 0x1206): "drobot_lightcore", (20, 0x1801): "drobot_reposed",
           (21, 0x1801): "drillsergeant_reposed", (23, 0x1801): "wreckingball_reposed", (24, 0x2805): "camo_reposed2013",
           (25, 0x1801): "zook_reposed", (26, 0x1801): "stealthelf_reposed", (26, 0x1C03): "stealthelf_legendary",
           (26, 0x2805): "stealthelf_reposed2013", (26, 0x2C02): "stealthelf_darkninja", (27, 0x1801): "stumpsmash_reposed",
           (29, 0x1206): "hex_lightcore", (29, 0x1801): "hex_reposed", (30, 0x1801): "chopchop_reposed",
           (30, 0x2805): "chopchop_reposed2013", (32, 0x1801): "cynder_reposed", (32, 0x2805): "cynder_reposed2013",
           (100, 0x1206): "jetvac_lightcore", (100, 0x1403): "jetvac_legendary", (100, 0x2805): "jetvac_reposed",
           (102, 0x1602): "crusher_granite", (103, 0x1402): "flashwing_jade", (103, 0x2206): "flashwing_lightcore",
           (105, 0x1402): "hotdog_molten", (105, 0x2805): "hotdog_reposed2013", (106, 0x1206): "chill_lightcore",
           (106, 0x1603): "chill_legendary", (106, 0x2805): "chill_reposed2013", (108, 0x1206): "popfizz_lightcore",
           (108, 0x1402): "popfizz_special", (108, 0x2805): "popfizz_reposed2013", (109, 0x1602): "ninjini_scarlet",
           (110, 0x1603): "bouncer_legendary", (111, 0x2805): "sprocket_reposed2013", (112, 0x1602): "treerex_gnarly",
           (113, 0x1206): "shroomboom_lightcore", (115, 0x1011): "frightrider_special",
           (201, 0x0002): "magicitem_hiddentreasuresilver", (208, 0x1602): "magicitem_cannon",
           (2001, 0x2403): "stormbird_legendary", (2004, 0x2402): "fireknight_dark", (2005, 0x2402): "body_firekracken_altdeco",
           (2008, 0x2402): "fortune_altdeco", (2010, 0x2402): "body_magnacharge_altdeco", (2012, 0x2403): "vampire_legendary",
           (2013, 0x2402): "body_cowboy_altdeco", (2014, 0x2402): "body_freeze_altdeco", (2015, 0x2402): "pirate_dark",
           (3002, 0x2402): "lockjaw_dark", (3005, 0x2206): "eclipse_lightcore", (3006, 0x2206): "treehive_lightcore",
           (3006, 0x2402): "treehive_winterholiday", (3007, 0x2403): "shaman_legendary", (3009, 0x2206): "starstrike_lightcore",
           (3009, 0x2602): "starstrike_altdecolc", (3010, 0x2206): "countdown_lightcore",
           (3010, 0x2402): "countdown_worldcupholiday", (3013, 0x2206): "reaper_lightcore", (3013, 0x2603): "reaper_legendary"}


def load(path):  # the engine's archive: 32 KiB deflate chunks at 2 KiB sectors
    d = open(path, "rb").read()
    h = struct.unpack(">14I", d[:56])
    n, names, out = h[3], d[h[11]:h[11] + h[12]], {}
    for i in range(n):
        o = struct.unpack(">I", names[i * 4:i * 4 + 4])[0]
        name = names[o:names.index(b"\0", o)].decode("latin1").replace("\\", "/")
        _, off, size, mode = struct.unpack(">4I", d[56 + 4 * n + 16 * i:72 + 4 * n + 16 * i])
        if mode == 0xFFFFFFFF:
            out[name] = d[off:off + size]
            continue
        data = b""
        while len(data) < size:
            ln = struct.unpack("<H", d[off:off + 2])[0]
            try:
                part = zlib.decompressobj(-15).decompress(d[off + 2:off + 2 + ln])
                off += ln + 2
            except zlib.error:
                k = min(0x8000, size - len(data))
                part = d[off:off + k]
                off += k
            data += part
            off = (off + 0x7FF) & ~0x7FF
            if not part:
                break
        out[name] = data
    return out


def tiled(x, y, pitch):  # byte offset of a 16-byte block, 1D_TILED_THIN1
    b = lambda v, i: v >> i & 1
    elem = 16 * (b(y, 0) | b(x, 0) << 1 | b(x, 1) << 2 | b(x, 2) << 3 | b(y, 1) << 4 | b(y, 2) << 5)
    return (x // 8 + pitch // 8 * (y // 8)) * 1024 + elem


def bc3(block):
    a0, a1 = block[0], block[1]
    bits = int.from_bytes(block[2:8], "little")
    al = [a0, a1] + ([((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)] if a0 > a1 else [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255])
    c0, c1, idx = struct.unpack("<HHI", block[8:16])
    rgb = lambda c: ((c >> 11) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31)
    p, q = rgb(c0), rgb(c1)
    col = [p, q, tuple((2 * i + j) // 3 for i, j in zip(p, q)), tuple((i + 2 * j) // 3 for i, j in zip(p, q))]
    return [col[idx >> 2 * i & 3] + (al[bits >> 3 * i & 7],) for i in range(16)]


def png(path, w, h, rgba):
    raw = b"".join(b"\0" + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b""))


def picture(data):
    base = struct.unpack(">I", data[0x48:0x4C])[0] + 0x2000  # the section with the texels, after its padding
    d, blocks = data[base:], SRC // 4
    px = bytearray(SRC * SRC * 4)
    for by in range(blocks):
        for bx in range(blocks):
            o = tiled(bx, by, 48)
            blk = d[o:o + 16]
            if len(blk) < 16:
                continue
            for i, c in enumerate(bc3(blk)):
                q = ((SRC - 1 - by * 4 - i // 4) * SRC + bx * 4 + i % 4) * 4
                px[q:q + 4] = bytes(c)
    return px


def shrink(px, n):  # box filter weighted by alpha
    out = bytearray(n * n * 4)
    f = SRC / n
    for y in range(n):
        for x in range(n):
            acc, wsum, asum = [0.0] * 3, 0.0, 0.0
            y0, x0 = y * f, x * f
            for sy in range(int(y0), min(SRC, int(y0 + f - 1e-6) + 1)):
                wy = min(sy + 1, y0 + f) - max(sy, y0)
                for sx in range(int(x0), min(SRC, int(x0 + f - 1e-6) + 1)):
                    w = wy * (min(sx + 1, x0 + f) - max(sx, x0))
                    q = (sy * SRC + sx) * 4
                    a = px[q + 3] * w
                    asum += a
                    wsum += w
                    for k in range(3):
                        acc[k] += px[q + k] * a
            o = (y * n + x) * 4
            if asum:
                out[o:o + 3] = bytes(min(255, round(v / asum)) for v in acc)
            out[o + 3] = min(255, round(asum / wsum))
    return out


def one(job):
    i, data = job
    return i, bytes(shrink(picture(data), SIZE))


def main():
    from multiprocessing import Pool
    arc = load(ARC)
    jobs = []
    for i, name in [((i, 0xFFFF), n) for i, n in FIG.items()] + list(VARIANT.items()):
        key = "materialinstances/toycollection/collection_%s.igz" % name
        m = arc.get(key) or arc.get(key.replace(".igz", "_normal.igz"))
        assert m, "no picture for %s %s" % (i, name)
        tex = re.search(rb"textures:/(JuiceStandard_Collections_[^\0]*?\.igz)", m)[1].decode().lower()
        jobs.append((i, arc["textures/" + tex]))
    with Pool(6) as pool:
        done = pool.map(one, jobs, 4)
    blob = zlib.compress(b"".join(d for _, d in done), 9)
    open(GEN + "/portraits.bin", "wb").write(blob)
    with open(GEN + "/portraits.c", "w") as f:
        f.write("// made by tools/portraits.py from the user's own game\n"
                "const unsigned char swap_portraits[] = {\n#embed \"portraits.bin\"\n};\n"
                "const unsigned swap_portraits_size = sizeof swap_portraits;\n"
                "const unsigned short swap_portrait_ids[] = {%s};\n" % ", ".join(str(i[0]) for i, _ in done) +
                "const unsigned short swap_portrait_variants[] = {%s};\n" % ", ".join("0x%04X" % i[1] for i, _ in done) +
                "const unsigned swap_portrait_count = %d, swap_portrait_px = %d;\n" % (len(done), SIZE))
    print("%d pictures, %d KB" % (len(done), len(blob) // 1024))
    if "--sheet" in sys.argv:
        cols, n = 12, SIZE
        rows = (len(done) + cols - 1) // cols
        w = bytearray(b"\x30\x40\x60\xff" * (cols * n * rows * n))
        for k, (_, d) in enumerate(done):
            for y in range(n):
                for x in range(n):
                    s, o = (y * n + x) * 4, ((k // cols * n + y) * cols * n + k % cols * n + x) * 4
                    a = d[s + 3]
                    for c in range(3):
                        w[o + c] = (d[s + c] * a + w[o + c] * (255 - a)) // 255
        png(sys.argv[sys.argv.index("--sheet") + 1], cols * n, rows * n, bytes(w))


if __name__ == "__main__":
    main()
