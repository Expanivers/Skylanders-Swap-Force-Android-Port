"""One-off: string pool 5 -> 12 MB (generator + generated file), and a touch log for tests."""
G = "C:/SwapPort/tools/gen_swap.py"
t = open(G, encoding="utf-8").read()
if "CODE_PATCHES" not in t:
    t = t.replace("def dedupe(path):\n", '''# (function, generated text, replacement): changes to the game's code
CODE_PATCHES = [
    # size of the engine's "String" memory pool: after some ten levels in one session its 5 MB were full;
    # the game then waits for ever for its loading thread. More than 100 MB of the system pool are unused.
    ("0256FDB8", "0u + 0x00500000u; /* 0256FDF0", "0u + 0x00C00000u; /* 0256FDF0"),
]


def patch_code(out):
    import glob
    left = list(CODE_PATCHES)
    for q in sorted(glob.glob(os.path.join(out, "code_*.c"))):
        s = open(q).read()
        for p in [p for p in left if "void f_%s(" % p[0] in s and p[1] in s]:
            assert s.count(p[1]) == 1, p
            open(q, "w").write(s.replace(p[1], p[2]))
            s = open(q).read()
            left.remove(p)
            print("patched f_%s in %s" % (p[0], os.path.basename(q)))
    assert not left, left


def dedupe(path):
''')
    t = t.replace("    r.run(out, 30000)\n", "    r.run(out, 30000)\n    patch_code(out)\n")
    open(G, "w", encoding="utf-8", newline="\n").write(t)
    C = "C:/SwapPort/gen/code_047.c"
    raw = open(C, "rb").read()
    a = b"0u + 0x00500000u; /* 0256FDF0"
    assert raw.count(a) == 1
    open(C, "wb").write(raw.replace(a, b"0u + 0x00C00000u; /* 0256FDF0"))
P = "C:/SwapPort/tools/patch_runtime.py"
p = open(P, encoding="utf-8").read()
if "touch %s at" not in p:
    a = '''      ("    s.touch = g_touch;\\n", "    touch_pad::apply(s);  // on-screen controls\\n    s.touch = g_touch;\\n"),\n'''
    assert p.count(a) == 1
    p = p.replace(a, a + '''      ("    static uint32_t last_buttons = 0;\\n",
       "    static uint32_t last_buttons = 0;\\n    static bool last_touch = false;\\n"
       "    if (log_buttons && s.touch != last_touch) {\\n"
       "        LOG(\\"[input] frame %llu touch %s at %.3f %.3f, sticks %.2f %.2f / %.2f %.2f\\", (unsigned long long)render::frame_count(),\\n"
       "            s.touch ? \\"down\\" : \\"up\\", s.tx, s.ty, s.lx, s.ly, s.rx, s.ry);\\n"
       "        last_touch = s.touch;\\n    }\\n"),
''')
    open(P, "w", encoding="utf-8", newline="\n").write(p)
print("ok")
