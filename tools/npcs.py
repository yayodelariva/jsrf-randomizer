#!/usr/bin/env python3
"""Talk spots (interactable NPCs) and talk events (docs/npcs.md).

* Media/Event/TalkEvent/TEnnn.bin: a conversation (Japanese + English lines; header =
  counts and per-line values). TE000: "Just get close to her and pull the Right
  Trigger": talking = get close to the NPC + Right Trigger.
* Header +164: talk spots, 368-byte records: rotation + position + a trigger box,
  a second rotation + position + box, and the characters standing there (+360 / +364:
  offset and count of 72-byte entries: character id (-1 = nobody), ..., xyz at +56).
  Action 100 [k] spawns spot k (0x6cd00, object vtable 0x1cc158), 101 removes it.
* Action 49 [n] plays talk event TEn and waits; condition 4 [k-1, v] tests the scene
  manager (0x20c750) entry k; end 231 [n, k] ends on it. A talk usually leads to an end
  node: an exit (type 251) into a rival / challenge mission, or story signals.

Usage:
  npcs.py <mission>      talk spots, talk events (first English line) and what follows
  npcs.py all            every mission with talk events
  npcs.py te <n>         the English text of TEn
  npcs.py build <spec.json>   copy talk spots into missions and wire what the "yes" does:
    {"name": "NPC1", "missions": {"0620": {"talks": [
        {"from": "0110", "spot": 4, "te": 19,
         "yes": {"to": "0625", "entry": 4, "type": 252}}]}}}
    The spot is copied as is (same position; its characters too), spawned at load, with
    the source mission's character loads (2, id) (without them the game froze: NPC1);
    talking (get close + Right Trigger) plays TE`te`; its yes / no answer goes to
    mission flag 0 (conditions 22 / 23, as vanilla). "yes": an exit to any mission
    (`to`, `entry`, `type` 252 / 251), or {"radio": "TEXT"} for a radio message.
    "no" re-arms the talk. {"direct": true}: the Garage's own kind of talk (0101's Roboy,
    action 100 [k, te]: the spot plays TEte itself, every time; no nodes after it).
    "move_to": [x, y, z]: put the spot there (a QS floor reading; its boxes and character
    positions move with it, translation only).
    "chars": [ids]: who stands at the spot (its character list, +360 / +364; several = a
    group side by side, -1 = nobody) and loads those characters. A spot's characters
    must be loaded ((2, id)), or the level freezes on load (NPC1, NPC2's Hikage spot).
    "talk_area": {"facing": 90, "reach": 150, "back": 20, "width": 100, "height": 50}:
    where you can start the talk from: a box reaching `reach` the way `facing` (a QS
    angle) points and `back` behind the spot (defaults 100 / 20 / 100 / 50).
    "char_loads": [ids]: load these characters instead (default: the "chars", else the
    source mission's (2, id) loads).
"""
import math
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from events import ON, append, conditions_at, free_signals, grow_block, node, nodes, rewards_at  # noqa: E402
from mission_header import MISSION_DIR, pairs  # noqa: E402
from test_iso import build_missions, every_mission, mission_cli  # noqa: E402

TALK_DIR = os.path.join(ROOT, "extracted", "Media", "Event", "TalkEvent")
SPOTS, SPOT_SIZE = 164, 368
TALK, SPAWN_SPOT, REMOVE_SPOT = 49, 100, 101


def te_text(n):
    """The English lines of TEn (runs of printable ASCII; control codes removed)."""
    import re
    path = os.path.join(TALK_DIR, f"TE{n:03d}.bin")
    if not os.path.exists(path):
        return None
    raw = open(path, "rb").read()
    runs = [r.decode() for r in re.findall(rb"[ -~]{3,}", raw)]
    text = " ".join(r for r in runs if re.search(r"[a-z]{2}", r))
    text = re.sub(r"\$[a-z]", " ", text)
    return " ".join(text.split()).strip(" B")


