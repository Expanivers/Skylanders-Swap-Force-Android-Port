// The editor behind progress_cheat.h. It changes the objects the game itself keeps its progress in and lets the game
// write them, so checksum, slot data and rank are the game's own work.
//
// Where the progress is (the names are those of the game's own reflection data):
//   CGame 103D8460            +325 s8 farthest zone of the story (0..30; the towns are zones too), +49C game mode
//   zone system [sda-6BC0]    +C list of CZoneInfo: +8 name, +28 shown name, +38 flags, +60 place in the story,
//                             +70 its collectibles, +80 CZoneInfoSave: +C stars as bits (1 finished), +10 percent,
//                             +14 difficulty; +18/+1C/+20 time mode; +24/+28/+2C score mode; +30.. arena alone;
//                             +3C.. arena for two
//   metagame [sda-73F8]       +8 accolades, +10 state keys, +1C collectibles
//   collectibles              +10 a list for each type; CCollectibleTracker: +2A collected
//   accolades                 +10 a list for each player; CAccolade: +8 its data, +C goals (+10 progress), +30 flags
// The portal master rank is not stored: when a slot is loaded the game adds up the stars of all zones and of all
// finished accolades (023A8B94, 023B629C). So it is not editable by itself; recount() does the same sum.
//
// WWHD_TEST_COMPLETE=<TV frame>                       everything to 100 % at that frame (or once a slot is loaded)
// WWHD_TEST_PROGRESS=<TV frame>:<group>=<id>,<value>[;...]   single changes; <group>=all, <group>=none for a whole group;
//                                                     without changes only the state is logged
#include "progress_cheat.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdlib>
#include <ctime>
#include <filesystem>
#include <mutex>

#include "../overlay/lang.h"
#include "../runtime.h"

namespace render { uint64_t frame_count(); }
bool swap_fs_writing();  // fs.cpp: a file is open for writing

