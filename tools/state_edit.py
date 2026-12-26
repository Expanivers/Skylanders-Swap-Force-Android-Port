#!/usr/bin/env python3
"""Adds the save state changes (hle/swap_state.cpp) to patch_runtime.py. usage: state_edit.py [patch_runtime.py]

Safe to run again. All anchors are checked before the file is written."""
import os
import sys

P = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "patch_runtime.py")
s = open(P, encoding="utf-8", newline="").read()
if "swap_state_init" in s:
    sys.exit("already there")
s = s.replace("\r\n", "\n")


def sub(old, new):
    global s
    assert s.count(old) == 1, "%d matches for %r" % (s.count(old), old[:90])
    s = s.replace(old, new)


def tup(old, new):
    """one (old, new) pair for a patch() call; old is text of the pristine file"""
    return "      (r'''" + old + "''',\n       r'''" + new + "'''),\n"


# main.cpp: after the other hooks of the per-frame function
sub(r'swap_options_init();\n"),', r'swap_options_init();\n    swap_state_init();\n"),')
sub(r'void swap_options_init(); // swap_options.cpp\n"),',
    r'void swap_options_init(); // swap_options.cpp\nvoid swap_state_init();   // hle/swap_state.cpp\n"),')

# savestate.cpp: the check of the thread stacks reads our state's memory
sub('# ---- file system\npatch(R + "hle/fs.cpp"', '''# ---- save states (hle/swap_state.cpp)
patch(R + "savestate.cpp",
''' + tup('''uint32_t snap_ld32(uint32_t ea) {
''', '''uint32_t (*snap_reader)(uint32_t) = nullptr;  // hle/swap_state.cpp
uint32_t snap_ld32(uint32_t ea) {
    if (snap_reader) return snap_reader(ea);
''') + '''      )

# ---- file system
patch(R + "hle/fs.cpp"''')

# fs.cpp (our appended part)
sub("HLE(nn_save, SAVEGetSharedSaveDataPath) { ret(c, FS_NOT_FOUND); }\n", '''HLE(nn_save, SAVEGetSharedSaveDataPath) { ret(c, FS_NOT_FOUND); }
bool swap_fs_writing() {  // save states wait: a half written save file must not be reopened or closed
    std::lock_guard<std::mutex> lk(g_fs_mutex);
    for (auto& [h, f] : g_files)
        if (f.mode.find_first_of("wa+") != std::string::npos) return true;
    return false;
}
''')

