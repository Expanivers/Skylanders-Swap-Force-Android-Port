#!/usr/bin/env python3
"""Adapt the copied wwhd runtime to SWAP Force. usage: patch_runtime.py WWHD SWAP

Always starts from the pristine files in WWHD, so it can be run again after changes."""
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import power_edit

SRC, DST = sys.argv[1], sys.argv[2]


_patched = set()  # every patch() starts from the pristine file


def patch(path, *subs, append=""):
    assert path not in _patched, f"second patch() for {path} would drop the first"
    _patched.add(path)
    s = open(os.path.join(SRC, path), encoding="utf-8").read()
    for old, new in subs:
        assert s.count(old) == 1, "%s: %d matches for %r" % (path, s.count(old), old[:70])
        s = s.replace(old, new)
    s += append
    for old, new in power_edit.EXTRA.get(path, ()):
        assert s.count(old) == 1, "%s, power_edit.py: %d matches for %r" % (path, s.count(old), old[:70])
        s = s.replace(old, new)
    to, new = os.path.join(DST, path), s
    if os.path.exists(to) and open(to, encoding="utf-8", newline="").read() == new:
        return  # unchanged: a new date would make the build compile everything that includes it
    with open(to, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)
    print("patched", path)


R = "runtime/src/"
patch("runtime/include/ppc.h",
      ('#define PPC_LOOP() __asm__ __volatile__("" ::: "memory")\n',
       '#define PPC_LOOP() __asm__ __volatile__("" ::: "memory")\n'
       '/* SWAP Force: the same in loops that only read (gen_swap.py, spin_loops): they wait for another thread */\n'
       'void ppc_spin_preempt(Cpu* c);\n'
       '#define PPC_SPIN(c) do { PPC_LOOP(); if (__builtin_expect(g_core_preempt[(c)->core], 0)) ppc_spin_preempt(c); } while (0)\n'))
patch(R + "core.cpp", ("kTextSize = 0x01000000;  // 16 MiB covers cking.rpx .text",
                       "kTextSize = 0x02000000;  // SWAP Force's .text is 18 MiB"))
patch(R + "main.cpp",
      ('"/code/cking.rpx"', '"/code/nova-cafe-fin.rpx"'),
      ('mem::write_cstr(arg0, "cking.rpx", 16);', 'mem::write_cstr(arg0, "nova-cafe-fin", 16);'),
      ("    dispatch::init();\n", "    dispatch::init();\n    swap_levels_init();\n    gate_cheat_init();\n    swap_options_init();\n    dialog_skip_init();\n    zone_cheat_init();\n    life_cheat_init();\n    progress_cheat_init();\n    quick_start_init();\n    swap_state_init();\n"),
      ("void mem_setup_heaps(uint32_t data_end);\n", "void mem_setup_heaps(uint32_t data_end);\nvoid swap_levels_init();  // hle/swap_levels.cpp\nvoid gate_cheat_init();   // hle/gate_cheat.cpp\nvoid swap_options_init(); // swap_options.cpp\nvoid dialog_skip_init();  // hle/dialog_skip.cpp\nvoid zone_cheat_init();   // hle/zone_cheat.cpp\nvoid life_cheat_init();   // hle/life_cheat.cpp\nvoid progress_cheat_init();  // hle/progress_cheat.cpp\nvoid quick_start_init();  // hle/quick_start.cpp\nvoid swap_state_init();   // hle/swap_state.cpp\n"),
      ("[boot] Wind Waker HD %s", "[boot] SWAP Force port %s"))
# Zelda features that touch the game's memory or its pacing stay off
patch(R + "aspect.cpp", ("float on_swap() {\n", "float on_swap() {\n    return 16.0f / 9.0f;  // SWAP Force: no Zelda projections to update\n"))
patch(R + "gfx/display_modes.cpp",
      # no button in the corner that changes the picture mode: easily hit by mistake, and the settings have it
      ("bool view_button_enabled() {\n", "bool view_button_enabled() {\n    if (!getenv(\"WWHD_VIEW_BUTTON\")) return false;\n"),
      ("    L.tv = fit(dw, dh, tw, th, &L.scale);\n", "    L.tv = fit(dw, dh, tw, th, &L.scale);\n    if (picture_stretched()) L.tv = {0, 0, dw, dh};\n"),
      ('#include "display_modes.h"\n', '#include "display_modes.h"\n#include "../swap_options.h"\n'))
patch(R + "interp.cpp",
      ('#include "interp.h"\n', '#include "interp.h"\n#include "swap_options.h"\n'),
      ("void set_mode(int m) {\n", "void set_mode(int m) {\n    m = 0;  // SWAP Force: the frame interpolation is Zelda's\n"),
      ("uint32_t effective_swap_interval(uint32_t game) { return enabled() ? std::max<uint32_t>(1, game / 2) : game; }",
       "uint32_t effective_swap_interval(uint32_t game) { return game == 2 && swap60::on() ? 1 : game; }"),
      ("int vsync_rate() { return interp_on() ? frames_per_step() / 2 : 1; }", "int vsync_rate() { return 1; }"),
      ("    const char* e = getenv(\"WWHD_INTERP\");\n    return (e ? atoi(e) != 0 : g_env_fps != 0) && !true60::enabled();",
       "    return false;"))
patch(R + "hle/coreinit_misc.cpp",
      ('if (name == "cafe.language") value = console_language();',
       'if (name == "cafe.language") { std::string v; const int l = getenv("WWHD_LANGUAGE") ? atoi(getenv("WWHD_LANGUAGE")) : hostui::get("language", v) && !v.empty() ? atoi(v.c_str()) : 3; value = l >= 0 && l < 12 ? (uint32_t)l : 1; } else if (false) value = console_language();'),
      ("value = 49;   // USA", "value = 78;   // Germany (EU title)"))

# ---- save states (hle/swap_state.cpp)
patch(R + "savestate.cpp",
      (r'''uint32_t snap_ld32(uint32_t ea) {
''',
       r'''uint32_t (*snap_reader)(uint32_t) = nullptr;  // hle/swap_state.cpp
uint32_t snap_ld32(uint32_t ea) {
    if (snap_reader) return snap_reader(ea);
'''),
      )

# ---- file system
patch(R + "hle/fs.cpp", append=r'''
// ---------------------------------------------------------------- SWAP Force additions
static std::mutex& file_lock(FILE* f) { static std::mutex m[32]; return m[((uintptr_t)f >> 5) & 31]; }
HLE(coreinit, FSReadFileWithPos) {
    // (client, block, dst, size, count, pos, handle, flag)
    uint32_t dst = arg(c, 2), size = arg(c, 3), count = arg(c, 4), pos = arg(c, 5);
    FILE* f = file(arg(c, 6));
    if (!f || size == 0) { ret(c, 0); return; }
    size_t n = 0;
    {
        BlockingScope b;
        wwatch::HostWrite w(dst, (uint32_t)std::min<uint64_t>((uint64_t)size * count, 0x100000000ull - dst));
        std::lock_guard<std::mutex> fl(file_lock(f));
        if (host::file_seek(f, pos, SEEK_SET) == 0) n = fread(mem::ptr(dst), 1, (size_t)size * count, f);
    }
    ret(c, (uint32_t)(n / size));
}
HLE(coreinit, FSWriteFileWithPos) {
    uint32_t src = arg(c, 2), size = arg(c, 3), count = arg(c, 4), pos = arg(c, 5);
    FILE* f = file(arg(c, 6));
    if (!f || size == 0) { ret(c, 0); return; }
    size_t n = 0;
    {
        BlockingScope b;
        std::lock_guard<std::mutex> fl(file_lock(f));
        if (host::file_seek(f, pos, SEEK_SET) == 0) n = fwrite(mem::ptr(src), 1, (size_t)size * count, f);
        fflush(f);
    }
    ret(c, (uint32_t)(n / size));
}
HLE(coreinit, FSGetPosFile) {
    FILE* f = file(arg(c, 2));
    if (!f) { ret(c, FS_ACCESS_ERROR); return; }
    st32(arg(c, 3), (uint32_t)host::file_tell(f));
    ret(c, FS_OK);
}
HLE(coreinit, FSIsEof) {
    FILE* f = file(arg(c, 2));
    struct stat st;
    if (!f || fstat(fileno(f), &st) != 0) { ret(c, FS_ACCESS_ERROR); return; }
    ret(c, (uint64_t)host::file_tell(f) >= (uint64_t)st.st_size ? FS_END : FS_OK);
}
// The game's own files are read-only: only /vol/save may be changed
static bool writable(const std::string& gp) { return gp.rfind("/vol/save", 0) == 0 && gp.find("..") == std::string::npos; }
static int32_t remove_path(const std::string& gp) {
    if (!writable(gp)) return FS_ACCESS_ERROR;
    std::error_code ec;
    return std::filesystem::remove(host_path(gp), ec) ? FS_OK : FS_NOT_FOUND;
}
static int32_t rename_path(const std::string& from, const std::string& to) {
    if (!writable(from) || !writable(to)) return FS_ACCESS_ERROR;
    std::error_code ec;
    std::filesystem::rename(host_path(from), host_path(to), ec);
    return ec ? FS_NOT_FOUND : FS_OK;
}
HLE(coreinit, FSMakeDir) {
    std::string gp = mem::read_cstr(arg(c, 2));
    if (!writable(gp)) { ret(c, FS_ACCESS_ERROR); return; }
    std::error_code ec;
    ret(c, std::filesystem::create_directories(host_path(gp), ec) ? FS_OK : ec ? FS_ACCESS_ERROR : FS_EXISTS);
}
HLE(coreinit, FSRemove) { ret(c, remove_path(mem::read_cstr(arg(c, 2)))); }
HLE(coreinit, FSRename) { ret(c, rename_path(mem::read_cstr(arg(c, 2)), mem::read_cstr(arg(c, 3)))); }
HLE(coreinit, FSFlushQuota) { ret(c, FS_OK); }
HLE(coreinit, FSTruncateFile) {
    FILE* f = file(arg(c, 2));
    if (!f) { ret(c, FS_ACCESS_ERROR); return; }
    fflush(f);
#ifdef _WIN32
    ret(c, _chsize_s(_fileno(f), host::file_tell(f)) == 0 ? FS_OK : FS_ACCESS_ERROR);
#else
    ret(c, ftruncate(fileno(f), host::file_tell(f)) == 0 ? FS_OK : FS_ACCESS_ERROR);
#endif
}
HLE(nn_save, SAVERemove) { ret(c, remove_path(save_path(arg(c, 2), mem::read_cstr(arg(c, 3))))); }
HLE(nn_save, SAVERename) {
    ret(c, rename_path(save_path(arg(c, 2), mem::read_cstr(arg(c, 3))), save_path(arg(c, 2), mem::read_cstr(arg(c, 4)))));
}
HLE(nn_save, SAVEGetFreeSpaceSize) { st64(arg(c, 3), 64ull << 20); ret(c, FS_OK); }
HLE(nn_save, SAVEGetSharedDataTitlePath) { ret(c, FS_NOT_FOUND); }  // other Skylanders titles: none installed
HLE(nn_save, SAVEGetSharedSaveDataPath) { ret(c, FS_NOT_FOUND); }
bool swap_fs_writing() {  // save states wait: a half written save file must not be reopened or closed
    std::lock_guard<std::mutex> lk(g_fs_mutex);
    for (auto& [h, f] : g_files)
        if (f.mode.find_first_of("wa+") != std::string::npos) return true;
    return false;
}
''', *[("    return override.empty()?host_path(guest):override;\n",
    "    if(!override.empty())return override;\n"
    "    // the title update's own files (<game>/update/content) come before the base game's\n"
    "    if(guest.rfind(\"/vol/content/\",0)==0||(!guest.empty()&&guest[0]!='/')){\n"
    "        const std::string rel=guest[0]=='/'?guest.substr(12):\"/\"+guest;\n"
    "        std::string up=config::game_dir+\"/update/content\"+rel;\n"
    "#ifndef _WIN32\n        up=resolve_case(up);\n#endif\n"
    "        struct stat us;if(stat(up.c_str(),&us)==0&&!S_ISDIR(us.st_mode))return up;\n    }\n"
    "    return host_path(guest);\n"),
    ("#include <atomic>\n#include <cstdio>\n", "#include <algorithm>\n#include <atomic>\n#include <cstdio>\n#include <filesystem>\n#ifdef _WIN32\n#include <io.h>\n#else\n#include <unistd.h>\n#endif\n")])

# ---- heaps
patch(R + "hle/coreinit_mem.cpp", append=r'''
// ---------------------------------------------------------------- SWAP Force additions
HLE(coreinit, MEMFreeToFrmHeap) {
    // mode bit 0: everything allocated from the head, bit 1: from the tail
    std::lock_guard<std::mutex> lk(g_mem_mutex);
    auto it = g_frm.find(arg(c, 0));
    if (it == g_frm.end()) return;
    if (arg(c, 1) & 1) it->second->head = it->second->start;
    if (arg(c, 1) & 2) it->second->tail = it->second->end;
}
HLE(coreinit, MEMGetSizeForMBlockExpHeap) {
    std::lock_guard<std::mutex> lk(g_mem_mutex);
    for (auto& [k, h] : g_exp)
        if (auto b = h->blocks.find(arg(c, 0)); b != h->blocks.end()) { ret(c, b->second.second); return; }
    ret(c, 0);
}
''')

