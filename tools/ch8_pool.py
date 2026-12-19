#!/usr/bin/env python3
"""The Zero Beat fight's boss pool (Chapter 8 Custom, 0812; user 2026-11-30): Zero Beat stays (randomized as other
characters), the extra enemies become one pick of a pool. This module holds the pool, its memory budget and the
entries' builders; the fight bench (test spec "fight_bench", rando.c fight_bench) measures each pick in game.

Memory [V data]: an enemy file costs its .bin + .dat in RAM (IG78: Hayashi's 157 + 415 KB = the 571 KB measured).
Files per boss [V code: every fn_25700(5, n) call in the XBE]: Arm 11, Fire 10, Robo 12, Tank 8, Akumu 19 (fn_ce9d0 /
fn_d01a0 / fn_d0680); Effect 18 by Arm, Fire and the shared enemy code (fn_c51d0); Barricad 17 only by the barricade
(kind 17, fn_d5e60) and police-bus (kind 26, fn_db3e0) props, so no boss needs it, though Chapter 8 Custom has loaded it
since IG77 (927 KB). Tank needs neither Keikan nor Hayashi (fights.KIND_FILES lists 0231's loads).

Baseline [V by test, Xbox]: IG93, the current set (Arm, Fire, two drones; files 11 10 12 17 18), stress seed: entry
cutscene low 2208 KB, fight low 880 KB. IG78 at an entry low of 860 lost building textures.

Usage:
  ch8_pool.py budget      every pick's files, KB and the predicted lows against IG93's measured ones
"""
import math
import os
import struct
import sys
from types import SimpleNamespace

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
ENEMY_DIR = os.path.join(ROOT, "extracted", "Media", "Enemy")
STAGE42 = os.path.join(ROOT, "extracted", "Media", "Stage", "Custom", "stg42_.bin")
FILE_NAMES = {0: "Keikan", 1: "Hayashi", 4: "Armed", 6: "Heli", 7: "Harrier", 8: "Tank", 9: "Benz", 10: "Fire", 11: "Arm", 12: "Robo", 17: "Barricad", 18: "Effect",
              19: "Akumu"}

# (the measured baseline: IG93's set and its lows on the Xbox, stress seed)
BASE_FILES = (11, 10, 12, 17, 18)
BASE_ENTRY_LOW, BASE_FIGHT_LOW = 2208, 880
LOST_TEXTURES = 860   # (IG78: an entry low this far down lost building textures)
SAFE_ENTRY = 1200     # (a predicted entry low under this: "probe", measure before trusting)

