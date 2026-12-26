// nsyshid with one device: an emulated Portal of Power (USB 1430:0150).
//
// Figures are 1 KiB tag images in <save dir>/portal/*.sky; the game's changes (experience, money) are
// written back. active.txt there names those standing on the portal; without it the first two images
// (by name) do. If the folder does not exist, it is created with one blank SWAP Force character (Wash
// Buckler: top and bottom are two tags). The menu's Portal page places others (portal.h).
// WWHD_TEST_PORTAL=<TV frame>:<name>[%...] places a character then (halves: "Top name/Bottom name").
// Magic items, packs and sidekicks join the character: "600:Dark Spyro%1200:Terrabite".
//
// Protocol: the game sends 32-byte reports starting with a command letter (HIDSetReport) and polls
// 32-byte reports (HIDRead): answers to its commands, otherwise the status 'S' of the 16 slots.
// WWHD_NO_PORTAL=1: no portal is connected.
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <filesystem>
#include <mutex>
#include <random>
#include <string>
#include <thread>
#include <vector>

#include "../platform/host.h"
#include "../runtime.h"
#include "../savestate.h"
#include "portal.h"

namespace render { uint64_t frame_count(); }

namespace {
constexpr int kSlots = 16, kTagSize = 0x400, kBlocks = kTagSize / 16;
constexpr uint32_t kHandle = 0x11;
using Report = std::array<uint8_t, 32>;

enum : uint8_t { kAbsent = 0, kPresent = 1, kRemoved = 2, kAdded = 3 };
struct Slot {
    std::string path;
    std::array<uint8_t, kTagSize> tag{};
    bool used = false;
    uint8_t status = kAbsent;
    std::deque<uint8_t> queued;  // status changes, each reported once
};

std::mutex g_m;
Slot g_slot[kSlots];
std::deque<Report> g_answers;
bool g_active = false;
int g_last_slot = -1;  // figures take turns through the slots, as hands do
uint8_t g_counter = 0;

void le16(uint8_t* p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
void le32(uint8_t* p, uint32_t v) { le16(p, (uint16_t)v); le16(p + 2, (uint16_t)(v >> 16)); }

uint16_t crc16(const uint8_t* p, size_t n) {  // CCITT, start 0xFFFF
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < n; i++) {
        crc ^= (uint16_t)(p[i] << 8);
        for (int b = 0; b < 8; b++) crc = (crc & 0x8000) ? (uint16_t)(crc << 1 ^ 0x1021) : (uint16_t)(crc << 1);
    }
    return crc;
}

// a tag that has never been played with
std::array<uint8_t, kTagSize> blank_tag(uint16_t id, uint16_t variant) {
    std::array<uint8_t, kTagSize> t{};
    le32(&t[0x36], 0x690F0F0F);  // sector access bits
    for (int s = 1; s < 16; s++) le32(&t[s * 0x40 + 0x36], 0x69080F7F);
    std::random_device rd;
    for (int i = 0; i < 4; i++) t[i] = (uint8_t)rd();
    t[4] = t[0] ^ t[1] ^ t[2] ^ t[3];
    t[5] = 0x81; t[6] = 0x01; t[7] = 0x0F;
    le16(&t[0x10], id);
    le16(&t[0x1C], variant);
    le16(&t[0x1E], crc16(t.data(), 0x1E));
    return t;
}

void write_tag(const std::string& path, const std::array<uint8_t, kTagSize>& t) {
    if (FILE* f = fopen(path.c_str(), "wb")) {
        fwrite(t.data(), 1, t.size(), f);
        fclose(f);
    } else {
        LOG("[portal] cannot write %s", path.c_str());
    }
}

std::string folder() { return config::save_dir + "/portal"; }

void save_active() {  // g_m held
    if (FILE* f = fopen((folder() + "/active.txt").c_str(), "wb")) {
        for (Slot& s : g_slot)
            if (s.used) fprintf(f, "%s\n", std::filesystem::path(s.path).filename().string().c_str());
        fclose(f);
    }
}

// g_m held. delay: status reports to wait first, so the game sees the previous figure leave
bool put(const std::string& path, int delay) {
    for (Slot& s : g_slot)
        if (s.used && s.path == path) return true;
    std::array<uint8_t, kTagSize> tag;
    FILE* f = fopen(path.c_str(), "rb");
    if (!f) return false;
    const size_t got = fread(tag.data(), 1, kTagSize, f);
    fclose(f);
    if (got != kTagSize) { LOG("[portal] %s is not a 1 KiB tag image", path.c_str()); return false; }
    for (int k = 1; k <= kSlots; k++) {
        const int n = (g_last_slot + k) % kSlots;
        Slot& s = g_slot[n];
        if (s.used || s.status != kAbsent || !s.queued.empty()) continue;
        s.tag = tag;
        s.path = path;
        s.used = true;
        s.queued.assign((size_t)delay, kAbsent);
        s.queued.push_back(kAdded);
        s.queued.push_back(kPresent);
        g_last_slot = n;
        LOG("[portal] slot %d: figure %u variant %04X", n, tag[0x10] | tag[0x11] << 8, tag[0x1C] | tag[0x1D] << 8);
        return true;
    }
    LOG("[portal] no free slot");
    return false;
}

void take(int n) {  // g_m held
    Slot& s = g_slot[n];
    if (!s.used) return;
    s.used = false;
    s.queued = {kRemoved, kAbsent};
    LOG("[portal] slot %d: removed", n);
}

void load_figures() {
    namespace fs = std::filesystem;
    const std::string dir = folder();
    std::error_code ec;
    if (!fs::exists(dir, ec)) {
        fs::create_directories(dir, ec);
        write_tag(dir + "/Wash Buckler (Top).sky", blank_tag(2015, 0x2000));
        write_tag(dir + "/Wash Buckler (Bottom).sky", blank_tag(1015, 0x2000));
    }
    std::vector<std::string> files;
    if (FILE* f = fopen((dir + "/active.txt").c_str(), "rb")) {
        char line[256];
        while (fgets(line, sizeof line, f)) {
            line[strcspn(line, "\r\n")] = 0;
            if (*line) files.push_back(dir + "/" + line);
        }
        fclose(f);
    } else {
        for (auto& e : fs::directory_iterator(dir, ec))
            if (e.is_regular_file(ec) && e.path().extension() == ".sky") files.push_back(dir + "/" + e.path().filename().string());
        std::sort(files.begin(), files.end());
        if (files.size() > 2) files.resize(2);
    }
    for (auto& p : files) put(p, 0);
}

void test_place() {
    static const char* e = getenv("WWHD_TEST_PORTAL");
    if (!e) return;
    const unsigned long long at = strtoull(e, (char**)&e, 10);
    static unsigned long long due = at;
    static std::string rest = e;
    (void)at;
    e = nullptr;
    static bool run = true;
    if (run) {
        run = false;
        std::thread([] {
            std::string s = rest;
            unsigned long long frame = due;
            while (!s.empty() && s[0] == ':') {
                const size_t end = s.find('%');
                std::string what = s.substr(1, end == std::string::npos ? std::string::npos : end - 1);
                while (render::frame_count() < frame) std::this_thread::sleep_for(std::chrono::milliseconds(20));
                std::vector<const portal::Figure*> v;
                const size_t slash = what.find('/');
                for (const portal::Figure& f : portal::catalog()) {
                    if (slash == std::string::npos ? f.kind >= portal::kCharacter && what == f.name
                                                   : (f.kind == portal::kTop && what.substr(0, slash) == f.name) ||
                                                         (f.kind == portal::kBottom && what.substr(slash + 1) == f.name))
                        v.push_back(&f);
                }
                LOG("[portal] test at frame %llu: %s (%zu figures)", frame, what.c_str(), v.size());
                portal::place(v, v.empty() || !portal::is_accessory(v[0]->id));  // an accessory joins the character
                if (end == std::string::npos) break;
                s = s.substr(end + 1);
                char* p;
                frame = strtoull(s.c_str(), &p, 10);
                s = p;
            }
        }).detach();
    }
}

Report status_report() {  // g_m held
    uint32_t bits = 0;
    for (int i = kSlots - 1; i >= 0; i--) {
        Slot& s = g_slot[i];
        if (!s.queued.empty()) { s.status = s.queued.front(); s.queued.pop_front(); }
        bits = bits << 2 | s.status;
    }
    Report r{};
    r[0] = 'S';
    le32(&r[1], bits);
    r[5] = g_counter++;
    r[6] = 1;
    return r;
}

void command(const uint8_t* data, uint32_t n) {  // g_m held; commands are as short as 1 byte
    if (!n) return;
    uint8_t d[32] = {};
    memcpy(d, data, std::min<uint32_t>(n, 32));
    Report r{};
    r[0] = d[0];
    switch (d[0]) {
    case 'A': {  // activate; figures are announced once
        const bool was = g_active;
        g_active = d[1] != 0;
        r[1] = d[1]; r[2] = 0xFF; r[3] = 0x77;
        if (g_active && !was)
            for (Slot& s : g_slot) {
                s.status = kAbsent;
                s.queued.clear();
                if (s.used) s.queued = {kAdded, kPresent};
            }
        break;
    }
    case 'J': break;                                    // fade a side light: empty answer
    case 'M': r[1] = d[1]; r[2] = 0; r[3] = 0x19; break;  // speaker: none
    case 'R': r[1] = 0x02; r[2] = 0x1B; break;            // reset / firmware
    case 'Q': case 'W': {
        const int i = d[1] & 0xF, b = d[2];
        Slot& s = g_slot[i];
        const bool ok = s.used && b < kBlocks;
        r[1] = (uint8_t)(ok ? 0x10 | i : i);
        r[2] = (uint8_t)b;
        if (ok && d[0] == 'Q') memcpy(&r[3], &s.tag[b * 16], 16);
        if (ok && d[0] == 'W' && n >= 19) {
            memcpy(&s.tag[b * 16], d + 3, 16);
            write_tag(s.path, s.tag);
        }
        break;
    }
    default: return;  // 'C', 'L' (lights), 'S', 'V': no answer
    }
    g_answers.push_back(r);
}

// WWHD_TRACE_PORTAL=1 logs the reports
bool tracing() { static const bool on = getenv("WWHD_TRACE_PORTAL") != nullptr; return on; }
void trace_report(const char* dir, const uint8_t* d, uint32_t n) {
    char s[100];
    int k = 0;
    for (uint32_t i = 1; i < n && i < 20; i++) k += snprintf(s + k, sizeof s - k, " %02X", d[i]);
    LOG("[portal] %s %c%s", dir, d[0] >= 32 && d[0] < 127 ? d[0] : '?', s);
}

bool enabled() { return getenv("WWHD_NO_PORTAL") == nullptr; }
uint32_t g_client = 0, g_callback = 0;

// tell the game about the portal, as the USB driver's thread does
void attach_thread() {
    Cpu* c = threads::make_service_cpu("USB HID");
    host::set_thread_name("USB HID");
    std::this_thread::sleep_for(std::chrono::milliseconds(200));
    threads::service_begin();
    // HIDDevice: +0 handle, +4 instance, +8 vendor, +A product (little endian), +C interface, +D subclass,
    // +E protocol, +10 max input report, +12 max output report
    const uint32_t dev = mem::host_alloc(0x20, 32);
    st32(dev, kHandle);
    st32(dev + 4, 1);
    st16(dev + 8, __builtin_bswap16(0x1430));
    st16(dev + 0xA, __builtin_bswap16(0x0150));
    st16(dev + 0x10, 0x20);
    st16(dev + 0x12, 0x20);
    const bool took = threads::ensure_core();
    const uint32_t kept = guest_call(c, g_callback, {g_client, dev, 1});
    if (took) threads::release_core();
    threads::service_end();
    LOG("[portal] attached (accepted: %u)", kept);
}
}  // namespace

