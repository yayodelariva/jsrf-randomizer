"""Build time: the Noise Tanks, the sewer switches, the FRZ devices."""
import glob
import math
import os
import struct

import items
import random_spots as RS
import tanks as T
from events import append
from fights import add_loads
from level_doc import stage_file
from mission_bin import tag_objects
from mission_dat import read_spots
from mission_header import MISSION_DIR, stage_of
from tagmove import Collision
from rando.settings import F_DEVICES, F_DIFF, F_SWITCHES, ROOT

TANK_CENTERS = 60.0   # (cluster centres this far apart; clusters may overlap: user)
TANK_CLEAR = 20.0     # (a new tank this far from the vanilla ones)
TANK_POOL = 64        # (rando.c: at most this many cluster centres a level)
TANK_CL = 16          # (rando.c: clusters a level, the top-up's included; unused since the marks)
TANK_MAX = 400        # (rando.c: candidate spots a level)
TANK_OFFS = [(0.0, 0.0)] + [(30 * math.cos(math.radians(60 * i)), 30 * math.sin(math.radians(60 * i))) for i in range(6)] \
    + [(60 * math.cos(math.radians(120 * i + 30)), 60 * math.sin(math.radians(120 * i + 30))) for i in range(3)]
TANK_SIZES = (2, 5, 10)   # (a cluster: its first 2 / 5 / 10 members)
TANK_GOALS = (120, 150, 200, 250, 300, 350, 400)   # (user: one of these; vanilla 200)


def tank_cluster(col, p):
    """10 floor points around p (a centre, a ring of 6 at 30, 3 at 60: vanilla's tanks stand 20-45 apart), each
    on walkable ground within 40 of the centre's height with no wall between it and the centre; or None."""
    out = []
    for dx, dz in TANK_OFFS:
        q = (p[0] + dx, p[1], p[2] + dz)
        hit = col.raycast((q[0], q[1] + 30, q[2]), (0, -1, 0), 120)
        if hit is None or hit[1][1] < 0.75:
            return None
        g = q[1] + 30 - hit[0]
        if out:
            a, b = (out[0][0], out[0][1] + 20, out[0][2]), (q[0], g + 20, q[2])
            dist = math.dist(a, b)
            if abs(g - out[0][1]) > 40 or col.raycast(a, tuple((b[i] - a[i]) / dist for i in range(3)), dist) is not None:
                return None
        out.append((q[0], g, q[2]))
    return out


TANK_MARKS = {10: "shibuya_0610_tank_traces.txt", 11: "chuo_0615_noise_tanks.txt", 12: "dogenzaka_0620_tank_traces.txt",
              20: "rokkaku_0630_tank_traces.txt", 30: "99th_0655_tank_traces.txt"}   # (layouts/marks: the user's spots)
TANK_MIX = {30: 220}   # (user: 99th Street lagged with 329 on the Xbox (IG73), fine with 140 (IG74) and 180 (IG76+): its whole list = 220 of the vanilla spots + the marks)
SWITCH_MARKS = {10: "shibuya_0610_switches.txt", 11: "chuo_0615_switches.txt", 12: "dogenzaka_0620_switches.txt",
                20: "rokkaku_0630_switches.txt", 30: "99th_0655_switches.txt"}   # (layouts/marks: n mission x y z angle; user's position marks)
SWITCH_ROOM, SWITCH_WORTH = 10, 5   # (user: 10 switches a seed over all the levels, each counts for 5 tanks: 50 of the 109 bits left)
TANK_FIELD, TANK_FIRST = 1280, 16   # (the patched field (TANK_BITS): 1280 bits from save +0x29fc; 0-9 the sewer switches)


def mark_rows(files, stage, words):
    """The numbers (after `n mission`) of a level's marks file (layouts/marks), the lines with `words` or more; none
    without a file."""
    f = os.path.join(ROOT, "layouts", "marks", files[stage]) if stage in files else None
    if not f or not os.path.exists(f):
        return []
    rows = []
    for line in open(f):
        w = line.split()
        if len(w) >= words and not line.startswith("#"):
            rows.append(tuple(float(v) for v in w[2:words]))
    return rows


def tank_marks(stage):
    """The user's marked Noise Tank spots of a level (layouts/marks: `n mission x y z ...` lines), all of them (user:
    "no need to remove any mark")."""
    return mark_rows(TANK_MARKS, stage, 5)


def switch_marks(stage):
    """The user's marked switch spots of a level: (x, y, z, angle). A level without a file has none."""
    return mark_rows(SWITCH_MARKS, stage, 6)


def switch_records(col, marks):
    """28-byte kind-22 records: on the ground under the mark (vanilla's stand exactly on it), facing the way the player faced at the mark, flags 2 (saved)."""
    blob = b""
    for x, y, z, a in marks:
        hit = col.raycast((x, y + 10, z), (0, -1, 0), 200)   # (+10, not more: 99th Street's mark at y 233 has a floor 27 above it)
        assert hit is not None, ("no ground under the switch mark", x, y, z)
        yaw = round((a + 180) * 65536 / 360) & 0xFFFF   # (+180: at the mark's own angle they faced the player's back, user IG96)
        blob += struct.pack("<3f3iI", x, y + 10 - hit[0], z, 0, yaw - 0x10000 if yaw > 0x7FFF else yaw, 0, 2)
    return blob


