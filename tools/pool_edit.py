"""One-off: memory pool report in swap_levels.cpp (WWHD_POOL_LOG=1)."""
P = "C:/SwapPort/swap/runtime/src/hle/swap_levels.cpp"
s = open(P, encoding="utf-8").read()
if "pool_report" not in s:
    s = s.replace('extern "C" void f_022D1F7C(Cpu* __restrict c);\n',
                  'extern "C" void f_022D1F7C(Cpu* __restrict c);\nextern "C" void f_025695C0(Cpu* __restrict c);\n')
    s = s.replace("void step(Cpu* c) {\n", '''const bool g_pool_log = getenv("WWHD_POOL_LOG") != nullptr;
std::string words(uint32_t p, int n) {
    std::string o;
    char b[16];
    for (int i = 0; i < n; i++) { snprintf(b, sizeof b, " %08X", ld32(p + 4 * i)); o += b; }
    return o;
}
// the engine's memory pools (manager at [102D52A8]): what each one holds now and at most
void pool_report(Cpu* c, const char* when) {
    const uint32_t manager = ld32(0x102D52A8);
    static bool layout = false;
    for (uint32_t i = 0; i < 64; i++) {
        const uint32_t p = call(c, 0x0281B13C, {manager, i});
        if (p < 0x10000000 || p >= 0x50000000) continue;
        if (!layout) LOG("[pool] layout %u:%s", i, words(p, 32).c_str());
        const uint32_t vt = ld32(p), used = call(c, ld32(vt + 0xCC), {p});
        LOG("[pool] %s %2u @%08X size %u used %u peak %u", when, i, p, ld32(p + 0x44), used, ld32(p + 0x50));
    }
    layout = true;
}
// an allocation failed: the game shows an error screen, which can hang (it waits for the loading thread)
void alloc_failed(Cpu* c) {
    const uint32_t q = c->r[3], pool = ld32(q);
    LOG("[pool] allocation FAILED: pool %08X size %u align %u, request:%s", pool, ld32(q + 8), ld32(q + 4), words(q, 8).c_str());
    LOG("[pool] failed pool:%s", words(pool, 32).c_str());
    f_025695C0(c);
}

void step(Cpu* c) {
''', 1)
    s = s.replace("    const std::string& map = g_maps[next++];\n", '    if (g_pool_log) pool_report(c, "before");\n    const std::string& map = g_maps[next++];\n')
    s = s.replace("    dispatch::set(0x022D1F7C, frame);\n", "    dispatch::set(0x022D1F7C, frame);\n    dispatch::set(0x025695C0, alloc_failed);\n")
    open(P, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
