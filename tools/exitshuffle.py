#!/usr/bin/env python3
"""Exit shuffle (randomizer, v0.5; user 2026-11-26: "shuffle the exits in every level"): the door table.

Design (user, 2026-11-26): **coupled** (an exit and the entrance you arrive at lead to each other), **the Garage in
the pool**, **closed entrances stay closed** (only exits open in that chapter are shuffled). An exit keeps the
chapter (docs/exits.md), so each chapter is shuffled on its own.

A door = one level exit zone of a level in a chapter: (chapter, stage, zone position) with its vanilla exit record
(type 252 / 253: target mission + start point). Mission files of the same stage in a chapter (0110 / 0113 ...)
share their doors; a door's state per file: open, gated (its end 230 needs story signals besides the zone's) or
closed (a node-74 push-back, exits.closed_entrance_nodes).
Its pair = the door in the target level that leads back, the one whose zone is nearest the arrival point.

Usage:
  exitshuffle.py table [chapter]    the doors, their pairs and states
  exitshuffle.py map [seed hex] [vanilla|same]   the fixed whole-game map (v0.5 redesign; same = Level exits Same levels)
"""
import glob
import math
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
from events import ON, enable_new_zones, grow_block, node, nodes, write_list  # noqa: E402
from exits import closed_entrance_nodes, exit_zones, exits, start_points  # noqa: E402
from mission_extras import zones  # noqa: E402
from mission_header import MISSION_DIR  # noqa: E402
from mission_header import stage_of  # noqa: E402

DOOR_TYPES = (252, 253)
SAME_DOOR = 150.0   # (two files' zones within this = the same door)


def read(m):
    return open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read()


def zone_mid(z):
    return tuple(sum(p[j] for p in z[1]) / 4 for j in range(3))


def dist(a, b):
    return sum((a[i] - b[i]) ** 2 for i in range(3)) ** 0.5


def files(ch):
    return sorted(os.path.basename(f)[4:8] for f in glob.glob(os.path.join(MISSION_DIR, f"mssn{ch:02d}??.bin")))


def door_files(ch):
    """Every story file of the chapter with door exits: {file: [(k, zone, mid, target, sp, state, extra)]}."""
    out = {}
    for m in files(ch):
        d = read(m)
        zs = zones(d)
        ns = nodes(d)
        rows = []
        for k, (t, tgt, sp) in enumerate(exits(d)):
            if t not in DOOR_TYPES and not (t == 251 and sp >= 0):   # (Chuo Ch2's two exits are 251 (progress) with a start point)
                continue
            for z in exit_zones(d, k):
                if not 0 <= z < len(zs):
                    continue
                ends = [n for n in ns if n["block"] == 396 and n["type"] == 230 and n["args"][0] == k]
                zsig = {x & 0x7FFFF for n in ns if n["block"] == 380 and n["type"] == 1 and n["args"][2] == z for x in n["B"]}
                # (gates: the end's other inputs, and a push-back's (node 74 cancelling the zone signal) other inputs:
                # 0100's Shibuya Terminal door is pushed back while flag 0x59 is off (Ch1: opens later); a push-back
                # with no other input is a closed entrance (EX3))
                extra = {x for n in ends if not any(all((y & 0x7FFFF) in zsig for y in m_["A"]) for m_ in ends)
                         for x in n["A"] if (x & 0x7FFFF) not in zsig}
                push = closed_entrance_nodes(d, k)
                closed = any(all((x & 0x7FFFF) in zsig for x in n["A"]) for n in push)
                extra |= {x ^ 0x80000 for n in push for x in n["A"] if (x & 0x7FFFF) not in zsig}   # (pushed back while x: open on its negation)
                state = "closed" if closed else ("gated" if extra else "open")
                rows.append((k, z, zone_mid(zs[z]), f"{tgt:04d}", sp, state, sorted(extra)))
        if rows:
            out[m] = rows
    return out


_TABLE = {}


def table(ch):
    """The chapter's door table (cached; _table)."""
    if ch not in _TABLE:
        _TABLE[ch] = _table(ch)
    return _TABLE[ch]


def _table(ch):
    """The chapter's doors: [{stage, mid, files: {file: (k, state)}, target, sp, arrive}], then pairs."""
    df = door_files(ch)
    stage = {m: stage_of(read(m)) for m in df}
    doors = []
    for m, rows in df.items():
        for k, z, mid, tgt, sp, state, extra in rows:
            tgt = f"{ch:02d}{int(tgt) % 100:02d}"   # (an exit keeps the chapter)
            d = next((x for x in doors if x["stage"] == stage[m] and dist(x["mid"], mid) < SAME_DOOR), None)
            if d is None:
                d = {"stage": stage[m], "mid": mid, "files": {}, "targets": set()}
                doors.append(d)
            if m in d["files"]:   # (a 2nd record on the zone: Ch8 Garage's Shibuya door, 0x1e1 off -> 0810, on -> 0812)
                d.setdefault("also", {})[m] = (k, state, extra, tgt, sp)
            else:
                d["files"][m] = (k, state, extra)
            d["targets"].add((tgt, sp))
    for d in doors:   # (arrival point and target stage)
        d["arrive"] = {}
        for tgt, sp in d["targets"]:
            try:
                p = start_points(read(tgt))[sp]
                d["arrive"][(tgt, sp)] = (stage_of(read(tgt)), (p[2], p[3], p[4]) if p[0] != 1 else None)
            except (OSError, IndexError):
                d["arrive"][(tgt, sp)] = (None, None)
    for d in doors:   # (the pair: in the target stage, the door nearest the arrival point)
        d["pair"] = None
        for (tgt, sp), (st, pos) in d["arrive"].items():
            if st is None or pos is None:
                continue
            cands = [x for x in doors if x["stage"] == st]
            if cands:
                best = min(cands, key=lambda x: dist(x["mid"], pos))
                d["pair"] = (doors.index(best), dist(best["mid"], pos))
    return doors


CHAPTERS = (1, 2, 3, 4, 6, 7, 8, 9)


# ---- v0.5 redesign (user, 2026-11-26): one fixed door map for the whole game ----------------------------------------
# Built chapter by chapter: Ch1's levels are linked first, each later chapter's new levels hook onto still-free doors;
# a link never changes. A door is usable in a chapter when its level's main file of that chapter has it (vanilla
# closed doors included: their push-back is overridden) and its vanilla record there goes to a level (not a story
# mission); it is open when its partner's level exists too. Each chapter's open links must connect all its levels.
# Send-back zones (a push-back with no door exit) are doors too. Story gates follow the link (user 2026-11-27): the
# gated route (level A -> B in a chapter) must exist, on any doors of A and B; the game checks the gate on every
# A -> B link (rando.c door_exit; the files' own gates are removed).

FOLLOW = {"0812": 6, "0750": 5}   # (story exits that follow their door's link (Same levels, user 2026-11-27): Ch8 Garage -> 0812
# (the Shibuya door once 0x1e1 is on; the others push back), Ch7 Sewage -> FRZ 0750 (0x191 on): {mission: chapter index}.
# Pharaoh's Tokyo Line exit (0880) stays a story exit: unreachable in normal play, it pushes back (user))
TOKYO_CH, TOKYO_TO, TOKYO_LOCK = 8, "0880", 0x101   # (TL1, user 2026-12-08: "use that door to be an extra door and never
# spawn the site of tokyo line entrance", Fixed map only, "when chapter 8 is vanilla leave that door as the tokyo line": Ch8
# Skyscraper 0875's exit 2 (zone 3) -> 0880, pushed back while 0x101 (set by 0876) is off. With Fixed map + Chapter 8 Custom
# (0x101 never comes) the door takes its map link (rando.c tokyo_open / mission_tokyo); the draw is unchanged (its Ch8 bit
# stays off in usable: the map is the same in every mode)
STORY_STAGES = {(7, 24), (8, 41), (8, 42)}   # (Ch7's FRZ is mission 0750, entered one way; Ch8's 0880 / 0812 are story missions)
ARRIVE_NEAR = 250.0   # (an arrival start point within this (x / z) of the door)


def mains(ch, doors=None):
    """{stage: main file} of a chapter: the file the vanilla exits to that stage go to (most of them)."""
    from collections import Counter
    cnt = {}
    for d in doors or table(ch):
        for (t, sp), (st, pos) in d["arrive"].items():
            if st is not None and (ch, st) not in STORY_STAGES:
                cnt.setdefault(st, Counter())[t] += 1
    return {st: c.most_common(1)[0][0] for st, c in cnt.items()}


def walk_to(m, sp):
    """A start point's walk-to point (the record's last 3 floats; a camera-only point (kind 1) has only that)."""
    d = read(m)
    off, _ = struct.unpack_from("<2I", d, 60)
    return struct.unpack_from("<2i3fii4f", d, off + 44 * sp)[8:11]