def spots(data):
    off, cnt = pairs(data)[SPOTS]
    out = []
    for k in range(cnt):
        r = off + SPOT_SIZE * k
        pos = struct.unpack_from("<3f", data, r + 56)
        lo = struct.unpack_from("<3f", data, r + 72)
        hi = struct.unpack_from("<3f", data, r + 108)
        co, cn = struct.unpack_from("<2i", data, r + 360)
        chars = [struct.unpack_from("<i", data, co + 72 * i)[0] for i in range(max(cn, 0))]
        out.append({"index": k, "pos": pos, "box": (lo, hi), "chars": chars})
    return out


def sig(lst):
    return " ".join(("+" if v & 0x80000 else "-") + hex(v & 0x7FFFF) for v in lst)


def talks(data):
    """[(talk node, spot index or None, [(end node type, args)] it leads to)]"""
    ns = nodes(data)
    out = []
    for n in ns:
        if n["type"] != TALK:
            continue
        ins = {v & 0x7FFFF for v in n["A"] if v & 0x80000}
        spot = next((s["args"][0] for s in ns if s["type"] == SPAWN_SPOT and
                     ins & {v & 0x7FFFF for v in s["B"] if v & 0x80000}), None)
        # follow the outputs a few steps to the end nodes
        frontier = {v & 0x7FFFF for v in n["B"] if v & 0x80000}
        seen, ends = set(), []
        for _ in range(4):
            nxt = set()
            for m in ns:
                if (m["block"], m["index"]) in seen:
                    continue
                if frontier & {v & 0x7FFFF for v in m["A"] if v & 0x80000}:
                    seen.add((m["block"], m["index"]))
                    if m["block"] == 396:
                        ends.append((m["type"], m["args"][:4]))
                    nxt |= {v & 0x7FFFF for v in m["B"] if v & 0x80000}
            frontier = nxt
        out.append((n, spot, ends))
    return out


def show(m, brief=False):
    data = open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read()
    from exits import exits
    ex = exits(data)
    ts = talks(data)
    if brief and not ts:
        return
    print(f"mssn{m}: {len(spots(data))} talk spots, {len(ts)} talk events")
    if not brief:
        for s in spots(data):
            (x, y, z), (lo, hi) = s["pos"], s["box"]
            print(f"  spot {s['index']}: at ({x:.0f}, {y:.0f}, {z:.0f}), box ({lo[0]:.0f}..{hi[0]:.0f}, "
                  f"{lo[1]:.0f}..{hi[1]:.0f}, {lo[2]:.0f}..{hi[2]:.0f}), characters {s['chars']}")
    for n, spot, ends in ts:
        te = n["args"][0]
        text = (te_text(te) or "")[:90]
        lead = []
        for t, a in ends:
            if t in (229, 230):
                k = a[3] if t == 229 else a[0]
                if 0 <= k < len(ex):
                    tt, mm, ee = ex[k]
                    lead.append(f"exit {k} -> mssn{mm:04d}" + (f" sp {ee}" if tt == 252 else f" (type {tt})"))
            else:
                lead.append(f"end {t} {a}")
        print(f"  TE{te:03d} (node +{n['block']}/{n['index']}, spot {spot}): \"{text}\""
              + (f"  -> {'; '.join(lead)}" if lead else ""))


CAM_BLOCK = 72   # each spot's trailing (offset, count): count x 72-byte character entries ([0] = id)
LOAD_CHAR = 2    # load request (2, character id): every vanilla mission with talks has one


SPOT_POINTS = (56, 72, 84, 96, 108, 120, 132, 216, 228, 240, 252, 264, 276)  # xyz triples in a spot
CAM_POINT = 56   # xyz in each 72-byte character entry


