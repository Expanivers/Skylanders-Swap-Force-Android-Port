// The page "Spielstand" of the settings: the progress of the loaded save slot (hle/progress_cheat.h).
// Included by overlay.cpp only (inside its anonymous namespace), after figure_editor.h (stepper).
struct ProgressMenu {
    std::string group;      // the open group; empty: the list of groups
    bool confirm = false;   // "everything to 100 %" was pressed once
    std::string confirm_group;  // the same for "all" / "none" of the open group
    bool confirm_value = false;
    bool top = false;       // scroll to the start
    double read = 0, seen = 0;
    progress_cheat::Status status;
    std::vector<progress_cheat::Group> groups;
} P;

void progress_changed() { P.read = 0; }

// a question with yes and no below the text; 1 yes, 0 no, -1 not answered yet
int progress_question(const char* title, const char* text, const char* yes) {
    const float next = setting(title, text, 190 + 8 + 150);
    ImGui::PushID("question");
    int answer = -1;
    if (pill("yes", yes, ImVec2(190, 46), true, IM_COL32(200, 84, 60, 255), 20) && !S.dragged) answer = 1;
    ImGui::SameLine(0, 8);
    if (pill("no", tr("Abbrechen", "Cancel"), ImVec2(150, 46), false, 0, 20) && !S.dragged) answer = 0;
    ImGui::PopID();
    setting_end(next);
    return answer;
}

void progress_group(const progress_cheat::Group& g) {
    const float next = setting(tr(g.name_de.c_str(), g.name_en.c_str()), nullptr, 150);
    const bool back = pill("back", tr("Zur\xC3\xBC""ck", "Back"), ImVec2(150, 46), true, IM_COL32(38, 150, 196, 255), 20) && !S.dragged;
    setting_end(next);
    if (back) { P.group.clear(); P.confirm_group.clear(); P.top = true; return; }

    const bool story = g.id == "story", forward = story || g.id == "modes";  // these cannot be taken back
    if (!g.locked && !forward) {
        if (P.confirm_group == g.id) {
            const int answer = progress_question(P.confirm_value ? tr("Wirklich alles hier?", "Really everything here?") : tr("Wirklich alles hier zur\xC3\xBC""cksetzen?", "Really reset everything here?"),
                                                 tr("Vorher wird eine Sicherungskopie angelegt.", "A backup copy is made first."), tr("Ja", "Yes"));
            if (answer == 1) { progress_cheat::set_group(g.id, P.confirm_value); progress_changed(); }
            if (answer >= 0) P.confirm_group.clear();
        } else if (int i = choice(tr("Alle zusammen", "All at once"), nullptr, {tr("Alles", "All"), tr("Nichts", "None")}, -1, 128); i >= 0) {
            P.confirm_group = g.id;
            P.confirm_value = i == 0;
        }
    }
    if (story && !g.items.empty()) {
        const progress_cheat::Item& i = g.items[0];
        const std::string text = std::string(tr("Erreicht: ", "Reached: ")) + i.note + tr(". Abschlie\xC3\x9F""en \xC3\xB6""ffnet alle Kapitel und die Stadt nach dem Finale. Zur\xC3\xBC""ck geht es nur mit der Sicherungskopie.",
                                                                                       ". Finishing opens all chapters and the town after the finale. The only way back is the backup copy.");
        if (i.value >= i.max) setting_end(setting(tr("Geschichte abgeschlossen", "Story finished"), nullptr, 0));
        else if (P.confirm_group == g.id) {
            const int answer = progress_question(tr("Geschichte wirklich abschlie\xC3\x9F""en?", "Really finish the story?"), text.c_str(), tr("Ja", "Yes"));
            if (answer == 1) { progress_cheat::set_group(g.id, true); progress_changed(); }
            if (answer >= 0) P.confirm_group.clear();
        } else if (press(tr("Geschichte", "Story"), text.c_str(), tr("Abschlie\xC3\x9F""en", "Finish"))) {
            P.confirm_group = g.id;
        }
        return;
    }
    for (const progress_cheat::Item& i : g.items) {
        ImGui::PushID(i.id);
        const char* note = i.note.empty() ? nullptr : i.note.c_str();
        if (g.locked) {
            const std::string v = std::to_string(i.value) + " / " + std::to_string(i.max);
            setting_end(setting(i.name.c_str(), v.c_str(), 0));
        } else if (i.max == 1) {
            if (toggle(i.name.c_str(), note, i.value != 0, !(forward && i.value))) { progress_cheat::set(g.id, i.id, !i.value); progress_changed(); }
        } else if (i.max <= 4) {  // stars, difficulty
            const int v = i.max == 3 ? choice(i.name.c_str(), note, {"0", "1", "2", "3"}, i.value, 60) : choice(i.name.c_str(), note, {"0", "1", "2", "3", "4"}, i.value, 60);
            if (v >= 0) { progress_cheat::set(g.id, i.id, v); progress_changed(); }
        } else {
            const std::string text = std::to_string(i.value) + " / " + std::to_string(i.max);
            if (const int v = stepper(i.name.c_str(), text.c_str(), i.value, 1, 5, 0, i.max); v != i.value) { progress_cheat::set(g.id, i.id, v); progress_changed(); }
        }
        ImGui::PopID();
    }
    if (g.items.empty()) setting_end(setting(tr("Hier gibt es nichts.", "There is nothing here."), nullptr, 0));
}

