#!/usr/bin/env python3
"""Bosses (v0.8, user 2026-12-06): the story's boss fights get a boss from a pool. Enemy Settings row "Bosses"
(Vanilla / Shuffle / Random, BS2); BS1 = the test bench (spec "boss_bench"): LT + RT + D-pad left / right picks the
boss the next fresh read of any of the 4 fights spawns.

The fights (+ 0451 Hikage Street Ch4's Terror Drone (group 0, kind 27), user 2026-12-09; each keeps its extras: Chuo's tank wave, the barricades, Akumu's demons and the final stage):
  0231 Chuo Street Ch2, wave 2 (group 1): Hayashi, on his ledge (his grid is that one cell)
  0514 the Stadium Ch5 (group 0): the Terror Drone
  0751 the Fortified Residential Zone's tower top Ch7 (group 0): the 2 jets
  0890 the final stage Ch8 (group 0): Akumu (his demons and the LastStage stay; they need his file 19 anyway)
The pool (user): those 4 + the claw guy (Arm, 0816) and the flame chick (Fire, 0872).

Mini bosses (v0.8, user 2026-12-09: Enemy Settings row "Mini bosses", Vanilla / Random): Hayashi's 4 other fights get
a boss from MINI_POOL (Hayashi himself, Akumu, the flame chick: user 2026-12-09); each fight keeps its cops and props:
  0122 Shibuya Terminal Ch1, the cop fight (group 1: Hayashi + a barricade + the police buses)
  0251 99th Street Ch2 (group 2: Hayashi + a barricade)
  0241 Rokkaku-dai Heights Ch2 (group 3: Hayashi alone, the 2nd round)
  0471 SDPP Ch4, after the entrance's cop wave (group 1: Hayashi + a barricade)
Their arena = the flood fill from Hayashi's spot, kept inside his movement grid's cells (where he fights). Hayashi's
file stays (his intro scenes draw him); the pick's file goes in one of the 2 slots the Cop fights' load room keeps free
there (rando_ingame.py: LOAD_ROOM + 2 in MINI's missions; moving the load list would orphan that room).

A boss in another boss mission's wave keeps its HP bar and the story's beaten check (EN6f). The build appends every
pool boss fitted to each arena (ARENAS: a flood fill of the stage's collision from the fight's spot, 40-unit cells, a
step under 15 high, no wall between cells 20 up) and a group list per pick; rando.c mission_bosses points the boss
group at the pick's list, swaps the vanilla boss's enemy file for the pick's (it adds one where none goes), turns the
stadium's and FRZ's "all gone" (condition 10) and Hikage's "one gone" (15) into "all beaten" (13: a beaten body may stay) and sets Akumu's leash
(rd_akumu_leash: the XBE's compare and clamp read it, recolour.py AKUMU_LEASH_*).

Per boss in an arena (fit):
  Hayashi (kind 1): his 0231 record (x y z, a word) at the arena's middle; 0514 / 0751 get a movement grid of the
      arena (fights.build_nav: one box, grid_boxes; 0890's 4-cell grid covers the roof). His vanilla 0231 grid is his
      ledge only.
  Terror Drone (kind 12, mode 5): a 4-point loop (it flies straight between them, snapping to the floor: every leg on
      the arena's cells, 2 cells from its edge), the largest that fits (vanilla 0514: ~570 x 300).
  Jets (kind 7, mode 5): 2 points 30 over the floor (EN4l: reachable), one at the middle, one ~150 away.
  Akumu (kind 19, mode 5): his home at the middle on the floor (FB3), the leash = the room to the arena's edge.
  Claw guy (kind 11): 6 grab targets on surfaces (enemies.md: within 30 of a surface or he shoots forever): walls the
      arena touches (a ray from the middle 40 up) and floor points, around the middle; 0816's area block.
  Flame chick (kind 10): 4 nodes on the arena's cells (no duplicates, the last one's distance 1e6: ch8_prep's ring)
      with up to 4 aim points 80 (else 60, 40) away; 0872's area block.

Usage:
  bosses.py survey        each arena's cells, middle, and every boss's fitted points (+ out/bosses/<m>.png)
"""
import math
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import fights as F  # noqa: E402
from events import append, grow_block, nodes  # noqa: E402
from rando.missions import LOAD_ROOM  # noqa: E402
from rando.rng import f32  # noqa: E402
from rando.settings import LOAD_DIR  # noqa: E402

