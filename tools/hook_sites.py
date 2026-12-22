#!/usr/bin/env python3
"""Which game bytes each mod changes, and where two mods collide.

Every mod patches the game's XBE: hook jumps, changed bytes,
repointed calls, plus its own new code section. Two mods can only be combined in one XBE if they never change the same
bytes of the game's own sections. This diffs each mod's built XBE against the XBE it was built from (vanilla
extracted/default.xbe or the quicksave XBE) over the base's sections, by virtual address, so no hand-kept list of
sites can go stale.

Usage:
  hook_sites.py                          the standard builds below (whichever are built in out/layouts)
  hook_sites.py NAME=BASE.xbe:MOD.xbe ...  any builds
  -v                                     also list every changed range

Exit code 1 when two mods overlap.
"""
import os
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
from xbe import Xbe  # noqa: E402

ROOT = os.path.dirname(TOOLS)
VANILLA = os.path.join(ROOT, "extracted", "default.xbe")
QS = os.path.join(ROOT, "JSRFQS", "default_quicksave7.xbe")
# (name, base XBE, the build's XBE): a vanilla-XBE build of each mod
STANDARD = (
    ("rando", VANILLA, "out/layouts/RANDO_V092_beta_release/default.xbe"),
)
MERGE = 8   # (changed bytes this close together count as one site)


def changed(base_path, mod_path):
    """[(va_start, va_end)] of the base's section bytes the mod changed (its new sections and the header left out)."""
    b, m = Xbe(base_path), Xbe(mod_path)
    out = []
    for name, va, vsize, raw, rsize in b.sections:
        o = m.va2off(va)
        if o is None:
            continue
        old = b.data[raw:raw + rsize]
        new = m.data[o:o + rsize]
        i, n = 0, min(len(old), len(new))
        while i < n:
            if old[i] != new[i]:
                j = i
                while j < n and (old[j] != new[j] or any(old[k] != new[k] for k in range(j, min(j + MERGE, n)))):
                    j += 1
                out.append((va + i, va + j))
                i = j
            else:
                i += 1
    return out


def section_name(x, va):
    for name, sva, vsize, raw, rsize in x.sections:
        if sva <= va < sva + vsize:
            return name
    return "?"


def main(argv):
    verbose = "-v" in argv
    args = [a for a in argv[1:] if a != "-v"]
    mods = []
    if args:
        for a in args:
            name, rest = a.split("=", 1)
            base, mod = rest.split(":", 1)
            mods.append((name, base, mod))
    else:
        mods = [(n, b, os.path.join(ROOT, p)) for n, b, p in STANDARD if os.path.exists(os.path.join(ROOT, p))]
        missing = [n for n, b, p in STANDARD if not os.path.exists(os.path.join(ROOT, p))]
        if missing:
            print("not built (left out):", ", ".join(missing))
    sites = {}
    for name, base, mod in mods:
        sites[name] = changed(base, mod)
        x = Xbe(base)
        total = sum(e - s for s, e in sites[name])
        print(f"{name}: {len(sites[name])} sites, {total} bytes ({os.path.relpath(mod, ROOT)})")
        if verbose:
            for s, e in sites[name]:
                print(f"    {s:#08x}-{e:#08x} ({e - s:4d})  {section_name(x, s)}")
    bad = 0
    names = list(sites)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            hits = [(max(s1, s2), min(e1, e2)) for s1, e1 in sites[a] for s2, e2 in sites[b] if s1 < e2 and s2 < e1]
            if hits:
                bad += 1
                print(f"OVERLAP {a} / {b}: " + ", ".join(f"{s:#x}-{e:#x}" for s, e in hits))
    if len(names) > 1 and not bad:
        print("no overlaps")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
