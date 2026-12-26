// Skipping of conversations and in-engine cutscenes, always through the game's own skip code.
//
// Conversations (speech window, CConversationSystem): the game skips one when its prompt is confirmed
// (CJuiceBehaviorConversation, 026FCBE0), but offers that only for conversations it has shown before. What it
// calls is 02309AE8: for the rest of the pages it sends every telegram, message and end telegram as if they had
// been read, then ends the conversation. A page marked _allowSkip=false (the script waits for something there)
// is not skipped but shown. The same function is used here, under the same conditions except "seen before".
//
// Cutscenes (script Scripts.CutscenePlayerComponent in common.vvl): OnUpdateEvent ends one early with
//   if ((IsSkipCutsceneButtonPressed() || Game.AutoSkipCutscenes()) && timer >= 3 s && EnableSkip && !PauseOnEnd)
// AutoSkipCutscenes is a developer switch that always returns false in the released game. It is asked in every
// frame of a cutscene, so it also tells us that one is running; it returns true here when a skip is wanted.
//
// Choices, shops and message boxes are other classes and are never touched.
//
// WWHD_AUTO_SKIP=1       skip everything by itself
// WWHD_TEST_SKIP=<frame> calls skip() at that frame, or at the first later one with something to skip
#include "dialog_skip.h"

#include <atomic>
#include <chrono>
#include <cstdlib>
#include <string>

#include "../runtime.h"

extern "C" void f_022BE0A0(Cpu* __restrict c);  // Game.AutoSkipCutscenes_Internal (r3 frame, r5 result value)
namespace render { uint64_t frame_count(); }

