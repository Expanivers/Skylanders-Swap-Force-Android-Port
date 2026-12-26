// Cheat: elemental gates open for any Skylander.
//
// The decision is made by a C# script (gamestartup.pak, scripts/common.vvl) that the game interprets:
//   float Scripts.ElementalLock.GetClosestCorrectElementDistance(ElementalLockInfo info)
//     foreach player: if (info.RequiresGiant && !player.IsGiant()) continue;
//                     if (player.GetPrimaryElement() != info.Element &&
//                         player.GetSecondaryElement() != info.Element) continue;
//                     closest = min(closest, distance to the gate)
// ElementalLock.OnUpdate calls it every frame, for each half of a dual gate; everything after it (approach
// animation, unlocking when touched, zone behind the gate) only knows that distance.
//
// Each method object owns a copy of its bytecode. The cheat replaces two "ldarg.1, ldfld X" in that copy:
//   info.RequiresGiant -> ldc.0 (false);  info.Element -> dup (the element is compared with itself)
// The interpreter itself rewrites ldfld (7B token -> F0 resolved field) and ldloc opcodes when they run
// first, so those are not compared; putting the original ldfld back is always valid.
// The place is found from the two native functions the method calls (nobody else in the scripts calls
// GetPrimaryElement): their frame links to the frame of the calling method. Nothing is cached, so save
// states and reloaded scripts are no problem.
#include "gate_cheat.h"

#include <atomic>
#include <cstdlib>
#include <cstring>
#include <vector>

#include "../runtime.h"

// native side of the script bindings: r3 = its frame, r4 = script thread, r5 = result value
extern "C" void f_0201BAB0(Cpu* __restrict c);  // CActor.isGiant_Internal
extern "C" void f_0201C0A8(Cpu* __restrict c);  // CActor.getPrimaryElement_Internal

namespace render { uint64_t frame_count(); }

