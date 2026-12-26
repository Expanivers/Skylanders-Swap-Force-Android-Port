// The language of this port's own menus and messages. Any thread. Texts are chosen each time they are drawn:
// never keep the result of tr() for longer than that.
#pragma once
#ifdef __ANDROID__
void swap_open_transfer();  // swap_options.cpp
#endif

namespace lang {
enum Id { kGerman, kEnglish };
struct Text { const char *de, *en; };  // for tables

Id get();
void set(Id id);
void save(Id id);  // set, and remember as the setting "menuLanguage"
void load();       // at the start: the saved choice; without one German if the game runs in German, otherwise English

inline const char* tr(const char* de, const char* en) { return get() == kEnglish ? en : de; }
inline const char* tr(const Text& t) { return tr(t.de, t.en); }
}  // namespace lang