# ---- threads: semaphores, conditions, extended inits
# Cafe OS runs a thread on any core of its affinity mask. The upstream runtime bound it to one, which
# deadlocks here: the main thread spins on a lock whose holder, a lower priority physics thread, waits
# for the same core although it may use another.
patch(R + "threads.cpp",
      (r'''    bool has_target = false;
''',
       r'''    bool has_target = false;
    // the same wait under another address: a save state was loaded whose object lies elsewhere (swap_rebind)
    uint32_t moved_from = 0, moved_to = 0;
'''),
      (r'''    HostThread* t = t_self;
    while (!pred()) {
''',
       r'''    HostThread* t = t_self;
    if (t) t->moved_to = 0;
    while (!pred()) {
'''),
      (r'''            t->wait_obj = obj;
            t->wst.store(kParked);
        }
        lk.unlock();
        threads::block_begin();
        lk.lock();
''',
       r'''            t->wait_obj = t->moved_to && t->moved_from == obj ? t->moved_to : obj;
            t->wst.store(kParked);
        }
        lk.unlock();
        threads::block_begin();
        lk.lock();
'''),
      (r'''bool threads_ss_check(ss::Reader r, std::string& why) {
''',
       r'''static void swap_rebind(const std::vector<ThreadRec>& recs);  // below, with threads_ss_check
[[maybe_unused]] static bool threads_ss_check_by_address(ss::Reader r, std::string& why) {
'''),
      (r'''    uint16_t next_id = (uint16_t)r.u32();
''',
       r'''    uint16_t next_id = (uint16_t)r.u32();
    swap_rebind(recs);
'''),
      (r'''    bool service = false;
    // statistics
''',
       r'''    bool service = false;
    bool free_run = false;    // needs no emulated core (FMOD's mixer)
    // statistics
'''),
      (r'''    if (!g_sched_on || t->holds_core) return;
    static std::once_flag tick;
''',
       r'''    if (!g_sched_on || t->holds_core || t->free_run) return;
    static std::once_flag tick;
'''),
      (r'''static CoreSched g_sched[3];
''',
       r'''static CoreSched g_sched[3];
static std::atomic<uint32_t> g_mixer_sem{0};   // what FMOD's mixer thread waits for
static std::atomic<int64_t> g_mixer_woke{0};
'''),
      (r'''    core_release(ht);
    {
        std::lock_guard<std::mutex> lk(ht->m);
        ht->exited = true;
''',
       r'''    core_release(ht);
    if (ht->free_run) g_mixer_sem = 0;
    {
        std::lock_guard<std::mutex> lk(ht->m);
        ht->exited = true;
'''),
      (r'''    uint32_t rv = 0;
    core_acquire(ht);
''',
       r'''    uint32_t rv = 0;
    // FMOD's mixer (priority 1) makes all of the game's sound. The console switches to it at once; here it
    // would wait until the thread on its core enters a function or finishes reading a file. It guards its
    // data with mutexes, and the game never disables interrupts, so it runs beside its core instead.
    if (name.rfind("FMOD mixer", 0) == 0) {
        static const bool off = getenv("WWHD_NO_FREE_MIXER") != nullptr;
        ht->free_run = !off;
        ht->cpu.core = ht->core;
    }
    if (name.rfind("FMOD mixer", 0) == 0 || name.rfind("FMOD stream", 0) == 0) audio::thread_priority();
    core_acquire(ht);
'''),
      (r'''#include "platform/sleep.h"
''',
       r'''#include "platform/sleep.h"
#include <set>
#include "audio_out.h"
'''),
      ('    LOG("[thread] start \\"%s\\" core %d prio %d affinity %X", name.c_str(),',
       '    quick_start::thread_started(name);\n    LOG("[thread] start \\"%s\\" core %d prio %d affinity %X", name.c_str(),'),
      ('#include "savestate.h"\n#include "scheduler_tick.h"\n', '#include "savestate.h"\n#include "hle/quick_start.h"\n#include "scheduler_tick.h"\n'),
      (r'''    bool woken = false;        // wakeup token of OSWaitEvent / OSSleepThread (guarded by the object's mutex)
''',
       r'''    bool woken = false;        // wakeup token of OSWaitEvent / OSSleepThread (guarded by the object's mutex)
    int cond_held = 0;         // OSWaitCond: how often the thread had locked the mutex
    uintptr_t host_top = 0;    // frame of thread_main: the guest's host stack ends there
'''),
      (r'''    t_self = ht;
    t_cpu = &ht->cpu;
    std::string name = mem::read_cstr(ld32(ht->guest + osthread::kName));
''',
       r'''    t_self = ht;
    t_cpu = &ht->cpu;
    ht->host_top = (uintptr_t)__builtin_frame_address(0);
    std::string name = mem::read_cstr(ld32(ht->guest + osthread::kName));
'''),
      (r'''    // Entry parking requires host-frame symbol classification; Windows stack unwinding needs
    // a dedicated implementation. Ordinary waits remain saveable; never guess a safe frame.
    return;
    uintptr_t hi=0,lo=0;
''',
       r'''    uintptr_t hi = 0, lo = 0;
    uint32_t wfn = 0;
    {
        static const std::unordered_map<uintptr_t, uint32_t> begins = [] {
            std::unordered_map<uintptr_t, uint32_t> v;
            for (unsigned i = 0; i < g_recomp_func_count; i++) v[(uintptr_t)g_recomp_funcs[i].fn] = g_recomp_funcs[i].addr;
            v[(uintptr_t)&ppc_preempt] = v[(uintptr_t)&ppc_dispatch] = v[(uintptr_t)&guest_call] = 1;
            return v;
        }();
        void* ras[512];
        const int n = RtlCaptureStackBackTrace(1, 512, ras, nullptr);  // from ppc_preempt on
        bool complete = false;
        for (int i = 0; i < n && !complete; i++) {
            DWORD64 base = 0;
            const PRUNTIME_FUNCTION rf = RtlLookupFunctionEntry((DWORD64)ras[i], &base, nullptr);
            if (!rf) return;
            const uintptr_t begin = (uintptr_t)(base + rf->BeginAddress);
            if (begin == (uintptr_t)&thread_main) { complete = true; break; }
            const auto it = begins.find(begin);
            if (it == begins.end()) return;
            if (it->second > 1 && !wfn) wfn = it->second;
        }
        if (!complete) return;
    }
'''),
      (r'''    uint32_t fn = 0;
    for (int depth = 0; fp >= lo && fp < hi; depth++) {
''',
       r'''    uint32_t fn = 0;
#ifdef _WIN32
    fn = wfn;
#endif
    for (int depth = 0; fp >= lo && fp < hi; depth++) {
        if (t->host_top && ((uintptr_t*)fp)[0] == t->host_top) break;  // called by thread_main
'''),
      (r'''    // let other ready threads of the same (or higher) priority on this core run
    BlockingScope b;
    std::this_thread::yield();
''',
       r'''    // let other ready threads of the same (or higher) priority on this core run. Save states: a thread
    // that polls something with this call can be frozen here
    HostThread* t = t_self;
    if (t) {
        t->wait_kind = W_SLEEP;
        t->wait_obj = 0;
        t->wst.store(kParked);
    }
    threads::block_begin();
    std::this_thread::yield();
    if (t) park_gate(t);
    threads::block_end();
'''),
      (r'''            park_wait(lk, q->cv, [&] { return q->msgs.size() < q->capacity; }, W_MSG_SEND, arg(c, 0));
''',
       r'''            park_wait(lk, q->cv, [&] { return q->msgs.size() < q->capacity; }, W_MSG_SEND, arg(c, 0));
            m = arg(c, 1), flags = arg(c, 2);  // a save state may have been loaded meanwhile
            msg = {ld32(m), ld32(m + 4), ld32(m + 8), ld32(m + 12)};
'''),
      (r'''            park_wait(lk, q->cv, [&] { return !q->msgs.empty(); }, W_MSG_RECV, arg(c, 0));
''',
       r'''            park_wait(lk, q->cv, [&] { return !q->msgs.empty(); }, W_MSG_RECV, arg(c, 0));
            m = arg(c, 1);  // a save state may have been loaded meanwhile
'''),
      (r'''static void* thread_main(void* p) {
    HostThread* ht = (HostThread*)p;
''',
       r'''#ifdef _WIN32
__attribute__((noinline))
#endif
static void* thread_main(void* p) {
    HostThread* ht = (HostThread*)p;
'''),
      (r'''__attribute__((noinline)) static void try_entry_park(HostThread* t, Cpu* c) {
''',
       r'''static void* thread_main(void* p);
__attribute__((noinline)) static void try_entry_park(HostThread* t, Cpu* c) {
'''),
      (r'''#include "render_prof.h"
#include "platform/perf_hint.h"
''',
       r'''#include "render_prof.h"
#include "recomp_table.h"
#include "platform/perf_hint.h"
'''),
      ("                     t->cpu.lr, t->cpu.r[1], t->core, t->holds_core ? \" (holds core)\" : \"\");\n            out += buf;\n",
       "                     t->cpu.lr, t->cpu.r[1], t->core, t->holds_core ? \" (holds core)\" : \"\");\n            out += buf;\n"
       "            // guest call stack; a running thread changes it meanwhile, so every step is checked\n"
       "            uint32_t sp = t->cpu.r[1];\n"
       "            for (int depth = 0; depth < 14; depth++) {\n"
       "                if (sp < 0x10000000u || sp >= 0x70000000u || (sp & 3)) break;\n"
       "                const uint32_t up = ld32(sp);\n"
       "                if (up <= sp || up - sp > 0x20000u) break;\n"
       "                snprintf(buf, sizeof buf, \"%s%08X\", depth ? \" \" : \"\\n        < \", ld32(up + 4));\n"
       "                out += buf;\n"
       "                sp = up;\n"
       "            }\n"),
      ("    uint32_t core = 1;  // emulated core this thread is bound to (for OSGetCoreId)\n",
       "    uint32_t core = 1;  // emulated core this thread runs on, or ran on last (for OSGetCoreId)\n"
       "    uint32_t mask = 2;  // cores it may run on (bit 0 = core 0)\n"),
      ("static void core_acquire(HostThread* t) {\n", r"""// the core a thread should queue for: an idle one (its last one first), else the one with the least
// urgent work
static uint32_t pick_core(HostThread* t) {
    if (!(t->mask & (t->mask - 1))) return t->mask ? (uint32_t)__builtin_ctz(t->mask) : t->core;
    uint32_t best = 3;
    int best_prio = -1000;
    for (uint32_t i = 0; i < 3; i++) {
        const uint32_t core = (t->core + i) % 3;
        if (!(t->mask >> core & 1)) continue;
        CoreSched& k = g_sched[core];
        std::lock_guard<std::mutex> lk(k.m);
        HostThread* next = best_ready(k);
        if (!k.owner && !next) return core;
        int prio = k.owner ? k.owner->prio : 1000;
        if (next) prio = std::min(prio, next->prio);
        if (prio > best_prio) { best_prio = prio; best = core; }
    }
    return best < 3 ? best : t->core;
}
// is another allowed core idle? (called with one core's mutex held, so the others are only tried)
static bool other_core_idle(HostThread* t, uint32_t held) {
    for (uint32_t core = 0; core < 3; core++) {
        if (core == held || !(t->mask >> core & 1)) continue;
        CoreSched& k = g_sched[core];
        std::unique_lock<std::mutex> lk(k.m, std::try_to_lock);
        if (lk.owns_lock() && !k.owner && k.ready.empty()) return true;
    }
    return false;
}

static void core_acquire(HostThread* t) {
"""),
      ("    uint32_t core = t->core;\n    CoreSched& k = g_sched[core];\n    std::unique_lock<std::mutex> lk(k.m);\n    k.ready.push_back(t);\n",
       "retry:\n    const uint32_t core = t->core = pick_core(t);\n    const bool multi = (t->mask & (t->mask - 1)) != 0;\n"
       "    CoreSched& k = g_sched[core];\n    std::unique_lock<std::mutex> lk(k.m);\n    k.ready.push_back(t);\n"),
      ("        k.cv.wait_for(lk, std::chrono::seconds(2));\n", r"""        if (!multi) {
            // short: a priority that changes meanwhile can leave everybody asleep although the core is free
            k.cv.wait_for(lk, std::chrono::milliseconds(4));
        } else {
            k.cv.wait_for(lk, std::chrono::milliseconds(1));
            if ((k.owner || best_ready(k) != t) && other_core_idle(t, core)) {
                for (auto it = k.ready.begin(); it != k.ready.end(); ++it)
                    if (*it == t) { k.ready.erase(it); break; }
                if (queued) g_tick.ready_delta(-1);
                lk.unlock();
                k.cv.notify_all();
                goto retry;
            }
        }
"""),
      ("void set_service_core(uint32_t core) { if (t_self) t_self->core = t_self->cpu.core = core; }",
       "void set_service_core(uint32_t core) { if (t_self) { t_self->core = t_self->cpu.core = core; t_self->mask = 1u << core; } }"),
      ("    ht->cpu.core = ht->core;\n    ht->prio = prio;\n",
       "    ht->cpu.core = ht->core;\n    ht->mask = attr & 7 ? attr & 7 : 1u << ht->core;\n    ht->prio = prio;\n"),
      ("    ht->prio = -1;  // interrupt-like: preempts guest threads\n",
       "    ht->prio = -1;  // interrupt-like: preempts guest threads\n    ht->mask = 1u << ht->core;\n"),
      ("    if (HostThread* ht = host_thread(arg(c, 0))) ht->core = core_from_affinity(arg(c, 1), ht->core);  // applies at next schedule\n",
       "    if (HostThread* ht = host_thread(arg(c, 0)); ht && (arg(c, 1) & 7)) ht->mask = arg(c, 1) & 7;  // applies at next schedule\n"),
      append=r'''
// ---------------------------------------------------------------- SWAP Force additions
struct HSem {
    std::mutex m;
    std::condition_variable cv;
};
static ObjTable<HSem> g_sems;
static int sem_count(uint32_t a) { return (int)ld32(a + 0xC); }  // in the guest struct: the game copies it
static void sem_init(uint32_t addr, int count) {
    HSem* s = g_sems.get(addr);
    {
        std::lock_guard<std::mutex> lk(s->m);
        st32(addr + 0xC, (uint32_t)count);
    }
    s->cv.notify_all();
    st32(addr, 0x73506852);  // "sPhR"
}
HLE(coreinit, OSInitSemaphore) { sem_init(arg(c, 0), (int)arg(c, 1)); }
HLE(coreinit, OSInitSemaphoreEx) { sem_init(arg(c, 0), (int)arg(c, 1)); }
HLE(coreinit, OSWaitSemaphore) {  // -> the count before
    HSem* s = g_sems.get(arg(c, 0));
    std::unique_lock<std::mutex> lk(s->m);
    // the address from the register: a loaded save state may have another one
    park_wait(lk, s->cv, [&] { return sem_count(arg(c, 0)) > 0; }, W_EVENT, arg(c, 0));
    const uint32_t a = arg(c, 0);
    const int n = sem_count(a);
    st32(a + 0xC, (uint32_t)(n - 1));
    ret(c, (uint32_t)n);
    if (t_self && t_self->free_run) {
        g_mixer_woke = std::chrono::steady_clock::now().time_since_epoch().count();
        g_mixer_sem = a;
    }
}
// called by the AX frame thread: wakes FMOD's mixer if the game has not done it for 20 ms
void swap_mixer_tick() {
    const uint32_t a = g_mixer_sem;
    const auto now = std::chrono::steady_clock::now();
    if (!a || now.time_since_epoch().count() - g_mixer_woke.load() < std::chrono::steady_clock::duration(std::chrono::milliseconds(20)).count()) return;
    HSem* s = g_sems.get(a);
    {
        std::lock_guard<std::mutex> lk(s->m);
        if (sem_count(a) != 0) return;
        st32(a + 0xC, 1);
    }
    s->cv.notify_all();
}
HLE(coreinit, OSTryWaitSemaphore) {
    HSem* s = g_sems.get(arg(c, 0));
    std::lock_guard<std::mutex> lk(s->m);
    const uint32_t a = arg(c, 0);
    const int n = sem_count(a);
    if (n > 0) st32(a + 0xC, (uint32_t)(n - 1));
    ret(c, (uint32_t)n);
}
HLE(coreinit, OSSignalSemaphore) {
    HSem* s = g_sems.get(arg(c, 0));
    {
        std::lock_guard<std::mutex> lk(s->m);
        const uint32_t a = arg(c, 0);
        const int n = sem_count(a);
        st32(a + 0xC, (uint32_t)(n + 1));
        ret(c, (uint32_t)n);
    }
    s->cv.notify_all();
}
HLE(coreinit, OSGetSemaphoreCount) {
    HSem* s = g_sems.get(arg(c, 0));
    std::lock_guard<std::mutex> lk(s->m);
    ret(c, (uint32_t)sem_count(arg(c, 0)));
}

// OSCond: every signal wakes all waiters, as on Cafe OS
struct HCond {
    std::mutex m;
    std::condition_variable cv;
    std::vector<HostThread*> waiters;
};
static ObjTable<HCond> g_conds;
HLE(coreinit, OSInitCond) { g_conds.get(arg(c, 0)); st32(arg(c, 0), 0x634E6456); }  // "cNdV"
HLE(coreinit, OSWaitCond) {
    HostThread* t = t_self;
    if (!t) return;
    HCond* q = g_conds.get(arg(c, 0));
    HMutex* mx = g_mutexes.get(arg(c, 1));
    std::unique_lock<std::mutex> lk(q->m);
    t->woken = false;
    q->waiters.push_back(t);  // before the mutex is released: no wakeup is lost
    {
        std::lock_guard<std::mutex> l(mx->m);
        t->cond_held = mx->count;
        mx->owner = nullptr;
        mx->count = 0;
    }
    mx->cv.notify_one();
    park_wait(lk, q->cv, [&] { return t->woken; }, W_SLEEPQ, arg(c, 0));
    lk.unlock();
    // everything from the registers again: a save state may have been loaded during either wait
    mutex_lock(arg(c, 1));
    mx = g_mutexes.get(arg(c, 1));
    std::lock_guard<std::mutex> l(mx->m);
    mx->count = std::max(t->cond_held, 1);
}
HLE(coreinit, OSSignalCond) {
    HCond* q = g_conds.get(arg(c, 0));
    {
        std::lock_guard<std::mutex> lk(q->m);
        for (HostThread* t : q->waiters) t->woken = true;
        q->waiters.clear();
    }
    q->cv.notify_all();
}

// ---- save states (hle/swap_state.cpp), all threads parked
// a service thread that waits inside a callback looks parked, but its host stack is not idle
// drained: the drawing thread has to be done with all pictures (it waits for the next one)
// the game saves or loads a figure's moment right now (asked without stopping it)
bool swap_threads_saving() {
    std::lock_guard<std::mutex> lk(g_threads_mutex);
    for (auto& [g, t] : g_threads) {
        if (t->service || !t->started || t->exited) continue;
        const std::string n = threads::thread_name(t);
        if (n.rfind("SL_", 0) == 0 || n.rfind("MagicMoment", 0) == 0) return true;
    }
    return false;
}
bool swap_threads_idle(std::string& why, bool drained) {
    std::lock_guard<std::mutex> lk(g_threads_mutex);
    for (auto& [g, t] : g_threads)
        if (t->service && t->wait_kind != W_SERVICE) { why = "service thread " + threads::thread_name(t) + " waits in a callback"; return false; }
    // Only a moment that comes again is any good: a state with one of the short-lived threads of the game's own
    // saving, or with the drawing thread half way through a picture, would never fit the running game again.
    for (auto& [g, t] : g_threads) {
        if (t->service || !t->started || t->exited) continue;
        const std::string n = threads::thread_name(t);
        if (n.rfind("SL_", 0) == 0 || n.rfind("MagicMoment", 0) == 0) { why = "thread " + n + " is at work"; return false; }
        // with the main thread held at the end of its picture it ends up at the event in the object its OSThread is in
        if (n.rfind("igRenderContext_threadDraw", 0) == 0 && (t->wait_kind != W_EVENT || (drained && t->wait_obj != g - 0x5C))) {
            char at[48];
            snprintf(at, sizeof at, " is drawing (%u:%08X lr %08X)", (unsigned)t->wait_kind, t->wait_obj, t->cpu.lr);
            why = "thread " + n.substr(0, 27) + at;
            return false;
        }
        if (n.rfind("PortalThread", 0) == 0 && t->cpu.lr != 0x02497654) { why = "thread " + n + " talks to the portal"; return false; }
    }
    return true;
}
void swap_threads_save(ss::Writer& w) {
    const auto conds = sorted<HCond>(g_conds);
    std::lock_guard<std::mutex> lk(g_threads_mutex);
    w.u32((uint32_t)g_threads.size());
    for (auto& [g, t] : g_threads) { w.u32(g); w.u32((uint32_t)t->cond_held); }
    w.u32((uint32_t)conds.size());
    bool ok = true;
    for (auto& [a, q] : conds) {
        std::lock_guard<std::mutex> l(q->m);
        w.u32(a);
        w.u32((uint32_t)q->waiters.size());
        for (HostThread* t : q->waiters) w.u32(owner_guest(t, ok));
    }
}
void swap_threads_load(ss::Reader& r) {
    for (auto& [a, q] : sorted<HCond>(g_conds)) {
        std::lock_guard<std::mutex> l(q->m);
        q->waiters.clear();
    }
    {
        std::lock_guard<std::mutex> lk(g_threads_mutex);
        for (uint32_t n = r.u32(); n && r.ok; n--) {
            const uint32_t g = r.u32(), held = r.u32();
            if (HostThread* t = owner_host(g)) t->cond_held = (int)held;
        }
        for (auto& [g, t] : g_threads)  // the affinity is in the guest's OSThread, which is restored
            if (const uint32_t m = ld32(g + osthread::kAffinity) & 7; m && !t->service) t->mask = m;
    }
    for (uint32_t n = r.u32(); n && r.ok; n--) {
        HCond* q = g_conds.get(r.u32());
        std::lock_guard<std::mutex> l(q->m);
        for (uint32_t k = r.u32(); k && r.ok; k--) {
            const uint32_t g = r.u32();
            std::lock_guard<std::mutex> lk(g_threads_mutex);
            if (HostThread* t = owner_host(g)) q->waiters.push_back(t);
        }
    }
    // semaphores count in guest memory: only their waiters have to look again
    for (auto& [a, x] : sorted<HSem>(g_sems)) { { std::lock_guard<std::mutex> l(x->m); } x->cv.notify_all(); }
    for (auto& [a, x] : sorted<HCond>(g_conds)) { { std::lock_guard<std::mutex> l(x->m); } x->cv.notify_all(); }
}

HLE(coreinit, OSInitMutexEx) { imp_coreinit_OSInitMutex(c); }
HLE(coreinit, OSInitEventEx) { imp_coreinit_OSInitEvent(c); }
HLE(coreinit, OSSignalEventAll) {
    HEvent* ev = g_events.get(arg(c, 0));
    {
        std::lock_guard<std::mutex> lk(ev->m);
        if (!ev->auto_reset || ev->waiters.empty()) ev->signaled = true;
        for (HostThread* w : ev->waiters) w->woken = true;
        ev->waiters.clear();
    }
    ev->cv.notify_all();
}
HLE(coreinit, OSDetachThread) {}
HLE(coreinit, OSIsThreadTerminated) {
    HostThread* ht = host_thread(arg(c, 0));
    if (!ht) { ret(c, 1); return; }
    std::lock_guard<std::mutex> lk(ht->m);
    ret(c, ht->exited);
}
HLE(coreinit, OSSetThreadPriority) {
    const uint32_t t = arg(c, 0), prio = arg(c, 1);
    HostThread* ht = host_thread(t);
    if (!ht || prio > 31) { ret(c, 0); return; }
    st32(t + osthread::kEffPrio, prio);
    st32(t + osthread::kBasePrio, prio);
    CoreSched& k = g_sched[ht->core];
    { std::lock_guard<std::mutex> lk(k.m); ht->prio = (int)prio; }
    g_core_preempt[ht->core] = 1;  // the running thread looks at the queue again
    k.cv.notify_all();             // and so do the waiting ones: another may be the next now
    ret(c, 1);
}

// A loop that waits for another thread (PPC_SPIN) enters no function, where a thread normally gives its core away:
// the one it waits for may need this very core. Not a place where a save state can park the thread.
extern "C" void ppc_spin_preempt(Cpu* c) {
    HostThread* t = (HostThread*)c->thread;
    if (!t || !t->holds_core || t->irq_off) return;
    {
        CoreSched& k = g_sched[t->held_core];
        std::lock_guard<std::mutex> lk(k.m);
        if (!g_entry_parks.load(std::memory_order_relaxed)) g_core_preempt[t->held_core] = 0;
        if (!should_yield(k, t)) return;
    }
    core_release(t);
    core_acquire(t);
}

// Is the portal's thread between two of its rounds? Looked at without stopping the game: most moments are not, and
// every attempt to load stops the sound as well.
bool swap_portal_rests() {
    std::lock_guard<std::mutex> lk(g_threads_mutex);
    for (auto& [g, t] : g_threads)
        if (!t->service && t->started && !t->exited && t->wait_kind == W_SLEEP && t->cpu.lr == 0x02497654) return t->wst.load() == kParked;
    return true;  // there is none, or it does something else: the check finds out
}

// ---- save states: which running thread takes the place of which saved one
// After a restart, or on another way to the same level, the game's threads and what they wait for lie at other heap
// addresses. The whole guest memory is replaced by a load, so the addresses do not matter; what cannot be replaced is
// the host's call stack. A thread fits if it waits in the same function, reached over the same calls. It then gets the
// saved thread's address, and the object it sleeps on moves to the saved address as well.
static std::vector<std::pair<uint32_t, HostThread*>> g_rebind;  // saved OSThread -> running thread, for the living
static std::map<uint32_t, uint32_t> g_rebind_obj[2];            // waited on: address here -> address in the save

// 0: another place, 1: the same calls, 2: at the same addresses too
static int same_calls(const HostThread* t, const ThreadRec& s) {
    if (t->entry != s.entry || t->wst.load() != s.wst || t->cpu.lr != s.cpu.lr) return 0;
    if (s.wst == kParked && t->wait_kind != s.wait_kind) return 0;
    uint32_t a = t->cpu.r[1], b = s.cpu.r[1];
    const bool same = a == b;
    // where the thread's first function began (init_cpu): above it lies whatever was in the memory before
    const uint32_t ta = (ld32(t->guest + osthread::kStackBase) - 0x20) & ~0xFu, tb = (ss::snap_ld32(s.guest + osthread::kStackBase) - 0x20) & ~0xFu;
    for (int i = 0; i < 512; i++) {
        const uint32_t na = ld32(a), nb = ss::snap_ld32(b);
        const bool ea = a >= ta || na <= a || na > ta, eb = b >= tb || nb <= b || nb > tb;
        if (ea || eb) return ea != eb ? 0 : same ? 2 : 1;
        if (na != ta && ld32(na + 4) != ss::snap_ld32(nb + 4)) return 0;
        a = na;
        b = nb;
    }
    return 0;
}

bool threads_ss_check(ss::Reader r, std::string& why) {
    std::vector<ThreadRec> recs(r.u32());
    for (auto& t : recs) r.bytes(&t, sizeof t);
    if (!r.ok) { why = "corrupt thread section"; return false; }
    std::lock_guard<std::mutex> lk(g_threads_mutex);
    g_rebind.clear();
    for (auto& m : g_rebind_obj) m.clear();
    std::vector<const ThreadRec*> open;
    std::set<HostThread*> used;
    for (auto& s : recs) {  // first those at the same address
        if (!s.started || s.exited) continue;  // ended threads need no counterpart
        auto it = g_threads.find(s.guest);
        HostThread* t = it == g_threads.end() ? nullptr : it->second;
        if (t && t->started && !t->exited && !t->service && same_calls(t, s)) {
            g_rebind.push_back({s.guest, t});
            used.insert(t);
        } else open.push_back(&s);
    }
    std::vector<std::pair<uint32_t, HostThread*>> rest;
    for (auto& [g, t] : g_threads)
        if (!t->service && t->started && !t->exited && !used.count(t)) rest.push_back({g, t});
    std::sort(rest.begin(), rest.end());
    char buf[240];
    for (const ThreadRec* s : open) {
        auto it = std::find_if(rest.begin(), rest.end(), [&](auto& p) {
            // sleeping at a function entry (try_entry_park) and joining hold on to addresses
            return s->wait_kind != W_ENTRY && s->wait_kind != W_JOIN && s->wst == kParked && same_calls(p.second, *s);
        });
        if (it == rest.end()) {
            auto own = g_threads.find(s->guest);
            HostThread* t = own == g_threads.end() || !own->second->started || own->second->exited ? nullptr : own->second;
            if (t) snprintf(buf, sizeof buf, "thread %s waits on %u:%08X lr %08X in the save, %u:%08X lr %08X now", threads::thread_name(t).c_str(),
                            s->wait_kind, s->wait_obj, s->cpu.lr, t->wait_kind, t->wait_obj, t->cpu.lr);
            else snprintf(buf, sizeof buf, "thread %08X (entry %08X, wait %u, lr %08X in the save) does not exist yet", s->guest, s->entry, s->wait_kind, s->cpu.lr);
            why = buf;
            if (!t)
                for (auto& [g, o] : rest)
                    if (o->entry == s->entry) {
                        snprintf(buf, sizeof buf, "; here %08X: wait %u, lr %08X", g, o->wait_kind, o->cpu.lr);
                        why += buf;
                    }
            return false;
        }
        g_rebind.push_back({s->guest, it->second});
        rest.erase(it);
    }
    if (!rest.empty()) {
        why = "thread " + threads::thread_name(rest[0].second) + " was created after the save and is running";
        return false;
    }
    // every object here becomes exactly one object of the save
    std::unordered_map<uint32_t, const ThreadRec*> by;
    for (auto& s : recs) by[s.guest] = &s;
    std::map<uint32_t, uint32_t> back[2];
    for (auto& [g, t] : g_rebind) {
        const ThreadRec& s = *by[g];
        if (s.wst != kParked || s.wait_kind == W_SLEEP || s.wait_kind == W_SERVICE) continue;
        const int k = s.wait_kind == W_ENTRY || s.wait_kind == W_JOIN ? -1 : 0;
        if (k < 0) {
            if (s.wait_obj == t->wait_obj) continue;
            why = "thread " + threads::thread_name(t) + " waits for something else";
            return false;
        }
        const auto a = g_rebind_obj[0].emplace(t->wait_obj, s.wait_obj), b = back[0].emplace(s.wait_obj, t->wait_obj);
        if (a.first->second != s.wait_obj || b.first->second != t->wait_obj) {
            why = "thread " + threads::thread_name(t) + " shares what it waits on with others";
            return false;
        }
    }
    return true;
}

// the sleepers of a moved object keep holding it, so the object itself changes its place in the table
template <class T> static void move_objects(ObjTable<T>& table, const std::map<uint32_t, uint32_t>& to) {
    std::lock_guard<std::mutex> lk(table.m);
    std::map<uint32_t, T*> old;
    std::set<uint32_t> targets;
    for (auto& [h, s] : to) {
        targets.insert(s);
        for (uint32_t a : {h, s}) { auto it = table.map.find(a); old[a] = it == table.map.end() ? nullptr : it->second; }
    }
    std::vector<T*> homeless;
    for (auto& [h, s] : to) if (!to.count(s)) homeless.push_back(old[s]);
    for (auto& [h, s] : to) table.map[s] = old[h];
    for (auto& [h, s] : to)
        if (!targets.count(h)) { table.map[h] = homeless.back(); homeless.pop_back(); }
    for (auto& [a, p] : old) if (!table.map[a]) table.map.erase(a);
}

static void swap_rebind(const std::vector<ThreadRec>& recs) {  // threads_ss_check has said yes, nothing ran since
    std::lock_guard<std::mutex> lk(g_threads_mutex);
    std::unordered_map<uint32_t, const ThreadRec*> by;
    for (auto& s : recs) by[s.guest] = &s;
    std::unordered_map<uint32_t, HostThread*> now;
    for (auto& [g, t] : g_threads) if (t->service) now[g] = t;
    int moved = 0;
    for (auto& [g, t] : g_rebind) {
        const ThreadRec& s = *by[g];
        moved += t->guest != g || (s.wst == kParked && t->wait_obj != s.wait_obj);
        now[g] = t;
        t->guest = g;
        t->argc = s.argc;
        t->argv = s.argv;
        if (s.wst == kParked && t->wait_obj != s.wait_obj) {
            if (!t->moved_to) t->moved_from = t->wait_obj;
            t->moved_to = t->wait_obj = s.wait_obj;
        }
        if (t->free_run && s.wait_kind == W_EVENT) g_mixer_sem = s.wait_obj;
    }
    for (auto& s : recs) {
        if (s.started && !s.exited) continue;
        auto it = g_threads.find(s.guest);  // one that lives has moved away or is matched already
        HostThread* t = it != g_threads.end() && it->second->started == (bool)s.started && it->second->exited == (bool)s.exited ? it->second : new HostThread();
        t->guest = s.guest;
        t->started = s.started;
        t->exited = s.exited;
        now[s.guest] = t;
    }
    g_threads.swap(now);  // ended threads that the state does not know are forgotten
    move_objects(g_mutexes, g_rebind_obj[0]);
    move_objects(g_events, g_rebind_obj[0]);
    move_objects(g_queues, g_rebind_obj[0]);
    move_objects(g_sleepq, g_rebind_obj[0]);
    move_objects(g_sems, g_rebind_obj[0]);
    move_objects(g_conds, g_rebind_obj[0]);
    LOG("[state] %d of %d threads moved to other addresses", moved, (int)g_rebind.size());
}
''')