namespace {
bool env_on() {
    const char* e = getenv("WWHD_CHEAT_GATES");
    return e && *e && *e != '0';
}
std::atomic<bool> g_on{env_on()};

constexpr uint32_t kSize = 118, kGiantAt = 28, kElementAt = 50, kPatch = 6;
// GetClosestCorrectElementDistance as in the file
constexpr uint8_t kCode[kSize] = {
    0x02, 0x28, 0x00, 0x00, 0x09, 0xc8, 0x7b, 0x00, 0x00, 0x05, 0x74, 0x0a, 0x28, 0x00, 0x00, 0x00, 0xe7,
    0x0d, 0x16, 0x13, 0x04, 0x2b, 0x56, 0x09, 0x11, 0x04, 0x9a, 0x0b, 0x03, 0x7b, 0x00, 0x00, 0x05, 0xac,
    0x2c, 0x08, 0x07, 0x28, 0x00, 0x00, 0x06, 0x9b, 0x2c, 0x3b, 0x07, 0x28, 0x00, 0x00, 0x07, 0xed, 0x03,
    0x7b, 0x00, 0x00, 0x05, 0x71, 0x2e, 0x0e, 0x07, 0x28, 0x00, 0x00, 0x07, 0xef, 0x03, 0x7b, 0x00, 0x00,
    0x05, 0x71, 0x33, 0x1f, 0x07, 0x28, 0x00, 0x00, 0x00, 0x4d, 0x02, 0x7b, 0x00, 0x00, 0x05, 0x5f, 0x28,
    0x00, 0x00, 0x00, 0x4d, 0x28, 0x00, 0x00, 0x06, 0x05, 0x0c, 0x06, 0x08, 0x28, 0x00, 0x00, 0x05, 0x33,
    0x0a, 0x11, 0x04, 0x17, 0x58, 0x13, 0x04, 0x11, 0x04, 0x09, 0x8e, 0x69, 0x32, 0xa3, 0x06, 0x2a};
constexpr uint8_t kGiantPatch[kPatch] = {0x16, 0, 0, 0, 0, 0};    // ldc.0, nops
constexpr uint8_t kElementPatch[kPatch] = {0x25, 0, 0, 0, 0, 0};  // dup, nops
constexpr uint8_t kLdarg1 = 0x03, kLdfld = 0x7b, kLdfldResolved = 0xf0;

struct Range { uint8_t at, size; };
constexpr Range kIgnore[] = {  // ldfld with operand, ldloc opcodes, the two patched places
    {6, 5}, {23, 1}, {24, 1}, {kGiantAt, kPatch}, {36, 1}, {44, 1}, {kElementAt, kPatch}, {58, 1}, {65, 5}, {72, 1},
    {79, 5}, {95, 1}, {96, 1}, {103, 1}, {109, 1}, {111, 1}, {116, 1}};

bool readable(uint32_t p, uint32_t size) {
    return (p >= mem::kMem2Start && p < mem::kMem2End - size) || (p >= mem::kRuntimeStart && p < mem::kRuntimeEnd - size);
}
bool original(const uint8_t* p) { return p[0] == kLdarg1 && (p[1] == kLdfld || p[1] == kLdfldResolved); }

bool is_the_method(uint32_t code) {
    const uint8_t* p = mem::ptr(code);
    uint32_t at = 0;
    for (const Range& r : kIgnore) {
        if (memcmp(p + at, kCode + at, r.at - at)) return false;
        at = r.at + r.size;
    }
    if (memcmp(p + at, kCode + at, kSize - at)) return false;
    return (original(p + kGiantAt) || !memcmp(p + kGiantAt, kGiantPatch, kPatch)) &&
           (original(p + kElementAt) || !memcmp(p + kElementAt, kElementPatch, kPatch));
}

// frame: +4 calling frame, +8 method, +C arguments (18h bytes each); method: +2C code size, +34 code
struct Caller { uint32_t frame = 0, code = 0; };
Caller find_caller(uint32_t frame) {
    for (int i = 0; i < 3; i++) {
        if (!readable(frame, 0x24)) break;
        frame = ld32(frame + 4);
        if (!readable(frame, 0x24)) break;
        const uint32_t method = ld32(frame + 8);
        if (!readable(method, 0x44) || ld32(method + 0x2C) != kSize) continue;
        const uint32_t code = ld32(method + 0x34);
        if (readable(code, kSize) && is_the_method(code)) return {frame, code};
    }
    return {};
}

void set_place(uint32_t code, uint32_t at, const uint8_t* patch, bool on) {
    uint8_t* p = mem::ptr(code + at);
    if (on && original(p)) memcpy(p, patch, kPatch);
    else if (!on && !original(p)) memcpy(p, kCode + at, kPatch);
}

int g_logged = 0;

// info.Element, from the ldfld at `at` once the interpreter has resolved it (field: +10 offset)
bool needed_element(const Caller& f, uint32_t at, uint32_t& element) {
    static uint32_t offset = 0;
    if (ld8(f.code + at) == kLdarg1 && ld8(f.code + at + 1) == kLdfldResolved) {
        uint32_t field;
        memcpy(&field, mem::ptr(f.code + at + 2), 4);
        field = __builtin_bswap32(field);
        if (readable(field, 0x48)) offset = ld16(field + 0x10);
    }
    const uint32_t args = ld32(f.frame + 0xC);
    const uint32_t info = readable(args, 0x30) ? ld32(args + 0x18) : 0;
    if (!offset || !readable(info, offset + 4)) return false;
    element = ld32(info + offset);
    return true;
}

void is_giant(Cpu* c) {
    const uint32_t frame = c->r[3], result = c->r[5];
    f_0201BAB0(c);
    const Caller f = find_caller(frame);
    if (!f.code) return;
    const bool on = g_on.load(std::memory_order_relaxed);
    static int last = -1;
    const int now = (ld32(result) ? 1 : 0) | (on ? 2 : 0);
    if (now != last && g_logged < 20) {
        last = now;
        g_logged++;
        LOG("[gate] giant lock: player is %s, cheat %s", now & 1 ? "a giant" : "no giant", on ? "on (no longer asked)" : "off");
    }
    set_place(f.code, kGiantAt, kGiantPatch, on);  // used from the next check (next frame) on
}

void primary_element(Cpu* c) {
    const uint32_t frame = c->r[3], result = c->r[5];
    f_0201C0A8(c);
    const Caller f = find_caller(frame);
    if (!f.code) {
        static bool told = false;
        if (!told) LOG("[gate] GetPrimaryElement: caller not recognised, the gate cheat has no effect there");
        told = true;
        return;
    }
    const bool on = g_on.load(std::memory_order_relaxed);
    // the very first check runs unchanged: it resolves the field, which tells us the element for the log
    const bool first = ld8(f.code + kElementAt) == kLdarg1 && ld8(f.code + kElementAt + 1) == kLdfld;
    uint32_t needed = 0;
    const bool known = needed_element(f, kElementAt, needed);
    if (g_logged < 20 && !first) {
        static uint64_t last = ~0ull;
        const uint32_t has = ld32(result);
        const uint64_t now = (uint64_t)needed << 32 | (has & 0xFFFF) << 1 | (on ? 1 : 0);
        if (now != last) {
            last = now;
            g_logged++;
            LOG("[gate] lock needs element %d%s, player's primary element %d, cheat %s: %s", (int)needed, known ? "" : " (?)",
                (int)has, on ? "on" : "off",
                on ? "passes" : known && has == needed ? "passes" : "passes only if the secondary element fits");
        }
    }
    set_place(f.code, kGiantAt, kGiantPatch, on);
    // the script continues exactly at this place: it already counts for this check
    if (!first) set_place(f.code, kElementAt, kElementPatch, on);
}
}  // namespace

