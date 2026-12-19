"""Draws and edits: the main goals and the street challenges, with their texts."""
import struct

from rando.settings import F_CHAL, F_DIFF, F_GOALS
from rando.rng import Rng
from rando.missions import WRAP_NOTE, WRAP_RADIO, wrap
from rando.prep.challenges import BANNER_END, BANNER_MSG, BANNER_ROOM, CHAL_NAMES, chal_ranges
from rando.tables import tables


def hard(opt):
    """Difficulty Hard (user, 2026-11-21; rando.c opt[F_DIFF])."""
    return len(opt) > F_DIFF and opt[F_DIFF] == 1


def chal_values(seed, st, opt):
    """rando.c rando_chal_values: grind, air, tricks, points, points 2 (0: none) of stage st, or None (vanilla); the
    ranges by Difficulty (Hard CHAL_RANGES, Normal CHAL_RANGES_NORMAL)."""
    rg = chal_ranges(st, hard(opt))
    if rg is None:
        return None
    r = Rng(seed, F_CHAL, st)
    v = [0 if k == 4 and not hi else lo + r.below(hi - lo + 1) for k, (lo, hi) in enumerate(rg)]
    v[3] *= 10000
    v[4] *= 10000
    return v


def chal_name(g, k, upper=False):
    c = g["ck"][k]
    name = "Points 1" if c == 4 and 5 in g["ck"] else CHAL_NAMES[c]
    return name.upper() if upper else name


RANDOM_WITH = 4   # (rando.c: Main goals Random keeps the graffiti (+ a goal) in 1 of 4 missions, user)


def goal(seed, opt, g):
    """(kind, soul record or -1, no graffiti) of a goal mission (rando.c rando_goal): Graffiti + extra goal = always the
    graffiti and a goal; No graffiti = a goal alone; Random = alone, with the graffiti (plain or + a goal) 1 in
    RANDOM_WITH; the fights / Graffiti Stops only alone; an even draw over the kinds the mission has."""
    if not opt[F_GOALS]:
        return "graffiti", -1, False
    r = Rng(seed, F_GOALS, g["mission"])
    mode = opt[F_GOALS]
    nog = mode == 2 or mode == 3 and r.below(RANDOM_WITH) != 0
    n = len(g["ids"])
    nc = [i for i in range(n) if g["ck"][i]]
    pool = ["graffiti"] * (mode == 3 and not nog) + ["tape"] * bool(g["tape"]) + ["default_souls", "random_soul", "all_souls"] * bool(n) + ["challenge_soul"] * bool(nc) \
        + ["unlock"] * bool(g["unl"]) + ["special"] * bool(g["sp"]) + ["fights"] * bool(nog and g["fights"]) \
        + ["stops"] * (g["ns"] >= 2 and (nog or not g["main"]))
    if not pool:
        return "graffiti", -1, False
    kind = pool[r.below(len(pool))]
    if kind == "graffiti":   # (Random's graffiti side, user)
        return kind, -1, False
    if kind == "challenge_soul":
        return kind, nc[r.below(len(nc))], nog
    if kind == "random_soul":
        c = [i for i in (5, 6, 7) if i < n] or list(range(n))
        return kind, c[r.below(len(c))], nog
    return kind, -1, nog


def goal_inputs(g, kind, k):
    n = len(g["ids"])
    if kind == "tape":
        return [g["tape"]]
    if kind == "unlock":
        return [g["unl"]]
    if kind == "fights":
        return list(g["fights"])
    if kind == "stops":
        return [g["stopf"]]
    if kind == "special":
        return [g["T"][4]]
    if kind == "default_souls":
        return [g["T"][i] for i in (5, 6, 7) if i < n]
    if kind in ("random_soul", "challenge_soul"):
        return [g["T"][k]]
    return [g["T"][i] for i in range(n)]


def fights_text(g, cap, upper=False):
    """rando.c put_fights: "Win the fight in this area!" / "Win all 3 fights in this area!" (lower case first word
    after "Spray it all, then"; upper case for the radio)."""
    n = len(g["fights"])
    s = "Win the fight in this area!" if n == 1 else "Win both fights in this area!" if n == 2 else f"Win all {n} fights in this area!"
    s = s if cap else "w" + s[1:]
    return ("NOW " + s.upper().rstrip("!")) if upper else s


def stops_text(g, cap, upper=False):
    """rando.c put_stops: "Spray both Graffiti Stops!" / "Spray all 3 Graffiti Stops!"."""
    n = g["ns"]
    s = "Spray both Graffiti Stops!" if n == 2 else f"Spray all {n} Graffiti Stops!"
    if upper:
        return "NOW " + s.upper().rstrip("!")
    return s if cap else "s" + s[1:]


