// Cheats: no damage for the players' figures, and exhausted figures back on their feet.
//
// Health: CPhysicalEntity +324 (int). Only its virtual setHealth (vtable +3FC, 0234F054) writes it; damage of every
// kind ends there. While the cheat is on, a lower value for a player's own actor is not taken over. Hits still push
// the figure about, enemies and objects are not touched, and nothing stays behind in the game's memory.
//
// Exhausted figures: for every figure used since the level began the game keeps a CCharacterUsedToyData (vtable
// 100FD550, 1Ch bytes): +C its health as a fraction (0: exhausted, it cannot come back before the level ends),
// +14 how often it was resurrected. A SWAP Force figure has two, one for each half. They lie one after the other in one array; the present actor knows its own.
//
// Test aids: WWHD_CHEAT_LIFE=1; WWHD_LIFE_TEST=<frame>:<what>[,...] with what: hit<points>, revive, on, off, show
#include "life_cheat.h"

#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

#include "../runtime.h"
#include "portal.h"

extern "C" void f_0234F054(Cpu* __restrict c);  // CPhysicalEntity::setHealth(this, int)

namespace render { uint64_t frame_count(); }

namespace {
bool env_on(const char* name) {
    const char* e = getenv(name);
    return e && *e && *e != '0';
}
std::atomic<bool> g_on{env_on("WWHD_CHEAT_LIFE")};
std::atomic<bool> g_ask{false};
std::atomic<int> g_revived{-2};
std::atomic<uint32_t> g_actor[2] = {};  // the players' actors, 0: none

constexpr uint32_t kGetPlayerActor = 0x023271A4;  // (unused, player) -> actor or 0
constexpr uint32_t kUsedToyData = 0x022FD7AC;     // (actor, 2: whichever half) -> CUsedToyData or 0
constexpr uint32_t kSetHealth = 0x0234F054;
constexpr uint32_t kHealth = 0x324, kHealthMax = 0x328;
constexpr uint32_t kUsedVtable = 0x100FD550, kUsedSize = 0x1C, kFraction = 0xC;

bool ok(uint32_t p) { return p >= mem::kMem2Start && p < mem::kMem2End - 0x1000 && !(p & 3); }

void set_health(Cpu* c) {
    const uint32_t entity = c->r[3];
    if (g_on.load(std::memory_order_relaxed) && entity && (entity == g_actor[0].load(std::memory_order_relaxed) || entity == g_actor[1].load(std::memory_order_relaxed))) {
        const int now = (int)ld32(entity + kHealth);
        if (now > 0 && (int)c->r[4] < now) c->r[4] = (uint32_t)now;
    }
    f_0234F054(c);
}

// the records of all figures used in this level, from the one of the present figure
std::vector<uint32_t> used_figures(Cpu* c) {
    std::vector<uint32_t> v;
    uint32_t at = 0;
    for (auto& a : g_actor)
        if (!at && a) at = guest_call(c, kUsedToyData, {a, 2});
    if (!ok(at) || ld32(at) != kUsedVtable) return v;
    for (int i = 0; i < 1024 && ok(at - kUsedSize) && ld32(at - kUsedSize) == kUsedVtable; i++) at -= kUsedSize;
    for (int i = 0; i < 2048 && ok(at) && ld32(at) == kUsedVtable; i++, at += kUsedSize) v.push_back(at);
    return v;
}

// The figure that lies there exhausted is looked at again only when it comes to the portal anew: it is taken off and
// put back a moment later.
std::vector<const portal::Figure*> g_back;
int g_back_in = 0;  // frames
void lift_exhausted() {
    bool down = false;
    for (auto& a : g_actor) down |= a && (int)ld32(a + kHealth) <= 0;
    if (!down || g_back_in) return;
    g_back.clear();
    for (const portal::Placed& p : portal::placed()) {
        const portal::Figure* f = portal::is_accessory(p.id) ? nullptr : portal::find(p.id, p.variant);
        if (!f) continue;
        g_back.push_back(f);
        portal::remove(p.slot);
    }
    if (!g_back.empty()) g_back_in = 45;
}

int revive(Cpu* c) {
    const std::vector<uint32_t> all = used_figures(c);
    if (all.empty()) return -1;
    int n = 0;
    for (uint32_t p : all)
        if (!(ldf32(p + kFraction) > 0)) {
            stf32(p + kFraction, 1.0f);
            n++;
        }
    LOG("[life] %d of %d figures were exhausted", n, (int)all.size());
    return n;
}

void test(Cpu* c) {
    struct Step { unsigned long long at; char what[16]; };
    static std::vector<Step> steps = [] {
        std::vector<Step> v;
        Step s{};
        int n;
        for (const char* e = getenv("WWHD_LIFE_TEST"); e && sscanf(e, "%llu:%15[a-z0-9]%n", &s.at, s.what, &n) == 2;) {
            v.push_back(s);
            e += n;
            if (*e++ != ',') break;
        }
        return v;
    }();
    if (steps.empty() || render::frame_count() < steps.front().at) return;
    const Step s = steps.front();
    steps.erase(steps.begin());
    const uint32_t a = g_actor[0];
    int points = 0;
    if (!strcmp(s.what, "on")) g_on = true;
    else if (!strcmp(s.what, "off")) g_on = false;
    else if (!strcmp(s.what, "revive")) g_ask = true;
    else if (sscanf(s.what, "hit%d", &points) == 1 && a) {
        // the scripts' damage(target, attacker, points, attack, -, -), with both as script values on the guest's stack
        c->r[1] -= 0x100;
        const uint32_t v = c->r[1] + 0x40;
        memset(mem::ptr(v), 0, 0x80);
        const uint32_t target = guest_call(c, 0x028F9C10, {v, a}), nobody = guest_call(c, 0x028F9C10, {v + 0x20, 0});
        guest_call(c, 0x02501928, {target, nobody, (uint32_t)points, 0, 0, 0});
        c->r[1] += 0x100;
    }
    const uint32_t used = a ? guest_call(c, kUsedToyData, {a, 2}) : 0;
    LOG("[life] test %s: actor %08X health %d of %d, its record %g", s.what, a, a ? (int)ld32(a + kHealth) : 0, a ? (int)ld32(a + kHealthMax) : 0, ok(used) ? ldf32(used + kFraction) : -1.0);
    if (!strcmp(s.what, "show"))
        for (uint32_t p : used_figures(c))
            LOG("[life]   %08X: %08X %08X %g %08X %08X %08X", p, ld32(p + 4), ld32(p + 8), ldf32(p + 0xC), ld32(p + 0x10), ld32(p + 0x14), ld32(p + 0x18));
}
}  // namespace

namespace life_cheat {
bool invincible() { return g_on; }
void set_invincible(bool v) { g_on = v; }
void revive_all() { g_ask = true; }
int revived() { return g_revived; }
}  // namespace life_cheat

void life_cheat_init() { dispatch::set(kSetHealth, set_health); }

void life_cheat_frame(Cpu* c) {
    const Cpu saved = *c;
    for (uint32_t i = 0; i < 2; i++) {
        const uint32_t a = guest_call(c, kGetPlayerActor, {0, i});
        g_actor[i] = ok(a) ? a : 0;
    }
    if (g_ask.exchange(false)) {
        g_revived = revive(c);
        if (g_revived > 0) lift_exhausted();
    }
    if (g_back_in && !--g_back_in) {
        portal::place(g_back, false);
        g_back.clear();
    }
    test(c);
    const uint32_t core = c->core;
    *c = saved;
    c->core = core;
}