namespace {
using namespace progress_cheat;
using lang::tr;
using Clock = std::chrono::steady_clock;
namespace fs = std::filesystem;

// guest functions
constexpr uint32_t kGetPlayerActor = 0x023271A4;  // (unused, player) -> actor or 0
constexpr uint32_t kDerefHandle = 0x027EDD34;     // (address of a handle) -> object
constexpr uint32_t kCurrentZone = 0x023A29C4;     // (zone system) -> CZoneInfo or 0
constexpr uint32_t kLastPlace = 0x023A8FAC;       // (zone system) -> the highest place in the story
constexpr uint32_t kZoneOfPlace = 0x023A8E84;     // (zone system, place) -> CZoneInfo or 0
constexpr uint32_t kZoneHasMode = 0x023A7DCC;     // (CZoneInfo, game mode) -> bool
constexpr uint32_t kZoneStars = 0x023A7F80;       // (CZoneInfo) -> its stars in all modes
constexpr uint32_t kReachPlace = 0x0233BC24;      // (game, place): the story goes on to this zone
constexpr uint32_t kPlayerContext = 0x0255DF34;   // () -> +2C whose save it is (0, 1)
constexpr uint32_t kGetStateInt = 0x02340CD0;     // (state, key) -> value
constexpr uint32_t kSetStateInt = 0x02340DD4;     // (state, key, value, write type)
constexpr uint32_t kRankAtLevelStart = 0x024AC038;  // (): the results screen counts from the present rank
constexpr uint32_t kGoalChanged = 0x023B44FC;     // (goal progress)
constexpr uint32_t kUpdateAccolade = 0x023B3D84;  // (accolade, 0, 0: do not count; f1 time): finished?
constexpr uint32_t kDetachAccolade = 0x023B435C;  // (accolade): stop listening to the game state
constexpr uint32_t kResetAccolade = 0x023B4714;   // (accolade)
constexpr uint32_t kNightmareKnown = 0x023825E4;  // (save manager) -> bool
constexpr uint32_t kUnlockNightmare = 0x025020F8;  // (): the script function; also saves the options
constexpr uint32_t kCreditsSeen = 0x02382570;     // (save manager, 1)

constexpr uint32_t kGame = 0x103D8460, kGameReady = 0x103D81FC;
constexpr uint32_t kSaveManager = 0x103DA5EC, kSaveManagerReady = 0x103DA5E0, kSaveVtable = 0x101293F4;
constexpr uint32_t kMaxRank = 0x105F179C;
constexpr uint32_t kStarsKey = 0x12;    // eGSK_Persistent_Stars
constexpr uint32_t kReplace = 1;        // EWriteType
constexpr uint32_t kSaveOptions = 1, kSaveGame = 5;  // ESaveLoad
constexpr int kFirstTown = 2, kNightmare = 3;
constexpr int kSlots = 3;

// game modes, as bits
enum : uint32_t { kStory = 1, kTime = 2, kScore = 4, kBonus = 0x20, kSolo = 0x40, kCoop = 0x80, kSwapZone = 0x400 };
// zone flags
enum : uint32_t { kIsHub = 1, kIsTutorialA = 4 };
// flags of an accolade
enum : uint8_t { kActive = 2, kComplete = 4 };

struct ZoneGroup { const char* id; uint32_t mode; const char *de, *en; };
constexpr ZoneGroup kZoneGroups[] = {
    {"levels", kStory, "Kapitel: Sterne", "Chapters: stars"},
    {"time", kTime, "Zeitangriff: Sterne", "Time attack: stars"},
    {"score", kScore, "Punktejagd: Sterne", "Score mode: stars"},
    {"swapzones", kSwapZone, "SWAP-Zonen: Sterne", "SWAP zones: stars"},
    {"bonus", kBonus, "Bonusmissionen: Sterne", "Bonus missions: stars"},
    {"arena", kSolo, "Arenen allein: Sterne", "Arenas alone: stars"},
    {"arena2", kCoop, "Arenen zu zweit: Sterne", "Arenas for two: stars"},
};
constexpr const char *kDifficulty = "difficulty", *kLevelItems = "items", *kStoryGroup = "story", *kModes = "modes", *kRank = "rank";

// ECollectibleType. name: offset of the name's string; zone: offset of the handle of the zone it stands for
struct ItemGroup { const char* id; uint32_t type, name, zone; const char *de, *en, *each_de, *each_en; };
constexpr ItemGroup kItemGroups[] = {
    {"hats", 5, 0x44, 0, "H\xC3\xBCte", "Hats", "Hut", "Hat"},
    {"charms", 3, 0x40, 0, "Gl\xC3\xBC""cksbringer", "Charms", "Gl\xC3\xBC""cksbringer", "Charm"},
    {"treasures", 7, 0x40, 0, "Legend\xC3\xA4re Sch\xC3\xA4tze", "Legendary treasures", "Schatz", "Treasure"},
    {"soulgems", 0xB, 0x48, 0, "Seelensteine", "Soul Gems", "Seelenstein", "Soul Gem"},
    {"scrolls", 0xC, 0x40, 0, "Schriftrollen", "Story scrolls", "Schriftrolle", "Scroll"},
    {"sapphires", 2, 0, 0, "Gefl\xC3\xBCgelte Saphire", "Winged Sapphires", "Saphir", "Sapphire"},
    {"maps", 9, 0, 0x48, "Karten der Bonusmissionen", "Bonus mission maps", "Karte", "Map"},
    {"swapopen", 0x18, 0, 0x30, "SWAP-Zonen freigeschaltet", "SWAP zones unlocked", "SWAP-Zone", "SWAP zone"},
    {"arenas", 0x19, 0x34, 0, "Arenen freigeschaltet", "Arenas unlocked", "Arena", "Arena"},
};

struct AccoladeGroup { const char* id; uint32_t kind; const char *de, *en; };  // EAccoladeGroup
constexpr AccoladeGroup kAccoladeGroups[] = {
    {"challenges", 0, "Auszeichnungen: Herausforderungen", "Accolades: challenges"},
    {"collector", 1, "Auszeichnungen: Sammeln", "Accolades: collecting"},
    {"explorer", 3, "Auszeichnungen: Erkunden", "Accolades: exploring"},
    {"figures", 2, "Auszeichnungen: Figuren", "Accolades: figures"},  // kept in the options file, for all slots
};

struct Command {
    enum Kind { kSet, kGroup, kAll } kind;
    std::string group;
    int id = 0, value = 0;
};

struct Zone { uint32_t ptr = 0, modes = 0; std::string name; };
struct World {
    uint32_t zones = 0, meta = 0, accolades = 0, state = 0, collectibles = 0, current = 0;
    int slot = 0;
    std::vector<Zone> list;
};

std::mutex g_m;  // the variables up to the blank line
Status g_status;
std::vector<Group> g_groups;
std::vector<Command> g_queue;
bool g_on = false;
Clock::time_point g_until;
std::string g_message_de, g_message_en;

bool ok(uint32_t p) { return p >= mem::kMem2Start && p < mem::kMem2End - 0x1000 && !(p & 3); }
uint32_t get(uint32_t p, uint32_t offset) { return ok(p) ? ld32(p + offset) : 0; }
uint32_t object(uint32_t p, uint32_t offset) {
    const uint32_t q = get(p, offset);
    return ok(q) ? q : 0;
}
// an object list: +8 count, +14 data. Keeps the empty places: the index is the id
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
    for (uint32_t i = 0; i < 300; i++) {
        const char ch = (char)ld8(s + i);
        if (!ch) break;
        out += ch;
    }
    return out;
}
uint32_t call(Cpu* c, uint32_t fn, std::initializer_list<uint32_t> args = {}) { return guest_call(c, fn, args); }

// the handle at `at` -> object
uint32_t deref(Cpu* c, uint32_t at) {
    const uint32_t handle = ld32(at);
    if (!ok(handle)) return 0;
    const uint32_t o = ld32(handle) & 0x03000000 ? call(c, kDerefHandle, {at}) : ld32(handle + 0x14);
    return ok(o) ? o : 0;
}

// the options (loaded at the start) hold it
bool nightmare_known(Cpu* c) { return ok(ld32(kSaveManager + 0x24)) && (call(c, kNightmareKnown, {kSaveManager}) & 0xFF); }

int farthest() { return (int8_t)ld8(kGame + 0x325); }
std::string zone_name(uint32_t zone) {
    std::string s = text(zone, 0x28);
    if (s.empty()) {  // the towns have none; "town/town_state13/town_state13"
        s = text(zone, 8);
        if (const size_t slash = s.rfind('/'); slash != std::string::npos) s = s.substr(slash + 1);
    }
    return s;
}

// says in the log why there is nothing to edit, once for each reason in turn
bool no_world(const char* why, int value = 0) {
    static const char* last = nullptr;
    static int last_value = 0, count = 0;
    if ((why != last || value != last_value) && why && count < 40) {
        LOG("[progress] not possible now: %s (%d)", why, value);
        count++;
    }
    last = why;
    last_value = value;
    return false;
}

