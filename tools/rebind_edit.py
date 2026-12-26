#!/usr/bin/env python3
"""Save states after a restart: the game's threads are found by what they do, not by their address (into patch_runtime.py)."""
import os
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "patch_runtime.py")
s = open(P, encoding="utf-8", newline="").read().replace("\r\n", "\n")
assert "swap_rebind" not in s, "already there"
def sub(old, new):
    global s
    assert s.count(old) == 1, "%d matches for %r" % (s.count(old), old[:80])
    s = s.replace(old, new)
def tup(a, b): return "      (r'''" + a + "''',\n       r'''" + b + "'''),\n"
subs = (
 ("    bool has_target = false;\n", "    bool has_target = false;\n    // the same wait under another address: a save state was loaded whose object lies elsewhere (swap_rebind)\n    uint32_t moved_from = 0, moved_to = 0;\n"),
 ("    HostThread* t = t_self;\n    while (!pred()) {\n", "    HostThread* t = t_self;\n    if (t) t->moved_to = 0;\n    while (!pred()) {\n"),
 ("            t->wait_obj = obj;\n            t->wst.store(kParked);\n        }\n        lk.unlock();\n        threads::block_begin();\n        lk.lock();\n",
  "            t->wait_obj = t->moved_to && t->moved_from == obj ? t->moved_to : obj;\n            t->wst.store(kParked);\n        }\n        lk.unlock();\n        threads::block_begin();\n        lk.lock();\n"),
 ("bool threads_ss_check(ss::Reader r, std::string& why) {\n", "static void swap_rebind(const std::vector<ThreadRec>& recs);  // below, with threads_ss_check\n[[maybe_unused]] static bool threads_ss_check_by_address(ss::Reader r, std::string& why) {\n"),
 ("    uint16_t next_id = (uint16_t)r.u32();\n", "    uint16_t next_id = (uint16_t)r.u32();\n    swap_rebind(recs);\n"),
)
head = 'patch(R + "threads.cpp",\n'
sub(head, head + "".join(tup(a, b) for a, b in subs))
sub("    park_wait(lk, s->cv, [&] { return sem_count(a) > 0; }, W_EVENT, a);\n    const int n = sem_count(a);\n",
    "    // the address from the register: a loaded save state may have another one\n    park_wait(lk, s->cv, [&] { return sem_count(arg(c, 0)) > 0; }, W_EVENT, arg(c, 0));\n    const uint32_t a = arg(c, 0);\n    const int n = sem_count(a);\n")
i = s.index("HLE(coreinit, OSWaitSemaphore) {"); j = s.index("    // the address from the register", i)
body = s[i:j]; assert body.count("    const uint32_t a = arg(c, 0);\n") == 1
s = s[:i] + body.replace("    const uint32_t a = arg(c, 0);\n", "") + s[j:]
NEW = r'''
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
    for (int i = 0; i < 512; i++) {
        const uint32_t na = ld32(a), nb = ss::snap_ld32(b);
        const bool ea = !na || na <= a || na - a > 0x100000, eb = !nb || nb <= b || nb - b > 0x100000;
        if (ea || eb) return ea != eb ? 0 : same ? 2 : 1;
        if (na - a != nb - b || ld32(na + 4) != ss::snap_ld32(nb + 4)) return 0;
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
'''
end = "    g_core_preempt[ht->core] = 1;  // the running thread looks at the queue again\n    ret(c, 1);\n}\n''')\n\n# ---- audio (audio_edit.py)"
sub(end, end.replace("}\n''')", "}\n" + NEW + "''')"))
sub("[[maybe_unused]] static bool threads_ss_check_by_address", "[[maybe_unused]] static bool threads_ss_check_by_address")
open(P, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
