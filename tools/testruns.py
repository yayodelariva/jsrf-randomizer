"""Test Runs (Roboy's menu in the Garage): what each one is and how to edit it.

Mission number 3MSS: M = mode, SS = stage (docs/testruns.md):
  30SS Jet Graffiti  spray every tag of the mission's own tag set (.dat); condition
                     type 8 = all graffiti spots fully sprayed
  31SS Jet Tech      score as much as possible before the timer runs out: type-83 node
                     sets the timer to args[0] seconds (300), type 84 counts it down,
                     condition type 21 = timer at 0
  32SS Jet Dash      one lap through the checkpoints (header +204 lists of 64-byte
                     vertical quads); condition type 19 = lap counter >= args[1] (1)
  33SS Jet Flag      collect the flags in order (header +260: flag list of 16-byte
                     points x, y, z, 0); condition type 41 = every flag collected
All four end with a type-247 node in block +396 (mission end: results screen); the
other modes count the timer up (type 86) from 0.

Usage:
  testruns.py                         list every Test Run
  testruns.py <mission>               details of one (e.g. 3310)
  testruns.py build <spec.json>       build a test ISO from a Test Run spec (below)

Spec (JSON):
  {"name": "TR1_...", "quicksave": false,
   "runs": [{"mission": "3112", "seconds": 60},
            {"mission": "3310", "flags": [{"player": [x, y, z]}, ...]},
            {"mission": "3012", "tags": "layouts/<layout>.json"}]}
  "seconds": Jet Tech time limit. "ranks": the run's 5 rank thresholds (Motor, Engine, Turbo, Nitro, Jet)
  (seconds; Jet Tech: points), patched into the XBE. "flags": Jet Flag flags in collection order (any
  count; "player" = a QS reading, the flag floats FLAG_HEIGHT above it, or "pos").
"""
import glob
import json
import math
import os
import shutil
import struct
import subprocess
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from mission_header import MISSION_DIR  # noqa: E402
from events import append, nodes  # noqa: E402
from level_doc import STAGES, stage_file  # noqa: E402
from items import CAN_LIFT, add_cans  # noqa: E402
from mission_dat import read_spots  # noqa: E402
from tagmove import Collision, floor_below, orient  # noqa: E402
from test_iso import base_xbe, cache_mods, check_missions, open_spec, pack  # noqa: E402

MODES = {0: "Jet Graffiti", 1: "Jet Tech", 2: "Jet Dash", 3: "Jet Flag"}
DASH_DIR, FLAG_DIR = 204, 260
QUAD_SIZE, FLAG_SIZE = 64, 16
FLAG_HEIGHT = 10.0  # vanilla flags float 8-10 above the floor (Hikage Street: 10)
SET_TIMER, END_TYPE = 83, 247
# Rank thresholds in default.xbe (same addresses in the quicksave XBE): per mode a
# 5 x N array, row r = the threshold for rank r + 1 of Pedal < Motor < Engine < Turbo <
# Nitro < Jet (Pedal needs none; the last row is Jet),
# column = the mode's levels in mission-number order. Times in frames (60 / s),
# Jet Tech in points.
RANK_TABLES = {0: 0x21c638, 1: 0x21c7a4, 2: 0x21c8a8, 3: 0x21c938}
RANK_ROWS = 5
RANK_NAMES = ("Pedal", "Motor", "Engine", "Turbo", "Nitro", "Jet")  # user; Pedal = below threshold 1
MIN_CHECKPOINTS = 4  # the lap tracker's backward check (index - 2) loops forever with too few; vanilla min 4


def runs():
    """[(mission, mode, stage)] of every Test Run."""
    out = []
    for f in sorted(glob.glob(os.path.join(MISSION_DIR, "mssn3[0-3]??.bin"))):
        m = os.path.basename(f)[4:8]
        out.append((m, int(m[1]), int(m[2:])))
    return out


def tech_timer(data):
    """The type-83 node that sets a Jet Tech run's time limit (args[0] seconds)."""
    return next((n for n in nodes(data) if n["type"] == SET_TIMER), None)


