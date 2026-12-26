"""One-off: free textures the game has not used for a while (upstream keeps every one for ever)."""
P = "C:/SwapPort/tools/patch_runtime.py"
t = open(P, encoding="utf-8").read()
a = 'patch(R + "gfx/vulkan/draw.cpp",'
assert t.count(a) == 1
if "evict_unused_textures" not in t:
    t = t.replace(a, r'''# Every texture has its own Vulkan memory block and upstream never frees one. This game loads new ones
# with every level: after some 17 levels the driver had no memory (or no allocations) left.
patch(R + "gfx/vulkan/backend.h",
      (" uint64_t writeSeq=0,contentHash=0,lastCheckedFrame=~0ull,sparseHash=0;\n",
       " uint64_t writeSeq=0,contentHash=0,lastCheckedFrame=~0ull,sparseHash=0;\n uint64_t lastUsedFrame=0; // last looked up (evict_unused_textures)\n"))
patch(R + "gfx/vulkan/surfaces.cpp",
      ("void latch_res_scale() {\n", r"""// Frame boundary: frees textures that were not looked up for a while. Only copies of guest memory go
// (they are uploaded again when needed); what the GPU rendered exists nowhere else and stays.
// Images are freed when the submissions using them have finished (destroy_surface_image).
static void evict_unused_textures() {
    if (R.frame % 8) return;
    static const bool off = getenv("WWHD_NO_EVICT") != nullptr;
    static const bool log = getenv("WWHD_VK_SURFACE_LOG") != nullptr;
    static uint64_t evicted = 0;
    const uint64_t age = R.surfaces.size() > 2500 ? 120 : 600;  // devices allow as few as 4096 allocations
    uint32_t budget = 48;  // per call, so that a level change does not cost one long frame
    for (auto it = R.surfaces.begin(); !off && budget && it != R.surfaces.end();) {
        Surface* s = it->second.get();
        if (s->gpuWritten || s->lastUsedFrame + age > R.frame) { ++it; continue; }
        R.linearTargets.erase(std::remove(R.linearTargets.begin(), R.linearTargets.end(), s), R.linearTargets.end());
        destroy_surface_image(s);
        it = R.surfaces.erase(it);
        --budget; ++evicted;
    }
    if (log && R.frame % 600 == 0) {
        size_t rendered = 0, oldRendered = 0;
        for (auto& [addr, s] : R.surfaces)
            if (s->gpuWritten) { ++rendered; if (s->lastUsedFrame + 600 < R.frame) ++oldRendered; }
        LOG("[surfaces] frame %llu: %zu images, %zu of them rendered (%zu unused for 600 frames), %llu evicted so far",
            (unsigned long long)R.frame, R.surfaces.size(), rendered, oldRendered, (unsigned long long)evicted);
    }
}
void latch_res_scale() {
    evict_unused_textures();
"""),
      ("Surface* find_or_create_surface(const SurfaceDesc& d,bool forRendering) {\n",
       "static Surface* lookup_surface(const SurfaceDesc& d,bool forRendering);\n"
       "Surface* find_or_create_surface(const SurfaceDesc& d,bool forRendering) {\n"
       "    Surface* s=lookup_surface(d,forRendering);\n    if(s)s->lastUsedFrame=R.frame;\n    return s;\n}\n"
       "static Surface* lookup_surface(const SurfaceDesc& d,bool forRendering) {\n"))
''' + a)
    open(P, "w", encoding="utf-8", newline="\n").write(t)
print("ok")
