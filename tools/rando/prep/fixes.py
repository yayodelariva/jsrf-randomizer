"""Build time: fixes of single missions (tutorial demos, Garam's void, shortcuts, the Poison Jam intro, Jet Tech, Gouji)."""
import os
import struct

from mission_header import MISSION_DIR
from build_options import OPTIONS
from rando.settings import LOAD_DIR, ROOT
from rando.prep.clutch import clutch_clock_prep, clutch_leave_prep


def lesson_demo_prep(t, read):
    """Roboy's Handplant demo 3413 can't be skipped (user: skipping restarted the lesson 3409). Its end 249 [300] takes exit 0
    on A / Start once scene 300 was seen (every scene counts as seen on our XBEs, skip_cutscenes) without setting +0x51,
    which only the demo's normal end 230 sets; 3409 reads +0x51 to go on to its 2nd part. Node 396/1 becomes a
    separator (-1), as 3409's 396/3: the demo plays to its end."""
    from events import nodes
    d = bytearray(t["rooms"].get("3413") or read("3413"))
    n = next(n for n in nodes(d) if (n["block"], n["index"]) == (396, 1))
    assert n["type"] == 249 and n["args"][0] == 300
    struct.pack_into("<i", d, n["offset"] + 16, -1)
    t["rooms"]["3413"] = bytes(d)
    clutch_leave_prep(t, read)
    clutch_clock_prep(t, read)


GARAM_VOID = ("0360", "0361")   # (Chapter 3's sewers 0360 (before the tutorial; user, MG2b: "i also want it before that") and
#  Garam's halfpipe / Handplant test 0361: the same stage and the same 12 vanilla planes)
GARAM_VOID_Y = -190.0   # (the pipe's bottom is -160; nothing below it down to -760 in the plane's area [V data])
GARAM_VOID_AREA = (-420.0, 40.0, -960.0, 60.0)   # (x min, x max, z min, z max: the pipe (x -250..-165, z -930..30) + its sides)
GARAM_VOID_RETURN = (-210.1, -160.0, -391.9, 0.4)   # (user's QS reading: the pipe's floor, facing 0.4)


def garam_void_prep(t, read):
    """Garam's Handplant test 0361 (user, 2026-11-20): a player can clip out of the sewer pipe (a reading behind its west
    wall: (-258.9, -158.9, -144.0), falling, no floor below) and fell to the vanilla void floor (plane 11, y -422.8),
    which returns to the mission start (64.7, 0, 44.4). A new out-of-bounds plane (+244, kind 2 = the void return:
    fade, back at the plane's point, void damage) at y -190 under the pipe and its sides returns to the pipe's floor at
    the user's reading. Entry: kind, quad list, 1, 0, x, y, z, rotation x / y / z as ints (65536 = 360 degrees; player
    +0x3f4..+0x3fc -> +0x10e8.., the y rotation read by fn_14c620 [V code 0x806f2, 0x92750]), 0. Corners in vanilla
    plane 11's order (normal up: crossing it falling). Registered by an action 108 [index] next to 0361's own (block
    372, nodes 26-37, no inputs)."""
    for m in GARAM_VOID:
        garam_void_one(t, read, m)


def garam_void_one(t, read, m):
    from events import append, grow_block, nodes
    d = bytearray(t["rooms"].get(m) or read(m))
    off, n = struct.unpack_from("<2I", d, 244)
    regs = [x for x in nodes(d) if x["type"] == 108]
    assert n == 12 and [x["args"][0] for x in regs] == list(range(12)), (n, [x["args"][0] for x in regs])
    x0, x1, z0, z1 = GARAM_VOID_AREA
    y = GARAM_VOID_Y
    quad = append(d, struct.pack("<12f", x0, y, z1, x0, y, z0, x1, y, z0, x1, y, z1))
    rx, ry, rz, ra = GARAM_VOID_RETURN
    yaw = int(round(ra * 65536 / 360)) & 0xFFFF
    k = grow_block(d, 244, 48, [struct.pack("<4I3f4i", 2, quad, 1, 0, rx, ry, rz, 0, yaw, 0, 0)])
    # (registered FIRST (MG2b): the manager tests its planes in registration order and the first one crossed wins
    # (fn_24ae0 [V code]); in MG2 it was last, and a fall that crossed both floors in one frame took vanilla plane
    # 11's return (user: back at the mission start))
    first = regs[0]
    node = bytearray(d[first["offset"]:first["offset"] + 84])
    struct.pack_into("<i", node, 20, k)   # (args[0])
    grow_block(d, first["block"], 84, [bytes(node)], at=first["index"])
    if OPTIONS.on("garam_void_cans"):
        from items import add_cans
        cy, pts = y + 5.0, []
        for i in range(9):   # (the 4 edges, 8 steps each, corners once)
            fx = x0 + (x1 - x0) * i / 8
            fz = z0 + (z1 - z0) * i / 8
            pts += [(fx, cy, z0), (fx, cy, z1)] + ([(x0, cy, fz), (x1, cy, fz)] if 0 < i < 8 else [])
        add_cans(d, pts, kind=0)
    t["rooms"][m] = bytes(d)