# ---- audio (audio_edit.py)
patch(R + "audio_out.cpp",
      (r'''constexpr int kTarget = kRate * 40 / 1000;
''',
       r'''// SWAP Force: the level to keep. At least 40 ms, more where the device fetches large pieces (Android:
// 21 ms at once), and 10 ms more after every short gap, up to 60 ms on top.
std::atomic<int> g_target{kRate * 40 / 1000};
int g_base_target = kRate * 40 / 1000;
std::atomic<uint32_t> g_gaps{0};
// consumer side: a gap neither starts nor ends with a jump
constexpr int kFade = kRate / 200;  // 5 ms
float g_tail[2] = {};               // the last sound, falling to silence
int g_fade = 0;                     // frames of the fade in that are left
bool g_waiting = true;              // silent until the queue is filled again
std::chrono::steady_clock::time_point g_last_gap;
'''),
      (r'''#include <atomic>
#include <cstdio>
''',
       r'''#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
'''),
      (r'''    if (g_flush.exchange(false)) r = w;
    uint32_t avail = w - r, n = std::min<uint32_t>(avail, frames);
    for (uint32_t i = 0; i < n; i++) {
        uint32_t idx = (r + i) & (kCapacity - 1);
        out[i * 2] = g_ring[idx * 2];
        out[i * 2 + 1] = g_ring[idx * 2 + 1];
    }
    if (n < frames) {  // underrun: silence
        memset(out + n * 2, 0, (frames - n) * 4);
        g_underrun += frames - n;
    }
''',
       r'''    const int target = g_target.load(std::memory_order_relaxed);
    if (g_flush.exchange(false)) { r = w; g_waiting = true; }
    if ((int)(w - r) > target + kRate / 5) {  // the device was stopped (app in the background): no old sound
        r = w - (uint32_t)target;
        g_fade = kFade;
    }
    uint32_t avail = w - r, n = std::min<uint32_t>(avail, frames);
    if (g_waiting) {
        if ((int)avail >= target * 3 / 4) {
            g_waiting = false;
            g_fade = kFade;
            // a longer queue helps against short gaps only, not when the game stood still (save states)
            if (std::chrono::steady_clock::now() - g_last_gap < std::chrono::milliseconds(150))
                g_target = std::min(target + kRate / 100, g_base_target + kRate * 60 / 1000);
        }
        else n = 0;
    }
    for (uint32_t i = 0; i < frames; i++) {
        const uint32_t idx = (r + i) & (kCapacity - 1);
        const float in = i >= n ? 0.0f : g_fade > 0 ? 1.0f - (float)g_fade / kFade : 1.0f;
        if (i < n && g_fade > 0) g_fade--;
        for (int ch = 0; ch < 2; ch++) {
            if (i < n && in == 1.0f) {
                g_tail[ch] = out[i * 2 + ch] = g_ring[idx * 2 + ch];
            } else {
                g_tail[ch] *= 0.985f;
                const float v = g_tail[ch] + (i < n ? g_ring[idx * 2 + ch] * in : 0.0f);
                out[i * 2 + ch] = (int16_t)std::clamp(v, -32768.0f, 32767.0f);
            }
        }
    }
    if (n < frames) {
        g_underrun += frames - n;
        const auto now = std::chrono::steady_clock::now();
        if (!g_waiting) {  // a new gap
            g_waiting = true;
            g_gaps++;
            g_last_gap = now;
        }
    } else if (target > g_base_target && std::chrono::steady_clock::now() - g_last_gap > std::chrono::seconds(60)) {
        g_target = target - kRate / 100;
        g_last_gap = std::chrono::steady_clock::now();
    }
'''),
      (r'''    if(const char* v=getenv("WWHD_AUDIO_VOLUME"))SDL_SetAudioStreamGain(g_unit,(float)atof(v));
''',
       r'''    if(const char* v=getenv("WWHD_AUDIO_VOLUME"))SDL_SetAudioStreamGain(g_unit,(float)atof(v));
    SDL_AudioSpec dev{};int piece=0;
    if(SDL_GetAudioDeviceFormat(SDL_GetAudioStreamDevice(g_unit),&dev,&piece)&&dev.freq>0) {
      piece=(int)((int64_t)piece*kRate/dev.freq);
      g_base_target=std::clamp(piece+kRate*36/1000,kRate*40/1000,kRate*90/1000);g_target=g_base_target;
      LOG("[audio] device: %d Hz, %d channels, pieces of %.1f ms; queue %.1f ms",dev.freq,dev.channels,piece*1000.0/kRate,g_base_target*1000.0/kRate);
    }
'''),
      (r'''    if (!g_unit) return kTarget;
''',
       r'''    if (!g_unit) return g_target;
'''),
      (r'''int target_frames() { return kTarget; }
''',
       r'''int target_frames() { return g_target; }

uint32_t gaps() { return g_gaps; }

// for the threads that make the sound: Android's audio priority (apps may set it), above the game's threads
void thread_priority() {
    if (getenv("WWHD_NO_QOS")) return;
#if defined(_WIN32)
    SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_HIGHEST);
#elif defined(__linux__)
    if (setpriority(PRIO_PROCESS, (id_t)syscall(SYS_gettid), -16)) LOG("[audio] thread priority not raised");
#endif
}
'''),
      (r'''#include "runtime.h"
''',
       r'''#include "platform/host.h"
#include "runtime.h"
'''),
      )
