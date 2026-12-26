// Skipping of conversations with characters and of in-engine cutscenes (dialog_skip.cpp).
#pragma once

struct Cpu;

namespace dialog_skip {
// All of these may be called from any thread.
bool pending(); // skip() was called and it is about to happen
bool active();  // a conversation or cutscene that can be skipped is on screen
void skip();    // ends it as a whole, the way the game's own skip does (it waits until the game allows it: the
                // first 3 seconds of a conversation or cutscene cannot be skipped)
bool auto_skip();  // default off; WWHD_AUTO_SKIP=1 turns it on
void set_auto_skip(bool on);
}  // namespace dialog_skip

void dialog_skip_init();         // main.cpp, once, after dispatch::init
void dialog_skip_frame(Cpu* c);  // main guest thread, once per frame