# the picks: (name shown in the bench (<= 11 chars), entry keys, enemy files, the spoiler log's words (<= 47)). FB12 (user
# 2026-12-15): the 26 setups of the list the user evaluated, in its order (the bench's "n/25" = the list's number), without
# 26, eight Noise Tanks + the claw guy (user 2026-12-15: "every fight i tried worked correctly, remove the ones that
# include noise tanks"). Both Zero Beats (or their stand-ins) are in every one. Since FB13 the seed picks one for Chapter 8
# Custom (rando.c ch8_pick, rando_ingame.py ch8_pick); adding / removing / moving one changes every seed's pick
TANKS = ("tank0", "tank1", "tank2", "tank3")
POOL = (
    ("claw", ("arm",), (11, 18), "the claw guy"),
    ("claw+fire", ("arm", "fire"), (11, 10, 18), "the claw guy + the flame chick"),
    ("4tank", TANKS, (8, 18), "4 tanks"),
    ("4tank+claw", (*TANKS, "arm"), (8, 11, 18), "4 tanks + the claw guy"),
    ("2heli", ("heli0", "heli1"), (6, 18), "2 helicopters"),
    ("2car", ("car0", "car1"), (9, 18), "2 golden rhino cars"),
    ("akumu", ("akumu",), (19, 18), "Akumu"),
    ("2jet", ("jet0", "jet1"), (7, 18), "2 jets"),
    ("today", ("arm", "fire", "drone1", "drone2"), (11, 10, 12, 18), "the claw guy, the flame chick, 2 Terror Drones"),   # (the fixed set until v0.9)
    ("haya+claw", ("hayashi", "arm"), (1, 11, 18), "Hayashi + the claw guy"),
    ("haya+fire", ("hayashi", "fire"), (1, 10, 18), "Hayashi + the flame chick"),
    ("haya+cl+fi", ("hayashi", "arm", "fire"), (1, 11, 10, 18), "Hayashi, the claw guy, the flame chick"),
    ("fire+drone", ("fire", "drone1"), (10, 12, 18), "the flame chick + a Terror Drone"),
    ("akumu+haya", ("akumu", "hayashi"), (19, 1, 18), "Akumu + Hayashi"),
    ("2fire", ("fire", "fire2"), (10, 18), "2 flame chicks"),
    ("haya+2tank", ("hayashi", "tank1", "tank2"), (1, 8, 18), "Hayashi + 2 tanks"),
    ("4tank+2heli", (*TANKS, "heli0", "heli1"), (8, 6, 18), "4 tanks + 2 helicopters"),
    ("claw+2heli", ("arm", "heli0", "heli1"), (11, 6, 18), "the claw guy + 2 helicopters"),
    ("fire+2car", ("fire", "car0", "car1"), (10, 9, 18), "the flame chick + 2 golden rhino cars"),
    ("jet+heli", ("jet1", "heli0"), (7, 6, 18), "a jet + a helicopter"),
    ("jet+2tank", ("jet0", "tank1", "tank2"), (7, 8, 18), "a jet + 2 tanks"),
    ("2tank+drone", ("tank2", "tank3", "drone1"), (8, 12, 18), "2 tanks + a Terror Drone"),   # (tanks 0 / 1 stand on the drones' first points)
    ("akumu+2tank", ("akumu", "tank1", "tank2"), (19, 8, 18), "Akumu + 2 tanks"),
    ("haya+6cop", ("hayashi", "cops1", "cops2"), (1, 0, 18), "Hayashi + 6 cops"),
    ("4swat+2tank", ("armed1", "armed2", "tank1", "tank2"), (4, 8, 18), "4 SWAT cops + 2 tanks"),
)
DRONE_PICK = 8   # ("today": the drone lab's set, rando.c FB_DRONES)
assert POOL[DRONE_PICK][0] == "today"
AIR_N = 8   # (FB15: the jets' spots, AIR_SPOTS; "jet0" / "jet1" in POOL = a jet, its spot picked at the read)
KEYS = ("arm", "fire", "drone1", "drone2", "tank0", "tank1", "tank2", "tank3", "akumu",
        *(f"jet{i}" for i in range(AIR_N)), "heli0", "heli1", "car0", "car1",
        "fire2", "hayashi", "cops1", "cops2", "armed1", "armed2")
MAX_FILES = max(len(p[2]) for p in POOL)
MAX_ENTS = max(len(p[1]) for p in POOL)

# Tanks: 2-point patrols (kind 8, mode 0, 0231's territory block), at 4 of the user's 0812 ground marks; the second point
# from army_path (tools/rando/) on stage 42's collision, facing the fight's middle
TANK_SPOTS = ((926.0, -2.0, -394.0), (565.0, -2.0, 40.0), (215.0, 0.0, -819.0), (523.0, -2.0, -635.0))
FIGHT_MIDDLE = (600.0, -2.0, -400.0)
# Akumu: one point (0890's record: x y z + 0); he chases a player above his height - 15 (fn_ced90),
# else goes home; his leash patched to AKUMU_RADIUS around it (fights.xbe_patches, EN7b ✔ 400 in Chuo)
AKUMU_AT = (600.0, -2.0, -400.0)   # (FB3: at the floor; FB2 had y 10 = 12 above it and his spawned units walked in the air, user)
AKUMU_RADIUS = 450


def file_kb(n):
    name = FILE_NAMES[n]
    return sum(os.path.getsize(os.path.join(ENEMY_DIR, f"{name}.{x}")) for x in ("bin", "dat")) // 1024


