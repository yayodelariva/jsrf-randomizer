#!/usr/bin/env python3
"""Disassembly of default.xbe with known names (tools/symbols.py).

Usage:
  disasm.py fn <va> [max]        one function from <va> to its ret (or max instructions, 400)
  disasm.py at <va> [count]      <count> instructions from <va> (40)
  disasm.py callers <va>         every call / jmp to <va>, with the function it is in
  disasm.py refs <va>            every instruction that uses <va> as a constant or address
  disasm.py action <type>        the code of action node type <type> (58-215)
  disasm.py condition <type>     the code of condition node type <type> (0-43)
  disasm.py name <va>            the name of an address (and the function it is in)

The .text section is disassembled once with objdump into out/text.asm (about 25 MB).
Addresses are hex (with or without 0x). Calls and constants that match a known name are
annotated with "; <name>"; a call to an unnamed function shows "; fn_<va>".
"""
import bisect
import os
import re
import struct
import subprocess
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from symbols import ACTION_NAMES, CONDITION_NAMES, SYMBOLS  # noqa: E402
from xbe import Xbe  # noqa: E402

XBE_PATH = os.path.join(ROOT, "extracted", "default.xbe")
ASM = os.path.join(ROOT, "out", "text.asm")
TEXT_VA = 0x11000
LINE = re.compile(r"^\s*([0-9a-f]+):\t([0-9a-f ]+?)\s*\t(.*)$")
HEX = re.compile(r"0x([0-9a-f]+)")


def build_asm():
    x = Xbe(XBE_PATH)
    name, va, vsize, raw, rsize = next(s for s in x.sections if s[0] == ".text")
    binp = os.path.join(ROOT, "out", "text.bin")
    open(binp, "wb").write(x.data[raw:raw + rsize])
    with open(ASM, "w") as f:
        subprocess.run(["objdump", "-D", "-b", "binary", "-mi386", "-M", "intel",
                        f"--adjust-vma={va:#x}", binp], stdout=f, check=True)