HLE(nsyshid, HIDAddClient) {
    g_client = arg(c, 0);
    g_callback = arg(c, 1);
    if (enabled()) {
        {
            std::lock_guard<std::mutex> lk(g_m);
            load_figures();
        }
        test_place();
        std::thread(attach_thread).detach();
    }
    ret(c, 0);
}
HLE(nsyshid, HIDDelClient) { ret(c, 0); }
HLE(nsyshid, HIDSetProtocol) { ret(c, 0); }
HLE(nsyshid, HIDSetIdle) { ret(c, 0); }

// transfers without a callback block; with one the result goes to it: (handle, error, buffer, bytes, user)
static void finish(Cpu* c, uint32_t handle, uint32_t buf, uint32_t n, uint32_t cb, uint32_t user) {
    if (cb) {
        guest_call(c, cb, {handle, 0, buf, n, user});
        ret(c, 0);
    } else {
        ret(c, n);
    }
}
HLE(nsyshid, HIDSetReport) {  // (handle, type, id, data, length, callback, user)
    const uint32_t handle = arg(c, 0), data = arg(c, 3), n = arg(c, 4), cb = arg(c, 5), user = arg(c, 6);
    {
        std::lock_guard<std::mutex> lk(g_m);
        if (tracing()) trace_report("<-", mem::ptr(data), n);
        command(mem::ptr(data), n);
    }
    finish(c, handle, data, n, cb, user);
}
HLE(nsyshid, HIDRead) {  // (handle, buffer, length, callback, user)
    bool waiting;
    {
        std::lock_guard<std::mutex> lk(g_m);
        waiting = !g_answers.empty();
    }
    // the portal reports its status about every 20 ms
    threads::park_sleep_until(std::chrono::steady_clock::now() + std::chrono::milliseconds(waiting ? 2 : 20));
    // only now: a save state loaded during the sleep has replaced the registers
    const uint32_t handle = arg(c, 0), buf = arg(c, 1), n = std::min<uint32_t>(arg(c, 2), 32), cb = arg(c, 3), user = arg(c, 4);
    Report r;
    {
        std::lock_guard<std::mutex> lk(g_m);
        if (g_answers.empty()) r = status_report();
        else { r = g_answers.front(); g_answers.pop_front(); }
    }
    if (tracing()) {  // the status only when it changes
        static uint32_t last = 0xFFFFFFFFu;
        uint32_t bits;
        memcpy(&bits, &r[1], 4);
        if (r[0] != 'S' || bits != last) trace_report("->", r.data(), 32);
        if (r[0] == 'S') last = bits;
    }
    memcpy(mem::ptr(buf), r.data(), n);
    finish(c, handle, buf, n, cb, user);
}

