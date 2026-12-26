// The figure menu: a full-screen page with the pictures of all Skylanders, made for fingers and controllers.
// Included by overlay.cpp only (inside its anonymous namespace). It shows when the overlay is open and
// g_view is kViewFigures. Sizes are in overlay units: the screen is 820 high.
using lang::tr;
enum Element { kAir, kEarth, kFire, kLife, kMagic, kTech, kUndead, kWater, kElements };
struct ElementInfo { lang::Text name; ImU32 color; };
constexpr ElementInfo kElement[kElements] = {
    {{"Luft", "Air"}, IM_COL32(120, 200, 245, 255)}, {{"Erde", "Earth"}, IM_COL32(196, 138, 74, 255)},  {{"Feuer", "Fire"}, IM_COL32(242, 92, 48, 255)},
    {{"Leben", "Life"}, IM_COL32(104, 196, 78, 255)}, {{"Magie", "Magic"}, IM_COL32(176, 104, 232, 255)}, {{"Technik", "Tech"}, IM_COL32(244, 160, 44, 255)},
    {{"Untot", "Undead"}, IM_COL32(150, 146, 176, 255)}, {{"Wasser", "Water"}, IM_COL32(52, 132, 236, 255)}};
int element_of(uint16_t id) {
    using E = Element;
    if (id >= 400 && id < 433) id -= 400;  // legendary ones
    if (id >= 500 && id < 533) id -= 500;  // the sidekicks belong to a figure too
    if (id >= 540 && id < 544) { static constexpr E big[4] = {kLife, kWater, kMagic, kUndead}; return big[id - 540]; }
    if (id >= 2000 && id < 2016) return (id - 2000) / 2;
    if (id >= 1000 && id < 1016) return (id - 1000) / 2;
    if (id >= 3000 && id < 3016) return (id - 3000) / 2;
    static constexpr E giants[16] = {kAir, kAir, kEarth, kEarth, kFire, kFire, kWater, kWater, kMagic, kMagic, kTech, kTech, kLife, kLife, kUndead, kUndead};
    static constexpr E first[33] = {kAir, kAir, kAir, kAir, kEarth, kEarth, kEarth, kEarth, kFire, kFire, kFire, kFire, kWater, kWater, kWater, kWater,
                                    kMagic, kMagic, kMagic, kTech, kTech, kTech, kTech, kMagic, kLife, kLife, kLife, kLife, kMagic, kUndead, kUndead, kUndead, kUndead};
    if (id >= 100 && id < 116) return giants[id - 100];
    return id < 33 ? first[id] : -1;
}

// Without a second controller the game stops with "too many Skylanders" as soon as there is a second figure,
// and the port does not offer it one yet: the choice of the player stays hidden until then.
constexpr bool kTwoPlayers = false;

struct FigureMenu {
    int series = 0;        // kSeries
    int element = -1;      // -1: all
    int part = 0;          // SWAP Force: 0 whole figure, 1 top, 2 bottom
    int player = 0;
    bool editor = getenv("WWHD_TEST_EDITOR") != nullptr;   // the editor of the figure on the portal shows instead of the cards
    std::vector<uint32_t> owned[2];  // portal::key() of what each player has put there; anything unknown belongs to player 1
    std::string message;
    double message_until = 0;
    bool dragged = false;  // this touch scrolls: it presses no card
    float speed = 0;
} F;
enum Series { kSwap, kNew, kGiants, kClassic, kVariants, kSidekicks, kMagicItems, kPacks };
constexpr lang::Text kSeries[] = {{"SWAP Force", "SWAP Force"}, {"Neue", "New"}, {"Giants", "Giants"}, {"Klassiker", "Classics"},
                                  {"Varianten", "Variants"}, {"Begleiter", "Sidekicks"}, {"Magie", "Magic"}, {"Abenteuer", "Adventure"}};
