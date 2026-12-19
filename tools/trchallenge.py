#!/usr/bin/env python3
"""Test Run challenges (docs/testruns.md "Test Run as a story challenge"): a story event is replaced
by a Test Run; Jet rank goes on as if the event was won, a lower rank goes back to the level.

Usage:
  trchallenge.py build <spec.json>
    {"name": "TRC1", "events": [
       {"from": "0110", "exit": 2, "run": "3212",          # 0110's exit record 2 (-> 0111) -> Test Run 3212
        "fail": [110, {"spot": 1}], "jet": [111, 0],       # the run's records: 0 below Jet, 1 Jet (mission, start point;
                                                           #  {"spot": k} = a new one in front of talk spot k,
                                                           #  {"player": [x, y, z, angle]} = a new one at a QS reading)
        "win": {"mission": "0111", "end": 0, "in": ["+0x29"], "out": ["-0x29", "+0x41"]}},   # an end node fires at once
       {"from": "0120", "end": 8, ...},                    # a new exit record for 0120's end 8 (230 [3]) only
        # win "back": {"player": [x, y, z, a]} or {"spot": k}: the win end's own exit record, to a new start point there;
        # "as_exit": a clear end (229) becomes its plain exit; "quiet": the mission's load-time show is switched off
       # event "jet_signals": ["-0x9", "+0x11"]: switched on a Jet (the hook), so "jet" can skip the win mission;
       # "jet_scene": {"mission": "0514", "scene": 67, "flag": "+0x4f9"}: its cutscene at the next mission instead
       {"from": "0250", "exit": 2, "run": "3330", "fail": [250, -1], "jet": [252, 0],
        "win": {"mission": "0252", "condition": 0}}],      # a condition node becomes "true" (type 32, no inputs)
     "exits": [{"mission": "0111", "index": 0, "start": 0}],   # optional: exit records' start points
     "texts": [{"mission": "0110", "old": "Cover $c5Dogenzaka", "new": "TRC1b $c5Dogenzaka"}]}   # optional same-length text swaps

The code (a writable section on the QS XBE, with the cross_chapter patch so exits reach 30xx and back):
* the results' rank (fn_73500, 0x738a3, after every mode's rank compare: +0x74 Jet Tech, +0x78 the
  time modes, 5 = Jet, both cleared before) is stored in the section;
* fn_53fb0(k) (an exit record taken; 0x53fb0): in a Test Run (mission chapter 30-33), record 0 and
  rank >= 5 and the run has 2 records -> record 1.
Exit records are type 252: the cross_chapter patch is on that path (0x53a42), not on 251's (0x539b0).
"""
import json
import math
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import events  # noqa: E402
from exits import make_iso  # noqa: E402
from fights import add_loads  # noqa: E402
MISSIONS = os.path.join(ROOT, "extracted", "Media", "Mission")
EXITS, RECORD = 404, 68
STARTS, SPOTS, SPOT, SPOT_DIST = 60, 164, 368, 70
RANK_SITE, RANK_ORIG, RANK_ON, RANK_SKIP = 0x738a3, "395e5c750e", 0x738a8, 0x738b6
EXIT_SITE, EXIT_ORIG, EXIT_ON = 0x53fb0, "568b742408", 0x53fb5
SAVE_STATE, SIGNALS_APPLY = 0x1effb0, 0x39d80   # signals_apply(list, count): thiscall on save_state


def spot_start(d, k, dist=SPOT_DIST):
    """A start point (header +60) dist in front of talk spot k's first character (+164: its 72-byte
    entries, matrix at +8: row 2 = facing, row 3 = position), facing it; returns its index.
    Start angle = the QS reading's angle (the heading faced: TRC5's reading at Beat), 65536 = 360."""
    o, _ = struct.unpack_from("<2I", d, SPOTS)
    co, cc = struct.unpack_from("<2I", d, o + SPOT * k + 360)
    assert cc, k
    m = struct.unpack_from("<16f", d, co + 8)
    fx, fz, (x, y, z) = m[8], m[10], m[12:15]
    ang = round(math.degrees(math.atan2(-fx, -fz)) / 360 * 65536)   # facing -f, towards them (the QS angle: TRC5)
    rec = struct.pack("<2i3f3i3f", 0, 0, x + fx * dist, y + 5, z + fz * dist, 0, ang, 0, 0, 0, 0)
    return events.grow_block(d, STARTS, 44, [rec])