namespace {
bool env_on(const char* name) {
    const char* e = getenv(name);
    return e && *e && *e != '0';
}
std::atomic<bool> g_auto{env_on("WWHD_AUTO_SKIP")};
std::atomic<bool> g_active{false}, g_request{false}, g_pending{false};

bool readable(uint32_t p, uint32_t size) {
    return (p >= mem::kMem2Start && p < mem::kMem2End - size) || (p >= mem::kRuntimeStart && p < mem::kRuntimeEnd - size);
}

// ---- conversations ----
constexpr uint32_t kSystemSda = 0x7B10;            // [r13 - 7B10]: CConversationSystem, 0 before its first use
constexpr uint32_t kSkipConversation = 0x02309AE8; // (system)
constexpr uint32_t kSkipTimePassed = 0x0230ABB4;   // (system) -> the conversation began more than 3 s ago
constexpr uint32_t kGetComponent = 0x0230AC68;     // (system) -> CConversationComponent or 0
constexpr uint32_t kGetData = 0x0230ACB8;          // (system) -> CJuiceConversationData or 0
// CConversationSystem
constexpr uint32_t kStartTime = 0x08, kSystemActive = 0x18, kState = 0x38;
constexpr uint32_t kCurrentPage = 0x34;            // CConversationSystemState; -1 before the first page
constexpr uint32_t kPages = 0x08;                  // CJuiceConversationData: list (+8 count, +14 items)
constexpr uint32_t kPageText = 0x08, kPageAllowSkip = 0x19;  // CJuiceConversationText

struct Conversation {
    bool on = false;          // a page is on screen
    bool can_skip = false;    // ... and it may be skipped
    uint32_t system = 0;
    uint64_t start = 0;       // tells conversations apart
    int page = -1, pages = 0;
    std::string text;
};
Conversation look_at_conversation(Cpu* c) {
    Conversation v;
    v.system = ld32(c->r[13] - kSystemSda);
    if (!readable(v.system, 0x48) || !ld8(v.system + kSystemActive)) return v;
    const uint32_t state = ld32(v.system + kState);
    if (!readable(state, 0x40)) return v;
    v.page = (int)ld32(state + kCurrentPage);
    if (v.page < 0) return v;
    const uint32_t component = guest_call(c, kGetComponent, {v.system});
    const uint32_t data = guest_call(c, kGetData, {v.system});
    if (!readable(component, 0x20) || !readable(data, 0x20)) return v;
    const uint32_t list = ld32(data + kPages);
    if (!readable(list, 0x18)) return v;
    v.pages = (int)ld32(list + 8);
    if (v.page >= v.pages) return v;  // the last page has been left, the window closes
    const uint32_t items = ld32(list + 0x14);
    if (!readable(items, 4 * v.pages)) return v;
    const uint32_t page = ld32(items + 4 * v.page);
    if (!readable(page, 0x48)) return v;
    v.on = true;
    v.can_skip = ld8(page + kPageAllowSkip) != 0;
    v.start = (uint64_t)ld32(v.system + kStartTime) << 32 | ld32(v.system + kStartTime + 4);
    const uint32_t text = ld32(page + kPageText);
    if (readable(text, 0x100)) v.text = mem::read_cstr(text).substr(0, 60);
    return v;
}

// ---- cutscenes ----
// frame: +4 calling frame, +8 method, +C arguments; method: +2C code size, +34 code, +40 its assembly
constexpr uint32_t kOnUpdateSize = 227, kCallAt = 0x5C;
constexpr uint8_t kCallAutoSkip[5] = {0x28, 0x00, 0x00, 0x0F, 0xD5};
constexpr uint32_t kFieldData = 0xA7, kFieldEnableSkip = 0xDE2, kFieldPauseOnEnd = 0xDFE, kFieldName = 0xDF4;

uint64_t g_frame = 0;  // counts dialog_skip_frame
struct Cutscene {
    uint32_t component = 0;
    uint64_t seen = 0;  // g_frame of the last update
    bool can_skip = false;
    std::string name;
} g_cutscene;
bool g_skip_cutscene = false;

// offset of a field that the script code names by `token` (the interpreter finds it the same way)
bool field_offset(uint32_t method, uint32_t token, uint32_t& offset) {
    const uint32_t assembly = ld32(method + 0x40);
    if (!readable(assembly, 0x40)) return false;
    const uint32_t list = ld32(assembly + 0x30);
    if (!readable(list, 0x18)) return false;
    const uint32_t items = ld32(list + 0x14);
    if (!readable(items, 4 * token + 4)) return false;
    const uint32_t field = ld32(items + 4 * token);
    if (!readable(field, 0x48)) return false;
    offset = ld16(field + 0x10);
    return true;
}

void auto_skip_cutscenes(Cpu* c) {
    const uint32_t frame = c->r[3], result = c->r[5];
    f_022BE0A0(c);
    if (!readable(frame, 0x24)) return;
    const uint32_t caller = ld32(frame + 4);
    if (!readable(caller, 0x24)) return;
    const uint32_t method = ld32(caller + 8), args = ld32(caller + 0xC);
    if (!readable(method, 0x44) || !readable(args, 0x18) || ld32(method + 0x2C) != kOnUpdateSize) return;
    const uint32_t code = ld32(method + 0x34), component = ld32(args);
    if (!readable(code, kOnUpdateSize) || !readable(component, 0x40)) return;
    for (int i = 0; i < 5; i++)
        if (ld8(code + kCallAt + i) != kCallAutoSkip[i]) return;

    if (component != g_cutscene.component || g_frame > g_cutscene.seen + 30) {
        g_cutscene = {};
        g_cutscene.component = component;
        g_skip_cutscene = false;
        uint32_t data_at, enable_at, pause_at, name_at;
        if (field_offset(method, kFieldData, data_at) && field_offset(method, kFieldEnableSkip, enable_at) &&
            field_offset(method, kFieldPauseOnEnd, pause_at) && field_offset(method, kFieldName, name_at)) {
            const uint32_t data = ld32(component + data_at);
            if (readable(data, 0x400)) {
                g_cutscene.can_skip = ld8(data + enable_at) && !ld8(data + pause_at);
                const uint32_t name = ld32(data + name_at);
                if (readable(name, 0x100)) g_cutscene.name = mem::read_cstr(name).substr(0, 60);
            }
        }
        LOG("[skip] frame %llu: cutscene \"%s\" (%s) starts, %s", (unsigned long long)render::frame_count(),
            g_cutscene.name.c_str(), g_cutscene.name.empty() ? "cameras only" : "animated",
            g_cutscene.can_skip ? "can be skipped" : "cannot be skipped");
    }
    g_cutscene.seen = g_frame;
    // the script itself checks the 3 seconds, EnableSkip and PauseOnEnd
    if (g_cutscene.can_skip && (g_skip_cutscene || g_auto.load(std::memory_order_relaxed))) st32(result, 1);
}

// ---- once per frame ----
void step(Cpu* c) {
    static Conversation last;
    static uint64_t skip_start = 0;    // conversation that is to be skipped
    static uint64_t done_start = 0;    // the page the skip was last called for
    static int done_page = -1;
    static bool cutscene_on = false;

    const bool automatic = g_auto.load(std::memory_order_relaxed);
    const Conversation now = look_at_conversation(c);
    const bool cutscene = g_cutscene.component && g_frame <= g_cutscene.seen + 2;
    const unsigned long long tv = render::frame_count();

    if (now.on && now.start != last.start)
        LOG("[skip] frame %llu: conversation starts, %d pages: \"%s\"", tv, now.pages, now.text.c_str());
    if (now.on && !now.can_skip && (now.start != last.start || now.page != last.page))
        LOG("[skip] frame %llu: page %d/%d cannot be skipped: \"%s\"", tv, now.page + 1, now.pages, now.text.c_str());
    if (last.on && !now.on) LOG("[skip] frame %llu: conversation ends", tv);
    if (cutscene_on && !cutscene) LOG("[skip] frame %llu: cutscene \"%s\" ends", tv, g_cutscene.name.c_str());
    cutscene_on = cutscene;
    if (now.on || last.on) last = now.on ? now : Conversation{};

    static uint64_t test = getenv("WWHD_TEST_SKIP") ? strtoull(getenv("WWHD_TEST_SKIP"), nullptr, 10) : 0;
    const bool can = (now.on && now.can_skip) || (cutscene && g_cutscene.can_skip);
    if (test && tv >= test && can) {
        test = 0;
        LOG("[skip] frame %llu: test", tv);
        dialog_skip::skip();
    }
    if (g_request.exchange(false)) {
        LOG("[skip] frame %llu: skip wanted%s", tv, can ? "" : ", but there is nothing to skip");
        if (now.on && now.can_skip) skip_start = now.start;
        if (cutscene && g_cutscene.can_skip) g_skip_cutscene = true;
    }
    g_active.store(can, std::memory_order_relaxed);

    g_pending.store((now.on && skip_start == now.start) || (cutscene && g_skip_cutscene), std::memory_order_relaxed);
    if (!now.on || !now.can_skip || !(automatic || skip_start == now.start)) return;
    if (done_start == now.start && done_page == now.page) return;
    // The game's own prompt waits 3 s against slips. The button is no slip: half a second, so that the conversation
    // has begun properly; by itself (auto skip) the game's time, to see at least who talks.
    static uint64_t since_start = 0;
    static std::chrono::steady_clock::time_point since;
    if (since_start != now.start) { since_start = now.start; since = std::chrono::steady_clock::now(); }
    if (skip_start == now.start) { if (std::chrono::steady_clock::now() - since < std::chrono::milliseconds(500)) return; }
    else if (!(guest_call(c, kSkipTimePassed, {now.system}) & 0xFF)) return;
    done_start = now.start;
    done_page = now.page;
    LOG("[skip] frame %llu: conversation skipped at page %d/%d", tv, now.page + 1, now.pages);
    guest_call(c, kSkipConversation, {now.system});
}
}  // namespace

namespace dialog_skip {
bool pending() { return g_pending.load(std::memory_order_relaxed); }
bool active() { return g_active.load(std::memory_order_relaxed); }
void skip() { g_request.store(true); }
bool auto_skip() { return g_auto.load(std::memory_order_relaxed); }
void set_auto_skip(bool on) {
    if (g_auto.exchange(on) != on) LOG("[skip] automatic skipping %s", on ? "on" : "off");
}
}  // namespace dialog_skip

void dialog_skip_init() { dispatch::set(0x022BE0A0, auto_skip_cutscenes); }

void dialog_skip_frame(Cpu* c) {
    g_frame++;
    const Cpu saved = *c;
    step(c);
    const uint32_t core = c->core;
    *c = saved;
    c->core = core;
}
