"""Build time: the street challenges' ranges, rows and banners."""
import os
import re
import struct

from rando.settings import ROOT
from rando.missions import mission_ids

CHAL_KINDS = ("grind", "air", "tricks", "score")
# per level (stage) the [lo, hi] of grind combo, air combo, tricks, points (+ points 2: the Sewage levels' 5th
# challenge) (user: per level, so they stay completable; points in steps of 10,000, hi rounded down); a level
# not listed keeps its vanilla targets
CHAL_RANGES = {
    10: ((10, 80), (3, 5), (25, 120), (100000, 350000)),   # Shibuya Terminal (user, 2026-10-17; air max 6 -> 5, user 2026-12-08)
    11: ((10, 40), (4, 5), (30, 100), (60000, 100000)),   # Chuo Street (user, 2026-10-17)
    12: ((10, 50), (3, 6), (20, 80), (50000, 150000)),   # Dogenzaka Hill (user, 2026-10-17)
    21: ((10, 30), (4, 6), (45, 90), (100000, 149000), (150000, 270000)),   # Tokyo Underground Sewage Facility (user)
    22: ((20, 60), (4, 6), (60, 150), (250000, 700000)),   # Kibogaoka Hill (user)
    23: ((10, 25), (4, 5), (50, 90), (50000, 60000), (70000, 160000)),   # The Bottom Point of Sewage Facility (user)
    24: ((10, 25), (8, 8), (100, 200), (50000, 75000)),   # The Fortified Residential Zone (user)
    30: ((15, 40), (4, 7), (40, 80), (100000, 300000)),   # 99th Street (user)
    31: ((50, 100), (6, 8), (100, 200), (10000, 400000)),   # Sky Dinosaurian Square (user)
    33: ((15, 20), (5, 5), (70, 90), (90000, 320000)),   # Highway Zero (user)
    34: ((20, 30), (4, 8), (65, 80), (110000, 120000)),   # The Skyscraper District and Pharaoh Park (user)
    13: ((20, 50), (4, 6), (55, 140), (300000, 350000)),   # Hikage Street (user, 2026-10-17)
    20: ((10, 45), (4, 8), (35, 70), (40000, 300000)),   # Rokkaku-dai Heights (user, 2026-10-17)
}
# Difficulty Normal's ranges (user, 2026-11-21): grind combo vanilla -2 to +15 (user), never over CHAL_RANGES' top
# (Highway Zero 20, the Skyscraper District 30); air combo vanilla -1 to +1 (user), never over CHAL_RANGES' top (the FRZ 8, Highway Zero
# 5); tricks vanilla -5 to +15 (user); points (user: on average the vanilla value) vanilla
# -/+ the same step, ~20% (steps of 10,000, at least 10,000; never over CHAL_RANGES' top, so Hikage / the Skyscraper
# District narrower; Sky Dinosaurian Square 10,000 = the least); points 2 from points' top up (the Sewage Facility
# 130,000-170,000; the Bottom Point 60,000-90,000: vanilla -10,000 / +20,000, user). CHAL_RANGES = Hard's
CHAL_RANGES_NORMAL = {
    10: ((8, 25), (2, 4), (20, 40), (80000, 120000)),   # Shibuya Terminal (vanilla 10, 3, 25, 100,000)
    11: ((8, 25), (3, 5), (25, 45), (50000, 70000)),   # Chuo Street (10, 4, 30, 60,000)
    12: ((8, 25), (2, 4), (15, 35), (40000, 60000)),   # Dogenzaka Hill (10, 3, 20, 50,000)
    13: ((18, 35), (3, 5), (50, 70), (250000, 350000)),   # Hikage Street (20, 4, 55, 300,000)
    20: ((8, 25), (3, 5), (30, 50), (30000, 50000)),   # Rokkaku-dai Heights (10, 4, 35, 40,000)
    21: ((8, 25), (3, 5), (40, 60), (80000, 120000), (130000, 170000)),   # Tokyo Underground Sewage Facility (10, 4, 45, 100,000, 150,000)
    22: ((18, 35), (3, 5), (55, 75), (200000, 300000)),   # Kibogaoka Hill (20, 4, 60, 250,000)
    23: ((8, 25), (3, 5), (45, 65), (40000, 60000), (60000, 90000)),   # The Bottom Point of Sewage Facility (10, 4, 50, 50,000, 70,000)
    24: ((8, 25), (7, 8), (95, 115), (40000, 60000)),   # The Fortified Residential Zone (10, 8, 100, 50,000)
    30: ((13, 30), (3, 5), (35, 55), (80000, 120000)),   # 99th Street (15, 4, 40, 100,000)
    31: ((48, 65), (5, 7), (95, 115), (10000, 10000)),   # Sky Dinosaurian Square (50, 6, 100, 10,000)
    33: ((13, 20), (4, 5), (65, 85), (70000, 110000)),   # Highway Zero (15, 5, 70, 90,000)
    34: ((18, 30), (3, 5), (60, 80), (100000, 120000)),   # The Skyscraper District and Pharaoh Park (20, 4, 65, 110,000)
}


