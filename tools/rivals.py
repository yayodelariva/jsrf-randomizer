#!/usr/bin/env python3
"""AI characters (race rivals, multiplayer CPUs, Roboy's demo) and their routes (docs/rivals.md).

* Character slots 1-3 are AI skaters. Load-list action 73 [k, char, start, 1] makes slot k
  character `char` (ids as in chars.py) at +60 start record `start`; action 75 [k, r] makes
  it follow route r of header +220 (controller kind 4). Load request (2, char) loads the
  character (0721: (2, 15) for the Doom Riders).
* +220 route, 16 bytes: (section list, count, area list, count).
  - section list: count x (0, section offset); (1, offset) = a group of sub-sections
    (Expo stadium races, some multiplayer; not decoded, the tool refuses those). Section, 32 bytes: (0, 0, 0, 0, node list,
    node count, predecessor list, predecessor count): the sections of a race in order
    (predecessors = the section indices that lead into this one).
  - node, 208 bytes: min corner x3, max corner x3 (a box), a rotation matrix and its
    inverse (9 + 9 floats), point A (xyz), kind (1 start, 0 normal, 2 last), point B (xyz),
    1.0, 3, 0, 0, link list, link count, 0 x3. Links = u32 node indices.
  - area list: count x (0, area offset); area: 96 bytes (8 corners). Unknown use.
  From the code (AI controller 0xa71a0, 2026-10-09): the AI drives by faking controller
  input. Its current node is the one whose box (the first 144 bytes, the same box format
  as route-challenge boxes, test 0x4a6f0) holds it; it steers toward point A (+0x90),
  stick strength +0xac (1.0); +0xb0 (3 or 0) goes to the AI's +0x8dc; kind (+0x9c): 0
  steer, 1 steer + a button (bit 1) under a condition, 2 stop, 3 a button (bit 2) while
  inside; +0xb4 / +0xb8: a pair checked through 0x65f10 (0 in all vanilla routes).

Usage:
  rivals.py <mission>          AI characters and routes of a mission
  rivals.py all                every mission with AI characters
  rivals.py build <spec.json>  copy AI characters (with their route and start) between missions:
    {"name": "AI1", "missions": {"0620": {"rivals": [
        {"from": "0721", "slot": 1}, {"from": "0721", "slot": 2}, {"from": "0721", "slot": 3}]}}}
    optional per rival: "char" (character id; default the source's), "as_slot" (slot in the
    target; default the same slot).
    A custom looping route instead of a copied one:
      {"slot": 1, "char": 15, "loop": [[x, y, z], ...]}   (waypoints, floor points, in order)
      {"slot": 1, "char": 15, "circle": {"centre": [x, y, z], "radius": 200, "points": 12}}
      one node per leg: a box over the leg (width "width" 200, from 40 below to 160 above
      the floor, 60 longer than the leg), aiming at the next waypoint, linked to the next
      node; the last links back to the first. The AI starts at the first waypoint facing
      the second. "mode" (+0xb0, default 3) and "speed" (default 1.0) for every node.
"""
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from events import append, grow_block, load_record, node, nodes  # noqa: E402
from mission_header import MISSION_DIR, pairs  # noqa: E402
from test_iso import build_missions, every_mission, mission_cli  # noqa: E402

ROUTES, ROUTE_SIZE = 220, 16
STARTS, START_SIZE = 60, 44
SECTION, NODE, AREA = 32, 208, 96
SET_CHAR, SET_ROUTE, LOAD_CHAR = 73, 75, 2


def routes(data):
    """[{"sections": [[node dicts]], "preds": [[...]], "areas": n}] for each +220 route."""
    off, cnt = pairs(data)[ROUTES]
    out = []
    for r in range(cnt):
        a, na, b, nb = struct.unpack_from("<4I", data, off + ROUTE_SIZE * r)
        secs, preds = [], []
        for j in range(na):
            w0, p = struct.unpack_from("<2I", data, a + 8 * j)
            w = struct.unpack_from("<8I", data, p)
            ns = []
            if w0:   # a group of sub-sections (Expo stadium, some multiplayer): not decoded
                secs.append(None)
                preds.append([])
                continue
            for i in range(w[5]):
                o = w[4] + NODE * i
                lo, hi = struct.unpack_from("<3f", data, o), struct.unpack_from("<3f", data, o + 36)
                kind = struct.unpack_from("<i", data, o + 156)[0]
                lo_l, n_l = struct.unpack_from("<2I", data, o + 188)
                ns.append({"box": (lo, hi), "a": struct.unpack_from("<3f", data, o + 144), "kind": kind,
                           "b": struct.unpack_from("<3f", data, o + 160),
                           "links": list(struct.unpack_from(f"<{n_l}I", data, lo_l)) if n_l else []})
            secs.append(ns)
            preds.append(list(struct.unpack_from(f"<{w[7]}I", data, w[6])) if w[7] else [])
        out.append({"sections": secs, "preds": preds, "areas": nb})
    return out