# the sewers' other ways in (start points 8 = the Bottom Point, 9, 10): each a tunnel 72 wide (floor 10, ceiling 120 [V data]) into the
# main hall: (x, z min, z max, the way in along x)
GARAM_GATES = ((-30.0, 114.0, 186.0, 1), (-30.0, 294.0, 366.0, 1), (665.0, 204.0, 276.0, -1))


def garam_start_prep(t):
    """Garam's Handplant tutorial from every entrance (user, 2026-12-18): 0360 starts it when the player falls through zone 5,
    flat over the halfpipe (x -310..-59, z -646..-278, y -43): sure from Rokkaku (start point 7, into the pipe), missed from the
    other doors (shuffled Level exits). A gate across each of their tunnels does the same: its own condition 1, a copy of zone
    5's node (+0x328 -> -0x328, +0x330; so the first one crossed is the only one) right after it, in its node group."""
    from events import ON, enable_new_zones, grow_block, nodes
    from mission_extras import ZONE_DIR, ZONE_SIZE, zones
    from tagmove import orient
    d = bytearray(t["rooms"]["0360"])   # (garam_void_prep's)
    src = [n for n in nodes(d) if n["block"] == 380 and n["type"] == 1 and n["args"][2] == 5]
    assert len(src) == 1 and src[0]["A"] == [0x328 | ON] and len(zones(d)) == 7, "0360 isn't vanilla here"
    quads = [orient([(x, -40.0, z0), (x, -40.0, z1), (x, 160.0, z1), (x, 160.0, z0)], (-way, 0.0, 0.0))
             for x, z0, z1, way in GARAM_GATES]
    first = grow_block(d, ZONE_DIR, ZONE_SIZE, [struct.pack("<12f", *[v for c in q for v in c]) for q in quads])
    recs = []
    for i in range(len(quads)):
        rec = bytearray(d[src[0]["offset"]:src[0]["offset"] + 84])
        struct.pack_into("<i", rec, 28, first + i)   # (args[2])
        recs.append(bytes(rec))
    grow_block(d, 380, 84, recs, at=src[0]["index"] + 1)
    enable_new_zones(d)
    t["rooms"]["0360"] = bytes(d)


def tech_prep(t):
    """"Fast Jet Tech"'s thresholds (rando.c tech_check: a Jet Tech run ends at its Jet score; spec "test_ranks"
    patches them, spec "test_ranks")."""
    from testruns import jet_points, RANDO_JET
    xd = open(os.path.join(ROOT, "extracted", "default.xbe"), "rb").read()
    test_ranks = OPTIONS.value("test_ranks")
    t["jet_tech"] = {m: test_ranks[m][4] if m in test_ranks else RANDO_JET.get(m, v) for m, v in jet_points(xd).items()}


FIGHT_WON = 0x99   # (the chapter's "a fight was won" flag, bank 1: every fight win sets it; vanilla.md)


def shortcut_paths(data):
    """The levels' first-visit shortcuts (user 2026-12-03, GC1b: 99th Street's tags never finished the goal, seed
    36b39ce3, Chuo's fight won first): a +388 192 node on FIGHT_WON that takes the mission lock 0x320 (arm the fight
    at once, silently) and the first-visit radios, the next 192 on 0x320 off (in its chain, or 0460's next chain).
    [V data] The two are alternatives (both take 0x320). The shortcut sets none of the radios' story flags: 99th
    Street (0250) never gets 0x101, which arms its "spray every tag" check, and 0xf9 ("first visit") stays on; and
    it skips the first-visit radios (user, seed 36b39ce3 Ch4 Kibogaoka). Vanilla's order reaches each such level
    before any other fight of the chapter; Level exits doesn't.
    -> [(shortcut node, [the radio path's bank 1-3 outputs it lacks], guard)]: guard = the path's one bank 1-3
    flag switched on ("first visit done": 0240 0xb1, 0250 0x101, 0450 0x61, 0460 0xb1, 0470 0x101)."""
    from events import ON, nodes
    ns = [n for n in nodes(data) if n["block"] == 388]
    out = []
    for i, s in enumerate(ns):
        if (s["type"] != 192 or (FIGHT_WON | ON) not in s["A"] or (0x320 | ON) not in s["B"]
                or any(x & 7 and x & ON and x != FIGHT_WON | ON for x in s["A"])):   # (0230's 0x99 radio variants)
            continue
        r = next(k for k in range(i + 1, len(ns)) if ns[k]["type"] == 192 and 0x320 in ns[k]["A"])
        path = [ns[r]]
        for n in ns[r + 1:]:
            if n["type"] == -1:
                break
            path.append(n)
        have = {x & 0x7FFFF for x in s["B"]}
        miss, done = [], []
        for n in path:
            for x in n["B"]:
                if x & 7 and (x & 0x7FFFF) not in have and x not in miss:
                    miss.append(x)
                if x & 7 and x & ON and x not in done:
                    done.append(x)
        assert len(done) == 1, (s["index"], done)
        out.append((s, miss, done[0]))
    return out