patch(R + "audio_out.h",
      (r'''int target_frames();''',
       r'''int target_frames();
uint32_t gaps();         // how often the queue ran empty
void thread_priority();  // raises the calling thread to audio priority'''),
      )
patch(R + "hle/ax.cpp",
      (r'''void process_voices() {
    log_stats();
''',
       r'''// SWAP Force: no jumps. The game sets new volumes without a delta: they are reached over one frame.
// A voice that is stopped in the middle of its sound leaves its last value, which falls to zero (AX
// calls it depop). None of this is in save states: a loaded one starts with fresh voices.
struct Smooth {
    bool heard = false;  // the gains below belong to the running sound
    float last = 0;      // last sample, before the device mix
    float ve = 0;
    float gain[kTvChannels + kDrcChannels][kBuses] = {};
};
Smooth g_smooth[kMaxVoices];
float g_depop[kTvChannels + kDrcChannels][kBuses] = {};

void cut_voice(const Voice& v) {  // g_ax_mutex held
    Smooth& m = g_smooth[&v - g_voices];
    if (m.heard && m.last != 0)
        for (int c = 0; c < kTvChannels + kDrcChannels; c++)
            for (int b = 0; b < kBuses; b++) g_depop[c][b] += m.last * m.gain[c][b];
    m = Smooth{};
}

void mix_smooth(const float* in, float* out, ChMix& m, float& gain, bool heard) {
    const float to = m.vol / 32768.0f;
    if (m.delta) {
        mix_into(in, out, m);
        gain = m.vol / 32768.0f;
        return;
    }
    const float from = heard ? gain : to, d = (to - from) / kSamples;
    gain = to;
    if (d == 0) {
        if (to != 0)
            for (int i = 0; i < kSamples; i++) out[i] += in[i] * to;
    } else {
        for (int i = 0; i < kSamples; i++) out[i] += in[i] * (from + d * (i + 1));
    }
}

void mix_depop() {
    for (int c = 0; c < kTvChannels + kDrcChannels; c++)
        for (int b = 0; b < kBuses; b++) {
            float v = g_depop[c][b];
            if (v == 0) continue;
            float* out = c < kTvChannels ? g_tv_bus[b][c] : g_drc_bus[b][c - kTvChannels];
            for (int i = 0; i < kSamples; i++) {
                v *= 0.97f;
                out[i] += v;
            }
            g_depop[c][b] = std::fabs(v) < 64.0f ? 0.0f : v;
        }
}

void process_voices() {
    log_stats();
'''),
      (r'''        decode(v, buf);
        apply_envelope(v, buf);
''',
       r'''        decode(v, buf);
        Smooth& m = g_smooth[&v - g_voices];
        if (m.heard && !v.ve_delta && m.ve != v.ve_vol / 32768.0f) {
            const float to = v.ve_vol / 32768.0f, d = (to - m.ve) / kSamples;
            for (int i = 0; i < kSamples; i++) buf[i] *= m.ve + d * (i + 1);
        } else {
            apply_envelope(v, buf);
        }
        m.ve = v.ve_vol / 32768.0f;
'''),
      (r'''                if (v.tv[c][b].vol || v.tv[c][b].delta) mix_into(buf, g_tv_bus[b][c], v.tv[c][b]);
''',
       r'''                mix_smooth(buf, g_tv_bus[b][c], v.tv[c][b], m.gain[c][b], m.heard);
'''),
      (r'''                if (drc[c][b].vol || drc[c][b].delta) mix_into(buf, g_drc_bus[b][c], drc[c][b]);
        if (!v.state) st32(v.vpb + kVpbState, 0);
''',
       r'''                mix_smooth(buf, g_drc_bus[b][c], drc[c][b], m.gain[kTvChannels + c][b], m.heard);
        m.heard = true;
        m.last = buf[kSamples - 1];
        if (!v.state) { st32(v.vpb + kVpbState, 0); cut_voice(v); }
'''),
      (r'''// ------------------------------------------------------------------ aux, final mix, output (guest buffers)
''',
       r'''// ------------------------------------------------------------------ aux, final mix, output (guest buffers)
// SWAP Force: 32 -> 48 kHz after the final mix, where all of the game's sound passes. AX uses a FIR
// filter; straight lines between the samples lose 4 dB at 12 kHz and add mirror tones above 16 kHz.
struct Upsampler {
    static constexpr int kTaps = 24;
    float hist[kTaps] = {};
    static const float (*table())[kTaps] {
        static float h[3][kTaps];
        static const bool once = [] {
            for (int p = 0; p < 3; p++) {
                double sum = 0;
                for (int k = 0; k < kTaps; k++) {
                    const double t = k - (kTaps / 2 - 1) - p / 3.0, x = 3.14159265358979 * t, c = 0.94;
                    const double w = std::cos(x / (kTaps + 1)), sinc = t == 0 ? c : std::sin(c * x) / x;
                    sum += h[p][k] = (float)(sinc * w * w);
                }
                for (float& v : h[p]) v = (float)(v / sum);
            }
            return true;
        }();
        (void)once;
        return h;
    }
    void run(const int32_t* in, int32_t* out) {
        const auto* h = table();
        float x[kTaps + kSamples];
        memcpy(x, hist, sizeof hist);
        for (int i = 0; i < kSamples; i++) x[kTaps + i] = (float)in[i];
        for (int n = 0; n < kSamples48; n++) {
            const float *f = h[n * 2 % 3], *s = x + n * 2 / 3;
            float v = 0;
            for (int k = 0; k < kTaps; k++) v += f[k] * s[k];
            out[n] = (int32_t)std::lrintf(v);
        }
        memcpy(hist, x + kSamples, sizeof hist);
    }
};
Upsampler g_post_up[2][2];  // [device][L/R]

'''),
      (r'''void final_mix_lr(uint32_t data, int n, float* hist, int32_t lr[2][kSamples48]) {
''',
       r'''void final_mix_lr(uint32_t data, int n, Upsampler* up, int32_t lr[2][kSamples48]) {
'''),
      (r'''            upsample(in, lr[ch], hist[ch], 0);
''',
       r'''            up[ch].run(in, lr[ch]);
'''),
      (r'''    final_mix_lr(G.tv48, n_tv, g_post_hist[0], tv_lr);
    final_mix_lr(G.drc48, n_drc, g_post_hist[1], drc_lr);
''',
       r'''    final_mix_lr(G.tv48, n_tv, g_post_up[0], tv_lr);
    if (g_output.play_drc) final_mix_lr(G.drc48, n_drc, g_post_up[1], drc_lr);
'''),
      (r'''    memset(g_post_hist, 0, sizeof g_post_hist);
''',
       r'''    for (auto& d : g_post_up) d[0] = d[1] = Upsampler{};
    for (auto& m : g_smooth) m = Smooth{};
    memset(g_depop, 0, sizeof g_depop);
'''),
      (r'''float g_post_hist[2][2] = {};  // upsampling after the final mix: [device][L/R]
''',
       r''''''),
      (r'''void frame_thread() {
    Cpu* c = threads::make_service_cpu("AX frame", 0x20000);
''',
       r'''// debug: WWHD_AX_STATS=1 logs the timing of the frames, only seconds with a problem at WWHD_AX_STATS=2
void frame_stats(std::chrono::steady_clock::time_point now, double work_ms) {
    static const int on = getenv("WWHD_AX_STATS") ? atoi(getenv("WWHD_AX_STATS")) : 0;
    if (!on) return;
    static auto last = now, second = now;
    static double gap = 0, work = 0;
    static int frames = 0, low = 1 << 30;
    static uint32_t gaps = 0;
    gap = std::max(gap, std::chrono::duration<double, std::milli>(now - last).count());
    work = std::max(work, work_ms);
    low = std::min(low, audio::buffered_frames());
    last = now;
    frames++;
    if (now - second < std::chrono::seconds(1)) return;
    const uint32_t g = audio::gaps();
    if (on != 2 || g != gaps || gap > 15)
        LOG("[ax] %d frames, longest pause %.1f ms, longest frame %.1f ms, queue at least %.1f of %.1f ms, gaps %u", frames, gap, work,
            low / 48.0, audio::target_frames() / 48.0, g - gaps);
    gaps = g;
    second = now;
    gap = work = 0;
    frames = 0;
    low = 1 << 30;
}

}  // namespace
void swap_mixer_tick();  // threads.cpp
namespace {
void frame_thread() {
    Cpu* c = threads::make_service_cpu("AX frame", 0x20000);
    audio::thread_priority();
'''),
      (r'''        double stretch = 1.0 + std::clamp(level * 0.05, -0.05, 0.05);
        next += std::chrono::microseconds((int64_t)(3000 * stretch));
        threads::service_begin();  // a save state waits until the frame is done (voices, callbacks)
''',
       r'''        double stretch = 1.0 + std::clamp(level * 0.05, -0.05, 0.05);
        if (level < -0.4) stretch = 2.0 / 3;  // after a stall: refill in 0.1 s, not over seconds of crackling
        next += std::chrono::microseconds((int64_t)(3000 * stretch));
        threads::service_begin();  // a save state waits until the frame is done (voices, callbacks)
        const auto begun = std::chrono::steady_clock::now();
'''),
      (r'''            process_voices();
        }
        bool took = threads::ensure_core();  // callbacks run guest code
''',
       r'''            process_voices();
            mix_depop();
        }
        swap_mixer_tick();
        // On the console this frame is an interrupt. Here a guest thread only gives its core away at a
        // function entry, which took up to 13 ms. FMOD's final mix callbacks only copy from its ring
        // buffer, so they do not wait for a core; other callbacks (this game has none) would.
        bool needs_core = false;
        for (uint32_t cb : g_app_frame_cb) needs_core |= cb != 0;
        for (int b = 0; b < kAuxBuses; b++) needs_core |= g_aux_cb[b] || g_drc.aux_cb[b];
        bool took = needs_core && threads::ensure_core();
'''),
      (r'''        threads::service_end();
        std::this_thread::sleep_until(next);
        auto now = std::chrono::steady_clock::now();
        if (now - next > std::chrono::milliseconds(30)) next = now;  // don't try to catch up after a stall
''',
       r'''        threads::service_end();
        frame_stats(begun, std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - begun).count());
        std::this_thread::sleep_until(next);
        auto now = std::chrono::steady_clock::now();
        if (now - next > std::chrono::milliseconds(9)) next = now;  // the level above decides how to catch up
'''),
      (r'''        uint32_t vpb = v.vpb;
        v = Voice{};
''',
       r'''        uint32_t vpb = v.vpb;
        g_smooth[&v - g_voices] = Smooth{};
        v = Voice{};
'''),
      (r'''    if (Voice* v = voice(arg(c, 0))) {
        v->acquired = false;
''',
       r'''    if (Voice* v = voice(arg(c, 0))) {
        cut_voice(*v);
        v->acquired = false;
'''),
      (r'''        v->state = arg(c, 1) & 0xFFFF;
''',
       r'''        if (v->state == 1 && (arg(c, 1) & 0xFFFF) != 1) cut_voice(*v);
        v->state = arg(c, 1) & 0xFFFF;
'''),
      (r'''    if (!v) return;
    v->format = ld16(o);
''',
       r'''    if (!v) return;
    cut_voice(*v);
    v->format = ld16(o);
'''),
      ("    uint32_t mgr = ld32(GD(0x1018EC64));\n", "    return false;  // Zelda's sound player\n    uint32_t mgr = ld32(GD(0x1018EC64));\n"),
      append=r'''
// ---------------------------------------------------------------- SWAP Force additions
HLE(snd_core, AXIsInit) { ret(c, g_running ? 1 : 0); }
HLE(snd_core, AXSetMaxVoices) { ret(c, 0); }
HLE(snd_core, AXRegisterExceedCallback) { ret(c, 0); }
HLE(snd_core, AXVoiceBegin) { ret(c, 0); }
HLE(snd_core, AXVoiceEnd) { ret(c, 0); }
HLE(snd_core, AXAcquireVoice) {  // (priority, callback, userParam): the callback without the reason argument
    const uint32_t cb = arg(c, 1);
    imp_snd_core_AXAcquireVoiceEx(c);
    if (const uint32_t vpb = arg(c, 0)) {
        st32(vpb + kVpbCallback, cb);
        st32(vpb + kVpbCallbackEx, 0);
    }
}
HLE(snd_core, AXIsVoiceRunning) {
    std::lock_guard<std::mutex> lk(g_ax_mutex);
    Voice* v = voice(arg(c, 0));
    ret(c, v && v->state == 1);
}
HLE(snd_core, AXSetVoiceCurrentOffset) {
    std::lock_guard<std::mutex> lk(g_ax_mutex);
    if (Voice* v = voice(arg(c, 0))) { v->cur_abs = base_units(v->format, v->samples) + arg(c, 1); write_offsets(*v); }
}
HLE(snd_core, AXSetVoiceEndOffset) {
    std::lock_guard<std::mutex> lk(g_ax_mutex);
    if (Voice* v = voice(arg(c, 0))) { v->end_abs = base_units(v->format, v->samples) + arg(c, 1); write_offsets(*v); }
}
''')