def ai_slots(data):
    """{slot: {"char", "start", "route"}} from the 73 / 75 nodes."""
    out = {}
    for n in nodes(data):
        k = n["args"][0]
        if n["type"] == SET_CHAR and k > 0:
            out.setdefault(k, {}).update(char=n["args"][1], start=n["args"][2])
        elif n["type"] == SET_ROUTE and k > 0:
            out.setdefault(k, {})["route"] = n["args"][1]
    return out


def show(m, brief=False):
    from chars import IDS
    data = open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read()
    slots, rs = ai_slots(data), routes(data)
    if brief and not slots:
        return
    loads = [struct.unpack_from("<2I", data, pairs(data)[52][0] + 32 * k) for k in range(pairs(data)[52][1])]
    chars = [a for kd, a in loads if kd == LOAD_CHAR]
    print(f"mssn{m}: {len(slots)} AI characters, {len(rs)} routes; character loads {chars}")
    for k, s in sorted(slots.items()):
        c = s.get("char")
        name = IDS[c][1] if c is not None and 0 <= c < len(IDS) else "?"
        print(f"  slot {k}: {name} ({c}), start record {s.get('start')}, route {s.get('route')}")
    if brief:
        return
    for r, rt in enumerate(rs):
        print(f"  route {r}: {len(rt['sections'])} sections, {rt['areas']} areas")
        for j, ns in enumerate(rt["sections"]):
            if ns is None:
                print(f"    section {j}: a group of sub-sections (not decoded)")
                continue
            first, last = ns[0]["a"], ns[-1]["a"]
            print(f"    section {j} (after {rt['preds'][j]}): {len(ns)} nodes, from ({first[0]:.0f}, {first[1]:.0f}, "
                  f"{first[2]:.0f}) to ({last[0]:.0f}, {last[1]:.0f}, {last[2]:.0f}); kinds "
                  f"{sorted({n['kind'] for n in ns})}")


def copy_route(data, src, r):
    """Copy +220 route r of `src` (with its sections, nodes, links and areas) to the end of
    `data`, relocating every offset; returns the new route index. A group entry (1, p) is a 12-byte
    record (id, list, count) whose list holds small constants ([0, 0] / [3, 0]: the Ball Hog / Death
    Ball routes, 2940's), copied as is. [D] a plain section's 7th / 8th words (called the predecessors
    above) index the route's areas (0511: 12 areas, its lists 0-11), so they are kept."""
    off, _ = pairs(src)[ROUTES]
    a, na, b, nb = struct.unpack_from("<4I", src, off + ROUTE_SIZE * r)
    sec_list = []
    for j in range(na):
        w0, p = struct.unpack_from("<2I", src, a + 8 * j)
        if w0:
            gid, glo, gn = struct.unpack_from("<3I", src, p)
            lst = append(data, src[glo:glo + 4 * max(gn, 1)])
            sec_list.append(struct.pack("<2I", w0, append(data, struct.pack("<3I", gid, lst, gn))))
            continue
        w = list(struct.unpack_from("<8I", src, p))
        blob = bytearray(src[w[4]:w[4] + NODE * w[5]])
        for i in range(w[5]):
            lo_l, n_l = struct.unpack_from("<2I", blob, NODE * i + 188)
            new_l = append(data, src[lo_l:lo_l + 4 * n_l]) if n_l else 0
            struct.pack_into("<I", blob, NODE * i + 188, new_l)
        w[4] = append(data, bytes(blob))
        w[6] = append(data, src[w[6]:w[6] + 4 * max(w[7], 1)])
        sec_list.append(struct.pack("<2I", w0, append(data, struct.pack("<8I", *w))))
    area_list = []
    for j in range(nb):
        w0, q = struct.unpack_from("<2I", src, b + 8 * j)
        area_list.append(struct.pack("<2I", w0, append(data, src[q:q + AREA])))
    na_off = append(data, b"".join(sec_list))
    nb_off = append(data, b"".join(area_list)) if area_list else na_off
    return grow_block(data, ROUTES, ROUTE_SIZE, [struct.pack("<4I", na_off, na, nb_off, nb)])


def place_ai(data, k, char, st, r):
    """Character slot k of the mission = AI character char at start record st on route r, its file loaded."""
    loads_off, loads_n = pairs(data)[52]
    loads = [struct.unpack_from("<2I", data, loads_off + 32 * i) for i in range(loads_n)]
    if (LOAD_CHAR, char) not in loads:
        grow_block(data, 52, 32, [load_record(data, LOAD_CHAR, char)], at=loads_n)
    at = next((n["index"] + 1 for n in nodes(data) if n["block"] == 372 and n["type"] == 72), 0)
    grow_block(data, 372, 84, [node([], [], SET_CHAR, [k, char, st, 1], data), node([], [], SET_ROUTE, [k, r], data)], at=at)


