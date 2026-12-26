"""One-off: hook swap_levels.cpp into main.cpp through the patch script."""
P = "C:/SwapPort/tools/patch_runtime.py"
t = open(P, encoding="utf-8").read()
a = '''      ("[boot] Wind Waker HD %s",'''
assert t.count(a) == 1
if "swap_levels_init" not in t:
    t = t.replace(a, '''      ("    dispatch::init();\\n", "    dispatch::init();\\n    swap_levels_init();\\n"),
      ("void mem_setup_heaps(uint32_t data_end);\\n", "void mem_setup_heaps(uint32_t data_end);\\nvoid swap_levels_init();  // hle/swap_levels.cpp\\n"),
''' + a)
    open(P, "w", encoding="utf-8", newline="\n").write(t)
print("ok")
