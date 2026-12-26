// Test aid: loads levels one after the other, the way the game's own level select does (fade, zone load).
// WWHD_TEST_LEVELS=<map>[%<map>...]   e.g. wildwoods/ww1/ww1; starts once the main menu is up
// WWHD_TEST_LEVEL_FRAMES=<n>          frames to stay in each level after it has loaded (default 600)
// The game's per-frame function (022D1F7C, called through its vtable on the main thread) is wrapped.
#include <atomic>
#include <cstdlib>
#include <string>
#include <vector>

#include "../runtime.h"
#include "figure_edit.h"
#include "dialog_skip.h"
#include "gate_cheat.h"
#include "life_cheat.h"
#include "progress_cheat.h"
#include "swap_state.h"
#include "zone_cheat.h"

extern "C" void f_022D1F7C(Cpu* __restrict c);
extern "C" void f_025695C0(Cpu* __restrict c);
namespace render { uint64_t frame_count(); }

namespace {
std::vector<std::string> g_maps;
int g_stay = 600;

uint32_t call(Cpu* c, uint32_t fn, std::initializer_list<uint32_t> args = {}) { return guest_call(c, fn, args); }
std::string zone_name(uint32_t zone) {  // CZoneInfo +8: name
    const uint32_t p = zone ? ld32(zone + 8) : 0;
    return p >= 0x10000 ? mem::read_cstr(p) : "";
}

const bool g_pool_log = getenv("WWHD_POOL_LOG") != nullptr;
std::string words(uint32_t p, int n) {
    std::string o;
    char b[16];
    for (int i = 0; i < n; i++) { snprintf(b, sizeof b, " %08X", ld32(p + 4 * i)); o += b; }
    return o;
}
// the engine's memory pools (manager at [102D52A8]): what each one holds now and at most
void pool_report(Cpu* c, const char* when) {
    const uint32_t manager = ld32(0x102D52A8);
    const uint32_t list = ld32(manager + 0x1C), items = list ? ld32(list + 0x14) : 0;
    (void)c;
    for (uint32_t i = 0; items && i < 96; i++) {
        const uint32_t p = ld32(items + 4 * i);
        if (p < 0x10000000 || p >= 0x50000000 || ld32(p + 0xC) != i) continue;  // [p+C]: its index
        const uint32_t name = ld32(p + 0x48);
        LOG("[pool] %s %2u %-24s size %u used %u peak %u blocks %u", when, i,
            name >= 0x10000000 && name < 0x50000000 ? mem::read_cstr(name).substr(0, 24).c_str() : "?",
            ld32(p + 0x14), ld32(p + 0x3C), ld32(p + 0x40), ld32(p + 0x2C));
    }
}// an allocation failed: the game shows an error screen, which can hang (it waits for the loading thread)
void alloc_failed(Cpu* c) {
    const uint32_t q = c->r[3], pool = ld32(q);
    LOG("[pool] allocation FAILED: pool %08X size %u align %u, request:%s", pool, ld32(q + 8), ld32(q + 4), words(q, 8).c_str());
    LOG("[pool] failed pool:%s", words(pool, 32).c_str());
    f_025695C0(c);
}

}  // namespace

// any thread. A save slot has been chosen and a level is running (the save manager's slot, progress_cheat.cpp)
bool swap_slot_loaded() { return ld32(0x103DA5E0) && ld32(0x103DA5EC + 0x14) < 4 && !swap_state::in_main_menu(); }
// main guest thread; the caller restores the registers
bool swap_go_to_level(Cpu* c, const std::string& map) {
    const uint32_t level = 0x103D8460, zones = call(c, 0x021A893C);
    if (!ld32(level + 4) || !zones) return false;
    // the string lives on the guest stack below the frame the calls use
    const uint32_t str = (c->r[1] - 0x400) & ~0xFu;
    mem::write_cstr(str, map, 128);
    c->r[1] = str - 0x40;
    const int32_t index = (int32_t)call(c, 0x023A2820, {zones, str});
    const uint32_t target = index >= 0 ? call(c, 0x023A27D8, {zones, (uint32_t)index}) : 0;
    LOG("[levels] frame %llu: going to %s (zone %08X)", (unsigned long long)render::frame_count(), map.c_str(), target);
    if (!target) return false;
    call(c, 0x02339D7C, {level, 1});          // next game mode: story
    call(c, 0x02333480, {level, target, 0});  // fade out, load
    return true;
}

namespace {
void step(Cpu* c) {
    static size_t next = 0;
    static int settled = 0;
    static uint32_t last = 0;
    static bool last_loaded = false;
    const uint32_t level = 0x103D8460, state = ld32(level + 4);
    if (!state) return;
    const uint32_t zones = call(c, 0x021A893C);
    const uint32_t zone = zones ? call(c, 0x023A29C4, {zones}) : 0;
    const bool pending = ld32(state + 0x9FC) >> 30, loaded = zone && ld8(zone + 0x64) && !pending;
    if (zone != last || loaded != last_loaded) {
        last = zone;
        last_loaded = loaded;
        settled = 0;
        LOG("[levels] frame %llu: %s %s", (unsigned long long)render::frame_count(), zone_name(zone).c_str(), loaded ? "loaded" : "loading");
    }
    static const uint64_t from = getenv("WWHD_TEST_LEVELS_FROM") ? strtoull(getenv("WWHD_TEST_LEVELS_FROM"), nullptr, 10) : 0;  // TV frame
    if (render::frame_count() < from) return;
    if (!loaded || ++settled < (next ? g_stay : 150)) return;
    if (next == g_maps.size()) {
        LOG("[levels] done at frame %llu", (unsigned long long)render::frame_count());
        g_maps.clear();
        return;
    }
    if (g_pool_log) pool_report(c, "before");
    const std::string& map = g_maps[next++];
    settled = 0;
    swap_go_to_level(c, map);
}

std::atomic<bool> g_to_town{false};
void frame(Cpu* c) {
    figure_edit_frame(c);
    gate_cheat_frame(c);
    dialog_skip_frame(c);
    zone_cheat_frame(c);
    life_cheat_frame(c);
    progress_cheat_frame(c);
    if (g_to_town.exchange(false) && swap_slot_loaded()) {
        const Cpu saved = *c;
        swap_go_to_level(c, "town/town_state1/town_state1");
        const uint32_t core = c->core;
        *c = saved;
        c->core = core;
    }
    if (!g_maps.empty()) {
        const Cpu saved = *c;
        step(c);
        const uint32_t core = c->core;
        *c = saved;
        c->core = core;
    }
    f_022D1F7C(c);
}
}  // namespace

void swap_go_to_town() { g_to_town = true; }  // any thread: the first town of the story, past the tutorial

void swap_levels_init() {  // main.cpp, after dispatch::init
    const char* e = getenv("WWHD_TEST_LEVELS");
    dispatch::set(0x022D1F7C, frame);
    dispatch::set(0x025695C0, alloc_failed);
    if (!e || !*e) return;
    std::string s = e;
    for (size_t at = 0; at <= s.size();) {
        size_t end = s.find('%', at);
        if (end == std::string::npos) end = s.size();
        if (end > at) g_maps.push_back(s.substr(at, end - at));
        at = end + 1;
    }
    if (const char* n = getenv("WWHD_TEST_LEVEL_FRAMES")) g_stay = atoi(n);
}