def moved_spot(rec, cams, to):
    """Shift a spot record (and its character entries) so its point (+56) lands at `to` (a floor
    point / QS reading; the vanilla points sit ~1 above the floor). Translation only."""
    x, y, z = struct.unpack_from("<3f", rec, 56)
    d = (to[0] - x, to[1] + 1 - y, to[2] - z)
    for o in SPOT_POINTS:
        p = struct.unpack_from("<3f", rec, o)
        struct.pack_into("<3f", rec, o, *(p[i] + d[i] for i in range(3)))
    for c in range(len(cams) // CAM_BLOCK):
        o = CAM_BLOCK * c + CAM_POINT
        p = struct.unpack_from("<3f", cams, o)
        struct.pack_into("<3f", cams, o, *(p[i] + d[i] for i in range(3)))
    return d


def add_char_load(data, char):
    off, n = pairs(data)[52]
    if any(struct.unpack_from("<2I", data, off + 32 * i) == (LOAD_CHAR, char) for i in range(n)):
        return False
    tmpl = bytearray(data[off:off + 32])
    struct.pack_into("<2I", tmpl, 0, LOAD_CHAR, char)
    struct.pack_into("<I", tmpl, 12, 0)
    struct.pack_into("<I", tmpl, 20, 0)
    grow_block(data, 52, 32, [bytes(tmpl)], at=n)
    return True


def copy_char_loads(data, src):
    """Add the source mission's character loads (2, id < 0x80000000; the 0x8000010x ones are
    the Garage roster) that `data` lacks. NPC1 froze on spawn without 0110's (2, 0)."""
    def loads(d):
        off, n = pairs(d)[52]
        return [struct.unpack_from("<2I", d, off + 32 * i) for i in range(n)]
    have = set(loads(data))
    added = []
    for kd, a in loads(src):
        if kd == LOAD_CHAR and a < 0x80000000 and (kd, a) not in have:
            off, n = pairs(data)[52]
            tmpl = bytearray(data[off:off + 32])
            struct.pack_into("<2I", tmpl, 0, kd, a)
            struct.pack_into("<I", tmpl, 12, 0)
            struct.pack_into("<I", tmpl, 20, 0)
            grow_block(data, 52, 32, [bytes(tmpl)], at=n)
            have.add((kd, a))
            added.append(a)
    return added


def set_spot_chars(cams, chars, spacing=30):
    """Rewrite a spot's character list (+360 / +364: 72-byte entries, [0] = character id,
    -1 = nobody; the spawn code 0x6c840 puts each id in game slot 0x2d + n, as node 73
    does for rivals) as `chars`, from the first entry, side by side every `spacing` in x."""
    out = bytearray()
    for i, c in enumerate(chars):
        e = bytearray(cams[:CAM_BLOCK])
        struct.pack_into("<i", e, 0, c)
        x = struct.unpack_from("<f", e, CAM_POINT)[0]
        struct.pack_into("<f", e, CAM_POINT, x + spacing * (i - (len(chars) - 1) / 2))
        out += e
    return out


TALK_BOX = 72   # the talk trigger: a 144-byte box (as route boxes: 6 points + 6 normals, any yaw)


def talk_area(rec, area):
    """Replace the spot's talk trigger box with one reaching `reach` (default 100) the way
    `facing` (a QS angle) points, `back` (20) behind the spot, `width` (100) across and
    `height` (50) up from 2 under the spot's point. Vanilla boxes are off-centre (0110
    spot 4: 105 one way, 61 the other) and some are rotated (0110 spots 1-3)."""
    from routes import make_box
    x, y, z = struct.unpack_from("<3f", rec, 56)
    reach, back = area.get("reach", 100), area.get("back", 20)
    w, h = area.get("width", 100), area.get("height", 50)
    a = math.radians(area["facing"])
    mid = (reach - back) / 2
    centre = (x + math.sin(a) * mid, y - 2 + h / 2, z + math.cos(a) * mid)
    rec[TALK_BOX:TALK_BOX + 144] = make_box(centre, (w, h, reach + back), area["facing"])


def add_talk(data, src, spot, te, yes, move_to=None, char_loads=None, chars=None, area=None):
    import exits as ex_mod
    if chars is not None and char_loads is None:
        char_loads = [c for c in dict.fromkeys(chars) if c >= 0]
    if char_loads is None:
        copy_char_loads(data, src)
    else:
        for c in char_loads:
            add_char_load(data, c)
    so, sc = pairs(src)[SPOTS]
    rec = bytearray(src[so + SPOT_SIZE * spot:so + SPOT_SIZE * (spot + 1)])
    lo, n = struct.unpack_from("<2i", rec, 360)
    cams = bytearray(src[lo:lo + CAM_BLOCK * n]) if n > 0 else bytearray()
    if move_to is not None:
        moved_spot(rec, cams, move_to)
    if area is not None:
        talk_area(rec, area)
    if chars is not None:
        cams = set_spot_chars(cams, chars)
        n = len(chars)
        struct.pack_into("<i", rec, 364, n)
    if n > 0:
        struct.pack_into("<i", rec, 360, append(data, bytes(cams)))
    k = grow_block(data, SPOTS, SPOT_SIZE, [bytes(rec)])
    a, b, c, dd, e, f = free_signals(data, 6, start=0x8c0)
    if yes.get("direct"):   # (action 100 [k, te] once, in +388 as the level wiring's spawn: OS24's, which worked)
        grow_block(data, 388, 84, [node([a, 0x191], [a | ON], SPAWN_SPOT, [k, te], data)], at=rewards_at(data))
        return k, f"direct talk TE{te:03d}"
    grow_block(data, 388, 84, [node([a, 0x191], [a | ON, b | ON], SPAWN_SPOT, [k], data),
                               node([b | ON], [b, c | ON], TALK, [te], data)], at=rewards_at(data))
    at380 = conditions_at(data)
    conds = [node([c | ON], [c, dd | ON], 4, [0, k], data),
             node([e | ON], [e, f | ON], 22, [0], data),
             node([e | ON], [e, b | ON], 23, [0], data)]
    grow_block(data, 380, 84, conds, at=at380)
    grow_block(data, 396, 84, [node([dd | ON], [dd, e | ON], 231, [te, k], data)])
    if "radio" in yes:
        import fights
        cond = node([], [], 22, [0], data)
        fights.message_nodes(data, cond, yes["radio"], at380)
        what = f"radio \"{yes['radio']}\""
    else:
        to = f"{int(yes['to']):04d}"
        r = grow_block(data, ex_mod.EXITS, ex_mod.SIZE,
                       [struct.pack("<3i14i", yes.get("type", 252), int(to), yes.get("entry", 0), *([0] * 14))])
        grow_block(data, 396, 84, [node([f | ON], [f], 230, [r], data)])
        what = f"exit {r} -> mssn{to} start point {yes.get('entry', 0)}"
    return k, what


def edit_mission(m, ms, data):
    from exits import loaded_mission
    for tk in ms.get("talks", []):
        yes = tk.get("yes", {})
        if "to" in yes:
            real = loaded_mission(m, yes["to"])
            if real != f"{int(yes['to']):04d}":
                print(f"warning: an exit keeps the chapter: 'yes' -> {int(yes['to']):04d} loads mssn{real}")
        src = open(os.path.join(MISSION_DIR, f"mssn{int(tk['from']):04d}.bin"), "rb").read()
        k, what = add_talk(data, src, tk["spot"], tk["te"], tk.get("yes", {"radio": "YES"}),
                           tk.get("move_to"), tk.get("char_loads"), tk.get("chars"),
                           tk.get("talk_area"))
        print(f"mssn{m}: talk spot {k} (from mssn{int(tk['from']):04d} spot {tk['spot']}) with TE{tk['te']:03d} "
              f"\"{(te_text(tk['te']) or '')[:50]}\"; yes -> {what}")


def build(spec_path):
    build_missions(spec_path, edit_mission)


def survey():
    for m in every_mission():
        show(m, brief=True)


def main(argv):
    if len(argv) == 3 and argv[1] == "te":
        return print(te_text(int(argv[2])))
    mission_cli(argv, __doc__, build, show, survey)


if __name__ == "__main__":
    main(sys.argv)