class Text:
    def __init__(self):
        if not (os.path.exists(ASM) and os.path.exists(os.path.join(ROOT, "out", "text.bin"))):
            build_asm()
        self.addrs, self.ins = [], []
        for line in open(ASM):
            m = LINE.match(line)
            if m:
                self.addrs.append(int(m.group(1), 16))
                self.ins.append(m.group(3).strip())
        self.x = Xbe(XBE_PATH)
        self._starts = None

    def index(self, va):
        i = bisect.bisect_left(self.addrs, va)
        if i >= len(self.addrs) or self.addrs[i] != va:
            # the linear dump lost alignment here (data inside .text): disassemble
            # this range on its own, starting exactly at va
            self.resync(va)
            i = bisect.bisect_left(self.addrs, va)
        return i

    def resync(self, va, size=0x4000):
        binp = os.path.join(ROOT, "out", "text.bin")
        r = subprocess.run(["objdump", "-D", "-b", "binary", "-mi386", "-M", "intel",
                            f"--adjust-vma={TEXT_VA:#x}", f"--start-address={va:#x}",
                            f"--stop-address={va + size:#x}", binp], capture_output=True, text=True, check=True)
        new = [(int(m.group(1), 16), m.group(3).strip()) for m in map(LINE.match, r.stdout.splitlines()) if m]
        lo, hi = bisect.bisect_left(self.addrs, va), bisect.bisect_left(self.addrs, va + size)
        self.addrs[lo:hi] = [a for a, _ in new]
        self.ins[lo:hi] = [i for _, i in new]

    def u32(self, va):
        return struct.unpack_from("<I", self.x.data, self.x.va2off(va))[0]

    def function_starts(self):
        """Sorted call targets inside .text (a cheap function list; case labels and other
        named sites inside functions are not starts)."""
        if self._starts is None:
            s = set()
            for ins in self.ins:
                if ins.startswith("call") and (m := HEX.search(ins)):
                    s.add(int(m.group(1), 16))
            self._starts = sorted(v for v in s if TEXT_VA <= v < TEXT_VA + 0x17BB30)
        return self._starts

    def containing(self, va):
        st = self.function_starts()
        i = bisect.bisect_right(st, va) - 1
        return st[i] if i >= 0 else None

    def label(self, va):
        if va in SYMBOLS:
            return SYMBOLS[va]
        return None

    def annotate(self, ins):
        notes = []
        for m in HEX.finditer(ins):
            v = int(m.group(1), 16)
            if v < 0x1000:
                continue
            n = self.label(v)
            if n:
                notes.append(n)
            elif ins.startswith("call") and TEXT_VA <= v < 0x18CB40:
                notes.append(f"fn_{v:x}")
        return ins + (f"    ; {', '.join(notes)}" if notes else "")

    def lines(self, i, count, stop_at_ret=False):
        out = []
        for k in range(i, min(i + count, len(self.ins))):
            va, ins = self.addrs[k], self.ins[k]
            if k != i and va in SYMBOLS:
                out.append(f"\n{SYMBOLS[va]}:")
            out.append(f"{va:8x}:  {self.annotate(ins)}")
            if stop_at_ret and ins.startswith("ret") and (
                    k + 1 >= len(self.ins) or self.ins[k + 1].startswith(("int3", "nop", "(bad)"))
                    or self.addrs[k + 1] in SYMBOLS):
                break
        return out

    def xrefs(self, va, calls_only=False):
        pat = f"0x{va:x}"
        out = []
        for a, ins in zip(self.addrs, self.ins):
            if calls_only and not ins.startswith(("call", "j")):
                continue
            if re.search(pat + r"\b", ins):
                out.append((a, ins))
        return out

    def action_case(self, t):
        if not 58 <= t <= 215:
            raise ValueError("action types are 58-215")
        case = self.x.data[self.x.va2off(0x5b334) + t - 58]
        return self.u32(0x5b18c + 4 * case), case

    def condition_case(self, t):
        if not 0 <= t <= 43:
            raise ValueError("condition types are 0-43")
        return self.u32(0x57cc8 + 4 * t)


def num(s):
    return int(s, 16)


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__)
    cmd, arg = argv[1], argv[2]
    t = Text()
    if cmd == "fn":
        va = num(arg)
        print(f"{t.label(va) or f'fn_{va:x}'}:")
        print("\n".join(t.lines(t.index(va), int(argv[3]) if len(argv) > 3 else 400, stop_at_ret=True)))
    elif cmd == "at":
        print("\n".join(t.lines(t.index(num(arg)), int(argv[3]) if len(argv) > 3 else 40)))
    elif cmd in ("callers", "refs"):
        va = num(arg)
        for a, ins in t.xrefs(va, calls_only=cmd == "callers"):
            f = t.containing(a)
            fn = (t.label(f) or f"fn_{f:x}") if f else "?"
            print(f"{a:8x}  in {fn:32s} {ins}")
    elif cmd in ("action", "condition"):
        ty = int(arg)
        if cmd == "action":
            va, case = t.action_case(ty)
            shared = [k for k in range(58, 216) if t.action_case(k)[1] == case]
            print(f"action {ty} ({ACTION_NAMES.get(ty, '?')}): case {case} at {va:#x}"
                  + (f", shared with types {shared}" if len(shared) > 1 else ""))
        else:
            va = t.condition_case(ty)
            shared = [k for k in range(44) if t.condition_case(k) == va]
            print(f"condition {ty} ({CONDITION_NAMES.get(ty, '?')}): at {va:#x}"
                  + (f", shared with types {shared}" if len(shared) > 1 else ""))
        print("\n".join(t.lines(t.index(va), int(argv[3]) if len(argv) > 3 else 60)))
    elif cmd == "name":
        va = num(arg)
        f = t.containing(va)
        print(f"{va:#x}: {t.label(va) or '-'}; in function {f:#x} {t.label(f) or ''}" if f else "-")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