def flags(data):
    """(record offset, list offset, [(x, y, z)]) of a Jet Flag run's flags."""
    off, cnt = struct.unpack_from("<2I", data, FLAG_DIR)
    if not cnt:
        return None
    lo, n = struct.unpack_from("<2I", data, off)
    return off, lo, [struct.unpack_from("<3f", data, lo + FLAG_SIZE * k) for k in range(n)]


def set_flags(data, points):
    """Replace a Jet Flag run's flags (new list at the end of the file, any count)."""
    rec, _, _ = flags(data)
    lo = append(data, b"".join(struct.pack("<3fI", *p, 0) for p in points))
    struct.pack_into("<2I", data, rec, lo, len(points))


def dash(data):
    """[[(4 corners, point)]] of a Jet Dash run's checkpoint lists."""
    off, cnt = struct.unpack_from("<2I", data, DASH_DIR)
    out = []
    for k in range(cnt):
        lo, n = struct.unpack_from("<2I", data, off + 8 * k)
        lst = []
        for i in range(n):
            f = struct.unpack_from("<15f", data, lo + QUAD_SIZE * i)
            lst.append(([f[0:3], f[3:6], f[6:9], f[9:12]], f[12:15]))
        out.append(lst)
    return out


def rank_column(mission):
    """(table VA, column, columns) of a Test Run in its mode's rank table."""
    mode = int(mission[1])
    same = [m for m, md, _ in runs() if md == mode]
    return RANK_TABLES[mode], same.index(mission), len(same)


def ranks(xbe_data, mission):
    """The 5 rank thresholds of a Test Run (seconds for timed modes, points for Jet Tech)."""
    from challenge_names import Text
    t = Text(xbe_data)
    va, col, n = rank_column(mission)
    o = t.va2off(va)
    v = [struct.unpack_from("<I", t.data, o + 4 * (r * n + col))[0] for r in range(RANK_ROWS)]
    return v if mission[1] == "1" else [x / 60 for x in v]


def jet_points(xbe_data):
    """{Jet Tech run: its Jet threshold (points)} ("better Jet Tech": rando.c tech_check ends the run there)."""
    return {m: ranks(xbe_data, m)[4] for m, md, _ in runs() if md == 1}


# The randomizer's Jet requirements (user 2026-12-21, harder than vanilla): {run: Jet, seconds (points for Jet Tech)}. Every
# rank of the run moves by the same ratio as its Jet (user: "scale all ranks"). Dash: Chuo 3211, Dogenzaka 3212, Kibogaoka
# 3222, Bottom Point 3223, Sky Dinosaurian 3231, Highway Zero 3233; Flag: Shibuya 3310, Hikage 3313, Rokkaku-dai 3320,
# Sewage 3321, Fortified 3324, 99th 3330, Skyscraper 3334; Graffiti: Shibuya 3010, Chuo 3011, Dogenzaka 3012, Hikage 3013,
# Rokkaku-dai 3020, Sewage 3021, Kibogaoka 3022, Bottom Point 3023, Fortified 3024, 99th 3030, Sky Dinosaurian 3031,
# Highway Zero 3033, Skyscraper 3034.
RANDO_JET = {"3010": 175, "3011": 160, "3012": 130, "3013": 239, "3020": 150, "3021": 230, "3022": 69, "3023": 95, "3024": 195,
             "3030": 175, "3031": 128, "3033": 95, "3034": 109,
             "3211": 95, "3212": 90, "3222": 105, "3223": 92, "3231": 70, "3233": 63,
             "3310": 61, "3313": 172, "3320": 105, "3321": 78, "3324": 50, "3330": 115, "3334": 46}


def rando_ranks(xbe_data, mission):
    """A Test Run's 5 thresholds with RANDO_JET: vanilla's times x (new Jet / vanilla Jet), whole seconds (points for Jet Tech,
    rounded to 1000), Jet exactly as given."""
    v = ranks(xbe_data, mission)
    jet = RANDO_JET[mission]
    step = 1000 if mission[1] == "1" else 1
    out = [round(x * jet / v[4] / step) * step for x in v[:4]] + [jet]
    assert all(a > b for a, b in zip(out, out[1:])) if mission[1] != "1" else all(a < b for a, b in zip(out, out[1:])), out
    return out