# ---- GX2
PM4_FN = r"""
// Real Latte command packets (PM4, big-endian): the game carries a few of them in its own data.
// Translates the packet at w (at most `left` words) and returns its length, 0 if it is none.
static uint32 pm4_packet(const uint32* w, uint32 left, void (*sink)(Op, const uint32*, uint32)) {
    const uint32 h = __builtin_bswap32(w[0]);
    if (h >> 30 == 2) return 1;  // filler
    if (h >> 30 != 3) return 0;
    const uint32 n = ((h >> 16) & 0x3FFF) + 1, op = (h >> 8) & 0xFF;
    if (n + 1 > left) return 0;
    uint32 base = 0;
    switch (op) {
    case 0x68: base = 0x2000; break;  // SET_CONFIG_REG
    case 0x69: base = 0xA000; break;  // SET_CONTEXT_REG
    case 0x6A: base = 0xC000; break;  // SET_ALU_CONST
    case 0x6C: base = 0xF880; break;  // SET_LOOP_CONST
    case 0x6D: base = 0xE000; break;  // SET_RESOURCE
    case 0x6E: base = 0xF000; break;  // SET_SAMPLER
    case 0x6F: base = 0xF3FC; break;  // SET_CTL_CONST
    case 0x10: case 0x43: case 0x46: return n + 1;  // NOP, SURFACE_SYNC, EVENT_WRITE
    default: {
        static bool seen[256];
        if (!seen[op]) { seen[op] = true; LOG("[gx2] PM4 packet %02X (%u words) is not translated", op, n); }
        return n + 1;
    }
    }
    if (n < 2) return n + 1;
    std::vector<uint32> p(n);
    p[0] = base + (__builtin_bswap32(w[1]) & 0xFFFF);
    for (uint32 i = 1; i < n; i++) p[i] = __builtin_bswap32(w[i + 1]);
    for (uint32 r = p[0]; r < p[0] + n - 1; r++) {  // registers with our own conventions (gx2.h)
        const bool target = r >= 0xA010 && r < 0xA018;
        if (target || r == 0xA003) p[1 + r - p[0]] <<= 8;
        if (r >= 0xA030 && r < 0xA040) LOG("[gx2] PM4 writes render target register %04X", r);
    }
    sink(OP_SET_REGS, p.data(), n);
    return n + 1;
}
"""
patch(R + "gx2/gx2.h", ("struct ShaderKeyDirtyStats {\n", "extern uint64_t g_render_idle_ns;  // time the render thread had nothing to do\nuint64_t picture_interval_ns();    // between two pictures of the game\nstruct ShaderKeyDirtyStats {\n"))
patch(R + "gx2/gx2_core.cpp",
      (r'''static thread_local Recording t_rec;
''',
       r'''static thread_local Recording t_rec;
// save states: the recordings of all guest threads that ever recorded one
static std::mutex g_rec_mutex;
static std::map<uint32, Recording*> g_recs;
struct RecordingOwner {
    uint32 guest = 0;
    void add() {
        if (guest) return;
        guest = threads::current_thread();
        std::lock_guard<std::mutex> lk(g_rec_mutex);
        g_recs[guest] = &t_rec;
    }
    ~RecordingOwner() {
        if (!guest) return;
        std::lock_guard<std::mutex> lk(g_rec_mutex);
        const auto it = g_recs.find(guest);
        if (it != g_recs.end() && it->second == &t_rec) g_recs.erase(it);
    }
};
static thread_local RecordingOwner t_rec_owner;
'''),
      (r'''    t_rec.start = t_rec.pos = arg(c, 0);
''',
       r'''    t_rec_owner.add();
    t_rec.start = t_rec.pos = arg(c, 0);
'''),
      ("                const uint64_t idle = rprof::enabled() ? rprof::now_ns() : 0;\n", "                const uint64_t idle = rprof::now_ns();\n"),
      ("                if (idle) rprof::add_idle(rprof::now_ns() - idle);\n",
       "                gx2::g_render_idle_ns += rprof::now_ns() - idle;\n                if (rprof::enabled()) rprof::add_idle(rprof::now_ns() - idle);\n"),
      ("static void render_thread_main() {\n", "uint64_t gx2::g_render_idle_ns = 0;\nstatic void render_thread_main() {\n"),
      ("static constexpr std::chrono::nanoseconds kVsyncPeriod(16683333);  // 59.94 Hz\n",
       "#ifdef __ANDROID__\n"
       "static constexpr std::chrono::nanoseconds kVsyncPeriod(16666667);  // phones: 60 / 120 Hz; 59.94 would drop a refresh every 17 s\n"
       "#else\nstatic constexpr std::chrono::nanoseconds kVsyncPeriod(16683333);  // 59.94 Hz\n#endif\n"
       "uint64_t gx2::picture_interval_ns() { return (uint64_t)kVsyncPeriod.count() * interp::effective_swap_interval(g_swap_interval); }\n"),
      ("void execute(const uint32* words, uint32 count) {\n", PM4_FN + "\nvoid execute(const uint32* words, uint32 count) {\n"),
      ("        if (op >= OP_COUNT || i + 1 + n > count) {\n",
       "        if (op >= OP_COUNT)\n            if (const uint32 used = pm4_packet(words + i, count - i, execute_one)) { i += used; continue; }\n        if (op >= OP_COUNT || i + 1 + n > count) {\n"),
      append=r'''
// ---------------------------------------------------------------- SWAP Force additions
// called from the game's movie code (gen_swap.py CODE_PATCHES): the render thread has executed all that was
// drawn, so the picture buffers are in upload memory and may be overwritten
extern "C" void swap_movie_sync(void) {
    static const bool off = getenv("WWHD_NO_MOVIE_SYNC") != nullptr;
    if (off) return;
    BlockingScope b;
    render_sync(kSyncDrawDone);
}
HLE(gx2, GX2SetDefaultState) { set_default_state(); }
// save states (hle/swap_state.cpp), all threads parked
void swap_gx2_save(ss::Writer& w) {
    std::lock_guard<std::mutex> lk(g_rec_mutex);
    uint32 n = 0;
    for (auto& [g, r] : g_recs) n += r->start != 0;
    w.u32(n);
    for (auto& [g, r] : g_recs)
        if (r->start) { w.u32(g); w.u32(r->start); w.u32(r->pos); w.u32(r->end); }
}
bool swap_gx2_check(ss::Reader r, std::string& why) {
    std::lock_guard<std::mutex> lk(g_rec_mutex);
    for (uint32 n = r.u32(); n && r.ok; n--) {
        if (!g_recs.count(r.u32())) { why = "a thread that records a display list in the save does not exist"; return false; }
        r.u32(), r.u32(), r.u32();
    }
    return r.ok;
}
void swap_gx2_load(ss::Reader& r) {
    std::lock_guard<std::mutex> lk(g_rec_mutex);
    for (auto& [g, x] : g_recs) *x = Recording{};
    for (uint32 n = r.u32(); n && r.ok; n--) {
        const uint32 g = r.u32();
        Recording v;
        v.start = r.u32(), v.pos = r.u32(), v.end = r.u32();
        if (const auto it = g_recs.find(g); it != g_recs.end()) *it->second = v;
    }
}
HLE(gx2, GX2CopyDisplayList) {
    // the list's commands go into the list being recorded, or run now
    const uint32* w = (const uint32*)mem::ptr(arg(c, 0));
    const uint32 count = arg(c, 1) / 4;
    for (uint32 i = 0; i < count;) {
        const uint32 op = w[i] & 0xFF, n = w[i] >> 8;
        if (op >= OP_COUNT)
            if (const uint32 used = pm4_packet(w + i, count - i, [](Op o, const uint32* q, uint32 k) { emit(o, q, k); })) { i += used; continue; }
        if (op >= OP_COUNT || i + 1 + n > count) { LOG("[gx2] GX2CopyDisplayList: bad command %08X", w[i]); break; }
        if (op != OP_NOP) emit((Op)op, w + i + 1, n);
        i += 1 + n;
    }
}
HLE(gx2, GX2GetDisplayListWriteStatus) { ret(c, t_rec.start != 0); }
// timestamps: fences in the render queue
HLE(gx2, GX2GetLastSubmittedTimeStamp) {
    uint64_t id;
    {
        std::lock_guard<std::mutex> lk(g_q_mutex);
        id = ++g_fence_issued;
        if (!g_render_thread) g_fence_done = id;
    }
    if (g_render_thread) { uint32 w = (uint32)id; enqueue(OP_FENCE, &w, 1); }
    ret64(c, id);
}
HLE(gx2, GX2GetRetiredTimeStamp) {
    std::lock_guard<std::mutex> lk(g_q_mutex);
    ret64(c, g_fence_done);
}
HLE(gx2, GX2WaitTimeStamp) {
    const uint64_t id = arg64(c, 3);
    {
        BlockingScope b;
        std::unique_lock<std::mutex> lk(g_q_mutex);
        g_q_done_cv.wait(lk, [&] { return g_fence_done >= std::min(id, g_fence_issued); });
    }
    ret(c, 1);
}
// resolves: the renderer draws multisampled targets with one sample, so both are plain copies
static void copy_buffer(uint32 src, uint32 dst, uint32 mip, uint32 slice) {
    std::vector<uint32> p;
    put_struct(p, src, kSurfaceWords);
    p.insert(p.end(), {0u, 0u});
    put_struct(p, dst, kSurfaceWords);
    p.insert(p.end(), {mip, slice});
    emit(OP_COPY_SURFACE, p.data(), (uint32)p.size());
}
HLE(gx2, GX2ResolveAAColorBuffer) { copy_buffer(arg(c, 0), arg(c, 1), arg(c, 2), arg(c, 3)); }
HLE(gx2, GX2ConvertDepthBufferToTextureSurface) { copy_buffer(arg(c, 0), arg(c, 1), arg(c, 2), arg(c, 3)); }
HLE(gx2, GX2SetTVGamma) {}
HLE(gx2, GX2SetDRCGamma) {}
HLE(gx2, GX2GetSystemTVAspectRatio) { ret(c, 1); }  // 16:9
HLE(gx2, GX2GetSystemTVScanMode) { ret(c, 4); }     // 720p
''')
patch(R + "gx2/gx2_state.cpp", append=r'''
// ---------------------------------------------------------------- SWAP Force additions
HLE(gx2, GX2SetCullOnlyControl) {
    LATTE_PA_SU_SC_MODE_CNTL v{};
    v.set_FRONT_FACE((LATTE_PA_SU_SC_MODE_CNTL::E_FRONTFACE)arg(c, 0));
    v.set_CULL_FRONT((arg(c, 1) & 1) != 0).set_CULL_BACK((arg(c, 2) & 1) != 0);
    v.set_FRONT_POLY_MODE(LATTE_PA_SU_SC_MODE_CNTL::E_PTYPE::TRIANGLES).set_BACK_POLY_MODE(LATTE_PA_SU_SC_MODE_CNTL::E_PTYPE::TRIANGLES);
    set_reg(REGADDR::PA_SU_SC_MODE_CNTL, v.getRawValue());
}
HLE(gx2, GX2SetDepthOnlyControl) {
    LATTE_DB_DEPTH_CONTROL r{};
    r.set_Z_ENABLE(arg(c, 0) != 0).set_Z_WRITE_ENABLE(arg(c, 1) != 0).set_Z_FUNC((LATTE_DB_DEPTH_CONTROL::E_ZFUNC)arg(c, 2));
    set_reg(REGADDR::DB_DEPTH_CONTROL, r.getRawValue());
}
HLE(gx2, GX2SetPolygonOffset) {
    // (frontOffset, frontScale, backOffset, backScale, clamp); the hardware's scale is in 1/16
    const float v[5] = {fa(c, 1) * 16.0f, fa(c, 0), fa(c, 3) * 16.0f, fa(c, 2), fa(c, 4)};
    for (int i = 0; i < 4; i++) set_reg(REGADDR::PA_SU_POLY_OFFSET_FRONT_SCALE + i, gx2::fbits(v[i]));
    set_reg(REGADDR::PA_SU_POLY_OFFSET_CLAMP, gx2::fbits(v[4]));
}
HLE(gx2, GX2SetPrimitiveRestartIndex) { set_reg(REGADDR::VGT_MULTI_PRIM_IB_RESET_INDX, arg(c, 0)); }
HLE(gx2, GX2SetPointLimits) {}
HLE(gx2, GX2SetTessellation) {}
HLE(gx2, GX2SetMaxTessellationLevel) {}
HLE(gx2, GX2SetMinTessellationLevel) {}
HLE(gx2, GX2SetStreamOutEnable) {
    static bool warned = false;
    if (arg(c, 0) && !warned) { warned = true; LOG("[gx2] stream out is not implemented"); }
}
''')
patch(R + "gx2/gx2_resources.cpp", append=r'''
// ---------------------------------------------------------------- SWAP Force additions
HLE(gx2, GX2GetSurfaceSwizzle) { ret(c, (gp<GX2Surface>(arg(c, 0))->swizzle >> 8) & 0xFF); }
HLE(gx2, GX2GetSurfaceFormatBits) {
    // bits per element by hardware format (the low 6 bits); BC formats: bits per 4x4 block / 16
    static const uint8 bits[64] = {0, 8, 8, 0, 0, 16, 16, 16, 16, 0, 16, 16, 16, 32, 32, 32, 32, 32, 0, 32, 0, 0, 32, 0, 0, 32, 32, 32, 64, 64, 64, 64,
                                   64, 0, 128, 128, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 96, 96, 4, 8, 8, 4, 8, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
    ret(c, bits[arg(c, 0) & 63]);
}
''')

