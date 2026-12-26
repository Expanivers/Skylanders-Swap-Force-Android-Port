// Cheat: SWAP zones with any figure. The matching bottom half is put on the emulated portal by itself.
//
// A zone starts on a pad in the level (scripts Scripts.TurboZoneComponent and TurboFlyerComponent, ... in
// common.vvl). The pad can be used if CTurboZoneInteractionRestriction::canInteract (023E2884) says so: the
// character must be a SWAP Force one whose bottom half has the pad's type. That check is not just a lock: the zone
// steers the character through states of the bottom half's own behaviour graph (Legs_Aviator.pak has
// turbofly_behavior.hkb, Legs_Pirate.pak turboclimb_behavior.hkb and so on, each with its animations). Other
// characters and other bottom halves do not have them, so opening the pad alone would leave the player in a zone
// that cannot be played.
//
// So, while the player stands on a pad with the wrong figure:
//   SWAP Force figure: only the bottom half is changed, the top half stays
//   any other figure:  a whole SWAP Force figure of that type stands in for it
// The original comes back when the player has left the pad, or the zone and then the pad. The game sees nothing but
// figures being changed on the portal. During a zone it wants the figure to stay (CMagicMoment, number of required
// toys): nothing is changed then.
//
// <save dir>/portal/zone_original.txt has the lines of active.txt from before. It exists only while a substitute
// stands on the portal; if it is still there at the start, the game ended in between and it becomes active.txt.
#include "zone_cheat.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <vector>

#include "../runtime.h"
#include "../savestate.h"
#include "dialog_skip.h"
#include "portal.h"

extern "C" void f_023E2884(Cpu* __restrict c);  // CTurboZoneInteractionRestriction::canInteract(this, interaction, actor, -)