def files_kb(files):
    return sum(file_kb(n) for n in set(files))


def budget(pick):
    """(KB, KB more than IG93's set, the predicted entry and fight lows, verdict)."""
    kb = files_kb(pick[2])
    delta = kb - files_kb(BASE_FILES)
    entry, fight = BASE_ENTRY_LOW - delta, BASE_FIGHT_LOW - delta
    verdict = "ok" if delta <= 0 else "probe" if entry >= SAFE_ENTRY else "over"
    return kb, delta, entry, fight, verdict


def report():
    print(f"baseline (IG93, Xbox, stress seed): files {' '.join(FILE_NAMES[n] for n in BASE_FILES)} = "
          f"{files_kb(BASE_FILES)} KB, entry low {BASE_ENTRY_LOW}, fight low {BASE_FIGHT_LOW}")
    print(f"{'#':>2} {'pick':12} {'files':34} {'KB':>5} {'vs IG93':>8} {'entry':>6} {'fight':>6}  verdict")
    for i, p in enumerate(POOL):
        kb, delta, entry, fight, v = budget(p)
        print(f"{i:>2} {p[0]:12} {' '.join(FILE_NAMES[n] for n in p[2]):34} {kb:>5} {delta:>+8} {entry:>6} {fight:>6}  {v}")
    print("(predicted = IG93's measured low minus the extra files; per-enemy objects and effects aren't in it: "
          "the fight bench measures them)")


def tank_entries(d, read, append, a=None):
    """The 4 tank entries (20 bytes each) for 0812 (d: its bytearray)."""
    a = a or MAIN
    import fights as F
    from rando.prep.enemies import army_path
    from rando.rng import f32
    from tagmove import Collision
    col = Collision(a.stage)
    src = read("0231")
    area = next(bytes(src[e["area"]:e["area"] + F.AREA]) for e in F.entries(src) if e["kind"] == 8)
    out = []
    for p in a.tanks:
        g = col.raycast((p[0], p[1] + 30, p[2]), (0, -1, 0), 120)
        p = (p[0], p[1] + 30 - g[0], p[2])
        deg = math.degrees(math.atan2(a.middle[0] - p[0], a.middle[2] - p[2]))
        q, ln = army_path(col, p, deg)
        recs = struct.pack("<3fifi", *map(f32, p), 0, f32(ln), 0) + struct.pack("<3fifi", *map(f32, q), 0, f32(ln), 0)
        out.append(struct.pack("<5I", 8, 0, append(d, area), 2, append(d, recs)))
    return out


def akumu_entry(d, read, append, a=None):
    a = a or MAIN
    import fights as F
    src = read("0890")
    e = next(e for e in F.entries(src) if e["kind"] == 19)
    rec = bytearray(src[e["list"]:e["list"] + 16])
    struct.pack_into("<3f", rec, 0, *a.akumu)
    return struct.pack("<5I", 19, e["mode"], 0, 1, append(d, bytes(rec)))