QUIET = (50, 87, 191, 192, 206)   # play scene, delay, radio message, banner, HUD show


def player_start(d, reading):
    """A new start point (header +60) at a QS reading [x, y, z, angle]: the angle as the QS shows it
    (testruns.py set_start's conversion); returns its index."""
    x, y, z, a = reading
    ang = round(a / 360 * 65536)
    ang -= 65536 if ang > 32767 else 0
    return events.grow_block(d, STARTS, 44, [struct.pack("<2i3f3i3f", 0, 0, x, y, z, 0, ang, 0, 0, 0, 0)])


def jet_scene(d, scene, flag):
    """Play event scene `scene` at load while story flag `flag` is on (then off), before the load
    list's first scene (372 type 227, as 0514's own 227 [68]); + its load request (9, scene)."""
    add_loads(d, [(9, scene)])
    at = next((x["index"] for x in events.nodes(d) if x["block"] == 372 and x["type"] == 227), 0)
    events.grow_block(d, 372, 84, [events.node([flag | events.ON], [flag], 227, [scene], d)], at=at)


def record(mission, start, signals=()):
    """An exit record; signals (ids | ON): switched when the hook takes it (+12 count, +16 list)."""
    assert len(signals) <= (RECORD - 16) // 4
    return (struct.pack("<3iI", 252, mission, start, len(signals)) + struct.pack(f"<{len(signals)}I", *signals)
            + bytes(RECORD - 16 - 4 * len(signals)))


def code(va):
    """The section: rank dword at va, then the two caves. Returns (payload, {site: cave va})."""
    from xbe_patch import rel
    rank = struct.pack("<I", va)
    a = va + 0x10
    s = bytearray(16)
    c = bytearray(bytes.fromhex("8b46740b4678"))       # mov eax,[esi+0x74]; or eax,[esi+0x78]
    c += b"\xa3" + rank                                  # mov [rank],eax
    c += bytes.fromhex("395e5c7505")                     # cmp [esi+0x5c],ebx; jne +5
    c += b"\xe9" + rel(a + len(c), RANK_ON)
    c += b"\xe9" + rel(a + len(c), RANK_SKIP)
    s += c
    b = va + len(s)
    j = bytearray(bytes.fromhex("568b742408"))           # push esi; mov esi,[esp+8] (k)
    tests = [bytes.fromhex("85f6"), b"\x75",              # test esi,esi; jne go
             bytes.fromhex("8b414c83e81e83f804"), b"\x73",  # chapter - 30 >= 4: jae go
             b"\x83\x3d" + rank + b"\x05", b"\x72",       # rank < 5: jb go
             bytes.fromhex("8b8140100000" "83b89801000002"), b"\x72"]   # records < 2: jb go
    jumps = []
    for k in range(0, len(tests), 2):
        j += tests[k] + tests[k + 1] + b"\0"
        jumps.append(len(j) - 1)
    j += b"\x46"                                         # inc esi (record 1)
    # record 1's signal list (+12 count, +16 ids: a skipped win's outputs, "jet_signals"):
    # signals_apply(list, count) on save_state
    j += bytes.fromhex("51" "8b8140100000" "8b8094010000" "83c044" "8b500c" "85d2" "740f"
                       "52" "83c010" "50" "b9") + struct.pack("<I", SAVE_STATE)
    j += b"\xe8" + rel(b + len(j), SIGNALS_APPLY)
    j += b"\x59"                                         # pop ecx
    for p in jumps:
        j[p] = len(j) - p - 1
    j += b"\xe9" + rel(b + len(j), EXIT_ON)              # go: on with the function
    s += j
    return bytes(s), {RANK_SITE: (a, RANK_ORIG), EXIT_SITE: (b, EXIT_ORIG)}


