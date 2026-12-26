// The editor of the figure on the portal: the right side of the figure menu while F.editor is set.
// Included by overlay.cpp only (inside its anonymous namespace), after settings_menu.h.

// a number with buttons for small and large steps; returns the new value
int stepper(const char* title, const char* text, int value, int small, int large, int lo, int hi) {
    const float next = setting(title, text, 5 * 74 + 130 + 5 * 8);
    int out = value;
    char l[5][16];
    snprintf(l[0], 16, "-%d", large);
    snprintf(l[1], 16, "-%d", small);
    snprintf(l[2], 16, "+%d", small);
    snprintf(l[3], 16, "+%d", large);
    ImGui::PushID(title);
    if (pill("a", l[0], ImVec2(74, 46), false, 0, 18)) out -= large;
    ImGui::SameLine(0, 8);
    if (pill("b", l[1], ImVec2(74, 46), false, 0, 18)) out -= small;
    ImGui::SameLine(0, 8);
    const ImVec2 p = ImGui::GetCursorScreenPos();
    char v[16];
    snprintf(v, sizeof v, "%d", value);
    label(ImGui::GetWindowDrawList(), p, ImVec2(p.x + 130, p.y + 46), 28, kGold, v);
    ImGui::Dummy(ImVec2(130, 46));
    ImGui::SameLine(0, 8);
    if (pill("c", l[2], ImVec2(74, 46), false, 0, 18)) out += small;
    ImGui::SameLine(0, 8);
    if (pill("d", l[3], ImVec2(74, 46), false, 0, 18)) out += large;
    ImGui::SameLine(0, 8);
    if (pill("e", "Max", ImVec2(74, 46), false, 0, 18)) out = hi;
    ImGui::PopID();
    setting_end(next);
    return S.dragged ? value : std::clamp(out, lo, hi);
}

struct HatMenu {
    bool open = getenv("WWHD_TEST_HATS") != nullptr;  // the hats show instead of the values
    bool restart = false, dragged = false;
    float speed = 0;
    double seen = 0;  // when the editor was last drawn
    std::vector<figure_edit::Hat> all;
} H;

// The game's picture of a hat: ids from 10000 on of portraits::get. False: there is none, only the name shows.
bool hat_picture(ImDrawList* d, int id, ImVec2 a, float size) {
    ImTextureRef t;
    ImVec2 u, v;
    if (!portraits::get((uint16_t)(10000 + id), t, u, v)) return false;
    d->AddImage(t, a, ImVec2(a.x + size, a.y + size), u, v);
    return true;
}

bool hat_card(int id, const char* name, const char* bonus, ImVec2 size, bool on) {
    const ImVec2 a = ImGui::GetCursorScreenPos(), b(a.x + size.x, a.y + size.y);
    ImGui::PushID(id);
    const bool pressed = ImGui::InvisibleButton("hat", size);
    ImGui::PopID();
    if (!ImGui::IsItemVisible()) return pressed;
    const bool held = ImGui::IsItemActive() && !H.dragged, focus = ImGui::IsItemFocused() && ImGui::GetIO().NavVisible;
    ImDrawList* d = ImGui::GetWindowDrawList();
    const float grow = held ? -4.0f : focus ? 3.0f : 0.0f;
    const ImVec2 p(a.x - grow, a.y - grow), q(b.x + grow, b.y + grow);
    d->AddRectFilled(p, q, IM_COL32(16, 34, 64, 230), 18);
    d->AddRectFilled(p, q, on ? fade(kGold, 0.28f) : IM_COL32(110, 160, 220, 34), 18);
    d->AddRect(p, q, on ? kGold : focus ? kInk : IM_COL32(255, 255, 255, 60), 18, on || focus ? 3.5f : 1.5f);
    const float text = q.y - 62, s = text - p.y - 8;
    if (!id || !hat_picture(d, id, ImVec2((p.x + q.x - s) * 0.5f, p.y + 6), s)) {
        // no picture: the name in its place
        ImFont* f = ImGui::GetFont();
        const float w = q.x - p.x - 24;
        const char* shown = id ? name : "\xE2\x80\x93";
        const ImVec2 n = f->CalcTextSizeA(24, FLT_MAX, w, shown);
        d->AddText(f, 24, ImVec2(p.x + 12 + std::max(0.0f, w - n.x) * 0.5f, p.y + 8 + std::max(0.0f, s - n.y) * 0.5f), kSoft, shown, nullptr, w);
    }
    label(d, ImVec2(p.x + 8, text), ImVec2(q.x - 8, text + 28), 22, on ? kGold : kInk, name);
    // the bonus: one line, or two when it has more than two parts
    const char* half = nullptr;
    int commas = 0;
    for (const char* k = bonus; *k; k++)
        if (*k == ',' && ++commas == 2) half = k;
    if (half) {
        label(d, ImVec2(p.x + 8, text + 25), ImVec2(q.x - 8, text + 43), 15, kSoft, std::string(bonus, half).c_str());
        label(d, ImVec2(p.x + 8, text + 41), ImVec2(q.x - 8, text + 59), 15, kSoft, half + 2);
    } else {
        label(d, ImVec2(p.x + 8, text + 28), ImVec2(q.x - 8, text + 54), 17, kSoft, bonus);
    }
    return pressed;
}