def zone_doors(m):
    """The send-back zones of a file (user 2026-11-26: the blocked doorways become doors): [(zone, mid, return start
    point)]: a zone whose signal drives a node-74 push-back (388) to a real start point (not 0: the fall-out planes)
    and no 252 / 253 exit (a 254 'leave' exit cancelled by its push-back counts: Dogenzaka's (3822, -1034, 40),
    Highway Zero Ch8's three)."""
    d = read(m)
    zs = zones(d)
    ns = nodes(d)
    door_z = {z for k, (t, _, _) in enumerate(exits(d)) if t in DOOR_TYPES for z in exit_zones(d, k)}
    out = []
    for i, z in enumerate(zs):
        if i in door_z:
            continue
        sig = {x & 0x7FFFF for n in ns if n["block"] == 380 and n["type"] == 1 and n["args"][2] == i for x in n["B"]}
        push = [n for n in ns if n["block"] == 388 and n["type"] == 74 and sig and any((x & 0x7FFFF) in sig for x in n["A"])
                and all((x & 0x7FFFF) in sig for x in n["B"]) and n["B"]]
        sps = {n["args"][1] for n in push}
        if len(push) == 1 and sps != {0}:
            out.append((i, zone_mid(z), push[0]["args"][1]))
    return out


NEW_SP_IN = 40.0   # (a new start point this far in from its zone: past the trigger quad, as the vanilla arrivals (13-50))
_FLOORS = {}


def floor_y(stage, x, z, near):
    """The stage's floor height at (x, z): the top collision surface hit going down from 400 above `near` (the
    push-back walk-to's height); `near` if none. [V data] the vanilla arrivals' heights come out the same (±5)."""
    key = (stage, round(x, 3), round(z, 3), round(near, 3))
    if key not in _FLOORS:
        from level_doc import stage_file
        from tagmove import Collision
        if stage not in _FLOORS:
            _FLOORS[stage] = Collision(stage_file(stage))
        h = _FLOORS[stage].raycast((x, near + 400.0, z), (0.0, -1.0, 0.0), 800.0)
        _FLOORS[key] = near + 400.0 - h[0] if h else near
    return _FLOORS[key]


VANILLA_GATES = [   # (send-back zones that stay vanilla in a chapter (no link, their own push-back, their gate kept))
    (20, 2, (-547.0, -32.0, 1174.0)),   # (Rokkaku-dai's Sewage doorway [19] in Ch2: gated as in story mode, user 2026-11-30)
]


def slots():
    """Every physical door of the game: [{stage, mid, ch: {chapter: {k, state, extra, target, arrive: (file, sp),
    files}}}], in order of first appearance. A chapter entry exists when the door is usable there."""
    out = []
    for ch in CHAPTERS:
        doors = table(ch)
        mn = mains(ch, doors)
        for d in doors:
            st = d["stage"]
            if st not in mn or mn[st] not in d["files"]:
                continue
            k, state, extra = d["files"][mn[st]]
            story = any(t not in mn.values() and t not in FOLLOW for t, _ in d["targets"]) and state != "closed"
            follow = None   # (a FOLLOW story exit on this door: (type, mission, sp, the signal it needs on))
            also = d.get("also", {}).get(mn[st])
            for k2, _, ex2 in [d["files"][mn[st]]] + ([also[:3]] if also else []):
                rec = exits(read(mn[st]))[k2]
                if f"{rec[1]:04d}" in FOLLOW and len(ex2) == 1 and ex2[0] & 0x80000:
                    follow = (rec[0], rec[1], rec[2], ex2[0])
            # (story: the door's record goes to a story mission (0750, 0880, 0812): it stays vanilla in this chapter
            # and its link is shut there, but you can still arrive at it)
            s = next((x for x in out if x["stage"] == st and dist(x["mid"], d["mid"]) < SAME_DOOR), None)
            if s is None:
                s = {"stage": st, "mid": d["mid"], "ch": {}}
                out.append(s)
            # (arrival: the vanilla pair's record when it lands at this door, else the main file's start point nearest it)
            arr = None
            if d["pair"] and d["pair"][1] < ARRIVE_NEAR:
                p = doors[d["pair"][0]]
                for t, sp in sorted(p["targets"]):
                    if t == mn[st]:
                        arr = (t, sp)
            if arr is None:
                pts = start_points(read(mn[st]))
                best = min((x for x in range(len(pts)) if pts[x][0] != 1),
                           key=lambda x: (pts[x][2] - d["mid"][0]) ** 2 + (pts[x][4] - d["mid"][2]) ** 2, default=None)
                if best is not None and ((pts[best][2] - d["mid"][0]) ** 2 + (pts[best][4] - d["mid"][2]) ** 2) ** 0.5 < ARRIVE_NEAR:
                    arr = (mn[st], best)
            s["ch"][ch] = {"k": k, "story": story, "state": state, "extra": extra, "targets": sorted(d["targets"]), "arrive": arr,
                           "files": d["files"], "vpair": d["pair"], "follow": follow}
        for st, m in sorted(mn.items()):   # (send-back zones: new doors)
            for z, mid, sp in zone_doors(m):
                if any(st == vs and ch == vc and dist(mid, vm) < SAME_DOOR for vs, vc, vm in VANILLA_GATES):
                    continue   # (kept vanilla: its push-back, its gate)
                sx = next((x for x in out if x["stage"] == st and dist(x["mid"], mid) < SAME_DOOR), None)
                if sx is None:
                    sx = {"stage": st, "mid": mid, "ch": {}}
                    out.append(sx)
                if ch in sx["ch"]:
                    continue
                pts = start_points(read(m))   # (its push-back point is camera-only: arrive at the file's start point nearest it)
                near = lambda x: ((pts[x][2] - mid[0]) ** 2 + (pts[x][4] - mid[2]) ** 2) ** 0.5
                best = min((x for x in range(len(pts)) if pts[x][0] != 1), key=near, default=None)
                arr = (m, best) if best is not None and near(best) < ARRIVE_NEAR else None
                new = None
                if arr is None:   # (none: a new start point as the vanilla arrivals (kind 2): NEW_SP_IN in from the
                    # zone toward the push-back's walk-to point, on the floor there (the walk-to's own height put you
                    # under Dogenzaka [11]'s slope, LE8), skating in to the walk-to (user 2026-11-30: no skate-in))
                    w = walk_to(m, sp)
                    dx, dz = w[0] - mid[0], w[2] - mid[2]
                    ln = max((dx * dx + dz * dz) ** 0.5, 1.0)
                    x, zz = mid[0] + dx / ln * NEW_SP_IN, mid[2] + dz / ln * NEW_SP_IN
                    new = (x, floor_y(st, x, zz, w[1]), zz, math.degrees(math.atan2(w[0] - x, w[2] - zz)), *w)
                sx["ch"][ch] = {"k": None, "zone": z, "story": False, "state": "zone", "extra": [], "targets": [],
                                "arrive": arr, "new_sp": new, "files": {}, "vpair": None, "push_sp": sp}
    return out


def is_open(sl, a, b, ch):
    """A link is open in a chapter when both its doors are there and neither is a story exit."""
    return all(ch in sl[x]["ch"] and not sl[x]["ch"][ch]["story"] for x in (a, b))


def chapter_levels(ch):
    return set(mains(ch))


MAP_TRIES = 256   # (whole-map draws before it stays vanilla; rando.c MAP_TRIES)


def gate_list(sl=None):
    """The story gates (rando.c rd_gates): [(chapter index, from stage (0xFF: any), to stage (0xFF: any), [signals])],
    a signal with 0x80000 = must be on, without = must be off. **A gate wanting a flag on locks its level** (user
    2026-12-03, v0.7: Ch4 Highway Zero was open through Dogenzaka's new door while Pharaoh Park's doors to it bounced,
    "gate the level"): every link into it, from any level (from = 0xFF). Off-gates (Ch1 Garage -> Dogenzaka 0x9, Ch8
    the Garage's 0x1e1 lock) stay on their route (gate_routes)."""
    out = []
    for ci, a, b, sig in gate_routes(sl):
        if b != 0xFF and any(x & 0x80000 for x in sig):
            a = 0xFF
        if (ci, a, b, sig) not in out:
            out.append((ci, a, b, sig))
    return out


def level_gates(ci, gates):
    """The levels chapter index ci locks with an on-gate (gate_list): shut until a story flag."""
    return {b for gci, a, b, sig in gates if gci == ci and a == 0xFF and b != 0xFF}


def map_playable(link, t, gates):
    """Fixed map draw check (user 2026-12-03, v0.7; rando.c map_playable): in every chapter, every level not locked
    by an on-gate is reached from the Garage without entering a locked one (Ch4: Hikage, Pharaoh Park and Kibogaoka
    come before the Immortals open Highway Zero). A link counts where both its doors can link."""
    us, st = t["usable"], t["stage"]
    for ci in range(len(CHAPTERS)):
        shut = level_gates(ci, gates)
        reach, more = {0}, True
        while more:
            more = False
            for a, b in enumerate(link):
                if b >= 0 and (us[a] & us[b]) >> ci & 1 and st[a] in reach and st[b] not in reach and st[b] not in shut:
                    reach.add(st[b])
                    more = True
        if any(x not in reach and x not in shut for x in t["levels"][ci]):
            return False
    return True


