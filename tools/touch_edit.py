"""One-off: on phones a finger beside the on-screen controls touches the GamePad at that place."""
P = "C:/SwapPort/tools/patch_runtime.py"
t = open(P, encoding="utf-8").read()
a = "          ('#include \"overlay/overlay.h\"\\n', '#include \"overlay/overlay.h\"\\n#include \"overlay/touch_pad.h\"\\n'),\n"
assert t.count(a) == 1
if "touchScreen" not in t:
    t = t.replace(a, a + r'''          ("static SDL_FingerID touchFinger = 0, buttonFinger = 0;  // 0: none\n",
           "static SDL_FingerID touchFinger = 0, buttonFinger = 0;  // 0: none\nstatic bool touchScreen = false;  // the finger is not on the small GamePad picture: the whole screen is the GamePad's\n"),
          ("    if (touchFinger || !gfx::overlay_hit(f.x, f.y, &tx, &ty)) return false;\n",
           "    if (touchFinger) return false;\n    touchScreen = !gfx::overlay_hit(f.x, f.y, &tx, &ty);\n    if (touchScreen) { tx = f.x; ty = f.y; }\n"),
          ("    if (!gfx::overlay_hit(f.x, f.y, &tx, &ty, true)) tx = ty = 0;\n    input::set_touch(true, tx, ty);\n    return true;\n  case SDL_EVENT_FINGER_UP:",
           "    if (touchScreen) { tx = f.x; ty = f.y; }\n    else if (!gfx::overlay_hit(f.x, f.y, &tx, &ty, true)) tx = ty = 0;\n    input::set_touch(true, tx, ty);\n    return true;\n  case SDL_EVENT_FINGER_UP:"),
          ("    if (!gfx::overlay_hit(f.x, f.y, &tx, &ty, true)) tx = ty = 0;\n    input::set_touch(false, tx, ty);\n",
           "    if (touchScreen) { tx = f.x; ty = f.y; }\n    else if (!gfx::overlay_hit(f.x, f.y, &tx, &ty, true)) tx = ty = 0;\n    input::set_touch(false, tx, ty);\n"),
''')
    open(P, "w", encoding="utf-8", newline="\n").write(t)
print("ok")