def goal_text(g, kind, k, note, nog=False):
    n = len(g["ids"])
    if note and nog:
        if kind == "random_soul":
            return f"Find default soul No. {g['ids'][k] + 1:03d}" if k >= 0 else ""
        if kind == "challenge_soul":
            return f"Complete {chal_name(g, k)} and collect the Graffiti Soul" if k >= 0 else ""
        return {"tape": "Grab the mystery tape!", "default_souls": "Grab all 3 default souls!",
                "unlock": "Unlock the secret character in this area!",
                "fights": fights_text(g, True), "stops": stops_text(g, True),
                "special": "Unlock the Special Challenge and collect its Graffiti Soul!",
                "all_souls": f"Grab all {n} graffiti souls!"}[kind]
    first = "Spray the switches" if g["main"] else "Spray it all"   # (rando.c rando_goal_text)
    if kind == "tape":
        return f"{first}, then grab the tape!" if note else "NOW GRAB THE MYSTERY TAPE"
    if kind == "default_souls":
        return f"{first}, then grab all 3 default souls!" if note else "NOW GRAB ALL 3 DEFAULT SOULS"
    if kind == "unlock":
        return f"{first}, then unlock the secret character in this area!" if note else "NOW UNLOCK THE SECRET CHARACTER IN THIS AREA"
    if kind == "fights":
        return f"{first}, then {fights_text(g, False)}" if note else fights_text(g, False, True)
    if kind == "stops":
        return f"{first}, then {stops_text(g, False)}" if note else stops_text(g, False, True)
    if kind == "special":
        return f"{first}, then unlock the Special Challenge and collect its Graffiti Soul!" if note \
            else "NOW UNLOCK THE SPECIAL CHALLENGE AND COLLECT ITS GRAFFITI SOUL"
    if kind == "challenge_soul":
        return f"{first}, then complete {chal_name(g, k)} and collect the Graffiti Soul" if note \
            else f"NOW COMPLETE {chal_name(g, k, True)} AND COLLECT THE GRAFFITI SOUL"
    if kind == "random_soul":
        return f"{first}, then find default soul No. {g['ids'][k] + 1:03d}" if note else f"NOW FIND DEFAULT SOUL NO. {g['ids'][k] + 1:03d}"
    return f"{first}, then grab {n} souls!" if note else f"NOW GRAB ALL {n} GRAFFITI SOULS"


def goals_apply(seed, opt, d, m):
    """rando.c mission_goals: the goal's AND, its message."""
    g = next((g for g in tables()["goals"] if g["mission"] == m), None)
    if g is None:
        return
    kind, k, nog = goal(seed, opt, g)
    if kind == "graffiti":
        return
    extra = goal_inputs(g, kind, k)
    struct.pack_into(f"<{len(extra)}I", d, g["and_a"] + 8, *extra)
    if kind == "fights" and g["gate"][0]:   # (99th Street: Hayashi's chain armed by the radio, not the graffiti step)
        struct.pack_into("<I", d, g["gate"][0], g["gate"][1])
    struct.pack_into("<I", d, g["and_cnt"], 2 + len(extra))
    if nog:   # (rando.c: the AND's S and the soul checks' input -> D; no radio)
        struct.pack_into("<I", d, g["and_a"], g["D"])
        for o in g["tin"][:8]:
            struct.pack_into("<I", d, o, g["D"])
        if g["armed"]:   # (the sewers: no first switch needed, the AND waits for its save flag)
            for o in g["first"]:
                struct.pack_into("<I", d, o, 0)
            struct.pack_into("<I", d, g["and_a"], g["armed"])
    else:
        struct.pack_into("<I", d, g["msg_in"], g["S"])
        txt = wrap(f"$c5{'SWITCHES' if g['main'] else 'GRAFFITI'} DONE! {goal_text(g, kind, k, False)}", WRAP_RADIO, 2)
        txt = f"{txt}$c1$r$e$r".encode() + b"\0"
        d[g["text"]:g["text"] + len(txt)] = txt


def banners_apply(seed, opt, d, m):
    """rando.c mission_banners: the level banners name the goal."""
    t = tables()
    for bm, gk, arg, slot in t["banners"]:
        if bm != m:
            continue
        g = t["goals"][gk & ~BANNER_MSG]
        kind, k, nog = goal(seed, opt, g)
        if kind == "graffiti":
            continue
        end = BANNER_END if gk & BANNER_MSG else b""
        txt = wrap(goal_text(g, kind, k, True, nog), WRAP_NOTE).encode()[:BANNER_ROOM - 1 - len(end)] + end + b"\0"
        d[slot:slot + len(txt)] = txt
        struct.pack_into("<I", d, arg, slot)


def chals_apply(seed, opt, d, m):
    """rando.c mission_chals: the street challenges' targets."""
    c = next((c for c in tables()["chals"] if c[0] == m), None)
    v = chal_values(seed, c[1], opt) if opt[F_CHAL] and c is not None else None
    if not v:
        return
    g, a, tr, sc, sc2 = v
    struct.pack_into("<f", d, c[2][0] + 28, float(g))
    struct.pack_into("<f", d, c[2][1] + 28, float(a - 1))
    struct.pack_into("<I", d, c[2][2] + 24, tr)
    struct.pack_into("<I", d, c[2][3] + 24, sc)
    if sc2 and c[2][4]:
        struct.pack_into("<I", d, c[2][4] + 24, sc2)