def gate_routes(sl=None):
    """The files' story gates as routes: [(chapter index, from stage, to stage (0xFF: any), [signals])]. From every
    gated door of a main file: the gate goes with the route to its vanilla destination level; a lock on every door of
    a level alike (Ch8's Garage) goes with any route. The map draw makes each route exist (map_tables routes)."""
    sl = sl or slots()
    out = []
    for s in sl:
        for ch, e in s["ch"].items():
            if e["state"] != "gated" or e["story"] or e["vpair"] is None:
                continue
            ci = CHAPTERS.index(ch)
            mates = [x["ch"][ch] for x in sl if x["stage"] == s["stage"] and ch in x["ch"] and not x["ch"][ch]["story"]]
            to = 0xFF if all(m["state"] == "gated" and m["extra"] == e["extra"] for m in mates) else table(ch)[e["vpair"][0]]["stage"]
            if to != 0xFF and to not in chapter_levels(ch):   # (Ch7 Sewage's FRZ door: FRZ is no level there, its 0750 exit follows)
                continue
            g = (ci, s["stage"], to, list(e["extra"]))
            if g not in out:
                out.append(g)
    return out


def map_tables(sl=None):
    """What the draw needs (rando.c rd_slots / rd_routes): per slot its stage and a chapter mask of where it can link
    (there and not a story exit); shut = slots that are shut in a later chapter (a story exit, or gone): never linked
    to a one-door level, which would be cut off there; routes = the gated routes that must exist (chapter index,
    from stage, to stage)."""
    sl = sl or slots()
    from collections import Counter
    usable = [sum(1 << n for n, ch in enumerate(CHAPTERS) if ch in s["ch"] and not s["ch"][ch]["story"]) for s in sl]
    first = [min(n for n in range(len(CHAPTERS)) if u >> n & 1) for u in usable]
    shut = [any(not u >> n & 1 for n in range(f, len(CHAPTERS))) for u, f in zip(usable, first)]
    nslot = Counter(s["stage"] for s in sl)
    levels = [sorted(chapter_levels(ch)) for ch in CHAPTERS]
    routes = []
    for ci, a, b, _ in gate_routes(sl):
        if b != 0xFF and (ci, a, b) not in routes:
            routes.append((ci, a, b))
    return {"stage": [s["stage"] for s in sl], "usable": usable, "shut": shut,
            "single": [nslot[s["stage"]] == 1 for s in sl], "levels": levels, "routes": routes}


def _vanilla_map(sl):
    link = {}
    for i, s in enumerate(sl):
        for ch, e in s["ch"].items():
            vp = e["vpair"]
            if vp is None or i in link:
                continue
            ds = table(ch)[vp[0]]
            j = next((n for n, x in enumerate(sl) if x["stage"] == ds["stage"] and dist(x["mid"], ds["mid"]) < SAME_DOOR), None)
            if j is not None and j not in link and j != i and ch in sl[j]["ch"]:
                link[i], link[j] = j, i
    return link


def fixed_map(seed, on=True, sl=None):
    """The whole game's links {slot: partner} (rando.c rando_map). One stream (seed, Level exits, 0); up to MAP_TRIES
    draws, chapter by chapter:
      0. each gated route of the chapter (in order) without a link between its two levels usable here: a random free
         pair (a < b over the slots, a in one level, b in the other, both usable here); none -> next draw;
      1. join the chapter's groups of levels: the links counted are those open in this chapter and every later one;
         while there are 2+ groups, the candidates are the free usable door pairs (a < b ascending) in two groups, no
         shut door with a one-door level, and (with 3+ groups) the joined group keeps another free door; one of them
         at random (below(count)); none -> next draw;
      2. last chapter: the still-free doors (ascending) shuffled, each from the end paired with the last other one of
         another level (shut / one-door rule); an odd one stays alone (its exit brings you back to it);
      3. map_playable (no level needed first only behind a level an on-gate locks) or the next draw.
    No valid draw -> vanilla. A link is open in a chapter when both its doors can link there."""
    from rando.rng import Rng
    from rando.settings import F_EXITS
    sl = sl or slots()
    if not on:
        return _vanilla_map(sl)
    t = map_tables(sl)
    gates = gate_list(sl)
    n, st, us = len(sl), t["stage"], t["usable"]
    ok_pair = lambda a, b: st[a] != st[b] and not (t["shut"][a] and t["single"][b]) and not (t["shut"][b] and t["single"][a])
    r = Rng(seed, F_EXITS, 0)
    nch = len(CHAPTERS)
    for _ in range(MAP_TRIES):
        link = [-1] * n
        good = True
        for ci in range(nch):
            later = ((1 << nch) - 1) & ~((1 << ci) - 1)
            for rc, ra, rb in t["routes"]:   # (0. the chapter's gated routes)
                if rc != ci:
                    continue
                if any(link[a] >= 0 and {st[a], st[link[a]]} == {ra, rb} and (us[a] & us[link[a]]) >> ci & 1 for a in range(n)):
                    continue
                cand = [(a, b) for a in range(n) for b in range(a + 1, n) if link[a] < 0 and link[b] < 0
                        and us[a] >> ci & 1 and us[b] >> ci & 1 and {st[a], st[b]} == {ra, rb} and ok_pair(a, b)]
                if not cand:
                    good = False
                    break
                a, b = cand[r.below(len(cand))]
                link[a], link[b] = b, a
            if not good:
                break
            root = {}
            def find(x):
                while root.setdefault(x, x) != x:
                    x = root[x]
                return x
            for a in range(n):
                if link[a] > a and us[a] & us[link[a]] & later == later:
                    root[find(st[a])] = find(st[link[a]])
            while True:
                groups = {find(x) for x in t["levels"][ci]}
                if len(groups) == 1:
                    break
                free = [i for i in range(n) if link[i] < 0 and us[i] >> ci & 1]
                cand = []
                for x in range(len(free)):
                    for y in range(x + 1, len(free)):
                        a, b = free[x], free[y]
                        ga, gb = find(st[a]), find(st[b])
                        if ga == gb or not ok_pair(a, b):
                            continue
                        if len(groups) > 2 and not any(c != a and c != b and find(st[c]) in (ga, gb) for c in free):
                            continue
                        cand.append((a, b))
                if not cand:
                    good = False
                    break
                a, b = cand[r.below(len(cand))]
                link[a], link[b] = b, a
                root[find(st[a])] = find(st[b])
            if not good:
                break
        if not good:
            continue
        free = [i for i in range(n) if link[i] < 0]
        r.shuffle(free)
        while len(free) >= 2:
            a = free.pop()
            b = next((x for x in reversed(free) if ok_pair(a, x)), None)
            if b is None:
                continue
            free.remove(b)
            link[a], link[b] = b, a
        if not map_playable(link, t, gates):   # (3. a level needed first behind a locked level: next draw)
            continue
        return {i: j for i, j in enumerate(link) if j >= 0}
    return _vanilla_map(sl)


def open_mask(sl=None):
    """Per slot the chapter-index mask where it is a vanilla open door (not closed, gated, a send-back zone or a story
    exit): Level exits Per chapter shuffles only those (rando.c rd_slot.open)."""
    sl = sl or slots()
    return [sum(1 << n for n, ch in enumerate(CHAPTERS) if ch in s["ch"] and s["ch"][ch]["state"] == "open"
                and not s["ch"][ch]["story"]) for s in sl]


def chapter_map(seed, ci, sl=None):
    """Level exits Per chapter (LE1 rebuilt, user 2026-11-27; rando.c chapter_map): chapter index ci's links {slot:
    partner}: the vanilla map, but the doors open in vanilla there whose vanilla partner is open too are reshuffled
    inside their component (the levels those doors join in vanilla), so the levels you can reach stay vanilla's.
    Components in order of their first slot; each its stream (seed, Level exits, 1 + ci * 16 + component), up to
    MAP_TRIES Fisher-Yates draws of its slots (ascending) paired in order (0-1, 2-3 ...): the first with no pair inside
    one level and the component's levels connected by the new links; none -> vanilla."""
    from rando.rng import Rng
    from rando.settings import F_EXITS
    sl = sl or slots()
    van = _vanilla_map(sl)
    op = open_mask(sl)
    st = [s["stage"] for s in sl]
    link = dict(van)
    sh = [i for i in range(len(sl)) if i in van and op[i] >> ci & 1 and op[van[i]] >> ci & 1]
    root = {}
    def find(x):
        while root.setdefault(x, x) != x:
            x = root[x]
        return x
    for i in sh:
        root[find(st[i])] = find(st[van[i]])
    done = set()
    comp = 0
    for i in sh:
        if i in done:
            continue
        g = find(st[i])
        mem = [x for x in sh if find(st[x]) == g]
        done |= set(mem)
        r = Rng(seed, F_EXITS, 1 + ci * 16 + comp)
        comp += 1
        for _ in range(MAP_TRIES):
            arr = list(mem)
            r.shuffle(arr)
            pairs = [(arr[k], arr[k + 1]) for k in range(0, len(arr) - 1, 2)]
            if any(st[a] == st[b] for a, b in pairs):
                continue
            r2 = {}
            def f2(x):
                while r2.setdefault(x, x) != x:
                    x = r2[x]
                return x
            for a, b in pairs:
                r2[f2(st[a])] = f2(st[b])
            if len({f2(st[x]) for x in mem}) != 1:
                continue
            for a, b in pairs:
                link[a], link[b] = b, a
            break
    return link


