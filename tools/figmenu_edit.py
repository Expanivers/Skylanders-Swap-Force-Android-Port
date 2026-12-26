"""One-off: hooks the figure menu into the overlay, the portal, the touch controls and the build."""
def edit(path, *subs):
    s = open(path, encoding="utf-8", newline="").read()
    crlf = "\r\n" in s
    s = s.replace("\r\n", "\n")
    for a, b in subs:
        assert s.count(a) == 1, (path, s.count(a), a[:90])
        s = s.replace(a, b)
    open(path, "w", encoding="utf-8", newline="").write(s.replace("\n", "\r\n") if crlf else s)

S = "C:/SwapPort/swap/runtime/src/"
edit(S + "hle/portal.h",
     ("void place(const std::vector<const Figure*>& figures, bool replace);",
      "// keep: ids that stay all the same (the other player's).\n"
      "void place(const std::vector<const Figure*>& figures, bool replace, const std::vector<uint16_t>& keep = {});"))
s = open(S + "hle/portal.cpp", encoding="utf-8").read()
subs = [("void place(const std::vector<const Figure*>& figures, bool replace) {", "void place(const std::vector<const Figure*>& figures, bool replace, const std::vector<uint16_t>& keep) {"),
        ("            if (!s.used || is_item((uint16_t)(s.tag[0x10] | s.tag[0x11] << 8))) continue;\n",
         "            const uint16_t id = (uint16_t)(s.tag[0x10] | s.tag[0x11] << 8);\n"
         "            if (!s.used || is_item(id) || std::find(keep.begin(), keep.end(), id) != keep.end()) continue;\n")]
if "3011" not in s:
    subs.append(('        {3010, 0x2000, kCharacter, "Countdown"},\n', '        {3010, 0x2000, kCharacter, "Countdown"},\n'
                 '        {3011, 0x2000, kCharacter, "Wind-Up"},\n        {3012, 0x2000, kCharacter, "Roller Brawl"},\n'
                 '        {3013, 0x2000, kCharacter, "Grim Creeper"},\n        {3014, 0x2000, kCharacter, "Rip Tide"},\n'
                 '        {3015, 0x2000, kCharacter, "Punk Shock"},\n'))
edit(S + "hle/portal.cpp", *subs)

edit(S + "overlay/touch_pad.cpp",
     ('#include "overlay.h"\n', '#include "../hle/portal.h"\n#include "figures.h"\n#include "overlay.h"\n'),
     ("    int stick;         // 1 left, 2 right, 3 menu, 0 button\n", "    int stick;         // 1 left, 2 right, 3 settings, 4 figure menu, 0 button\n"),
     ('    {"Menu", 0, 0.24f, 0.07f, 0.045f, 3},\n', '    {"Menu", 0, 0.24f, 0.07f, 0.045f, 3},\n    {"", 0, 0.44f, 0.095f, 0.070f, 4},\n'),
     ("        if (kControls[c].stick == 3) { overlay::set_open(true); return true; }\n",
      "        if (kControls[c].stick == 3) { overlay::open_settings(); return true; }\n"
      "        if (kControls[c].stick == 4) { overlay::open_figures(); return true; }\n"),
     ("        const float r = k.r * h;\n        d->AddCircleFilled(c, r, t",
      "        const float r = k.r * h;\n"
      "        if (k.stick == 4) {  // the picture of the figure on the portal: opens the figure menu\n"
      "            int id = -1;\n"
      "            for (const portal::Placed& p : portal::placed())\n"
      "                if ((p.id < 200 || p.id >= 300) && (id < 0 || p.id >= 2000)) id = p.id;\n"
      "            ImTextureRef tex;\n"
      "            ImVec2 u, v;\n"
      "            d->AddCircleFilled(c, r, IM_COL32(10, 30, 60, 150), 64);\n"
      "            if (id >= 0 && portraits::get((uint16_t)id, tex, u, v)) {\n"
      "                const float m = 0.06f;  // without the picture's soft frame\n"
      "                const ImVec2 u2(u.x + (v.x - u.x) * m, u.y + (v.y - u.y) * m), v2(v.x - (v.x - u.x) * m, v.y - (v.y - u.y) * m);\n"
      "                d->AddImageRounded(tex, ImVec2(c.x - r, c.y - r), ImVec2(c.x + r, c.y + r), u2, v2, IM_COL32(255, 255, 255, 225), r);\n"
      "            } else {\n"
      "                const ImVec2 ts = ImGui::GetFont()->CalcTextSizeA(r * 1.2f, FLT_MAX, 0, \"?\");\n"
      "                d->AddText(ImGui::GetFont(), r * 1.2f, ImVec2(c.x - ts.x / 2, c.y - ts.y / 2), IM_COL32(255, 255, 255, 220), \"?\");\n"
      "            }\n"
      "            d->AddCircle(c, r, IM_COL32(255, 206, 84, 235), 64, h * 0.005f);\n"
      "            continue;\n"
      "        }\n"
      "        d->AddCircleFilled(c, r, t"))

P = "C:/SwapPort/tools/patch_runtime.py"
edit(P,
     ('"    int tab = kPortal, select_tab = -1;"', '"    int tab = kGraphics, select_tab = -1;"'),
     ("""      ("void settings_window() {\\n", '#include "portal_page.h"\\n\\nvoid settings_window() {\\n'),\n""",
      """      ("void settings_window() {\\n", 'std::atomic<bool> g_figures{true};  // the open overlay shows the figure menu, not the settings\\n#include "figure_menu.h"\\n\\nvoid settings_window() {\\n'),\n"""
      """      ("        if (test.tab >= 0) U.select_tab = U.tab = test.tab;\\n", "        if (test.tab >= 0) U.select_tab = U.tab = test.tab;\\n        if (test.tab > 0) g_figures = false;\\n"),\n"""
      """      ("bool blocks_input() { return captures()", "void open_figures() { g_figures = true; set_open(true); }\\nvoid open_settings() { g_figures = false; set_open(true); }\\nbool blocks_input() { return captures()"),\n"""
      """      ("    if (!open) g_wait_release = true;\\n", "    if (!open) g_wait_release = true;\\n    if (!open) g_figures = true;  // F1, Home and a held Minus open the figure menu\\n"),\n"""),
     ("case kPortal: tab_portal(); break;", "case kPortal: g_figures = true; U.just_opened = true; U.select_tab = U.tab = kGraphics; break;"),
     ('\'{"Portal", "Graphics"', '\'{"Skylander", "Graphics"'),
     ("      ('#include \"text_entry.h\"\\n', '#include \"text_entry.h\"\\n#include \"touch_pad.h\"\\n'),\n",
      "      ('#include \"text_entry.h\"\\n', '#include \"text_entry.h\"\\n#include \"figures.h\"\\n#include \"touch_pad.h\"\\n'),\n"),
     ("touch_pad::draw(io.DisplaySize.x, io.DisplaySize.y);\\n    if (open) settings_window();\\n",
      "touch_pad::draw(io.DisplaySize.x, io.DisplaySize.y);\\n    if (open && g_figures) figure_menu();\\n    else if (open) settings_window();\\n"))
C = "C:/SwapPort/swap/CMakeLists.txt"
t = open(C, encoding="utf-8").read()
if "portraits" not in t:
    edit(C, ("${GEN_DIR}/table.c ${GEN_DIR}/imports.c)", "${GEN_DIR}/table.c ${GEN_DIR}/imports.c ${GEN_DIR}/portraits.c)"))
print("ok")