namespace {
bool env_on(const char* name) {
    const char* e = getenv(name);
    return e && *e && *e != '0';
}
std::atomic<bool> g_on{env_on("WWHD_CHEAT_ZONES")};

// guest functions and offsets
constexpr uint32_t kGetPlayerActor = 0x023271A4;  // (unused, player) -> actor or 0
constexpr uint32_t kDerefHandle = 0x027EDD34;     // (address of a handle) -> object
constexpr uint32_t kMagicMomentSda = 0x7448;      // [r13 - 7448]: CMagicMoment, 0 before its first use
constexpr uint32_t kRequiredToys = 0x180;         // CMagicMoment: > 0 while a zone runs
constexpr uint32_t kRestrictionType = 0x0C;       // CTurboZoneInteractionRestriction: EShapeshifterTurboType
constexpr uint32_t kData = 0x0C, kEntity = 0x10;  // CInteraction
constexpr uint32_t kPromptDistance = 0x3C;        // CInteractionData, float
constexpr uint32_t kPosition = 0x28;              // CEntity, 3 floats

// EShapeshifterTurboType; the bottom halves of each type (toydata.pak: _turboType of legs_*_toydata.igx)
struct Type { const char* name; uint16_t bottom[2]; };
constexpr Type kTypes[] = {
    {"none", {0, 0}},
    {"sneak", {1009, 1006}},     // Trap Shadow, Stink Bomb
    {"rocket", {1000, 1004}},    // Boom Jet, Blast Zone
    {"speed", {1014, 1010}},     // Freeze Blade, Magna Charge
    {"dig", {1007, 1002}},       // Grilla Drilla, Rubble Rouser
    {"teleport", {1008, 1012}},  // Hoot Loop, Night Shift
    {"bounce", {1013, 1005}},    // Rattle Shake, Fire Kraken
    {"spin", {1001, 1003}},      // Free Ranger, Doom Stone
    {"climb", {1015, 1011}},     // Wash Buckler, Spy Rise
};
constexpr uint32_t kTypeCount = sizeof kTypes / sizeof *kTypes;

double now() {
    return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
}
bool readable(uint32_t p, uint32_t size) {
    return (p >= mem::kMem2Start && p < mem::kMem2End - size) || (p >= mem::kRuntimeStart && p < mem::kRuntimeEnd - size);
}

// ---- the pad the player stands at (from canInteract, which the game asks every frame near a pad) ----
struct Pad {
    uint32_t type = 0;
    bool fits = false;    // the present figure can use it
    double since = -1e9;  // at this pad with this answer without a break
    double seen = -1e9;
} g_pad;

uint32_t deref(Cpu* c, uint32_t at) {
    const uint32_t handle = ld32(at);
    if (!readable(handle, 0x18)) return 0;
    return ld32(handle) & 0x3000000 ? guest_call(c, kDerefHandle, {at}) : ld32(handle + 0x14);
}

void can_interact(Cpu* c) {
    const uint32_t restriction = c->r[3], interaction = c->r[4], actor = c->r[5];
    f_023E2884(c);
    if (!g_on.load(std::memory_order_relaxed)) return;
    const bool fits = (c->r[3] & 0xFF) != 0;
    const uint32_t type = ld32(restriction + kRestrictionType);
    if (!type || type >= kTypeCount || !readable(actor, 0x40) || !readable(interaction, 0x54)) return;
    const Cpu after = *c;
    const uint32_t entity = deref(c, interaction + kEntity), data = ld32(interaction + kData);
    const uint32_t core = c->core;
    *c = after;
    c->core = core;
    if (!readable(entity, 0x40) || !readable(data, 0x80)) return;
    double d2 = 0;
    for (uint32_t i = 0; i < 12; i += 4) {
        const double d = ldf32(entity + kPosition + i) - ldf32(actor + kPosition + i);
        d2 += d * d;
    }
    double reach = ldf32(data + kPromptDistance);
    if (!(reach >= 50 && reach <= 1000)) reach = 250;
    if (!(d2 <= (reach + 50) * (reach + 50))) return;
    const double t = now();
    if (type != g_pad.type || fits != g_pad.fits || t > g_pad.seen + 0.3) {
        g_pad.type = type;
        g_pad.fits = fits;
        g_pad.since = t;
        LOG("[zone] at a %s pad, distance %.0f (prompt %.0f): the figure %s", kTypes[type].name, std::sqrt(d2), reach,
            fits ? "fits" : "does not fit");
    }
    g_pad.seen = t;
}

// ---- figures ----
using Keys = std::vector<uint32_t>;  // portal::key, sorted; without accessories
struct Substitute {
    bool on = false;
    Keys original, standing;
    double placed = 0;
    bool worked = false;  // the pad has accepted it
} g_sub;
bool g_blocked = false;  // the substitute did not help at this pad: wait until the player has left it

std::string file(const char* name) { return config::save_dir + "/portal/" + name; }
constexpr const char* kBackup = "zone_original.txt";

Keys characters() {
    Keys v;
    for (const portal::Placed& p : portal::placed())
        if (!portal::is_accessory(p.id)) v.push_back(portal::key(p.id, p.variant));
    std::sort(v.begin(), v.end());
    return v;
}
const portal::Figure* figure(uint32_t key) { return portal::find((uint16_t)(key >> 16), (uint16_t)key); }
std::vector<const portal::Figure*> figures(const Keys& keys) {
    std::vector<const portal::Figure*> v;
    for (uint32_t k : keys)
        if (const portal::Figure* f = figure(k)) v.push_back(f);
    return v;
}
std::string names(const Keys& keys) {
    std::string s;
    for (const portal::Figure* f : figures(keys))
        s += (s.empty() ? "" : " + ") + std::string(f->name) + (f->kind == portal::kTop ? " (Top)" : f->kind == portal::kBottom ? " (Bottom)" : "");
    return s.empty() ? "nothing" : s;
}

bool write_backup(const std::vector<std::string>& lines) {
    FILE* f = fopen(file(kBackup).c_str(), "wb");
    if (!f) return false;
    bool good = true;
    for (const std::string& s : lines) good &= fprintf(f, "%s\n", s.c_str()) > 0;
    return (fclose(f) == 0) && good;
}
void remove_backup() {
    std::error_code ec;
    std::filesystem::remove(file(kBackup), ec);
}
std::string sky(const portal::Figure& f) {  // as portal.cpp names the tag images
    return std::string(f.name) + (f.kind == portal::kTop ? " (Top)" : f.kind == portal::kBottom ? " (Bottom)" : "") + ".sky";
}

// of the two bottom halves of a type rather one the user has already played with
const portal::Figure* bottom_for(uint32_t type) {
    std::error_code ec;
    for (uint16_t id : kTypes[type].bottom)
        if (const portal::Figure* f = portal::find(id, 0x2000))
            if (std::filesystem::exists(file(sky(*f).c_str()), ec)) return f;
    return portal::find(kTypes[type].bottom[0], 0x2000);
}

void substitute(uint32_t type) {
    const Keys original = characters();
    const portal::Figure* bottom = bottom_for(type);
    const portal::Figure *top = nullptr, *old_bottom = nullptr, *whole = nullptr;
    for (uint32_t k : original) {
        const portal::Figure* f = figure(k);
        if (!f) continue;
        if (f->kind == portal::kTop && !top) top = f;
        else if (f->kind == portal::kBottom && !old_bottom) old_bottom = f;
        else if (f->kind == portal::kCharacter && !whole) whole = f;
    }
    const bool swap_force = original.size() == 2 && top && old_bottom, other = original.size() == 1 && whole;
    if (!bottom || (!swap_force && !other)) {
        LOG("[zone] nothing changed: on the portal is %s (one character is needed)", names(original).c_str());
        g_blocked = true;
        return;
    }
    if (other) top = portal::find((uint16_t)(bottom->id + 1000), 0x2000);  // the top half of the same figure
    if (!top) { g_blocked = true; return; }

    std::vector<std::string> lines;
    for (const portal::Placed& p : portal::placed()) lines.push_back(p.name + ".sky");
    if (!write_backup(lines)) {
        LOG("[zone] nothing changed: cannot write %s", file(kBackup).c_str());
        g_blocked = true;
        return;
    }
    g_sub = {};
    g_sub.on = true;
    g_sub.original = original;
    g_sub.standing = {portal::key(*top), portal::key(*bottom)};
    std::sort(g_sub.standing.begin(), g_sub.standing.end());
    g_sub.placed = now();
    LOG("[zone] %s pad: %s -> %s", kTypes[type].name, names(original).c_str(), names(g_sub.standing).c_str());
    portal::place({top, bottom}, true);
}

void restore(const char* why) {
    LOG("[zone] %s: %s comes back", why, names(g_sub.original).c_str());
    portal::place(figures(g_sub.original), true);
    remove_backup();
    g_sub = {};
}

// ---- once per frame ----
void step(Cpu* c) {
    static int zone = 0;            // required toys
    static double zone_end = -1e9;
    static double no_actor = -1;    // since when there is no character

    const double t = now();
    const bool on = g_on.load(std::memory_order_relaxed);
    const uint32_t moment = ld32(c->r[13] - kMagicMomentSda);
    const int toys = readable(moment, 0x190) ? (int)ld32(moment + kRequiredToys) : 0;
    if ((toys > 0) != (zone > 0)) {
        LOG("[zone] zone %s", toys > 0 ? "begins" : "has ended");
        if (toys <= 0) zone_end = t;
    }
    zone = toys;
    if (zone > 0) return;

    const bool at_pad = t <= g_pad.seen + 0.3;
    if (g_blocked && t > g_pad.seen + 3) g_blocked = false;

    if (!g_sub.on) {
        if (!on || g_blocked || !at_pad || g_pad.fits || t < g_pad.since + 0.8) return;  // may be just passing by
        if (dialog_skip::active()) return;
        if (guest_call(c, kGetPlayerActor, {0, 0}) && guest_call(c, kGetPlayerActor, {0, 1})) {
            LOG("[zone] nothing changed: two players");
            g_blocked = true;
            return;
        }
        substitute(g_pad.type);
        return;
    }

    // the user has put something else on the portal meanwhile: that is what counts now
    if (characters() != g_sub.standing) {
        LOG("[zone] the figures were changed by hand, nothing comes back");
        remove_backup();
        g_sub = {};
        return;
    }
    if (at_pad && g_pad.fits && g_pad.since > g_sub.placed && !g_sub.worked) {
        g_sub.worked = true;
        LOG("[zone] the pad is ready after %.1f s", t - g_sub.placed);
    }
    if (!on) {
        restore("cheat off");
        return;
    }
    const bool actor = guest_call(c, kGetPlayerActor, {0, 0}) || guest_call(c, kGetPlayerActor, {0, 1});
    if (actor) no_actor = -1;
    else if (no_actor < 0) no_actor = t;
    if (!g_sub.worked) {  // the change takes the game a few seconds
        if (t < g_sub.placed + 12) return;
        if (at_pad) {
            g_blocked = true;
            restore("the pad does not accept the substitute");
        } else {
            restore("the player has left the pad");
        }
        return;
    }
    if (t < g_pad.seen + 2 || t < zone_end + 3 || dialog_skip::active()) return;
    if (!actor && t < no_actor + 20) return;  // loading
    restore(zone_end > g_sub.placed ? "after the zone" : "the player has left the pad");
}
}  // namespace

