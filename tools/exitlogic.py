#!/usr/bin/env python3
"""Level exits seed checker (user 2026-11-27, docs/exits.md "Seed checker"): can every seed's door map be played
through? The C = Python check only proves the game and exitshuffle agree; this plays each chapter's map through.

The model, per chapter (every chapter starts in the Garage, mssnN96 -> N94 / N00, stage 0), mirrors rando.c door_exit
on the tables the game gets (exitshuffle.rando_map, links):
  * a door s of a reached level leads to q = link[s] when both are usable in the chapter, its story gates pass, and q
    has an arrival there (arr_m != 0xFFFF; else the record stays vanilla: counted as "no arrival");
  * a gate wanting a flag **on** locks its level (every link into it, user 2026-12-03 v0.7) and opens once a level
    whose chapter files switch that flag on (a node output with 0x80000) is reached **and** every level of the
    chapter not so locked is (the flag ends the story before it: Ch4's 0x151 = the Immortals fight, after Hikage,
    Pharaoh Park and Kibogaoka; the old rule, the setter level alone, passed ~1 % Fixed map seeds that trap you); a gate wanting it **off** is open (every off-gate's flag starts the chapter off: 0x9 after the
    Ch1 tutorial, 0x1e1 until 0880). Flags start each chapter off: the worst case for on-gates, so a pass holds however
    flags carry over between chapters;
  * reached levels and flags grow to a fixpoint.
Failures: a chapter level never reached (unreachable); a reached level from which the Garage can't be reached again
with every flag reached (trapped). Warnings: a reachable link whose partner has no arrival in the chapter. Not
modelled: where in a level you land (out of bounds, inside walls: in-game only), story order inside a level.

Usage:
  exitlogic.py [n_seeds=1000] [first_seed hex=0] [modes=0,1,2,3]    0 Vanilla 1 Per chapter 2 Fixed map 3 Same levels
  exitlogic.py seed <hex> [mode]                                     one seed, every chapter's reach and failures
"""
import os
import sys
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import exitshuffle as E  # noqa: E402
from events import nodes  # noqa: E402
from mission_header import stage_of  # noqa: E402

MODES = {0: "Vanilla", 1: "Per chapter", 2: "Fixed map", 3: "Same levels"}
START = 0   # (the Garage)
ON = 0x80000


class World:
    """The seed-independent tables: slots (usable, arrivals), gates, levels, who switches the gate flags on."""

    def __init__(self):
        self.sl = E.slots()
        rm = E.rando_map()
        self.rs = rm["slots"]
        self.gates = rm["gates"]
        self.levels = rm["levels"]
        want = {s & 0x7FFFF for _, _, _, sig in self.gates for s in sig if s & ON}
        self.setters = []   # per chapter index: {flag: {stage}}
        for ch in E.CHAPTERS:
            got = {}
            for m in E.files(ch):
                try:
                    d = E.read(m)
                    st = stage_of(d)
                    ns = nodes(d)
                except Exception:
                    continue
                for n in ns:
                    for x in n.get("B", []):
                        if x & ON and x & 0x7FFFF in want:
                            got.setdefault(x & 0x7FFFF, set()).add(st)
            self.setters.append(got)
        self.arrival_errors = []   # (every arrival a real start point: not camera-only, a new one in the build edits)
        from exits import start_points
        for s, x in enumerate(self.rs):
            for ci, (m, sp) in enumerate(x["arrive"]):
                if m == 0xFFFF:
                    continue
                f = f"{m:04d}"
                pts = start_points(E.read(f))
                new = len(rm["edits"].get(f, {}).get("new_sp", []))
                if sp < len(pts) and pts[sp][0] == 1:
                    self.arrival_errors.append(f"[{s}] Ch{E.CHAPTERS[ci]}: mssn{f} start point {sp} is camera-only")
                elif sp >= len(pts) + new:
                    self.arrival_errors.append(f"[{s}] Ch{E.CHAPTERS[ci]}: mssn{f} has no start point {sp}")

    def gate_ok(self, ci, a, b, flags):
        for gci, frm, to, sig in self.gates:
            if gci == ci and frm in (0xFF, a) and to in (0xFF, b):
                for s in sig:
                    if s & ON and (s & 0x7FFFF) not in flags:
                        return False
        return True

    def edges(self, ci, link, flags):
        """{(from stage, to stage)} the doors lead along, and [(slot, partner)] links with no arrival."""
        out, noarr = set(), []
        for s, x in enumerate(self.rs):
            q = link.get(s)
            if q is None or not (x["usable"] >> ci & 1 and self.rs[q]["usable"] >> ci & 1):
                continue
            a, b = x["stage"], self.rs[q]["stage"]
            if not self.gate_ok(ci, a, b, flags):
                continue
            if self.rs[q]["arrive"][ci][0] == 0xFFFF:
                noarr.append((s, q))
                continue
            out.add((a, b))
        return out, noarr

    def chapter(self, ci, link):
        """(reached stages, flags, failures [str], warnings [str])."""
        reach, flags = {START}, set()
        locked = E.level_gates(ci, self.gates)
        before = set(self.levels[ci]) - locked   # (an on-flag comes at the end of the story before its locked level)
        while True:
            for f, sts in self.setters[ci].items():
                if sts & reach and before <= reach:
                    flags.add(f)
            ed, noarr = self.edges(ci, link, flags)
            new = {b for a, b in ed if a in reach} - reach
            if not new:
                break
            reach |= new
        fails, warns = [], []
        for st in self.levels[ci]:
            if st not in reach:
                fails.append(f"unreachable {name(st)}")
        back = {START}
        while True:   # (who can get back to the Garage, every reached flag on)
            more = {a for a, b in ed if b in back} - back
            if not more:
                break
            back |= more
        for st in sorted(reach - back):
            fails.append(f"trapped in {name(st)}")
        for s, q in noarr:
            if self.rs[s]["stage"] in reach:
                warns.append(f"no arrival [{s}] {name(self.rs[s]['stage'])} -> [{q}] {name(self.rs[q]['stage'])}")
        return reach, flags, fails, warns


