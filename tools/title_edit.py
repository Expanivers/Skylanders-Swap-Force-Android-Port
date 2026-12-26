"""One-off: the game's name in error boxes and crash reports."""
P = "C:/SwapPort/tools/patch_runtime.py"
t = open(P, encoding="utf-8").read()
if "gfx/renderer.cpp" not in t:
    a = '# the emulator build (x86_64) has no libadrenotools\n'
    assert t.count(a) == 1
    t = t.replace(a, '''patch(R + "gfx/renderer.cpp",
      ('nullptr, "Wind Waker HD", offer', 'nullptr, "SWAP Force", offer'),
      ('SDL_MESSAGEBOX_ERROR, "Wind Waker HD", text', 'SDL_MESSAGEBOX_ERROR, "SWAP Force", text'))
patch(R + "report_header.cpp", ('"Wind Waker HD " + in.version', '"SWAP Force port " + in.version'))
''' + a)
    open(P, "w", encoding="utf-8", newline="\n").write(t)
print("ok")