bool find_world(Cpu* c, World& w) {
    if (!ld32(kGameReady) || !ld32(kSaveManagerReady)) return no_world("the game is still starting");
    if (ld32(kSaveManager + 0xC0) != kSaveVtable) return no_world("unexpected save manager", (int)ld32(kSaveManager + 0xC0));
    const uint32_t slot = ld32(kSaveManager + 0x14), mode = ld32(kGame + 0x49C);
    // not in an arena or player against player: those have a state of their own
    if (slot >= kSlots) return no_world("no save slot chosen", (int)slot);
    if (mode != kStory && mode != kTime && mode != kScore && mode != kBonus && mode != kSwapZone) return no_world("game mode", (int)mode);
    if (farthest() < kFirstTown) return no_world("the first town has not been reached", farthest());
    w.slot = (int)slot;
    const uint32_t sda = c->r[13];
    w.zones = object(sda - 0x6BC0, 0);
    w.meta = object(sda - 0x73F8, 0);
    w.accolades = object(w.meta, 8);
    w.state = object(w.meta, 0x10);
    w.collectibles = object(w.meta, 0x1C);
    if (!w.zones || !w.accolades || !w.state || !w.collectibles) return no_world("the progress is not loaded");
    if (!ok(call(c, kGetPlayerActor, {0, 0}))) return no_world("no character in the game");
    w.current = call(c, kCurrentZone, {w.zones});
    if (!ok(w.current)) return no_world("no zone");

    // which modes a zone has does not change; asking costs a guest call each
    static std::vector<Zone> known;
    static uint32_t known_list = 0;
    const std::vector<uint32_t> list = items(object(w.zones, 0xC), 1024);
    bool same = known_list == w.zones && known.size() == list.size();
    for (size_t i = 0; same && i < list.size(); i++) same = known[i].ptr == list[i];
    if (!same) {
        known.clear();
        known_list = w.zones;
        for (uint32_t z : list) {
            Zone k;
            k.ptr = z;
            if (z && object(z, 0x80)) {
                for (const ZoneGroup& g : kZoneGroups)
                    if (call(c, kZoneHasMode, {z, g.mode}) & 0xFF) k.modes |= g.mode;
                if (k.modes) k.name = zone_name(z);
            }
            known.push_back(std::move(k));
        }
    }
    w.list = known;
    if (w.list.empty()) return no_world("no zones");
    no_world(nullptr);
    return true;
}

// ---------------------------------------------------------------- zones
int bits(uint32_t v) { return __builtin_popcount(v & 7); }
// where a mode keeps its stars, record and difficulty in CZoneInfoSave
struct Place { uint32_t stars, record, difficulty; };
Place place(uint32_t mode) {
    switch (mode) {
        case kTime: return {0x18, 0x1C, 0x20};
        case kScore: case kBonus: return {0x24, 0x28, 0x2C};
        case kSolo: return {0x30, 0x34, 0x38};
        case kCoop: return {0x3C, 0x40, 0x44};
        default: return {0xC, 0x10, 0x14};  // story and SWAP zones; the "record" is the percentage
    }
}
int read_stars(const Zone& z, uint32_t mode) {
    const uint32_t v = ld32(object(z.ptr, 0x80) + place(mode).stars);
    return mode == kStory || mode == kSwapZone ? bits(v) : std::clamp((int)v, 0, 3);
}

void set_stars(const Zone& z, uint32_t mode, int stars) {
    stars = std::clamp(stars, 0, 3);
    if (stars == read_stars(z, mode)) return;
    const uint32_t save = object(z.ptr, 0x80);
    const Place p = place(mode);
    const uint32_t old = ld32(save + p.record);
    if (mode == kStory || mode == kSwapZone) {
        // bit 0: finished. The game never has another star without it
        st32(save + p.stars, (1u << stars) - 1);
        if (stars == 3 && mode == kStory) st32(save + p.record, 100);
        else if (!stars) st32(save + p.record, 0);
    } else {
        st32(save + p.stars, (uint32_t)stars);
        if (mode == kTime) {  // unsigned, 1/8192 s; the zone has the times for 2 and 3 stars in seconds
            const float need = stars >= 2 ? ldf32(z.ptr + (stars == 3 ? 0x88 : 0x84)) : 3599.0f;
            const uint32_t t = need > 1 && need < 36000 ? (uint32_t)(need * 8192.0f) - 8192 : 3599u * 8192;
            st32(save + p.record, !stars ? ~0u : !old || old > t || stars < 3 ? t : old);
        } else {  // the scores for 1, 2, 3 stars
            const uint32_t first = mode == kSolo ? 0x98 : mode == kCoop ? 0xA4 : 0x8C;
            const uint32_t need = stars ? ld32(z.ptr + first + 4 * (stars - 1)) : 0;
            st32(save + p.record, stars == 3 && (int32_t)old > (int32_t)need ? old : need);
        }
    }
    if (!stars) st32(save + p.difficulty, ~0u);  // none
    else if ((int32_t)ld32(save + p.difficulty) < 0) st32(save + p.difficulty, 1);
}

// ---------------------------------------------------------------- collectibles
std::vector<uint32_t> trackers(const World& w, uint32_t type) {
    std::vector<uint32_t> out;
    const uint32_t lists = object(w.collectibles, 0x10);  // per type: count, capacity, data
    if (!lists) return out;
    const uint32_t list = lists + type * 0xC, n = ld32(list), data = object(list, 8);
    if (data && n <= 2048)
        for (uint32_t i = 0; i < n; i++) out.push_back(object(data, 4 * i));
    return out;
}
bool collected(uint32_t t) { return t && ld8(t + 0x2A); }
void collect(uint32_t t, bool on) {
    if (!t || collected(t) == on) return;
    st8(t + 0x2A, on);
    if (on) st8(t + 0x29, 1);  // seen in the collection: no "new" mark for hundreds of things
}
// what a zone lists as its own: its objects, and handles of things from the common lists. Not figures and the like
std::vector<uint32_t> zone_items(Cpu* c, uint32_t zone) {
    const uint32_t group = object(zone, 0x70);
    std::vector<uint32_t> out;
    for (uint32_t t : items(object(group, 8), 512)) if (t) out.push_back(t);
    const uint32_t handles = object(group, 0xC), n = get(handles, 8), data = object(handles, 0x14);
    if (data && n <= 512)
        for (uint32_t i = 0; i < n; i++)
            if (const uint32_t t = deref(c, data + 4 * i)) out.push_back(t);
    out.erase(std::remove_if(out.begin(), out.end(), [](uint32_t t) {
        const uint32_t type = ld32(t + 0xC);
        return !type || type > 0x19 || type == 0x11 || type == 0x12 || type == 0x16 || type == 0x17;
    }), out.end());
    return out;
}