LEVEL_KEY = 200   # (level_map's streams: (seed, Level exits, LEVEL_KEY + level), clear of Per chapter's 1..128)


def level_map(seed, sl=None):
    """Level exits Same levels (user 2026-11-27; rando.c level_map): the vanilla map with each level's doors shuffled
    among themselves, so every level keeps its vanilla destination levels (Garage: Dogenzaka, Terminal, Rokkaku, 99th)
    but on other doors of it; one map for the whole game. A level's door p takes the place of its door a: every vanilla
    link (a, b) becomes (perm(a), perm(b)). Send-back zones and opened closed doors are in the pool (they can get a
    link; a door left without one pushes back). A door only takes a link it can hold in every chapter the vanilla link
    is open (usable there), so each chapter's destinations stay vanilla's. Levels in order of their first slot, each
    with 2+ doors its stream (seed, Level exits, LEVEL_KEY + n, n counting every level), up to MAP_TRIES Fisher-Yates
    draws of its slots (ascending: mem[k] -> arr[k]); none valid -> that level vanilla."""
    sl = sl or slots()
    van = _vanilla_map(sl)
    perm = level_perm(seed, sl)
    return {perm[a]: perm[b] for a, b in van.items()}


def level_perm(seed, sl=None):
    """level_map's door permutation [slot -> the slot taking its place] (rando.c level_perm; FOLLOW story exits go with
    it: the story exit of vanilla door v is on door perm[v])."""
    from rando.rng import Rng
    from rando.settings import F_EXITS
    if seed in _PERM:
        return _PERM[seed]
    sl = sl or slots()
    van = _vanilla_map(sl)
    us = map_tables(sl)["usable"]
    need = [us[i] & us[van[i]] if i in van else 0 for i in range(len(sl))]
    perm = list(range(len(sl)))
    order = []
    for s in sl:
        if s["stage"] not in order:
            order.append(s["stage"])
    for n, st in enumerate(order):
        mem = [i for i, s in enumerate(sl) if s["stage"] == st]
        if len(mem) < 2:
            continue
        r = Rng(seed, F_EXITS, LEVEL_KEY + n)
        for _ in range(MAP_TRIES):
            arr = list(mem)
            r.shuffle(arr)
            if all(us[p] & need[a] == need[a] for a, p in zip(mem, arr)):
                for a, p in zip(mem, arr):
                    perm[a] = p
                break
    _PERM[seed] = perm
    return perm


_PERM = {}


_LINKS = {}


def tokyo_open(opt):
    """TL1: the Tokyo Line door is a normal door in Ch8 (rando.c tokyo_open): Fixed map + Chapter 8 Custom."""
    from rando.settings import F_CH8, F_EXITS
    return len(opt) > max(F_EXITS, F_CH8) and opt[F_EXITS] == 2 and opt[F_CH8] == 1


def tokyo_node(d, m=None):
    """TL1: the offset of 0875's push-back node on the Tokyo Line zone (node 74 on +zone -lock), or None."""
    _, _, tm, _, zs, lock = rando_map()["tokyo"]
    if m is not None and m != tm:
        return None
    for n in nodes(d):
        if n["block"] == 388 and n["type"] == 74 and (zs | ON) in n["A"] and lock in n["A"]:
            return n["offset"]
    return None


def links(seed, mode, ci, sl=None):
    """The links Level exits uses in chapter index ci (rando.c rando_links): mode 0 Vanilla = the vanilla map,
    1 Per chapter = chapter_map, 2 Fixed map = fixed_map, 3 Same levels = level_map (cached)."""
    key = (seed, mode, ci if mode == 1 else 0)
    if key not in _LINKS:
        _LINKS[key] = (chapter_map(seed, ci, sl) if mode == 1 else level_map(seed, sl) if mode == 3
                       else fixed_map(seed, mode == 2, sl))
    return _LINKS[key]


def chapter_lines(seed):
    """Per chapter's spoiler: each chapter's reshuffled links (both doors by level and vanilla destination)."""
    from level_doc import STAGES
    sl = slots()
    van = _vanilla_map(sl)
    op = open_mask(sl)
    def nm(st):
        v = STAGES.get(st, str(st))
        return v[0] if isinstance(v, tuple) else str(v)
    def door(i):
        return f"[{i}] {nm(sl[i]['stage'])} (door to {nm(sl[van[i]]['stage'])})"
    out = []
    for ci, ch in enumerate(CHAPTERS):
        m = links(seed, 1, ci, sl)
        rows = [f"    {door(i):52} <-> {door(j)}" for i, j in sorted(m.items())
                if i < j and op[i] >> ci & 1 and op[j] >> ci & 1 and van.get(i) != j]
        out.append(f"  Chapter {ch}: " + ("" if rows else "vanilla"))
        out += rows
    return out


def map_lines(seed, on=True, mode=2):
    """The map as the spoiler shows it: each link once, its doors by level and vanilla destination, the chapter it
    opens (and where it is shut). mode 3 = Same levels (level_map), else the Fixed map (on) / vanilla."""
    from level_doc import STAGES
    sl = slots()
    m = level_map(seed, sl) if mode == 3 else fixed_map(seed, on, sl)
    def nm(st):
        v = STAGES.get(st, str(st))
        return v[0] if isinstance(v, tuple) else str(v)
    van = _vanilla_map(sl)
    def door(i):
        s = sl[i]
        to = f"door to {nm(sl[van[i]]['stage'])}" if i in van else "closed door"
        return f"[{i}] {nm(s['stage'])} ({to})"
    out = []
    for i in sorted(m):
        j = m[i]
        if i < j:
            opens = [ch for ch in CHAPTERS if is_open(sl, i, j, ch)]
            shut = [c for c in CHAPTERS if opens and c >= opens[0] and c not in opens]
            out.append(f"  Ch{opens[0] if opens else '-'}  {door(i):52} <-> {door(j)}"
                       + (f"  (shut in Ch{', '.join(str(c) for c in shut)})" if shut else ""))
    out.sort(key=lambda x: x[:6])
    alone = [i for i in range(len(sl)) if i not in m]
    if alone:
        out.append("  alone (brings you back): " + ", ".join(door(i) for i in alone))
    for n, v, sg, typ, to, sp in rando_map()["stories"]:   # (the story exits that follow their door's link)
        hs = story_doors(seed, mode if on else 0, n, v, sl)
        out.append(f"  Ch{CHAPTERS[n]} story exit to mssn{to:04d} (flag {sg & 0x7FFFF:#x} on): "
                   + (f"every door into {nm(sl[van[v]]['stage'])}: " if len(hs) > 1 else "")
                   + ", ".join(door(h) for h in hs))
    if mode in (2, 3) and on and sewer_gated(m, SEWER_CI, sl):
        out.append(f"  Ch{CHAPTERS[SEWER_CI]} the Bottom Point's links are gated until the sewer switches are done "
                   f"(flag {SEWER_SIG & 0x7FFFF:#x} on)")
    return out


def story_door(seed, mode, n, v, sl=None):
    """The door holding the story exit of vanilla door v in chapter index n (rando.c story_door): Same levels perm[v].
    A story exit into a level that isn't one of the chapter's (Ch7 Sewage -> FRZ 0750; FRZ is a level from Ch8) sits
    on the door the map links to that level's door (user 2026-12-05, seed 36b39ce3 Fixed map: the FRZ mission started
    at a Sewage door linked elsewhere, "players must find any FRZ entrance"), when it's usable in the chapter; else v."""
    if mode == 3:
        return level_perm(seed, sl)[v]
    rs = rando_map()["slots"]
    vp = rs[v]["vpair"]
    if mode and vp < len(rs) and not rs[vp]["usable"] >> n & 1:
        h = links(seed, mode, n, sl).get(vp)
        if h is not None and h < len(rs) and rs[h]["usable"] >> n & 1:
            return h
    return v