def chal_prep(t, read):
    """Street challenges 1-4 (+ the 5th when it is a 2nd points target, stages 21 / 23) of every story
    mission (mission_extras.challenges, on the shipped file): (mission, stage, the 5 nodes' offsets, 0 =
    none); per stage the vanilla targets and the English name table's fields (challenge_names:
    row_of_stage, fields grind / air / tricks / score / route)."""
    from challenge_names import FIELDS, ROW, TABLE, Text, row_of_stage
    from mission_header import stage_of
    from mission_extras import challenges
    from xbe import Xbe
    x = Xbe(os.path.join(ROOT, "extracted", "default.xbe"))
    tx = Text(x.data)
    t["chals"], t["chal_stages"] = [], {}
    names = CHAL_KINDS + ("special_score",)
    for m in mission_ids():
        data = t["rooms"].get(f"{m:04d}") or read(f"{m:04d}")
        c = challenges(data)
        if not all(k in c for k in CHAL_KINDS):
            continue
        st = stage_of(data)
        if st >= 48:
            continue
        if st not in t["chal_stages"]:
            try:
                r = row_of_stage(tx, st)
            except Exception:
                r = None
            fields = [TABLE + ROW * r + 4 * FIELDS.index("route" if k == "special_score" else k) if k in c else None
                      for k in names] if r is not None else []
            t["chal_stages"][st] = dict(van=[c[k][1] if k in c else 0 for k in names],
                                        row=[x.off2va(f) if f else 0 for f in fields],
                                        ptr=[struct.unpack_from("<I", x.data, f)[0] if f else 0 for f in fields])
        t["chals"].append((m, st, [c[k][0] if k in c else 0 for k in names]))
    # (stages 42 / 43 = 0811-0813, the Ch8 tower stages: leftover challenge nodes, no Start-menu row: vanilla)
    t["chals"] = [c for c in t["chals"] if t["chal_stages"][c[1]]["row"]]
    t["chal_stages"] = {st: c for st, c in t["chal_stages"].items() if c["row"]}
    assert len(t["chals"]) < 192, len(t["chals"])


BANNER_ROOM = 96   # (64 until the challenge-soul goal's longer texts)
BANNER_MSG, BANNER_END = 0x8000, b"$r$e$r"   # (rd_banners goal flag: a type-192 message, its text ends so)


