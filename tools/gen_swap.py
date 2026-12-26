#!/usr/bin/env python3
"""Recompile Skylanders SWAP Force (EU v16, nova-cafe-fin.rpx) with the wwhd recompiler.

usage: gen_swap.py RPX OUTDIR

The game-specific parts of the wwhd recompiler (known builds, Wind Waker hooks) are replaced:
addresses are used unmodified and only hooks listed in swap_hooks.txt next to this file apply.
"""
import collections
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WWHD = os.path.join(HERE, "..", "wwhd", "tools")
sys.path[:0] = [os.path.join(WWHD, "recomp"), WWHD]
import builds
import recomp


# (function, generated text, replacement): changes to the game's code
CODE_PATCHES = [
    # size of the engine's "String" memory pool: after some ten levels in one session its 5 MB were full;
    # the game then waits for ever for its loading thread. More than 100 MB of the system pool are unused.
    ("0256FDB8", "0u + 0x00500000u; /* 0256FDF0", "0u + 0x00C00000u; /* 0256FDF0"),
    # movies: the game has waited for its own draw thread here and now decodes into the picture buffers again,
    # but our render queue may not have uploaded the old picture yet (torn pictures with wrong colours)
    ("02A83DF4", "c->r[10] = ld32(c->r[30] + 0x0000002Cu); /* 02A83EEC", "{ extern void swap_movie_sync(void); swap_movie_sync(); } c->r[10] = ld32(c->r[30] + 0x0000002Cu); /* 02A83EEC"),
    # CSkillUpgrade::hasCollectedSoulGem: the shop shows the Soul Gem ability as locked while this save has not found the
    # gem, even if the figure owns the ability already (figure_edit.cpp)
    ("0237B24C", "c->r[0] = c->lr; /* 0237B24C", "{ extern int swap_soul_gem_owned(Cpu*); if (swap_soul_gem_owned(c)) { c->r[3] = 1; return; } } c->r[0] = c->lr; /* 0237B24C"),
]


def patch_code(out):
    import glob
    left = list(CODE_PATCHES)
    for q in sorted(glob.glob(os.path.join(out, "code_*.c"))):
        s = open(q).read()
        for p in [p for p in left if "void f_%s(" % p[0] in s and p[1] in s]:
            assert s.count(p[1]) == 1, p
            open(q, "w").write(s.replace(p[1], p[2]))
            s = open(q).read()
            left.remove(p)
            print("patched f_%s in %s" % (p[0], os.path.basename(q)))
    assert not left, left


def spin_loops(out):
    """Loops that only read, without calls and counters, may wait for another thread: they must be able to give their
    core away (PPC_SPIN in ppc.h), or the game stands still. Safe to run again."""
    import glob
    import re
    n = 0
    for q in sorted(glob.glob(os.path.join(out, "code_*.c"))):
        lines, labels, changed = open(q).read().split("\n"), {}, False
        for i, l in enumerate(lines):
            m = re.match(r"(L_[0-9A-F]{8}): ;", l)
            if m:
                labels[m[1]] = i
                continue
            if l.startswith("void f_"):
                labels = {}
            m = re.search(r"PPC_LOOP\(\); goto (L_[0-9A-F]{8});", l)
            j = labels.get(m[1]) if m else None
            if j is None or i - j >= 30:
                continue
            body = "\n".join(lines[j:i + 1])
            if "ctr--" in body or re.search(r"\bst(32|16|8|64|f32|f64)\(|psq_store|c->lr =|ppc_dispatch", body) or not re.search(r"\bld|lwarx", body):
                continue
            lines[i] = l.replace("PPC_LOOP(); goto", "PPC_SPIN(c); goto")
            changed = True
            n += 1
        if changed:
            open(q, "w").write("\n".join(lines))
    print("waiting loops: %d" % n)


def dedupe(path):
    """Each library has nameless import slots that share one symbol: define it once."""
    seen, keep = set(), []
    for line in open(path):
        name = line.split(" void ")[1].split("(")[0] if " void imp_" in line else None
        if name and name in seen:
            continue
        seen.add(name)
        keep.append(line)
    open(path, "w").writelines(keep)


def main(rpx, out):
    t = time.time()
    build = builds.Build({"name": builds.CANONICAL, "title_id": "0005000010140400",
                          "rpx_sha256": builds.file_sha256(rpx)})
    hooks = os.path.join(HERE, "swap_hooks.txt")
    builds.hook_files = lambda directory=None: [hooks] if os.path.exists(hooks) else []
    r = recomp.Recompiler(rpx, build)
    p = r.p
    print("analysis %.0fs: sha256 %s" % (time.time() - t, build.sha256))
    print("entry %08X  text %08X-%08X  entries %d  jump tables %d  undefined calls %d" % (
        p.entry, p.text_lo, p.text_hi, len(r.entries), len(p.jump_tables), len(p.undef_calls)))
    # indirect jumps that are not a recognised switch: tail calls, or tables we failed to find
    unknown = [p.text_lo + 4 * i for i, w in enumerate(p.words)
               if w == 0x4E800420 and p.text_lo + 4 * i not in p.jump_tables]
    print("bctr without table: %d, e.g. %s" % (len(unknown), " ".join("%08X" % a for a in unknown[:8])))
    r.run(out, 30000)
    patch_code(out)
    spin_loops(out)
    # The runtime still contains Wind Waker's hooks (never called here). Their references to that
    # game's functions are satisfied by stubs that halt, so everything links.
    import glob
    import re
    src = os.path.join(HERE, "..", "swap", "runtime", "src")
    refs = set()
    for ext in ("c", "cpp", "h"):
        for q in glob.glob(os.path.join(src, "**", "*." + ext), recursive=True):
            refs.update(re.findall(r"\bf_[0-9A-F]{8}(?:_orig)?\b", open(q, encoding="utf-8", errors="replace").read()))
    extra = os.path.join(HERE, "absent_extra.txt")  # names built by macros, found by link_absent.ps1
    if os.path.exists(extra):
        refs.update(open(extra).read().split())
    have = set("f_%08X" % e for e in r.entries)
    with open(os.path.join(out, "code_zz_absent.c"), "w") as f:
        f.write('#include "funcs.h"\n\n')
        for n in sorted(refs - have):
            f.write("void %s(Cpu* __restrict c) { ppc_unimplemented(c, 0x%su, 0); }\n" % (n, n[2:10]))
    print("stubs for absent Zelda functions: %d" % len(refs - have))
    dedupe(os.path.join(out, "imports.c"))
    used = collections.defaultdict(list)
    for slot in r.used_imports:
        lib, name, kind = r.imports[slot]
        used[lib].append(name)
    with open(os.path.join(out, "used_imports.txt"), "w") as f:
        for lib in sorted(used):
            f.write("[%s]\n%s\n" % (lib, "\n".join(sorted(used[lib]))))
    for lib in sorted(used):
        print("  %-16s %d used" % (lib, len(used[lib])))
    print("total %.0fs" % (time.time() - t))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
