"""One-off: the Portal page in the menu (portal_page.h and patch_runtime.py)."""
F = "C:/SwapPort/swap/runtime/src/overlay/portal_page.h"
s = open(F, encoding="utf-8").read()
a = "            if (ImGui::Button(f.name, ImVec2(cell, 0))) {\n                if (f.kind == kItem)"
if a in s:
    s = s.replace(a, "            if (ImGui::Button(f.name, ImVec2(cell, 0))) {\n                if (f.kind == kTop) {  // both halves\n"
                     "                    top = bottom = f.id - 2000;\n                    show({&all[top], &all[16 + bottom]});\n"
                     "                } else if (f.kind == kItem)")
    open(F, "w", encoding="utf-8", newline="\n").write(s)

P = "C:/SwapPort/tools/patch_runtime.py"
t = open(P, encoding="utf-8").read()
a = 'patch(R + "overlay/overlay.cpp",\n'
assert t.count(a) == 1
if "portal_page.h" not in t:
    t = t.replace(a, a + r'''      ("enum Tab { kSaves, kGraphics, kDisplay, kMods, kControls, kAbout, kTabs };",
       "// kSaves and kMods are Zelda's (they edit that game's memory): not shown\nenum Tab { kPortal, kGraphics, kDisplay, kControls, kAbout, kTabs, kSaves, kMods };"),
      ('{"Saves", "Graphics", "Display", "Mods", "Controls", "Language / About"}', '{"Portal", "Graphics", "Display", "Controls", "Language / About"}'),
      ('{"saves", "graphics", "display", "mods", "controls", "about"}', '{"portal", "graphics", "display", "controls", "about"}'),
      ("    int tab = kSaves, select_tab = -1;", "    int tab = kPortal, select_tab = -1;"),
      ("void settings_window() {\n", '#include "portal_page.h"\n\nvoid settings_window() {\n'),
      ("                    case kSaves: tab_saves(); break;\n", "                    case kPortal: tab_portal(); break;\n                    case kSaves: tab_saves(); break;\n"),
      ('"Wind Waker HD  -  Settings"', '"SWAP Force"'),
      ('"The Legend of Zelda: The Wind Waker HD - native port (%s host, %s renderer)"', '"Skylanders SWAP Force - native port (%s host, %s renderer)"'),
      ('        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",\n', '        "/system/fonts/Roboto-Regular.ttf",\n        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",\n'),
      ('#include "../aspect.h"\n', '#include "../aspect.h"\n#include "../hle/portal.h"\n'),
''')
    open(P, "w", encoding="utf-8", newline="\n").write(t)
print("ok")