// every hat of the game; returns the chosen id or -1
int hat_menu(float x, float y, float w, float h, int now) {
    int hit = -1;
    ImDrawList* d = ImGui::GetWindowDrawList();
    label(d, ImVec2(x + 6, y), ImVec2(x + w - 230, y + 52), 28, kGold, tr("Welcher Hut?", "Which hat?"), 0);
    ImGui::SetCursorScreenPos(ImVec2(x + w - 210, y));
    if (pill("hats_back", tr("Zur\xC3\xBC""ck", "Back"), ImVec2(200, 52), true, IM_COL32(38, 150, 196, 255), 22)) H.open = false;
    ImGui::SetCursorScreenPos(ImVec2(x - 8, y + 60));
    ImGui::PushStyleColor(ImGuiCol_ChildBg, 0);
    ImGui::PushStyleVar(ImGuiStyleVar_ScrollbarSize, 8.0f);
    if (ImGui::BeginChild("hats", ImVec2(w + 16, h - 60), ImGuiChildFlags_NavFlattened, ImGuiWindowFlags_NoBackground)) {
        finger_scroll(H.dragged, H.speed, false);
        const float gap = 14, width = ImGui::GetContentRegionAvail().x - 16;
        const int columns = std::max(3, (int)((width + gap) / (170 + gap)));
        const float cw = (width - gap * (columns - 1)) / columns;
        const ImVec2 cell(cw, 190), origin = ImGui::GetCursorPos();
        const int count = (int)H.all.size() + 1;
        for (int n = 0; n < count; n++) {
            const figure_edit::Hat* t = n ? &H.all[(size_t)n - 1] : nullptr;
            const float top = origin.y + 8 + n / columns * (cell.y + gap);
            ImGui::SetCursorPos(ImVec2(origin.x + 8 + n % columns * (cw + gap), top));
            if (H.restart && (t ? t->id : 0) == now) ImGui::SetScrollY(std::max(0.0f, top - h * 0.3f));  // shows the current one
            if (hat_card(t ? t->id : 0, t ? t->name.c_str() : tr("Kein Hut", "No hat"), t ? t->bonus.c_str() : "", cell, (t ? t->id : 0) == now) && !H.dragged)
                hit = t ? t->id : 0;
        }
        H.restart = false;
        ImGui::SetCursorPos(ImVec2(origin.x, origin.y + 8 + (count + columns - 1) / columns * (cell.y + gap)));
        ImGui::Dummy(ImVec2(1, 1));
    }
    ImGui::EndChild();
    ImGui::PopStyleVar();
    ImGui::PopStyleColor();
    return hit == now ? -1 : hit;
}