def story_doors(seed, mode, n, v, sl=None):
    """Every door holding the story exit of vanilla door v in chapter index n (rando.c story_holds): a story exit into
    a level of its own chapter (Ch8 Garage -> 0812; Terminal is a Ch8 level), Level exits not Vanilla (user
    2026-12-05, FRZ2: "players must find any shibuya terminal door"): every door whose link leads into that level
    (the Garage's 0x1e1-off lock goes, rando.c story_unlocks); else [story_door]."""
    rs = rando_map()["slots"]
    vp = rs[v]["vpair"]
    if mode and vp < len(rs) and rs[vp]["usable"] >> n & 1:
        m = links(seed, mode, n, sl)
        return sorted(s for s, q in m.items() if q is not None and q < len(rs) and rs[q]["stage"] == rs[vp]["stage"]
                      and rs[q]["usable"] >> n & 1 and rs[s]["usable"] >> n & 1)
    return [story_door(seed, mode, n, v, sl)]


SEWER_CI, SEWER_SIG = 2, 0x80000 | 0xC29   # (rando.c sewer_gated: Ch3; 0360's "switches done" story flag, bank 1 id 389)


def sewer_gated(link, ci, sl=None):
    """The sewers can't be skipped (user 2026-12-02, SG1; rando.c sewer_gated): vanilla Ch3 leaves Sewage's Bottom
    Point door open, the route (in from Rokkaku-dai, through the switches) keeps you from it. When chapter index ci's
    links let you into Sewage by any door but its vanilla entrance (paired with Rokkaku-dai) or into the Bottom Point
    from anywhere but its vanilla Sewage door, every link into the Bottom Point wants SEWER_SIG."""
    if ci != SEWER_CI:
        return False
    rs = rando_map()["slots"]
    for a, b in link.items():
        if b is None or b >= len(rs) or not (rs[a]["usable"] >> ci & 1 and rs[b]["usable"] >> ci & 1):
            continue
        va = rs[a]["vpair"]
        if rs[a]["stage"] == 21 and rs[b]["stage"] != 21 \
                and not (va < len(rs) and rs[va]["stage"] == 20 and rs[b]["stage"] == 20) \
                and not (rs[b]["stage"] == 23 and b == va):
            return True
        if rs[a]["stage"] == 23 and (rs[b]["stage"] != 21 or b != va):
            return True
    return False


def show_map(seed, on=True, mode=2):
    print("\n".join(map_lines(seed, on, mode)))

_RMAP = None


def push_info(m, zs):
    """Exit zones' signals in file m and whether a node-74 push-back (auto-skate) runs on them: door_exit's bounce
    (the record a no-op, the signals off: the push-back's own move plays, as vanilla's)."""
    ns = nodes(read(m))
    sig = sorted({x & 0x7FFFF for n in ns if n["block"] == 380 and n["type"] == 1 and n["args"][2] in zs for x in n["B"]})
    push = any(n["block"] == 388 and n["type"] == 74 and any((x & 0x7FFFF) in sig for x in n["A"]) for n in ns)
    return (sig, bool(sig) and push)


def rando_map():
    """The randomizer's fixed-map tables and the build's file edits (cached):
    {"slots": [{stage, usable, shut, single, vpair, arrive: [(file, sp)] * 8}], "levels": [[stage]] * 8,
     "routes": [(ci, a, b)], "gates": [(ci, from, to, [sig])], "exits": [(file, k, slot, vanilla target, sp, vanilla
     type, [zone signals], has push-back)],
     "edits": {file: {"open": [k], "ungate": [k], "new_sp": [(x, y, z, deg)], "new_exits": [(zone, record)],
                      "sp0": start point count, "k0": exit count}}}.
    The build (edit_file) opens the main files' closed doors, removes their gates (door_exit checks them), adds the
    new start points and gives every send-back zone its own exit record (252 to its own arrival: with nothing else,
    it brings you back)."""
    global _RMAP
    if _RMAP is not None:
        return _RMAP
    sl = slots()
    t = map_tables(sl)
    van = _vanilla_map(sl)
    op = open_mask(sl)
    edits = {}
    def ed(m):
        if m not in edits:
            d = read(m)
            edits[m] = {"open": [], "ungate": [], "new_sp": [], "new_exits": [], "sp0": struct.unpack_from("<I", d, 64)[0],
                        "k0": len(exits(d))}
        return edits[m]
    out, exs = [], []
    for i, s in enumerate(sl):
        arr = [(0xFFFF, 0xFFFF)] * len(CHAPTERS)
        for n, ch in enumerate(CHAPTERS):
            e = s["ch"].get(ch)
            if e is None:
                continue
            if e["state"] == "zone":
                m = e["arrive"][0] if e["arrive"] else mains(ch)[s["stage"]]
                x = ed(m)
                if e["arrive"]:
                    sp = e["arrive"][1]
                else:
                    sp = x["sp0"] + len(x["new_sp"])
                    x["new_sp"].append(e["new_sp"])
                arr[n] = (int(m), sp)
                k = x["k0"] + len(x["new_exits"])
                x["new_exits"].append((e["zone"], (252, int(m), sp)))
                exs.append((int(m), k, i, int(m), sp, 252) + push_info(m, [e["zone"]]))
                continue
            if e["arrive"]:
                arr[n] = (int(e["arrive"][0]), e["arrive"][1])
            if e["story"]:
                continue
            main = mains(ch)[s["stage"]]
            for m, (k, state, _) in sorted(e["files"].items()):
                rec = exits(read(m))[k]
                exs.append((int(m), k, i, rec[1], rec[2], rec[0]) + push_info(m, exit_zones(read(m), k)))
                if m == main and state == "closed":   # (only the main file's: 0101's, the Ch1 tutorial Garage, stays)
                    ed(m)["open"].append(k)
                if m == main and state == "gated":
                    ed(m)["ungate"].append(k)
        out.append({"stage": s["stage"], "usable": t["usable"][i], "shut": int(t["shut"][i]), "single": int(t["single"][i]),
                    "vpair": van.get(i, 0xFF), "open": op[i], "arrive": arr})
    stories = [(n, i, e["follow"][3], *e["follow"][:3]) for i, s in enumerate(sl) for n, ch in enumerate(CHAPTERS)
               for e in [s["ch"].get(ch)] if e and e.get("follow")]
    tokyo = None   # (TL1: Ch8 Skyscraper's Tokyo Line door, a normal door with Fixed map + Chapter 8 Custom)
    n8 = CHAPTERS.index(TOKYO_CH)
    for i, s in enumerate(sl):
        e = s["ch"].get(TOKYO_CH)
        if e and e["story"] and any(t == TOKYO_TO for t, _ in e["targets"]):
            m = mains(TOKYO_CH)[s["stage"]]
            k = e["files"][m][0]
            rec = exits(read(m))[k]
            sig, push = push_info(m, exit_zones(read(m), k))
            exs.append((int(m), k, i, rec[1], rec[2], rec[0], sig, push))
            tokyo = (i, n8, int(m), k, sig[0], TOKYO_LOCK)
    assert tokyo, "no Tokyo Line door"
    _RMAP = {"slots": out, "levels": t["levels"], "routes": t["routes"], "gates": gate_list(sl), "exits": exs,
             "edits": edits, "stories": stories, "tokyo": tokyo}
    return _RMAP


