"""One-off: threads may run on every core of their affinity mask, as on Cafe OS."""
P = "C:/SwapPort/tools/patch_runtime.py"
t = open(P, encoding="utf-8").read()
a = 'patch(R + "threads.cpp", append=r\'\'\'\n'
assert t.count(a) == 1
if "pick_core" not in t:
    t = t.replace(a, r'''# Cafe OS runs a thread on any core of its affinity mask. The upstream runtime bound it to one, which
# deadlocks here: the main thread spins on a lock whose holder, a lower priority physics thread, waits
# for the same core although it may use another.
patch(R + "threads.cpp",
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
            k.cv.wait_for(lk, std::chrono::seconds(2));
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
      append=r''' + "'''\n")
    open(P, "w", encoding="utf-8", newline="\n").write(t)
print("ok")