// Figure::label in the language of the menu (portal.cpp has the German ones; the others are the same in both)
const char* edition(const char* label) {
    static constexpr lang::Text kEditions[] = {
        {"Legend\xC3\xA4r", "Legendary"}, {"Selten", "Rare"}, {"Serie 2", "Series 2"}, {"Serie 3", "Series 3"}, {"Spezial", "Special"},
        {"Dunkel", "Dark"}, {"Platin", "Platinum"}, {"magischer Effekt", "magic effect"},
        {"schaltet Arena frei", "unlocks an arena"}, {"schaltet Level frei", "unlocks a level"}};
    for (const lang::Text& t : kEditions) if (!strcmp(t.de, label)) return tr(t);
    return label;
}
bool in_series(const portal::Figure& f, int series) {
    const bool variant = f.label && f.kind != portal::kPack && f.kind != portal::kItem;
    switch (series) {
        case kSwap: return f.kind == portal::kTop;  // its variants too: there they can be mixed
        case kVariants: return variant && f.kind != portal::kBottom;
        case kSidekicks: return f.kind == portal::kSidekick;
        case kMagicItems: return f.kind == portal::kItem;
        case kPacks: return f.kind == portal::kPack;
    }
    if (f.kind != portal::kCharacter || variant) return false;
    return series == kNew ? f.id >= 3000 : series == kGiants ? f.id >= 100 && f.id < 200 : f.id < 100;
}
constexpr ImU32 kGold = IM_COL32(255, 206, 84, 255), kInk = IM_COL32(255, 255, 255, 255), kSoft = IM_COL32(178, 198, 224, 255);

// a finger drags the page of the current child window; it glides on when let go
void finger_scroll(bool& dragged, float& speed, bool restart) {
    ImGuiIO& io = ImGui::GetIO();
    if (restart) { ImGui::SetScrollY(0); speed = 0; }
    if (ImGui::IsMouseClicked(0)) dragged = false;
    if (ImGui::IsWindowHovered(ImGuiHoveredFlags_AllowWhenBlockedByActiveItem) && ImGui::IsMouseDragging(0, 14)) dragged = true;
    if (dragged && ImGui::IsMouseDown(0)) {
        ImGui::SetScrollY(ImGui::GetScrollY() - io.MouseDelta.y);
        speed = speed * 0.6f + 0.4f * (io.MouseDelta.y / std::max(io.DeltaTime, 0.001f));
    } else if (std::fabs(speed) > 20) {
        ImGui::SetScrollY(ImGui::GetScrollY() - speed * io.DeltaTime);
        speed *= std::exp(-4.5f * io.DeltaTime);
    }
}

ImU32 fade(ImU32 c, float a) { return (c & ~IM_COL32_A_MASK) | (ImU32)((c >> IM_COL32_A_SHIFT) * a) << IM_COL32_A_SHIFT; }

// text in a box: shrunk to fit its width
void label(ImDrawList* d, ImVec2 a, ImVec2 b, float size, ImU32 color, const char* text, float align = 0.5f) {
    ImFont* f = ImGui::GetFont();
    ImVec2 s = f->CalcTextSizeA(size, FLT_MAX, 0, text);
    if (s.x > b.x - a.x) {
        size *= (b.x - a.x) / s.x;
        s = f->CalcTextSizeA(size, FLT_MAX, 0, text);
    }
    d->AddText(f, size, ImVec2(a.x + (b.x - a.x - s.x) * align, a.y + (b.y - a.y - s.y) * 0.5f), color, text);
}

// a rounded button; on: the chosen one of a group
bool pill(const char* id, const char* text, ImVec2 size, bool on, ImU32 accent = IM_COL32(38, 150, 196, 255), float font = 23) {
    const ImVec2 a = ImGui::GetCursorScreenPos(), b(a.x + size.x, a.y + size.y);
    const bool pressed = ImGui::InvisibleButton(id, size);
    const bool hot = ImGui::IsItemHovered() || ImGui::IsItemFocused();
    ImDrawList* d = ImGui::GetWindowDrawList();
    const float r = size.y * 0.5f;
    d->AddRectFilled(a, b, on ? accent : IM_COL32(255, 255, 255, ImGui::IsItemActive() ? 60 : hot ? 38 : 22), r);
    if (on) d->AddRectFilled(ImVec2(a.x + 4, a.y + 3), ImVec2(b.x - 4, a.y + size.y * 0.52f), IM_COL32(255, 255, 255, 30), size.y * 0.24f);
    d->AddRect(a, b, on ? IM_COL32(255, 255, 255, 170) : IM_COL32(255, 255, 255, 46), r, on ? 2.0f : 1.0f);
    label(d, ImVec2(a.x + 14, a.y), ImVec2(b.x - 14, b.y), font, on ? kInk : IM_COL32(222, 234, 248, 255), text);
    return pressed;
}

