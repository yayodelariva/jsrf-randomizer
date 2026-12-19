"""Route challenges (the "special" 5th street challenge of most levels): format and editing.

Format (decoded from default.xbe, see docs/executable.md "Routes"):
* Mission .bin header +180 / +184 = offset / count of the route table: 8-byte (step
  list offset, step count) pairs. Action node type 106 starts route args[0] (registers
  it with the route tracker, object 0x1eb994), type 107 removes it; condition type 17 =
  route completed, 18 = route failed. Every vanilla route level has 1 route.
* Step (32 bytes): u32 type, f32 amount, f32 seconds, 0, list A (offset, count of
  boxes), list B (offset, count). Each frame the player's moves report a state
  (0x15010: position player+0xca4, state, amount player+0xcd4 = speed) and the tracker
  (0x15130) checks the current step:
    - player in a box of list A and in the step's state: types 0/2 add the amount until
      it reaches "amount", types 1/3 count 1/60 s per frame until "seconds", types 4-8
      advance at once; then the next step;
    - player not in A but in a box of list B: the route fails (and restarts);
    - type 9 = completed.
* Step type -> state: 0/1 = state 1 (grind), 2/3 = state 2 (wall ride), 4 = 3, 5 = 4,
  6 = 5, 7 = 6, 8 = state 7 (landing). Grind, landing (DG10) and wall ride (CH1) are
  confirmed in-game; states 3-6 (other moves) are not identified.
* Box (144 bytes): 6 planes, 6 points (12 bytes each: the low corner for the -x/-y/-z
  faces, the high corner for +x/+y/+z) then 6 outward normals. Inside = on the inner
  side of all six (0x4a6f0). Any orientation (the normals are rotated).
"""
import math
import struct

from events import append

ROUTE_DIR, STEP_SIZE, BOX_SIZE = 180, 32, 144
STATE_STEP = {  # layout "do" -> (step type with "amount", step type with "seconds")
    "grind": (0, 1), "wallride": (2, 3), "land": (8, 8), "boost_jump": (4, 4), "graffiti": (5, 5),
    "jump": (7, 7), "state5": (6, 6),  # state 5 is never reported: that step can't complete
    "state3": (4, 4), "state4": (5, 5), "state6": (7, 7)}  # old names (RS_route_states)
STEP_NAMES = {0: "grind (amount)", 1: "grind (seconds)", 2: "wall ride (amount)", 3: "wall ride (seconds)",
              4: "boost jump", 5: "graffiti done", 6: "state 5 (never)", 7: "jump", 8: "land", 9: "complete"}
BOX_BELOW = 20.0  # boxes from QS readings reach this far below the feet (like gates)


def routes(data):
    """[[step dict]] of the mission's routes."""
    off, cnt = struct.unpack_from("<2I", data, ROUTE_DIR)
    out = []
    for k in range(cnt):
        lo, lc = struct.unpack_from("<2I", data, off + 8 * k)
        steps = []
        for i in range(lc):
            t, f4, f8, _, a, na, b, nb = struct.unpack_from("<IffIIIII", data, lo + STEP_SIZE * i)
            steps.append(dict(offset=lo + STEP_SIZE * i, type=t, amount=f4, seconds=f8,
                              A=[read_box(data, a + BOX_SIZE * j) for j in range(na)],
                              B=[read_box(data, b + BOX_SIZE * j) for j in range(nb)]))
        out.append(steps)
    return out


def read_box(data, o):
    f = struct.unpack_from("<36f", data, o)
    return dict(offset=o, points=[f[3 * i:3 * i + 3] for i in range(6)],
                normals=[f[18 + 3 * i:21 + 3 * i] for i in range(6)])


def box_centre(b):
    lo, hi = b["points"][0], b["points"][3]
    return tuple((l + h) / 2 for l, h in zip(lo, hi))


def make_box(centre, size, yaw=0.0):
    """144-byte box: centre (x, y, z), size (width across, height, depth along the
    facing), yaw = QS angle of the facing (0 = +Z, 90 = +X)."""
    a = math.radians(yaw)
    fwd, right, up = (math.sin(a), 0.0, math.cos(a)), (math.cos(a), 0.0, -math.sin(a)), (0.0, 1.0, 0.0)
    w, h, d = (s / 2 for s in size)
    lo = tuple(centre[k] - right[k] * w - up[k] * h - fwd[k] * d for k in range(3))
    hi = tuple(centre[k] + right[k] * w + up[k] * h + fwd[k] * d for k in range(3))
    neg = [tuple(-v for v in n) for n in (right, up, fwd)]
    return struct.pack("<36f", *lo, *lo, *lo, *hi, *hi, *hi, *[v for n in neg + [right, up, fwd] for v in n])


def box_from_spec(spec):
    """Layout box: {"player": [x, y, z, a], "size": [w, h, d]} (a QS reading: from 20
    below the feet up, centred on the reading, facing its angle; default size 100 x 80 x
    100), {"centre": [x, y, z], "size": [...], "yaw": a} or {"lo": [...], "hi": [...]}
    (axis-aligned corners)."""
    if "lo" in spec:
        lo, hi = spec["lo"], spec["hi"]
        return make_box([(l + h) / 2 for l, h in zip(lo, hi)], [abs(h - l) for l, h in zip(lo, hi)])
    w, h, d = spec.get("size", (100, 80, 100))
    if "player" in spec:
        x, y, z = spec["player"][:3]
        yaw = spec.get("yaw", spec["player"][3] if len(spec["player"]) > 3 else 0)
        below = spec.get("below", BOX_BELOW)
        return make_box((x, y - below + h / 2, z), (w, h, d), yaw)
    return make_box(spec["centre"], (w, h, d), spec.get("yaw", 0))