// ---------------------------------------------------------------- accolades
std::vector<uint32_t> accolades(Cpu* c, const World& w) {
    const uint32_t player = ld32(call(c, kPlayerContext) + 0x2C);
    return items(object(w.accolades, 0x10 + (player < 2 ? 4 * player : 0)), 1024);
}
int accolade_stars(uint32_t a) { return ld8(object(a, 8) + 0x34) & 7; }
bool is_complete(uint32_t a) { return ld8(a + 0x30) & kComplete; }
// those with stars are the ones the game shows; the rest are achievements, objectives of levels and the quests of figures
bool is_shown(uint32_t a, uint32_t kind) {
    const uint32_t data = object(a, 8);
    return data && ld32(data + 0x1C) == kind && accolade_stars(a) > 0;
}

std::string accolade_name(uint32_t a) {
    const uint32_t data = object(a, 8);
    return text(data, 8) + " / " + text(data, 0x2C);
}

// the same steps as when the progress is read from a save file (023B629C), without its message and reward:
// recount() adds the stars
void complete_accolade(Cpu* c, uint32_t a, int& failed) {
    if (is_complete(a)) return;
    for (uint32_t goal : items(object(a, 0xC), 1024)) {  // "buy everything" has 135
        const uint32_t data = object(goal, 0xC), vtable = get(data, 0);
        const uint32_t required = vtable >= 0x10000000 && vtable < mem::kMem2End ? ld32(vtable + 0xA4) : 0;
        if (!required) { failed++; LOG("[progress] accolade \"%s\": a goal without a number", accolade_name(a).c_str()); return; }
        st32(goal + 0x10, call(c, required, {data}));
        call(c, kGoalChanged, {goal});
    }
    c->f[1].ps0 = c->f[1].ps1 = 0;
    call(c, kUpdateAccolade, {a, 0, 0});
    if (!is_complete(a)) {
        failed++;
        LOG("[progress] accolade \"%s\" is not finished with all %u goals met", accolade_name(a).c_str(), get(object(a, 0xC), 8));
        return;
    }
    call(c, kDetachAccolade, {a});
    st8(a + 0x30, ld8(a + 0x30) & ~kActive);
}
void reset_accolade(Cpu* c, uint32_t a) {
    if (!is_complete(a)) return;  // one that is still counting keeps its progress
    call(c, kResetAccolade, {a});
    st8(a + 0x30, ld8(a + 0x30) | kActive);
}

// ---------------------------------------------------------------- the rank
int stars_now(Cpu* c, const World& w) { return (int)call(c, kGetStateInt, {w.state, kStarsKey}); }
void recount(Cpu* c, const World& w) {
    int sum = 0;
    for (const Zone& z : w.list)
        if (z.ptr && object(z.ptr, 0x80)) sum += (int)call(c, kZoneStars, {z.ptr});
    for (uint32_t a : accolades(c, w)) {
        const uint32_t data = object(a, 8);
        if (data && is_complete(a)) sum += accolade_stars(a);
    }
    const uint32_t most = ld32(kMaxRank);
    if (most && most < 1000) sum = std::min(sum, (int)most * 6);
    call(c, kSetStateInt, {w.state, kStarsKey, (uint32_t)sum, kReplace});
    call(c, kRankAtLevelStart);  // otherwise the next results screen celebrates every single rank
}