void picture(ImDrawList* d, uint16_t id, uint16_t variant, ImVec2 a, float size, float alpha = 1) {
    ImTextureRef t;
    ImVec2 u, v;
    if (portraits::get(id, variant, t, u, v)) d->AddImage(t, a, ImVec2(a.x + size, a.y + size), u, v, fade(kInk, alpha));
    else d->AddRectFilled(a, ImVec2(a.x + size, a.y + size), IM_COL32(60, 80, 110, 255), size * 0.12f);
}

int owner_of(const portal::Placed& p) {
    for (uint32_t k : F.owned[1]) if (k == portal::key(p.id, p.variant)) return 1;
    return 0;
}
// the game's name for mixed halves: "Blast Zone" on "Free Ranger" is Blast Ranger
std::string mixed_name(const std::string& top, const std::string& bottom) {
    return top.substr(0, top.find(' ')) + bottom.substr(bottom.rfind(' '));
}
using portal::is_accessory;
bool same(const portal::Placed& p, const portal::Figure& f) { return p.id == f.id && p.variant == f.variant; }

const char* plain_name(uint16_t id) {  // without the variant
    const portal::Figure* f = portal::find(id, 0xFFFF);
    return f ? f->name : "?";
}

void say(std::string s) {
    F.message = std::move(s);
    F.message_until = now_s() + 3;
}

// puts a figure on the portal for the chosen player
void choose(const portal::Figure& f, const std::vector<portal::Placed>& now) {
    if (is_accessory(f.id)) {  // these come and go beside the figures, one at a time
        for (const auto& p : now)
            if (same(p, f)) {
                portal::remove(p.slot);
                say(std::string(f.name) + tr(" vom Portal genommen", " taken off the portal"));
                return;
            }
        portal::place({&f}, false);
        say(std::string(f.name) + (f.kind == portal::kSidekick ? tr(" begleitet dich", " joins you") : tr(" eingesetzt", " is active")));
        return;
    }
    std::vector<const portal::Figure*> want;
    if (f.kind == portal::kTop) {
        const portal::Figure *top = &f, *bottom = portal::find(f.id - 1000, f.variant);
        const int part = F.series == kSwap ? F.part : 0;  // elsewhere the choice does not show
        for (const auto& p : now) {
            if (is_accessory(p.id) || owner_of(p) != F.player) continue;
            if (part == 1 && p.id >= 1000 && p.id < 1016) bottom = portal::find(p.id, p.variant);
            if (part == 2 && p.id >= 2000 && p.id < 2016) top = portal::find(p.id, p.variant);
        }
        want = {top, bottom};
    } else {
        want = {&f};
    }
    std::vector<uint32_t> keep, ids;
    for (const auto& p : now)
        if (!is_accessory(p.id) && owner_of(p) != F.player) keep.push_back(portal::key(p.id, p.variant));
    for (const portal::Figure* w : want) {
        for (uint32_t k : keep)
            if (k == portal::key(*w)) { say(std::string(w->name) + tr(" steht schon f\xC3\xBCr Spieler ", " is already on the portal for player ") + (F.player ? "1" : "2") + tr(" auf dem Portal", "")); return; }
        ids.push_back(portal::key(*w));
    }
    portal::place(want, true, keep);
    F.owned[F.player] = ids;
    if (want.size() == 2 && want[0]->id - 2000 != want[1]->id - 1000) say(mixed_name(plain_name(want[0]->id), plain_name(want[1]->id)) + tr(" betritt das Portal", " enters the portal"));
    else say(std::string(f.name) + tr(" betritt das Portal", " enters the portal"));
}

void figure_editor(float x, float y, float w, float h);  // figure_editor.h

