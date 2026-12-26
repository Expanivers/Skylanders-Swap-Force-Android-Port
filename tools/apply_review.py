"""One-off edits from the review of the new system functions."""
T = "C:/SwapPort/tools/patch_runtime.py"
H = "C:/SwapPort/swap/runtime/src/hle/"


def edit(path, *subs):
    s = open(path, encoding="utf-8").read()
    for a, b in subs:
        assert s.count(a) == 1, (path, s.count(a), a[:80])
        s = s.replace(a, b)
    open(path, "w", encoding="utf-8", newline="\n").write(s)


# the game copies initialised semaphores around: the count lives in the guest struct (+0xC)
edit(T,
     ("    std::condition_variable cv;\n    int count = 0;\n};\nstatic ObjTable<HSem> g_sems;",
      "    std::condition_variable cv;\n};\nstatic ObjTable<HSem> g_sems;\n"
      "static int sem_count(uint32_t a) { return (int)ld32(a + 0xC); }  // in the guest struct: the game copies it"),
     ("        s->count = count;\n    }\n    s->cv.notify_all();\n    st32(addr, 0x73506852);",
      "        st32(addr + 0xC, (uint32_t)count);\n    }\n    s->cv.notify_all();\n    st32(addr, 0x73506852);"),
     ("    park_wait(lk, s->cv, [&] { return s->count > 0; }, W_EVENT, arg(c, 0));\n    ret(c, (uint32_t)s->count--);",
      "    const uint32_t a = arg(c, 0);\n    park_wait(lk, s->cv, [&] { return sem_count(a) > 0; }, W_EVENT, a);\n"
      "    const int n = sem_count(a);\n    st32(a + 0xC, (uint32_t)(n - 1));\n    ret(c, (uint32_t)n);"),
     ("    ret(c, (uint32_t)s->count);\n    if (s->count > 0) s->count--;",
      "    const uint32_t a = arg(c, 0);\n    const int n = sem_count(a);\n    if (n > 0) st32(a + 0xC, (uint32_t)(n - 1));\n    ret(c, (uint32_t)n);"),
     ("        ret(c, (uint32_t)s->count++);",
      "        const uint32_t a = arg(c, 0);\n        const int n = sem_count(a);\n        st32(a + 0xC, (uint32_t)(n + 1));\n        ret(c, (uint32_t)n);"),
     ("    std::lock_guard<std::mutex> lk(s->m);\n    ret(c, (uint32_t)s->count);\n}",
      "    std::lock_guard<std::mutex> lk(s->m);\n    ret(c, (uint32_t)sem_count(arg(c, 0)));\n}"),
     # two threads may read one handle at different positions
     ("HLE(coreinit, FSReadFileWithPos) {",
      "static std::mutex& file_lock(FILE* f) { static std::mutex m[32]; return m[((uintptr_t)f >> 5) & 31]; }\nHLE(coreinit, FSReadFileWithPos) {"),
     ("        if (host::file_seek(f, pos, SEEK_SET) == 0) n = fread(",
      "        std::lock_guard<std::mutex> fl(file_lock(f));\n        if (host::file_seek(f, pos, SEEK_SET) == 0) n = fread("),
     ("        if (host::file_seek(f, pos, SEEK_SET) == 0) n = fwrite(",
      "        std::lock_guard<std::mutex> fl(file_lock(f));\n        if (host::file_seek(f, pos, SEEK_SET) == 0) n = fwrite("))
edit(H + "swap_misc.cpp",
     ("HLE(nn_ac, ACIsFailure) { ret(c, arg(c, 0) >> 31); }", "HLE(nn_ac, ACIsFailure) { ret(c, ld32(arg(c, 0)) >> 31); }  // (Result*)"))
edit(H + "portal.cpp",
     ("    case 'A':  // activate\n        g_active = d[1] != 0;", "    case 'A': {  // activate; figures are announced once\n        const bool was = g_active;\n        g_active = d[1] != 0;"),
     ("        if (g_active)\n            for (Slot& s : g_slot)\n                if (s.used) s.queued = {kAdded, kPresent};\n        break;",
      "        if (g_active && !was)\n            for (Slot& s : g_slot)\n                if (s.used) s.queued = {kAdded, kPresent};\n        break;\n    }"))