// ---------------------------------------------------------------- snapshot
std::vector<Group> snapshot(Cpu* c, const World& w, Status& s) {
    std::vector<Group> out;
    const auto group = [&](const char* id, const char* de, const char* en) -> Group& {
        Group g;
        g.id = id;
        g.name_de = de;
        g.name_en = en;
        out.push_back(std::move(g));
        return out.back();
    };
    s = Status();
    s.valid = true;
    s.stars = stars_now(c, w);
    {
        const int last = (int)call(c, kLastPlace, {w.zones}), at = farthest();
        const uint32_t zone = call(c, kZoneOfPlace, {w.zones, (uint32_t)at});
        group(kStoryGroup, "Geschichte", "Story").items.push_back({0, "", at, last, ok(zone) ? zone_name(zone) : ""});
    }
    int counted = 0, reached = 0;
    for (const ZoneGroup& k : kZoneGroups) {
        Group& g = group(k.id, k.de, k.en);
        for (size_t i = 0; i < w.list.size(); i++) {
            const Zone& z = w.list[i];
            if (!(z.modes & k.mode)) continue;
            const int stars = read_stars(z, k.mode);
            g.items.push_back({(int)i, z.name, stars, 3, ""});
            if (k.mode != kStory) continue;
            const uint32_t save = object(z.ptr, 0x80);
            g.items.back().note = std::to_string((int)ld32(save + 0x10)) + " %";
            if ((int32_t)ld32(z.ptr + 0x60) < 0) continue;  // the adventure packs are not part of the story
            s.levels++;
            s.levels_done += ld32(save + 0xC) & 1;
            counted += 3;
            reached += stars;
        }
        // in the order of the story
        std::stable_sort(g.items.begin(), g.items.end(), [&](const Item& a, const Item& b) {
            return ld32(w.list[(size_t)a.id].ptr + 0x60) < ld32(w.list[(size_t)b.id].ptr + 0x60);
        });
    }
    s.percent = counted ? reached * 100 / counted : 0;
    {
        Group levels;
        for (const Group& g : out) if (g.id == "levels") levels = g;
        Group& d = group(kDifficulty, "Kapitel: h\xC3\xB6""chste Schwierigkeit", "Chapters: highest difficulty");
        for (const Item& i : levels.items) {
            const int v = (int32_t)ld32(object(w.list[(size_t)i.id].ptr, 0x80) + 0x14);
            static constexpr lang::Text names[] = {{"Noch nie", "Never"}, {"Leicht", "Easy"}, {"Mittel", "Medium"}, {"Schwer", "Hard"}, {"Albtraum", "Nightmare"}};
            const int shown = std::clamp(v, -1, kNightmare) + 1;
            d.items.push_back({i.id, i.name, shown, kNightmare + 1, tr(names[shown])});
        }
        Group& t = group(kLevelItems, "Kapitel: Fundst\xC3\xBC""cke", "Chapters: collectibles");
        for (const Item& i : levels.items) {
            const std::vector<uint32_t> all = zone_items(c, w.list[(size_t)i.id].ptr);
            if (!all.empty()) t.items.push_back({i.id, i.name, (int)std::count_if(all.begin(), all.end(), collected), (int)all.size(), ""});
        }
    }
    for (const ItemGroup& k : kItemGroups) {
        Group& g = group(k.id, k.de, k.en);
        const std::vector<uint32_t> all = trackers(w, k.type);
        for (size_t i = 0; i < all.size(); i++) {
            if (!all[i]) continue;
            Item item{(int)i, k.name ? text(all[i], k.name) : "", collected(all[i]), 1, ""};
            if (k.zone)
                if (const uint32_t zone = deref(c, all[i] + k.zone)) item.name = zone_name(zone);
            if (item.name.empty()) {
                item.name = std::string(tr(k.each_de, k.each_en)) + " " + std::to_string(i + 1);
            }
            g.items.push_back(std::move(item));
        }
    }
    const std::vector<uint32_t> all = accolades(c, w);
    for (const AccoladeGroup& k : kAccoladeGroups) {
        Group& g = group(k.id, k.de, k.en);
        for (size_t i = 0; i < all.size(); i++) {
            if (!is_shown(all[i], k.kind)) continue;
            const uint32_t data = object(all[i], 8);
            Item item{(int)i, text(data, 8), is_complete(all[i]), 1, text(data, 0x2C)};
            if (item.name.empty() || item.name.find('_') != std::string::npos) {  // the internal name
                item.name = item.note.empty() ? "#" + std::to_string(i) : item.note;
                item.note.clear();
            }
            g.items.push_back(std::move(item));
        }
    }
    group(kModes, "Freigeschaltete Modi", "Unlocked modes")
        .items.push_back({0, tr("Albtraum", "Nightmare"), nightmare_known(c), 1, ""});
    Group& r = group(kRank, "Portalmeister-Rang", "Portal master rank");
    r.locked = true;
    const int most = std::clamp((int)ld32(kMaxRank), 1, 1000);
    r.items.push_back({0, tr("Rang", "Rank"), std::min(s.stars / 6 + 1, most), most, ""});
    r.items.push_back({1, tr("Sterne", "Stars"), s.stars, most * 6, ""});
    return out;
}

// ---------------------------------------------------------------- changes
struct Result { int changed = 0, failed = 0; bool options = false; };

bool known_group(const std::string& id) {
    for (const ZoneGroup& k : kZoneGroups) if (id == k.id) return true;
    for (const ItemGroup& k : kItemGroups) if (id == k.id) return true;
    for (const AccoladeGroup& k : kAccoladeGroups) if (id == k.id) return true;
    return id == kDifficulty || id == kLevelItems || id == kStoryGroup || id == kModes;
}

