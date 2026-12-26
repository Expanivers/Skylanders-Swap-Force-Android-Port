// The editor behind figure_edit.h. It uses the functions the game's own shop and scripts use, so the change is
// shown, checked and written to the figure's tag as if it had been earned.
//
// The game keeps a figure's values in the player state (CPlayerState, [[r13-73F8]+10]): per player an array of
// 0x20 byte entries (value, +10 its type or 0), index = EPlayerStateKey. Setting an entry through its setters
// marks the toy object as changed; the toy manager then writes the tag blocks to the portal.
//
// WWHD_TEST_EDIT=<TV frame>:<command>[;...]   commands: money=N level=N hero=N own=INDEX disown=INDEX
//                                             path=PART,PATH unlock hat=ID (0: none); without commands: only log the state
#include "figure_edit.h"

#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <mutex>

#include "../overlay/lang.h"
#include "../runtime.h"
#include "portal.h"

namespace render { uint64_t frame_count(); }

namespace {
using namespace figure_edit;
using lang::tr;

// guest functions
constexpr uint32_t kGetPlayerActor = 0x023271A4;   // (unused, player) -> actor or 0
constexpr uint32_t kFindComponent = 0x0232173C;    // (entity, class) -> component or 0
constexpr uint32_t kIsOfClass = 0x02802C28;        // (object, class) -> bool
constexpr uint32_t kDerefHandle = 0x027EDD34;      // (address of a handle) -> object
constexpr uint32_t kSetInt = 0x0232ADF4;           // (player state, key, player, value, write type)
constexpr uint32_t kSetFloat = 0x02356AF8;         // (player state, key, player, write type; f1 value, f2 maximum)
constexpr uint32_t kForceToLevel = 0x023E9AA8;     // (CCharacterProgressionComponent, level)
constexpr uint32_t kOwnUpgrade = 0x0237B060;       // (CSkillUpgrade, entity)
constexpr uint32_t kDisownUpgrade = 0x0237B310;    // (CSkillUpgrade, entity)
constexpr uint32_t kSelectPath = 0x023877B8;       // (CSkillsUpgradeComponent, 0 or 1)
constexpr uint32_t kWowPowAvailable = 0x023892D8;  // (CSkillUpgradeWowpow, entity) -> bool
constexpr uint32_t kWowPowOwned = 0x0238B200;      // virtual isUpgradeOwned of CSkillUpgradeWowpow (vtable +84)
constexpr uint32_t kToyOfKey = 0x024BBC18;         // (toy manager, key, player) -> toy whose tag has been read, or 0
constexpr uint32_t kSaveToy = 0x024BBD38;          // (key, player): write this toy's tag soon

constexpr uint32_t kHatSystem = 0x02109248;        // () -> CHatSystem
constexpr uint32_t kEquipHat = 0x02330810;         // (hat system, player, CHatCollectibleTracker, 1: counts for accolades, 1: spoken comment)
constexpr uint32_t kUnequipHat = 0x0232AE90;       // (hat system, player, 1: also in the player state)

constexpr uint32_t kClassSkills = 0x105F1C38;  // the class object of CSkillsUpgradeComponent is stored here
constexpr uint32_t kLevelReady = 0x103D81FC;   // the level singleton (103D8460) has been constructed

// EPlayerStateKey
constexpr uint32_t kHat = 0xA, kXp = 0xB, kLevel = 0xC, kCoins = 0xD, kFlags = 0xE, kHero = 0xF, kFlags2 = 0x1C;
// EToyAbilityFlagBits: 0 path chosen, 1 which one, 2.. abilities, 11..13 those of the path not chosen
constexpr int kAltBit = 11, kAltCount = 3, kFlagBits = 14;
constexpr uint32_t kReplace = 1;  // EWriteType

struct Upgrade { uint32_t ptr; int path, slot, bit; };  // slot: place in its path
struct GuestPart {
    uint32_t component = 0, key = 0, toy = 0, toy_id = 0;
    std::vector<Upgrade> upgrades;
};
struct Player {
    uint32_t index = 0, actor = 0, state = 0, progression = 0;
    std::vector<GuestPart> parts;
};

struct Command {
    enum Kind { kMoney, kSetLevel, kHeroPoints, kAbility, kUnlock, kPath, kSetHat } kind;
    int a = 0, b = 0;
    std::vector<uint32_t> toys;  // whom the user saw
};

std::mutex g_m;  // the variables up to the blank line
State g_state;
std::vector<Command> g_queue;
std::vector<Hat> g_hats;
bool g_on = false;

bool ok(uint32_t p) { return p >= mem::kMem2Start && p < mem::kMem2End - 0x1000 && !(p & 3); }
uint32_t get(uint32_t p, uint32_t offset) { return ok(p) ? ld32(p + offset) : 0; }
uint32_t object(uint32_t p, uint32_t offset) {
    const uint32_t q = get(p, offset);
    return ok(q) ? q : 0;
}
// an object list: +8 count, +14 data
std::vector<uint32_t> items(uint32_t list, uint32_t most) {
    std::vector<uint32_t> out;
    const uint32_t n = get(list, 8), data = object(list, 0x14);
    if (data && n <= most)
        for (uint32_t i = 0; i < n; i++) out.push_back(object(data, 4 * i));
    return out;
}
std::string text(uint32_t p, uint32_t offset) {
    const uint32_t s = get(p, offset);
    if (s < mem::kMem2Start || s >= mem::kMem2End - 0x1000) return "";
    std::string out;
    for (uint32_t i = 0; i < 600; i++) {
        const char ch = (char)ld8(s + i);
        if (!ch) break;
        out += ch;
    }
    return out;
}
std::string description(uint32_t p, uint32_t offset) {
    const std::string raw = text(p, offset);
    std::string out;
    if (raw.empty() || raw[0] == '[') return out;  // "[Beschreibung fehlt]"
    for (char ch : raw) {  // the font's button symbols
        if (ch == '~') out += tr("[Angriff 1]", "[Attack 1]");
        else if (ch == '^') out += tr("[Angriff 2]", "[Attack 2]");
        else if (ch == '`') out += tr("[Angriff 3]", "[Attack 3]");
        else out += ch;
    }
    return out;
}

uint32_t call(Cpu* c, uint32_t fn, std::initializer_list<uint32_t> args) { return guest_call(c, fn, args); }

uint32_t entry(const Player& p, uint32_t key) {
    const uint32_t values = object(object(p.state, 0x10), 4 * p.index);
    return values && ld32(values + key * 0x20 + 0x10) ? values + key * 0x20 : 0;
}
int read_int(const Player& p, uint32_t key) {
    const uint32_t e = entry(p, key);
    return e ? (int)ld32(e) : 0;
}
float read_float(const Player& p, uint32_t key) {
    const uint32_t e = entry(p, key);
    if (!e) return 0;
    union { uint32_t u; float f; } v = {ld32(e)};
    return v.f >= 0 && v.f < 1e9f ? v.f : 0;
}
void write_int(Cpu* c, const Player& p, uint32_t key, uint32_t value) {
    call(c, kSetInt, {p.state, key, p.index, value, kReplace});
}

uint32_t deref(Cpu* c, uint32_t p, uint32_t offset) {
    const uint32_t handle = object(p, offset);
    if (!handle) return 0;
    const uint32_t o = ld32(handle) & 0x03000000 ? call(c, kDerefHandle, {p + offset}) : ld32(handle + 0x14);
    return ok(o) ? o : 0;
}

bool find_part(Cpu* c, const Player& p, uint32_t component, uint32_t toys, GuestPart& out) {
    const uint32_t data = object(component, 0x10);
    if (!data) return false;
    out.component = component;
    out.key = ld32(data + 0x10) ? kFlags : kFlags2;  // part type 0: the bottom half
    out.toy = call(c, kToyOfKey, {toys, out.key, p.index});
    if (!ok(out.toy)) return false;
    out.toy_id = ld8(out.toy + 0x98) | ld8(out.toy + 0x99) << 8 | ld8(out.toy + 0x9A) << 16;
    const std::vector<uint32_t> paths = items(object(data, 0x18), 8);
    for (int path = 0; path < (int)paths.size() && path < 5; path++) {
        const std::vector<uint32_t> skills = items(object(paths[path], 0x10), 16);
        for (int slot = 0; slot < (int)skills.size(); slot++) {
            const uint32_t u = skills[slot];
            const int bit = (int)get(u, 0x34);
            if (!u || bit < 2 || bit >= kFlagBits) continue;
            // the wow pow of another series than the figure's: not available to it (all share one flag)
            if (path == 4 && (get(object(u, 0), 0x84) != kWowPowOwned || !(call(c, kWowPowAvailable, {u, p.actor}) & 0xFF)))
                continue;
            out.upgrades.push_back({u, path, slot, bit});
        }
    }
    return true;
}

bool find_player(Cpu* c, Player& p) {
    const uint32_t sda = c->r[13];
    if (!ld32(kLevelReady)) return false;
    p.state = object(object(sda - 0x73F8, 0), 0x10);
    const uint32_t toys = object(sda - 0x7170, 0), progression = object(sda - 0x42E4, 0), skills = object(kClassSkills, 0);
    if (!p.state || !toys || !progression || !skills) return false;
    for (p.index = 0; p.index < 2; p.index++) {
        p.parts.clear();
        p.actor = call(c, kGetPlayerActor, {0, p.index});
        if (!ok(p.actor) || get(p.actor, 0x408) != p.index || ld8(p.actor + 0x40C)) continue;
        if (!object(object(p.state, 0x10), 4 * p.index)) continue;
        const std::vector<uint32_t> components = items(object(p.actor, 0x138), 512);
        if (components.empty()) continue;
        p.progression = call(c, kFindComponent, {p.actor, progression});
        for (uint32_t o : components) {
            GuestPart part;
            // +15 bit 2: being removed
            if (o && (call(c, kIsOfClass, {o, skills}) & 0xFF) && !(ld8(o + 0x15) & 4) && p.parts.size() < 2 &&
                find_part(c, p, o, toys, part))
                p.parts.push_back(std::move(part));
        }
        if (ok(p.progression) && !p.parts.empty()) {
            std::stable_sort(p.parts.begin(), p.parts.end(), [](const GuestPart& a, const GuestPart& b) { return a.key < b.key; });
            return true;
        }
    }
    return false;
}

int chosen_path(uint32_t flags) { return flags & 1 ? 1 + (flags >> 1 & 1) : 0; }
bool is_active(uint32_t flags, const Upgrade& u) { return (u.path != 1 && u.path != 2) || u.path == chosen_path(flags); }
// the flag that says an ability is owned; -1: no path is chosen yet, or no room for it
int flag_bit(uint32_t flags, const Upgrade& u) {
    if (is_active(flags, u)) return u.bit;
    return chosen_path(flags) && u.slot < kAltCount ? kAltBit + u.slot : -1;
}
bool owned(uint32_t flags, const Upgrade& u) {
    const int bit = flag_bit(flags, u);
    return bit >= 0 && flags >> bit & 1;
}

int max_level(const Player& p) {
    const int n = (int)get(object(p.progression, 0x10), 0x14);
    return n >= 1 && n <= 100 ? n : 20;
}

// The game's list of all hats: CHatCollectibleTracker +40 model data, +44 name, +48 attributes, +4C id. It has one
// for every hat that can be worn (147), found or not.
std::vector<uint32_t> hat_trackers(Cpu* c) {
    std::vector<uint32_t> out;
    const uint32_t collectibles = object(object(c->r[13] - 0x73F8, 0), 0x1C);
    const uint32_t lists = object(collectibles, 0x10);  // per ECollectibleType: count, capacity, data
    if (!lists) return out;
    const uint32_t list = lists + 5 * 0xC, n = ld32(list), data = object(list, 8);
    if (data && n <= 512)
        for (uint32_t i = 0; i < n; i++)
            if (const uint32_t t = object(data, 4 * i); t && ld32(t + 0x40) && ld32(t + 0x4C) - 1 < 0x9A) out.push_back(t);
    return out;
}

std::vector<Hat> read_hats(Cpu* c) {
    std::vector<Hat> out;
    for (uint32_t t : hat_trackers(c)) {
        Hat h;
        h.id = (int)ld32(t + 0x4C);
        h.name = text(t, 0x44);
        if (h.name.empty()) h.name = tr("Hut ", "Hat ") + std::to_string(h.id);
        for (uint32_t a : items(object(t, 0x48), 16)) {
            const char* what = nullptr;
            switch (get(a, 0xC)) {  // ECharacterAttribute; the names are those of the game, two of them shortened
                case 1: what = tr("Max. Gesundheit", "Max. Health"); break;
                case 3: what = tr("R\xC3\xBCstung", "Armor"); break;
                case 23: what = tr("Elementarkraft", "Elemental Power"); break;
                case 28: what = tr("Tempo", "Speed"); break;
                case 29: what = tr("Krit. Treffer", "Crit. Hit"); break;
                case 30: what = tr("Krit. Multiplikator", "Crit. Multiplier"); break;
            }
            union { uint32_t u; float f; } v = {get(a, 0x10)};
            if (!what || !(v.f >= 1 && v.f < 1000)) continue;
            h.bonus += (h.bonus.empty() ? "+" : ", +") + std::to_string((int)(v.f + 0.5f)) + " " + what;
        }
        out.push_back(std::move(h));
    }
    std::sort(out.begin(), out.end(), [](const Hat& a, const Hat& b) { return a.id < b.id; });
    return out;
}

// What the game does when a figure with a hat is put on the portal, without its accolade and spoken comment for
// a hat chosen in the menu. It loads the model, changes attributes and player state; what the player owns stays.
void put_hat(Cpu* c, const Player& p, int id) {
    uint32_t tracker = 0;
    for (uint32_t t : hat_trackers(c))
        if (ld32(t + 0x4C) == (uint32_t)id) tracker = t;
    if (id && !tracker) { LOG("[edit] no hat %d", id); return; }
    const uint32_t hats = call(c, kHatSystem, {});
    if (!ok(hats)) return;
    st32(hats + 0x24 + 4 * p.index, 0);  // a hat read from the tag that still waits
    if (id == read_int(p, kHat) && (!id || object(hats, 8 + 0xC * p.index))) return;
    if (tracker) call(c, kEquipHat, {hats, p.index, tracker, 0, 0});  // takes the old one off
    else call(c, kUnequipHat, {hats, p.index, 1});
    if (read_int(p, kHat) != id) LOG("[edit] the game did not take hat %d", id);
}

State snapshot(const Player& p) {
    State s;
    s.valid = true;
    s.money = (int)read_float(p, kCoins);
    s.xp = (int64_t)read_float(p, kXp);
    s.level = read_int(p, kLevel);
    s.max_level = max_level(p);
    s.hero_points = read_int(p, kHero);
    s.hat = read_int(p, kHat);
    for (const GuestPart& g : p.parts) {
        const uint32_t flags = (uint32_t)read_int(p, g.key);
        Part part;
        part.toy_id = g.toy_id;
        part.path = chosen_path(flags);
        const uint32_t variant = ld8(g.toy + 0xA4) | ld8(g.toy + 0xA5) << 8;
        for (const portal::Figure& f : portal::catalog()) {
            if (f.id != g.toy_id) continue;
            if (part.name.empty() || f.variant == variant) part.name = f.name;
        }
        if (part.name.empty()) part.name = tr("Figur ", "Figure ") + std::to_string(g.toy_id);
        const std::vector<uint32_t> paths = items(object(object(g.component, 0x10), 0x18), 8);
        for (int i = 0; i < 2; i++) {
            if ((int)paths.size() <= 1 + i || items(object(paths[1 + i], 0x10), 16).empty()) continue;
            part.path_name[i] = text(paths[1 + i], 8);
            if (part.path_name[i].empty()) part.path_name[i] = i ? tr("Weg B", "Path B") : tr("Weg A", "Path A");
        }
        s.name += (s.name.empty() ? "" : " / ") + part.name;
        for (const Upgrade& u : g.upgrades) {
            Ability a;
            a.name = text(u.ptr, 0xC);
            if (a.name.empty()) a.name = tr("F\xC3\xA4higkeit ", "Ability ") + std::to_string(s.abilities.size() + 1);
            a.description = description(u.ptr, 0x14);
            a.price = (int)ld32(u.ptr + 0x10);
            a.owned = owned(flags, u);
            a.active = is_active(flags, u);
            a.path = u.path;
            a.part = (int)s.parts.size();
            s.abilities.push_back(std::move(a));
        }
        s.parts.push_back(std::move(part));
    }
    s.toy_id = s.parts[0].toy_id;
    s.path = s.parts[0].path;
    return s;
}

void select_path(Cpu* c, const Player& p, const GuestPart& g, int path) {
    const bool exists = std::any_of(g.upgrades.begin(), g.upgrades.end(), [&](const Upgrade& u) { return u.path == path; });
    if (path < 1 || path > 2 || !exists || chosen_path((uint32_t)read_int(p, g.key)) == path) return;
    call(c, kSelectPath, {g.component, (uint32_t)path - 1});
}

void set_owned(Cpu* c, const Player& p, const GuestPart& g, const Upgrade& u, bool on, int depth = 0) {
    if (depth > 8) return;
    for (const Upgrade& other : g.upgrades) {
        const bool related = on ? deref(c, u.ptr, 0x24) == other.ptr : deref(c, other.ptr, 0x24) == u.ptr;
        if (other.ptr != u.ptr && related) set_owned(c, p, g, other, on, depth + 1);
    }
    uint32_t flags = (uint32_t)read_int(p, g.key);
    if (on && !is_active(flags, u) && !chosen_path(flags)) {
        select_path(c, p, g, u.path);
        flags = (uint32_t)read_int(p, g.key);
    }
    const int bit = flag_bit(flags, u);
    // (kOwnUpgrade would apply an ability's bonus again if it is owned already)
    if (bit < 0 || owned(flags, u) == on) return;
    if (is_active(flags, u)) call(c, on ? kOwnUpgrade : kDisownUpgrade, {u.ptr, p.actor});
    else write_int(c, p, g.key, flags ^ 1u << bit);
}

void run(Cpu* c, const Player& p, const Command& m) {
    switch (m.kind) {
        case Command::kMoney:
            c->f[1].ps0 = c->f[1].ps1 = std::clamp(m.a, 0, kMaxMoney);
            c->f[2].ps0 = c->f[2].ps1 = kMaxMoney;
            call(c, kSetFloat, {p.state, kCoins, p.index, kReplace});
            break;
        case Command::kSetLevel: {
            const int level = std::clamp(m.a, 1, max_level(p));
            if (level != read_int(p, kLevel)) call(c, kForceToLevel, {p.progression, (uint32_t)level});
            break;
        }
        case Command::kHeroPoints:
            write_int(c, p, kHero, (uint32_t)std::clamp(m.a, 0, kMaxHeroPoints));
            break;
        case Command::kAbility: {
            size_t i = (size_t)m.a;
            for (const GuestPart& g : p.parts) {
                if (i < g.upgrades.size()) { set_owned(c, p, g, g.upgrades[i], m.b != 0); break; }
                i -= g.upgrades.size();
            }
            break;
        }
        case Command::kUnlock:
            for (const GuestPart& g : p.parts) {
                if (!chosen_path((uint32_t)read_int(p, g.key))) select_path(c, p, g, 1);
                for (const Upgrade& u : g.upgrades) set_owned(c, p, g, u, true);
            }
            break;
        case Command::kPath:
            if (m.a >= 0 && m.a < (int)p.parts.size()) select_path(c, p, p.parts[(size_t)m.a], m.b);
            break;
        case Command::kSetHat: put_hat(c, p, m.a); break;
    }
}

void queue(Command::Kind kind, int a = 0, int b = 0) {
    std::lock_guard<std::mutex> lock(g_m);
    if (!g_state.valid || g_queue.size() >= 256) return;
    Command m;
    m.kind = kind;
    m.a = a;
    m.b = b;
    for (const Part& part : g_state.parts) m.toys.push_back(part.toy_id);
    g_queue.push_back(std::move(m));
}

void log_state(const char* when, const State& s, const std::vector<Hat>& hats) {  // main guest thread
    if (!s.valid) { LOG("[edit] %s: no character", when); return; }
    LOG("[edit] %s: %s (%u) money %d level %d/%d xp %lld hero points %d", when, s.name.c_str(), s.toy_id, s.money, s.level,
        s.max_level, (long long)s.xp, s.hero_points);
    const auto hat = std::find_if(hats.begin(), hats.end(), [&](const Hat& h) { return h.id == s.hat; });
    LOG("[edit]   hat %d %s (%s), %zu hats offered", s.hat, hat != hats.end() ? hat->name.c_str() : s.hat ? "?" : "none",
        hat != hats.end() ? hat->bonus.c_str() : "", hats.size());
    for (const Part& p : s.parts)
        LOG("[edit]   part %u %s: path %d of \"%s\", \"%s\"", p.toy_id, p.name.c_str(), p.path, p.path_name[0].c_str(), p.path_name[1].c_str());
    for (size_t i = 0; i < s.abilities.size(); i++) {
        const Ability& a = s.abilities[i];
        LOG("[edit]   %2zu part %d path %d %s%s %5d %s: %s", i, a.part, a.path, a.owned ? "owned" : "-----", a.active ? "" : " (inactive)",
            a.price, a.name.c_str(), a.description.c_str());
    }
}

// WWHD_TEST_EDIT
struct Test {
    uint64_t frame = 0;
    std::string commands;
    int step = -1;  // -1 unused, 0 wait for the frame and a character, 1 changed: log, 2 log again later
    uint64_t again = 0;
    Test() {
        const char* e = getenv("WWHD_TEST_EDIT");
        if (!e || !*e) return;
        frame = strtoull(e, nullptr, 10);
        const std::string s = e;
        const size_t colon = s.find(':');
        if (colon != std::string::npos) commands = s.substr(colon + 1);
        step = 0;
    }
} g_test;

void test_queue(const std::string& s) {
    for (size_t at = 0; at <= s.size();) {
        const size_t end = std::min(s.find(';', at), s.size());
        const std::string m = s.substr(at, end - at);
        at = end + 1;
        const size_t eq = m.find('='), comma = m.find(',');
        const std::string name = m.substr(0, eq);
        const int a = eq == std::string::npos ? 0 : atoi(m.c_str() + eq + 1), b = comma == std::string::npos ? 0 : atoi(m.c_str() + comma + 1);
        if (name == "money") set_money(a);
        else if (name == "level") set_level(a);
        else if (name == "hero") set_hero_points(a);
        else if (name == "own") set_ability(a, true);
        else if (name == "disown") set_ability(a, false);
        else if (name == "path") choose_path(a, b);
        else if (name == "unlock") unlock_all();
        else if (name == "hat") set_hat(a);
        else if (!name.empty()) LOG("[edit] unknown command %s", m.c_str());
    }
}

void step(Cpu* c) {
    using clock = std::chrono::steady_clock;
    static clock::time_point last;
    static bool was_on = false;
    const uint64_t frame = g_test.step >= 0 ? render::frame_count() : 0;
    const bool test = (g_test.step == 0 && frame >= g_test.frame) || (g_test.step == 2 && frame >= g_test.again);
    std::vector<Command> commands;
    bool on;
    {
        std::lock_guard<std::mutex> lock(g_m);
        commands.swap(g_queue);
        on = g_on;
    }
    const clock::time_point now = clock::now();
    const bool due = on && (!was_on || now - last >= std::chrono::milliseconds(500));
    was_on = on;
    if (commands.empty() && !due && !test && g_test.step != 1) return;
    last = now;

    Player p;
    State s;
    static std::vector<Hat> hats;
    static lang::Id hats_language;  // their bonus texts are in the language of the menu
    bool hats_new = false;
    if (find_player(c, p)) {
        if (hats.empty() || hats_language != lang::get()) {
            hats_language = lang::get();
            hats = read_hats(c);
            hats_new = true;
        }
        std::vector<uint32_t> toys;
        for (const GuestPart& g : p.parts) toys.push_back(g.toy_id);
        bool changed = false;
        for (const Command& m : commands) {
            if (m.toys != toys) { LOG("[edit] the character has changed: edit dropped"); continue; }
            run(c, p, m);
            changed = true;
        }
        if (changed)
            for (const GuestPart& g : p.parts) call(c, kSaveToy, {g.key, p.index});
        s = snapshot(p);
    } else if (!commands.empty()) {
        LOG("[edit] no character: edits dropped");
    }
    {
        std::lock_guard<std::mutex> lock(g_m);
        g_state = s;
        if (hats_new) g_hats = hats;
    }
    if (g_test.step == 0 && test && s.valid) {
        log_state("before", s, hats);
        for (const GuestPart& g : p.parts)
            for (const Upgrade& u : g.upgrades)
                if (u.path == 3) LOG("[edit]   part %u: the shop %s the Soul Gem ability", g.toy_id, call(c, 0x0237B24C, {u.ptr}) & 0xFF ? "offers" : "locks");
        test_queue(g_test.commands);
        g_test.step = 1;
    } else if (g_test.step == 1) {
        log_state("after", s, hats);
        g_test.again = frame + 300;
        g_test.step = 2;
    } else if (g_test.step == 2 && test) {
        log_state("300 frames later", s, hats);
        g_test.step = -1;
    }
}
}  // namespace