void page_progress() {
    progress_cheat::request(true);
    const double t = now_s();
    if (P.seen && t - P.seen > 0.5) { P.group.clear(); P.confirm = false; P.confirm_group.clear(); }  // the page was left
    P.seen = t;
    if (t - P.read > 0.25 || t < P.read) {
        P.status = progress_cheat::status();
        P.groups = progress_cheat::groups();
        P.read = t;
    }
    if (P.top) { ImGui::SetScrollY(0); P.top = false; }
    if (!P.status.valid) {
        P.group.clear();
        P.confirm = false;
        setting_end(setting(swap_slot_loaded() ? tr("Noch nicht in Holzhausen", "Not in Woodburrow yet") : tr("Kein Spielstand geladen", "No save game loaded"),
                            tr("Lade im Spiel deinen Spielstand und geh in die Stadt Holzhausen, dann \xC3\xB6""ffne diese Seite noch einmal. In Arenen geht es nicht.",
                               "Load your save game in the game and go to the town of Woodburrow, then open this page again. It does not work in arenas."), 0));
        if (swap_slot_loaded() &&
            press(tr("Direkt nach Holzhausen", "Straight to Woodburrow"),
                  tr("\xC3\x9C""berspringt das Tutorial und bringt dich mit diesem Spielstand in die erste Stadt.", "Skips the tutorial and takes this save game to the first town."),
                  tr("Los", "Go"), 150)) {
            swap_go_to_town();
            set_open(false);
        }
        return;
    }
    for (const progress_cheat::Group& g : P.groups)
        if (g.id == P.group) { progress_group(g); return; }
    P.group.clear();

    const progress_cheat::Status& s = P.status;
    char line[160];
    snprintf(line, sizeof line, tr("%d von %d Kapiteln, %d %% der Geschichte, %d Portalmeister-Sterne", "%d of %d chapters, %d%% of the story, %d portal master stars"),
             s.levels_done, s.levels, s.percent, s.stars);
    const std::string message = progress_cheat::message();
    setting_end(setting(tr("Dein Spielstand", "Your save game"), (line + (message.empty() ? "" : "\n" + message)).c_str(), 0));

    if (P.confirm) {
        const int answer = progress_question(tr("Wirklich alles auf 100 %?", "Really everything to 100%?"),
                                             tr("Das \xC3\xA4ndert den ganzen Spielstand und l\xC3\xA4sst sich im Spiel nicht zur\xC3\xBC""cknehmen. Vorher wird er nach backup-before-100 kopiert; klappt das nicht, passiert nichts. "
                                                "Geh danach ins Hauptmen\xC3\xBC und lade ihn neu.",
                                                "This changes the whole save game and cannot be undone in the game. It is copied to backup-before-100 first; if that fails, nothing happens. "
                                                "Afterwards go to the main menu and load it again."),
                                             tr("Ja, alles", "Yes, all"));
        if (answer == 1) { progress_cheat::complete_all(); progress_changed(); }
        if (answer >= 0) P.confirm = false;
    } else if (press(tr("Alles auf 100 %", "Everything to 100%"),
                     tr("Geschichte, Sterne, Fundst\xC3\xBC""cke, Auszeichnungen und alle Modi. Figuren und Gold bleiben, wie sie sind.",
                        "Story, stars, collectibles, accolades and all modes. Figures and gold stay as they are."), tr("100 % \xE2\x80\xA6", "100% \xE2\x80\xA6"))) {
        P.confirm = true;
    }
    for (const progress_cheat::Group& g : P.groups) {
        int full = 0;
        for (const progress_cheat::Item& i : g.items) full += i.value >= i.max;
        std::string text;
        if (g.id == "story" && !g.items.empty()) text = std::string(tr("Erreicht: ", "Reached: ")) + g.items[0].note;
        else if (g.locked && !g.items.empty()) text = std::to_string(g.items[0].value) + " / " + std::to_string(g.items[0].max) + tr(". Ergibt sich aus Sternen und Auszeichnungen.", ". Follows from stars and accolades.");
        else text = std::to_string(full) + tr(" von ", " of ") + std::to_string(g.items.size()) + tr(" vollst\xC3\xA4ndig", " complete");
        ImGui::PushID(g.id.c_str());
        if (press(tr(g.name_de.c_str(), g.name_en.c_str()), text.c_str(), g.locked ? tr("Ansehen", "View") : tr("Bearbeiten", "Edit"), 170)) {
            P.group = g.id;
            P.confirm = false;
            P.top = true;
        }
        ImGui::PopID();
    }
}