# FB5 (user 2026-12-01: "make the other enemies usable as well (jets, hellicopters, golden rhino cars)"), [V code]:
# * Jets (kind 7, 0751): mode 5, one 24-byte point each (x, y, z, 0, 0, 0); EN4l: +30 over the ground = reachable.
# * Helicopter (kind 6, 0461): spawn fn_e0a20: count > 1 -> state 4 = one of 4 flight paths baked into the Heli file
#   (picked by point 0's +0xc float 0-3), all in Kibogaoka's coordinates: why it never showed elsewhere (EN6d / EN6g);
#   count 1 -> state 5 (fn_e18d0) = hover, aim only: FB5 ✘ never attacked (the attack is a swoop along the baked paths).
#   FB6: 2 points (the path branch), point 0 marked, point 1 = the shift; rando.c rando_heli_path moves every path
#   sample (5 calls) by it. Its 48-byte area = a box (4 corners): rewritten around the arena.
# * Cars (kind 9, Benz, 0717): a closed loop of 24-byte points (x, y, z, 0, distance to the next (float), 0) at road
#   height; 0717's area block kept (as the tanks keep 0231's). EN3: hitting one crashed (cause unknown: the debug
#   build's crash log, T:\CRASH.TXT, will say where). The loop: CAR_RING, searched on stage 42's collision (flat floor
#   y -2 at all 8 points, nothing in the way between them at +15).
# FB15 (user 2026-12-16): the user's 8 spots, in pairs (1 + 2, 3 + 4, 5 + 6, 7 + 8; then both of 1 + 2, 5 + 6, 7 + 8 at the lower
# one's height: 1 was 259.9, 6 118.3, 7 153; 5 at 6's x, was 474.9; FB19: 1-6 15 higher, the curves between them too, 7.5 to / from 7 + 8). Jets: one of a pair each, a lone one any of the 8
# (rando.c ch8_air, stream (seed, F_CH8, 2); the bench: the next ones at each load).
AIR_SPOTS = ((493.5, 165.4, 341.3), (274.4, 165.4, 326.3), (502.9, 109.0, -218.8), (521.3, 116.9, -102.9),
             (421.6, 100.9, -751.7), (421.6, 100.9, -950.9), (905.7, 131.7, -790.9), (894.6, 131.7, -492.3))
# FB16 (user 2026-12-16: "the hellicopters should use these coords to cycle arounf shibuya terminal not as different static points
# per seed"): a helicopter goes round the pairs in order for ever, two together: the first on ROUTES[0], the second on ROUTES[1], each
# at its own spot of the pair. Per leg (spot 1-8, the two control points of the cubic curve to the next). FB21 (user: the routes
# "look scuffed ... all the buildings"): the curves with the least turning that stay 30 or more from stage 42's collision (its
# triangles, all round; 25 near spot 3, whose own wall is 26 away) and 110 or more from the other helicopter in step, climbing
# where that helps. A lone one beside a jet takes the route without the jet's spot. rando.c heli_circuit / rando_heli_hover (HELC_MARK)
ROUTES = (((1, (502.8, 124.2, 193.2), (512.0, 158.1, 45.2)), (4, (333.9, 161.6, -295.5), (403.4, 181.2, -527.5)),
           (5, (579.3, 111.2, -665.2), (736.9, 121.4, -578.8)), (8, (690.6, 267.9, -248.3), (603.8, 154.2, 52.2))),
          ((2, (302.6, 121.6, 124.5), (402.8, 102.8, -47.2)), (3, (217.4, 181.3, -434.1), (345.3, 128.6, -695.4)),
           (6, (558.5, 86.2, -823.5), (703.5, 96.4, -720.8)), (7, (491.5, 167.9, -533.6), (213.2, 154.2, -199.6))))


def leg_frames(k):
    """Leg k's time, the same for both helicopters (in step): 1 s + the longer curve at 260 a second (vanilla's tracks: 164-309 mean)."""
    n = 0.0
    for rt in ROUTES:
        a, b, (c, d) = AIR_SPOTS[rt[k][0] - 1], AIR_SPOTS[rt[(k + 1) % len(rt)][0] - 1], rt[k][1:]
        q = [[(1 - t) ** 3 * a[j] + 3 * t * (1 - t) ** 2 * c[j] + 3 * t * t * (1 - t) * d[j] + t ** 3 * b[j] for j in range(3)]
             for t in (i / 40 for i in range(41))]
        n = max(n, sum(math.dist(x, y) for x, y in zip(q, q[1:])))
    return round(60 * (1 + n / 260))


AIR_PATH = 1         # (0461's baked path the game has in hand meanwhile; its samples are replaced)
HELC_MARK = 0x434c4548   # ("HELC")
JET_UP = 30.0        # (Raden Park's jets, over the deck)
HELI_PATHS = (0, 1)   # (0461's baked paths n (point 0's +0xc); 2 / 3 start ~350-450 up (no floor under them in Kibogaoka))
HELI_MARK = 0x494c4548   # ("HELI": rando.c rando_heli_path shifts this heli's path by point 1)
KIBO = os.path.join(ROOT, "extracted", "Media", "Stage", "stg22_.bin")
HELI_BOX = ((-300.0, -50.0, -1300.0), (1300.0, 700.0, 600.0))
CAR_RING = (450.0, -250.0, 400.0)   # (centre x, z, radius: 8 points)