// ---------------------------------------------------------------- placing figures (portal.h)
namespace portal {
const std::vector<Figure>& catalog() {
    static const std::vector<Figure> v = {
        {2000, 0x2000, kTop, "Boom Jet"},
        {2001, 0x2000, kTop, "Free Ranger"},
        {2002, 0x2000, kTop, "Rubble Rouser"},
        {2003, 0x2000, kTop, "Doom Stone"},
        {2004, 0x2000, kTop, "Blast Zone"},
        {2005, 0x2000, kTop, "Fire Kraken"},
        {2006, 0x2000, kTop, "Stink Bomb"},
        {2007, 0x2000, kTop, "Grilla Drilla"},
        {2008, 0x2000, kTop, "Hoot Loop"},
        {2009, 0x2000, kTop, "Trap Shadow"},
        {2010, 0x2000, kTop, "Magna Charge"},
        {2011, 0x2000, kTop, "Spy Rise"},
        {2012, 0x2000, kTop, "Night Shift"},
        {2013, 0x2000, kTop, "Rattle Shake"},
        {2014, 0x2000, kTop, "Freeze Blade"},
        {2015, 0x2000, kTop, "Wash Buckler"},
        {1000, 0x2000, kBottom, "Boom Jet"},
        {1001, 0x2000, kBottom, "Free Ranger"},
        {1002, 0x2000, kBottom, "Rubble Rouser"},
        {1003, 0x2000, kBottom, "Doom Stone"},
        {1004, 0x2000, kBottom, "Blast Zone"},
        {1005, 0x2000, kBottom, "Fire Kraken"},
        {1006, 0x2000, kBottom, "Stink Bomb"},
        {1007, 0x2000, kBottom, "Grilla Drilla"},
        {1008, 0x2000, kBottom, "Hoot Loop"},
        {1009, 0x2000, kBottom, "Trap Shadow"},
        {1010, 0x2000, kBottom, "Magna Charge"},
        {1011, 0x2000, kBottom, "Spy Rise"},
        {1012, 0x2000, kBottom, "Night Shift"},
        {1013, 0x2000, kBottom, "Rattle Shake"},
        {1014, 0x2000, kBottom, "Freeze Blade"},
        {1015, 0x2000, kBottom, "Wash Buckler"},
        {3000, 0x2000, kCharacter, "Scratch"},
        {3001, 0x2000, kCharacter, "Pop Thorn"},
        {3002, 0x2000, kCharacter, "Slobber Tooth"},
        {3003, 0x2000, kCharacter, "Scorp"},
        {3004, 0x2000, kCharacter, "Fryno"},
        {3005, 0x2000, kCharacter, "Smolderdash"},
        {3006, 0x2000, kCharacter, "Bumble Blast"},
        {3007, 0x2000, kCharacter, "Zoo Lou"},
        {3008, 0x2000, kCharacter, "Dune Bug"},
        {3009, 0x2000, kCharacter, "Star Strike"},
        {3010, 0x2000, kCharacter, "Countdown"},
        {3011, 0x2000, kCharacter, "Wind-Up"},
        {3012, 0x2000, kCharacter, "Roller Brawl"},
        {3013, 0x2000, kCharacter, "Grim Creeper"},
        {3014, 0x2000, kCharacter, "Rip Tide"},
        {3015, 0x2000, kCharacter, "Punk Shock"},
        {100, 0x0000, kCharacter, "Jet Vac"},
        {101, 0x0000, kCharacter, "Swarm"},
        {102, 0x0000, kCharacter, "Crusher"},
        {103, 0x0000, kCharacter, "Flashwing"},
        {104, 0x0000, kCharacter, "Hot Head"},
        {105, 0x0000, kCharacter, "Hot Dog"},
        {106, 0x0000, kCharacter, "Chill"},
        {107, 0x0000, kCharacter, "Thumpback"},
        {108, 0x0000, kCharacter, "Pop Fizz"},
        {109, 0x0000, kCharacter, "Ninjini"},
        {110, 0x0000, kCharacter, "Bouncer"},
        {111, 0x0000, kCharacter, "Sprocket"},
        {112, 0x0000, kCharacter, "Tree Rex"},
        {113, 0x0000, kCharacter, "Shroomboom"},
        {114, 0x0000, kCharacter, "Eye Brawl"},
        {115, 0x0000, kCharacter, "Fright Rider"},
        {0, 0x0000, kCharacter, "Whirlwind"},
        {1, 0x0000, kCharacter, "Sonic Boom"},
        {2, 0x0000, kCharacter, "Warnado"},
        {3, 0x0000, kCharacter, "Lightning Rod"},
        {4, 0x0000, kCharacter, "Bash"},
        {5, 0x0000, kCharacter, "Terrafin"},
        {6, 0x0000, kCharacter, "Dino Rang"},
        {7, 0x0000, kCharacter, "Prism Break"},
        {8, 0x0000, kCharacter, "Sunburn"},
        {9, 0x0000, kCharacter, "Eruptor"},
        {10, 0x0000, kCharacter, "Ignitor"},
        {11, 0x0000, kCharacter, "Flameslinger"},
        {12, 0x0000, kCharacter, "Zap"},
        {13, 0x0000, kCharacter, "Wham Shell"},
        {14, 0x0000, kCharacter, "Gill Grunt"},
        {15, 0x0000, kCharacter, "Slam Bam"},
        {16, 0x0000, kCharacter, "Spyro"},
        {17, 0x0000, kCharacter, "Voodood"},
        {18, 0x0000, kCharacter, "Double Trouble"},
        {19, 0x0000, kCharacter, "Trigger Happy"},
        {20, 0x0000, kCharacter, "Drobot"},
        {21, 0x0000, kCharacter, "Drill Sergeant"},
        {22, 0x0000, kCharacter, "Boomer"},
        {23, 0x0000, kCharacter, "Wrecking Ball"},
        {24, 0x0000, kCharacter, "Camo"},
        {25, 0x0000, kCharacter, "Zook"},
        {26, 0x0000, kCharacter, "Stealth Elf"},
        {27, 0x0000, kCharacter, "Stump Smash"},
        {28, 0x0000, kCharacter, "Dark Spyro"},
        {29, 0x0000, kCharacter, "Hex"},
        {30, 0x0000, kCharacter, "Chop Chop"},
        {31, 0x0000, kCharacter, "Ghost Roaster"},
        {32, 0x0000, kCharacter, "Cynder"},
        {200, 0x0000, kItem, "Anvil Rain"},
        {201, 0x0000, kItem, "Hidden Treasure"},
        {202, 0x0000, kItem, "Healing Elixir"},
        {203, 0x0000, kItem, "Ghost Pirate Swords"},
        {204, 0x0000, kItem, "Time Twist Hourglass"},
        {205, 0x0000, kItem, "Sky Iron Shield"},
        {206, 0x0000, kItem, "Winged Boots"},
        {207, 0x0000, kItem, "Sparx the Dragonfly"},
        {208, 0x0000, kItem, "Dragonfire Cannon"},
        {209, 0x0000, kItem, "Scorpion Striker"},
        {404, 0x0000, kCharacter, "Legendary Bash", "Legend\xC3\xA4r"},  // the game itself gives these four their deco
        {416, 0x0000, kCharacter, "Legendary Spyro", "Legend\xC3\xA4r"},
        {419, 0x0000, kCharacter, "Legendary Trigger Happy", "Legend\xC3\xA4r"},
        {430, 0x0000, kCharacter, "Legendary Chop Chop", "Legend\xC3\xA4r"},
        {505, 0x0000, kSidekick, "Terrabite"},
        {514, 0x0000, kSidekick, "Gill Runt"},
        {519, 0x0000, kSidekick, "Trigger Snappy"},
        {526, 0x0000, kSidekick, "Whisper Elf"},
        {540, 0x0000, kSidekick, "Barkley"},
        {541, 0x0000, kSidekick, "Thumpling"},
        {542, 0x0000, kSidekick, "Mini-Jini"},
        {543, 0x0000, kSidekick, "Eye Small"},
        {3200, 0x2000, kItem, "Battle Hammer"},
        {3201, 0x2000, kItem, "Sky Diamond"},
        {3202, 0x2000, kItem, "Platinum Sheep"},
        {3203, 0x2000, kItem, "Groove Machine"},
        {3204, 0x2000, kItem, "UFO Hat"},
        // toydata.pak: only the packs of 2013 have an _unlockedZone; the older ones work as magic items here
        {3300, 0x2000, kPack, "Sheep Wreck Island", "schaltet Level frei"},
        {3301, 0x2000, kPack, "Tower of Time", "schaltet Level frei"},
        {3302, 0x2000, kPack, "Fiery Forge", "schaltet Arena frei"},
        {3303, 0x2000, kPack, "Arkeyan Crossbow", "schaltet Arena frei"},
        {300, 0x0000, kPack, "Dragons Peak", "magischer Effekt"},
        {301, 0x0000, kPack, "Empire of Ice", "magischer Effekt"},
        {302, 0x0000, kPack, "Pirate Seas", "magischer Effekt"},
        {303, 0x0000, kPack, "Darklight Crypt", "magischer Effekt"},
        {304, 0x0000, kPack, "Volcanic Vault", "magischer Effekt"},
        // Variants, from the CVariantIdentifiers of toydata.pak: year << 12 (0: 2011, 1: 2012, 2: 2013) | 0x800 wow pow |
        // 0x400 other deco | 0x200 LightCore | EDecoID
        {2001, 0x2403, kTop, "Legendary Free Ranger", "Legend\xC3\xA4r"},
        {2004, 0x2402, kTop, "Dark Blast Zone", "Dunkel"},
        {2005, 0x2402, kTop, "Jade Fire Kraken", "Spezial"},
        {2008, 0x2402, kTop, "Enchanted Hoot Loop", "Spezial"},
        {2010, 0x2402, kTop, "Nitro Magna Charge", "Spezial"},
        {2012, 0x2403, kTop, "Legendary Night Shift", "Legend\xC3\xA4r"},
        {2013, 0x2402, kTop, "Quick Draw Rattle Shake", "Spezial"},
        {2014, 0x2402, kTop, "Nitro Freeze Blade", "Spezial"},
        {2015, 0x2402, kTop, "Dark Wash Buckler", "Dunkel"},
        {1001, 0x2403, kBottom, "Legendary Free Ranger", "Legend\xC3\xA4r"},
        {1004, 0x2402, kBottom, "Dark Blast Zone", "Dunkel"},
        {1005, 0x2402, kBottom, "Jade Fire Kraken", "Spezial"},
        {1008, 0x2402, kBottom, "Enchanted Hoot Loop", "Spezial"},
        {1010, 0x2402, kBottom, "Nitro Magna Charge", "Spezial"},
        {1012, 0x2403, kBottom, "Legendary Night Shift", "Legend\xC3\xA4r"},
        {1013, 0x2402, kBottom, "Quick Draw Rattle Shake", "Spezial"},
        {1014, 0x2402, kBottom, "Nitro Freeze Blade", "Spezial"},
        {1015, 0x2402, kBottom, "Dark Wash Buckler", "Dunkel"},
        {3002, 0x2402, kCharacter, "Dark Slobber Tooth", "Dunkel"},
        {3005, 0x2206, kCharacter, "LightCore Smolderdash", "LightCore"},
        {3006, 0x2206, kCharacter, "LightCore Bumble Blast", "LightCore"},
        {3006, 0x2402, kCharacter, "Jolly Bumble Blast", "Spezial"},
        {3007, 0x2403, kCharacter, "Legendary Zoo Lou", "Legend\xC3\xA4r"},
        {3009, 0x2206, kCharacter, "LightCore Star Strike", "LightCore"},
        {3009, 0x2602, kCharacter, "Enchanted Star Strike", "Spezial"},
        {3010, 0x2206, kCharacter, "LightCore Countdown", "LightCore"},
        {3010, 0x2402, kCharacter, "Kickoff Countdown", "Spezial"},
        {3011, 0x2404, kCharacter, "Gear Head Wind-Up", "VV"},
        {3013, 0x2206, kCharacter, "LightCore Grim Creeper", "LightCore"},
        {3013, 0x2603, kCharacter, "Legendary Grim Creeper", "Legend\xC3\xA4r"},
        {100, 0x1206, kCharacter, "LightCore Jet Vac", "LightCore"},
        {100, 0x1403, kCharacter, "Legendary Jet Vac", "Legend\xC3\xA4r"},
        {100, 0x2805, kCharacter, "Turbo Jet Vac", "Serie 2"},
        {102, 0x1602, kCharacter, "Granite Crusher", "Spezial"},
        {103, 0x1402, kCharacter, "Jade Flashwing", "Spezial"},
        {103, 0x2206, kCharacter, "LightCore Flashwing", "LightCore"},
        {104, 0x1213, kCharacter, "Sparkle Hot Head", "Selten"},
        {105, 0x1015, kCharacter, "Color Change Hot Dog", "Selten"},
        {105, 0x1402, kCharacter, "Molten Hot Dog", "Spezial"},
        {105, 0x2805, kCharacter, "Fire Bone Hot Dog", "Serie 2"},
        {106, 0x1206, kCharacter, "LightCore Chill", "LightCore"},
        {106, 0x1603, kCharacter, "Legendary Chill", "Legend\xC3\xA4r"},
        {106, 0x2805, kCharacter, "Blizzard Chill", "Serie 2"},
        {108, 0x1206, kCharacter, "LightCore Pop Fizz", "LightCore"},
        {108, 0x1402, kCharacter, "Punch Pop Fizz", "Spezial"},
        {108, 0x2805, kCharacter, "Super Gulp Pop Fizz", "Serie 2"},
        {109, 0x1602, kCharacter, "Scarlet Ninjini", "Spezial"},
        {110, 0x1603, kCharacter, "Legendary Bouncer", "Legend\xC3\xA4r"},
        {111, 0x1013, kCharacter, "Sparkle Sprocket", "Selten"},
        {111, 0x2805, kCharacter, "Heavy Duty Sprocket", "Serie 2"},
        {112, 0x1602, kCharacter, "Gnarly Tree Rex", "Spezial"},
        {113, 0x1206, kCharacter, "LightCore Shroomboom", "LightCore"},
        {114, 0x1214, kCharacter, "Iridescent Eye Brawl", "Selten"},
        {115, 0x1011, kCharacter, "Glow in the Dark Fright Rider", "Selten"},
        {0, 0x1801, kCharacter, "Series 2 Whirlwind", "Serie 2"},
        {0, 0x1812, kCharacter, "Stone Whirlwind", "Selten"},
        {0, 0x1C02, kCharacter, "Polar Whirlwind", "Spezial"},
        {0, 0x2805, kCharacter, "Horn Blast Whirlwind", "Serie 3"},
        {1, 0x1801, kCharacter, "Series 2 Sonic Boom", "Serie 2"},
        {1, 0x1811, kCharacter, "Glow in the Dark Sonic Boom", "Selten"},
        {1, 0x1813, kCharacter, "Sparkle Sonic Boom", "Selten"},
        {2, 0x2206, kCharacter, "LightCore Warnado", "LightCore"},
        {3, 0x1801, kCharacter, "Series 2 Lightning Rod", "Serie 2"},
        {3, 0x1814, kCharacter, "Iridescent Lightning Rod", "Selten"},
        {4, 0x1801, kCharacter, "Series 2 Bash", "Serie 2"},
        {5, 0x1801, kCharacter, "Series 2 Terrafin", "Serie 2"},
        {5, 0x2805, kCharacter, "Knockout Terrafin", "Serie 3"},
        {7, 0x1206, kCharacter, "LightCore Prism Break", "LightCore"},
        {7, 0x1214, kCharacter, "Flocked Prism Break", "Selten"},
        {7, 0x1801, kCharacter, "Series 2 Prism Break", "Serie 2"},
        {7, 0x2805, kCharacter, "Hyper Beam Prism Break", "Serie 3"},
        {9, 0x1206, kCharacter, "LightCore Eruptor", "LightCore"},
        {9, 0x1801, kCharacter, "Series 2 Eruptor", "Serie 2"},
        {9, 0x1814, kCharacter, "Flocked Eruptor", "Selten"},
        {9, 0x2805, kCharacter, "Lava Barf Eruptor", "Serie 3"},
        {9, 0x2C02, kCharacter, "Volcanic Eruptor", "Spezial"},
        {10, 0x1801, kCharacter, "Series 2 Ignitor", "Serie 2"},
        {10, 0x1C03, kCharacter, "Legendary Ignitor", "Legend\xC3\xA4r"},
        {11, 0x1002, kCharacter, "Special Flameslinger", "Spezial"},
        {11, 0x1801, kCharacter, "Series 2 Flameslinger", "Serie 2"},
        {12, 0x1801, kCharacter, "Series 2 Zap", "Serie 2"},
        {13, 0x2206, kCharacter, "LightCore Wham Shell", "LightCore"},
        {14, 0x1801, kCharacter, "Series 2 Gill Grunt", "Serie 2"},
        {14, 0x2805, kCharacter, "Anchors Away Gill Grunt", "Serie 3"},
        {15, 0x1801, kCharacter, "Series 2 Slam Bam", "Serie 2"},
        {15, 0x1C03, kCharacter, "Legendary Slam Bam", "Legend\xC3\xA4r"},
        {16, 0x1801, kCharacter, "Series 2 Spyro", "Serie 2"},
        {16, 0x2805, kCharacter, "Mega Ram Spyro", "Serie 3"},
        {16, 0x2C02, kCharacter, "Dark Mega Ram Spyro", "Dunkel"},
        {18, 0x1801, kCharacter, "Series 2 Double Trouble", "Serie 2"},
        {18, 0x1C02, kCharacter, "Royal Double Trouble", "Spezial"},
        {19, 0x1801, kCharacter, "Series 2 Trigger Happy", "Serie 2"},
        {19, 0x2805, kCharacter, "Big Bang Trigger Happy", "Serie 3"},
        {19, 0x2C02, kCharacter, "Springtime Trigger Happy", "Spezial"},
        {20, 0x1206, kCharacter, "LightCore Drobot", "LightCore"},
        {20, 0x1801, kCharacter, "Series 2 Drobot", "Serie 2"},
        {21, 0x1801, kCharacter, "Series 2 Drill Sergeant", "Serie 2"},
        {23, 0x1801, kCharacter, "Series 2 Wrecking Ball", "Serie 2"},
        {23, 0x1814, kCharacter, "Iridescent Wrecking Ball", "Selten"},
        {24, 0x2805, kCharacter, "Thorn Horn Camo", "Serie 2"},
        {25, 0x1801, kCharacter, "Series 2 Zook", "Serie 2"},
        {25, 0x1812, kCharacter, "Stone Zook", "Selten"},
        {26, 0x1801, kCharacter, "Series 2 Stealth Elf", "Serie 2"},
        {26, 0x1C03, kCharacter, "Legendary Stealth Elf", "Legend\xC3\xA4r"},
        {26, 0x2805, kCharacter, "Ninja Stealth Elf", "Serie 3"},
        {26, 0x2C02, kCharacter, "Dark Stealth Elf", "Dunkel"},
        {27, 0x1801, kCharacter, "Series 2 Stump Smash", "Serie 2"},
        {27, 0x1814, kCharacter, "Flocked Stump Smash", "Selten"},
        {29, 0x1206, kCharacter, "LightCore Hex", "LightCore"},
        {29, 0x1801, kCharacter, "Series 2 Hex", "Serie 2"},
        {30, 0x1801, kCharacter, "Series 2 Chop Chop", "Serie 2"},
        {30, 0x1804, kCharacter, "Pearl Chop Chop", "Selten"},
        {30, 0x2805, kCharacter, "Twin Blade Chop Chop", "Serie 3"},
        {32, 0x1801, kCharacter, "Series 2 Cynder", "Serie 2"},
        {32, 0x1811, kCharacter, "Glow in the Dark Cynder", "Selten"},
        {32, 0x2805, kCharacter, "Phantom Cynder", "Serie 3"},
        {201, 0x0002, kItem, "Platinum Hidden Treasure", "Platin"},
        {208, 0x1602, kItem, "Golden Dragonfire Cannon", "Gold"},
    };
    return v;
}
static std::string tag_path(const Figure& f) {
    return folder() + "/" + f.name + (f.kind == kTop ? " (Top)" : f.kind == kBottom ? " (Bottom)" : "") + ".sky";
}
std::string file_of(const Figure& f) { return tag_path(f); }
static uint16_t tag_id(const Slot& s) { return (uint16_t)(s.tag[0x10] | s.tag[0x11] << 8); }
static uint16_t tag_variant(const Slot& s) { return (uint16_t)(s.tag[0x1C] | s.tag[0x1D] << 8); }

const Figure* find(uint16_t id, uint16_t variant) {
    const Figure* plain = nullptr;
    for (const Figure& f : catalog()) {
        if (f.id != id) continue;
        if (f.variant == variant) return &f;
        if (!plain) plain = &f;
    }
    return plain;
}
static uint32_t slot_key(const Slot& s) {
    const Figure* f = find(tag_id(s), tag_variant(s));
    return f ? key(*f) : key(tag_id(s), tag_variant(s));
}

std::vector<Placed> placed() {
    std::lock_guard<std::mutex> lk(g_m);
    std::vector<Placed> v;
    for (int i = 0; i < kSlots; i++)
        if (g_slot[i].used)
            v.push_back({i, tag_id(g_slot[i]), (uint16_t)slot_key(g_slot[i]), std::filesystem::path(g_slot[i].path).stem().string()});
    return v;
}
void place(const std::vector<const Figure*>& figures, bool replace, const std::vector<uint32_t>& keep) {
    std::lock_guard<std::mutex> lk(g_m);
    bool took = false, accessory = false;
    for (const Figure* f : figures) accessory |= is_accessory(f->id);
    for (int i = 0; i < kSlots; i++) {
        Slot& s = g_slot[i];
        if (!s.used || !(is_accessory(tag_id(s)) ? accessory : replace)) continue;
        if (std::find(keep.begin(), keep.end(), slot_key(s)) != keep.end()) continue;
        // a half that stays (only the other one is swapped) is not lifted
        bool stays = false;
        for (const Figure* f : figures) stays |= s.path == tag_path(*f);
        if (!stays) { take(i); took = true; }
    }
    for (const Figure* f : figures) {
        const std::string path = tag_path(*f);
        std::error_code ec;
        if (!std::filesystem::exists(path, ec)) write_tag(path, blank_tag(f->id, f->variant));
        put(path, took ? 25 : 0);  // about half a second after the previous one left
    }
    save_active();
}
void remove(int slot) {
    if (slot < 0 || slot >= kSlots) return;
    std::lock_guard<std::mutex> lk(g_m);
    take(slot);
    save_active();
}

// ---- save states: the game remembers what it has read from the figures and which it has announced, so the
// portal goes back with it; the figures' files too (swap_state.cpp has copied them before)
void ss_save(ss::Writer& w) {
    std::lock_guard<std::mutex> lk(g_m);
    w.u8(g_active);
    w.u8(g_counter);
    w.u32((uint32_t)g_last_slot);
    w.u32((uint32_t)g_answers.size());
    for (const Report& r : g_answers) w.pod(r);
    for (const Slot& s : g_slot) {
        w.str(s.path);
        w.pod(s.tag);
        w.u8(s.used);
        w.u8(s.status);
        w.str(std::string(s.queued.begin(), s.queued.end()));
    }
}
void ss_load(ss::Reader& r) {
    std::lock_guard<std::mutex> lk(g_m);
    g_active = r.u8() != 0;
    g_counter = r.u8();
    g_last_slot = (int)r.u32();
    g_answers.clear();
    for (uint32_t n = r.u32(); n && r.ok; n--) g_answers.push_back(r.pod<Report>());
    for (Slot& s : g_slot) {
        s.path = r.str();
        s.tag = r.pod<std::array<uint8_t, kTagSize>>();
        s.used = r.u8() != 0;
        s.status = r.u8();
        const std::string q = r.str();
        s.queued.assign(q.begin(), q.end());
        if (s.used && r.ok) write_tag(s.path, s.tag);
    }
    save_active();
}
}  // namespace portal