def build_xbe(out_dir):
    from xbe_patch import patch_file, add_section, va_to_off, rel, PAGE
    work = patch_file(os.path.join(ROOT, "JSRFQS", "default_quicksave7.xbe"), os.path.join(out_dir, "work.xbe"),
                      ["cross_chapter"])
    data = bytearray(open(work, "rb").read())
    base = struct.unpack_from("<I", data, 0x104)[0]
    n, sh = struct.unpack_from("<2I", data, 0x11C)
    secs = [struct.unpack_from("<3I", data, sh - base + 56 * i) for i in range(n)]
    va = (max(v + vs for _, v, vs in secs) + PAGE - 1) & ~(PAGE - 1)
    payload, hooks = code(va)
    assert add_section(data, ".trjet", payload) == va
    open(work, "wb").write(data)
    off = va_to_off(work)
    for site, (cave, orig) in hooks.items():
        o = off(site)
        assert data[o:o + 5] == bytes.fromhex(orig), hex(site)
        data[o:o + 5] = b"\xe9" + rel(site, cave)
    out = os.path.join(out_dir, "trjet.xbe")
    open(out, "wb").write(data)
    return out


def signal(text):
    """"+0x29" / "-0x29" -> the signal's word."""
    return int(text[1:], 16) | (events.ON if text[0] == "+" else 0)


class Missions(dict):
    """The edited missions, read as they're asked for."""

    def __missing__(self, m):
        self[m] = bytearray(open(os.path.join(MISSIONS, f"mssn{m}.bin"), "rb").read())
        return self[m]

    def start(self, m, where):
        """A start point of mission m: {"spot": k} = a new one in front of talk spot k, {"player": [x, y, z, angle]} = a new
        one at a QS reading, a number = that one."""
        if not isinstance(where, dict):
            return where
        return spot_start(self[m], where["spot"]) if "spot" in where else player_start(self[m], where["player"])


def end_node(d, k, kind=None):
    """End node k (block +396)."""
    nd = [x for x in events.nodes(d) if x["block"] == 396][k]
    assert kind is None or nd["type"] == kind, (k, nd["type"])
    return nd


def own_exit(d, nd):
    """End 230 `nd` gets a copy of the exit record it took (others share it); returns the copy's index."""
    o, _ = struct.unpack_from("<2I", d, EXITS)
    at = o + RECORD * nd["args"][0]
    k = events.grow_block(d, EXITS, RECORD, [bytes(d[at:at + RECORD])])
    struct.pack_into("<i", d, nd["offset"] + 20, k)
    return k


def exit_to_run(files, ev):
    """The story exit leads to the Test Run, and the run's records (0 below Jet, 1 Jet) back to the story. Returns
    (the fail record's (mission, start), the signals a Jet switches on)."""
    d = files[ev["from"]]
    if "end" in ev:   # an exit of its own for one talk (its end 230 node; others share the exit)
        ev["exit"] = own_exit(d, end_node(d, ev["end"], 230))
    o, cnt = struct.unpack_from("<2I", d, EXITS)
    assert ev["exit"] < cnt
    struct.pack_into("<3i", d, o + RECORD * ev["exit"], 252, int(ev["run"]), 0)
    r = files[ev["run"]]
    o, cnt = struct.unpack_from("<2I", r, EXITS)
    assert cnt == 1, ev["run"]
    fm, fs = ev["fail"]
    fs = files.start(f"{fm:04d}", fs)   # ({"spot": k}: next to the talk spot that started the run)
    r[o:o + RECORD] = record(fm, fs)
    js = [signal(t) for t in ev.get("jet_signals", [])]
    if "jet_scene" in ev:   # {"mission", "scene", "flag"}: the skipped win's cutscene, once, at that mission's load
        js.append(signal(ev["jet_scene"]["flag"]))
        jet_scene(files[ev["jet_scene"]["mission"]], ev["jet_scene"]["scene"], js[-1] & ~events.ON)
    events.grow_block(r, EXITS, RECORD, [record(*ev["jet"], js)])
    return [fm, fs], js