def cluster_spots(col, stage, m, data, vanilla):
    """Chuo Street's cluster spots (no new traces there): mission m's anchors and every story can of the level, dropped to the
    floor, TANK_CENTERS apart and clear of its vanilla tanks (tank_cluster); all the clusters' members."""
    spots = read_spots(os.path.join(MISSION_DIR, f"mssn{m}.dat"))
    pts = [(p[0], p[1] - RS.WAIST, p[2]) for p in RS.anchors(col, data, spots, list(tag_objects(data, len(spots))))]
    for f in sorted(glob.glob(os.path.join(MISSION_DIR, "mssn*.bin"))):
        b = open(f, "rb").read()
        if int(f[-8:-4]) < 1000 and stage_of(b) == stage:
            try:
                pts += [(x, y, z) for _, _, x, y, z, _ in items.cans(b)]
            except Exception:
                pass
    pool = []
    for p in pts:
        if any(math.dist(p, c[0]) < TANK_CENTERS for c in pool):
            continue
        c = tank_cluster(col, p)
        if c and all(math.dist(q, v) >= TANK_CLEAR for q in c for v in vanilla):
            pool.append(c)
        if len(pool) == TANK_POOL:
            break
    return [q for c in pool for q in c]


def tank_room(levels):
    """{stage: the new tanks it can get}: the save field's free bits shared (levels: [(stage, vanilla tanks, candidates)]). A
    level with fewer candidates than an even share takes them all."""
    free = TANK_FIELD - TANK_FIRST - sum(n for _, n, _ in levels)
    caps, left = {}, sorted(levels, key=lambda w: w[2])
    while left:
        share = free // len(left)
        s, _, cands = left.pop(0)
        caps[s] = min(cands, share)
        free -= caps[s]
    return caps


def tank_list(recs, cands, base):
    """A level's tank records: the vanilla ones (record 0's flags / 10 = the level's bit block), then the candidates."""
    flags = max(sorted({r[6] for r in recs[1:]}), key=[r[6] for r in recs[1:]].count)
    r0 = list(recs[0])
    r0[6] = base * 10 + r0[6] % 10
    blob = struct.pack("<3f3iI", *r0) + b"".join(struct.pack("<3f3iI", *r) for r in recs[1:])
    for i, (x, y, z) in enumerate(cands):
        yaw = (i * 40503) & 0xFFFF
        blob += struct.pack("<3f3iI", x, y, z, 0, yaw - 0x10000 if yaw > 0x7FFF else yaw, 0, flags)
    return blob


def add_switches(t, e, marks, base):
    """The cleanup switches of tank mission e, after every tank block; rando.c mission_tank_switches."""
    m = f"{e['mission']:04d}"
    d = bytearray(t["rooms"][m])
    eo, cnt = struct.unpack_from("<2I", d, 76)
    lst = append(d, switch_records(Collision(stage_file(e["stage"])), marks))
    table = bytes(d[eo:eo + 20 * cnt]) + struct.pack("<5I", 22, 5, 0, 0, lst)
    struct.pack_into("<I", d, 76, append(d, table))
    struct.pack_into("<I", d, 80, cnt + 1)
    e["entry"] += struct.unpack_from("<I", d, 76)[0] - eo
    go = struct.unpack_from("<I", d, 92)[0]   # (the tanks' group, spawned at load: the switches with them)
    gl, gn = struct.unpack_from("<2I", d, go)
    struct.pack_into("<2I", d, go, append(d, bytes(d[gl:gl + 4 * gn]) + struct.pack("<I", cnt)), gn + 1)
    add_loads(d, [22])
    e.update(sw_entry=struct.unpack_from("<I", d, 76)[0] + 20 * cnt, sw_list=lst, sw_pool=len(marks), sw_room=SWITCH_ROOM, sw_base=base)
    t["rooms"][m] = bytes(d)