# debug: WWHD_DRAW_LOG=<TV frame> lists that frame's draws
# Every texture has its own Vulkan memory block and upstream never frees one. This game loads new ones
# with every level: after some 17 levels the driver had no memory (or no allocations) left.
patch(R + "gfx/vulkan/backend.h",
      (" uint64_t writeSeq=0,contentHash=0,lastCheckedFrame=~0ull,sparseHash=0;\n",
       " uint64_t writeSeq=0,contentHash=0,lastCheckedFrame=~0ull,sparseHash=0;\n uint64_t lastUsedFrame=0; // last looked up (evict_unused_textures)\n"),
      ("void upload_surface(Surface*);\n", "void upload_surface(Surface*);\nvoid flush_upload(const void*,size_t);\n"))
patch(R + "gfx/vulkan/surfaces.cpp",
      ('#include <unordered_map>\n',
       "#include <unordered_map>\n#include <condition_variable>\n#include <functional>\n#include <mutex>\n#include <thread>\n#include \"runtime.h\"\n"),
      ('static void decode_level(Surface* s, uint32_t level, uint32_t base, std::vector<uint8_t>& out, uint32_t& outW,\n',
       '#include "untile.h"\n'+'static void decode_level(Surface* s, uint32_t level, uint32_t base, std::vector<uint8_t>& out, uint32_t& outW,\n'),
      ('    const uint8_t* src = mem::ptr(base);\n    for (uint32_t z = 0; z < slices; z++) {\n        LatteAddrLib::CachedSurfaceAddrInfo ci;\n',
       "    const uint8_t* src = mem::ptr(base);\n"
       "    static const bool slow = getenv(\"WWHD_SLOW_UNTILE\") != nullptr, check = getenv(\"WWHD_CHECK_UNTILE\") != nullptr;\n"
       "    std::vector<uint8_t> quick;\n"
       "    if (!slow) {\n"
       "        if (check) quick.resize(out.size());\n"
       "        untile::level(src, tm, f.bytesPerBlock, f.hostBytesPerBlock, bw, bh, slices, pitch, height, depthData, pipeSwizzle, bankSwizzle,\n"
       "                      check ? quick.data() : out.data(),\n"
       "                      f.convert == Convert::NONE ? nullptr : +[](int k, const uint8_t* a, uint8_t* b, uint32_t n) { convert_row((Convert)k, a, b, n); }, (int)f.convert);\n"
       "        if (!check) return;\n"
       "    }\n"
       "    struct Check { bool on; const std::vector<uint8_t>&a, &b; uint32_t tm, bytes, w, h; ~Check() {\n"
       "        static uint32_t good = 0, bad = 0;\n"
       "        if (!on) return;\n"
       "        if (a == b) ++good; else { ++bad; LOG(\"[untile] WRONG: mode %u, %u bytes, %ux%u\", tm, bytes, w, h); }\n"
       "        if ((good + bad) % 1000 == 0) LOG(\"[untile] %u levels right, %u wrong\", good, bad);\n"
       "    } } compare{check && !slow, out, quick, (uint32_t)tm, f.bytesPerBlock, bw, bh};\n"
       "    for (uint32_t z = 0; z < slices; z++) {\n        LatteAddrLib::CachedSurfaceAddrInfo ci;\n"),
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
      ("    end_encoder();transition_image(s,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_ACCESS_TRANSFER_WRITE_BIT);\n    for(uint32_t level=0;level<s->mips;++level) {\n",
       "    extern uint64_t hitchUploadNs, hitchUploadBytes;\n"
       "    struct Timer { uint64_t t = rprof::now_ns(); ~Timer() { hitchUploadNs += rprof::now_ns() - t; } } uploadTimer;\n"
       "    hitchUploadBytes += s->dataSize;\n"
       "    end_encoder();transition_image(s,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_ACCESS_TRANSFER_WRITE_BIT);\n    for(uint32_t level=0;level<s->mips;++level) {\n"),
      ("        memcpy(staging.mapped,packed.data(),packed.size());\n",
       "        memcpy(staging.mapped,packed.data(),packed.size());\n        flush_upload(staging.mapped,packed.size());\n"),
      ("Surface* find_or_create_surface(const SurfaceDesc& d,bool forRendering) {\n",
       "static Surface* lookup_surface(const SurfaceDesc& d,bool forRendering);\n"
       "Surface* find_or_create_surface(const SurfaceDesc& d,bool forRendering) {\n"
       "    Surface* s=lookup_surface(d,forRendering);\n    if(s)s->lastUsedFrame=R.frame;\n    return s;\n}\n"
       "static Surface* lookup_surface(const SurfaceDesc& d,bool forRendering) {\n"))
patch(R + "gfx/renderer.cpp",
      ('nullptr, "Wind Waker HD", offer', 'nullptr, "SWAP Force", offer'),
      ('SDL_MESSAGEBOX_ERROR, "Wind Waker HD", text', 'SDL_MESSAGEBOX_ERROR, "SWAP Force", text'))
patch(R + "report_header.cpp", ('"Wind Waker HD " + in.version', '"SWAP Force port " + in.version'))
# the emulator build (x86_64) has no libadrenotools
patch(R + "gfx/vulkan/android_driver.cpp",
      ("#include <adrenotools/driver.h>\n",
       "#ifdef __aarch64__\n#include <adrenotools/driver.h>\n#else\n#define ADRENOTOOLS_DRIVER_CUSTOM 0\n"
       "#define adrenotools_open_libvulkan(...) (static_cast<void*>(nullptr))\n#endif\n"))
patch(R + "gfx/vulkan/draw.cpp",
      ("  auto &p = pipeline(r, vs, ps, fs, topology, colors, depth);\n",
       "  static const uint64_t drawLog = [] { const char* e = std::getenv(\"WWHD_DRAW_LOG\"); return e ? strtoull(e, nullptr, 10) : 0; }();\n"
       "  if (drawLog && R.frame == drawLog) {\n"
       "    LOG(\"[draw] vs %08X ps %08X fs %08X prim %X n %u inst %u | c0 %08X %ux%u fmt %d mrt %X | z %08X fmt %d | DC %08X CC %08X TM %08X B0 %08X SC %08X | AT %02X %08X | bias %08X %08X | st %08X | vb %08X %u | vport z %g %g clip %08X\",\n"
       "        r[mmSQ_PGM_START_VS] << 8, r[mmSQ_PGM_START_PS] << 8, r[mmSQ_PGM_START_FS] << 8, prim, count, instances,\n"
       "        colors[0] ? colors[0]->addr : 0, target->width, target->height, colors[0] ? int(colors[0]->fmt.pixel) : 0, mask, depth ? depth->addr : 0,\n"
       "        depth ? int(depth->fmt.pixel) : 0, r[REGADDR::DB_DEPTH_CONTROL], r[REGADDR::CB_COLOR_CONTROL], r[REGADDR::CB_TARGET_MASK],\n"
       "        r[REGADDR::CB_BLEND0_CONTROL], r[REGADDR::PA_SU_SC_MODE_CNTL], r[REGADDR::SX_ALPHA_TEST_CONTROL], r[REGADDR::SX_ALPHA_REF],\n"
       "        r[REGADDR::PA_SU_POLY_OFFSET_FRONT_SCALE], r[REGADDR::PA_SU_POLY_OFFSET_FRONT_OFFSET], r[REGADDR::DB_STENCILREFMASK],\n"
       "        r[mmSQ_VTX_ATTRIBUTE_BLOCK_START], r[mmSQ_VTX_ATTRIBUTE_BLOCK_START + 1], f32(r[REGADDR::PA_CL_VPORT_ZSCALE]), f32(r[REGADDR::PA_CL_VPORT_ZOFFSET]), r[REGADDR::PA_CL_CLIP_CNTL]);\n"
       "  }\n"
       "  auto &p = pipeline(r, vs, ps, fs, topology, colors, depth);\n"))

