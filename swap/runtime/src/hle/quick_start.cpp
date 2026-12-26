// See quick_start.h.
// The language screen: the thread 022CF3FC shows it when the console's region is Europe (4, cached at 102D2368).
// What it does with the choice is f_02895870: the language id at 102D5438 and the flag at 102D543D. Both are set
// here from the settings, and for this thread the region is another one, so that it ends without its screen.
#include "quick_start.h"

#include <atomic>
#include <chrono>
#include <cstdlib>

#include "../input.h"
#include "../overlay/hostui.h"
#include "../runtime.h"
#include "dialog_skip.h"
#include "swap_state.h"

namespace {
using Clock = std::chrono::steady_clock;
int env() { const char* e = getenv("WWHD_QUICK_START"); return e ? atoi(e) : -1; }
std::atomic<bool> g_on{env() != 0};
std::atomic<int64_t> g_films{0};  // since when films may play; 0: not now
int64_t now_ms() { return std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now().time_since_epoch()).count(); }
bool scripted() { static const bool b = getenv("WWHD_PRESS") && env() != 1; return b; }

PpcFunc g_screen = nullptr;
void language_screen(Cpu* __restrict c) {
    // always, also without the quick start: the game allocates differently with the screen, and save states would
    // fit only starts of the same kind
    const int code = quick_start::language();
    static constexpr uint8_t kId[16] = {6, 6, 8, 9, 14, 21, 6, 6, 5, 6, 5, 6, 4, 7, 17, 23};  // console code -> the game's id
    const uint32_t id = kId[code];
    st32(0x102D5438, id);
    st8(0x102D543D, 1);
    const uint32_t region = ld32(0x102D2368);
    st32(0x102D2368, 2);
    LOG("[start] language %d (game id %u) from the settings, no language screen", code, id);
    g_screen(c);
    st32(0x102D2368, region);
}
}  // namespace

namespace quick_start {
bool enabled() { return g_on.load(std::memory_order_relaxed); }
void set_enabled(bool on) { g_on = on; }
int language() {
    static const int code = [] {  // for this run: a change applies from the next start
        std::string v;
        const int l = getenv("WWHD_LANGUAGE") ? atoi(getenv("WWHD_LANGUAGE")) : hostui::get("language", v) && !v.empty() ? atoi(v.c_str()) : 3;
        return l >= 0 && l < 16 ? l : 1;
    }();
    return code;
}

void thread_started(const std::string& name) {
    if (name == "LegalScreen" && !scripted()) g_films = now_ms();
}

void stop() { g_films = 0; }
bool films_may_play() { return g_films.load(std::memory_order_relaxed) != 0; }
static std::atomic<int64_t> g_skip_until{0};
void skip_film() { g_skip_until = now_ms() + 3000; }  // the game takes X only once it has shown that hint

uint32_t buttons(bool user_input) {
    const int64_t films = g_films.load(std::memory_order_relaxed), t = now_ms();
    if ((t < g_skip_until.load(std::memory_order_relaxed) || dialog_skip::auto_skip()) && swap_state::film()) return t % 500 < 120 ? input::kX : 0;
    if (!films || !enabled()) return 0;
    static std::atomic<int64_t> menu{0};
    if (swap_state::in_main_menu() && !menu) menu = t;
    // the last film still plays when the menu behind it is loaded; X does nothing on the title screen
    if ((menu && (user_input || t - menu > 9000)) || t - films > 90000) { g_films = 0; return 0; }
    return t % 500 < 120 ? input::kX : 0;
}
}  // namespace quick_start

void quick_start_init() {
    g_screen = dispatch::lookup(0x022CF3FC);
    if (g_screen) dispatch::set(0x022CF3FC, language_screen);
}