def set_ranks(xbe_data, mission, values):
    """XBE bytes with a Test Run's 5 thresholds replaced (seconds, or points for Jet Tech)."""
    from challenge_names import Text
    t = Text(xbe_data)
    va, col, n = rank_column(mission)
    o = t.va2off(va)
    if len(values) != RANK_ROWS:
        raise ValueError(f"{mission}: \"ranks\" needs {RANK_ROWS} thresholds")
    for r, x in enumerate(values):
        struct.pack_into("<I", t.data, o + 4 * (r * n + col), int(round(x if mission[1] == "1" else x * 60)))
    return bytes(t.data)


def set_dash(data, checkpoints):
    """Replace a Jet Dash run's checkpoint lists. checkpoints: [(4 corners, point)];
    both lists get the same gates (as in most vanilla runs). Lap = pass them in order;
    passing the LAST one ends the lap (TR2), so it is the finish line. Quads face
    against the direction of travel."""
    off, cnt = struct.unpack_from("<2I", data, DASH_DIR)
    blob = b"".join(struct.pack("<15fI", *[v for c in q for v in c], *p, 0) for q, p in checkpoints)
    for k in range(cnt):
        lo = append(data, blob)
        struct.pack_into("<2I", data, off + 8 * k, lo, len(checkpoints))


def checkpoint_from_spec(spec, col):
    """{"player": [x, y, z, a], "width": "auto" | w, "below": 50, "above": 300}: a gate
    centred on a QS reading taken facing the direction of travel. "auto" (default)
    reaches the walls on both sides (each side 20 to 300 from the reading, default 150
    where there is no wall). Its point is the floor under the reading.
    Returns (quad, point, (left floor point, right floor point))."""
    import math
    x, y, z, a = spec["player"][:4]
    f = floor_below(col, (x, y + 20, z))
    fy = f[1] if f else y
    r = math.radians(a)
    px, pz = math.cos(r), -math.sin(r)
    if spec.get("width", "auto") == "auto":
        def reach(sign):
            hit = col.raycast((x, fy + 20, z), (sign * px, 0, sign * pz), 300)
            return max(20.0, hit[0] - 2) if hit else 150.0
        wr, wl = reach(1), reach(-1)
    else:
        wr = wl = spec["width"] / 2
    b, h = spec.get("below", 50), spec.get("above", 300)
    right, left = (x + px * wr, fy, z + pz * wr), (x - px * wl, fy, z - pz * wl)
    q = [(right[0], fy - b, right[2]), (left[0], fy - b, left[2]),
         (left[0], fy + h, left[2]), (right[0], fy + h, right[2])]
    return orient(q, (-math.sin(r), 0, -math.cos(r))), (x, fy, z), (left, right)


def gate_frame(ends, col, spacing=20.0, post=4):
    """Can positions marking a gate: a row along the floor between the two ends and a
    post of `post` cans stacked at each end (every `spacing`)."""
    (lx, ly, lz), (rx, ry, rz) = ends
    n = max(1, round(math.dist((lx, lz), (rx, rz)) / spacing))
    pts = []
    for k in range(n + 1):
        x, z = lx + (rx - lx) * k / n, lz + (rz - lz) * k / n
        f = floor_below(col, (x, max(ly, ry) + 20, z))
        pts.append((x, (f[1] if f and abs(f[1] - ly) < 60 else ly) + CAN_LIFT, z))
    for (x, y, z) in (pts[0], pts[-1]):
        pts += [(x, y + spacing * k, z) for k in range(1, post)]
    return pts


def end_node(data):
    return next((n for n in nodes(data) if n["block"] == 396 and n["type"] == END_TYPE), None)