// one: only the item `id` gets `value`. Otherwise all of the group: value > 0 everything, 0 nothing
void change(Cpu* c, const World& w, const std::string& group, bool one, int id, int value, Result& r) {
    const auto wanted = [&](size_t i) { return !one || (int)i == id; };
    if (group == kStoryGroup) {
        // only forward: the towns and quests of an earlier state would not know what has been done since
        const int last = (int)call(c, kLastPlace, {w.zones}), to = one ? std::min(value, last) : last;
        const uint32_t zone = call(c, kZoneOfPlace, {w.zones, (uint32_t)last});
        if (!value || to <= farthest()) return;
        if (last > 100 || !ok(zone) || !(ld32(zone + 0x38) & kIsHub)) {  // the last one is the town after the finale
            LOG("[progress] the story does not end in a town here (%d): left as it is", last);
            r.failed++;
            return;
        }
        call(c, kReachPlace, {kGame, (uint32_t)to});
        if (farthest() != to) { r.failed++; return; }
        r.changed++;
        if (to == last) call(c, kCreditsSeen, {kSaveManager, 1});  // otherwise the last town starts with them
        return;
    }
    if (group == kModes) {
        if (value <= 0 || nightmare_known(c)) return;
        call(c, kUnlockNightmare);
        r.changed++;
        r.options = true;
        return;
    }
    for (const ZoneGroup& k : kZoneGroups) {
        if (group != k.id) continue;
        for (size_t i = 0; i < w.list.size(); i++) {
            const Zone& z = w.list[i];
            if (!(z.modes & k.mode) || !wanted(i)) continue;
            const int before = read_stars(z, k.mode);
            set_stars(z, k.mode, one ? value : value ? 3 : 0);
            r.changed += read_stars(z, k.mode) != before;
        }
        return;
    }
    if (group == kDifficulty || group == kLevelItems) {
        for (size_t i = 0; i < w.list.size(); i++) {
            const Zone& z = w.list[i];
            if (!(z.modes & kStory) || !wanted(i)) continue;
            if (group == kDifficulty) {
                const uint32_t at = object(z.ptr, 0x80) + 0x14, v = (uint32_t)(std::clamp(one ? value : value ? kNightmare + 1 : 0, 0, kNightmare + 1) - 1);
                r.changed += ld32(at) != v;
                st32(at, v);
                continue;
            }
            const std::vector<uint32_t> all = zone_items(c, z.ptr);
            const size_t want = one ? (size_t)std::max(value, 0) : value ? all.size() : 0;
            size_t have = (size_t)std::count_if(all.begin(), all.end(), collected);
            for (size_t k = 0; k < all.size() && have < want; k++)
                if (!collected(all[k])) { collect(all[k], true); have++; r.changed++; }
            for (size_t k = all.size(); k-- > 0 && have > want;)
                if (collected(all[k])) { collect(all[k], false); have--; r.changed++; }
        }
        return;
    }
    for (const ItemGroup& k : kItemGroups) {
        if (group != k.id) continue;
        const std::vector<uint32_t> all = trackers(w, k.type);
        for (size_t i = 0; i < all.size(); i++) {
            if (!all[i] || !wanted(i) || collected(all[i]) == (value > 0)) continue;
            collect(all[i], value > 0);
            r.changed++;
        }
        return;
    }
    for (const AccoladeGroup& k : kAccoladeGroups) {
        if (group != k.id) continue;
        const std::vector<uint32_t> all = accolades(c, w);
        for (size_t i = 0; i < all.size(); i++) {
            if (!is_shown(all[i], k.kind) || !wanted(i)) continue;
            const bool before = is_complete(all[i]);
            if (value > 0) complete_accolade(c, all[i], r.failed);
            else reset_accolade(c, all[i]);
            r.changed += is_complete(all[i]) != before;
        }
        r.options |= k.kind == 2;
        return;
    }
}

bool backup(std::string& where) {
    char name[32];
    const time_t t = time(nullptr);
    struct tm tmv{};
#ifdef _WIN32
    localtime_s(&tmv, &t);
#else
    localtime_r(&t, &tmv);
#endif
    strftime(name, sizeof name, "%Y%m%d-%H%M%S", &tmv);
    std::error_code ec;
    const fs::path save(config::save_dir), to = save / "backup-before-100" / name;
    fs::create_directories(to, ec);
    if (ec) return false;
    for (const char* d : {"user", "common"}) {
        const bool exists = fs::exists(save / d, ec);
        if (ec) return false;
        if (!exists) {
            if (*d == 'u') return false;  // no save at all: the folder is not the one the game uses
            continue;
        }
        fs::copy(save / d, to / d, fs::copy_options::recursive | fs::copy_options::overwrite_existing, ec);
        if (ec) return false;
    }
    // compare: a full disk must not go unnoticed
    int files = 0;
    for (fs::recursive_directory_iterator i(to, ec), end; !ec && i != end; i.increment(ec)) {
        std::error_code e;
        if (!i->is_regular_file(e)) continue;
        const uintmax_t size = i->file_size(e);
        if (e || size != fs::file_size(save / fs::relative(i->path(), to, e), e) || e) return false;
        files++;
    }
    where = std::string("backup-before-100/") + name;
    return !ec && files > 0;
}

bool ask_to_save(Cpu* c, uint32_t what) {
    return call(c, ld32(kSaveVtable + 0x2C), {kSaveManager, what}) & 0xFF;
}

void say(const std::string& de, const std::string& en);
// How the save manager works a request off (023810B8, once per frame): it starts it when 023838A4 agrees, i.e. nothing
// else runs (+0), the options file is not damaged, and the last save (+C4) is more than 60 seconds ago. The game skips
// that minute with a flag, +98 for the slot and +99 for the options, set just before the request: so do the results
// screen (027220E8) and the unlocking of Nightmare. The flag is used up by the first check, so it only helps when the
// manager is free at that moment. One request at a time, each until its file has really been written.
struct Pending {
    uint32_t what = 0;
    std::string file;
    int tries = 0;
    bool running = false;    // the manager has taken it
    Clock::time_point when;  // of the last try, or of the first look
    std::filesystem::file_time_type before;
};
std::vector<Pending> g_saves;  // main guest thread

std::filesystem::path save_file(const std::string& name) { return std::filesystem::path(config::save_dir) / "user" / name; }
void want_save(uint32_t what, const std::string& name) {
    Pending p;
    p.what = what;
    p.file = name;
    p.when = Clock::now();
    std::error_code ec;
    p.before = std::filesystem::last_write_time(save_file(name), ec);
    g_saves.push_back(p);
}

// why the manager would not start a save now; "" if it would
std::string save_held_back() {
    char text[96] = "";
    const uint32_t options = ld32(kSaveManager + 0x24);
    if (swap_fs_writing()) return "a file is being written";
    if (const uint32_t running = ld32(kSaveManager))
        snprintf(text, sizeof text, "the save manager is busy (request %u, state %u)", running, ld32(kSaveManager + 8));
    else if (ld8(kSaveManager + 0xA5)) return "saving is switched off in the game";
    else if (ok(options) && ld8(options + 0x11)) return "the options file is damaged";
    else if (ld32(kSaveManager + 0x14) >= kSlots) return "no slot is chosen";
    return text;
}