def skate_sites(cur):
    """The per-seed auto-skate fixes when a FOLLOW story exit moves (rando.c rd_skates / mission_skates, mirror
    rando_ingame.skates_apply): [(file, v, h, offset, value)] in the shipped bytes cur(file): with Same levels and the
    story exit of vanilla door v on door h (level_perm), the u32 at offset becomes value. A door's node 74s (+388, on
    its zone's signal): 'on' / 'off' = also wanting the story signal on / off, 'plain' = only the zone.
      * h with on / off nodes (Ch8 Garage): h's on node skates in (its off node's point), v's on node skates back
        (v's arrival point: v pushes back once the story signal is on);
      * h with one plain node, v with on / off (Ch7 Sewage): the nodes swap zones: v's off (now h's: pushed back
        while 0x191 is off, to h's arrival) and on (skate in, h's point) nodes take h's zone signal, h's plain node
        takes v's zone (skating in at v's point)."""
    sl = slots()
    out = []
    for n, v, sig, typ, to, sp in rando_map()["stories"]:
        ch = CHAPTERS[n]
        st = sl[v]["stage"]
        m = mains(ch)[st]
        d = cur(m)
        ns = nodes(d)
        def zsig(i):
            e = sl[i]["ch"][ch]
            z = e["zone"] if e["state"] == "zone" else exit_zones(read(m), e["k"])[0]
            sg = {x & 0x7FFFF for x in sum((q["B"] for q in ns if q["block"] == 380 and q["type"] == 1 and q["args"][2] == z), [])}
            assert len(sg) == 1, (m, i, sg)
            return sg.pop()
        def kinds(i):
            zg = zsig(i)
            r = {}
            for q in ns:
                if q["block"] != 388 or q["type"] != 74 or (zg | ON) not in q["A"]:
                    continue
                rest = [x for x in q["A"] if x != (zg | ON)]
                key = "plain" if not rest else "on" if rest == [sig] else "off" if rest == [sig & 0x7FFFF] else None
                assert key and key not in r, (m, i, q["A"])
                r[key] = q
            return zg, r
        def arr_sp(i):
            a = rando_map()["slots"][i]["arrive"][n]
            assert a[0] == int(m), (m, i, a)
            return a[1]
        vz, vk = kinds(v)
        for h in range(len(sl)):
            if h == v or sl[h]["stage"] != st or ch not in sl[h]["ch"]:
                continue
            hz, hk = kinds(h)
            if "on" in hk and "off" in hk and "on" in vk:
                out += [(int(m), v, h, hk["on"]["offset"] + 24, hk["off"]["args"][1]),
                        (int(m), v, h, vk["on"]["offset"] + 24, arr_sp(v))]
            elif set(hk) == {"plain"} and "on" in vk and "off" in vk:
                ent = lambda q, zg: q["a_off"] + 4 * q["A"].index(zg | ON)
                out += [(int(m), v, h, ent(vk["off"], vz), hz | ON), (int(m), v, h, vk["off"]["offset"] + 24, arr_sp(h)),
                        (int(m), v, h, ent(vk["on"], vz), hz | ON), (int(m), v, h, vk["on"]["offset"] + 24, hk["plain"]["args"][1]),
                        (int(m), v, h, ent(hk["plain"], hz), vz | ON), (int(m), v, h, hk["plain"]["offset"] + 24, vk["on"]["args"][1])]
            else:
                raise AssertionError((m, v, h, sorted(hk), sorted(vk)))
        a_offs = [q["a_off"] for q in ns if q["block"] == 388 and q["type"] == 74]
        for q in [x for _, x in vk.items()]:   # (a list the swap writes must be its node's own)
            assert a_offs.count(q["a_off"]) == 1, (m, q["a_off"])
    return out + gate_moves(cur)


GATE_MODEL = 1052   # (the doorway gates' placed-object model)
GATE_NEAR = 200.0


GATE_SINK = -100000.0   # (a hidden gate's height)


def gate_moves(cur):
    """The doorways' physical gates go (user 2026-11-30, LE8b: Fixed map, Highway Zero -> Sewage arrived at a gated
    doorway; "just get rid of the gate as long as the bounces work"; before: LE6-LE8 moved them with their door's link
    in Same levels): [V data] placed objects (+140 groups, 48-byte records: x y z floats, rotation, scale ...) of model
    1052 within GATE_NEAR of a door of a level with 2+ doors: Rokkaku's Sewage door [19] (group 3, spawned in Ch2),
    Sewage's Kibogaoka door [25] (group 5, Ch3) and FRZ door [26] (group 6, Ch3-7, Ch7 while 0x191 is off); with
    Level exits not Vanilla their height becomes GATE_SINK (door_exit does the closing: links, story gates, bounces).
    Rows as skate_sites' (file, 0xFF, 0xFF, offset, u32): v = h = 0xFF = any Level exits but Vanilla."""
    sl = slots()
    out = []
    sink = struct.unpack("<I", struct.pack("<f", GATE_SINK))[0]
    for ch in CHAPTERS:
        for st, m in sorted(mains(ch).items()):
            mem = [i for i, x in enumerate(sl) if x["stage"] == st]
            if len(mem) < 2:
                continue
            d = cur(m)
            goff, gcnt = struct.unpack_from("<2I", d, 140)
            for g in range(gcnt):
                lo, cnt = struct.unpack_from("<2I", d, goff + 8 * g)
                for r in range(cnt):
                    rec = lo + 48 * r
                    if struct.unpack_from("<i", d, rec + 36)[0] != GATE_MODEL:
                        continue
                    pos = struct.unpack_from("<3f", d, rec)
                    dv, v = min((((pos[0] - sl[i]["mid"][0]) ** 2 + (pos[2] - sl[i]["mid"][2]) ** 2) ** 0.5, i) for i in mem)
                    if dv <= GATE_NEAR and ch in sl[v]["ch"]:   # (a door out of the shuffle here keeps its gate: VANILLA_GATES)
                        out.append((int(m), 0xFF, 0xFF, rec + 4, sink))
    return out


BOUNCE_IN = 150.0   # (a kind-0 arrival: the bounce point this far in from the door, through the arrival point)


def bounce_targets(sl=None):
    """Where a bounce skates you (user 2026-11-27, LE6: bounces at open doors skated you out of bounds or soft-locked:
    [V code] node 74 (0x59433) copies its start point's walk-to into the runner's +0x98 + 12 * character (game slot
    0x8d points at it), and 168 of the 268 door nodes skate *out* (the walk-in of an open door)): per slot, per
    chapter index, a point inside the level that door_exit writes there on a bounce (rando.c rd_bounce): a send-back
    zone's own push-back walk-to; else the door's arrival walk-to (kind 2: where arriving skates you); else (kind 0)
    BOUNCE_IN in from the door through its arrival point. (0, 0, 0) = none (the door isn't there)."""
    sl = sl or slots()
    rm = rando_map()
    out = []
    for i, s in enumerate(sl):
        row = []
        for n, ch in enumerate(CHAPTERS):
            e = s["ch"].get(ch)
            m, sp = rm["slots"][i]["arrive"][n]
            if e is None or m == 0xFFFF:
                row.append((0.0, 0.0, 0.0))
                continue
            mf = f"{m:04d}"
            if e["state"] == "zone":
                row.append(tuple(walk_to(mains(ch)[s["stage"]], e["push_sp"])))
                continue
            pts = start_points(read(mf))
            if sp < len(pts) and pts[sp][0] == 2:
                row.append(tuple(walk_to(mf, sp)))
                continue
            if sp < len(pts):
                px, py, pz = pts[sp][2], pts[sp][3], pts[sp][4]
            else:   # (a new start point of the build)
                px, py, pz = e["new_sp"][:3]
            mid = s["mid"]
            dx, dz = px - mid[0], pz - mid[2]
            ln = max((dx * dx + dz * dz) ** 0.5, 1.0)
            row.append((mid[0] + dx / ln * BOUNCE_IN, py, mid[2] + dz / ln * BOUNCE_IN))
        out.append(row)
    return out


EXTRA_TRIGGERS = {   # (a new door's extra trigger quads: stage, the door's zone position -> [(end, end)] (x, y, z) player
    # readings on the floor)
    (11, (-477.0, 145.0, -1481.0)): [((-469.2, 79.0, -1578.0), (-499.3, 78.0, -1518.8)),   # (Chuo [17]: one side let you past, user LE8b)
                                     ((-445.0, 78.0, -1523.0), (-445.0, 78.0, -1578.0))],   # (FRZ2b, user 2026-12-05: "the left side of the exit trigger doesn't work, it's just an invisible wall": [D] collision plane x -473 from z -1525 to -1680 (y 90-200), 4 in front of the zone (x -477); this one 28 in front of it, up to the box at x -433 (z -1580..-1620))
}
EXTRA_PAST = 20.0   # (an extra trigger runs this far past each given end; FRZ2's 100 undone: the gap was an invisible wall, FRZ2b)


_MIDS = {}


def _stage_mids():
    """{stage: [(x, z) of each door's zone middle]} (slots(), once)."""
    if not _MIDS:
        for s in slots():
            _MIDS.setdefault(s["stage"], []).append((s["mid"][0], s["mid"][2]))
    return _MIDS


def add_gate_point(d, quad):
    """A new door's pause-map label (gate_point_sites): a +236 gate point at its zone's middle, kind 0 (not drawn:
    rando.c names it), unless a label is within GATE_PT_NEW already."""
    from exits import GATES, GATE_SIZE, gate_points
    mid = zone_mid((None, quad))
    if any(math.dist((p[0], p[2]), (mid[0], mid[2])) < GATE_PT_NEW for _, p in gate_points(d)):
        return
    # (nor when a vanilla label already names this door: its nearest door, as gate_point_sites assigns them. User
    # 2026-12-03, UR4 seed 3c6ef362: names doubled on Sewage's Ch3 map: [25] / [26]'s send-back zones got a new label
    # while their vanilla ones, ~400-450 from the zone at the doorway, were already theirs)
    doors = _stage_mids().get(stage_of(d), [])
    if doors:
        own = min(doors, key=lambda q: math.dist(q, (mid[0], mid[2])))
        for kd, p in gate_points(d):
            if 12 <= kd <= 34:
                near = min(doors, key=lambda q: math.dist(q, (p[0], p[2])))
                if near == own and math.dist(near, (p[0], p[2])) < GATE_PT_NEAR:
                    return
    grow_block(d, GATES, GATE_SIZE, [struct.pack("<i3f", 0, *mid)])


