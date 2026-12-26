// Cheat: SWAP zones can be played with any figure (zone_cheat.cpp).
#pragma once

struct Cpu;
namespace ss { struct Writer; struct Reader; }

namespace zone_cheat {
bool enabled();  // default off; WWHD_CHEAT_ZONES=1 turns it on
void set_enabled(bool on);  // any thread. Off: the player's own figure comes back (not during a zone)

// save states: which figure is to come back. Any state without this part: ss_reset
void ss_save(ss::Writer& w);
void ss_load(ss::Reader& r);
void ss_reset();
}  // namespace zone_cheat

void zone_cheat_init();         // main.cpp, once, after dispatch::init and before the game starts
void zone_cheat_frame(Cpu* c);  // main guest thread, once per frame
