// The emulated Portal of Power (portal.cpp): which figures stand on it. Any thread.
#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace ss { struct Writer; struct Reader; }

namespace portal {
enum Kind : uint8_t { kTop, kBottom, kCharacter, kItem, kSidekick, kPack };
struct Figure {
    uint16_t id;
    uint16_t variant;
    Kind kind;
    const char* name;  // also the tag image's file name; halves: without "(Top)" / "(Bottom)"
    const char* label = nullptr;  // another edition of a figure: which one ("LightCore"); packs: what they do
};
// Several entries can have one id: they differ in the variant. The plain figure comes before its variants.
const std::vector<Figure>& catalog();
// the entry of a tag; the plain figure if this variant is not in the catalog; nullptr: unknown id
const Figure* find(uint16_t id, uint16_t variant);
inline uint32_t key(uint16_t id, uint16_t variant) { return (uint32_t)id << 16 | variant; }
inline uint32_t key(const Figure& f) { return key(f.id, f.variant); }
// stands beside a character: magic items, adventure packs, sidekicks. The game takes one of them at a time.
inline bool is_accessory(uint16_t id) {
    return (id >= 200 && id < 400) || (id >= 500 && id < 600) || (id >= 3200 && id < 3400);
}

struct Placed {
    int slot;
    uint16_t id;
    uint16_t variant;  // as in the catalog (see find)
    std::string name;
};
std::vector<Placed> placed();
// Puts figures on the portal; they keep their progress in <save dir>/portal. replace: every character
// that stands there is taken off first (accessories stay). A new accessory takes the place of the previous one.
// keep: key() of figures that stay all the same (the other player's).
void place(const std::vector<const Figure*>& figures, bool replace, const std::vector<uint32_t>& keep = {});
void remove(int slot);
std::string file_of(const Figure& f);  // its tag image in the save folder

void ss_save(ss::Writer& w);  // save states (swap_state.cpp)
void ss_load(ss::Reader& r);
}  // namespace portal