def banner_prep(t, read):
    """The level-start banners (node 239 in the load list: args[0..] = the JP, EN, … strings) that say a goal
    mission's "spray every tag" text: in the goal mission itself, or (a text only one goal mission has) in
    another mission (0110 shows Shibuya's). Each gets a text slot; rando.c mission_banners points the English
    string at it with the goal's GG-notebook text when the goal is randomized (user: match every screen text)."""
    from events import append, nodes
    gm = {g["mission"]: k for k, g in enumerate(t["goals"])}
    def en(d, n):
        o = n["args"][1]
        # (stripped: some vanilla texts end in a space, "...$r$e$r " (0360, 0450, 0460, 0470), and those banners
        # stayed vanilla; user IG61)
        return bytes(d[o:d.index(b"\0", o)]).rstrip() if 0 < o < len(d) else b""
    own = {}   # goal index -> its banner text
    for m, k in gm.items():
        d = t["rooms"].get(f"{m:04d}") or read(f"{m:04d}")
        txt = next((en(d, n) for n in nodes(d) if n["type"] == 239 and n["block"] == 372 and len(en(d, n)) > 4), None)
        if txt:
            own[k] = txt
    unique = {}
    for k, txt in own.items():
        unique.setdefault(txt, []).append(k)
    t["banners"] = []
    for m in mission_ids():
        key = f"{m:04d}"
        d = bytearray(t["rooms"].get(key) or read(key))
        hits = []
        for n in nodes(d):
            if (n["type"], n["block"]) == (239, 372):
                txt, msg = en(d, n), 0
            elif (n["type"], n["block"]) == (192, 388):   # (the centre-screen banner: colour codes, "$r$e$r")
                txt, msg = re.sub(rb"\$c\d", b"", en(d, n)), BANNER_MSG
                if not txt.endswith(BANNER_END):
                    continue
                txt = txt[:-len(BANNER_END)].rstrip()
            else:
                continue
            if m in gm and own.get(gm[m]) == txt:
                hits.append((n, gm[m] | msg))
            elif len(unique.get(txt, [])) == 1:
                hits.append((n, unique[txt][0] | msg))
        if not hits:
            continue
        for n, k in hits:
            slot = append(d, bytes(BANNER_ROOM))
            t["banners"].append((m, k, n["offset"] + 20 + 4, slot))
        t["rooms"][key] = bytes(d)
    assert len(t["banners"]) < 64, len(t["banners"])


def chal_ranges(st, hard_=True):
    """(lo, hi) per kind (5: points 2 (0, 0) when none) as rando.c's tables hold them (points in
    10,000s), or None. hard_: Difficulty Hard's CHAL_RANGES, else Normal's CHAL_RANGES_NORMAL."""
    rg = (CHAL_RANGES if hard_ else CHAL_RANGES_NORMAL).get(st)
    if rg is None:
        return None
    rg = list(rg) + [(0, 0)] * (5 - len(rg))
    return [(lo // 10000, hi // 10000) if k >= 3 else (lo, hi) for k, (lo, hi) in enumerate(rg)]


# a street challenge's soul (rd_goal.ck per soul record: 1 grind combo, 2 air combo, 3 tricks, 4 points,
# 5 the Sewage levels' 2nd points target; user: "Complete Grind Combo and collect the Graffiti Soul")
CHAL_NAMES = {1: "Grind Combo", 2: "Air Combo", 3: "Tricks", 4: "Points", 5: "Points 2"}


def chal_kinds(data):
    """Per soul record (8) the street challenge whose node 140 [record] unlocks it (CHAL_NAMES' keys), 0 none."""
    from events import ON, challenge_slots, nodes
    try:
        _, done = challenge_slots(data)
    except ValueError:
        return [0] * 8
    ns = nodes(data)
    kind = {}
    for n in ns:
        if n["block"] != 380:
            continue
        slot = next((k for k, dn in enumerate(done) if (dn | ON) in n["B"]), None)
        t_, a = n["type"], n["args"]
        if slot is None:
            continue
        kind[slot] = (5 if t_ == 3 else 0) if slot == 4 else 1 if t_ == 34 and a[1] == 19 else 2 if t_ == 34 and a[1] == 20 \
            else 3 if t_ == 6 else 4 if t_ == 3 else 0
    out = [0] * 8
    for n in ns:
        if n["block"] == 388 and n["type"] == 140 and 0 <= n["args"][0] < 8:
            slot = next((k for k, dn in enumerate(done) if (dn | ON) in n["A"]), None)
            if slot is not None:
                out[n["args"][0]] = kind.get(slot, 0)
    return out