void figure_editor(float x, float y, float w, float h) {
    using namespace figure_edit;
    request(true);
    static State shown;
    static double read = 0;
    if (const double t = now_s(); t - read > 0.1 || t < read) { shown = state(); read = t; }
    const State& s = shown;
    if (H.seen && now_s() - H.seen > 0.5) {  // the menu was closed in between
        H.open = false;
        H.all.clear();  // read again: the menu may have another language now
    }
    H.seen = now_s();
    if (H.all.empty() && s.valid) H.all = hats();
    if (H.open && s.valid && !H.all.empty()) {
        if (int id = hat_menu(x, y, w, h, s.hat); id >= 0) { set_hat(id); read = 0; }
        return;
    }
    ImGui::SetCursorScreenPos(ImVec2(x, y));
    ImGui::PushStyleColor(ImGuiCol_ChildBg, 0);
    ImGui::PushStyleVar(ImGuiStyleVar_ScrollbarSize, 8.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing, ImVec2(8, 3));
    if (ImGui::BeginChild("editor", ImVec2(w, h), ImGuiChildFlags_NavFlattened, ImGuiWindowFlags_NoBackground)) {
        finger_scroll(S.dragged, S.speed, false);
        ImDrawList* d = ImGui::GetWindowDrawList();
        if (!s.valid) {
            const ImVec2 a = ImGui::GetCursorScreenPos();
            label(d, ImVec2(a.x, a.y + 150), ImVec2(a.x + w, a.y + 190), 27, kInk, tr("Noch keine Figur im Spiel", "No figure in the game yet"));
            label(d, ImVec2(a.x, a.y + 195), ImVec2(a.x + w, a.y + 225), 21, kSoft, tr("Geh mit deinem Skylander in ein Level oder in die Stadt und \xC3\xB6""ffne den Editor dann noch einmal.",
                     "Take your Skylander into a level or the town, then open the editor again."));
            label(d, ImVec2(a.x, a.y + 225), ImVec2(a.x + w, a.y + 255), 21, kSoft, tr("Gerade gewechselt? Warte, bis die Figur im Spiel steht.", "Just swapped? Wait until the figure is in the game."));
        } else {
            if (int v = stepper("Gold", nullptr, s.money, 100, 5000, 0, kMaxMoney); v != s.money) { set_money(v); read = 0; }
            if (int v = stepper("Level", tr("Setzt auch die Erfahrung auf den Anfang dieses Levels.", "Also sets the experience to the start of this level."), s.level, 1, 5, 1, std::max(1, s.max_level)); v != s.level) { set_level(v); read = 0; }
            if (!H.all.empty()) {
                std::string text = tr("Kein Hut", "No hat");
                for (const Hat& t : H.all) if (t.id == s.hat) text = t.name + (t.bonus.empty() ? "" : "\n" + t.bonus);
                const ImVec2 a = ImGui::GetCursorScreenPos();
                const float right = a.x + ImGui::GetContentRegionAvail().x - 14 - 210 - 18;
                const float before = ImGui::GetCursorPosY();
                if (press(tr("Hut", "Hat"), text.c_str(), tr("Ausw\xC3\xA4hlen", "Choose"), 210)) { H.open = H.restart = true; H.speed = 0; H.dragged = false; }
                const float row = ImGui::GetCursorPosY() - before;
                if (s.hat) hat_picture(d, s.hat, ImVec2(right - 84, a.y + (row - 76) * 0.5f), 70);
            }
            if (press(tr("Alle F\xC3\xA4higkeiten", "All abilities"), tr("Schaltet alles frei, auch den Seelenstein und beide Wege.", "Unlocks everything, including the Soul Gem and both paths."),
                      tr("Freischalten", "Unlock"), 210)) unlock_all();
            for (int p = 0; p < (int)s.parts.size(); p++) {
                const Part& part = s.parts[p];
                const std::string head = s.parts.size() > 1 ? std::string(p ? tr("Unterteil: ", "Bottom: ") : tr("Oberteil: ", "Top: ")) + part.name : tr("F\xC3\xA4higkeiten", "Abilities");
                ImGui::Dummy(ImVec2(1, 8));
                const ImVec2 a = ImGui::GetCursorScreenPos();
                d->AddText(ImGui::GetFont(), 25, ImVec2(a.x + 6, a.y), kGold, head.c_str());
                ImGui::Dummy(ImVec2(1, 32));
                ImGui::PushID(p);
                if (!part.path_name[0].empty() && !part.path_name[1].empty())
                    if (int i = choice(tr("Weg", "Path"), tr("Von den beiden Wegen gilt immer nur einer.", "Only one of the two paths counts at a time."), {part.path_name[0].c_str(), part.path_name[1].c_str()}, part.path - 1, 250); i >= 0)
                        choose_path(p, i + 1);
                for (int i = 0; i < (int)s.abilities.size(); i++) {
                    const Ability& b = s.abilities[i];
                    if (b.part != p) continue;
                    ImGui::PushID(i);
                    std::string text = b.description;
                    static constexpr lang::Text kinds[] = {{"", ""}, {"Weg A", "Path A"}, {"Weg B", "Path B"}, {"Seelenstein", "Soul Gem"}, {"Wow-Pow", "Wow Pow"}};
                    std::string tag = b.path > 0 && b.path < 5 ? tr(kinds[b.path]) : "";
                    if (b.price) tag += (tag.empty() ? "" : ", ") + std::to_string(b.price) + " Gold";
                    if (!b.active) tag += tr(", anderer Weg", ", other path");
                    if (!tag.empty()) text += (text.empty() ? "" : "\n") + tag;
                    const std::string name = b.name.empty() ? tr("F\xC3\xA4higkeit ", "Ability ") + std::to_string(i + 1) : b.name;
                    if (toggle(name.c_str(), text.empty() ? nullptr : text.c_str(), b.owned)) { set_ability(i, !b.owned); read = 0; }
                    ImGui::PopID();
                }
                ImGui::PopID();
            }
        }
    }
    ImGui::EndChild();
    ImGui::PopStyleVar(2);
    ImGui::PopStyleColor();
}