def describe(m):
    data = open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read()
    mode, stage = int(m[1]), int(m[2:])
    level = STAGES.get(stage, ("", f"stage {stage}"))[1]
    end = end_node(data)
    s = f"{m}  {MODES[mode]:12s} {level}"
    if mode == 0:
        s += f": {len(read_spots(os.path.join(MISSION_DIR, f'mssn{m}.dat')))} tags"
    elif mode == 1:
        t = tech_timer(data)
        s += f": {t['args'][0]} s" if t else ": no timer node"
    elif mode == 2:
        d = dash(data)
        s += ": checkpoints " + " + ".join(str(len(x)) for x in d)
    elif mode == 3:
        f = flags(data)
        s += f": {len(f[2])} flags" if f else ": no flags"
    xbe = open(os.path.join(ROOT, "extracted", "default.xbe"), "rb").read()
    r = ranks(xbe, m)
    s += "  ranks " + " / ".join(f"{RANK_NAMES[k + 1]} {x:g}" if mode == 1 else
                                 f"{RANK_NAMES[k + 1]} {int(x // 60)}:{x % 60:05.2f}" for k, x in enumerate(r))
    return s


START_DIR, START_SIZE = 60, 44  # character start / respawn points (docs/mission_header.md)


def start_points(data):
    """[(offset, kind, (x, y, z), angle units)] of the +60 records (kind 0 / 2 have a
    position; 65536 units = 360 degrees)."""
    off, cnt = struct.unpack_from("<2I", data, START_DIR)
    out = []
    for k in range(cnt):
        o = off + START_SIZE * k
        kind = struct.unpack_from("<I", data, o)[0]
        out.append((o, kind, struct.unpack_from("<3f", data, o + 8), struct.unpack_from("<i", data, o + 24)[0]))
    return out


def run_start(data):
    """Record index of the run's start: the type-74 node for character 0 with no input
    but signal 0 (vanilla: record 0)."""
    for n in nodes(data):
        if n["type"] == 74 and n["args"][0] == 0 and n["A"] in ([0x80000], []):
            return n["args"][1]
    return 0


def set_start(data, reading):
    """Move the run's start (and its identical copies, the other player slots) to a QS
    reading [x, y, z, angle]. The angle uses the QS convention (0 = +Z, 90 = +X),
    assumed the same as the record's (UNTESTED)."""
    pts = start_points(data)
    o0, kind0, pos0, ang0 = pts[run_start(data)]
    units = int(round(reading[3] / 360 * 65536)) if len(reading) > 3 else ang0
    if units > 32767:
        units -= 65536
    n = 0
    for o, kind, pos, ang in pts:
        if kind in (0, 2) and pos == pos0 and ang == ang0:
            struct.pack_into("<3f", data, o + 8, *reading[:3])
            struct.pack_into("<i", data, o + 24, units)
            n += 1
    return n