// the left side: who stands on the portal
void portal_panel(ImVec2 size, const std::vector<portal::Placed>& now) {
    ImDrawList* d = ImGui::GetWindowDrawList();
    const ImVec2 a = ImGui::GetCursorScreenPos(), b(a.x + size.x, a.y + size.y);
    const float mid = (a.x + b.x) * 0.5f;
    d->AddRectFilled(a, b, IM_COL32(255, 255, 255, 16), 26);
    d->AddRect(a, b, IM_COL32(255, 255, 255, 34), 26);

    if (kTwoPlayers) {
        ImGui::SetCursorScreenPos(ImVec2(a.x + 16, a.y + 16));
        const float half = (size.x - 40) * 0.5f;
        if (pill("p1", tr("Spieler 1", "Player 1"), ImVec2(half, 46), F.player == 0)) F.player = 0;
        ImGui::SetCursorScreenPos(ImVec2(a.x + 24 + half, a.y + 16));
        if (pill("p2", tr("Spieler 2", "Player 2"), ImVec2(half, 46), F.player == 1)) F.player = 1;
    } else {
        label(d, ImVec2(a.x + 16, a.y + 16), ImVec2(b.x - 16, a.y + 62), 25, kSoft, tr("Dein Skylander", "Your Skylander"));
    }

    int top = -1, bottom = -1, whole = -1;
    uint16_t top_variant = 0, bottom_variant = 0, whole_variant = 0;
    const portal::Figure* beside = nullptr;  // the item, pack or sidekick
    std::vector<int> slots;
    for (const auto& p : now) {
        if (is_accessory(p.id)) { beside = portal::find(p.id, p.variant); continue; }
        if (owner_of(p) != F.player) continue;
        slots.push_back(p.slot);
        if (p.id >= 2000 && p.id < 2016) { top = p.id; top_variant = p.variant; }
        else if (p.id >= 1000 && p.id < 1016) { bottom = p.id; bottom_variant = p.variant; }
        else { whole = p.id; whole_variant = p.variant; }
    }
    const int shown = whole >= 0 ? whole : top >= 0 ? top : bottom;
    const int e = shown >= 0 ? element_of((uint16_t)shown) : -1;
    const ImU32 glow = e >= 0 ? kElement[e].color : IM_COL32(110, 190, 230, 255);

    // the portal: rings of light that breathe slowly
    const float t = (float)now_s(), pulse = 0.5f + 0.5f * sinf(t * 2.0f);
    const ImVec2 c(mid, a.y + 372);
    for (int i = 7; i >= 0; i--) d->AddEllipseFilled(c, ImVec2(70.0f + i * 11, 16.0f + i * 3.4f), fade(glow, 0.05f + 0.02f * pulse), 0, 48);
    d->AddEllipse(c, ImVec2(118, 30), fade(glow, 0.9f), 0, 64, 3);
    d->AddEllipse(c, ImVec2(94, 22), fade(kInk, 0.35f + 0.3f * pulse), 0, 64, 2);

    auto part_card = [&](int id, uint16_t variant, ImVec2 at, float s, const char* what) {
        if (id >= 0) {
            d->AddRectFilled(ImVec2(at.x + 5, at.y + 8), ImVec2(at.x + s + 5, at.y + s + 8), IM_COL32(0, 0, 0, 80), s * 0.14f);
            picture(d, (uint16_t)id, variant, at, s);
        } else {
            d->AddRect(at, ImVec2(at.x + s, at.y + s), IM_COL32(255, 255, 255, 80), s * 0.14f, 2.0f);
            label(d, at, ImVec2(at.x + s, at.y + s), 18, kSoft, tr("fehlt", "missing"));
        }
        if (what) {
            const ImVec2 u(at.x + 10, at.y + s - 16), v(at.x + s - 10, at.y + s + 12);
            d->AddRectFilled(u, v, IM_COL32(12, 30, 58, 235), 14);
            label(d, u, v, 18, kGold, what);
        }
    };
    const bool pair = top >= 0 && top - 2000 == bottom - 1000 && top_variant == bottom_variant;
    const float bob = sinf(t * 1.6f) * 4;
    if (whole >= 0) {
        part_card(whole, whole_variant, ImVec2(mid - 105, a.y + 122 + bob), 210, nullptr);
    } else if (top >= 0 || bottom >= 0) {
        if (pair) {
            part_card(top, top_variant, ImVec2(mid - 105, a.y + 122 + bob), 210, nullptr);
        } else {
            part_card(top, top_variant, ImVec2(mid - 146, a.y + 100 + bob), 162, tr("Oberteil", "Top"));
            part_card(bottom, bottom_variant, ImVec2(mid - 16, a.y + 186 - bob), 162, tr("Unterteil", "Bottom"));
        }
    } else {
        label(d, ImVec2(a.x + 20, a.y + 190), ImVec2(b.x - 20, a.y + 220), 21, kSoft, tr("Noch niemand auf dem Portal", "Nobody on the portal yet"));
        label(d, ImVec2(a.x + 20, a.y + 220), ImVec2(b.x - 20, a.y + 250), 21, kSoft, tr("Tippe rechts eine Figur an", "Tap a figure on the right"));
    }
    if (shown >= 0) {
        const bool mixed = whole < 0 && top - 2000 != bottom - 1000 && top >= 0 && bottom >= 0;
        const portal::Figure* f = portal::find((uint16_t)shown, whole >= 0 ? whole_variant : top >= 0 ? top_variant : bottom_variant);
        const std::string title = mixed ? mixed_name(plain_name((uint16_t)top), plain_name((uint16_t)bottom))
                                  : whole < 0 && !pair ? plain_name((uint16_t)shown) : f ? f->name : "?";
        label(d, ImVec2(a.x + 16, a.y + 418), ImVec2(b.x - 16, a.y + 456), 30, kInk, title.c_str());
        if (e >= 0) {
            std::string el = tr(kElement[e].name);
            const int e2 = mixed ? element_of((uint16_t)bottom) : e;
            if (e2 != e) el += std::string(" / ") + tr(kElement[e2].name);
            label(d, ImVec2(a.x + 16, a.y + 454), ImVec2(b.x - 16, a.y + 480), 20, glow, el.c_str());
        }
        if (beside) {  // the pictures and buttons leave this much room even on a 16:9 screen
            const float y = std::min(a.y + 494, b.y - 122 - 62);
            const ImVec2 u(a.x + 24, y), v(b.x - 24, y + 52);
            d->AddRectFilled(u, v, IM_COL32(12, 30, 58, 200), 16);
            picture(d, beside->id, beside->variant, ImVec2(u.x + 4, u.y + 4), 44);
            label(d, ImVec2(u.x + 56, u.y), ImVec2(v.x - 10, v.y), 20, kGold, (std::string(tr("mit ", "with ")) + beside->name).c_str(), 0);
        }
        ImGui::SetCursorScreenPos(ImVec2(mid - 130, b.y - 122));
        if (pill("edit", F.editor ? tr("Andere Figur w\xC3\xA4hlen", "Choose another figure") : tr("Bearbeiten", "Edit"), ImVec2(260, 52), true, IM_COL32(196, 128, 24, 255), 22)) F.editor = !F.editor;
        ImGui::SetCursorScreenPos(ImVec2(mid - 100, b.y - 58));
        if (pill("off", tr("Wegnehmen", "Take off"), ImVec2(200, 44), false, 0, 19))
            for (int s : slots) portal::remove(s);
    }
}