def tanks_prep(t, read):
    """Noise Tanks (Chapter 6 cleanup, user 2026-10-31: "max out every map", every mark a candidate): each of the 5
    tank missions ships its tank list (+76 kind-15 entry) followed by its candidate spots, one record each (the
    count stays vanilla, so the file alone plays vanilla): the user's trace marks (layouts/marks), Chuo Street's
    marks + its cluster spots (anchors and cans dropped to the floor: tank_cluster). The save field is 1280 bits
    (TANK_BITS, the XBE patch: +0x29fc); every level gets a capacity of new tanks (the 1264 - 411 free bits shared:
    a level with fewer candidates takes them all, the rest split evenly) and a packed bit block (record 0's flags
    / 10 = its base, from TANK_FIRST); rando.c mission_tanks adds that many each seed (a random choice where the
    candidates are more; rd_tanks; noise_tanks.md)."""
    t["tanks"] = []
    work = []
    for s, ms in sorted(T.levels().items()):
        m = ms[0]
        d = bytearray(t["rooms"].get(m) or read(m))
        eo, n, _ = T.tank_entry(d)
        recs = T.tanks(d)
        cands = tank_marks(s)
        if s == 11:   # (Chuo Street: no new traces; its marks + the cluster spots)
            cands += cluster_spots(Collision(stage_file(s)), s, m, read(m), [r[:3] for r in recs])
        work.append((s, m, d, eo, n, recs, cands))
    caps = tank_room([(s, n, len(cands)) for s, _, _, _, n, _, cands in work])
    base = TANK_FIRST
    for s, m, d, eo, n, recs, cands in work:
        mix = s in TANK_MIX   # (a capped level: its list is a pick of the vanilla records + the candidates)
        if mix:
            caps[s] = min(TANK_MIX[s], n + len(cands))
        new = append(d, tank_list(recs, cands, base))
        struct.pack_into("<I", d, eo + 16, new)
        conds = [c["offset"] + 20 for c in T.count_nodes(d)]
        assert len(conds) == 4 and len(cands) <= TANK_MAX, (s, len(cands))
        assert not mix or n + len(cands) <= TANK_MAX, (s, n + len(cands))
        t["tanks"].append(dict(mission=int(m), stage=s, entry=eo, list=new, n=n, pool=len(cands), base=base,
                               room=caps[s], conds=conds, mix=int(mix), sw_entry=0, sw_list=0, sw_pool=0, sw_room=0, sw_base=0))
        t["rooms"][m] = bytes(d)
        base += caps[s] if mix else n + caps[s]
    assert base <= TANK_FIELD, base
    assert base + SWITCH_ROOM * SWITCH_WORTH <= TANK_FIELD, base
    assert sum(len(switch_marks(e["stage"])) for e in t["tanks"]) <= 255   # (SW_MAX)
    for e in t["tanks"]:
        marks = switch_marks(e["stage"])
        if marks:
            add_switches(t, e, marks, base)


SWITCH_SETS = ((360, 0, 10, F_SWITCHES, 0), (750, 0, 8, F_DEVICES, 0), (750, 1, 8, F_DEVICES, 1))   # (rando.c switch_sets: mission, entry, total, feature, key;
# the sewers' switches, the Fortified Residential Zone's blue / red timer devices (user, not a Main goals mission))
SWITCH_POOL = {(750, 0): 16, (750, 1): 16}   # (user, 2026-11-11: both FRZ phases pick from all 16 spots, the blue and the red: devices_prep)
SWITCH_MAX = {(750, 0): 16, (750, 1): 16}    # (user, 2026-11-11: "do 1-16 per phase"; else 1-total)
FRZ = "0750"
FRZ_GATE = 1   # (0750's placed-object group 1: the phase-1 gate at (56.3, 542, 1326.3) to the upper levels; 388/6 node 98 [1] spawns it, 388/16 99 [1] removes it)


def devices_prep(t, read):
    """The FRZ devices' shared pool (user: the whole level and the red spots in both phases): entry 0 (blue) gets a
    16-record list, its own 8 then the red 8, entry 1 (red) its own 8 then the blue 8, each with its own flags (+24:
    blue 1, red 0); the counts stay 8 (Vanilla: the entry's own). Appended, the entries' list offsets moved."""
    from events import append
    d = bytearray(t["rooms"].get(FRZ) or read(FRZ))
    eo = struct.unpack_from("<I", d, 76)[0]
    ents = [struct.unpack_from("<5I", d, eo + 20 * k) for k in (0, 1)]
    assert all(e[0] == 22 and e[1] == 5 and e[3] == 8 for e in ents), ents
    recs = [[bytearray(d[e[4] + 28 * i:e[4] + 28 * (i + 1)]) for i in range(8)] for e in ents]
    for k in (0, 1):
        flag = struct.unpack_from("<I", recs[k][0], 24)[0]
        pool = recs[k] + [bytearray(r) for r in recs[1 - k]]
        for r in pool:
            struct.pack_into("<I", r, 24, flag)
        struct.pack_into("<I", d, eo + 20 * k + 16, append(d, b"".join(pool)))
    t["rooms"][FRZ] = bytes(d)


FRZ_SECS = {n: 360 + 24 * (n - 1) for n in range(1, 17)}   # (user, 2026-11-11: 1 = 6:00 ... 16 = 12:00, +24 s a device)
FRZ_HARD_BASE, FRZ_HARD_STEP = 225, 5   # (Difficulty Hard: 1 = 3:45 ... 16 = 5:00, 5 s a device: user 2026-12-20; was 2:15 less, 2026-12-18)


def frz_secs(n, opt):
    """The timer of a phase with n devices (rando.c mission_switches)."""
    return FRZ_HARD_BASE + FRZ_HARD_STEP * (n - 1) if len(opt) > F_DIFF and opt[F_DIFF] else FRZ_SECS[n]