def shortcut_prep(t, read):
    """Every mission's first-visit shortcut (shortcut_paths) waits for the level's first visit (GC3, user 2026-12-04:
    the first visit always plays its radios; the fight arms at the radios' end as in vanilla) and also sets the
    path's story flags (GC2; kept: harmless with the guard). A build edit of the shipped files (rando.c nothing),
    every Level exits value. Side effect [V data]: the shortcut is what clears +0x99, so it stays on longer
    (vanilla.md)."""
    from events import nodes, write_list
    t["shortcuts"] = []
    for path in sorted(os.listdir(MISSION_DIR)):
        if not (path.startswith("mssn") and path.endswith(".bin")) or int(path[4:8]) >= 1000:
            continue
        m = path[4:8]
        try:
            data = bytearray(t["rooms"].get(m) or read(m))
            nodes(data)
        except Exception:
            continue
        hits = shortcut_paths(data)
        for n, miss, guard in hits:
            write_list(data, n, "A", n["A"] + [guard] + ([] if 0x320 in n["A"] else [0x320]))
            # (0450 / 0460's lack the lock 0x320 off: without it they'd fire as the radios set the guard, in the
            # same visit, their empty 192 message over the last radio; 0x320 is off at every load, so a revisit
            # still takes the shortcut at once, as 0240 / 0250 / 0470's)
            if miss:
                write_list(data, n, "B", n["B"] + miss)
            t["shortcuts"].append((m, n["index"], miss, guard))
        if hits:
            t["rooms"][m] = bytes(data)


PJ_INTRO = "0120"


def pj_intro_prep(t, read):
    """Shibuya Terminal Ch1's "Damn! It's Poison Jam" (event 10, condition 24 on +124 chain 0) plays by every door: its box
    is a wall across the level (x 626-1080) that only the vanilla doors' way in (x > 1250) crosses; Level exits' doors
    [8] / [9] / [10] land past it, and without the scene's +0xa9 the level's story can't start (tester, 2026-12-11).
    The box now takes everything past the wall (its outer face stays: the vanilla doors' scene is where it was)."""
    data = bytearray(t["rooms"].get(PJ_INTRO) or read(PJ_INTRO))
    off, n = struct.unpack_from("<2I", data, 124)
    lst, cnt = struct.unpack_from("<2I", data, off)
    a, b = struct.unpack_from("<3f", data, lst), struct.unpack_from("<3f", data, lst + 36)
    assert (n, cnt) == (1, 1) and abs(a[0] - 626.5) < 1 and abs(b[0] - 1079.7) < 1, (n, cnt, a, b)
    for i in range(3):   # (each corner 3 times; the face normals stay)
        struct.pack_into("<3f", data, lst + 12 * i, -1e4, -1e4, -1e4)
        struct.pack_into("<3f", data, lst + 36 + 12 * i, b[0], 1e4, 1e4)
    t["rooms"][PJ_INTRO] = bytes(data)


def gouji_first(t, cur):
    """Enemy/Tower.dat (kind 5, 21) has copies of Gouji's sheets with his texture ids, and a sheet whose id is registered
    isn't uploaded again: loaded first, Tower's vanilla colours hid his outfit in 0812 (user, IG74: Gouji for Zero Beat in
    the Taggers Tag) and 0898. His model before Tower's: the recoloured sheets stay, and Tower draws with them."""
    for m in ("0812", "0898"):
        d = bytearray(cur(m))
        lo, cnt = struct.unpack_from("<2I", d, LOAD_DIR)
        rq = [struct.unpack_from("<2I", d, lo + 32 * k) for k in range(cnt)]
        a, b = rq.index((5, 21)), rq.index((2, 18))
        assert a < b, m
        recs = [bytes(d[lo + 32 * k:lo + 32 * k + 32]) for k in range(cnt)]
        recs.insert(a, recs.pop(b))
        d[lo:lo + 32 * cnt] = b"".join(recs)
        t["rooms"][m] = bytes(d)
