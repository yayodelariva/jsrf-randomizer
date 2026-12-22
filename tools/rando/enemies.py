"""Draws and edits: the Chuo fight, the spotlight fights, the Kibo helicopters, the bosses, cop fights."""
import struct

from rando.settings import F_BOSSES, F_BOSSPOOL, F_FIGHTS, F_KIBO, F_MINIBOSS, F_SPOT, LOAD_DIR
from rando.rng import Rng, f32
from rando.missions import LOAD_ROOM, _bs_file, load_list
from rando.prep.enemies import ARMY_CARS, ARMY_TANKS, BENZ, FOOT, FOOT_POOL, KIBO_JET_FILE, KIBO_VANILLA, ring
from rando.tables import tables


def kibo_pick(seed):
    """rando.c mission_kibo: [(spot, jet)] in spot order: 1-all spots (stream (seed, F_KIBO, 0): n, a shuffle, then a
    heli or a jet per spot in spot order)."""
    n_all = len(tables()["kibo"]["spots"])
    r = Rng(seed, F_KIBO, 0)
    n = 1 + r.below(n_all)
    order = list(range(n_all))
    r.shuffle(order)
    chosen = set(order[:n])
    return [(k, r.below(2)) for k in range(n_all) if k in chosen]


def kibo_apply(seed, opt, d, m):
    k = tables()["kibo"]
    if len(opt) <= F_KIBO or not opt[F_KIBO] or m != k["mission"] or struct.unpack_from("<I", d, 96)[0] < KIBO_VANILLA:
        return
    go = struct.unpack_from("<I", d, 92)[0]
    if any(struct.unpack_from("<2I", d, go + 8 * g) != (k["lists"][g], 1) for g in range(KIBO_VANILLA)):
        return
    cnt = [0] * KIBO_VANILLA
    ks = kibo_pick(seed)
    for j, (s_, jet) in enumerate(ks):
        g = j % KIBO_VANILLA
        struct.pack_into("<I", d, k["lists"][g] + 4 * cnt[g], (k["jet"] if jet else k["heli"])[s_])
        cnt[g] += 1
    for g in range(KIBO_VANILLA):
        struct.pack_into("<I", d, go + 8 * g + 4, cnt[g])
        if not cnt[g]:   # (the wave's spawn: inputs +x, -y -> +y, -y: never)
            a = struct.unpack_from("<I", d, k["spawn"][g])[0]
            struct.pack_into("<I", d, a, struct.unpack_from("<I", d, a + 4)[0] | 0x80000)
    struct.pack_into("<I", d, k["final"] + 4, min(len(ks), KIBO_VANILLA))
    if any(jet for _, jet in ks):
        _bs_file(d, {"drop": []}, KIBO_JET_FILE)   # (rando.c army_load)


def spot_pick(seed, side):
    """rando.c mission_spot: the lights (indices into t["spot"][side]["lights"], in order) that spawn."""
    n = len(tables()["spot"][side]["lights"])
    r = Rng(seed, F_SPOT, side)
    k = 1 + r.below(n)
    order = list(range(n))
    r.shuffle(order)
    return sorted(order[:k])


def spot_apply(seed, opt, d, m):
    if len(opt) <= F_SPOT or not opt[F_SPOT]:
        return
    for side, a in enumerate(tables()["spot"]):
        if m != a["mission"] or a["group"] >= struct.unpack_from("<I", d, 96)[0]:
            continue
        go = struct.unpack_from("<I", d, 92)[0] + 8 * a["group"]
        if struct.unpack_from("<2I", d, go) != (a["list"], a["count"]):
            continue
        picks = [a["lights"][k] for k in spot_pick(seed, side)] + a["keep"]
        struct.pack_into(f"<{len(picks)}I", d, a["list"], *picks)
        struct.pack_into("<I", d, go + 4, len(picks))