NAMES = ("Hayashi", "Drone", "Jets", "Akumu", "Claw guy", "Flame chick")   # (rando.c bs_names: <= 11 characters)
HAYASHI, DRONE, JETS, AKUMU, ARM, FIRE = range(6)
PICK_FILE = (1, 12, 7, 19, 11, 10)   # (each boss's enemy file; Effect 18 every fight loads already)
KIND = (1, 12, 7, 19, 11, 10)
# (mission, boss group, its vanilla pick, the arena's spot (x, y, z: on its floor), the search radius, files the pick replaces)
FIGHTS = (("0231", 1, HAYASHI, (2144.3, 30.0, -307.5), 900.0, ()),     # (the street junction of the tank fight, not Hayashi's ledge;
          # Hayashi's file stays: the wave's intro cutscene draws him from it, user BS1: "Hayashi doesnt appear in the cutscene")
          ("0514", 0, DRONE, (-35.0, -42.2, -864.0), 900.0, (12,)),
          ("0751", 0, JETS, (348.0, 1361.0, 298.0), 1000.0, (7,)),
          ("0890", 0, AKUMU, (190.0, -958.6, 140.0), 1000.0, ()),
          # (5th, user 2026-12-09: Hikage Street Ch4's Terror Drone, group 0 = kind 27 (the stage-bound Hikage drone: its track
          # is the stage's, Robo's file 12) + 6 barricades at the street's ends; condition 13; appended so BS2's 4 keep their draws)
          ("0451", 0, DRONE, (1569.6, 60.0, 1529.9), 900.0, (12,)))   # (the north plaza (floor y 60): the user's start mark (BH1c; BH1b's flood from under the jets mark (1786.7, 60, 1608.4) held only the walkway outside the user's box); BH1's street crossing (1540, −30, 150) was off)
BOSS_KIND = {"0451": 27}   # (the vanilla boss's kind where it isn't KIND[vanilla])
# (Mini bosses: mission, Hayashi's group, Hayashi, his spot, the search radius, no file dropped)
MINI = (("0122", 1, HAYASHI, (262.0, -40.0, 415.3), 900.0, ()),   # (y: under the shelter roof at 90 over his spot)
        ("0251", 2, HAYASHI, (2.3, 260.0, -347.2), 900.0, ()),
        ("0241", 3, HAYASHI, (-79.2, 438.5, 1406.7), 900.0, ()),
        ("0471", 1, HAYASHI, (-456.5, 550.0, -622.8), 900.0, ()))
MINI_POOL = (HAYASHI, AKUMU, FIRE)   # (rando.c mb_pool: the Random draw's order; Hayashi = the vanilla fight, user 2026-12-09)
ALL = FIGHTS + MINI   # (rando.c rd_bs: the 4 boss fights, then the 4 mini fights)
CELL = 40.0
STEP_UP = 15.0
# (per arena: (step, wall ray height): Hikage's streets have 30-high curbs between the road (y -30) and the pavements
# (0), which split the default flood into 1-cell lanes)
ARENA_STEP = {"0451": (35.0, 45.0)}
MIDDLE_NEAR = 400.0     # (the middle: the cell with the most room within this of the fight's spot)
LEASH_MIN, LEASH_MAX = 100.0, 450.0
MINI_LEASH = 400.0   # (Chuo's 400 worked, EN7b)
# (the user's placements per fight, BS1 results 2026-12-06)
JETS_AT = {"0231": ((1686.0, 135.4, -86.4), 325.5),   # (a mark x y z + facing: jet 1 there, jet 2 JETS_APART ahead along it;
           # or the 2 jets' marks: BS1d, user: the final fight's tower)
           "0890": [(-100.5, -435.0, -80.8), (242.8, -432.9, 245.3)],
           "0451": [(1686.7, 336.6, 1608.4), (1521.5, 329.7, 1649.4)]}   # (user 2026-12-09, BH1b: Hikage's fight is in the north plaza, the jets over its middle block)