void work_on_saves(Cpu* c) {
    if (g_saves.empty()) return;
    static std::string told;
    Pending& p = g_saves.front();
    const auto now = Clock::now();
    const std::string held = save_held_back();
    if (held != told) {
        if (!held.empty()) LOG("[progress] %s waits: %s", p.file.c_str(), held.c_str());
        told = held;
    }
    if (held.empty()) {
        // the manager is free: is it done? (also by a request of the game's own since the change)
        std::error_code ec;
        const auto t = std::filesystem::last_write_time(save_file(p.file), ec);
        if (!ec && t != p.before) {
            LOG("[progress] %s written (try %d)", p.file.c_str(), p.tries);
            g_saves.erase(g_saves.begin());
            if (g_saves.empty()) say("Ge\xC3\xA4ndert und gespeichert.", "Changed and saved.");
            else g_saves.front().when = now;
            return;
        }
        if (p.running && now - p.when < std::chrono::seconds(1)) return;  // just finished: the file's time may lag behind
        if (p.running) LOG("[progress] the game has finished the request, but %s is unchanged", p.file.c_str());
        p.running = false;
    }
    if (p.tries >= 5 || (!held.empty() && now - p.when > std::chrono::seconds(60))) {
        LOG("[progress] %s was not written after %d tries%s%s", p.file.c_str(), p.tries, held.empty() ? "" : ": ", held.c_str());
        g_saves.clear();
        told.clear();
        say("Ge\xC3\xA4ndert, aber noch nicht gespeichert. Das Spiel holt es beim n\xC3\xA4""chsten Speichern nach.",
            "Changed, but not saved yet. It will be in the game's next save.");
        return;
    }
    if (!held.empty() || (p.tries && now - p.when < std::chrono::seconds(2))) return;
    p.tries++;
    p.when = now;
    st8(kSaveManager + (p.what == kSaveGame ? 0x98 : 0x99), 1);
    const bool accepted = ask_to_save(c, p.what);
    p.running = ld32(kSaveManager) == p.what;
    LOG("[progress] %s requested (try %d): %s", p.file.c_str(), p.tries, p.running ? "started" : accepted ? "only queued" : "refused");
}

void log_state(const char* when, const Status& s, const std::vector<Group>& groups) {
    if (!s.valid) { LOG("[progress] %s: no loaded slot", when); return; }
    LOG("[progress] %s: chapters %d/%d, %d%%, %d portal master stars", when, s.levels_done, s.levels, s.percent, s.stars);
    for (const Group& g : groups) {
        int full = 0, value = 0, most = 0;
        for (const Item& i : g.items) { full += i.value >= i.max; value += i.value; most += i.max; }
        LOG("[progress]   %-10s %3d of %3zu full, %4d/%d  %s%s", g.id.c_str(), full, g.items.size(), value, most, g.name_en.c_str(),
            g.id == kStoryGroup && !g.items.empty() ? (" (" + g.items[0].note + ")").c_str() : "");
    }
}

void say(const std::string& de, const std::string& en) {
    LOG("[progress] %s", en.c_str());
    std::lock_guard<std::mutex> lock(g_m);
    g_message_de = de;
    g_message_en = en;
}

// false: no backup, nothing done
bool run(Cpu* c, const World& w, const std::vector<Command>& commands, bool new_session) {
    static bool safe = false;  // there is a copy from this session
    static int safe_slot = -1;
    const bool all = std::any_of(commands.begin(), commands.end(), [](const Command& m) { return m.kind == Command::kAll; });
    if (all || new_session || !safe || safe_slot != w.slot) {
        std::string where;
        safe = backup(where);
        safe_slot = w.slot;
        if (!safe) {
            say("Die Sicherungskopie des Spielstands ist fehlgeschlagen. Es wurde nichts ge\xC3\xA4ndert.",
                "The backup of the save game failed. Nothing was changed.");
            return false;
        }
        LOG("[progress] save game copied to %s", where.c_str());
    }
    Result r;
    for (const Command& m : commands) {
        if (m.kind == Command::kAll) {
            // the story first: its own save request and this one end up in the same file
            change(c, w, kStoryGroup, false, 0, 1, r);
            for (const ZoneGroup& k : kZoneGroups) change(c, w, k.id, false, 0, 1, r);
            change(c, w, kDifficulty, false, 0, 1, r);
            change(c, w, kLevelItems, false, 0, 1, r);
            for (const ItemGroup& k : kItemGroups) change(c, w, k.id, false, 0, 1, r);
            for (const AccoladeGroup& k : kAccoladeGroups) change(c, w, k.id, false, 0, 1, r);
            change(c, w, kModes, false, 0, 1, r);
        } else if (known_group(m.group)) {
            change(c, w, m.group, m.kind == Command::kSet, m.id, m.value, r);
        } else {
            LOG("[progress] group %s cannot be changed", m.group.c_str());
        }
    }
    if (r.failed) LOG("[progress] %d entries were left out: the game did not accept them", r.failed);
    if (!r.changed) { say("Es gab nichts zu \xC3\xA4ndern.", "There was nothing to change."); return true; }
    recount(c, w);
    g_saves.clear();
    want_save(kSaveGame, "SWAPFORCE_" + std::to_string(w.slot) + ".sav");
    if (r.options) want_save(kSaveOptions, "SWAPFORCE_OPTIONS.sav");
    LOG("[progress] %d changes", r.changed);
    say("Ge\xC3\xA4ndert, das Spiel speichert \xE2\x80\xA6", "Changed, the game is saving \xE2\x80\xA6");
    return true;
}