def army_pick(seed):
    """rando.c mission_army: the units (indices into t["army"]["tanks"]: 0-11 tanks, 12-17 cars, in order) that spawn:
    a tank fight (1-12 tanks) or a car fight (1-6 cars), half and half (user, 2026-12-08)."""
    r = Rng(seed, F_BOSSES, 0)
    car = r.below(2)
    size, base = (ARMY_CARS, ARMY_TANKS) if car else (ARMY_TANKS, 0)
    n = 1 + r.below(size)
    order = list(range(size))
    r.shuffle(order)
    return sorted(base + k for k in order[:n])


def army_apply(seed, opt, d, m):
    a = tables()["army"]
    if len(opt) <= F_BOSSES or not opt[F_BOSSES] or m != a["mission"] or a["group"] >= struct.unpack_from("<I", d, 96)[0]:
        return
    go = struct.unpack_from("<I", d, 92)[0] + 8 * a["group"]
    if struct.unpack_from("<2I", d, go) != (a["list"], a["count"]):
        return
    ks = army_pick(seed)
    picks = [a["tanks"][k] for k in ks] + a["keep"]
    struct.pack_into(f"<{len(picks)}I", d, a["list"], *picks)
    struct.pack_into("<I", d, go + 4, len(picks))
    if any(k >= ARMY_TANKS for k in ks):
        _bs_file(d, {"drop": []}, BENZ)   # (rando.c army_load)


BS_PICKS = 6
BS_BIG = 5   # (rando.c BS_BIG: tables()["bosses"] = the 5 boss fights (+ 0451 Hikage, 2026-12-09), then the 4 mini fights)


def boss_picks(seed, opt):
    """rando.c bs_pick: per fight (tables()["bosses"] order: 0231 0514 0751 0890 0451, then the mini fights 0122 0251 0241
    0471) the boss (bosses.NAMES index), None = vanilla. Bosses: Shuffle = the 6 shuffled, fight i the i-th (5 different); Random =
    one draw per fight, in order. Mini bosses Random: fight i's draw of bosses.MINI_POOL, in order (stream (seed,
    F_MINIBOSS, 0))."""
    import bosses
    o = opt[F_BOSSPOOL] if len(opt) > F_BOSSPOOL else 0
    mo = opt[F_MINIBOSS] if len(opt) > F_MINIBOSS else 0
    n = len(tables()["bosses"])
    out = []
    for i in range(n):
        if i >= BS_BIG:
            if not mo:
                out.append(None)
                continue
            r = Rng(seed, F_MINIBOSS, 0)
            p = 0
            for _ in range(i - BS_BIG + 1):
                p = r.below(len(bosses.MINI_POOL))
            out.append(bosses.MINI_POOL[p])
            continue
        if not o:
            out.append(None)
            continue
        r = Rng(seed, F_BOSSPOOL, 0)
        if o == 1:
            a = list(range(BS_PICKS))
            r.shuffle(a)
            out.append(a[i])
        else:
            p = 0
            for _ in range(i + 1):
                p = r.below(BS_PICKS)
            out.append(p)
    return out


def bosses_apply(seed, opt, d, m):
    """rando.c mission_bosses (without the bench): the boss group = the pick's list, the "all gone" checks -> 13, the
    boss file."""
    import bosses
    rows = tables()["bosses"]
    for i, f in enumerate(rows):
        if f["m"] != m:
            continue
        p = boss_picks(seed, opt)[i]
        if p is None or p == f["vanilla"] or p not in f["lists"] or f["group"] >= struct.unpack_from("<I", d, 96)[0]:
            return
        g = struct.unpack_from("<I", d, 92)[0] + 8 * f["group"]
        struct.pack_into("<2I", d, g, *f["lists"][p])
        for c in f["conds"][:2]:
            struct.pack_into("<I", d, c, 13)
        _bs_file(d, f, bosses.PICK_FILE[p])
        return