# threads.cpp
THREADS = (
    ('''    bool woken = false;        // wakeup token of OSWaitEvent / OSSleepThread (guarded by the object's mutex)
''', '''    bool woken = false;        // wakeup token of OSWaitEvent / OSSleepThread (guarded by the object's mutex)
    int cond_held = 0;         // OSWaitCond: how often the thread had locked the mutex
    uintptr_t host_top = 0;    // frame of thread_main: the guest's host stack ends there
'''),
    ('''    t_self = ht;
    t_cpu = &ht->cpu;
    std::string name = mem::read_cstr(ld32(ht->guest + osthread::kName));
''', '''    t_self = ht;
    t_cpu = &ht->cpu;
    ht->host_top = (uintptr_t)__builtin_frame_address(0);
    std::string name = mem::read_cstr(ld32(ht->guest + osthread::kName));
'''),
    # Entry parking never worked outside macOS: thread_main and try_entry_park are static, dladdr does not
    # name them. The walk now ends at thread_main's frame; Windows asks its unwind tables.
    ('''    // Entry parking requires host-frame symbol classification; Windows stack unwinding needs
    // a dedicated implementation. Ordinary waits remain saveable; never guess a safe frame.
    return;
    uintptr_t hi=0,lo=0;
''', '''    uintptr_t hi = 0, lo = 0;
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
    ('''    uint32_t fn = 0;
    for (int depth = 0; fp >= lo && fp < hi; depth++) {
''', '''    uint32_t fn = 0;
#ifdef _WIN32
    fn = wfn;
#endif
    for (int depth = 0; fp >= lo && fp < hi; depth++) {
        if (t->host_top && ((uintptr_t*)fp)[0] == t->host_top) break;  // called by thread_main
'''),
    ('''    // let other ready threads of the same (or higher) priority on this core run
    BlockingScope b;
    std::this_thread::yield();
''', '''    // let other ready threads of the same (or higher) priority on this core run. Save states: a thread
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
    # what was read before the wait is not that of a loaded state
    ('''            park_wait(lk, q->cv, [&] { return q->msgs.size() < q->capacity; }, W_MSG_SEND, arg(c, 0));
''', '''            park_wait(lk, q->cv, [&] { return q->msgs.size() < q->capacity; }, W_MSG_SEND, arg(c, 0));
            m = arg(c, 1), flags = arg(c, 2);  // a save state may have been loaded meanwhile
            msg = {ld32(m), ld32(m + 4), ld32(m + 8), ld32(m + 12)};
'''),
    ('''            park_wait(lk, q->cv, [&] { return !q->msgs.empty(); }, W_MSG_RECV, arg(c, 0));
''', '''            park_wait(lk, q->cv, [&] { return !q->msgs.empty(); }, W_MSG_RECV, arg(c, 0));
            m = arg(c, 1);  // a save state may have been loaded meanwhile
'''),
    ('''static void* thread_main(void* p) {
    HostThread* ht = (HostThread*)p;
''', '''#ifdef _WIN32
__attribute__((noinline))
#endif
static void* thread_main(void* p) {
    HostThread* ht = (HostThread*)p;
'''),
    ('''__attribute__((noinline)) static void try_entry_park(HostThread* t, Cpu* c) {
''', '''static void* thread_main(void* p);
__attribute__((noinline)) static void try_entry_park(HostThread* t, Cpu* c) {
'''),
    ('''#include "render_prof.h"
#include "platform/perf_hint.h"
''', '''#include "render_prof.h"
#include "recomp_table.h"
#include "platform/perf_hint.h"
'''),
)
sub('patch(R + "threads.cpp",\n', 'patch(R + "threads.cpp",\n' + "".join(tup(a, b) for a, b in THREADS))

# threads.cpp (our appended part): waiting on a condition with wakeup tokens, as OSSleepThread does it.
# The generation counter lived in the host stack of the waiter only.
a = s.index("// OSCond: every signal wakes all waiters, as on Cafe OS\n")
b = s.index("HLE(coreinit, OSInitMutexEx)", a)
s = s[:a] + '''// OSCond: every signal wakes all waiters, as on Cafe OS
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
bool swap_threads_idle(std::string& why) {
    std::lock_guard<std::mutex> lk(g_threads_mutex);
    for (auto& [g, t] : g_threads)
        if (t->service && t->wait_kind != W_SERVICE) { why = "service thread " + threads::thread_name(t) + " waits in a callback"; return false; }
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

''' + s[b:]

# gx2_core.cpp: display lists that are being recorded (per host thread)
GX2 = (
    ('''static thread_local Recording t_rec;
''', '''static thread_local Recording t_rec;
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
    ('''    t_rec.start = t_rec.pos = arg(c, 0);
''', '''    t_rec_owner.add();
    t_rec.start = t_rec.pos = arg(c, 0);
'''),
)
sub('patch(R + "gx2/gx2_core.cpp",\n', 'patch(R + "gx2/gx2_core.cpp",\n' + "".join(tup(a, b) for a, b in GX2))
sub("HLE(gx2, GX2SetDefaultState) { set_default_state(); }\n", '''HLE(gx2, GX2SetDefaultState) { set_default_state(); }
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
''')

open(P, "w", encoding="utf-8", newline="\n").write(s)
print("save states added to", P)