def build(spec_path, force=False):
    spec, name, out_dir = open_spec(spec_path)
    mods, missions = [], []
    for run in spec["runs"]:
        m = run["mission"]
        mode, stage = int(m[1]), int(m[2:])
        if "tags" in run:  # Jet Graffiti: a tag layout applied to this run's own tag set
            lay = json.load(open(run["tags"]))
            subprocess.run([sys.executable, os.path.join(TOOLS, "layout.py"), run["tags"], "--no-iso"], check=True)
            src = os.path.join(ROOT, "out", "layouts", lay["name"])
            for ext in ("dat", "bin"):
                shutil.copyfile(os.path.join(src, f"mssn{m}.{ext}"), os.path.join(out_dir, f"mssn{m}.{ext}"))
        data = bytearray(open(os.path.join(out_dir if "tags" in run else MISSION_DIR, f"mssn{m}.bin"), "rb").read())
        if "start" in run:
            k = set_start(data, run["start"]["player"])
            print(f"{m}: start moved to {run['start']['player']} ({k} record(s))")
        if "seconds" in run:
            if mode != 1:
                raise ValueError(f"{m}: \"seconds\" is for Jet Tech (31SS) runs")
            struct.pack_into("<i", data, tech_timer(data)["offset"] + 20, int(run["seconds"]))
            print(f"{m} Jet Tech: {run['seconds']} s")
        if "flags" in run:
            if mode != 3:
                raise ValueError(f"{m}: \"flags\" is for Jet Flag (33SS) runs")
            col = Collision(stage_file(stage))
            pts = []
            for f in run["flags"]:
                if "player" in f:
                    x, y, z = f["player"][:3]
                    pts.append((x, y + f.get("height", FLAG_HEIGHT), z))
                else:
                    pts.append(tuple(f["pos"]))
            set_flags(data, pts)
            print(f"{m} Jet Flag: {len(pts)} flags")
        if "checkpoints" in run:
            if mode != 2:
                raise ValueError(f"{m}: \"checkpoints\" is for Jet Dash (32SS) runs")
            van = dash(bytes(data))
            col = Collision(stage_file(stage))
            cps, marks = [], []
            for c in run["checkpoints"]:
                if "vanilla" in c:
                    cps.append(van[c["vanilla"][0]][c["vanilla"][1]])
                    continue
                q, pt, ends = checkpoint_from_spec(c, col)
                cps.append((q, pt))
                if run.get("cans", True):
                    marks += gate_frame(ends, col)
            if marks:
                add_cans(data, marks, run.get("can_kind", "yellow"))
                print(f"{m}: {len(marks)} cans mark the gates")
            if len(cps) < MIN_CHECKPOINTS:
                raise ValueError(f"{m}: a Jet Dash lap needs at least {MIN_CHECKPOINTS} checkpoints "
                                 "(TR1: 2 froze the game when skating backwards; vanilla minimum is 4)")
            set_dash(data, cps)
            print(f"{m} Jet Dash: {len(cps)} checkpoints")
        open(os.path.join(out_dir, f"mssn{m}.bin"), "wb").write(data)
        missions.append(m)
        mods.append(f"Media/Mission/mssn{m}.bin={out_dir}/mssn{m}.bin")
        if "tags" in run:
            mods.append(f"Media/Mission/mssn{m}.dat={out_dir}/mssn{m}.dat")
    qs = spec.get("quicksave", False)  # Roboy's menu (Test Runs) crashes with the QS mod
    xbe = base_xbe(qs)
    rank_runs = [r for r in spec["runs"] if "ranks" in r]
    if rank_runs:
        data = open(xbe, "rb").read()
        vanilla = open(base_xbe(False), "rb").read()
        for r in rank_runs:
            if ranks(data, r["mission"]) != ranks(vanilla, r["mission"]):
                raise ValueError("rank table not where expected in this XBE")
            data = set_ranks(data, r["mission"], r["ranks"])
            print(f"{r['mission']} ranks: {r['ranks']}")
        xbe = os.path.join(out_dir, "default.xbe")
        open(xbe, "wb").write(data)
    check_missions(out_dir, missions, force)
    pack(name, mods + cache_mods(missions, out_dir), qs, xbe)


def main(argv):
    if len(argv) > 2 and argv[1] == "build":
        return build(argv[2], force="--force" in argv)
    if len(argv) > 1:
        m = argv[1]
        print(describe(m))
        data = open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read()
        o, kind, pos, ang = start_points(data)[run_start(data)]
        print(f"  start (+60 record {run_start(data)}): {pos[0]:.1f}, {pos[1]:.1f}, {pos[2]:.1f}, "
              f"angle {ang * 360 / 65536:.1f}")
        if int(m[1]) == 3:
            for k, p in enumerate(flags(data)[2]):
                print(f"  flag {k + 1}: {p[0]:.1f}, {p[1]:.1f}, {p[2]:.1f}")
        if int(m[1]) == 2:
            for k, lst in enumerate(dash(data)):
                print(f"  list {k}: {len(lst)} quads")
                for q, p in lst[:8]:
                    c = [sum(v[i] for v in q) / 4 for i in range(3)]
                    print(f"    centre {c[0]:.0f}, {c[1]:.0f}, {c[2]:.0f}  point {p[0]:.0f}, {p[1]:.0f}, {p[2]:.0f}")
        return
    for m, mode, stage in runs():
        print(describe(m))


if __name__ == "__main__":
    main(sys.argv)
