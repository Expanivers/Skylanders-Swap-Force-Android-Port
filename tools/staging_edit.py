"""One-off: two test switches to tell a cache problem of the emulator from buffers freed too early."""
P = "C:/SwapPort/tools/patch_runtime.py"
t = open(P, encoding="utf-8").read()
if "WWHD_TEST_CLFLUSH" not in t:
    a = '''      ("Surface* find_or_create_surface(const SurfaceDesc& d,bool forRendering) {\\n",'''
    assert t.count(a) == 1
    t = t.replace(a, '''      ("        memcpy(staging.mapped,packed.data(),packed.size());\\n",
       "        memcpy(staging.mapped,packed.data(),packed.size());\\n        flush_upload(staging.mapped,packed.size());\\n"),
''' + a)
    a = '''    patch(p, ("  Buffer b;\\n  b.size'''.replace("\n", "\\n")
    assert t.count(a) == 1, t.count(a)
    t = t.replace(a, '''    patch(p, ("Buffer create_buffer(VkDeviceSize size, VkBufferUsageFlags usage,\\n",
              "// Android emulator only: writes the CPU caches back, for a GPU that reads past them\\n"
              "void flush_upload(const void* p, size_t n) {\\n"
              "#if defined(__ANDROID__) && defined(__x86_64__)\\n"
              "  static const bool on = [] { const char* e = getenv(\\"WWHD_TEST_CLFLUSH\\"); return !e || atoi(e) != 0; }();\\n"
              "  if (!on || !p) return;\\n"
              "  const char* c = reinterpret_cast<const char*>(uintptr_t(p) & ~uintptr_t(63));\\n"
              "  for (const char* end = static_cast<const char*>(p) + n; c < end; c += 64) __builtin_ia32_clflush(c);\\n"
              "  __builtin_ia32_mfence();\\n"
              "#else\\n  (void)p; (void)n;\\n#endif\\n}\\n"
              "Buffer create_buffer(VkDeviceSize size, VkBufferUsageFlags usage,\\n"),
          ("  for (auto b : slot.garbageBuffers) {\\n",
           "  // test: WWHD_TEST_KEEP=n frees buffers n submissions later than the fence allows\\n"
           "  static const size_t keep = getenv(\\"WWHD_TEST_KEEP\\") ? strtoul(getenv(\\"WWHD_TEST_KEEP\\"), nullptr, 10) : 0;\\n"
           "  if (keep) {\\n"
           "    static std::deque<decltype(slot.garbageBuffers)> held;\\n"
           "    held.push_back(std::move(slot.garbageBuffers));\\n"
           "    slot.garbageBuffers.clear();\\n"
           "    if (held.size() > keep) { slot.garbageBuffers = std::move(held.front()); held.pop_front(); }\\n"
           "  }\\n"
           "  for (auto b : slot.garbageBuffers) {\\n"),
          ('#include "write_watch.h"\\n', '#include "write_watch.h"\\n#include <deque>\\n'),
          ("  Buffer b;\\n  b.size''')
    a = '''       " uint64_t writeSeq=0,contentHash=0,lastCheckedFrame=~0ull,sparseHash=0;\\n uint64_t lastUsedFrame=0; // last looked up (evict_unused_textures)\\n"))'''
    assert t.count(a) == 1
    t = t.replace(a, a[:-1] + ''',
      ("void upload_surface(Surface*);\\n", "void upload_surface(Surface*);\\nvoid flush_upload(const void*,size_t);\\n"))''')
    open(P, "w", encoding="utf-8", newline="\n").write(t)
compile(open(P, encoding="utf-8").read(), P, "exec")
print("ok")