def _floor(col, x, z):
    g = col.raycast((x, 300.0, z), (0, -1, 0), 600)
    return 300.0 - g[0]


def extra_entries(d, read, append, a=None):
    """FB5's entries in KEYS order after akumu: jet0-7 (AIR_SPOTS; Raden Park: its 2 spots over and over), heli0 heli1 (ROUTES; Raden Park: its 2 spots), car0 car1."""
    a = a or MAIN
    import fights as F
    from rando.rng import f32
    from tagmove import Collision
    col, kibo = Collision(a.stage), Collision(KIBO)
    out = []
    for x, y, z in a.air if a.air else [(x, _floor(col, x, z) + JET_UP, z) for x, z in a.jets] * (AIR_N // 2):
        rec = struct.pack("<3fiii", f32(x), f32(y), f32(z), 0, 0, 0)
        out.append(struct.pack("<5I", 7, 5, 0, 1, append(d, rec)))
    src = read("0461")
    area = bytearray(src[next(e["area"] for e in F.entries(src) if e["kind"] == 6):][:F.AREA])
    (x0, y0, z0), (x1, y1, z1) = a.heli_box
    struct.pack_into("<12f", area, 0, x0, y0, z0, x0, y0, z1, x1, y1, z0, x1, y1, z1)   # (0461's corner order)
    ar = append(d, bytes(area))
    for rt in ROUTES if a.air else ():   # (24-byte points: a spot (+16 its leg's frames), the curve's two control points, the next spot, ...)
        rec = b""
        for k, (i, c, e) in enumerate(rt):
            rec += struct.pack("<3fffI", *map(f32, a.air[i - 1]), float(AIR_PATH), float(leg_frames(k)), 0 if k else HELC_MARK)
            rec += struct.pack("<6f", *map(f32, c + e))
        out.append(struct.pack("<5I", 6, 0, ar, 2 * len(rt), append(d, rec)))
    for (x, z), n in [] if a.air else zip(a.helis, HELI_PATHS):   # (2 points: the baked path; point 1 = the shift, rando.c rando_heli_path)
        p0 = next(e for e in F.entries(src) if e["kind"] == 6 and
                  struct.unpack_from("<f", src, e["list"] + 12)[0] == float(n))
        vx, vy, vz, _, v = struct.unpack_from("<3fff", src, p0["list"])
        g = kibo.raycast((vx, vy + 50, vz), (0, -1, 0), 2000)   # (the ground under it, from just above: Kibogaoka's slope)
        up = g[0] - 50   # (its height over the ground there: heli 0 87, heli 1 57)
        t = (x - vx, (_floor(col, x, z) if a.heli_floor is None else a.heli_floor) + up - vy, z - vz)
        rec = struct.pack("<3ff", f32(vx + t[0]), f32(vy + t[1]), f32(vz + t[2]), float(n)) + struct.pack("<fI", v, HELI_MARK)
        rec += struct.pack("<3fffi", *map(f32, t), float(n), v, 0)
        out.append(struct.pack("<5I", 6, 0, ar, 2, append(d, rec)))
    src = read("0717")
    area = bytes(src[next(e["area"] for e in F.entries(src) if e["kind"] == 9):][:F.AREA])
    ar = append(d, area)
    ring = [(x, _floor(col, x, z), z) for x, z in a.cars]
    for start in (0, 4):   # (the second car starts across the loop)
        pts = ring[start:] + ring[:start]
        recs = b"".join(struct.pack("<3fifi", *map(f32, p), 0, f32(math.dist(p, pts[(i + 1) % len(pts)])), 0)
                        for i, p in enumerate(pts))
        out.append(struct.pack("<5I", 9, 0, ar, len(pts), append(d, recs)))
    return out


# FB12 (user 2026-12-15): Hayashi, cops, armed cops (SWAT), a second flame chick.
# * Hayashi, the cops and the SWAT squads stand still without a movement grid (FT1, EN6c): 0812 has none, so the bench adds
#   one box (one box worked in EN6c / BS1c, rows of boxes didn't): the arena's biggest rectangle with nothing standing in
#   it (a 20-unit scan of stage 42, heights 16-90; only 3-unit kerbs inside). Their territory = that box, bosses.territory.
GRID = ((360.0, -22.0, -740.0), (760.0, 198.0, -400.0))
HAYASHI_SPOT = (560.0, -570.0)
COP_SPOTS = ((450.0, -650.0), (670.0, -480.0))
ARMED_SPOTS = ((450.0, -480.0), (670.0, -650.0))
COP_SQUAD, ARMED_SQUAD = 3, 2
FIRE2 = ((240.0, -340.0), (320.0, -340.0), (320.0, -40.0), (240.0, -40.0))   # (the open floor north of her first route; aim points 80 away clear too)


MAIN = SimpleNamespace(
    stage=STAGE42, floor=-2.0, middle=FIGHT_MIDDLE, tanks=TANK_SPOTS, akumu=AKUMU_AT, air=AIR_SPOTS,
    heli_box=HELI_BOX, cars=[(CAR_RING[0] + CAR_RING[2] * math.cos(math.radians(t)), CAR_RING[1] + CAR_RING[2] * math.sin(math.radians(t)))
                             for t in range(0, 360, 45)],
    fire2=FIRE2, grid=GRID, hayashi=HAYASHI_SPOT, cops=COP_SPOTS, armed=ARMED_SPOTS)

# FB14 (user 2026-12-15: "a 3rd variation that spawns the towers, the zero beats and the bench enemies in a different smaller
# level"), test bench only: Raden Park (stage 51, the VS map of 2940; the Tag battles row's rivals skate it, TB3c). The fight is
# on its deck: y 160, ~520 x 500, one hole in the middle (x -100..90, z -70..130, down to y 0) where Gouji's tower stands
# (183 x 133, 417 tall, no collision of its own). The other VS levels are smaller steps (Showa, Tsuzura) or corridors (53, 54).
PARK_MAP, PARK_STAGE = "2940", os.path.join(ROOT, "extracted", "Media", "Stage", "stg51_.bin")
PARK_TOWER = (-5.0, 0.0, 0.0)
PARK_START = (0.0, 160.0, 160.0, 180.0)   # (the player, on the deck, facing the tower; the map's own start 0 is on the storey below)
PARK_ARM = ((185.0, 160.0, 190.0), (185.0, 160.0, 20.0), (185.0, 160.0, -120.0), (0.0, 160.0, -150.0), (-185.0, 160.0, -150.0),
            (-185.0, 160.0, 20.0), (-185.0, 160.0, 190.0), (0.0, 160.0, 200.0))
PARK_FIRE = ((185.0, 160.0, 175.0), (185.0, 160.0, 30.0), (185.0, 160.0, -110.0), (0.0, 160.0, -155.0), (-180.0, 160.0, -150.0))
PARK_DRONES = (((190.0, 160.0, -120.0), (190.0, 160.0, 40.0), (190.0, 160.0, 200.0), (165.0, 160.0, 60.0)),
               ((-190.0, 160.0, 180.0), (-190.0, 160.0, 20.0), (-190.0, 160.0, -160.0), (-190.0, 160.0, 180.0)))
PARK = SimpleNamespace(
    stage=PARK_STAGE, floor=160.0, middle=(0.0, 160.0, 20.0),
    tanks=((185.0, 160.0, -100.0), (185.0, 160.0, 190.0), (-185.0, 160.0, 170.0), (-185.0, 160.0, -160.0)),
    akumu=(110.0, 160.0, -140.0), air=None, jets=((190.0, 40.0), (-190.0, 40.0)),
    helis=((640.0, -50.0), (500.0, 110.0)), heli_floor=160.0,   # (the paths end ~755 / 558 west of these: over the deck)
    heli_box=((-700.0, 100.0, -700.0), (700.0, 800.0, 700.0)),
    cars=[(185.0, -120.0), (195.0, 30.0), (185.0, 190.0), (0.0, 215.0), (-185.0, 200.0), (-195.0, 30.0), (-185.0, -140.0), (0.0, -150.0)],
    fire2=((-185.0, -20.0), (-185.0, 90.0), (-185.0, 175.0), (-190.0, 40.0)),
    grid=((-245.0, 140.0, -200.0), (230.0, 380.0, -82.0)), hayashi=(-110.0, -140.0),
    cops=((-190.0, -150.0), (150.0, -130.0)), armed=((-150.0, -140.0), (150.0, -140.0)))


def _facing(a, x, z):
    return math.degrees(math.atan2(a.middle[0] - x, a.middle[2] - z))


def _spot(a, col, x, z):
    """(x, floor y, z); the floor must be the arena's (0812: y -2 to 1)."""
    top = a.floor + 60.0   # (from 60 up: in 0812 a walkway hangs at y 243 over part of the arena)
    g = col.raycast((x, top, z), (0, -1, 0), 120)
    y = top - g[0] if g else None
    assert y is not None and abs(y - a.floor) < 6, (x, y, z)
    return x, y, z


def ground_entries(d, read, append, a=None):
    """FB12's entries in KEYS order after car1: fire2 hayashi cops1 cops2 armed1 armed2."""
    a = a or MAIN
    import bosses as B
    import fights as F
    from rando.rng import f32
    from tagmove import Collision
    col = Collision(a.stage)
    out = []
    pts, recs = [_spot(a, col, *p) for p in a.fire2], b""
    for i, p in enumerate(pts):   # (as ch8_prep's route: the last one's distance huge, no way over the list's end)
        aims = [_spot(a, col, p[0] + dx, p[2] + dz) for dx, dz in ((80, 0), (-80, 0), (0, 80), (0, -80))]
        off = append(d, b"".join(struct.pack("<3f", *map(f32, q)) for q in aims))
        far = math.dist(p, pts[i + 1]) if i + 1 < len(pts) else 1000000.0
        recs += struct.pack("<4fII", *map(f32, p), f32(far), len(aims), off)
    src = read("0872")
    area = next(bytes(src[e["area"]:e["area"] + F.AREA]) for e in F.entries(src) if e["kind"] == 10)
    out.append(struct.pack("<5I", 10, 0, append(d, area), len(pts), append(d, recs)))
    box = {"lo": list(a.grid[0]), "hi": list(a.grid[1])}

    def area_at(p):
        return append(d, B.territory(box, p))
    src = read("0231")
    e = next(e for e in F.entries(src) if e["kind"] == 1)
    p = _spot(a, col, *a.hayashi)
    rec = bytearray(src[e["list"]:e["list"] + 16])
    struct.pack_into("<3f", rec, 0, *map(f32, p))
    struct.pack_into("<i", rec, 12, F.yaw_units(_facing(a, p[0], p[2])))
    out.append(struct.pack("<5I", 1, 0, area_at(p), 1, append(d, bytes(rec))))
    for m, kind, spots, size in (("0122", 0, a.cops, COP_SQUAD), ("0471", 4, a.armed, ARMED_SQUAD)):
        src = read(m)
        e = next(e for e in F.entries(src) if e["kind"] == kind)
        for x, z in spots:
            p = _spot(a, col, x, z)
            # (facing 0: the squad's territory turns with it (fights.md), and the grid box is axis-aligned)
            rec = struct.pack("<3f3iI", *map(f32, p), 0, 0, 0, size)
            out.append(struct.pack("<5I", kind, e["mode"], area_at(p), 1, append(d, rec)))
    return out


def akumu_patches():
    import fights as F
    return F.xbe_patches({"akumu": {"hide_on_death": True, "radius": AKUMU_RADIUS}})


if __name__ == "__main__":
    if sys.argv[1:] == ["budget"]:
        report()
    else:
        print(__doc__)
