"""One-off: move the call stack patch into the one threads.cpp block, and refuse a second block per file."""
import re
P = "C:/SwapPort/tools/patch_runtime.py"
t = open(P, encoding="utf-8").read()
mark = "\n\n# debugging: the thread dump also shows the guest call stack"
i = t.index(mark)
block, t = t[i:], t[:i].rstrip("\n") + "\n"
item = block[block.index("      (\""):].rstrip()
assert item.endswith('"))'), item[-20:]
item = item[:-1] + ",\n"          # the closing bracket of patch( goes, the tuple stays
a = 'patch(R + "threads.cpp",\n'
assert t.count(a) == 1, t.count(a)
t = t.replace(a, a + item)
m = re.search(r"^def patch\((\w+)[^\n]*\n(?:    \"\"\".*?\"\"\"\n)?", t, re.M | re.S)
assert m
if "_patched" not in t:
    t = t[:m.end()] + f'    assert {m[1]} not in _patched, f"second patch() for {{{m[1]}}} would drop the first"\n    _patched.add({m[1]})\n' + t[m.end():]
    t = t[:m.start()] + "_patched = set()  # every patch() starts from the pristine file\n\n\n" + t[m.start():]
compile(t, P, "exec")
open(P, "w", encoding="utf-8", newline="\n").write(t)
print(t[t.index("_patched = set()"):][:1100])