namespace zone_cheat {
bool enabled() { return g_on.load(std::memory_order_relaxed); }
void set_enabled(bool on) {
    if (g_on.exchange(on) != on) LOG("[zone] cheat %s", on ? "on" : "off");
}

// called while the guest is frozen
void ss_save(ss::Writer& w) {
    w.u8(g_sub.on);
    for (const Keys* k : {&g_sub.original, &g_sub.standing}) {
        w.u32((uint32_t)k->size());
        for (uint32_t v : *k) w.u32(v);
    }
}
void ss_reset() {
    g_sub = {};
    g_pad = {};
    g_blocked = false;
    remove_backup();
}
void ss_load(ss::Reader& r) {
    Substitute s;
    s.on = r.u8() != 0;
    for (Keys* k : {&s.original, &s.standing})
        for (uint32_t n = r.u32(); n && r.ok; n--) k->push_back(r.u32());
    ss_reset();
    if (!r.ok || !s.on || figures(s.original).empty()) return;
    std::vector<std::string> lines;
    for (const portal::Figure* f : figures(s.original)) lines.push_back(sky(*f));
    for (const portal::Placed& p : portal::placed())
        if (portal::is_accessory(p.id)) lines.push_back(p.name + ".sky");
    write_backup(lines);
    s.placed = now();
    s.worked = true;
    g_sub = s;
}
}  // namespace zone_cheat

void zone_cheat_init() {
    dispatch::set(0x023E2884, can_interact);
    std::error_code ec;
    if (std::filesystem::exists(file(kBackup), ec)) {
        std::filesystem::copy_file(file(kBackup), file("active.txt"), std::filesystem::copy_options::overwrite_existing, ec);
        if (ec) {
            LOG("[zone] cannot bring the original figure back: %s", ec.message().c_str());
        } else {
            LOG("[zone] the game ended during a SWAP zone: the original figure is back on the portal");
            remove_backup();
        }
    }
    if (g_on) LOG("[zone] cheat on");
}

void zone_cheat_frame(Cpu* c) {
    if (!g_on.load(std::memory_order_relaxed) && !g_sub.on) return;
    const Cpu saved = *c;
    step(c);
    const uint32_t core = c->core;
    *c = saved;
    c->core = core;
}