def extra_triggers(d, m, zone, sig):
    """EXTRA_TRIGGERS of the door whose zone is `zone` in file m: each a wall quad (50 below the floor to 300 above),
    facing in as the door's own zone (its normal on the level's side: [V data] Chuo [17]'s points +x, inwards), its
    type-1 condition switching the door's zone signal on (so the push-back, end and door_exit run as for the zone)."""
    from tagmove import orient, quad_normal
    from mission_extras import ZONE_DIR, ZONE_SIZE, zones
    st = stage_of(d)
    mid = zone_mid(zones(d)[zone])
    for (est, emid), lines in EXTRA_TRIGGERS.items():
        if est != st or dist(mid, emid) >= SAME_DOOR:
            continue
        zone_normal = quad_normal(zones(d)[zone][1])   # (orient's own convention: FRZ2c, the old (q1-q0)x(q3-q0) was the
        # opposite one, so every extra trigger faced out and only fired coming in: user "still skating against an invisible wall")
        for (x1, f1, z1), (x2, f2, z2) in lines:
            dx, dz = x2 - x1, z2 - z1
            ln = max((dx * dx + dz * dz) ** 0.5, 1.0)
            ux, uz = dx / ln, dz / ln
            p1 = (x1 - ux * EXTRA_PAST, z1 - uz * EXTRA_PAST)
            p2 = (x2 + ux * EXTRA_PAST, z2 + uz * EXTRA_PAST)
            q = [(p1[0], f1 - 50, p1[1]), (p2[0], f2 - 50, p2[1]), (p2[0], f2 + 300, p2[1]), (p1[0], f1 + 300, p1[1])]
            nx, nz = -uz, ux   # (the side the door's zone faces)
            if nx * zone_normal[0] + nz * zone_normal[2] < 0:
                nx, nz = -nx, -nz
            q = orient(q, (nx, 0.0, nz))
            if len(zones(d)) >= 20:
                raise ValueError(f"{m}: 20 event zones already (the game's limit)")
            z = grow_block(d, ZONE_DIR, ZONE_SIZE, [struct.pack("<12f", *[v for c in q for v in c])])
            cond = node([], [sig | ON], 1, [0, 1, z], d)
            last = max((n["index"] for n in nodes(d) if n["block"] == 380 and n["type"] == 1), default=-1)
            grow_block(d, 380, 84, [cond], at=last + 1)
    enable_new_zones(d)


SHORT_NAMES = {0: "Garage", 10: "Terminal", 11: "Chuo", 12: "Dogenzaka", 13: "Hikage", 20: "Rokkaku", 21: "Sewage",
               22: "Kibogaoka", 23: "Bottom Pt", 24: "FRZ", 30: "99th St", 31: "Dino", 32: "Stadium", 33: "Hwy Zero",
               34: "Pharaoh"}   # (the in-game spoiler log's level names (rando.c rd_lvl_name, < 12): glyph budget)


def door_labels(sl=None):
    """The in-game spoiler log's door names (rando.c rd_door_lbl, < 14 characters), per slot: "to <its vanilla
    partner's level>" (a second one of a level to the same level numbered), a door with none "extra n" (the send-back
    zones made doors: Dogenzaka [11], Chuo [16-18], Highway Zero [32-34])."""
    sl = sl or slots()
    van = _vanilla_map(sl)
    out, seen = [], {}
    for i, s in enumerate(sl):
        base = f"to {SHORT_NAMES.get(sl[van[i]]['stage'], '?')}" if i in van else "extra"
        key = (s["stage"], base)
        seen[key] = seen.get(key, 0) + 1
        n = seen[key]
        out.append(base if base != "extra" and n == 1 else f"{base} {n}")
    return out


SKATE_OUT = 200.0   # (a skate-out target this far out from the door's zone)


SKATE_CLEAR, SKATE_MIN = 30.0, 30.0   # (a straight skate-out stops this short of a wall; never shorter than SKATE_MIN)


def skate_reach(stage, mid, ux, uz):
    """How far a straight skate-out (SKATE_OUT) can go from a door's zone (SG2): the stage's collision along it, 12
    above the floor at the zone; a wall hit (not a slope: Dogenzaka [11]'s rising street stays) = SKATE_CLEAR short of
    it: Chuo [17] (wall at 96), Highway Zero [32] (165) / [33] (175)."""
    from level_doc import stage_file
    from tagmove import Collision
    if ("col", stage) not in _FLOORS:
        _FLOORS[("col", stage)] = Collision(stage_file(stage))
    c = _FLOORS[("col", stage)]
    fh = c.raycast((mid[0], mid[1] + 60.0, mid[2]), (0.0, -1.0, 0.0), 300.0)
    y = (mid[1] + 60.0 - fh[0] if fh else mid[1]) + 12.0
    h = c.raycast((mid[0], y, mid[2]), (ux, 0.0, uz), SKATE_OUT)
    return SKATE_OUT if h is None or abs(h[1][1]) > 0.5 else max(h[0] - SKATE_CLEAR, SKATE_MIN)   # (a slope: as before)


def vanilla_skate_out(s, inside):
    """A door's own vanilla skate-out (rd_skate_out's first choice): over the chapters where the door is one of its
    main file's exits (not a send-back zone), the walk-to of a node 74 on its zone that lies out of the door (against
    `inside`, the zone -> bounce point direction); None if no chapter has one."""
    mid = s["mid"]
    for ch, e in sorted(s["ch"].items()):
        m = mains(ch)[s["stage"]]
        if e["state"] == "zone" or m not in e["files"]:
            continue
        d = read(m)
        zl = exit_zones(d, e["k"])
        ns = nodes(d)
        sig = {x & 0x7FFFF for nd in ns if nd["block"] == 380 and nd["type"] == 1 and nd["args"][2] in zl for x in nd["B"]}
        for nd in ns:
            if nd["block"] == 388 and nd["type"] == 74 and any((x & 0x7FFFF) in sig for x in nd["A"]):
                w = walk_to(m, nd["args"][1])
                if (w[0] - mid[0]) * inside[0] + (w[2] - mid[2]) * inside[1] < 0:
                    return tuple(w)
    return None


def skate_out_targets(sl=None):
    """Where a door's auto-skate goes when its link takes you (user 2026-11-30, LE8b: "a lot of exits, when hitting
    the triggers it plays the skate in animation instead of skate-out"): [V data] node 74 skates you to its point's
    walk-to (rd_bounce's note); the open doors' points lie out past the door, but the new doors' (send-back zones)
    and the opened closed / gated doors' are their push-back's, inside. Per slot, per chapter index (rando.c
    rd_skate_out): when the main file's node 74 on the door's zone skates in (its walk-to on the bounce point's side),
    SKATE_OUT out from the zone through it, the opposite way of the bounce point, at the bounce point's height; else
    (0, 0, 0) (the vanilla skate-out stays)."""
    sl = sl or slots()
    rm = rando_map()
    bt = bounce_targets(sl)
    from mission_extras import zones
    out = []
    for i, s in enumerate(sl):
        row = []
        for n, ch in enumerate(CHAPTERS):
            e = s["ch"].get(ch)
            b = bt[i][n]
            if e is None or b == (0.0, 0.0, 0.0):
                row.append((0.0, 0.0, 0.0))
                continue
            m = mains(ch)[s["stage"]]
            d = read(m)
            zl = [e["zone"]] if e["state"] == "zone" else exit_zones(d, e["k"]) if m in e["files"] else []
            ns = nodes(d)
            sig = {x & 0x7FFFF for nd in ns if nd["block"] == 380 and nd["type"] == 1 and nd["args"][2] in zl for x in nd["B"]}
            mid = s["mid"]
            bx, bz = b[0] - mid[0], b[2] - mid[2]
            inward = False
            for nd in ns:
                if nd["block"] == 388 and nd["type"] == 74 and any((x & 0x7FFFF) in sig for x in nd["A"]):
                    w = walk_to(m, nd["args"][1])
                    if (w[0] - mid[0]) * bx + (w[2] - mid[2]) * bz > 0:
                        inward = True
            if not inward:
                row.append((0.0, 0.0, 0.0))
                continue
            # (SG2, user 2026-12-02: Sewage's FRZ door [26] Ch4 -> Kibogaoka skated into the pipe's dead end 75 past the
            # zone: the pipe bends. The door's own vanilla skate-out from a chapter where it is open (0635 / 0835: sp 6
            # (857.9, 10, 316.6)) first; else SKATE_OUT straight out)
            van = vanilla_skate_out(s, (bx, bz))
            ln = max((bx * bx + bz * bz) ** 0.5, 1.0)
            ux, uz = -bx / ln, -bz / ln
            row.append(van or (mid[0] + ux * (r := skate_reach(s["stage"], mid, ux, uz)), b[1], mid[2] + uz * r))
        out.append(row)
    return out