# (Hayashi at a mark (x y z, facing) moving in a box of this half size round it: his grid (a cell added to the mission's
# own grid where it has one: 0890's demons need theirs) and his territory; BS1d, user: "in tower spawn hayashi at 85.2
# -446 66.9 155.4 and make him able to move on a 220 unit radius" = the final fight's tower, Akumu's height)
HAYASHI_AT = {"0890": ((85.2, -446.0, 66.9), 155.4, 220.0)}
JETS_APART = 120.0
LEASH_AT = {"0231": 400.0, "0751": 250.0, "0451": 400.0, "0471": 300.0}   # (0451: Hikage's narrow streets, as Chuo's; 0471: the middle to the user's far mark, 287)
# (the arena as the user marked it (corners x y z facing, BS1b: "make the arena size expand through" them): Hayashi's grid
# is this box, and every boss's cells stay inside it)
ARENA_BOX = {"0751": ((462.9, 1358.0, 359.7), (462.1, 1358.0, 222.7), (-90.2, 1358.0, 233.6), (-92.8, 1358.0, 365.1)),
             # (SDPP, user 2026-12-09 MB1b: "make the sdpp area bigger all the way to -361 550 -151.2 and -454 550 -96": the
             # highway strip from Hayashi's end (z -623) to the user's marks; the middle moves up the strip, the rings stretch)
             "0471": ((-361.0, 550.0, -151.2), (-454.0, 550.0, -96.0), (-536.5, 550.0, -622.8), (-296.5, 550.0, -622.8)),
             # (Hikage, user 2026-12-10 BH1c: the north plaza's roaming rectangle; BH1b's flood round the block let Hayashi
             # spawn far from the middle)
             "0451": ((1471.8, 60.0, 1401.3), (1406.4, 60.0, 1758.9), (1723.0, 60.0, 1764.4), (1707.4, 60.0, 1382.1))}
# (where the foot bosses start (Hayashi, Akumu, the claw guy, the flame chick's ring): the arena cell nearest this mark
# instead of the arena's middle; Hayashi exactly at it, facing HAYASHI_FACING; user 2026-12-10 BH1c: "spawn him and all
# other foot bosses in 1569.6 60 1529.9 164")
MIDDLE_AT = {"0451": (1569.6, 60.0, 1529.9)}
HAYASHI_FACING = {"0451": 164.0}
RING_LO = {"0451": 20.0}   # (the flame chick's ring, smallest radius: Hikage's inner floor (BH1c) has a pillar hole by the mark; 20 = a flat loop x 1513-1626 through it)
GRID_HALF = 300.0   # (Hayashi's grid elsewhere: one box, a square round the middle, as far as the room goes, up to this;
                    # BS1b: the rows of boxes left him standing still on the FRZ tower; one box worked in EN6c and 0231)   # (Akumu's range, user: "needs to be bigger" than the street's 100; EN7b's 400 in Chuo ✔)
GRID_HALF_AT = {}   # (BH1's Hikage crossing had 200; since BH1c Hikage has an ARENA_BOX)
OUT = os.path.join(ROOT, "out", "bosses")


def _collision(stage):
    from level_doc import stage_file
    from tagmove import Collision
    p = stage_file(stage) or os.path.join(ROOT, "extracted", "Media", "Stage", "Custom", f"stg{stage:02d}_.bin")
    return Collision(p)


def _floor(col, x, y, z):
    g = col.raycast((x, y + 60, z), (0, -1, 0), 140)
    return None if g is None else y + 60 - g[0]


