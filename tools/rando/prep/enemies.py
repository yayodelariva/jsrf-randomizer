"""Build time: the Chuo tank / car fight, the spotlight fights, the Kibo helicopters, the squads' rings."""
import math
import os
import struct

from rando.settings import LOAD_DIR, ROOT
from rando.rng import f32

ARMY = "0231"   # (Enemy fights: the Chuo Street tank fight, Chapter 2; user)
ARMY_MARKS = os.path.join(ROOT, "layouts", "marks", "chuo_0231_army_tanks.txt")
ARMY_TANKS = 12   # (the vanilla tanks + the user's spots)
ARMY_CAR_SRC = "0717"   # (Chuo Tanks' cars (user, 2026-12-07): the golden rhino cars of Ch7 Chuo Street's 0717, same stage)
ARMY_CARS = 6     # (0717's 4 car loops, kind 9 Benz, + a 2nd car on its 2 longest loops, half a loop behind (user, 2026-12-08: 1-6 cars))
ARMY_N = ARMY_TANKS + ARMY_CARS   # (rando.c ARMY_N: the pool, tanks first)
ARMY_SLOTS = 24   # (the group list copy's slots: the pool + the barricades)
BENZ = 9          # (the cars' enemy file, Media/Enemy/Benz; loaded only when a car is drawn)
ARMY_PATH = 120.0   # (a new tank's patrol: its spot and one point this far away; vanilla's 20-157)


def army_path(col, p, deg):
    """The second point of a new tank's 2-point patrol: the first direction from the mark's facing (then 22.5 degrees
    either way in turn) where ARMY_PATH (else 90, 60) is clear of walls 15 and 40 above the floor and ends on floor
    within 5 of the start's height (flat, as vanilla's 6 paths)."""
    for k in (0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6, -6, 7, -7, 8):
        a = math.radians(deg + 22.5 * k)
        for ln in (ARMY_PATH, 90.0, 60.0):
            q = (p[0] + math.sin(a) * ln, p[1], p[2] + math.cos(a) * ln)
            ok = True
            for h in (15, 40):
                o = (p[0], p[1] + h, p[2])
                dr = ((q[0] - p[0]) / ln, 0.0, (q[2] - p[2]) / ln)
                if col.raycast(o, dr, ln + 30) is not None:
                    ok = False
            g = col.raycast((q[0], q[1] + 30, q[2]), (0, -1, 0), 120)
            if ok and g is not None and abs(30 - g[0]) < 5:
                return (q[0], q[1] + 30 - g[0], q[2]), ln
    raise ValueError(f"no patrol room at {p}")