# debug: WWHD_DUMP_GLSL=<existing folder> writes every translated shader
# The caches are written two seconds after every new shader. The render thread used to copy all of them for that: a
# small hitch each time. The shaders' entries never change, so pointers do; the driver's cache is read by the worker.
patch(R + "gfx/vulkan/shaders.cpp",
      ("using DiskSnapshot = std::vector<std::pair<uint64_t,DiskShader>>;\n",
       "using DiskSnapshot = std::vector<std::pair<uint64_t,const DiskShader*>>;  // entries stay where they are and never change\n"),
      ("    for(const auto& entry:diskShaders) snapshot.push_back(entry);\n",
       "    for(const auto& entry:diskShaders) snapshot.emplace_back(entry.first,&entry.second);\n"),
      ("           cache_spirv_valid(shader->spirv) && diskShaders.size()<maxCacheEntries) {\n",
       "           cache_spirv_valid(shader->spirv) && cached==diskShaders.end() && diskShaders.size()<maxCacheEntries) {\n"),
      ("        for(const auto& [key,entry]:snapshot) {\n            size_t bytes=20+",
       "#ifdef __ANDROID__\n        setpriority(PRIO_PROCESS,(id_t)syscall(SYS_gettid),10);\n#endif\n"
       "        for(const auto& [key,pointer]:snapshot) {\n            const DiskShader& entry=*pointer;\n            size_t bytes=20+"),
      ("        for(const auto& [key,entry]:snapshot) {\n            cache_put(payload,key,8);",
       "        for(const auto& [key,pointer]:snapshot) {\n            const DiskShader& entry=*pointer;\n            cache_put(payload,key,8);"),
      ("#include <future>\n", "#include <future>\n#ifdef __ANDROID__\n#include <sys/resource.h>\n#include <sys/syscall.h>\n#include <unistd.h>\n#endif\n"),
      ("    if(packReplacement && mods::cemu::has_shaders()) {\n        auto packAux",
       "    if (const char* dir = getenv(\"WWHD_DUMP_GLSL\")) {\n"
       "        static int serial = 0;\n"
       "        char name[64];\n"
       "        snprintf(name, sizeof name, \"/%s_%08X_%03d.glsl\", vertex ? \"vs\" : \"ps\", address, serial++);\n"
       "        if (FILE* f = fopen((std::string(dir) + name).c_str(), \"wb\")) { fwrite(shader.glsl.data(), 1, shader.glsl.size(), f); fclose(f); }\n"
       "    }\n"
       "    if(packReplacement && mods::cemu::has_shaders()) {\n        auto packAux"))

# shader loops: ALU_BREAK leaves the loop when the predicate is false, after the clause (as current Cemu)
D = "runtime/third_party/cemu/Cafe/HW/Latte/LegacyShaderDecompiler/"
patch(D + "LatteDecompilerEmitGLSL.cpp",
      ('\t\t\tsrc->add("if (predResult) break;" _CRLF);\n\t\t\tsrc->addFmt("{} = false;" _CRLF, _getActiveMaskCVarName(shaderContext, cfInstruction->activeStackDepth + 1));\n',
       '\t\t\tif (aluInstruction->updateExecuteMask)\n\t\t\t\tsrc->add("aluBreak = aluBreak || (predResult == false);" _CRLF);\n'),
      ("\t\t_emitALUClauseCode(shaderContext, cfInstruction);\n\t\tif( shaderContext->analyzer.modifiesPixelActiveState )\n",
       "\t\tif (cfInstruction->type == GPU7_CF_INST_ALU_BREAK)\n\t\t\tsrc->add(\"bool aluBreak = false;\" _CRLF);\n"
       "\t\t_emitALUClauseCode(shaderContext, cfInstruction);\n"
       "\t\tif (cfInstruction->type == GPU7_CF_INST_ALU_BREAK)\n\t\t\tsrc->add(\"if (aluBreak) break;\" _CRLF);\n"
       "\t\tif( shaderContext->analyzer.modifiesPixelActiveState )\n"))

# find out which use of the buffer cache does harm: WWHD_BC_OFF contains v (vertex), i (index), u (uniform)
patch(R + "gfx/vulkan/buffer_cache.cpp",
      ("bool cached_guest_range(uint32_t addr, uint32_t size, int uploadKind, UploadSlice& out) {\n",
       "static bool part_off(char part) {\n  static const char* off = std::getenv(\"WWHD_BC_OFF\");\n  return off && std::strchr(off, part);\n}\n"
       "bool cached_guest_range(uint32_t addr, uint32_t size, int uploadKind, UploadSlice& out) {\n  if (part_off(uploadKind == rprof::kUpVertex ? 'v' : 'u')) return false;\n"),
      ("bool cached_native_indices(uint32_t addr, uint32_t size, UploadSlice& out, bufcache::Entry*& entry) {\n",
       "bool cached_native_indices(uint32_t addr, uint32_t size, UploadSlice& out, bufcache::Entry*& entry) {\n  if (part_off('i')) return false;\n"))

# window titles
for p, old in ((R + "gfx/vulkan/backend.cpp", '"Wind Waker HD — Vulkan"'),):
    patch(p, ("void defer_buffer(Buffer b) { R.garbageBuffers.push_back(b); }\n", r"""void defer_buffer(Buffer b) { R.garbageBuffers.push_back(b); }
// Pictures that came clearly too late, and what the render thread did meanwhile (idle: it waited for the game).
// WWHD_HITCH_LOG=1: every picture that was more than 6 ms off its time
uint64_t hitchUploadNs = 0, hitchUploadBytes = 0;
static void hitch_log(uint64_t cachesNs, uint64_t evictNs) {
  static const bool all = getenv("WWHD_HITCH_LOG") != nullptr;
  static uint64_t last = 0, pipes = 0, pipeNs = 0, up = 0, upB = 0, idle = 0, frames = 0, off = 0;
  static vk::ShaderStats sh;
  const uint64_t t = rprof::now_ns();
  const vk::ShaderStats s = vk::shader_stats();
  const double ms = last ? (t - last) / 1e6 : 0, want = gx2::picture_interval_ns() / 1e6;
  ++frames;
  if (last && (all ? std::fabs(ms - want) > 6 : ms - want > 25)) {
    ++off;
    LOG("[hitch] frame %llu: %.1f ms (idle %.1f, %llu pipelines %.1f, %llu shaders %.1f, textures %.1f ms %.1f MB, caches %.1f, evict %.1f)",
        (unsigned long long)R.frame, ms, (gx2::g_render_idle_ns - idle) / 1e6, (unsigned long long)(R.pipelineCreates - pipes),
        (R.pipelineCreateNs - pipeNs) / 1e6, (unsigned long long)(s.compiles - sh.compiles), (s.compileNs - sh.compileNs) / 1e6,
        (hitchUploadNs - up) / 1e6, (hitchUploadBytes - upB) / 1048576.0, cachesNs / 1e6, evictNs / 1e6);
  }
  if (all && frames % 600 == 0) { LOG("[hitch] %llu of the last 600 pictures were off", (unsigned long long)off); off = 0; }
  last = t; pipes = R.pipelineCreates; pipeNs = R.pipelineCreateNs; up = hitchUploadNs; upB = hitchUploadBytes; idle = gx2::g_render_idle_ns; sh = s;
}
"""),
          ("Buffer create_buffer(VkDeviceSize size, VkBufferUsageFlags usage,\n",
              "// Android emulator only: writes the CPU caches back, for a GPU that reads past them\n"
              "void flush_upload(const void* p, size_t n) {\n"
              "#if defined(__ANDROID__) && defined(__x86_64__)\n"
              "  static const bool on = [] { const char* e = getenv(\"WWHD_TEST_CLFLUSH\"); return !e || atoi(e) != 0; }();\n"
              "  if (!on || !p) return;\n"
              "  const char* c = reinterpret_cast<const char*>(uintptr_t(p) & ~uintptr_t(63));\n"
              "  for (const char* end = static_cast<const char*>(p) + n; c < end; c += 64) __builtin_ia32_clflush(c);\n"
              "  __builtin_ia32_mfence();\n"
              "#else\n  (void)p; (void)n;\n#endif\n}\n"
              "Buffer create_buffer(VkDeviceSize size, VkBufferUsageFlags usage,\n"),
          ("  for (auto b : slot.garbageBuffers) {\n",
           "  // Buffers are freed kKeep submissions later than the fence allows: the Android emulator reports work as\n"
           "  // done too early (even vkDeviceWaitIdle), and new uploads then overwrote textures still being copied.\n"
           "  // Phones get a small margin as well, it costs next to nothing. WWHD_TEST_KEEP=n: another value.\n"
           "#if defined(__ANDROID__) && defined(__x86_64__)\n  static constexpr size_t kKeep = 60;\n#elif defined(__ANDROID__)\n  static constexpr size_t kKeep = 3;\n#else\n  static constexpr size_t kKeep = 0;\n#endif\n"
           "  static const size_t keep = getenv(\"WWHD_TEST_KEEP\") ? strtoul(getenv(\"WWHD_TEST_KEEP\"), nullptr, 10) : kKeep;\n"
           "  static const bool idle = getenv(\"WWHD_TEST_IDLE\") != nullptr;\n  if (idle) vkDeviceWaitIdle(R.device);\n"
           "  if (keep) {\n"
           "    static std::deque<decltype(slot.garbageBuffers)> held;\n"
           "    held.push_back(std::move(slot.garbageBuffers));\n"
           "    slot.garbageBuffers.clear();\n"
           "    if (held.size() > keep) { slot.garbageBuffers = std::move(held.front()); held.pop_front(); }\n"
           "  }\n"
           "  for (auto b : slot.garbageBuffers) {\n"),
          ('#include "write_watch.h"\n', '#include "write_watch.h"\n#include "swap_options.h"\n#include <deque>\n#ifdef __ANDROID__\n#include <sys/resource.h>\n#include <sys/syscall.h>\n#include <unistd.h>\n#endif\n'),
          ("  Buffer b;\n  b.size = std::max<VkDeviceSize>(size, 16);\n",
              "#if defined(__ANDROID__) && defined(__x86_64__)\n"
              "  // Android emulator: the guest's mapping is cached while the host GPU reads uncached memory past the\n"
              "  // CPU caches: uploads lost cache lines. Cached types are snooped by the GPU. (Phones are arm64.)\n"
              "  if (flags & VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT) preferred |= VK_MEMORY_PROPERTY_HOST_CACHED_BIT;\n"
              "#endif\n"
              "  Buffer b;\n  b.size = std::max<VkDeviceSize>(size, 16);\n"),
          ("static void present(Screen &s) {\n",
           '#include "present_pacer.h"\nstatic PresentPacer presentPacer;\nstatic void present(Screen &s) {\n'),
          ("  pi.pImageIndices = &index;\n  VkResult pr = ",
           "  pi.pImageIndices = &index;\n  if (&s == &R.tv) presentPacer.stamp(pi, s.swapchain, (int64_t)gx2::picture_interval_ns());\n  VkResult pr = "),
          ('  if (has_extension(des, "VK_KHR_portability_subset"))\n    de.push_back("VK_KHR_portability_subset");\n',
           '  if (has_extension(des, "VK_KHR_portability_subset"))\n    de.push_back("VK_KHR_portability_subset");\n'
           "  const bool displayTiming = has_extension(des, PresentPacer::kExtension);\n"
           "  if (displayTiming) de.push_back(PresentPacer::kExtension);\n"),
          ("  load_device_functions(R.device, R.dynamicRenderingKHR);\n",
           "  load_device_functions(R.device, R.dynamicRenderingKHR);\n  presentPacer.device_ready(displayTiming);\n"),
          ("  ci.minImageCount = std::max(caps.minImageCount, 2u);\n",
           "  ci.minImageCount = std::max(caps.minImageCount, 2u);\n#ifdef __ANDROID__\n  ++ci.minImageCount;  // pictures wait for their time (present_pacer.h)\n#endif\n"),
          ("  checkpoint_pipeline_cache();\n  vk::checkpoint_shader_cache(R.frame);\n  latch_res_scale();\n",
           "  const uint64_t hitchCaches = rprof::now_ns();\n  checkpoint_pipeline_cache();\n  vk::checkpoint_shader_cache(R.frame);\n"
           "  const uint64_t hitchEvict = rprof::now_ns();\n  latch_res_scale();\n  hitch_log(hitchEvict - hitchCaches, rprof::now_ns() - hitchEvict);\n"),
          ("PipelineCacheWriteResult write_pipeline_cache(std::vector<uint8_t> bytes,\n",
           "PipelineCacheWriteResult write_pipeline_cache(VkDevice device, VkPipelineCache cache,\n"),
          ("// File work owns immutable bytes and a copied path. It never accesses Vulkan\n// objects, renderer state, or render-thread logging.\n",
           "// The worker reads the driver's cache itself (vkGetPipelineCacheData may run beside pipeline creation): several MB,\n"
           "// which used to stop the render thread. No renderer state or render-thread logging here.\n"),
          ("  result.revision=revision;result.changedFrame=changedFrame;result.size=bytes.size();\n  auto start=std::chrono::steady_clock::now();\n",
           "  result.revision=revision;result.changedFrame=changedFrame;\n  auto start=std::chrono::steady_clock::now();\n"
           "#ifdef __ANDROID__\n  setpriority(PRIO_PROCESS,(id_t)syscall(SYS_gettid),10);\n#endif\n"
           "  size_t size=0;\n"
           "  if (vkGetPipelineCacheData(device,cache,&size,nullptr)!=VK_SUCCESS ||\n"
           "      size<16+VK_UUID_SIZE || size>maxPipelineCacheBytes) return result;\n"
           "  std::vector<uint8_t> bytes(size);\n"
           "  if (vkGetPipelineCacheData(device,cache,&size,bytes.data())!=VK_SUCCESS) return result;\n"
           "  bytes.resize(size);\n  if (!compatible_pipeline_cache(bytes)) return result;\n  result.size=size;\n"),
          ("  else if (!result.written)\n    LOG(\"[vulkan cache] save skipped", "  else if (!result.written && !result.error.empty())\n    LOG(\"[vulkan cache] save skipped"),
          ("""  // This is the only Vulkan cache read, serialized with pipeline creation on
  // the render thread. Worker serialization/checksum never holds that thread.
  size_t size=0;
  if (vkGetPipelineCacheData(R.device,R.pipelineCache,&size,nullptr)!=VK_SUCCESS ||
      size<16+VK_UUID_SIZE || size>maxPipelineCacheBytes) return;
  std::vector<uint8_t> bytes(size);
  if (vkGetPipelineCacheData(R.device,R.pipelineCache,&size,bytes.data())!=VK_SUCCESS) return;
  bytes.resize(size);
  if (!compatible_pipeline_cache(bytes)) return;
""", ""),
          ("      std::move(bytes),pipelineCachePath,", "      R.device,R.pipelineCache,pipelineCachePath,"),
          ("void save_renderer_caches() {\n", r"""void save_renderer_caches() {
"""),
          (old, '"Skylanders SWAP Force"'), ('"The Legend of Zelda: The Wind Waker HD (Vulkan) — ', '"Skylanders SWAP Force — '),
          ('#include "overlay/overlay.h"\n', '#include "overlay/overlay.h"\n#include "overlay/touch_pad.h"\n'),
          ("static SDL_FingerID touchFinger = 0, buttonFinger = 0;  // 0: none\n",
           "static SDL_FingerID touchFinger = 0, buttonFinger = 0;  // 0: none\nstatic bool touchScreen = false;  // the finger is not on the small GamePad picture: the main picture is the GamePad's\n"
           "// a point of the window (0..1) on the main picture: a phone is wider than it, with bars beside it\n"
           "static void main_picture_point(float nx, float ny, float& tx, float& ty) {\n"
           "  float x = 0, y = 0, w = 1, h = 1;\n"
           "  if (!gfx::main_picture(&x, &y, &w, &h)) { x = y = 0; w = h = 1; }\n"
           "  tx = std::clamp((nx - x) / w, 0.0f, 1.0f);\n"
           "  ty = std::clamp((ny - y) / h, 0.0f, 1.0f);\n}\n"),
          ("#ifdef __ANDROID__\nstatic bool synthHeld", "#ifdef WWHD_SDL_HOST  // Android, and touch screens of PCs\nstatic bool synthHeld"),
          ("#ifdef __ANDROID__\n  if (finger_touch(event)) return true;\n", "#ifdef WWHD_SDL_HOST\n  if (finger_touch(event)) return true;\n"),
          ("  for (;;) {\n    SDL_Event event;\n    while (SDL_PollEvent(&event)) {\n      if (event.type == SDL_EVENT_QUIT) quit_game();\n",
           "  for (;;) {\n    test_fingers();\n    SDL_Event event;\n    while (SDL_PollEvent(&event)) {\n      if (event.type == SDL_EVENT_QUIT) quit_game();\n"),
          ("void run_main_loop() {\n", r"""// tests: WWHD_TEST_FINGERS=from-to:x:y[:x2:y2],... puts a finger on the TV window (0..1) during those
// frames, moving to the second point if there is one. Goes through SDL's event queue like a real one.
static void test_fingers() {
  struct F { uint64_t a, b; float x, y, x2, y2; int state; };
  static std::vector<F> list = [] {
    std::vector<F> v;
    const char* e = getenv("WWHD_TEST_FINGERS");
    while (e && *e) {
      unsigned long long a, b; float x, y, x2, y2;
      const int n = sscanf(e, "%llu-%llu:%f:%f:%f:%f", &a, &b, &x, &y, &x2, &y2);
      if (n >= 4) v.push_back({a, b, x, y, n == 6 ? x2 : x, n == 6 ? y2 : y, 0});
      e = strchr(e, ',');
      if (e) ++e;
    }
    return v;
  }();
  const uint64_t now = R.frame;
  for (size_t i = 0; i < list.size(); i++) {
    F& f = list[i];
    if (f.state == 2 || now < f.a) continue;
    SDL_Event e{};
    e.tfinger.touchID = 1;
    e.tfinger.fingerID = 100 + i;
    e.tfinger.windowID = SDL_GetWindowID(R.tv.window);
    const float k = f.b > f.a ? std::min(1.0f, float(now - f.a) / float(f.b - f.a)) : 1.0f;
    e.tfinger.x = f.x + (f.x2 - f.x) * k;
    e.tfinger.y = f.y + (f.y2 - f.y) * k;
    e.type = f.state == 0 ? SDL_EVENT_FINGER_DOWN : now >= f.b ? SDL_EVENT_FINGER_UP : SDL_EVENT_FINGER_MOTION;
    if (e.type != SDL_EVENT_FINGER_MOTION)
      LOG("[touch] test finger %zu %s at %.3f %.3f (frame %llu)", i, f.state ? "up" : "down", e.tfinger.x, e.tfinger.y, (unsigned long long)now);
    SDL_PushEvent(&e);
    if (overlay::captures()) {  // SDL makes a mouse of a real finger, which the menus take
      int w = 0, h = 0;
      SDL_GetWindowSize(R.tv.window, &w, &h);
      SDL_Event m{};
      m.type = SDL_EVENT_MOUSE_MOTION;
      m.motion.windowID = e.tfinger.windowID;
      m.motion.which = SDL_TOUCH_MOUSEID;
      m.motion.x = e.tfinger.x * w;
      m.motion.y = e.tfinger.y * h;
      SDL_PushEvent(&m);
      if (e.type != SDL_EVENT_FINGER_MOTION) {
        SDL_Event b{};
        b.type = e.type == SDL_EVENT_FINGER_DOWN ? SDL_EVENT_MOUSE_BUTTON_DOWN : SDL_EVENT_MOUSE_BUTTON_UP;
        b.button.windowID = e.tfinger.windowID;
        b.button.which = SDL_TOUCH_MOUSEID;
        b.button.button = SDL_BUTTON_LEFT;
        b.button.down = e.type == SDL_EVENT_FINGER_DOWN;
        b.button.x = m.motion.x;
        b.button.y = m.motion.y;
        SDL_PushEvent(&b);
      }
    }
    f.state = e.type == SDL_EVENT_FINGER_UP ? 2 : 1;
  }
}

void run_main_loop() {
"""),
          ("    if (touchFinger || !gfx::overlay_hit(f.x, f.y, &tx, &ty)) return false;\n",
           "    if (touchFinger) return false;\n    touchScreen = !gfx::overlay_hit(f.x, f.y, &tx, &ty);\n    if (touchScreen) { main_picture_point(f.x, f.y, tx, ty); }\n"),
          ("    if (!gfx::overlay_hit(f.x, f.y, &tx, &ty, true)) tx = ty = 0;\n    input::set_touch(true, tx, ty);\n    return true;\n  case SDL_EVENT_FINGER_UP:",
           "    if (touchScreen) { main_picture_point(f.x, f.y, tx, ty); }\n    else if (!gfx::overlay_hit(f.x, f.y, &tx, &ty, true)) tx = ty = 0;\n    input::set_touch(true, tx, ty);\n    return true;\n  case SDL_EVENT_FINGER_UP:"),
          ("    if (!gfx::overlay_hit(f.x, f.y, &tx, &ty, true)) tx = ty = 0;\n    input::set_touch(false, tx, ty);\n",
           "    if (touchScreen) { main_picture_point(f.x, f.y, tx, ty); }\n    else if (!gfx::overlay_hit(f.x, f.y, &tx, &ty, true)) tx = ty = 0;\n    input::set_touch(false, tx, ty);\n"),
          ("  float tx = 0, ty = 0;\n  switch (event.type) {\n  case SDL_EVENT_FINGER_DOWN:\n    if (input::touch_from_controller(f.touchID)) return true;  // a controller's own touch pad / buttons\n    if (overlay::captures()) return false;\n",
           "  float tx = 0, ty = 0;\n  if (event.type == SDL_EVENT_FINGER_MOTION && touch_pad::finger(touch_pad::Finger::Move, f.fingerID, f.x, f.y)) return true;\n"
           "  if ((event.type == SDL_EVENT_FINGER_UP || event.type == SDL_EVENT_FINGER_CANCELED) &&\n      touch_pad::finger(touch_pad::Finger::Up, f.fingerID, f.x, f.y)) return true;\n"
           "  switch (event.type) {\n  case SDL_EVENT_FINGER_DOWN:\n    if (input::touch_from_controller(f.touchID)) return true;  // a controller's own touch pad / buttons\n    if (overlay::captures()) return false;\n"
           "    if (touch_pad::finger(touch_pad::Finger::Down, f.fingerID, f.x, f.y)) return true;\n"))