def set_route(data, spec, index=0):
    """Replace route `index` with new steps (appended at the end of the file; the route
    table entry is repointed). spec: {"steps": [{"do": "grind" | "wallride" | "land" |
    "jump" | "boost_jump" (jump while boosting) | "graffiti" (a tag finished), "seconds": s | "amount": a, "boxes": [box spec, ...],
    "fail": [box spec, ...]}, ...]}. A final "complete" step is added."""
    off, cnt = struct.unpack_from("<2I", data, ROUTE_DIR)
    if not 0 <= index < cnt:
        raise ValueError(f"this level has {cnt} route(s); no route {index}")
    steps = []
    for st in spec["steps"]:
        with_amount, with_seconds = STATE_STEP[st["do"]]
        t = with_amount if "amount" in st and st["do"] in ("grind", "wallride") else with_seconds
        if not st.get("boxes"):
            raise ValueError("a route step needs \"boxes\" (where it has to happen)")
        a = append(data, b"".join(box_from_spec(b) for b in st["boxes"]))
        fail = st.get("fail", [])
        b = append(data, b"".join(box_from_spec(x) for x in fail)) if fail else a
        steps.append(struct.pack("<IffIIIII", t, st.get("amount", 0.0), st.get("seconds", 0.0), 0,
                                 a, len(st["boxes"]), b, len(fail)))
    steps.append(struct.pack("<IffIIIII", 9, 0, 0, 0, 0, 0, 0, 0))
    lo = append(data, b"".join(steps))
    struct.pack_into("<2I", data, off + 8 * index, lo, len(steps))
    return lo


def step_text(s):
    extra = (f" amount {s['amount']:g}" if s["type"] in (0, 2) else
             f" {s['seconds']:g} s" if s["type"] in (1, 3) else "")
    where = " ".join("[" + ", ".join(f"{v:.0f}" for v in box_centre(b)) + "]" for b in s["A"][:3])
    more = f" (+{len(s['A']) - 3})" if len(s["A"]) > 3 else ""
    return (f"{STEP_NAMES.get(s['type'], '?')}{extra}" + (f" in {len(s['A'])} box(es) {where}{more}" if s["A"] else "")
            + (f"; fails in {len(s['B'])} box(es)" if s["B"] else ""))


# ---------- guide areas (header +196): an arrow while inside a box ----------

GUIDE_DIR, GUIDE_SIZE = 196, 160
# kind -> blue label text (user, DG12 label catalogue); 23 = no arrow
GUIDE_LABELS = (
    "Shibuya Terminal", "Chuo Street", "Dogenzaka Hill", "Hikage Street", "Rokkaku-dai Heights",
    "Tokyo Underground Sewage Facility", "Kibogaoka Hill", "The Bottom Point of Sewage Facility",
    "The Fortified Residential Zone", "99th Street", "Sky Dinosaurian Square",
    "The Future Site of Rokkaku Expo Stadium", "Highway Zero",
    "The Skyscraper District and Pharaoh Park", "", "The Site of Tokyo Line",
    "Shibuya Terminal (2)", "Showa Park", "Raden Park", "Tsuzura Park", "Regulatory District",
    "Secondary Stadium of Rokkaku Expo", "Garage")


def guide_kind(spec):
    """A guide spec's kind: "kind" (0-23) or "label" (text from GUIDE_LABELS, any case;
    "" or "blank" = kind 14, the arrow without text)."""
    if "label" not in spec:
        return spec.get("kind", 22)
    want = spec["label"].lower()
    want = "" if want == "blank" else want
    for k, t in enumerate(GUIDE_LABELS):
        if t.lower() == want or (want and t.lower().startswith(want)):
            return k
    raise ValueError(f"unknown guide label {spec['label']!r}; known: {', '.join(t or 'blank' for t in GUIDE_LABELS)}")
SPAWN_GUIDE = 114  # action node: register guide area args[0] (115 removes it)


def guides(data):
    """[(offset, box dict, target (x, y, z), kind)] of the mission's guide areas: a
    144-byte box (as route boxes), a point and a u32 kind. While the player is inside
    the box the game shows a 3D arrow pointing at the point and a blue box naming a place
    (vanilla: level exits, "Garage", "Shibuya Terminal"; player code 0x80db2, tracker
    [player+0x394] from manager 0x1ebaa8); kind < 23 = the label (GUIDE_LABELS, DG12),
    23 = no arrow. Confirmed with added areas (DG11). Registered by type-114 nodes."""
    off, cnt = struct.unpack_from("<2I", data, GUIDE_DIR)
    out = []
    for k in range(cnt):
        o = off + GUIDE_SIZE * k
        out.append((o, read_box(data, o), struct.unpack_from("<3f", data, o + BOX_SIZE),
                    struct.unpack_from("<I", data, o + BOX_SIZE + 12)[0]))
    return out


def add_guides(data, specs):
    """Append guide areas ({"box": box spec, "target": [x, y, z], "kind": 22 or "label":
    "Garage"}) and a
    type-114 node for each (copy of the level's last one, no inputs = at level load)."""
    from events import grow_block, nodes
    recs = [box_from_spec(g["box"]) + struct.pack("<3fI", *g["target"][:3], guide_kind(g)) for g in specs]
    first = grow_block(data, GUIDE_DIR, GUIDE_SIZE, recs)
    last = max((n for n in nodes(data) if n["type"] == SPAWN_GUIDE), key=lambda n: n["index"])
    new = []
    for k in range(len(specs)):
        rec = bytearray(data[last["offset"]:last["offset"] + 84])
        struct.pack_into("<i", rec, 20, first + k)
        new.append(bytes(rec))
    grow_block(data, last["block"], 84, new, at=last["index"] + 1)
    return first