def name(st):
    from level_doc import STAGES
    v = STAGES.get(st, str(st))
    return v[0] if isinstance(v, tuple) else str(v)


def check_seed(w, seed, mode):
    """[(chapter, failures, warnings)] for one seed and mode."""
    out = []
    for ci, ch in enumerate(E.CHAPTERS):
        _, _, f, wn = w.chapter(ci, E.links(seed, mode, ci, w.sl))
        if f or wn:
            out.append((ch, f, wn))
    return out


def run(n=1000, first=0, modes=(1, 2, 3), quiet=False, w=None):
    """Seeds first .. first + n - 1 in each mode: the number of unplayable seeds (+ arrival errors)."""
    w = w or World()
    bad = len(w.arrival_errors)
    for x in w.arrival_errors:
        print("arrival:", x)
    for mode in modes:
        t0 = time.time()
        seeds_bad, kinds, examples = 0, {}, {}
        for seed in range(first, first + n):
            res = check_seed(w, seed, mode)
            for ch, f, wn in res:
                for x in f + ["warn: " + y for y in wn]:
                    k = f"Ch{ch} {x}"
                    kinds[k] = kinds.get(k, 0) + 1
                    examples.setdefault(k, seed)
            if any(f for _, f, _ in res):
                seeds_bad += 1
        bad += seeds_bad
        if not quiet or seeds_bad or kinds:
            print(f"Level exits {MODES[mode]}: {n - seeds_bad}/{n} seeds playable ({time.time() - t0:.0f} s)")
        for k, c in sorted(kinds.items(), key=lambda kv: -kv[1])[:20]:
            print(f"    {c:5d}  {k}  (e.g. seed {examples[k]:08X})")
    return bad


def main(argv):
    w = World()
    if len(argv) >= 3 and argv[1] == "seed":
        seed, modes = int(argv[2], 16), [int(argv[3])] if len(argv) > 3 else list(MODES)
        for mode in modes:
            print(f"seed {seed:08X} {MODES[mode]}:")
            for ci, ch in enumerate(E.CHAPTERS):
                reach, flags, f, wn = w.chapter(ci, E.links(seed, mode, ci, w.sl))
                print(f"  Ch{ch}: {len(reach)}/{len(w.levels[ci])} levels, flags {sorted(hex(x) for x in flags)}"
                      + "".join(f"\n    FAIL {x}" for x in f) + "".join(f"\n    warn {x}" for x in wn))
        return 0
    n = int(argv[1]) if len(argv) > 1 else 1000
    first = int(argv[2], 16) if len(argv) > 2 else 0
    modes = [int(x) for x in argv[3].split(",")] if len(argv) > 3 else list(MODES)
    bad = run(n, first, modes, w=w)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