patch(R + "overlay/overlay.cpp",
      ("enum Tab { kSaves, kGraphics, kDisplay, kMods, kControls, kAbout, kTabs };",
       "// kSaves and kMods are Zelda's (they edit that game's memory): not shown\nenum Tab { kPortal, kGraphics, kDisplay, kControls, kAbout, kTabs, kSaves, kMods };"),
      ('{"Saves", "Graphics", "Display", "Mods", "Controls", "Language / About"}', '{"Skylander", "Graphics", "Display", "Controls", "Language / About"}'),
      ('{"saves", "graphics", "display", "mods", "controls", "about"}', '{"portal", "graphics", "display", "controls", "about"}'),
      ("    int tab = kSaves, select_tab = -1;", "    int tab = kGraphics, select_tab = -1;"),
      ("void settings_window() {\n", 'enum View { kViewFigures, kViewSettings };  // what the open overlay shows; the window of the original runtime below is never shown\nstd::atomic<int> g_view{kViewFigures};\n#undef small\n#include "figure_menu.h"\nvoid page_progress();\n#include "settings_menu.h"\n#include "figure_editor.h"\n#include "progress_editor.h"\n\n[[maybe_unused]] void settings_window() {\n'),
      ("        if (test.tab >= 0) U.select_tab = U.tab = test.tab;\n", "        if (test.tab >= 0) U.select_tab = U.tab = test.tab;\n        if (test.tab > 0) g_view = kViewSettings;\n"),
      # chosen on the original's pages, which this port does not have: no effect any more
      ("        if (!getenv(\"WWHD_PRO_CONTROLLER\") && hostui::get(\"proController\", v))\n            hostui::post([pro = v == \"1\"] { hostui::set_pro_controller(pro); });\n", ""),
      ("        hostui::post([] { load_gyro(); });\n", ""),
      ("        // the saved gyro settings (WWHD_GYRO overrides the source)\n",
       "        // this port's options\n"
       "        if (!getenv(\"WWHD_SWAP60\") && hostui::get(\"swap60\", v)) swap60::set(v == \"1\");\n"
       "        if (!getenv(\"WWHD_PRESENT_PACING\") && hostui::get(\"evenPacing\", v)) render::set_even_pacing(v == \"1\");\n"
       "        if (!getenv(\"WWHD_STRETCH\") && hostui::get(\"stretch\", v)) gfx::set_picture_stretched(v == \"1\");\n"
       "        if (!getenv(\"WWHD_CHEAT_GATES\") && hostui::get(\"cheatGates\", v)) gate_cheat::set_enabled(v == \"1\");\n"
       "        lang::load();\n"
       "        if (!getenv(\"WWHD_CHEAT_ZONES\") && hostui::get(\"cheatZones\", v)) zone_cheat::set_enabled(v == \"1\");\n"
       "        if (!getenv(\"WWHD_CHEAT_LIFE\") && hostui::get(\"cheatLife\", v)) life_cheat::set_invincible(v == \"1\");\n"
       "        if (hostui::get(\"autoState\", v)) swap_state::set_auto_minutes(atoi(v.c_str()));\n"
       "        if (!getenv(\"WWHD_QUICK_START\") && hostui::get(\"quickStart\", v)) quick_start::set_enabled(v == \"1\");\n"
       "        if (!getenv(\"WWHD_AUTO_SKIP\") && hostui::get(\"autoSkip\", v)) dialog_skip::set_auto_skip(v == \"1\");\n"
       "        if (hostui::get(\"touchOpacity\", v)) touch_pad::set_opacity((float)atof(v.c_str()));\n"
       "        if (hostui::get(\"touchSize\", v)) touch_pad::set_size((float)atof(v.c_str()));\n"
       "        // the saved gyro settings (WWHD_GYRO overrides the source)\n"),
      ("    std::vector<Event> events;\n    {\n",
       "#ifdef __ANDROID__\n    // fingers: the press comes a frame after the position, as tabs need to be hovered before a click\n"
       "    io.AddMouseSourceEvent(ImGuiMouseSource_TouchScreen);\n#endif\n    std::vector<Event> events;\n    {\n"),
      ("bool blocks_input() { return captures()", "void open_figures() { g_view = kViewFigures; set_open(true); }\nvoid open_settings() { g_view = kViewSettings; set_open(true); }\nbool blocks_input() { return captures()"),
      ("    if (!open) g_wait_release = true;\n", "    if (!open) g_wait_release = true;\n    if (!open) g_view = kViewFigures;  // F1, Home and a held Minus open the figure menu\n"),
      ("                    case kSaves: tab_saves(); break;\n", "                    case kPortal: if (U.select_tab < 0) { g_view = kViewFigures; U.just_opened = true; U.tab = kGraphics; } break;\n                    case kSaves: tab_saves(); break;\n"),
      ('"Wind Waker HD  -  Settings"', '"SWAP Force"'),
      ('"The Legend of Zelda: The Wind Waker HD - native port (%s host, %s renderer)"', '"Skylanders SWAP Force - native port (%s host, %s renderer)"'),
      ('        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",\n', '        "/system/fonts/Roboto-Regular.ttf",\n        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",\n'),
      ('#include "../aspect.h"\n', '#include "../aspect.h"\n#include "../hle/portal.h"\n'),
      ('#include "text_entry.h"\n', '#include "text_entry.h"\n#include "figures.h"\n#include "../hle/figure_edit.h"\n#include "../hle/gate_cheat.h"\n#include "../hle/life_cheat.h"\n#include "../hle/swap_state.h"\n#include "../hle/dialog_skip.h"\n#include "../hle/zone_cheat.h"\n#include "../hle/progress_cheat.h"\n#include "../hle/quick_start.h"\n#include "../swap_options.h"\n#include "../gfx/display_modes.h"\n#include "touch_pad.h"\n'),
      ("    if (!open && !perf && !text && !panel && toast.empty()) {", "    const bool touch = !open && !text && touch_pad::visible();\n    if (!open && !perf && !text && !panel && !touch && toast.empty()) {"),
      ("    const std::string toast = open ? std::string() : ss::last_message();","    const std::string toast = open ? std::string() : swap_state::message();"),
      ("    if (open) settings_window();\n    if (text) {", "    if (touch) touch_pad::draw(io.DisplaySize.x, io.DisplaySize.y);\n    if (open && g_view == kViewFigures) figure_menu();\n    else if (open) settings_page();\n    if (text) {"))
patch(R + "platform/input_sdl.cpp",
      # SWAP Force is played with the GamePad: as a Pro Controller nothing would reach it, the on-screen buttons neither
      ("void set_pro_controller(bool on) { g_pro = on; LOG(", "void set_pro_controller(bool on) { on = false; g_pro = on; LOG("),
      ("    s.touch = g_touch;\n", "    touch_pad::apply(s);  // on-screen controls\n    s.touch = g_touch;\n"),
      ("    static uint32_t last_buttons = 0;\n",
       "    static uint32_t last_buttons = 0;\n    static bool last_touch = false;\n"
       "    if (log_buttons && s.touch != last_touch) {\n"
       "        LOG(\"[input] frame %llu touch %s at %.3f %.3f, sticks %.2f %.2f / %.2f %.2f\", (unsigned long long)render::frame_count(),\n"
       "            s.touch ? \"down\" : \"up\", s.tx, s.ty, s.lx, s.ly, s.rx, s.ry);\n"
       "        last_touch = s.touch;\n    }\n"),
      ('#include "../overlay/text_entry.h"\n', '#include "../overlay/text_entry.h"\n#include "../overlay/touch_pad.h"\n'))

# Git for Windows checks scripts out with CRLF; bash needs LF
for p in glob.glob(os.path.join(DST, "**", "*.sh"), recursive=True) + [os.path.join(DST, "android", "gradlew")]:
    d = open(p, "rb").read()
    if b"\r\n" in d:
        open(p, "wb").write(d.replace(b"\r\n", b"\n"))

for path in power_edit.EXTRA:  # files with no changes of their own above
    if path not in _patched:
        patch(path)