// ---------------------------------------------------------------- tests
struct Test {
    uint64_t frame = 0, again = 0;
    int step = -1;  // -1 unused, 0 waits, 1 log after the change, 2 log later
    std::string commands;
    bool all = false;
    Test() {
        if (const char* e = getenv("WWHD_TEST_COMPLETE"); e && *e) {
            frame = strtoull(e, nullptr, 10);
            all = true;
            step = 0;
        } else if (const char* p = getenv("WWHD_TEST_PROGRESS"); p && *p) {
            const std::string s = p;
            frame = strtoull(p, nullptr, 10);
            if (const size_t colon = s.find(':'); colon != std::string::npos) commands = s.substr(colon + 1);
            step = 0;
        }
    }
} g_test;

void test_queue() {
    if (g_test.all) complete_all();
    const std::string& s = g_test.commands;
    for (size_t at = 0; at < s.size();) {
        const size_t end = std::min(s.find(';', at), s.size());
        const std::string m = s.substr(at, end - at);
        at = end + 1;
        const size_t eq = m.find('=');
        if (eq == std::string::npos) continue;
        const std::string group = m.substr(0, eq), what = m.substr(eq + 1);
        const size_t comma = what.find(',');
        if (what == "all" || what == "none") set_group(group, what == "all");
        else if (comma != std::string::npos) set(group, atoi(what.c_str()), atoi(what.c_str() + comma + 1));
    }
}

std::atomic<bool> g_wake{g_test.step >= 0};  // nothing to do otherwise: the check each frame costs one load

void step(Cpu* c) {
    work_on_saves(c);
    static Clock::time_point last, waiting;
    static bool was_on = false, session_new = true;
    const uint64_t frame = render::frame_count();
    const Clock::time_point now = Clock::now();
    bool on, any;
    {
        std::lock_guard<std::mutex> lock(g_m);
        if (g_on && now > g_until) g_on = false;  // the menu was closed
        on = g_on;
        any = !g_queue.empty();
        if (!on && was_on && !any) g_status = Status(), g_groups.clear();
        if (!on && !any && g_test.step < 0 && g_saves.empty()) g_wake = false;
    }
    if (on && !was_on) session_new = true;
    const bool test = (g_test.step == 0 && frame >= g_test.frame) || g_test.step == 1 || (g_test.step == 2 && frame >= g_test.again);
    const bool due = (on && !was_on) || ((on || test) && now - last >= std::chrono::milliseconds(500)) || g_test.step == 1;
    was_on = on;
    if (!any && !due) return;

    // a save that is being written must neither be copied half nor get changes in between
    if (any && (swap_fs_writing() || ld32(kSaveManager))) {
        if (waiting == Clock::time_point()) waiting = now;
        // the manager's state alone does not block for ever; an open file does
        if (swap_fs_writing() || now - waiting < std::chrono::seconds(5)) return;
    }
    waiting = {};
    last = now;

    std::vector<Command> commands;
    {
        std::lock_guard<std::mutex> lock(g_m);
        commands.swap(g_queue);
    }
    World w;
    Status s;
    std::vector<Group> groups;
    if (find_world(c, w)) {
        if (!commands.empty() && run(c, w, commands, session_new)) session_new = false;
        groups = snapshot(c, w, s);
    } else if (!commands.empty()) {
        say("Daf\xC3\xBCr muss ein Spielstand geladen und Holzhausen erreicht sein. Es wurde nichts ge\xC3\xA4ndert.",
            "This needs a loaded save game that has reached Woodburrow. Nothing was changed.");
    }
    {
        std::lock_guard<std::mutex> lock(g_m);
        g_status = s;
        g_groups = groups;
    }
    if (g_test.step == 0 && test && s.valid) {
        log_state("before", s, groups);
        test_queue();
        g_test.step = 1;
    } else if (g_test.step == 1 && !commands.empty()) {
        log_state("after", s, groups);
        g_test.again = frame + 600;
        g_test.step = 2;
    } else if (g_test.step == 1 && !any) {  // there were no commands
        g_test.step = -1;
    } else if (g_test.step == 2 && test) {
        log_state("600 frames later", s, groups);
        g_test.step = -1;
    }
}

void queue(Command m) {
    std::lock_guard<std::mutex> lock(g_m);
    if (g_queue.size() < 512) g_queue.push_back(std::move(m));
    g_wake = true;
}
}  // namespace

namespace progress_cheat {
Status status() {
    std::lock_guard<std::mutex> lock(g_m);
    return g_status;
}
std::vector<Group> groups() {
    std::lock_guard<std::mutex> lock(g_m);
    return g_groups;
}
void request(bool on) {
    std::lock_guard<std::mutex> lock(g_m);
    g_on = on;
    g_until = Clock::now() + std::chrono::milliseconds(1500);
    g_wake = true;
}
std::string message() {
    std::lock_guard<std::mutex> lock(g_m);
    return tr(g_message_de.c_str(), g_message_en.c_str());
}
void set(const std::string& group, int id, int value) { queue({Command::kSet, group, id, value}); }
void set_group(const std::string& group, bool complete) { queue({Command::kGroup, group, 0, complete}); }
void complete_all() { queue({Command::kAll, "", 0, 1}); }
}  // namespace progress_cheat

void progress_cheat_init() {
    if (g_test.step >= 0) LOG("[progress] test at frame %llu", (unsigned long long)g_test.frame);
}

void progress_cheat_frame(Cpu* c) {
    if (!g_wake.load(std::memory_order_relaxed)) return;
    const Cpu saved = *c;
    step(c);
    const uint32_t core = c->core;
    *c = saved;
    c->core = core;
}