def win_end(files, w):
    """The win mission's end fires at once, on the signals w["in"]."""
    d = files[w["mission"]]
    nd = end_node(d, w["end"])
    events.write_list(d, nd, "A", [signal(t) for t in w["in"]])
    if "out" in w:   # (default: the end's own outputs)
        events.write_list(d, nd, "B", [signal(t) for t in w["out"]])
    if w.get("as_exit") and nd["type"] == 229:   # a clear (229: stand at a start, result HUD) -> its exit (230)
        struct.pack_into("<5i", d, nd["offset"] + 16, 230, nd["args"][3], 0, 0, 0)
    if w.get("quiet"):   # the round's own load-time show (messages, delays, scenes, HUD) never runs:
        # only the Jet reaches this mission now (each waits for a signal no node sets)
        off = events.free_signals(d, 1, start=0xf00)[0] | events.ON
        for x in events.nodes(d):
            if x["block"] in (372, 388) and x["type"] in QUIET:
                events.write_list(d, x, "A", x["A"] + [off])
    if "back" in w:   # {"player": [x, y, z, angle]}: this win's own way back (a copy of its exit record;
        # "back_end": the end that takes the exit when the fired one only leads to it, e.g. a 227 cutscene)
        if "back_end" in w:
            nd = end_node(d, w["back_end"], 230)
        o, _ = struct.unpack_from("<2I", d, EXITS)
        rec = bytearray(d[o + RECORD * nd["args"][0]:o + RECORD * (nd["args"][0] + 1)])
        bm = struct.unpack_from("<i", rec, 4)[0]
        struct.pack_into("<i", rec, 8, files.start(f"{bm:04d}", w["back"]))
        struct.pack_into("<i", d, nd["offset"] + 20, events.grow_block(d, EXITS, RECORD, [bytes(rec)]))


def win_condition(files, w):
    """The win mission's condition node becomes "true" (type 32, no inputs)."""
    d = files[w["mission"]]
    nd = [x for x in events.nodes(d) if x["block"] == 380][w["condition"]]
    struct.pack_into("<i", d, nd["offset"] + 16, 32)
    events.write_list(d, nd, "A", [])


def hide_shows(d, gates):
    """The load-time HUD shows (206) that the skipped script hides later (207 with the same args, 0111 / 0121: [0, 1] = the
    black bars) only when no at-once win is due (the mission's own script still has them)."""
    ns = events.nodes(d)
    hides = {tuple(x["args"]) for x in ns if x["type"] == 207}
    for x in ns:
        if x["block"] == 372 and x["type"] == 206 and tuple(x["args"]) in hides:
            events.write_list(d, x, "A", x["A"] + sorted(gates))


def build(spec_path):
    spec = json.load(open(spec_path))
    name = spec["name"]
    out_dir = os.path.join(ROOT, "out", "layouts", name)
    os.makedirs(out_dir, exist_ok=True)
    files = Missions()
    gates = {}   # win mission -> the signals its at-once wins need (their load-time HUD shows wait for them off)
    for ev in spec["events"]:
        fail, js = exit_to_run(files, ev)
        w = ev.get("win")   # (none: the Jet skips the win mission, "jet_signals" do its work)
        what = f"{ev['from']} exit {ev['exit']} -> Test Run {ev['run']}: below Jet -> {fail}, Jet -> {ev['jet']} "
        if w is None:
            print(what + f"+ signals {[hex(x) for x in js]}")
            continue
        if "end" in w:
            win_end(files, w)
            gates.setdefault(w["mission"], set()).update(signal(t) & ~events.ON for t in w["in"] if t[0] == "+")
        else:
            win_condition(files, w)
        print(what + f"({w['mission']} wins at once)")
    for m, g in gates.items():
        hide_shows(files[m], g)
    for x in spec.get("exits", []):   # an exit record's start point (a win mission's way back: -1 keeps the position)
        d = files[x["mission"]]
        o, cnt = struct.unpack_from("<2I", d, EXITS)
        assert x["index"] < cnt, x
        struct.pack_into("<i", d, o + RECORD * x["index"] + 8, x["start"])
    for t in spec.get("texts", []):   # same-length text swaps (a marker: which file the game loaded)
        d, a, b = files[t["mission"]], t["old"].encode(), t["new"].encode()
        assert len(a) == len(b) and d.count(a), t
        d[:] = d.replace(a, b)   # (every copy: some texts are stored twice)
    xbe = build_xbe(out_dir)
    make_iso(name, {"xbe": xbe, "label": spec.get("label", name)}, {m: bytes(d) for m, d in files.items()}, out_dir)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "build":
        build(sys.argv[2])
    else:
        sys.exit(__doc__)
