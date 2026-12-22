"""Draws and edits: the Noise Tanks, the sewer switches, the FRZ devices."""
import struct

from rando.settings import F_DEVICES, F_SWITCHES, F_TANKS
from rando.rng import Rng
from rando.prep.tanks import FRZ_GATE, SWITCH_MAX, SWITCH_POOL, SWITCH_SETS, TANK_GOALS, frz_secs
from rando.tables import tables


def tank_plan(seed):
    """rando.c tank_plan: (goal, total, per tank level the picked candidates (indices, ascending)). The goal: one of
    TANK_GOALS (stream (seed, F_TANKS, 0)), at most the total. Every level gets its capacity of new tanks (user: "max
    out every map"): all its candidates when they fit, else the first `room` of a shuffle (stream (seed, F_TANKS,
    stage + 1))."""
    t = tables()["tanks"]
    g = TANK_GOALS[Rng(seed, F_TANKS, 0).below(len(TANK_GOALS))]
    plans = []
    for e in t:   # (a mixed level (TANK_MIX): indices over its vanilla records + candidates, the list replaced whole)
        idx = list(range(e["pool"] + (e["n"] if e["mix"] else 0)))
        if len(idx) > e["room"]:
            Rng(seed, F_TANKS, e["stage"] + 1).shuffle(idx)
        plans.append(sorted(idx[:e["room"]]))
    total = sum((0 if e["mix"] else e["n"]) + len(p) for e, p in zip(t, plans))
    return min(g, total), total, plans


def switch_plan(seed, e):
    """rando.c mission_tank_switches: (the picked marks of level e, ascending; the picks of the levels before it)."""
    t = tables()["tanks"]
    lo = sum(x["sw_pool"] for x in t[:[x["mission"] for x in t].index(e["mission"])])
    idx = list(range(sum(x["sw_pool"] for x in t)))
    Rng(seed, F_TANKS, 100).shuffle(idx)
    idx = idx[:e["sw_room"]]
    return sorted(i - lo for i in idx if lo <= i < lo + e["sw_pool"]), sum(1 for i in idx if i < lo)


def tanks_apply(seed, opt, d, m):
    """rando.c mission_tanks."""
    if len(opt) <= F_TANKS or not opt[F_TANKS]:
        return
    t = tables()
    for k, e in enumerate(t["tanks"]):
        if e["mission"] != m or struct.unpack_from("<I", d, e["entry"]) != (15,):
            continue
        if struct.unpack_from("<2I", d, e["entry"] + 12) != (e["n"], e["list"]):
            continue
        g, _, plans = tank_plan(seed)
        j = 0 if e["mix"] else e["n"]
        for c in plans[k]:   # (ascending: the copies run forward, in place)
            src = e["list"] + 28 * (c if e["mix"] else e["n"] + c)
            d[e["list"] + 28 * j:e["list"] + 28 * (j + 1)] = d[src:src + 28]
            j += 1
        if e["mix"]:   # (the first record's flags / 10 = the level's bit block)
            f0 = struct.unpack_from("<I", d, e["list"] + 24)[0]
            struct.pack_into("<I", d, e["list"] + 24, e["base"] * 10 + f0 % 10)
        struct.pack_into("<I", d, e["entry"] + 12, j)
        for o, v in zip(e["conds"], (g, g - 10, g * 3 // 4, g // 2)):   # (goal, then the radio's "10 more to go", 3/4, 1/2)
            struct.pack_into("<i", d, o, v)
        if e["sw_room"] and struct.unpack_from("<I", d, e["sw_entry"]) == (22,) and struct.unpack_from("<I", d, e["sw_entry"] + 12) == (0,):
            pl = switch_plan(seed, e)[0]
            for q, c in enumerate(pl):
                d[e["sw_list"] + 28 * q:e["sw_list"] + 28 * (q + 1)] = d[e["sw_list"] + 28 * c:e["sw_list"] + 28 * (c + 1)]
            struct.pack_into("<I", d, e["sw_entry"] + 12, len(pl))


def switch_pick(seed, key=0, total=10, feat=F_SWITCHES, pool=None):
    """rando.c mission_switches: (n, the picked switches in index order), n 1-total of `pool` (default total) spots."""
    r = Rng(seed, feat, key)
    n = 1 + r.below(total)
    keep = list(range(pool or total))
    r.shuffle(keep)
    return n, sorted(keep[:n])


def switches_apply(seed, opt, d, m):
    if m == 750 and len(opt) > F_DEVICES and opt[F_DEVICES]:   # (user: the bomb's two timers, 30 minutes, node 83, blue then red)
        from events import nodes
        key = 0
        for n in nodes(d):
            if n["block"] == 388 and n["type"] == 83 and n["args"][0] == 1800:
                struct.pack_into("<i", d, n["offset"] + 20, frz_secs(switch_pick(seed, key, 16, F_DEVICES)[0], opt))
                key += 1
        for n in nodes(d):   # (the phase-1 gate's spawn -> an empty delay: the whole level in both phases, user)
            if n["block"] == 388 and n["type"] == 98 and n["args"][0] == FRZ_GATE:
                struct.pack_into("<2i", d, n["offset"] + 16, 87, 0)
    for sm, entry, total, feat, key in SWITCH_SETS:
        if len(opt) <= feat or not opt[feat] or sm != m or entry >= struct.unpack_from("<I", d, 80)[0]:
            continue
        eo = struct.unpack_from("<I", d, 76)[0] + 20 * entry
        kind, mode, _, cnt, rec = struct.unpack_from("<5I", d, eo)
        if (kind, mode, cnt) != (22, 5, total):
            continue
        pool = SWITCH_POOL.get((sm, entry), total)
        n, keep = switch_pick(seed, key, SWITCH_MAX.get((sm, entry), total), feat, pool)
        old = bytes(d[rec:rec + 28 * pool])
        for j, k in enumerate(keep):
            d[rec + 28 * j:rec + 28 * (j + 1)] = old[28 * k:28 * (k + 1)]
        struct.pack_into("<I", d, eo + 12, n)
