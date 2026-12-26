#include "lang.h"

#include <atomic>
#include <cstdlib>
#include <string>

#include "hostui.h"

namespace lang {
namespace { std::atomic<int> g_id{kGerman}; }

Id get() { return (Id)g_id.load(std::memory_order_relaxed); }
void set(Id id) { g_id.store(id == kEnglish ? kEnglish : kGerman, std::memory_order_relaxed); }
void save(Id id) {
    set(id);
    hostui::set("menuLanguage", get() == kEnglish ? "en" : "de");
}
void load() {
    std::string v;
    if (const char* e = getenv("WWHD_MENU_LANGUAGE"); e && *e) set(std::string(e) == "en" ? kEnglish : kGerman);  // tests
    else if (hostui::get("menuLanguage", v) && !v.empty()) set(v == "en" ? kEnglish : kGerman);
    // the console language 3 is German, and so is a game whose language was never chosen
    else set(hostui::get("language", v) && !v.empty() && atoi(v.c_str()) != 3 ? kEnglish : kGerman);
}
}  // namespace lang
