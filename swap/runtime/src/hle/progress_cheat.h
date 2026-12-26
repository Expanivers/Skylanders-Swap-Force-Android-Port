// Editor for the progress of the loaded save slot (progress_cheat.cpp), and "everything to 100 %".
// Everything here may be called from any thread; the work happens in progress_cheat_frame().
//
// Before the first change of a session, and always before complete_all, the folders "user" and "common" of the save
// directory are copied to <save dir>/backup-before-100/<date-time>. Without that copy nothing is changed.
#pragma once
#include <string>
#include <vector>

struct Cpu;

namespace progress_cheat {
struct Status {
    bool valid = false;  // a slot is loaded, a character is in the game and the first town has been reached
    int levels_done = 0, levels = 0;  // chapters of the story
    int stars = 0;                    // portal master stars, of all sources
    int percent = 0;                  // as the game counts it for the slot: the story's stars
};
struct Item {
    int id = 0;        // for set(); stays the same while the slot is loaded
    std::string name;  // in the game's language, UTF-8
    int value = 0, max = 1;
    std::string note;
};
struct Group {
    std::string id;
    std::string name_de, name_en;
    std::vector<Item> items;
    bool locked = false;  // only for information: follows from the other groups
};

Status status();              // the latest snapshot; needs request(true) or a change
std::vector<Group> groups();  // the same; empty while there is none
void request(bool on);        // the editor is open; call it again at least once a second while it is

// Queued; the game saves the slot afterwards. Nothing happens (but a log line) where Status::valid is false.
void set(const std::string& group, int id, int value);
void set_group(const std::string& group, bool complete);  // false: back to nothing (not for the story and the modes)
void complete_all();

std::string message();  // result of the last change ("" before the first)
}  // namespace progress_cheat

// swap_levels.cpp, any thread
bool swap_slot_loaded();  // a save slot has been chosen and a level is running
void swap_go_to_town();   // to the first town of the story, past the tutorial

void progress_cheat_init();         // main.cpp, once, after dispatch::init
void progress_cheat_frame(Cpu* c);  // main guest thread, once per frame