def enemy_loads(d, kinds, lroom):
    """The load requests of those kinds' enemy files, in the room after the list."""
    import fights as F
    lo, lc = struct.unpack_from("<2I", d, LOAD_DIR)
    for k in sorted(kinds):
        for f in F.KIND_FILES[k]:
            if (5, f) in load_list(d):
                continue
            at = lo + 32 * lc
            if not lroom <= at < lroom + 32 * LOAD_ROOM or struct.unpack_from("<I", d, at)[0]:
                continue
            d[at:at + 32] = d[lo:lo + 32]
            struct.pack_into("<2I", d, at, 5, f)
            struct.pack_into("<I", d, at + 12, 0)
            struct.pack_into("<I", d, at + 20, 0)
            lc += 1
            struct.pack_into("<I", d, LOAD_DIR + 4, lc)


def in_a_group(d, e):
    """rando.c in_a_group: is spawn entry e in one of the mission's groups (+92)? Only groups spawn (action 162): 0251's two
    cop squads and 0451's four are in none, so their files would only fill the memory (99th Street's crash, 2026-12-19)."""
    go, gn = struct.unpack_from("<2I", d, 92)
    for g in range(gn):
        lst, c = struct.unpack_from("<2I", d, go + 8 * g)
        if e in struct.unpack_from(f"<{c}I", d, lst):
            return True
    return False


def fights_apply(seed, opt, d, m):
    """rando.c mission_fights: each foot squad / gun unit's kind and size."""
    fe = next((f for f in tables()["fights"] if f[0] == m), None)
    if fe is None or not opt[F_FIGHTS]:
        return
    _, nroom, guns, lroom = fe
    off, cnt = struct.unpack_from("<2I", d, 76)
    r = Rng(seed, F_FIGHTS, m)
    used, j = set(), 0
    # (header +4 bit 0x200: the enemy spray gauge on the HUD (0x1050ae), in every mission where Hayashi can be drawn;
    # Ch1-4's fights have it, Ch7-8's (0xbf74b100) don't: Hayashi without his bar in 99th Street 0856; user, IG59c / IG59g)
    struct.pack_into("<I", d, 4, struct.unpack_from("<I", d, 4)[0] | 0x200)
    for e in range(cnt):
        eo = off + 20 * e
        kind, mode, _, count, lst = struct.unpack_from("<5I", d, eo)
        if kind not in FOOT or not count:
            continue
        if kind in (24, 25) and mode != 0:
            kind = 24 + r.below(2)
            struct.pack_into("<I", d, eo, kind)
            if in_a_group(d, e):
                used.add(kind)
            continue
        k = FOOT_POOL[r.below(7)]   # (Hayashi back in the draw: user, after IG53; IG51-53 left him out)
        size = 1 + r.below(5)
        if opt[F_FIGHTS] == 2:   # ("Hayashi only" (test): every mode-0 foot unit, as rando.c)
            k = 1
        room = guns + 140 * j
        j += 1
        if j > nroom:
            break
        if k == 1:   # Hayashi: one 16-byte path point (x, y, z, angle), the size unused
            d[room:room + 12] = d[lst:lst + 12]
            struct.pack_into("<i", d, room + 12, 0)
            struct.pack_into("<I", d, eo, k)
            struct.pack_into("<2I", d, eo + 12, 1, room)
        elif k < 24:
            struct.pack_into("<I", d, eo, k)
            struct.pack_into("<I", d, eo + 12, 1)
            struct.pack_into("<I", d, lst + 24, size)
        else:
            x, y, z = struct.unpack_from("<3f", d, lst)
            for q in range(size):
                rx, rz = ring(size, q)
                struct.pack_into("<3f", d, room + 28 * q, f32(x + rx), y, f32(z + rz))
                d[room + 28 * q + 12:room + 28 * q + 24] = d[lst + 12:lst + 24]
                struct.pack_into("<I", d, room + 28 * q + 24, 3)
            struct.pack_into("<I", d, eo, k)
            struct.pack_into("<2I", d, eo + 12, size, room)
        if in_a_group(d, e):
            used.add(k)
    enemy_loads(d, used, lroom)