def army_prep(t, read):
    """Enemy fights (user): Chuo Street's tank fight (0231 group 0 = the 6 tanks (kind 8, mode 0: a 48-byte territory
    block (relative: the vanilla blocks worked moved to Dogenzaka, EN3), 2 path records (x, y, z, 0, the segment's
    length, 0)) + the barricades (entry 7)). The build adds a tank entry at each of the user's marks (ARMY_MARKS: the
    nearest vanilla tank's block, a patrol from army_path), 0717's 4 golden rhino cars (kind 9: its area blocks and
    loops as they are, same stage; its 2 longest loops twice, the copy half a loop on), a free load slot (the Benz file when a car is drawn; made by bosses.prep with its own), and moves group 0's list to
    a 24-slot copy (vanilla contents, so the file alone plays vanilla); rando.c mission_army writes 1-12 tanks or 1-6 cars
    (12 tanks or 6 cars) + the barricades."""
    from events import append, grow_block
    from level_doc import stage_file
    from tagmove import Collision
    import fights as F
    d = bytearray(t["rooms"].get(ARMY) or read(ARMY))
    col = Collision(stage_file(F.stage_of(d)))
    es = F.entries(d)
    van = [e for e in es if e["kind"] == 8]
    gl, gn = struct.unpack_from("<2I", d, struct.unpack_from("<I", d, 92)[0])
    keep = [i for i in struct.unpack_from(f"<{gn}I", d, gl) if i not in [e["index"] for e in van]]
    new = []
    for line in open(ARMY_MARKS):
        if line.strip() and not line.startswith("#"):
            _, _, x, y, z, a = line.split()
            p = (float(x), float(y), float(z))
            g = col.raycast((p[0], p[1] + 30, p[2]), (0, -1, 0), 120)
            p = (p[0], p[1] + 30 - g[0], p[2])
            q, ln = army_path(col, p, float(a))
            near = min(van, key=lambda e: math.dist(p, struct.unpack_from("<3f", d, e["list"])))
            area = append(d, bytes(d[near["area"]:near["area"] + 48]))
            recs = append(d, struct.pack("<3fifi", *map(f32, p), 0, f32(ln), 0) + struct.pack("<3fifi", *map(f32, q), 0, f32(ln), 0))
            new.append(struct.pack("<5I", 8, 0, area, 2, recs))
    src = read(ARMY_CAR_SRC)
    assert F.stage_of(src) == F.stage_of(d)
    cars = [e for e in F.entries(src) if e["kind"] == BENZ]
    twice = sorted(cars, key=lambda e: -e["count"])[:ARMY_CARS - len(cars)]   # (the longest loops get a 2nd car)
    for e, rot in [(e, 0) for e in cars] + [(e, e["count"] // 2) for e in twice]:
        area = append(d, bytes(src[e["area"]:e["area"] + F.AREA]))
        loop = bytes(src[e["list"]:e["list"] + 24 * e["count"]])
        recs = append(d, loop[24 * rot:] + loop[:24 * rot])   # (the 2nd car starts half a loop on)
        new.append(struct.pack("<5I", BENZ, e["mode"], area, e["count"], recs))
    first = grow_block(d, 76, 20, new)
    tanks = [e["index"] for e in van] + list(range(first, first + len(new)))
    assert len(tanks) == ARMY_N and len(keep) <= 4 and ARMY_N + len(keep) <= ARMY_SLOTS
    lst = append(d, struct.pack(f"<{gn}I", *struct.unpack_from(f"<{gn}I", d, gl)) + bytes(4 * (ARMY_SLOTS - gn)))
    struct.pack_into("<I", d, struct.unpack_from("<I", d, 92)[0], lst)
    t["army"] = {"mission": int(ARMY), "group": 0, "list": lst, "count": gn, "tanks": tanks, "keep": keep,
                 "load_slots": 1}   # (the Benz file's free slot after the load list: bosses.prep makes it, with its own)
    t["rooms"][ARMY] = bytes(d)


SPOT = "0251"   # (99th Spotlights: 99th Street's spotlight fight, Chapter 2; user, 2026-11-13)
SPOT_MARKS = os.path.join(ROOT, "layouts", "marks", "99th_0251_spotlights.txt")
SPOT_SIDES = ((1, "light side (west)"), (0, "dark side (east)"))   # (the fight's groups: 1 = wave 2, 5 lights; 0 = wave 1, 4)
SPOT_N = 12       # (rando.c SPOT_N: a side's lights at most)
SPOT_SWEEP = ((0, 160), (60, 220), (120, 120), (180, 250), (240, 180), (300, 140))   # (a new light's sweep points: angle, distance; vanilla 5-8 points within ~300)


def spot_sweep(col, p):
    """A new light's sweep points: per SPOT_SWEEP direction the floor (a roof or the street) under the point that far
    away (else nearer), cast down from 20 above the light's height (the beam sweeps at or below the light)."""
    out = []
    for deg, ln in SPOT_SWEEP:
        a = math.radians(deg + 15)
        for k in (1.0, 0.7, 0.45):
            q = (p[0] + math.sin(a) * ln * k, p[1] + 20, p[2] + math.cos(a) * ln * k)
            g = col.raycast(q, (0, -1, 0), 600)
            if g is not None:
                out.append((q[0], q[1] - g[0], q[2]))
                break
    assert len(out) >= 4, p
    return out


def spot_prep(t, read):
    """99th Spotlights (user, 2026-11-13): 99th Street's Chapter 2 fight (0251) has a light entry in each of its first
    two waves (group 0: entry 11, 4 lights (mode 0, a territory block), the east, "dark side"; group 1: entry 12, 5
    lights (mode 5), the west, "light side") + a barricade entry. Kind 16 records (32 bytes: x y z, rotation x y z,
    n, the offset of n sweep points (12 bytes), enemies.md). The build gives each light an entry of its own (the vanilla
    entry keeps its first record, a new entry per other record: the loader relocates each record's +0x1c once), adds a
    light at each of the user's marks (SPOT_MARKS, by side: x < 0 west; on a floor within 10 under the mark, the side's mode
    and a copy of its block, sweep points from spot_sweep) and moves each group's list to a 16-slot copy (vanilla
    contents, so the file alone plays vanilla); rando.c mission_spot writes 1-9 (west) / 1-8 (east) lights + the
    barricades."""
    from events import append, grow_block
    from level_doc import stage_file
    from tagmove import Collision
    import fights as F
    d = bytearray(t["rooms"].get(SPOT) or read(SPOT))
    col = Collision(stage_file(F.stage_of(d)))
    marks = {0: [], 1: []}
    for line in open(SPOT_MARKS):
        if line.strip() and not line.startswith("#"):
            _, _, x, y, z, _ = line.split()
            p = (float(x), float(y), float(z))
            g = col.raycast((p[0], p[1] + 30, p[2]), (0, -1, 0), 40)   # (a floor within 10 under the mark, else the mark's height)
            marks[1 if p[0] < 0 else 0].append((p[0], p[1] + 30 - g[0], p[2]) if g else p)
    t["spot"] = []
    for g, _ in SPOT_SIDES:
        es = F.entries(d)
        go = struct.unpack_from("<I", d, 92)[0] + 8 * g
        gl, gn = struct.unpack_from("<2I", d, go)
        members = list(struct.unpack_from(f"<{gn}I", d, gl))
        le = next(es[i] for i in members if es[i]["kind"] == 16)
        keep = [i for i in members if i != le["index"]]
        struct.pack_into("<I", d, struct.unpack_from("<I", d, 76)[0] + 20 * le["index"] + 12, 1)
        new = [struct.pack("<5I", 16, le["mode"], le["area"] and append(d, bytes(d[le["area"]:le["area"] + F.AREA])), 1, le["list"] + 32 * i)
               for i in range(1, le["count"])]
        for p in marks[g]:
            pts = spot_sweep(col, p)
            cx, cz = sum(q[0] for q in pts) / len(pts), sum(q[2] for q in pts) / len(pts)
            yaw = int(round(math.degrees(math.atan2(cx - p[0], cz - p[2])) * 65536 / 360))
            po = append(d, b"".join(struct.pack("<3f", *map(f32, q)) for q in pts))
            rec = append(d, struct.pack("<3f3i2I", *map(f32, p), 0, yaw, 0, len(pts), po))
            new.append(struct.pack("<5I", 16, le["mode"], le["area"] and append(d, bytes(d[le["area"]:le["area"] + F.AREA])), 1, rec))
        first = grow_block(d, 76, 20, new)
        lights = [le["index"]] + list(range(first, first + len(new)))
        assert len(lights) <= SPOT_N and len(keep) <= 4
        van = [le["index"]] + list(range(first, first + le["count"] - 1)) + keep
        lst = append(d, struct.pack(f"<{len(van)}I", *van) + bytes(4 * (16 - len(van))))
        struct.pack_into("<2I", d, go, lst, len(van))
        t["spot"].append({"mission": int(SPOT), "group": g, "list": lst, "count": len(van), "lights": lights,
                          "keep": keep, "vanilla": le["count"]})
    t["rooms"][SPOT] = bytes(d)


KIBO = "0461"   # (Kibo Helicopters (user, 2026-12-10): Kibogaoka Hill's Chapter 4 helicopter fight)
KIBO_VANILLA = 4   # (its 4 helis, one a group (wave); 0460 switches on all 4 waves' signals: they spawn together)
KIBO_SPOTS = ((1515.4, -106.0, 919.3, 338.0), (993.5, -165.4, 1322.0, 254.8), (-104.4, -203.3, 1042.3, 299.6),
              (-1452.2, -384.0, 585.8, 250.9), (-3321.5, 704.3, 643.4, 205.7), (-791.3, 643.3, -88.4, 38.4))   # (the user's
# spots, x y z + the way a heli's path runs from it (degrees, (sin, cos) on (x, z)); the heights as given: user, "already the perfect spots")
KIBO_N = 12        # (rando.c KIBO_N: spots at most)
KIBO_JET_FILE = 7  # (the jets' enemy file, bosses.PICK_FILE)
HELR_MARK = 0x524c4548   # ("HELR": rando.c rando_heli_path: this heli's path turned by point 1's +16 / +20 (cos, sin) round point 1's


# xyz (the vanilla path's point 0) and moved onto point 0's xyz (the spot))


def kibo_prep(t, cur, read):
    """Kibo Helicopters (user, 2026-12-10): 0461's 4 helis (entries 0-3, group g = entry g, each wave spawned at the
    mission's start) and the user's KIBO_SPOTS make a pool of spots; each spot gets a heli entry (vanilla's own on
    theirs; on a new one heli path i % 4 (point 0 +0xc), turned to the spot's angle and moved onto it, HELR_MARK, its
    area box turned the same way) and a jet entry (kind 7, mode 5, one point: the spot; a vanilla spot: its point 0).
    Each wave's group list moves to a 4-slot copy (vanilla contents). rando.c mission_kibo: 1-all spots, each a heli or
    a jet, round robin over the 4 waves; an empty wave's spawn never fires, the win waits on the used waves (node
    380 type 32's inputs, in wave order), the jets' file goes in the free load slot."""
    from events import append, grow_block, nodes
    import fights as F
    d = bytearray(cur(KIBO))
    es = F.entries(d)
    helis = [e for e in es if e["kind"] == 6]
    assert [e["index"] for e in helis] == list(range(KIBO_VANILLA))
    van = []
    for e in helis:
        p0, p1 = struct.unpack_from("<6f", d, e["list"]), struct.unpack_from("<6f", d, e["list"] + 24)
        van.append((p0, p1, bytes(d[e["area"]:e["area"] + F.AREA])))
    by_path = {int(p0[3]): (p0, p1, area) for p0, p1, area in van}
    spots = [p0[:3] for p0, _, _ in van]
    new, heli_k, jet_k = [], [], []
    for i, (x, y, z, ang) in enumerate(KIBO_SPOTS):
        n = i % 4
        p0, p1, area = by_path[n]
        th = math.radians(ang - math.degrees(math.atan2(p1[0] - p0[0], p1[2] - p0[2])))
        c, sn = math.cos(th), math.sin(th)
        def tr(q):
            dx, dz = q[0] - p0[0], q[2] - p0[2]
            return (x + dx * c + dz * sn, y + q[1] - p0[1], z + dz * c - dx * sn)
        a = struct.unpack_from("<12f", area)
        xs, ys, zs = zip(*[tr((a[3 * k], a[3 * k + 1], a[3 * k + 2])) for k in range(4)] +
                         [tr((a[3 * k], a[3 * k + 1], a[3 * (3 - k) + 2])) for k in range(4)])
        x0, x1, y0, y1, z0, z1 = min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)
        box = bytearray(area)
        struct.pack_into("<12f", box, 0, x0, y0, z0, x0, y0, z1, x1, y1, z0, x1, y1, z1)   # (0461's corner order)
        rec = struct.pack("<3fffI", f32(x), f32(y), f32(z), float(n), p0[4], HELR_MARK)
        rec += struct.pack("<3ffff", *map(f32, p0[:3]), float(n), f32(c), f32(sn))
        heli_k.append(len(new))
        new.append(struct.pack("<5I", 6, helis[n]["mode"], append(d, bytes(box)), 2, append(d, rec)))
        spots.append((x, y, z))
    for p in spots:
        jet_k.append(len(new))
        new.append(struct.pack("<5I", 7, 5, 0, 1, append(d, struct.pack("<3f3i", *map(f32, p), 0, 0, 0))))
    first = grow_block(d, 76, 20, new)
    heli = list(range(KIBO_VANILLA)) + [first + k for k in heli_k]
    jet = [first + k for k in jet_k]
    go = struct.unpack_from("<I", d, 92)[0]
    lists = []
    for g in range(KIBO_VANILLA):
        gl, gn = struct.unpack_from("<2I", d, go + 8 * g)
        assert (gn, struct.unpack_from("<I", d, gl)[0]) == (1, g)
        lst = append(d, struct.pack("<4I", g, 0, 0, 0))
        struct.pack_into("<2I", d, go + 8 * g, lst, 1)
        lists.append(lst)
    nd = nodes(d)
    spawn = []
    for g in range(KIBO_VANILLA):
        s_ = next(n for n in nd if n["block"] == 372 and n["type"] == 162 and n["args"][:2] == [g, 1])
        assert len(s_["A"]) == 2 and not s_["A"][1] & 0x80000
        spawn.append(s_["offset"])
    fin = [n for n in nd if n["block"] == 380 and n["type"] == 32]
    assert len(fin) == 1 and len(fin[0]["A"]) == KIBO_VANILLA
    off, cnt = struct.unpack_from("<2I", d, LOAD_DIR)
    if d[off + 32 * cnt:off + 32 * (cnt + 1)] != bytes(32):   # (a free load slot for the jets' file)
        grow_block(d, LOAD_DIR, 32, [bytes(32)], at=cnt)
        struct.pack_into("<I", d, LOAD_DIR + 4, cnt)
    assert len(spots) <= KIBO_N
    t["kibo"] = {"mission": int(KIBO), "spots": spots, "lists": lists, "spawn": spawn, "final": fin[0]["offset"],
                 "heli": heli, "jet": jet}
    t["rooms"][KIBO] = bytes(d)


FOOT = (0, 3, 4, 5, 24, 25)
FOOT_POOL = FOOT + (1,)   # + Hayashi (user: worth a whole squad): one path point at the unit's spot
RING = 25.0


def ring(size, q):
    """A gun unit's record q of size: its x / z offset on the ring (as floats)."""
    import math
    if size < 1 or q >= size:
        return 0.0, 0.0
    r = RING if size > 1 else 0.0
    a = 2 * math.pi * q / size
    return f32(r * math.sin(a)), f32(r * math.cos(a))
