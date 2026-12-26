"""One-off: before the game decodes the next movie picture, everything drawn so far is uploaded."""
G = "C:/SwapPort/tools/gen_swap.py"
OLD = "c->r[10] = ld32(c->r[30] + 0x0000002Cu); /* 02A83EEC"
NEW = "{ extern void swap_movie_sync(void); swap_movie_sync(); } " + OLD
t = open(G, encoding="utf-8").read()
if "swap_movie_sync" not in t:
    a = '0u + 0x00C00000u; /* 0256FDF0"),\n'
    assert t.count(a) == 1
    t = t.replace(a, a + '''    # movies: the game has waited for its own draw thread here and now decodes into the picture buffers again,
    # but our render queue may not have uploaded the old picture yet (torn pictures with wrong colours)
    ("02A83DF4", "%s", "%s"),
''' % (OLD, NEW))
    open(G, "w", encoding="utf-8", newline="\n").write(t)
C = "C:/SwapPort/gen/code_091.c"
s = open(C, "rb").read()
if b"swap_movie_sync" not in s:
    assert s.count(OLD.encode()) == 1
    open(C, "wb").write(s.replace(OLD.encode(), NEW.encode()))
P = "C:/SwapPort/tools/patch_runtime.py"
p = open(P, encoding="utf-8").read()
if "swap_movie_sync" not in p:
    a = "HLE(gx2, GX2SetDefaultState) { set_default_state(); }\n"
    assert p.count(a) == 1
    p = p.replace(a, '''// called from the game's movie code (gen_swap.py CODE_PATCHES): the render thread has executed all that was
// drawn, so the picture buffers are in upload memory and may be overwritten
extern "C" void swap_movie_sync(void) {
    static const bool off = getenv("WWHD_NO_MOVIE_SYNC") != nullptr;
    if (off) return;
    BlockingScope b;
    render_sync(kSyncDrawDone);
}
''' + a)
    open(P, "w", encoding="utf-8", newline="\n").write(p)
print("ok")