def edit_file(m, data):
    """The build's Level exits edits of file m (rando_map "edits"), on its current bytes; returns the new bytes."""
    from exits import EXITS, SIZE, add_start_point, open_entrance
    e = rando_map()["edits"].get(m)
    if not e:
        return data
    d = bytearray(data)
    assert struct.unpack_from("<I", d, 64)[0] == e["sp0"] and len(exits(d)) == e["k0"], m   # (no other edit before)
    for k in e["open"] + e["ungate"]:
        open_entrance(d, k)
    for k in e["ungate"]:   # (the end's story inputs go too: only the zone's signal stays)
        zs = set(exit_zones(d, k))
        sig = {x & 0x7FFFF for n in nodes(d) if n["block"] == 380 and n["type"] == 1 and n["args"][2] in zs for x in n["B"]}
        for n in nodes(d):
            if n["block"] == 396 and n["type"] == 230 and n["args"][0] == k:
                keep = [x for x in n["A"] if (x & 0x7FFFF) in sig]
                if keep and len(keep) < len(n["A"]):
                    write_list(d, n, "A", keep)
    for x, y, z, deg, *walk in e["new_sp"]:
        add_start_point(d, x, y, z, deg, walk or None)
    for zone, (typ, to, sp) in e["new_exits"]:
        k = grow_block(d, EXITS, SIZE, [struct.pack("<3i14i", typ, to, sp, *([0] * 14))])
        ns = nodes(d)
        sig = sorted({x & 0x7FFFF for n in ns if n["block"] == 380 and n["type"] == 1 and n["args"][2] == zone for x in n["B"]})
        assert sig, (m, zone)
        for n in ns:   # (the push-back no longer cancels it)
            if n["block"] == 388 and n["type"] == 74 and any((x & 0x7FFFF) in sig for x in n["A"]) and n["B"] \
                    and all((x & 0x7FFFF) in sig for x in n["B"]):
                struct.pack_into("<I", d, n["offset"] + 12, 0)
            if n["block"] == 388 and n["type"] == 74 and any((x & 0x7FFFF) in sig for x in n["A"]):
                # (nor plays Professor K's "Hey..." radio: [V code] node 74's args[2] (+0x1c) on -> fn_4d790(1, 0x200)
                # then the voice object (game object 0xc) line 0x31; set on exactly the 7 new doors (Dogenzaka [11],
                # Chuo [16-18], Highway Zero [32-34]), user 2026-11-30)
                struct.pack_into("<i", d, n["offset"] + 28, 0)
        ends = [n for n in nodes(d) if n["block"] == 396 and n["type"] == 230 and any((x & 0x7FFFF) in sig for x in n["A"])]
        if ends:   # (a 'leave' exit on this zone (Dogenzaka's, Highway Zero Ch8's): its end takes the new record)
            for n in ends:   # (and loses an input wanting the signal off: the lock open_entrance drops, GATE3)
                struct.pack_into("<i", d, n["offset"] + 20, k)
                keep = [x for x in n["A"] if x & ON or (x & 0x7FFFF) not in sig]
                if len(keep) < len(n["A"]):
                    write_list(d, n, "A", keep)
        else:
            end = node([sig[0] | ON], [], 230, [k], d)
            grow_block(d, 396, 84, [end])
        extra_triggers(d, m, zone, sig[0])
        add_gate_point(d, zones(d)[zone][1])
    return bytes(d)


GUIDE_KIND = {0: 22, 10: 0, 11: 1, 12: 2, 13: 3, 20: 4, 21: 5, 22: 6, 23: 7, 24: 8, 30: 9, 31: 10, 32: 11, 33: 12, 34: 13}
# (a level's guide-arrow label, routes.GUIDE_LABELS; from the vanilla files: each door's arrow names its vanilla
# partner's level, 2026-11-27; 23 = no arrow, as the vanilla closed doors and send-back zones have)
SEWER_SIDE_KIND = 16   # (sprnorm.SEWER_SIDE: "Rokkaku-dai Heights (sewer-side)" on kind 16, the unused 2nd Shibuya Terminal)


def slot_kinds(sl=None):
    """Doors whose arrow gets a label of their own instead of their level's (rando.c rd_slot_kind): {slot: kind}.
    Rokkaku-dai's sewer doorway (user 2026-12-06, v0.8: in Ch2 it stays gated while the level's other door is open,
    so an arrow naming plain "Rokkaku-dai Heights" was confusing) -> "Rokkaku-dai Heights (sewer-side)", on the arrow
    and the pause map (user: "add it to the pause map too"; sprnorm.MAP_SEWER_SIDE)."""
    sl = sl or slots()
    vs, _, vm = VANILLA_GATES[0]
    out = {i: SEWER_SIDE_KIND for i, s in enumerate(sl) if s["stage"] == vs and dist(s["mid"], vm) < SAME_DOOR}
    assert len(out) == 1, out
    return out


GUIDE_NEAR = 400.0


def guide_sites():
    """The guide arrows of the doors (rando.c rd_guides, mission_guides): [(file, slot, guide index)]: in every story
    file of a chapter, each guide area whose target is within 400 (x / z) of a door of that level usable there (the
    nearest)."""
    import math
    from routes import guides
    sl = slots()
    out = []
    for ch in CHAPTERS:
        for m in files(ch):
            try:
                st = stage_of(read(m))
                gs = guides(read(m))
            except Exception:
                continue
            for g, (_, _, tg, _) in enumerate(gs):
                c = [(math.dist((tg[0], tg[2]), (s["mid"][0], s["mid"][2])), i) for i, s in enumerate(sl)
                     if s["stage"] == st and ch in s["ch"]]
                if c and min(c)[0] < GUIDE_NEAR:
                    out.append((m, min(c)[1], g))
    return out


GATE_PT_NEAR = 700.0   # (a pause-map label to its door: the nearest door of the level within this (x / z))
GATE_PT_NEW = 150.0    # (a new door with no label within this gets one)


def gate_point_sites(cur=None):
    """The pause map's exit labels (user 2026-11-30: "make the 3d map text fit the randomized exits"): [V code] the
    pause map (fn_1145f0) draws mission +0x1060 / +0x105c = the header's +236 / +240 "exit gate points" (kind, x, y,
    z), sprite [page +0xa8 + 4 * kind]; kinds 12-34 = the 23 level-name sprites (0xbe-0xd4) in guide-label order
    (kind = 12 + GUIDE_KIND: 324 of the vanilla labels name their door's vanilla partner), 0 = not drawn. [(file,
    slot, label index)]: every story file of a chapter, each label (kind 12-34) within GATE_PT_NEAR of a door of that
    level usable there (the nearest). rando.c mission_guides / rando_ingame.guides_apply set them as the arrows
    (12 + the arrow's kind; no arrow (23) -> 0). cur(file) = the shipped bytes (the build adds the new doors' labels)."""
    from exits import gate_points
    cur = cur or read
    sl = slots()
    out = []
    for ch in CHAPTERS:
        for m in files(ch):
            try:
                d = cur(m)
                st = stage_of(d)
                gp = gate_points(d)
            except Exception:
                continue
            for g, (kd, p) in enumerate(gp):
                if not (12 <= kd <= 34 or kd == 0):
                    continue
                c = [(math.dist((p[0], p[2]), (x["mid"][0], x["mid"][2])), i) for i, x in enumerate(sl)
                     if x["stage"] == st and ch in x["ch"]]
                if c and min(c)[0] < GATE_PT_NEAR:
                    out.append((m, min(c)[1], g))
    return out


def show(ch):
    from level_doc import STAGES
    doors = table(ch)
    print(f"Chapter {ch}: {len(doors)} doors")
    for i, d in enumerate(doors):
        name = STAGES.get(d["stage"], (str(d["stage"]),))[0] if isinstance(STAGES.get(d["stage"]), tuple) else str(STAGES.get(d["stage"], d["stage"]))
        st = " ".join(f"{m}:{k}" + ("" if s == "open" else "/" + s) + ("" if s != "gated" else "(" + ",".join(hex(x) for x in e) + ")") for m, (k, s, e) in sorted(d["files"].items()))
        tg = " ".join(f"{t} sp{sp}" for t, sp in sorted(d["targets"]))
        p = d["pair"]
        back = doors[p[0]]["pair"][0] == i if p and doors[p[0]]["pair"] else False
        print(f"  {i:2d} {name[:28]:28s} ({d['mid'][0]:6.0f} {d['mid'][1]:5.0f} {d['mid'][2]:6.0f}) -> {tg:20s} "
              f"pair {p[0] if p else '-':>2} ({p[1] if p else 0:4.0f}){' mutual' if back else ''}  [{st}]")


def main(argv):
    if len(argv) >= 2 and argv[1] == "map":
        how = argv[3] if len(argv) > 3 else ""   # ("vanilla", "same" = Level exits Same levels)
        show_map(int(argv[2], 16) if len(argv) > 2 else 0x1234ABCD, how != "vanilla", 3 if how == "same" else 2)
    elif len(argv) >= 2 and argv[1] == "table":
        for ch in ([int(argv[2])] if len(argv) > 2 else [1, 2, 3, 4, 6, 7, 8, 9]):
            show(ch)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