class Arena:
    """The cells of a fight's floor: {(i, j): floor y}, (i, j) = 40-unit steps from the spot; room = cells to the edge."""

    def __init__(self, m):
        from exitshuffle import read
        f = next(f for f in ALL if f[0] == m)
        self.m, self.group, self.vanilla, spot, radius, self.drop = f[0], f[1], f[2], f[3], f[4], f[5]
        self.stage = F.stage_of(read(m))
        self.col = col = _collision(self.stage)
        y0 = _floor(col, spot[0], spot[1] + 40, spot[2])
        assert y0 is not None, m
        self.o = (spot[0], y0, spot[2])
        cells, todo = {(0, 0): y0}, [(0, 0)]
        while todo:
            i, j = todo.pop()
            y = cells[(i, j)]
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (i + di, j + dj)
                if n in cells or math.hypot(*n) * CELL > radius:
                    continue
                x, z = self.o[0] + n[0] * CELL, self.o[2] + n[1] * CELL
                yy = _floor(col, x, y, z)
                step, wall = ARENA_STEP.get(m, (STEP_UP, 20.0))
                if yy is None or abs(yy - y) > step:
                    continue
                if col.raycast((self.o[0] + i * CELL, y + wall, self.o[2] + j * CELL), (di, 0, dj), CELL):
                    continue
                cells[n] = yy
                todo.append(n)
        if m in ARENA_BOX:
            xs, zs = [p[0] for p in ARENA_BOX[m]], [p[2] for p in ARENA_BOX[m]]
            cells = {c: y for c, y in cells.items()
                     if min(xs) <= self.o[0] + c[0] * CELL <= max(xs) and min(zs) <= self.o[2] + c[1] * CELL <= max(zs)}
        self.mini = any(f[0] == m for f in MINI)
        if self.mini:   # (a mini fight: inside Hayashi's grid cells (the mission's movement grid 0, identity transform))
            boxes = nav_boxes(read(m))
            cells = {c: y for c, y in cells.items() if any(
                b[0] <= self.o[0] + c[0] * CELL <= b[3] and b[1] - 20 <= y <= b[4] + 20 and b[2] <= self.o[2] + c[1] * CELL <= b[5]
                for b in boxes)}
        self.cells = cells
        room, edge = {}, [c for c in cells if any((c[0] + a, c[1] + b) not in cells
                                                  for a in (-1, 0, 1) for b in (-1, 0, 1))]
        for c in edge:
            room[c] = 0
        todo = list(edge)
        while todo:   # (breadth first: the steps to the nearest edge cell)
            nxt = []
            for c in todo:
                for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    n = (c[0] + a, c[1] + b)
                    if n in cells and n not in room:
                        room[n] = room[c] + 1
                        nxt.append(n)
            todo = nxt
        self.room = room
        near = [c for c in cells if math.hypot(*c) * CELL <= MIDDLE_NEAR]
        near = near or list(cells)   # (a user's box that leaves the flood's start outside it: 0451 BH1c)
        self.mid_cell = max(near, key=lambda c: (room[c], -math.hypot(*c)))
        if m in ARENA_BOX:   # (the user's box: its middle, the cell with the most room nearest it)
            bx = sum(p[0] for p in ARENA_BOX[m]) / 4
            bz = sum(p[2] for p in ARENA_BOX[m]) / 4
            self.mid_cell = max(cells, key=lambda c: (room[c], -math.hypot(self.o[0] + c[0] * CELL - bx, self.o[2] + c[1] * CELL - bz)))
        if m in MIDDLE_AT:   # (the user's start mark: the nearest arena cell)
            mx_, _, mz_ = MIDDLE_AT[m]
            self.mid_cell = min(cells, key=lambda c: math.hypot(self.o[0] + c[0] * CELL - mx_, self.o[2] + c[1] * CELL - mz_))
        self.mid = self.at(self.mid_cell)

    def at(self, c):
        return (self.o[0] + c[0] * CELL, self.cells[c], self.o[2] + c[1] * CELL)

    def cell_of(self, x, z):
        return (round((x - self.o[0]) / CELL), round((z - self.o[2]) / CELL))

    def inside(self, x, z, room=0):
        c = self.cell_of(x, z)
        return c in self.cells and self.room[c] >= room

    def floor(self, x, z):
        return self.cells[self.cell_of(x, z)]

    def leg_ok(self, a, b, room):
        n = max(1, int(math.dist((a[0], a[2]), (b[0], b[2])) / 20))
        return all(self.inside(a[0] + (b[0] - a[0]) * k / n, a[2] + (b[2] - a[2]) * k / n, room) for k in range(n + 1))

    def ring(self, r_hi, r_lo, room, n=4):
        """n points round the middle on the largest ellipse (radius r, stretched 1-4 times along one axis: long arenas
        as the FRZ tower top, BS1b) whose points and legs keep room cells to the edge (r_hi down to r_lo, every 20;
        turned 0-165 degrees); their floor heights. Less room if none fits."""
        cx, _, cz = self.mid
        best = None
        for k in (1.0, 1.5, 2.0, 3.0, 4.0):
            for r in range(int(r_hi), int(r_lo) - 1, -10):
                if best and r * r * k <= best[0]:
                    break
                ok = None
                for rot in range(0, 180, 15):
                    ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
                    pts = []
                    for j in range(n):
                        a = math.radians(360 * j / n + 45)
                        u, v = r * k * math.cos(a), r * math.sin(a)
                        pts.append((cx + u * ca - v * sa, cz + u * sa + v * ca))
                    if all(self.inside(x, z, room) for x, z in pts):
                        pts = [(x, self.floor(x, z), z) for x, z in pts]
                        if all(self.leg_ok(pts[j], pts[(j + 1) % n], room - 1 if room else 0) for j in range(n)):
                            ok = pts
                            break
                if ok:
                    best = (r * r * k, ok, r)
                    break
        if best:
            return best[1], best[2]
        if room:
            return self.ring(r_hi, r_lo, room - 1, n)
        raise ValueError(f"{self.m}: no ring of {n}")