// one figure of the grid
bool card(const portal::Figure& f, ImVec2 size, const std::vector<portal::Placed>& now) {
    const ImVec2 a = ImGui::GetCursorScreenPos(), b(a.x + size.x, a.y + size.y);
    ImGui::PushID(&f);
    const bool pressed = ImGui::InvisibleButton("card", size);
    ImGui::PopID();
    if (!ImGui::IsItemVisible()) return pressed;
    const bool held = ImGui::IsItemActive() && !F.dragged, focus = ImGui::IsItemFocused() && ImGui::GetIO().NavVisible;
    bool top = false, bottom = false, whole = false;
    int who = 0;
    for (const auto& p : now) {
        if (same(p, f)) { (f.kind == portal::kTop ? top : whole) = true; who = owner_of(p); }
        if (f.kind == portal::kTop && p.id == f.id - 1000 && p.variant == f.variant) { bottom = true; who = owner_of(p); }
    }
    const bool on = top || bottom || whole;
    const int e = element_of(f.id);
    const ImU32 color = e >= 0 ? kElement[e].color : IM_COL32(64, 190, 190, 255);
    ImDrawList* d = ImGui::GetWindowDrawList();
    const float grow = held ? -4.0f : focus ? 3.0f : 0.0f;
    const ImVec2 p(a.x - grow, a.y - grow), q(b.x + grow, b.y + grow);
    d->AddRectFilled(p, q, IM_COL32(16, 34, 64, 230), 18);
    d->AddRectFilled(p, q, fade(color, on ? 0.42f : 0.20f), 18);
    if (on) d->AddRect(ImVec2(p.x - 3, p.y - 3), ImVec2(q.x + 3, q.y + 3), fade(kGold, 0.35f), 21, 6.0f);
    d->AddRect(p, q, on ? kGold : focus ? kInk : fade(color, 0.55f), 18, on || focus ? 3.5f : 1.5f);
    const float s = q.x - p.x - 16;
    picture(d, f.id, f.variant, ImVec2(p.x + 8, p.y + 8), s);
    if (f.label) {  // which edition, or what a pack does
        const char* text = edition(f.label);
        const float size = 17, w = std::min(s - 4, ImGui::GetFont()->CalcTextSizeA(size, FLT_MAX, 0, text).x + 20);
        const ImVec2 u(p.x + 10, p.y + 10), v(u.x + w, u.y + 25);
        d->AddRectFilled(u, v, IM_COL32(10, 22, 44, 225), 12);
        label(d, ImVec2(u.x + 8, u.y), ImVec2(v.x - 8, v.y), size, kGold, text);
    }
    label(d, ImVec2(p.x + 6, p.y + s + 7), ImVec2(q.x - 6, q.y - 2), 24, kInk, f.name);
    if (on) {
        const char* tag = whole || (top && bottom) ? (is_accessory(f.id) ? tr("Aktiv", "Active") : who ? tr("Spieler 2", "Player 2") : tr("Auf dem Portal", "On the portal")) : top ? tr("Oberteil", "Top") : tr("Unterteil", "Bottom");
        const ImVec2 u(p.x + 14, p.y + s - 22), v(q.x - 14, p.y + s + 4);
        d->AddRectFilled(u, v, kGold, 13);
        label(d, ImVec2(u.x + 6, u.y), ImVec2(v.x - 6, v.y), 18, IM_COL32(46, 30, 0, 255), tag);
    }
    return pressed;
}