namespace figure_edit {
State state() {
    std::lock_guard<std::mutex> lock(g_m);
    return g_state;
}
void request(bool on) {
    std::lock_guard<std::mutex> lock(g_m);
    g_on = on;
    if (!on) g_state = State();  // not shown when it opens again with another character
}
std::vector<Hat> hats() {
    std::lock_guard<std::mutex> lock(g_m);
    return g_hats;
}
void set_money(int money) { queue(Command::kMoney, money); }
void set_level(int level) { queue(Command::kSetLevel, level); }
void set_hero_points(int points) { queue(Command::kHeroPoints, points); }
void set_ability(int index, bool owned) { if (index >= 0) queue(Command::kAbility, index, owned); }
void unlock_all() { queue(Command::kUnlock); }
void choose_path(int part, int path) { queue(Command::kPath, part, path); }
void set_hat(int id) { if (id >= 0) queue(Command::kSetHat, id); }
}  // namespace figure_edit

void figure_edit_frame(Cpu* c) {
    {
        std::lock_guard<std::mutex> lock(g_m);
        if (!g_on && g_queue.empty() && g_test.step < 0) return;
    }
    const Cpu saved = *c;
    step(c);
    const uint32_t core = c->core;
    *c = saved;
    c->core = core;
}

// For the shop: does a player's figure own this Soul Gem ability? (gen_swap.py, CODE_PATCHES; the registers stay)
extern "C" int swap_soul_gem_owned(Cpu* c) {
    const uint32_t upgrade = c->r[3];
    const uint32_t is_owned = get(object(upgrade, 0), 0x84);  // virtual isUpgradeOwned(this, entity)
    if (!is_owned) return 0;
    const Cpu saved = *c;
    bool owned = false;
    for (uint32_t i = 0; i < 2 && !owned; i++) {
        const uint32_t actor = guest_call(c, kGetPlayerActor, {0, i});
        owned = ok(actor) && (guest_call(c, is_owned, {upgrade, actor}) & 0xFF);
    }
    const uint32_t core = c->core;
    *c = saved;
    c->core = core;
    return owned;
}