namespace gate_cheat {
bool enabled() { return g_on.load(std::memory_order_relaxed); }
void set_enabled(bool on) {
    if (g_on.exchange(on) != on) LOG("[gate] cheat %s", on ? "on" : "off");
}
}  // namespace gate_cheat

void gate_cheat_init() {
    dispatch::set(0x0201BAB0, is_giant);
    dispatch::set(0x0201C0A8, primary_element);
    if (gate_cheat::enabled()) LOG("[gate] cheat on");
}

// ---- test aids: warp and position log ----
// The scripts' instant teleporter (TeleportHelper.Teleport) does the same: entity.TeleportOrigin(position),
// then CCameraSystem.Reset(null). TeleportOrigin is virtual; it sets the position and sends OnTeleport, which
// the entity's components (physics, followers) handle.
namespace {
constexpr uint32_t kGetPlayerActor = 0x023271A4;   // (unused, player) -> actor or 0
constexpr uint32_t kTeleportActor = 0x0234BFF0;   // the same for characters, moves their physics too
constexpr uint32_t kTeleportOrigin = 0x02327A80;   // CEntity (entity, address of 3 floats)
constexpr uint32_t kTeleportSlot = 0x214;          // its place in the vtable
constexpr uint32_t kCameraReset = 0x023C62F0;      // (0 or an object for the cameras to start from)
constexpr uint32_t kPosition = 0x28;               // CEntity: 3 floats

struct Warp { uint64_t frame; float x, y, z; };
std::vector<Warp> parse_warps() {
    std::vector<Warp> v;
    const char* p = getenv("WWHD_TEST_WARP");
    while (p && *p) {
        unsigned long long frame;
        Warp w{};
        if (sscanf(p, "%llu:%f,%f,%f", &frame, &w.x, &w.y, &w.z) != 4) {
            LOG("[gate] warp: cannot read \"%s\"", p);
            break;
        }
        w.frame = frame;
        v.push_back(w);
        p = strchr(p, '%');
        if (p) p++;
    }
    return v;
}

void log_position(const char* what, uint32_t actor) {
    LOG("[gate] %s frame %llu: player at %.0f, %.0f, %.0f", what, (unsigned long long)render::frame_count(),
        ldf32(actor + kPosition), ldf32(actor + kPosition + 4), ldf32(actor + kPosition + 8));
}

void test_step(Cpu* c, std::vector<Warp>& warps, int log_every) {
    static size_t next = 0;
    static uint32_t last_actor = 0;
    static int present = 0;
    static uint64_t next_look = 0, follow = 0;  // follow: frame of the next look after a warp (0: none)
    static int follows = 0;
    const uint64_t frame = render::frame_count();
    const bool look = log_every > 0 && frame >= next_look;
    if (!look && next >= warps.size() && !follow) return;

    const uint32_t actor = guest_call(c, kGetPlayerActor, {0, 0});
    if (actor != last_actor) present = 0;
    last_actor = actor;
    if (!readable(actor, 0x200)) return;
    present++;
    if (look) {
        next_look = frame + log_every;
        log_position("position", actor);
    }
    if (follow && frame >= follow) {
        log_position("warp, afterwards,", actor);
        follow = ++follows < 2 ? frame + 90 : 0;
    }

    if (next >= warps.size() || frame < warps[next].frame || present < 30) return;
    const Warp& w = warps[next++];
    const uint32_t vtable = ld32(actor);
    const uint32_t teleport = readable(vtable, kTeleportSlot + 4) ? ld32(vtable + kTeleportSlot) : 0;
    if (teleport != kTeleportOrigin && teleport != kTeleportActor) {
        LOG("[gate] warp: unexpected teleport function %08X (actor %08X, vtable %08X), not used", teleport, actor, vtable);
        return;
    }
    log_position("warp from", actor);
    // the position lives on the guest stack below the frame the calls use
    const uint32_t at = (c->r[1] - 0x100) & ~0xFu;
    stf32(at, w.x);
    stf32(at + 4, w.y);
    stf32(at + 8, w.z);
    c->r[1] = at - 0x40;
    guest_call(c, teleport, {actor, at});
    if (getenv("WWHD_TEST_WARP_CAMERA")) guest_call(c, kCameraReset, {0});  // otherwise it follows by itself
    follow = frame + 30;
    follows = 0;
    log_position("warp to", actor);
}
}  // namespace

void gate_cheat_frame(Cpu* c) {
    static std::vector<Warp> warps = parse_warps();
    static const int log_every = getenv("WWHD_TEST_POS") ? atoi(getenv("WWHD_TEST_POS")) : 0;
    if (warps.empty() && log_every <= 0) return;
    const Cpu saved = *c;
    test_step(c, warps, log_every);
    const uint32_t core = c->core;
    *c = saved;
    c->core = core;
}
