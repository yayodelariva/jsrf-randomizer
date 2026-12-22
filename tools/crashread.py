#!/usr/bin/env python3
"""Read the randomizer's diagnostic logs (CRASH.TXT, FREEZE.TXT, STALL.TXT, STATE.TXT; rando.c, executable.md "Crash log") and name
every code address in them.

Usage:
  crashread.py <log.txt> ...            one or more logs (as the tester sent them)
  crashread.py <xbox_hdd.qcow2>         every log on an xemu disk (E:\\TDATA\\5345000a\\), via fatx_read.FatxImage

Each address in the eip / code / stack lines gets:
  * the function it is in: the game's (tools/symbols.py names, else fn_<start>; the starts are every call target in
    .text, cached in out/fn_starts.txt) or ours (0x2a1000-0x310000: layouts/symmaps/<build>.txt, the map whose label is
    the log's second line; rando_ingame.py build writes one per build);
  * for the game's code, whether it is a return address (the bytes before it are a call); for ours, whether the map
    puts it in a function: stack values that are neither are listed apart as "not return addresses" (data that happens
    to look like code, our variables).
"""
import bisect
import glob
import os
import re
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)

LOGS = ("CRASH.TXT", "FREEZE.TXT", "STALL.TXT", "STATE.TXT", "TRIGGER.TXT", "JSRFFAIL.TXT")
GAME = (0x11000, 0x1c3000)
OURS = (0x2a1000, 0x310000)
STARTS = os.path.join(ROOT, "out", "fn_starts.txt")


class Names:
    def __init__(self, label):
        from xbe import Xbe
        from symbols import SYMBOLS
        self.sym = SYMBOLS
        self.x = Xbe(os.path.join(ROOT, "extracted", "default.xbe"))
        if not os.path.exists(STARTS):
            print("(first run: listing the game's functions, about a minute)", file=sys.stderr)
            from disasm import Text
            open(STARTS, "w").write("".join(f"{v:x}\n" for v in Text().function_starts()))
        self.starts = [int(l, 16) for l in open(STARTS)]
        self.map_path, self.ours, self.ours_end = None, [], OURS[1]
        for p in sorted(glob.glob(os.path.join(ROOT, "layouts", "symmaps", "*.txt"))):
            with open(p) as f:
                if f.readline().strip() == "label " + label and self.map_path is None:   # (the first: a QS twin shares the label)
                    self.map_path = p
                    # (a two-line label, "v0.7 / (WIP)": its 2nd line isn't a symbol)
                    self.ours = sorted((int(a, 16), t, n) for a, t, n in (l.split() for l in f if len(l.split()) == 3))
        self.ours_end = next((a for a, t, n in self.ours if t == "-" and n == "end"), OURS[1])
        self.our_addrs = [a for a, _, _ in self.ours]

    def our_code(self, va):
        """ours, in a function (nm type t / T); without a map: anything in the range"""
        if not self.ours:
            return OURS[0] <= va < OURS[1]
        i = bisect.bisect_right(self.our_addrs, va) - 1
        if i < 0:   # (before our first function: the hook stubs, RANDO_HOOKS' 0x30-byte pieces from 0x2a1000)
            return OURS[0] <= va
        return self.ours[i][1] in "tT" and OURS[0] <= va < self.ours_end

    def game_bytes(self, va, n):
        o = self.x.va2off(va)
        return None if o is None else self.x.data[o:o + n]

    def is_return(self, va):
        """the instruction before va is a call: e8 rel32, ff /2 (register, [reg], [reg+d8], [reg+d32], [abs32])"""
        b = self.game_bytes(va - 7, 7)
        if not b:
            return False
        if b[2] == 0xE8:
            return True
        if b[5] == 0xFF and 0xD0 <= b[6] <= 0xD7:                      # call reg
            return True
        if b[5] == 0xFF and (b[6] & 0xF8) == 0x10 and b[6] not in (0x14, 0x15):   # call [reg]
            return True
        if b[4] == 0xFF and (b[5] & 0xF8) == 0x50 and b[5] != 0x54:     # call [reg+d8]
            return True
        if b[3] == 0xFF and b[4] == 0x54:                                # call [base+index*s+d8]
            return True
        if b[1] == 0xFF and ((b[2] & 0xF8) == 0x90 and b[2] != 0x94 or b[2] == 0x15):   # call [reg+d32] / [abs32]
            return True
        return False

    def name(self, va):
        if GAME[0] <= va < GAME[1]:
            if va in self.sym:
                return self.sym[va]
            i = bisect.bisect_right(self.starts, va) - 1
            if i < 0:
                return "?"
            f = self.starts[i]
            return f"{self.sym.get(f, f'fn_{f:x}')}+0x{va - f:x}"
        if OURS[0] <= va < OURS[1]:
            if self.ours and va >= self.ours_end:
                return "past our section (heap / other)"
            i = bisect.bisect_right(self.our_addrs, va) - 1
            if i < 0:
                return "ours (no map for this build)" if not self.ours else f"hook stub +0x{va - OURS[0]:x} (ours)"
            a, t, n = self.ours[i]
            return f"{n}+0x{va - a:x} (ours{'' if t in 'tT' else ', data'})"
        return "?"


def code(v):
    return GAME[0] <= v < GAME[1] or OURS[0] <= v < OURS[1]


def read_one(name, text, out):
    lines = text.replace("\r", "").split("\n")
    label = lines[1].strip() if len(lines) > 1 else ""
    if not lines[0].startswith("JSRF RANDO"):
        out.append(f"== {name}\n{text.strip()}\n")
        return
    nm = Names(label)
    out.append(f"== {name}: {lines[0][11:]}  build '{label}'  map: "
               + (os.path.relpath(nm.map_path, ROOT) if nm.map_path else "NONE (our addresses unnamed)"))
    section = None
    rets, junk = [], []
    for ln in lines[2:]:
        head = ln.split(" ")[0]
        if head in ("stack", "flags", "screen"):
            section = head
            out.append(ln)
            continue
        if section == "stack" and not re.fullmatch(r"[0-9a-f]{8}( [0-9a-f]{8})*", ln.strip()):
            section = None   # (a line after the list: STALL.TXT's "resumed after ...", DL3)
        if section == "stack":
            for w in ln.split():
                v = int(w, 16)
                if nm.our_code(v) or nm.is_return(v):
                    rets.append(v)
                else:
                    junk.append(v)
            continue
        out.append(ln)
        if head in ("eip", "code") or ln.startswith(("edi=", "ecx=")):
            for w in re.findall(r"\b[0-9a-f]{8}\b", ln):
                v = int(w, 16)
                if code(v):
                    out.append(f"    {v:08x}  {nm.name(v)}")
    if rets or junk:
        out.append("  call chain (return addresses, deepest first):")
        out.extend(f"    {v:08x}  {nm.name(v)}" for v in rets)
        if junk:
            out.append("  not return addresses (data that looks like code): " + " ".join(f"{v:08x}" for v in junk))
    out.append("")


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    out = []
    for p in argv[1:]:
        with open(p, "rb") as f:
            magic = f.read(4)
        if magic == b"QFI\xfb" or p.lower().endswith((".qcow2", ".img")):
            from fatx_read import FatxImage
            img = FatxImage(p)
            for n in LOGS:
                d = img.read("TDATA\\5345000a\\" + n)
                if d is not None:
                    read_one(n, d.decode("latin-1"), out)
        else:
            read_one(os.path.basename(p), open(p, encoding="latin-1").read(), out)
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv)
