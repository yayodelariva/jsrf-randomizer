#!/usr/bin/env python3
"""Traffic: the moving cars of Shibuya Terminal, Dogenzaka, Chuo Street and Highway Zero
(docs/executable.md "Traffic").

* One car = one **action node 166** in the load list (header +372): args = [route, speed
  (float, units a frame: 1.0 = 60 units/s; the player's top speed is about 2.3), distance along
  the route where it starts (float), car type].
* The car type & 0x3ff indexes the loaded car set's 24-byte type records (Media/StgObj
  CarObj<nn>.bin item 5, sub-item 1); bits 10+ are the set's bank (0 Shibuya-cho = CarObj01,
  0x800 Highway Zero = CarObj03). Only types the level's vanilla cars use are known to have a
  model: Shibuya-cho 0-11, Highway Zero 0x800 + 0, 1, 2, 4, 7, 8, 9.
* Vanilla speeds: 1.0 (Shibuya Terminal, Dogenzaka), 0.5 (Chuo Street), Highway Zero 1.0 / 1.2.
* Every mission of a level has the same cars. The in-game randomizer's "Traffic" option
  (rando.c mission_traffic, rando_ingame.traffic_apply) redraws them.

Usage:
  traffic.py                      every level with traffic: routes, cars, speeds, types
  traffic.py <mission>            one mission's cars
  traffic.py build <spec.json>    {"name": "TR1", "stages": {"12": {...}}, "missions": {"0110": {...}}}
        an edit: "speed": x (every car's speed times x), "set_speed": v (every car's speed = v),
        "type": t (every car this type), "types": {"old": new} (type swaps),
        "routes": {"<route>": {the same keys, for that route's cars}}
        "stages": every mission of that stage (the number docs/missions.md gives: 10 Shibuya Terminal,
          11 Chuo Street, 12 Dogenzaka, 33 Highway Zero); "quicksave": false = vanilla XBE
"""
import os
import re
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from mission_header import MISSION_DIR  # noqa: E402
from test_iso import check_missions, open_spec, pack_missions  # noqa: E402
LOAD_LIST, NODE, CAR_NODE = 372, 84, 166
SETS = {1: "CarObj01 (Shibuya-cho)", 3: "CarObj03 (Highway Zero)"}


def cars(data):
    """[(node offset, route, speed, distance, type)] of the mission's cars, in node order."""
    off, cnt = struct.unpack_from("<2I", data, LOAD_LIST)
    out = []
    for k in range(cnt):
        o = off + NODE * k
        if struct.unpack_from("<I", data, o + 16)[0] == CAR_NODE:
            route, = struct.unpack_from("<I", data, o + 20)
            speed, dist = struct.unpack_from("<2f", data, o + 24)
            out.append((o, route, speed, dist, struct.unpack_from("<I", data, o + 32)[0]))
    return out


def car_set(data):
    """The car set the mission loads (load request kind 7), or None."""
    off, cnt = struct.unpack_from("<2I", data, 52)
    for k in range(cnt):
        kind, arg = struct.unpack_from("<2i", data, off + 32 * k)
        if kind == 7:
            return arg
    return None


def type_name(t):
    return f"{t & 0x3ff}" if t < 0x400 else f"{t:#x}"


def missions():
    out = []
    for f in sorted(os.listdir(MISSION_DIR)):
        m = re.fullmatch(r"mssn(\d{4})\.bin", f)
        if m:
            out.append(m.group(1))
    return out


def read(m):
    return open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read()


def level_names():
    """{mission: "<stage> <level>"} (docs/missions.md, as flag_deps.names)."""
    from flag_deps import names
    return names()


def routes(cs):
    """{route: [cars]} in first-seen order."""
    out = {}
    for c in cs:
        out.setdefault(c[1], []).append(c)
    return out


def show(m):
    data = read(m)
    cs = cars(data)
    s = car_set(data)
    print(f"mssn{m} ({level_names().get(m, '?')}): car set {SETS.get(s, s)}, {len(cs)} cars")
    for r, rc in routes(cs).items():
        print(f"  route {r:#x}: {len(rc)} cars, speed {', '.join(sorted({f'{c[2]:g}' for c in rc}))}")
        for _, _, sp, dist, t in rc:
            print(f"    at {dist:7.1f}  type {type_name(t):6}  speed {sp:g}")


def survey():
    nm = level_names()
    seen = {}
    for m in missions():
        cs = cars(read(m))
        if cs:
            seen.setdefault(tuple((r, sp, d, t) for _, r, sp, d, t in cs), []).append(m)
    for cs, ms in seen.items():
        names = sorted({nm.get(m, "?") for m in ms})
        rs = {}
        for r, sp, _, t in cs:
            rs.setdefault(r, []).append((sp, t))
        print(f"{' / '.join(names)}: {len(cs)} cars, {len(rs)} routes; missions {' '.join(ms)}")
        for r, v in rs.items():
            print(f"  route {r:#x}: {len(v)} cars, speed {', '.join(sorted({f'{sp:g}' for sp, _ in v}))}, "
                  f"types {' '.join(type_name(t) for t in sorted({t for _, t in v}))}")


def edit(data, e, route=None):
    """Apply one edit dict (see the usage) to the cars of `route` (None = all); returns the count."""
    n = 0
    for o, r, sp, _, t in cars(data):
        if route is not None and r != route:
            continue
        if "set_speed" in e:
            sp = float(e["set_speed"])
        if "speed" in e:
            sp *= float(e["speed"])
        struct.pack_into("<f", data, o + 24, sp)
        if "type" in e:
            t = int(e["type"])
        t = int(e.get("types", {}).get(str(t), t))
        struct.pack_into("<I", data, o + 32, t)
        n += 1
    return n


def apply_spec(data, e):
    n = edit(data, {k: v for k, v in e.items() if k != "routes"}) if set(e) - {"routes"} else 0
    for r, re_ in e.get("routes", {}).items():
        n += edit(data, re_, int(r, 0))
    return n


def build(spec_path):
    spec, name, out_dir = open_spec(spec_path)
    edits = {f"{int(m):04d}": e for m, e in spec.get("missions", {}).items()}
    nm = level_names()
    for st, e in spec.get("stages", {}).items():   # (the stage number as docs/missions.md gives it)
        for m in missions():
            if nm.get(m, "").split(" ")[0] == str(int(st)) and cars(read(m)):
                edits.setdefault(m, e)
    done = []
    for m, e in sorted(edits.items()):
        data = bytearray(read(m))
        n = apply_spec(data, e)
        if not n:
            print(f"mssn{m}: no cars edited")
            continue
        open(os.path.join(out_dir, f"mssn{m}.bin"), "wb").write(data)
        print(f"mssn{m}: {n} cars edited")
        done.append(m)
    check_missions(out_dir, done, "--force" in sys.argv)
    pack_missions(name, out_dir, done, spec.get("quicksave", True))


def main(argv):
    if len(argv) >= 3 and argv[1] == "build":
        return build(argv[2])
    if len(argv) == 1:
        return survey()
    if len(argv) == 2:
        return show(f"{int(argv[1]):04d}")
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