def nav_grid(d):
    """Mission d's movement grid 0: (its header's offset, cell count, the cells' offset); the transform is the identity there
    (0890's too)."""
    nav = struct.unpack_from("<I", d, F.NAV)[0]
    n, a, b = struct.unpack_from("<3I", d, nav)
    assert struct.unpack_from("<16f", d, b) == (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
    return nav, n, a


def nav_boxes(d):
    """Mission d's movement grid 0: its cells' boxes (x0 y0 z0 x1 y1 z1)."""
    _, n, a = nav_grid(d)
    return [struct.unpack_from("<6f", d, a + F.CELL * k) for k in range(n)]


def pool(m):
    """The picks fight m can get: the 6 (a boss fight) or MINI_POOL (a mini fight)."""
    return MINI_POOL if any(f[0] == m for f in MINI) else tuple(range(6))


def fits(m):
    """The picks the build fits in fight m: its pool, without its vanilla boss where that one has its own track (0451's
    stage-bound drone: Hikage's 1-3 cell streets hold no drone loop)."""
    van = next(f[2] for f in ALL if f[0] == m)
    return tuple(p for p in pool(m) if not (p == van and m in BOSS_KIND))


def fit(ar, want=range(6)):
    """{pick: points} of the bosses `want` in the arena (the vanilla one's too, for the survey); see the module's doc."""
    out = {}
    mx, my, mz = ar.mid
    out[HAYASHI] = [HAYASHI_AT[ar.m][0]] if ar.m in HAYASHI_AT else [MIDDLE_AT[ar.m]] if ar.m in MIDDLE_AT else [ar.mid]
    if DRONE in want:
        out[DRONE] = ar.ring(300, 60, 2)[0]
    if JETS in want and isinstance(JETS_AT.get(ar.m), list):   # (the user's two marks: no room search, BH1c's arena has none)
        out[JETS] = list(JETS_AT[ar.m])
    elif JETS in want:
        far = max((c for c in ar.cells if ar.room[c] >= 1 and math.dist(ar.at(c), ar.mid) <= 160),
                  key=lambda c: math.dist(ar.at(c), ar.mid))
        if far == ar.mid_cell:   # (0451: only the middle has room; jet 2 on any cell up to 160 away)
            far = max((c for c in ar.cells if math.dist(ar.at(c), ar.mid) <= 160), key=lambda c: math.dist(ar.at(c), ar.mid))
        out[JETS] = [(mx, my + 30, mz), (ar.at(far)[0], ar.at(far)[1] + 30, ar.at(far)[2])]
        if isinstance(JETS_AT.get(ar.m), list):
            out[JETS] = list(JETS_AT[ar.m])
        elif ar.m in JETS_AT:
            p, deg = JETS_AT[ar.m]
            a = math.radians(deg)
            out[JETS] = [p, (p[0] + math.sin(a) * JETS_APART, p[1], p[2] + math.cos(a) * JETS_APART)]
    leash = LEASH_AT.get(ar.m) or min(LEASH_MAX, max(LEASH_MIN, ar.room[ar.mid_cell] * CELL - 20))
    if ar.mini and ar.m not in LEASH_AT:   # (a mini fight's arena is long and thin (room 1-3): the room gives 100, the user found
        # 100 too tight in Chuo (BS1); here 9 in 10 of the arena's cells, at most MINI_LEASH)
        ds = sorted(math.dist(ar.at(c)[::2], ar.mid[::2]) for c in ar.cells)
        leash = min(MINI_LEASH, max(150.0, ds[int(len(ds) * 0.9)]))
    out[AKUMU] = [ar.mid, leash]
    if ARM in want:
        walls = []
        for k in range(12):   # (walls the arena touches: a ray from the middle 40 up, its hit with an arena cell before it)
            a = math.radians(30 * k)
            d = (math.cos(a), 0.0, math.sin(a))
            g = ar.col.raycast((mx, my + 40, mz), d, 700)
            if g and g[0] >= 120:
                p = (mx + d[0] * g[0], my + 40, mz + d[2] * g[0])
                if ar.inside(p[0] - d[0] * 30, p[2] - d[2] * 30):
                    walls.append((30 * k, p))
        floors = []   # (per 60-degree sector, the cell 80-300 away with the most room: he travels on his claw, no legs needed)
        for s in range(6):
            cs = [c for c in ar.cells if 80 <= math.dist(ar.at(c), ar.mid) <= 300
                  and int((math.degrees(math.atan2(ar.at(c)[2] - mz, ar.at(c)[0] - mx)) % 360) // 60) == s]
            if cs:
                c = max(cs, key=lambda c: (ar.room[c], -abs(math.dist(ar.at(c), ar.mid) - 200)))
                floors.append((60 * s + 30, ar.at(c)))
        pts = sorted(walls[::max(1, len(walls) // 3)][:3] + floors[:6 - min(3, len(walls))], key=lambda w: w[0])
        out[ARM] = [ar.mid] + [p for _, p in pts][:5]
    nodes = ar.ring(200, RING_LO.get(ar.m, 40), 1)[0]
    fire = []
    for p in nodes:
        aims = []
        for dist in (80, 60, 40):
            aims = [(p[0] + dx, p[1], p[2] + dz) for dx, dz in ((dist, 0), (-dist, 0), (0, dist), (0, -dist))
                    if ar.inside(p[0] + dx, p[2] + dz)]
            if len(aims) >= 2:
                break
        assert aims, (ar.m, p)
        fire.append((p, [(q[0], ar.floor(q[0], q[2]), q[2]) for q in aims]))
    out[FIRE] = fire
    return out


def grid_boxes(ar):
    """Hayashi's grid: one box (BS1b), the user's arena box, else a square round the middle (half the room to the
    arena's edge, at most GRID_HALF); from 20 under the floor to 200 over it."""
    mx, my, mz = ar.mid
    if ar.m in HAYASHI_AT:
        (hx, hy, hz), _, h = HAYASHI_AT[ar.m]
        return [{"lo": [hx - h, hy - 20, hz - h], "hi": [hx + h, hy + 200, hz + h]}]
    if ar.m in ARENA_BOX:
        ps = ARENA_BOX[ar.m]
        x0, x1 = min(p[0] for p in ps), max(p[0] for p in ps)
        z0, z1 = min(p[2] for p in ps), max(p[2] for p in ps)
        y = min(p[1] for p in ps)
    else:
        h = GRID_HALF_AT.get(ar.m) or min(GRID_HALF, max(CELL, ar.room[ar.mid_cell] * CELL))
        x0, x1, z0, z1, y = mx - h, mx + h, mz - h, mz + h, my
    return [{"lo": [x0, y - 20, z0], "hi": [x1, y + 200, z1]}]


def add_cell(d, box):
    """Mission d's movement grid 0 with one more cell: the box, no links (fights.add_nav's layout: cell = local box
    min / max, a point inside, link count, link list, 1.0)."""
    nav, n, a = nav_grid(d)
    lo, hi = box["lo"], box["hi"]
    cell = struct.pack("<9f2if", *lo, *hi, (lo[0] + hi[0]) / 2, lo[1] + 30, (lo[2] + hi[2]) / 2, 0, 0, 1.0)
    struct.pack_into("<2I", d, nav, n + 1, append(d, bytes(d[a:a + F.CELL * n]) + cell))


GRID_MISSIONS = ("0514", "0751", "0451")   # (no movement grid there: Hayashi gets grid_boxes' and a territory to match)


def territory(box, at):
    """Hayashi's 48-byte territory (his entry's area block, 4 corners relative to his record: 0122's = an axis box
    (x1 ylo z1) (x1 ylo z0) (x0 yhi z1) (x0 yhi z0), ~700 x 600; 0231's ~180 across, his ledge). BS1c: with 0231's he
    stood still in the stadium (the player starts ~200 from him), not on the narrow FRZ strip. Here = the grid box."""
    (x0, y0, z0), (x1, y1, z1) = [[v - a for v, a in zip(c, at)] for c in (box["lo"], box["hi"])]
    return struct.pack("<12f", x1, y0, z1, x1, y0, z0, x0, y1, z1, x0, y1, z0)


def entry(kind, mode, area, count, records):
    """A spawn table entry (+76)."""
    return struct.pack("<5I", kind, mode, area, count, records)


def source(read, m, kind):
    """(mission m's bytes, its first spawn entry of that kind)."""
    src = read(m)
    return src, next(e for e in F.entries(src) if e["kind"] == kind)


def points(pts):
    return b"".join(struct.pack("<3f", *map(f32, q)) for q in pts)


def hayashi_entries(d, ar, spot, read):
    m = ar.m
    src, e = source(read, "0231", 1)
    rec = bytearray(src[e["list"]:e["list"] + 16])
    struct.pack_into("<3f", rec, 0, *map(f32, spot[0]))
    if m in HAYASHI_AT or m in HAYASHI_FACING:   # (+12: his facing, 65536 = 360 degrees; 0231's 0x6222 = 138)
        struct.pack_into("<i", rec, 12, F.yaw_units(HAYASHI_AT[m][1] if m in HAYASHI_AT else HAYASHI_FACING[m]))
    area = src[e["area"]:e["area"] + F.AREA]
    if m in GRID_MISSIONS or m in HAYASHI_AT:   # (his territory = his grid box, relative to his spot, in 0122's corner order)
        area = territory(grid_boxes(ar)[0], spot[0])
    return [entry(1, 0, append(d, area), 1, append(d, bytes(rec)))]


def drone_entries(d, ar, track, read):
    return [entry(12, 5, 0, len(track), append(d, points(track)))]


def jet_entries(d, ar, spots, read):
    return [entry(7, 5, 0, 1, append(d, struct.pack("<3f3i", *map(f32, q), 0, 0, 0))) for q in spots]


def akumu_entries(d, ar, spot, read):
    src, e = source(read, "0890", 19)
    rec = bytearray(src[e["list"]:e["list"] + 16])
    struct.pack_into("<3f", rec, 0, *map(f32, spot[0]))
    return [entry(19, e["mode"], 0, 1, append(d, bytes(rec)))]


def arm_entries(d, ar, loop, read):
    src, e = source(read, "0816", 11)
    area = bytes(src[e["area"]:e["area"] + F.AREA])
    recs = b"".join(struct.pack("<6f", *map(f32, a), 0.0, f32(math.dist(a, loop[(k + 1) % len(loop)])), 0.0)
                    for k, a in enumerate(loop))
    return [entry(11, 0, append(d, area), len(loop), append(d, recs))]


def fire_entries(d, ar, ring, read):
    src, e = source(read, "0872", 10)
    area = bytes(src[e["area"]:e["area"] + F.AREA])
    recs = bytearray()
    for k, (a, aims) in enumerate(ring):
        off = append(d, points(aims))
        nd = math.dist(a, ring[k + 1][0]) if k + 1 < len(ring) else 1000000.0
        recs += struct.pack("<4fII", *map(f32, a), f32(nd), len(aims), off)
    return [entry(10, 0, append(d, area), len(ring), append(d, bytes(recs)))]


ENTRIES = {HAYASHI: hayashi_entries, DRONE: drone_entries, JETS: jet_entries, AKUMU: akumu_entries, ARM: arm_entries,
           FIRE: fire_entries}


def load_room(t, d, m):
    """Free load slots for a boss file the fight doesn't load."""
    off, cnt = struct.unpack_from("<2I", d, LOAD_DIR)
    if any(f[0] == int(m) for f in t["fights"]):   # (the Cop fights' load room (LOAD_ROOM + 2 slots in ALL's missions,
        # rando_ingame.py): its last 2 stay free for the pick; moving the list would orphan the room: the mini fights, 0451)
        assert d[off + 32 * cnt:off + 32 * (cnt + LOAD_ROOM + 2)] == bytes(32 * (LOAD_ROOM + 2)), m
        return
    extra = t["army"].get("load_slots", 0) if t.get("army", {}).get("mission") == int(m) else 0   # (Chuo Tanks' Benz)
    grow_block(d, LOAD_DIR, 32, [bytes(32)] * (2 + extra), at=cnt)
    struct.pack_into("<I", d, LOAD_DIR + 4, cnt)


def prep(t, cur, read):
    """The 4 fights' files: every pool boss appended (fit), a group list per pick, the free load slots; t["bosses"] =
    rando.c rd_bs rows."""
    rows = []
    for m, group, van, *_ in ALL:
        ar = Arena(m)
        pts = fit(ar, fits(m))
        d = bytearray(cur(m))
        boss = [e["index"] for e in F.entries(d) if e["kind"] == BOSS_KIND.get(m, KIND[van])]
        gl, gn = struct.unpack_from("<2I", d, struct.unpack_from("<I", d, 92)[0] + 8 * group)
        keep = [i for i in struct.unpack_from(f"<{gn}I", d, gl) if i not in boss]
        new, picks = [], {}
        for p in pool(m):
            if p != van:
                ents = ENTRIES[p](d, ar, pts[p], read)
                picks[p] = len(new), len(ents)
                new += ents
        first = grow_block(d, 76, 20, new)
        lists = {}
        for p, (k, n) in picks.items():
            mem = keep + list(range(first + k, first + k + n))
            lists[p] = (append(d, struct.pack(f"<{len(mem)}I", *mem)), len(mem))
        # (the boss group's "all gone" checks (10) and Hikage's "one gone" (15, 0451 only: [V code] fn_c06d0 = the
        # member's object gone or +0xa4 & 0x10000, which only the spotlights set): rando.c makes them "all beaten" (13)
        # for another boss: a beaten body that stays (Akumu) passes neither (player report 2026-12-20, seed f6191f14)
        conds = [nd["offset"] + 16 for nd in nodes(d) if nd["block"] == 380 and nd["type"] in (10, 15) and nd["args"][1] == group]
        assert len(conds) <= 2
        if m in GRID_MISSIONS:   # (Hayashi's grid: none there)
            F.build_nav(d, grid_boxes(ar))
        elif m in HAYASHI_AT:    # (the mission's own grid (0890: the demons') + his box as a cell of its own)
            add_cell(d, grid_boxes(ar)[0])
        load_room(t, d, m)
        t["rooms"][m] = bytes(d)
        rows.append({"m": int(m), "group": group, "vanilla": van, "drop": list(ar.drop), "conds": conds,
                     "lists": lists, "leash": pts[AKUMU][1]})
    t["bosses"] = rows


def pack(rows):
    """rando.c struct rd_bs[4]: u16 mission, u8 group, vanilla, ndrop, drop[3], cond[2] (u32), per pick: list (u32),
    count (u8), file (u8), pad (u16), leash (float)."""
    out = b""
    for r in rows:
        b = struct.pack("<H2BB3B", r["m"], r["group"], r["vanilla"], len(r["drop"]), *(r["drop"] + [0] * 3)[:3])
        b += struct.pack("<2I", *(r["conds"] + [0, 0])[:2])
        for p in range(6):
            lst, n = r["lists"].get(p, (0, 0))
            b += struct.pack("<I2BHf", lst, n, PICK_FILE[p], 0, r["leash"] if p == AKUMU else 0.0)
        out += b
    return out


def survey():
    from PIL import Image, ImageDraw
    os.makedirs(OUT, exist_ok=True)
    for m, *_ in ALL:
        ar = Arena(m)
        pts = fit(ar, fits(m))
        print(f"{m} stage {ar.stage}: {len(ar.cells)} cells, middle {tuple(round(v) for v in ar.mid)} room {ar.room[ar.mid_cell]}")
        for p in sorted(pts):
            v = pts[p]
            if p == FIRE:
                v = [(tuple(round(c) for c in a), len(b)) for a, b in v]
            elif p == AKUMU:
                v = [tuple(round(c) for c in v[0]), f"leash {v[1]:.0f}"]
            else:
                v = [tuple(round(c) for c in q) for q in v]
            print(f"  {NAMES[p]:12} {v}")
        xs = [c[0] for c in ar.cells]
        zs = [c[1] for c in ar.cells]
        S = 12
        im = Image.new("RGB", ((max(xs) - min(xs) + 3) * S, (max(zs) - min(zs) + 3) * S), "white")
        dr = ImageDraw.Draw(im)

        def px(x, z):
            return ((x - ar.o[0]) / CELL - min(xs) + 1.5) * S, (max(zs) - (z - ar.o[2]) / CELL + 1.5) * S
        for c in ar.cells:
            g = min(255, 120 + 30 * ar.room[c])
            x, z = px(*ar.at(c)[::2])
            dr.rectangle([x - S / 2, z - S / 2, x + S / 2 - 1, z + S / 2 - 1], fill=(g, g, 255))
        cols = ("black", "red", "cyan", "purple", "green", "orange")
        for p in sorted(pts):
            v = pts[p]
            ps = [a for a, _ in v] if p == FIRE else [v[0]] if p == AKUMU else v
            xy = [px(q[0], q[2]) for q in ps]
            if len(xy) > 1:
                dr.line(xy + ([xy[0]] if p in (DRONE, FIRE) else []), fill=cols[p], width=2)
            for x, z in xy:
                dr.ellipse([x - 4, z - 4, x + 4, z + 4], outline=cols[p], width=2)
            if p == AKUMU:
                x, z = xy[0]
                r = v[1] / CELL * S
                dr.ellipse([x - r, z - r, x + r, z + r], outline=cols[p])
        im.save(os.path.join(OUT, f"{m}.png"))


if __name__ == "__main__":
    if sys.argv[1:] == ["survey"]:
        survey()
    else:
        print(__doc__)
