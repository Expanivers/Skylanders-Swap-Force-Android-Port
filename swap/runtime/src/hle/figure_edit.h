// Editor for the character that is being played (figure_edit.cpp): money, level, hero points, abilities, hat.
// Everything here may be called from any thread; the work happens in figure_edit_frame().
#pragma once
#include <cstdint>
#include <string>
#include <vector>

struct Cpu;

namespace figure_edit {
constexpr int kMaxMoney = 65535, kMaxHeroPoints = 100;

struct Ability {
    std::string name, description;  // in the game's language, UTF-8
    int price = 0;
    bool owned = false;
    bool active = true;  // false: belongs to the upgrade path that is not chosen (owned: kept for a change of path)
    int path = 0;        // 0 base, 1 path A, 2 path B, 3 soul gem, 4 wow pow
    int part = 0;        // index into State::parts
};
struct Part {  // a whole figure is one part; SWAP Force figures are top (0) and bottom (1)
    std::string name;
    uint32_t toy_id = 0;
    int path = 0;              // chosen upgrade path: 0 none yet, 1, 2
    std::string path_name[2];  // empty: the part has no such path
};
struct Hat {
    int id = 0;                // kTfbSpyroTag_Hat_*
    std::string name, bonus;  // "Tiki-Hut", "+10 Elementarkraft"
};
struct State {
    bool valid = false;  // a character is in the game and its tag has been read
    std::string name;    // "Magna" or "Magna / Charge"
    uint32_t toy_id = 0;  // of part 0
    int money = 0, level = 0, max_level = 0, hero_points = 0;
    int64_t xp = 0;
    int path = 0;  // of part 0
    int hat = 0;   // 0: none
    std::vector<Part> parts;
    std::vector<Ability> abilities;
};

State state();          // the latest snapshot (twice a second while requested, and after each change)
void request(bool on);  // the editor is open
std::vector<Hat> hats();  // every hat of the game, by id; empty until there has been a valid State. Does not change afterwards

// Queued; ignored if the character has changed since the snapshot. The game writes them to the tag.
void set_money(int money);
void set_level(int level);  // also sets the experience to the start of that level
void set_hero_points(int points);
void set_ability(int index, bool owned);  // index into State::abilities. Owning one also gives what it requires,
                                          // giving one up also takes what requires it
void unlock_all();                        // every ability, both paths (path A is chosen where none is yet)
void choose_path(int part, int path);     // path 1 or 2
void set_hat(int id);                     // an id of hats(), or 0 for none. The player need not own the hat, and does not get it
}  // namespace figure_edit

void figure_edit_frame(Cpu* c);  // main guest thread, once per frame
