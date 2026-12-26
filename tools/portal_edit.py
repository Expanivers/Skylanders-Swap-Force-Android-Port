"""One-off: figure catalogue and live placing for portal.cpp."""
P = "C:/SwapPort/swap/runtime/src/hle/portal.cpp"
s = open(P, encoding="utf-8").read()


def sub(a, b):
    global s
    assert s.count(a) == 1, (s.count(a), a[:80])
    s = s.replace(a, b)


swappers = ["Boom Jet", "Free Ranger", "Rubble Rouser", "Doom Stone", "Blast Zone", "Fire Kraken", "Stink Bomb", "Grilla Drilla",
            "Hoot Loop", "Trap Shadow", "Magna Charge", "Spy Rise", "Night Shift", "Rattle Shake", "Freeze Blade", "Wash Buckler"]
core = ["Scratch", "Pop Thorn", "Slobber Tooth", "Scorp", "Fryno", "Smolderdash", "Bumble Blast", "Zoo Lou", "Dune Bug", "Star Strike", "Countdown"]
giants = ["Jet Vac", "Swarm", "Crusher", "Flashwing", "Hot Head", "Hot Dog", "Chill", "Thumpback", "Pop Fizz", "Ninjini", "Bouncer",
          "Sprocket", "Tree Rex", "Shroomboom", "Eye Brawl", "Fright Rider"]
first = ["Whirlwind", "Sonic Boom", "Warnado", "Lightning Rod", "Bash", "Terrafin", "Dino Rang", "Prism Break", "Sunburn", "Eruptor",
         "Ignitor", "Flameslinger", "Zap", "Wham Shell", "Gill Grunt", "Slam Bam", "Spyro", "Voodood", "Double Trouble", "Trigger Happy",
         "Drobot", "Drill Sergeant", "Boomer", "Wrecking Ball", "Camo", "Zook", "Stealth Elf", "Stump Smash", "Dark Spyro", "Hex",
         "Chop Chop", "Ghost Roaster", "Cynder"]
items = {200: "Anvil Rain", 201: "Hidden Treasure", 202: "Healing Elixir", 203: "Ghost Pirate Swords", 204: "Time Twist Hourglass",
         205: "Sky Iron Shield", 206: "Winged Boots", 207: "Sparx the Dragonfly", 208: "Dragonfire Cannon", 209: "Scorpion Striker"}
rows = []
rows += [(2000 + i, 0x2000, "kTop", n) for i, n in enumerate(swappers)]
rows += [(1000 + i, 0x2000, "kBottom", n) for i, n in enumerate(swappers)]
rows += [(3000 + i, 0x2000, "kCharacter", n) for i, n in enumerate(core)]
rows += [(100 + i, 0, "kCharacter", n) for i, n in enumerate(giants)]
rows += [(i, 0, "kCharacter", n) for i, n in enumerate(first)]
rows += [(i, 0, "kItem", n) for i, n in items.items()]
table = "".join('        {%d, 0x%04X, %s, "%s"},\n' % r for r in rows)

sub("""// Figures are 1 KiB tag images in <save dir>/portal/*.sky (sorted by name, one portal slot each, read
// at start; the game's changes are written back). If the folder does not exist, it is created with one
// blank SWAP Force character (Wash Buckler: top and bottom are two tags).
""", """// Figures are 1 KiB tag images in <save dir>/portal/*.sky; the game's changes (experience, money) are
// written back. active.txt there names those standing on the portal; without it the first two images
// (by name) do. If the folder does not exist, it is created with one blank SWAP Force character (Wash
// Buckler: top and bottom are two tags). The menu's Portal page places others (portal.h).
// WWHD_TEST_PORTAL=<TV frame>:<name>[;...] places a character then (halves: "Top name/Bottom name").
""")
sub('#include "../runtime.h"\n', '#include "../runtime.h"\n#include "portal.h"\n\nnamespace render { uint64_t frame_count(); }\n')
sub("bool g_active = false;\n", "bool g_active = false;\nint g_last_slot = -1;  // figures take turns through the slots, as hands do\n")
a = s.index("void load_figures() {")
b = s.index("Report status_report() {")
s = s[:a] + '''std::string folder() { return config::save_dir + "/portal"; }

void save_active() {  // g_m held
    if (FILE* f = fopen((folder() + "/active.txt").c_str(), "wb")) {
        for (Slot& s : g_slot)
            if (s.used) fprintf(f, "%s\\n", std::filesystem::path(s.path).filename().string().c_str());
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
            line[strcspn(line, "\\r\\n")] = 0;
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
                const size_t end = s.find(';');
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
                portal::place(v, true);
                if (end == std::string::npos) break;
                s = s.substr(end + 1);
                char* p;
                frame = strtoull(s.c_str(), &p, 10);
                s = p;
            }
        }).detach();
    }
}

''' + s[b:]
sub("            for (Slot& s : g_slot)\n                if (s.used) s.queued = {kAdded, kPresent};",
    "            for (Slot& s : g_slot) {\n                s.status = kAbsent;\n                s.queued.clear();\n"
    "                if (s.used) s.queued = {kAdded, kPresent};\n            }")
sub("            load_figures();\n        }\n", "            load_figures();\n        }\n        test_place();\n")
s += '''
// ---------------------------------------------------------------- placing figures (portal.h)
namespace portal {
const std::vector<Figure>& catalog() {
    static const std::vector<Figure> v = {
''' + table + '''    };
    return v;
}
static std::string tag_path(const Figure& f) {
    return folder() + "/" + f.name + (f.kind == kTop ? " (Top)" : f.kind == kBottom ? " (Bottom)" : "") + ".sky";
}
static bool is_item(uint16_t id) { return id >= 200 && id < 400; }

std::vector<Placed> placed() {
    std::lock_guard<std::mutex> lk(g_m);
    std::vector<Placed> v;
    for (int i = 0; i < kSlots; i++)
        if (g_slot[i].used)
            v.push_back({i, (uint16_t)(g_slot[i].tag[0x10] | g_slot[i].tag[0x11] << 8), std::filesystem::path(g_slot[i].path).stem().string()});
    return v;
}
void place(const std::vector<const Figure*>& figures, bool replace) {
    std::lock_guard<std::mutex> lk(g_m);
    bool took = false;
    if (replace)
        for (int i = 0; i < kSlots; i++) {
            Slot& s = g_slot[i];
            if (!s.used || is_item((uint16_t)(s.tag[0x10] | s.tag[0x11] << 8))) continue;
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
}  // namespace portal
'''
open(P, "w", encoding="utf-8", newline="\n").write(s)