void figure_menu() {
    using namespace portal;
    ImGuiIO& io = ImGui::GetIO();
    const ImVec2 ds = io.DisplaySize;
    ImGui::SetNextWindowPos(ImVec2(0, 0), ImGuiCond_Always);
    ImGui::SetNextWindowSize(ds, ImGuiCond_Always);
    if (U.just_opened) {
        ImGui::SetNextWindowFocus();
        U.just_opened = false;
        F.message.clear();
    }
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(0, 0));
    ImGui::PushStyleVar(ImGuiStyleVar_WindowBorderSize, 0.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowRounding, 0.0f);
    const bool shown = ImGui::Begin("##figures", nullptr, ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoSavedSettings |
                                                              ImGuiWindowFlags_NoBackground | ImGuiWindowFlags_NoScrollWithMouse);
    ImGui::PopStyleVar(3);
    bool close = false, settings = false;
    if (shown) {
        const std::vector<Placed> now = placed();
        ImDrawList* d = ImGui::GetWindowDrawList();
        // the game stays visible as a hint of colour
        d->AddRectFilledMultiColor(ImVec2(0, 0), ds, IM_COL32(6, 22, 52, 242), IM_COL32(20, 14, 58, 242), IM_COL32(8, 48, 82, 236), IM_COL32(4, 32, 66, 236));
        const float side = std::max(28.0f, ds.x * 0.028f), left = 340;  // clear of a phone's camera and round corners
        const float x0 = side, x1 = ds.x - side, gx = x0 + left + 26;

        label(d, ImVec2(x0 + 4, 18), ImVec2(x0 + 520, 74), 38, kInk, F.editor ? tr("Skylander bearbeiten", "Edit Skylander") : tr("Skylander w\xC3\xA4hlen", "Choose a Skylander"), 0);
        if (now_s() < F.message_until) {
            const float k = std::min(1.0f, (float)(F.message_until - now_s()) * 2);
            const ImVec2 u(gx + 190, 22), v(x1 - 410, 70);
            d->AddRectFilled(u, v, fade(IM_COL32(255, 206, 84, 60), k), 24);
            label(d, ImVec2(u.x + 14, u.y), ImVec2(v.x - 14, v.y), 21, fade(kGold, k), F.message.c_str());
        }
        ImGui::SetCursorScreenPos(ImVec2(x1 - 390, 20));
        settings = pill("settings", tr("Einstellungen", "Settings"), ImVec2(190, 52), false);
        ImGui::SetCursorScreenPos(ImVec2(x1 - 186, 20));
        close = pill("done", tr("Fertig", "Done"), ImVec2(186, 52), true, IM_COL32(46, 166, 92, 255), 24);

        ImGui::SetCursorScreenPos(ImVec2(x0, 92));
        portal_panel(ImVec2(left, ds.y - 92 - 24), now);

        if (F.editor) figure_editor(gx, 92, x1 - gx, ds.y - 92 - 24);
        else {
        // L / R on a controller go through the series
        const int count = IM_ARRAYSIZE(kSeries);
        int series = F.series;
        if (controller_pressed(input_map::kPadLB)) series = (series + count - 1) % count;
        if (controller_pressed(input_map::kPadRB)) series = (series + 1) % count;
        const float gw = x1 - gx, tw = (gw - 10 * (count - 1)) / count;
        for (int i = 0; i < count; i++) {
            ImGui::SetCursorScreenPos(ImVec2(gx + i * (tw + 10), 92));
            ImGui::PushID(i);
            if (pill("series", tr(kSeries[i]), ImVec2(tw, 56), F.series == i)) series = i;
            ImGui::PopID();
        }
        const bool changed = series != F.series;
        F.series = series;

        float y = 160;
        const bool filter = F.series != kMagicItems && F.series != kPacks;
        if (F.series == kSwap) {  // which half a card changes
            static constexpr lang::Text parts[] = {{"Ganze Figur", "Whole figure"}, {"Nur Oberteil", "Top only"}, {"Nur Unterteil", "Bottom only"}};
            const float pw = (gw - 20) / 3;
            for (int i = 0; i < 3; i++) {
                ImGui::SetCursorScreenPos(ImVec2(gx + i * (pw + 10), y));
                ImGui::PushID(100 + i);
                if (pill("part", tr(parts[i]), ImVec2(pw, 50), F.part == i, IM_COL32(196, 128, 24, 255), 22)) F.part = i;
                ImGui::PopID();
            }
            y += 62;
        }
        if (filter) {
            const float ew = (gw - 8 * kElements) / (kElements + 1);
            for (int i = -1; i < kElements; i++) {
                ImGui::SetCursorScreenPos(ImVec2(gx + (i + 1) * (ew + 8), y));
                ImGui::PushID(200 + i);
                const ImU32 c = i < 0 ? IM_COL32(90, 110, 140, 255) : kElement[i].color;
                if (pill("element", i < 0 ? tr("Alle", "All") : tr(kElement[i].name), ImVec2(ew, 48), F.element == i, fade(c, 0.85f), 21)) F.element = i;
                if (i >= 0 && F.element != i) {
                    const ImVec2 m = ImGui::GetItemRectMin(), n = ImGui::GetItemRectMax();
                    d->AddRect(m, n, fade(c, 0.9f), 24, 2.0f);
                }
                ImGui::PopID();
            }
            y += 58;
        }

        ImGui::SetCursorScreenPos(ImVec2(gx - 8, y));
        ImGui::PushStyleColor(ImGuiCol_ChildBg, 0);
        ImGui::PushStyleVar(ImGuiStyleVar_ScrollbarSize, 8.0f);
        if (ImGui::BeginChild("grid", ImVec2(gw + 16, ds.y - y - 14), ImGuiChildFlags_NavFlattened, ImGuiWindowFlags_NoBackground)) {
            finger_scroll(F.dragged, F.speed, changed);
            const float gap = 14, width = ImGui::GetContentRegionAvail().x - 16;
            const int columns = std::max(3, (int)((width + gap) / (144 + gap)));
            const float w = (width - gap * (columns - 1)) / columns;
            const ImVec2 cell(w, w + 32);
            const ImVec2 origin = ImGui::GetCursorPos();
            int n = 0;
            for (const Figure& f : catalog()) {
                if (!in_series(f, F.series) || (filter && F.element >= 0 && element_of(f.id) != F.element)) continue;
                ImGui::SetCursorPos(ImVec2(origin.x + 8 + n % columns * (w + gap), origin.y + 8 + n / columns * (cell.y + gap)));
                if (card(f, cell, now) && !F.dragged) choose(f, now);
                n++;
            }
            ImGui::SetCursorPos(ImVec2(origin.x, origin.y + 8 + (n + columns - 1) / columns * (cell.y + gap)));
            ImGui::Dummy(ImVec2(1, 1));
        }
        ImGui::EndChild();
        ImGui::PopStyleVar();
        ImGui::PopStyleColor();
        }
    }
    ImGui::End();
    if (controller_pressed(input_map::kPadB) && !g_pad_b_used) close = true;
    g_pad_b_used = false;
    if (settings) {
        g_view = kViewSettings;
        U.just_opened = true;
    } else if (close) {
        F.editor = false;
        figure_edit::request(false);
        set_open(false);
    }
}