def add_rival(data, src, slot, as_slot=None, char=None):
    """Copy AI character `slot` of `src`: its route, its start record, the character load
    and the 73 / 75 load-list nodes. Returns a description."""
    s = ai_slots(src)[slot]
    k = as_slot or slot
    if k in ai_slots(data):
        raise ValueError(f"slot {k} is already an AI character in this mission")
    char = s["char"] if char is None else char
    r = copy_route(data, src, s["route"])
    so, _ = pairs(src)[STARTS]
    st = grow_block(data, STARTS, START_SIZE, [src[so + START_SIZE * s["start"]:so + START_SIZE * (s["start"] + 1)]])
    place_ai(data, k, char, st, r)
    return f"slot {k}: character {char}, start record {st}, route {r}"


def loop_points(spec):
    import math
    if "loop" in spec:
        return [tuple(p[:3]) for p in spec["loop"]]
    c = spec["circle"]
    cx, cy, cz = c["centre"]
    n, r = c.get("points", 12), c["radius"]
    return [(cx + r * math.sin(2 * math.pi * k / n), cy, cz + r * math.cos(2 * math.pi * k / n)) for k in range(n)]


BEHIND, BEFORE_A = 40, 15   # route box ends around a segment a -> b (A = b)


def add_custom_route(data, pts, width=200, mode=3, speed=1.0):
    """A looping +220 route through the waypoints; returns its index."""
    import math
    from routes import make_box
    n = len(pts)
    nodes_ = []
    links = [append(data, struct.pack("<I", (i + 1) % n)) for i in range(n)]
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        dx, dz = b[0] - a[0], b[2] - a[2]
        length = math.hypot(dx, dz)
        yaw = math.degrees(math.atan2(dx, dz))
        floor = min(a[1], b[1])
        # the AI steers at A (= b) of the first box it's in: as in vanilla, the box ends
        # BEFORE_A short of A, so it heads out into the next box (a box reaching past A
        # makes it turn back to A over and over: AI2); it starts BEHIND before a
        end = length - BEFORE_A
        centre = (a[0] + dx / length * (end - BEHIND) / 2, floor + 60, a[2] + dz / length * (end - BEHIND) / 2)
        box = make_box(centre, (width, 200 + abs(a[1] - b[1]), end + BEHIND), yaw)
        nodes_.append(box + struct.pack("<3fi3ffi2i2I3i", *b, 0, *b, speed, mode, 0, 0, links[i], 1, 0, 0, 0))
    node_off = append(data, b"".join(nodes_))
    preds = append(data, struct.pack("<I", 0))
    sec = append(data, struct.pack("<8I", 0, 0, 0, 0, node_off, n, preds, 0))
    sec_list = append(data, struct.pack("<2I", 0, sec))
    return grow_block(data, ROUTES, ROUTE_SIZE, [struct.pack("<4I", sec_list, 1, sec_list, 0)])


def add_custom_rival(data, spec):
    """An AI character on a new looping route (spec: slot, char, loop / circle)."""
    import math
    from exits import add_start_point
    k, char = spec["slot"], spec["char"]
    if k in ai_slots(data):
        raise ValueError(f"slot {k} is already an AI character in this mission")
    pts = loop_points(spec)
    r = add_custom_route(data, pts, spec.get("width", 200), spec.get("mode", 3), spec.get("speed", 1.0))
    a, b = pts[0], pts[1]
    st = add_start_point(data, a[0], a[1], a[2], math.degrees(math.atan2(b[0] - a[0], b[2] - a[2])))
    place_ai(data, k, char, st, r)
    return f"slot {k}: character {char}, custom loop of {len(pts)} nodes (route {r}), start record {st}"


def edit_mission(m, ms, data):
    for rv in ms.get("rivals", []):
        if "loop" in rv or "circle" in rv:
            print(f"mssn{m}: {add_custom_rival(data, rv)}")
            continue
        src = open(os.path.join(MISSION_DIR, f"mssn{int(rv['from']):04d}.bin"), "rb").read()
        what = add_rival(data, src, rv["slot"], rv.get("as_slot"), rv.get("char"))
        print(f"mssn{m}: from mssn{int(rv['from']):04d} slot {rv['slot']} -> {what}")


def build(spec_path):
    build_missions(spec_path, edit_mission)


def survey():
    for m in every_mission():
        show(m, brief=True)


def main(argv):
    mission_cli(argv, __doc__, build, show, survey)


if __name__ == "__main__":
    main(sys.argv)
