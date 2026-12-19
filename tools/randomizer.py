#!/usr/bin/env python3
"""JSRF randomizer (docs/randomizer.md): one seed -> one ISO + a spoiler log.

Usage:
  randomizer.py build <spec.json>
      {"name": "RANDO1", "seed": 1234,
       "fights": true, "outfits": true, "trails": true, "starter": true, "archetypes": true,
       "tape": true, "souls": {"mode": "shuffle"}, "goals": true, "tag_sizes": true,
       "tag_count": {"mode": "vanilla"}}
  souls / tag_count "mode": "custom" = new spots (experimental) instead of the vanilla ones.
  Every feature defaults to on; a feature can also be an object with its options (see
  docs/randomizer.md, "Options"). Each feature draws from its own random stream
  (seed + feature name), so turning one off doesn't change the others.

Writes out/layouts/<name>/ (edited files, spoiler.json, spoiler.txt) and
out/JSRF_<name>.xiso.iso (copied to the share). Plain XBE (the outfit engine and editor).
"""
import json
import os
import random
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from events import ON, append, free_signals, grow_block, node, nodes, write_list  # noqa: E402
from cache_tbl import bypass_tables  # noqa: E402
from mission_extras import souls, tape  # noqa: E402
from mission_header import MISSION_DIR  # noqa: E402

FEATURES = ("fights", "outfits", "trails", "starter", "archetypes", "tape", "souls", "goals", "tag_sizes", "tag_count",
            "tutorial", "unlocks", "testrun_unlocks", "cans")
STARTER = 6   # the character id a new game starts with (Yoyo; chars.IDS)
STARTER_CODE = 0x7c3ef   # New Game (0x7c3a3...): push <id>; push 0xd; game_slot_set (slot 0xd = player's character)


class Run:
    """One randomizer build: the spec, a random stream per feature, the edited files and the
    spoiler log."""

    def __init__(self, spec):
        self.spec = spec
        self.name = spec["name"]
        self.seed = spec.get("seed", random.randrange(1 << 31))
        self.out_dir = os.path.join(ROOT, "out", "layouts", self.name)
        os.makedirs(self.out_dir, exist_ok=True)
        self.missions = {}   # "0113" -> bytearray (edited .bin)
        self.mission_dats = {}   # "0113" -> local path of an edited .dat (tag meshes)
        self.player_bins = {}   # "Beat" -> bytearray (edited stats .bin)
        self.trails = {}   # "Beat" -> (r, g, b)
        self.colours = None   # {char: {menu part: hex}}: the outfit preset
        self.starter = None   # character id a new game starts with (None: vanilla)
        self.notebook = {}   # stage -> the GG-notebook's goal text
        self.patches = []   # xbe_patch.py patches
        self.unlock_table = None   # the Test Run unlock table (list positions), when shuffled
        self.spoiler = {"seed": self.seed}

    def opts(self, feature):
        """The feature's options ({} when on with defaults), or None when off."""
        v = self.spec.get(feature, True)
        if v is False or v is None:
            return None
        return v if isinstance(v, dict) else {}

    def rng(self, feature):
        return random.Random(f"{self.seed}:{feature}")

    def mission(self, m):
        """The mission's current bytes (edited so far, else vanilla)."""
        if m not in self.missions:
            self.missions[m] = bytearray(open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read())
        return self.missions[m]


# ---- 1. Enemy fights --------------------------------------------------------------------
# Foot units that load and fight anywhere with their enemy files (EN1c / EN1d / FT1-4, EN1e):
# squads (one record: position, rotation, squad size 1-5; fights.md) of cops, golden rhinos
# (Zako), SWAT (Armed), Kigurumi, and kinds 24 / 25 (Zako / Kigurumi with a gun, one enemy per
# record). They all mix (RANDO5 feedback). Vehicles, bosses, props, Noise Tanks and
# stage-bound kinds stay.
SQUADS = (0, 3, 4, 5)
SINGLES = (24, 25)
GUN_SPREAD = 25.0   # a squad turned into gun units: one record per enemy, on a ring this wide
GUN_FIELD = 3       # (the gun records' last field: 3 in every vanilla one)


def randomize_fights(run):
    """Every foot unit (squads 0 / 3 / 4 / 5 and the gun units 24 / 25 with a territory, mode 0)
    gets a random kind of all six and a random size. A squad is record 0 + its size; gun units
    are one 28-byte record per enemy, so a squad turned into guns gets `size` new records on a
    ring around its point (appended; the entry points at them) and guns turned into a squad
    keep record 0 with the size. Gun units in mode 1 (Shibuya Ch 7 / 8: an 8-byte block instead
    of a territory) only swap 24 / 25."""
    o = run.opts("fights")
    if o is None:
        return
    import math
    import fights
    rng = run.rng("fights")
    lo_size, hi_size = o.get("size", [1, 5])
    pool = o.get("kinds", list(SQUADS + SINGLES))
    log = {}
    for path in sorted(os.listdir(MISSION_DIR)):
        if not (path.startswith("mssn") and path.endswith(".bin")):
            continue
        m = path[4:8]
        vanilla = open(os.path.join(MISSION_DIR, path), "rb").read()
        try:
            es = fights.entries(vanilla)
        except Exception:
            continue
        if not any(e["kind"] in SQUADS + SINGLES for e in es):
            continue
        data = run.mission(m)
        off = fights.pairs(data)[fights.SPAWNS][0]
        kinds, changes = set(), []
        for e in fights.entries(data):
            if e["kind"] not in SQUADS + SINGLES or not e["records"]:
                continue
            eo = off + fights.ENTRY * e["index"]
            was = f"{fights.KINDS[e['kind']]} x{e['records'][0][6] if e['kind'] in SQUADS else len(e['records'])}"
            if e["kind"] in SINGLES and e["mode"] != 0:
                kind = rng.choice(SINGLES)
                struct.pack_into("<I", data, eo, kind)
                changes.append(f"entry {e['index']}: {was} -> {fights.KINDS[kind]} x{len(e['records'])}")
                kinds.add(kind)
                continue
            kind = rng.choice(pool)
            size = rng.randint(lo_size, hi_size)
            x, y, z, rx, ry, rz, _ = e["records"][0]
            if kind in SQUADS:
                struct.pack_into("<I", data, eo, kind)
                struct.pack_into("<I", data, eo + 12, 1)   # (count: record 0 only)
                struct.pack_into("<I", data, e["list"] + 24, size)
            else:
                yaw = ry / 65536 * 2 * math.pi
                recs = b""
                for k in range(size):
                    a = yaw + 2 * math.pi * k / size
                    r = GUN_SPREAD if size > 1 else 0.0
                    recs += struct.pack("<3f3iI", x + r * math.sin(a), y, z + r * math.cos(a), rx, ry, rz, GUN_FIELD)
                lst = append(data, recs)
                off = fights.pairs(data)[fights.SPAWNS][0]   # (unchanged: appended at the end)
                struct.pack_into("<I", data, eo, kind)
                struct.pack_into("<2I", data, eo + 12, size, lst)
            changes.append(f"entry {e['index']}: {was} -> {fights.KINDS[kind]} x{size}")
            kinds.add(kind)
        added = fights.add_loads(data, sorted({f for k in kinds for f in fights.KIND_FILES[k]}))
        if added:
            changes.append(f"enemy files added: {[n for _, n in added]}")
        log[m] = changes
    run.spoiler["fights"] = log


# ---- 2. Outfits and trails ----------------------------------------------------------------
def random_colour(rng):
    """The picker's / the in-game Randomize: 14 % neutral (black V 0.04-0.18, grey 0.3-0.7,
    white 0.88-1), else a random hue with S and V 0.35-1."""
    import colorsys
    if rng.random() < 0.14:
        v = [rng.uniform(0.04, 0.18), rng.uniform(0.3, 0.7), rng.uniform(0.88, 1.0)][rng.randrange(3)]
        return "%02x%02x%02x" % ((round(v * 255),) * 3)
    r, g, b = colorsys.hsv_to_rgb(rng.random(), rng.uniform(0.35, 1), rng.uniform(0.35, 1))
    return "%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def randomize_outfits(run):
    import outfit_areas
    if run.opts("outfits") is not None:
        rng = run.rng("outfits")
        run.colours = {c: {label: random_colour(rng) for label in outfit_areas.menu_index(c)}
                       for c in sorted(outfit_areas.CHAR_PARTS)}
        run.spoiler["outfits"] = run.colours
    if run.opts("trails") is not None:
        from trails import characters
        rng = run.rng("trails")
        for c in characters():
            if c.lower() == "djk":
                continue
            run.trails[c] = tuple(int(random_colour(rng)[i:i + 2], 16) for i in (0, 2, 4))
        run.spoiler["trails"] = {c: "%02x%02x%02x" % rgb for c, rgb in run.trails.items()}


# ---- 3. Archetypes ------------------------------------------------------------------------
# The stats that make an archetype: every named field (chars.STATS) but a sound threshold and
# the hitboxes (they follow each model's size).
NOT_ARCHETYPE = {"speed_sound", "hitbox", "wallride_box"}


def arch_stats():
    import chars
    return {k: v for k, v in chars.STATS.items() if k not in NOT_ARCHETYPE}

def playable():
    """The 24 playable characters' file names (chars.IDS, as the files are spelt)."""
    import chars
    files = {f.lower(): f for f in chars.characters()}
    return [files[f.lower()] for f, _ in chars.IDS]


def archetypes():
    """[(name, [characters], {stat: value})]: the playable characters grouped by identical
    named stats (chars.STATS, both movement sets)."""
    import chars
    groups = {}
    for f in playable():
        data, off = chars.read(f)
        vals = tuple((k, chars.get(data, off, o + chars.SET * s, t)) for k, (o, t, both, _) in sorted(arch_stats().items())
                     for s in ((0, 1) if both else (0,)))
        groups.setdefault(vals, []).append(f)
    out = []
    for vals, members in groups.items():
        stats = {}
        for k, v in vals:
            stats.setdefault(k, []).append(v)
        out.append(("/".join(members), members, stats))
    return sorted(out, key=lambda a: a[0])


def randomize_archetypes(run):
    o = run.opts("archetypes")
    if o is None:
        return
    import chars
    rng = run.rng("archetypes")
    types = archetypes()
    who = o.get("characters", playable())   # (default: every playable character)
    log = {"archetypes": {name: members for name, members, _ in types}, "given": {}}
    for c in who:
        c = next(f for f in playable() if f.lower() == c.lower() or chars.DISPLAY[f.lower()].lower() == c.lower())
        own = next(name for name, members, _ in types if c in members)
        pick = rng.choice([t for t in types if t[0] != own] or types)
        data, off = chars.read(c)
        data = bytearray(data)
        for k, (o_, t, both, _) in arch_stats().items():
            vals = pick[2][k]
            for s, v in zip((0, 1) if both else (0,), vals):
                struct.pack_into("<" + t, data, off + o_ + chars.SET * s, v)
        run.player_bins[c] = data
        log["given"][c] = {"from": own, "to": pick[0]}
    run.spoiler["archetypes"] = log


def randomize_starter(run):
    """The character a new game starts with (vanilla Yoyo): one byte of the New Game code."""
    o = run.opts("starter")
    if o is None:
        return
    import chars
    pool = [i for i, (f, _) in enumerate(chars.IDS) if i != STARTER]
    if "characters" in o:
        want = {c.lower() for c in o["characters"]}
        pool = [i for i, (f, n) in enumerate(chars.IDS) if f.lower() in want or n.lower() in want]
    run.starter = run.rng("starter").choice(pool)
    run.spoiler["starter"] = chars.IDS[run.starter][1]


def patch_xbe(run, path):
    """The randomizer's own XBE edits (after the outfit build): the starter, the GG-notebook's
    goal texts."""
    from challenge_names import Text, row_of_stage, write_row
    from xbe_patch import patch_file
    if run.patches:
        patch_file(path, path, run.patches)
    t = Text(open(path, "rb").read())
    if run.starter is not None:
        o = t.va2off(STARTER_CODE)
        assert t.data[o:o + 4] == bytes([0x6a, STARTER, 0x6a, 0x0d]), "New Game starter code not found"
        t.data[o + 1] = run.starter
        o = t.va2off(INIT_UNLOCKS)   # (the starter also playable from the start: RANDO5 lacked it)
        assert t.data[o:o + 3] == bytes.fromhex("c74614") and struct.unpack_from("<I", t.data, o + 3)[0] == 0x46
        struct.pack_into("<I", t.data, o + 3, 0x46 | 1 << run.starter)
    if run.unlock_table is not None:
        struct.pack_into("<14i", t.data, t.va2off(UNLOCK_TABLE), *run.unlock_table)
    for stage, text in sorted(run.notebook.items()):
        try:
            write_row(t, row_of_stage(t, stage), {"goal": text})
        except ValueError as e:
            print(f"GG-notebook text of stage {stage} left vanilla: {e}")
            run.spoiler.setdefault("notebook_skipped", []).append(stage)
    open(path, "wb").write(bytes(t.data))


# ---- 4 / 5. Tape and graffiti souls ---------------------------------------------------------
# Per level (stage): its story missions share one soul list (8 records, mission_extras.souls)
# and the tape; every story mission gets the same new positions.
SOUL_APART = 250.0     # new souls at least this far from each other and from the tape
SOUL_HEADROOM = 40.0   # clear space above a new soul's floor point
FLOOR_UP = 0.9         # a walkable floor's normal y


def story_missions(stage):
    from level_doc import story_sets
    try:
        return sorted({m for ms in story_sets(stage) for m in ms})
    except Exception:
        return []


def floor_spots(col):
    """Walkable floor triangles with their area (area-weighted sampling)."""
    from random_spots import triangles
    return [(area, v0, v1, v2) for area, v0, v1, v2, n in triangles(col, 30) if n[1] >= FLOOR_UP]


def new_soul_spots(stage, count, keep_away, rng, tries=4000):
    """count soul points (floating SOUL_HEIGHT above a walkable floor) the player can reach:
    in line of sight (waist height) from a place they stand in a normal playthrough (vanilla
    spray paths, Graffiti Stops, souls, tape) within random_spots' reach, SOUL_APART apart."""
    import bisect
    import math
    import random_spots as rs
    from layout_extras import SOUL_HEIGHT
    from level_doc import MISSION_DIR as MD, stage_file
    from mission_bin import tag_objects
    from mission_dat import read_spots
    from mission_extras import souls, tape
    from tagmove import Collision, add, scale, sub
    ms = story_missions(stage)
    if not ms:
        return []
    col = Collision(stage_file(stage))
    data = open(os.path.join(MD, f"mssn{ms[0]}.bin"), "rb").read()
    anchors = rs.anchors(col, data, read_spots(os.path.join(MD, f"mssn{ms[0]}.dat")), tag_objects(data))
    for m in ms:   # + the vanilla souls and the tape (waist height above their floor)
        d = open(os.path.join(MD, f"mssn{m}.bin"), "rb").read()
        pts = [a for _, _, a, _, _ in souls(d)] + ([tape(d)[1]] if tape(d) else [])
        for p in pts:
            g = rs.ground_below(col, p)
            if g is not None:
                anchors.append((p[0], g + rs.WAIST, p[2]))
    floors = floor_spots(col)
    if not floors or not anchors:
        return []
    acc, total = [], 0.0
    for f in floors:
        total += f[0]
        acc.append(total)
    out, taken = [], list(keep_away)
    for _ in range(tries):
        if len(out) >= count:
            break
        _, v0, v1, v2 = floors[bisect.bisect(acc, rng.random() * total)]
        a, b = rng.random(), rng.random()
        if a + b > 1:
            a, b = 1 - a, 1 - b
        p = add(v0, add(scale(sub(v1, v0), a), scale(sub(v2, v0), b)))
        g = rs.ground_below(col, p)
        if g is None or abs(g - p[1]) > 2:
            continue   # (something above the triangle: not the top floor here)
        if col.raycast((p[0], g + 2, p[2]), (0, 1, 0), SOUL_HEADROOM) is not None:
            continue
        if any(math.dist(p, q) < SOUL_APART for q in taken):
            continue
        F = (p[0], g + rs.WAIST, p[2])
        seen = False
        for A in anchors:
            if math.hypot(A[0] - F[0], A[2] - F[2]) > rs.REACH_H or abs(A[1] - F[1]) > rs.REACH_V:
                continue
            d = sub(F, A)
            ln = math.sqrt(sum(c * c for c in d))
            if ln < 1 or col.raycast(A, scale(d, 1 / ln), ln - 1) is None:
                seen = True
                break
        if not seen:
            continue
        spot = (p[0], g + SOUL_HEIGHT, p[2])
        out.append(spot)
        taken.append(spot)
    return out


def randomize_tape_souls(run):
    ot, osl = run.opts("tape"), run.opts("souls")
    if ot is None and osl is None:
        return
    from level_doc import STAGES
    from mission_extras import move_soul, set_tape, souls, tape
    rt, rsl = run.rng("tape"), run.rng("souls")
    log_t, log_s = {}, {}
    for stage in sorted(STAGES):
        ms = [m for m in story_missions(stage) if os.path.exists(os.path.join(MISSION_DIR, f"mssn{m}.bin"))]
        if not ms:
            continue
        ref = next((open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read() for m in ms
                    if souls(open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read())), None)
        if ref is None:
            continue
        vs = [a for _, _, a, _, _ in souls(ref)]
        tp = next((tape(open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read())[1] for m in ms
                   if tape(open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read())), None)
        new_souls, new_tape = list(vs), tp
        shuffled, swapped = None, None   # (shuffle: record k takes record shuffled[k]'s spot)
        if ot is not None and tp is not None and vs:   # 4: the tape swaps with a vanilla soul spot
            k = rt.randrange(len(vs))
            new_tape, new_souls[k] = vs[k], tp
            swapped = k
            log_t[stage] = {"tape": [round(c, 1) for c in new_tape], "swapped_with_soul": k}
        if osl is not None and osl.get("mode", "shuffle") == "custom":   # 5: new reachable spots
            spots = new_soul_spots(stage, len(vs), [new_tape] if new_tape else [], rsl)
            for k, sp in enumerate(spots):
                new_souls[k] = sp
            log_s[stage] = {"mode": "custom", "moved": len(spots), "of": len(vs),
                            "souls": [[round(c, 1) for c in p] for p in new_souls]}
        elif osl is not None:   # 5: the level's own soul spots, mixed between its souls
            order = list(range(len(new_souls)))
            while len(order) > 1 and order == sorted(order):
                rsl.shuffle(order)
            new_souls = [new_souls[j] for j in order]
            shuffled = order
            log_s[stage] = {"mode": "shuffle", "record_gets_spot_of": order,
                            "souls": [[round(c, 1) for c in p] for p in new_souls]}
        for m in ms:
            data = run.mission(m)
            if new_tape is not None and tape(data):
                set_tape(data, new_tape)
            if shuffled is not None:   # a vanilla spot comes with its own B / C (reveal camera)
                own = souls(open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read())
                for k, j in enumerate(shuffled):
                    if k >= len(souls(data)) or j >= len(own) or j == swapped:
                        continue
                    o = souls(data)[k][0]
                    for f, pt in zip((0, 16, 32), own[j][2:]):
                        struct.pack_into("<3f", data, o + f, *pt)
            for k, p in enumerate(new_souls):
                if k < len(souls(data)) and p != souls(data)[k][2]:
                    move_soul(data, k, p)
    if ot is not None:
        run.spoiler["tape"] = log_t
    if osl is not None:
        run.spoiler["souls"] = log_s


# ---- 7 / 8. Graffiti sizes and number -------------------------------------------------------
# Per level a layout spec (tools/layout.py, built with --no-iso into out/layouts/<run>_s<stage>/):
# a tag whose size changes is removed and re-added as a clone of a template of the new class
# at its own wall point (in its chapter group); extra tags go to random reachable walls
# (random_spots' search). Graffiti Stops are never touched. Sizes: classes 0-4 (SS..XL,
# spot["count"]); a new size must fit flat on the wall (tagmove.fits) and not overlap any
# other tag (TAG_GAP apart on the same wall).
TAG_GAP = 8.0
NO_TAG_CHANGES = {0}   # the Garage: its tags are the opening tutorial's
COUNT_RANGE = (0.5, 1.5)   # a chapter group's new tag count, x its vanilla count (at least 1)


def level_tags(stage):
    """(col, [tag dicts], {class: template tag id}) of the level's main story tag set."""
    from level_doc import MISSION_DIR as MD, stage_file
    from mission_bin import tag_objects
    from mission_dat import read_spots
    from tagmove import Collision, tag_frame, wall_contact, add, scale
    ms = story_missions(stage)
    from level_doc import story_sets
    m0 = story_sets(stage)[0][0]
    dpath = os.path.join(MD, f"mssn{m0}.dat")
    dat = open(dpath, "rb").read()
    spots = read_spots(dpath)
    objs = list(tag_objects(open(os.path.join(MD, f"mssn{m0}.bin"), "rb").read(), len(spots)))
    col = Collision(stage_file(stage))
    tags, templates = [], {}
    for s_, o in zip(spots, objs):
        n, right, up, w, h, flat = tag_frame(dat, s_)
        t = {"id": s_["id"], "stop": bool(o["trigger_box"]), "group": o["group"], "cls": s_["count"],
             "w": w, "h": h, "n": n, "right": right, "pos": s_["pos"], "flat": flat}
        if not t["stop"]:
            t["wall"] = wall_contact(col, s_, n)   # (a spot's position is its bottom centre)
        tags.append(t)
    # templates: per class the most common size among level, flat, upright tags (a clone takes
    # its template's frame: a tilted template gives tilted tags, OUTFIT-era RANDO2 stage 23)
    from collections import Counter
    for cls in sorted({t["cls"] for t in tags if not t["stop"]}):
        ok = [t for t in tags if not t["stop"] and t["cls"] == cls and t["flat"] and abs(t["n"][1]) < 0.05
              and abs(t["right"][1]) < 0.02 and t["wall"] is not None]
        if ok:
            size = Counter((round(t["w"]), round(t["h"])) for t in ok).most_common(1)[0][0]
            templates[cls] = next(t for t in ok if (round(t["w"]), round(t["h"])) == size)
    return col, tags, templates


def placeable(col, w, n, width, height):
    """The editor's own checks for a tag at wall point w facing n (layout.plan_tag): the whole
    rectangle sits flat on the wall, and there is ground in front to spray from (a rebuilt
    spray box; vanilla tags reached from a rail / ledge fail this and keep their size)."""
    from layout_tags import Frame, ground_in_front
    from tagmove import fits, normalize
    if abs(n[0]) + abs(n[2]) < 0.1:
        return False   # (a floor / ceiling tag: not resized)
    # (exactly what the layout spec will hold: the point rounded to 3 decimals, the normal
    # horizontal and rounded to 4, as the editor reads them)
    w = tuple(round(c, 3) for c in w)
    n = normalize((round(n[0], 4), 0.0, round(n[2], 4)))
    r = normalize((n[2], 0.0, -n[0]))
    return fits(col, w, n, r, (0.0, 1.0, 0.0), width, height) and \
        ground_in_front(col, Frame(w, r, n, (0.0, 1.0, 0.0)), width) is not None


def overlaps(a, b):
    """Two tag rectangles on (about) the same wall overlap (with TAG_GAP)?"""
    from tagmove import dot, sub
    if dot(a["n"], b["n"]) < 0.9:
        return False
    d = sub(b["wall"], a["wall"])
    if abs(dot(d, a["n"])) > 30:
        return False
    along = abs(dot(d, a["right"]))
    if along > (a["w"] + b["w"]) / 2 + TAG_GAP:
        return False
    return -(b["h"] + TAG_GAP) < d[1] < a["h"] + TAG_GAP


_ANCHORS = {}


def random_wall(col, run, stage, width, height, placed, rng, tries=20000):
    """A random reachable wall spot for a width x height tag (random_spots' rules) away from
    the tags placed so far."""
    import math
    import random_spots as rs
    from level_doc import MISSION_DIR as MD, story_sets
    from mission_bin import tag_objects
    from mission_dat import read_spots
    from tagmove import normalize
    if stage not in _ANCHORS:
        m0 = story_sets(stage)[0][0]
        data = open(os.path.join(MD, f"mssn{m0}.bin"), "rb").read()
        spots = read_spots(os.path.join(MD, f"mssn{m0}.dat"))
        tris = rs.walls(col)
        _ANCHORS[stage] = (rs.anchors(col, data, spots, list(tag_objects(data, len(spots)))), tris,
                           sum(t[0] for t in tris), [s_["pos"] for s_, o in zip(spots, tag_objects(data, len(spots))) if o["trigger_box"]])
    anchors, tris, total, stops = _ANCHORS[stage]
    for _ in range(tries):
        r = rng.random() * total
        for tri in tris:
            r -= tri[0]
            if r <= 0:
                break
        spot = rs.try_spot(col, tri, rng, width, height)
        if spot is None:
            continue
        w, n = spot
        cand = {"wall": w, "n": n, "right": normalize((n[2], 0.0, -n[0])), "w": width, "h": height}
        if any(math.dist(w, p["wall"]) < rs.MIN_APART for p in placed) or any(math.dist(w, s_) < rs.STOP_CLEARANCE for s_ in stops):
            continue
        if any(overlaps(cand, p) for p in placed):
            continue
        if not rs.reachable(col, w, n, anchors) or not placeable(col, w, n, width, height):
            continue
        return w, n
    return None


class TagPlan:
    """A level's tags being redrawn (randomize_tags): final = the placed tags (dicts with wall, n, right, w, h, cls, group, id
    or new + clone); removed / added / resized / regrouped / moved = what changed."""

    def __init__(self, run, stage, col, tags, templates, rsz, rct):
        self.run, self.stage, self.col, self.tags, self.templates = run, stage, col, tags, templates
        self.rsz, self.rct = rsz, rct   # (the sizes' and the counts' generators; None: not randomized)
        self.final = []
        self.removed, self.added, self.resized, self.regrouped, self.moved = [], [], [], [], []
        self.groups = sorted({t["group"] for t in tags})

    def targets(self, counts):
        """{group: how many tags}: a random share of its vanilla count (counts: the range), else that count."""
        out = {}
        for g in self.groups:
            n = sum(1 for t in self.tags if t["group"] == g)
            out[g] = n if counts is None else max(1, self.rct.randint(round(n * counts[0]), round(n * counts[1])))
        return out

    def vanilla_spots(self, targets):
        """8 (vanilla spots): every group draws its tags from all the level's vanilla spots (any group: a Chapter 7 spot can
        turn up in Chapter 1); a spot keeps its own place, only its group changes, the spots nobody draws are removed.
        Returns {group: its tags}."""
        pool = list(self.tags)
        self.rct.shuffle(pool)
        while sum(targets.values()) > len(pool):   # (more wanted than the level has spots)
            targets[max(targets, key=targets.get)] -= 1
        assign, k = {}, 0
        for g in self.groups:
            assign[g] = pool[k:k + targets[g]]
            k += targets[g]
        self.removed += [t["id"] for t in pool[k:]]
        return assign

    def take(self, g, assigned):
        """Group g's drawn vanilla tags, regrouped."""
        self.regrouped += [{"tag": t["id"], "from": t["group"], "to": g} for t in assigned if t["group"] != g]
        return [dict(t, group=g) for t in assigned]

    def cut(self, g, target):
        """8 (custom spots): group g's own tags cut to the target. Returns (the ones kept, how many more it needs)."""
        mine = [t for t in self.tags if t["group"] == g]
        self.rct.shuffle(mine)
        self.removed += [t["id"] for t in mine[target:]]
        return mine[:target], max(0, target - len(mine))

    def size_for(self, t):
        """7: a random size class for a kept vanilla tag: the first that fits its wall, from the drawn one down."""
        want = self.rsz.choice(sorted(self.templates))
        for c in [want] + sorted((c for c in self.templates if c < want), reverse=True):
            tp = self.templates[c]
            cand = dict(t, w=tp["w"], h=tp["h"], cls=c)
            if c == t["cls"] or (placeable(self.col, t["wall"], t["n"], tp["w"], tp["h"])
                                 and not any(overlaps(cand, f) for f in self.final)
                                 and not any(overlaps(cand, o) for o in self.tags
                                             if o["id"] != t["id"] and o["id"] not in self.removed)):
                return c
        return t["cls"]

    def keep(self, t, g):
        """A vanilla tag stays (group g), at a new size if those are randomized."""
        cls = self.size_for(t) if self.rsz else t["cls"]
        if cls != t["cls"]:
            self.removed.append(t["id"])
            tp = self.templates[cls]
            self.final.append(dict(t, w=tp["w"], h=tp["h"], cls=cls, new=f"z{t['id']}", clone=tp["id"]))
            self.resized.append({"tag": t["id"], "from": t["cls"], "to": cls})
            return
        self.final.append(t)
        if any(r["tag"] == t["id"] for r in self.regrouped):
            self.moved.append({"id": t["id"], "group": g})

    def add(self, g, count):
        """Extra tags of group g at random reachable walls."""
        from tagmove import normalize
        mine = [t for t in self.tags if t["group"] == g]
        for k in range(count):
            cls = self.rct.choice(sorted(self.templates)) if self.rsz else max(
                self.templates, key=lambda c: sum(1 for t in mine if t["cls"] == c))
            tp = self.templates[cls]
            spot = random_wall(self.col, self.run, self.stage, tp["w"], tp["h"], self.final, self.rct)
            if spot is None:
                break
            w, n = spot
            self.final.append({"wall": w, "n": n, "right": normalize((n[2], 0.0, -n[0])), "w": tp["w"], "h": tp["h"], "cls": cls,
                               "group": g, "new": f"x{g}_{k}", "clone": tp["id"]})
            self.added.append({"group": g, "cls": cls, "wall": [round(c, 1) for c in w]})

    def entries(self):
        """layout.py's "tags"."""
        new = [{"new": t["new"], "clone": t["clone"], "group": t["group"],
                "wall": [round(c, 3) for c in t["wall"]], "normal": [round(t["n"][0], 4), 0, round(t["n"][2], 4)]}
               for t in self.final if "new" in t]
        return new + self.moved   # (vanilla-spot mode: a kept tag that changes group)

    def log(self, mode, warnings):
        count = lambda tags, g: sum(1 for t in tags if t["group"] == g)
        return {"mode": mode, "per_group": {g: [count(self.tags, g), count(self.final, g)] for g in self.groups},
                "tags": len(self.final), "vanilla": len(self.tags), "removed": len(set(self.removed)) - len(self.resized),
                "added": self.added, "regrouped": self.regrouped, "resized": self.resized, "warnings": warnings[:10]}


def build_tags(run, stage, entries, removed):
    """layout.py on the level's new tags; its missions (.bin / .dat) into the run. Returns its warnings, None if it failed."""
    import subprocess
    name = f"{run.name}_s{stage:02d}"
    spec = {"name": name, "stage": stage, "quicksave": False, "label": False, "rename_challenges": False,
            "tags": entries, "remove": sorted(set(removed))}
    path = os.path.join(run.out_dir, f"{name}.json")
    json.dump(spec, open(path, "w"), indent=1)
    r = subprocess.run([sys.executable, os.path.join(TOOLS, "layout.py"), path, "--no-iso"],
                       capture_output=True, text=True)
    if r.returncode:
        print(f"stage {stage}: layout failed, tags left vanilla\n{r.stdout[-800:]}{r.stderr[-800:]}")
        return None
    lay_dir = os.path.join(ROOT, "out", "layouts", name)
    for f in sorted(os.listdir(lay_dir)):
        if f.startswith("mssn") and f.endswith(".bin"):
            run.missions[f[4:8]] = bytearray(open(os.path.join(lay_dir, f), "rb").read())
        elif f.startswith("mssn") and f.endswith(".dat"):
            run.mission_dats[f[4:8]] = os.path.join(lay_dir, f)
    if "WARNINGS:" not in r.stdout:
        return []
    return [l.strip() for l in r.stdout.split("WARNINGS:")[-1].splitlines() if l.strip()]


def randomize_tags(run):
    sizes, counts = run.opts("tag_sizes"), run.opts("tag_count")
    if sizes is None and counts is None:
        return
    from level_doc import STAGES
    rsz, rct = run.rng("tag_sizes") if sizes is not None else None, run.rng("tag_count")
    mode = (counts or {}).get("mode", "vanilla")
    shares = None if counts is None else counts.get("range", COUNT_RANGE)
    log = {}
    for stage in sorted(STAGES):
        if not story_missions(stage) or stage in NO_TAG_CHANGES:
            continue
        try:
            col, tags, templates = level_tags(stage)
        except Exception as e:
            print(f"stage {stage}: tags skipped ({e})")
            continue
        tags = [t for t in tags if not t["stop"] and t["wall"] is not None]
        if not tags or not templates:
            continue
        plan = TagPlan(run, stage, col, tags, templates, rsz, rct)
        targets = plan.targets(shares)
        assign = plan.vanilla_spots(targets) if counts is not None and mode == "vanilla" else None
        for g in plan.groups:
            need = 0
            if assign is not None:
                kept = plan.take(g, assign[g])
            elif counts is not None:
                kept, need = plan.cut(g, targets[g])
            else:
                kept = [t for t in tags if t["group"] == g]
            for t in kept:
                plan.keep(t, g)
            plan.add(g, need)
        entries = plan.entries()
        if not entries and not plan.removed:
            continue
        warnings = build_tags(run, stage, entries, plan.removed)
        if warnings is not None:
            log[stage] = plan.log(mode if counts is not None else "count vanilla", warnings)
    run.spoiler["tags"] = log


# ---- 6. Main goal per level --------------------------------------------------------------
# The story missions whose goal is "spray every tag" (condition 8, block +380: 0110, 0120,
# 0230, 0240, 0250, 0450, 0460, 0470) switch their story outputs (the mission ends in +396)
# directly. Here condition 8 keeps its own guard outputs and switches a new signal S
# ("graffiti done") instead; a new AND node (condition 32) needs S + the extra goal and then
# switches the original outputs (once: its own guard D). A radio message says what is left.
# Extra goals: the tape (its bank-3 save flag L, the tape record's 4th field: signal L*8+3),
# souls (condition 5 [0, id]: the soul's bit in save +0x118, set when collected, 0x39e80).
# Souls: records 5-7 = the level's free-standing (default) souls, 0-4 = challenge rewards.
GOALS = {"graffiti": "SPRAY ALL GRAFFITI", "tape": "NOW GRAB THE MYSTERY TAPE",
         "default_souls": "NOW GRAB THE 3 GRAFFITI SOULS", "random_soul": "NOW FIND GRAFFITI SOUL %s",
         "all_souls": "NOW GRAB ALL %d GRAFFITI SOULS"}
DEFAULT_SOULS = (5, 6, 7)
# The GG-notebook's goal line of the level (the challenge name table's goal field; one row per
# level, and each goal mission is in its own level) and the spoiler's description
# (short: the free string space is a few Japanese strings, the longest 47 bytes)
NOTEBOOK = {"tape": "Spray it all, then grab the tape!",
            "default_souls": "Spray it all, then grab 3 souls!",
            "random_soul": "Spray it all, then find soul %s!",
            "all_souls": "Spray it all, then grab %d souls!"}
DESCRIPTION = {"graffiti": "spray every graffiti tag (vanilla)",
               "tape": "spray every tag, then collect the level's mystery tape",
               "default_souls": "spray every tag, then collect the level's 3 free-standing graffiti souls",
               "random_soul": "spray every tag, then collect graffiti soul %s (record %d, a free-standing one)",
               "all_souls": "spray every tag, then collect all %d graffiti souls of the level "
                            "(incl. the 5 street-challenge rewards: needs every challenge)"}


GOAL_MISSIONS = ["0110", "0120", "0230", "0240", "0250", "0450", "0460", "0470"]   # (condition 8 story goals)


def pick_goal(rng, kind, data):
    """Goal `kind` for a mission: (the spoiler's fields + "need": the tape's input signal, or the soul ids; its radio text), (None,
    None) when the mission has no tape / souls for it (or kind is "graffiti")."""
    recs, t = list(souls(data)), tape(data)
    if kind == "tape" and t:
        number = struct.unpack_from("<I", data, t[0] + 12)[0]
        return {"need": [(number * 8 + 3) | ON], "goal": kind, "description": DESCRIPTION[kind], "notebook": NOTEBOOK[kind]}, GOALS[kind]
    if not recs:
        return None, None
    if kind == "default_souls":
        ids = [recs[k][1] for k in DEFAULT_SOULS if k < len(recs)]
        return {"need": ids, "description": DESCRIPTION[kind], "notebook": NOTEBOOK[kind], "goal": kind}, GOALS[kind]
    if kind == "random_soul":
        k = rng.choice([k for k in DEFAULT_SOULS if k < len(recs)] or list(range(len(recs))))
        sid = recs[k][1]   # (Roboy's picker numbers designs id + 1)
        return {"need": [sid], "description": DESCRIPTION[kind] % (sid + 1, k), "notebook": NOTEBOOK[kind] % (sid + 1),
                "soul_id": sid, "soul_pos": [round(c, 1) for c in recs[k][2]], "goal": kind}, GOALS[kind] % (sid + 1)
    if kind == "all_souls":
        n = len(recs)
        return {"need": [r[1] for r in recs], "description": DESCRIPTION[kind] % n, "notebook": NOTEBOOK[kind] % n,
                "goal": kind}, GOALS[kind] % n
    return None, None


def randomize_goals(run):
    o = run.opts("goals")
    if o is None:
        return
    from fights import message_nodes
    from mission_header import stage_of
    from level_doc import STAGES as LEVELS
    rng = run.rng("goals")
    kinds = o.get("kinds", list(GOALS))
    log = {}
    for path in sorted(os.listdir(MISSION_DIR)):
        if not (path.startswith("mssn") and path.endswith(".bin")) or path[4] == "3":   # (not Test Runs)
            continue
        m = path[4:8]
        vanilla = open(os.path.join(MISSION_DIR, path), "rb").read()
        try:
            if not any(n["block"] == 380 and n["type"] == 8 for n in nodes(vanilla)):
                continue
        except Exception:
            continue
        data = run.mission(m)
        kind = rng.choice(kinds)
        n8 = next(n for n in nodes(data) if n["block"] == 380 and n["type"] == 8)
        own = {v & 0x7FFFF for v in n8["A"]}
        guard = [v for v in n8["B"] if v & 0x7FFFF in own]
        story = [v for v in n8["B"] if v & 0x7FFFF not in own]
        stage = stage_of(vanilla)
        entry = {"mission": m, "chapter": int(m[1]), "level": LEVELS.get(stage, (None, str(stage)))[1]}
        goal, text = pick_goal(rng, kind, data)
        if goal is None:   # ("graffiti", or no tape / souls in this mission)
            entry.update(goal="graffiti", description=DESCRIPTION["graffiti"])
            log[m] = entry
            continue
        need = goal.pop("need")
        entry.update(goal)
        entry["radio"] = f"GRAFFITI DONE! {text}"
        run.notebook[stage] = entry["notebook"]
        # (S = a bank-3 save flag, 100 + 2 k: condition 8 only fires as the last tag is sprayed,
        # a save before the goal lost a plain S: in-game IG12)
        # (D, the AND's "story started", likewise a bank-3 flag 116 + k: a plain D is off again
        # when the mission reloads with S on, and the story started twice: in-game IG14)
        D, *T = free_signals(data, 1 + (len(need) if kind != "tape" else 0), start=0x900)
        if m in GOAL_MISSIONS:
            S = (100 + 2 * GOAL_MISSIONS.index(m)) * 8 + 3
            D = (116 + GOAL_MISSIONS.index(m)) * 8 + 3
        else:
            S = free_signals(data, 1, start=0x980)[0]
        write_list(data, n8, "B", guard + [S | ON])
        new = []
        ins = [S | ON, D]
        if kind == "tape":
            ins += need
        else:
            for sid, tsig in zip(need, T):   # condition 5: soul sid collected -> T on
                new.append(node([S | ON], [tsig | ON], 5, [0, sid], data))
                ins.append(tsig | ON)
        new.append(node(ins, story + [D | ON], 32, [], data))
        grow_block(data, 380, 84, new, at=n8["index"] + 1)
        cond = node([], [], 32, [], data)
        # (after the AND, and only with D off: a goal already met when the last tag is sprayed
        # starts the story at once, and its cutscene cut the message off: RANDO_IG4)
        message_nodes(data, cond, f"GRAFFITI DONE! {text}", n8["index"] + 1 + len(new), [S | ON, D])
        log[m] = entry
    run.spoiler["goals"] = log


# ---- 9. The Garage tutorial (mssn0101) -----------------------------------------------------
# Its steps are condition nodes in block +380 (node index: condition, the vanilla value) and
# Roboy's texts are type-191 / 192 nodes (English = string pointer 1 of 7; the other
# languages but Japanese are empty). Condition 34 [player, case, float]: case 0 jumps, 1 grind
# time (float seconds x 60 frames), 2 spray cans held, 3 boosts (xbe_patch boost_count: a
# count, args[2] = the count - 1 as an integer); condition 7 [0, n]: n tags fully sprayed.
TUTORIAL = "0101"
RESET_SIGNAL = 0x640   # (node 80 [0] resets the player's move counters when it is on)
TUTORIAL_STEPS = {   # name: (node index, kind, vanilla, range)
    "jump_1": (5, "float", 1, (1, 3)), "jump_2": (6, "float", 3, (2, 8)),
    "grind_1": (7, "float", 1, (1, 4)), "grind_2": (8, "float", 1, (1, 4)),
    "cans": (9, "float", 10, (10, 20)), "tags": (10, "tags", 1, (1, 3)), "boosts": (12, "boost", 1, (1, 3))}
# (cans at most the smallest can capacity of any archetype, 20: more never completes; worst case
# 20 cans + 3 tags + 3 boosts x 10 cans < the 80 cans of mssn0101: 55 yellow + 5 blue x 5)
TUTORIAL_TEXTS = {   # message node index: [(vanilla text, new text with {step})]
    17: [("and jump 1 time!", "and jump {jump_1} {jump_1_s}!")],
    18: [("jump 3 times", "jump {jump_2} times")],
    20: [("and jump $c53 times$c1!", "and jump $c5{jump_2} times$c1!")],
    23: [("$c5Grind a rail$c1!", "$c5Grind a rail for {grind_1} {grind_1_s}$c1!")],
    26: [("Grind $c5one more time$c1!", "Grind $c5{grind_2} {grind_2_s} more$c1!")],
    27: [("$c510 of those$c1", "$c5{cans} of those$c1")],
    30: [("Collect $c510 Spray Cans$c1!", "Collect $c5{cans} Spray Cans$c1!")],
    31: [("Go to $c5the round-shaped mark$c1", "Tag $c5{tags} {tags_s}$c1: go to $c5the round-shaped mark$c1")],
    34: [("to tag!", "to tag!$nTag {tags} {tags_s}!")],
    38: [("and press the $c5\x81gB button\x81h$c1.", "and press the $c5\x81gB button\x81h$c1,$n$c5{boosts} {boosts_s}$c1.")],
    40: [("perform a$n$c5Boost Dash$c1", "perform$n$c5{boosts} Boost {dashes}$c1")],
}


def randomize_tutorial(run):
    o = run.opts("tutorial")
    if o is None:
        return
    rng = run.rng("tutorial")
    data = run.mission(TUTORIAL)
    ns = {(n["block"], n["index"]): n for n in nodes(data)}
    vals = {}
    cap = min(st["cans"][0] for _, _, st in archetypes())   # (the smallest can capacity: 20)
    for name, (idx, kind, vanilla, (lo, hi)) in TUTORIAL_STEPS.items():
        lo, hi = o.get(name, [lo, hi])
        if name == "cans":   # a character holding fewer cans than asked never completes it
            hi = min(hi, cap)   # (user, RANDO7: a 25-can archetype asked for 27)
        v = rng.randint(lo, hi)
        if name == "jump_2":
            v = max(v, vals["jump_1"] + 1)   # (the second jump step: more than the first)
        vals[name] = v
        n = ns[(380, idx)]
        if kind == "float":
            assert n["type"] == 34 and struct.unpack_from("<f", data, n["offset"] + 28)[0] == vanilla
            struct.pack_into("<f", data, n["offset"] + 28, float(v))
        elif kind == "tags":
            assert n["type"] == 7 and n["args"][1] == vanilla
            struct.pack_into("<i", data, n["offset"] + 24, v)
        else:   # boost: count > args[2]
            assert n["type"] == 34 and n["args"][1] == 3 and n["args"][2] == 0
            struct.pack_into("<i", data, n["offset"] + 28, v - 1)
    words = dict(vals)
    for k, unit in (("jump_1", "time"), ("grind_1", "second"), ("grind_2", "second"), ("tags", "tag"),
                    ("boosts", "time")):
        words[k + "_s"] = unit if vals[k] == 1 else unit + "s"
    words["dashes"] = "Dash" if vals["boosts"] == 1 else "Dashes"
    for idx, reps in TUTORIAL_TEXTS.items():
        n = ns[(388, idx)]
        ptr = struct.unpack_from("<I", data, n["offset"] + 24)[0]
        text = bytes(data[ptr:data.index(b"\0", ptr)]).decode("latin-1")
        for old, new in reps:
            if old not in text:
                raise ValueError(f"tutorial text {idx}: {old!r} not found")
            text = text.replace(old, new.format(**words))
        struct.pack_into("<I", data, n["offset"] + 24, append(data, text.encode("latin-1") + b"\0"))
    # The steps' counters are reset (node 80, fn_7fda0) on signal 0x640, switched by each step's
    # on-screen text, the same node that starts the step's condition: the second grind step
    # could see the first grind (+0x1064 = the last grind's length) and pass at once (user,
    # RANDO6: grind 4 s then 2 s). Its "Not bad. Try it again" message now resets them first.
    again = next(n for n in nodes(data) if n["block"] == 388 and n["type"] == 191 and
                 bytes(data[struct.unpack_from("<I", data, n["offset"] + 24)[0]:][:20]).startswith(b"Not bad."))
    write_list(data, again, "B", list(again["B"]) + [RESET_SIGNAL | ON])
    run.patches.append("boost_count")
    run.spoiler["tutorial"] = vals


# ---- 12. Spray cans ------------------------------------------------------------------------------
# Per level (each story tag set: its missions have identical cans, items.level_map) the can
# list (header +132; can = x, y, z, kind: 0 yellow = 1 spray can, 1 blue = 5, 2 / 3 health).
# "rearrange": the kinds shuffled over the level's can spots (the totals stay). "types": every
# can a random kind (weights; default the game's own mix: 81 % yellow, 11 % blue, 3 % / 5 %
# health), so the totals change; the Garage keeps its cans there (the tutorial needs up to
# 20 + 3 x 10 of its 80).
CAN_WEIGHTS = {0: 81, 1: 11, 2: 3, 3: 5}


def randomize_cans(run):
    o = run.opts("cans")
    if o is None:
        return
    from items import CAN_SIZE, can_groups, cans, spray_total
    from level_doc import STAGES, story_sets
    from level_doc import STAGES as LEVELS
    mode = o.get("mode", "rearrange")
    weights = {int(k): v for k, v in o.get("weights", CAN_WEIGHTS).items()}
    rng = run.rng("cans")
    log = {}
    for stage in sorted(STAGES):
        if mode == "types" and stage == 0:
            continue
        for ms in story_sets(stage):
            ref = cans(open(os.path.join(MISSION_DIR, f"mssn{ms[0]}.bin"), "rb").read())
            if not ref:
                continue
            kinds = [k for *_, k in ref]
            if mode == "rearrange":
                new = list(kinds)
                rng.shuffle(new)
            else:
                new = rng.choices(list(weights), weights=list(weights.values()), k=len(kinds))
            for m in ms:
                data = run.mission(m)
                mine = cans(data)
                if [k for *_, k in mine] != kinds:
                    print(f"cans: mssn{m} differs from mssn{ms[0]}, left vanilla")
                    continue
                groups = can_groups(data)
                for (g, i, *_), k in zip(mine, new):
                    struct.pack_into("<I", data, groups[g][1] + CAN_SIZE * i + 12, k)
            rows = lambda ks: [(0, 0, k) for k in ks]
            log[f"{stage} {ms[0]}"] = {"level": LEVELS[stage][1],
                                       "mode": mode, "pickups": len(kinds),
                                       "spray_cans": [spray_total(rows(kinds)), spray_total(rows(new))],
                                       "health": [sum(k in (2, 3) for k in kinds), sum(k in (2, 3) for k in new)]}
    run.spoiler["cans"] = log


# ---- 10 / 11. Character unlocks ----------------------------------------------------------------
# A character is playable when its bit (character id) is set in save +0x14 (fn_39d10 / fn_39cb0).
# Set by: New Game (0x3aeee: mov [esi+0x14], 0x46 = Corn, Gum, Yoyo); action node 214 [id] in the
# story and in-level character challenges (Beat 0110, Combo 0120, Rhyth 0240 …, Garam 0360,
# Boogie, Jazz, Soda, Clutch, Cube; Yoyo's 215 / 214 = his kidnapping, left alone); and the Test
# Run results (fn_11a8b0 / fn_11a6f0: Jet rank in every run of level L unlocks list position
# UNLOCK_TABLE[L], 14 entries, -1 = none; list position -> id = CHAR_LIST, the pause menu's
# order). "unlocks" shuffles who the nodes give, "testrun_unlocks" who the Test Runs give
# (`"mix": true` on "unlocks" shuffles both pools together); each vanilla character maps to
# one new one everywhere.
INIT_UNLOCKS = 0x3aeee          # c7 46 14 <imm32>
UNLOCK_TABLE, CHAR_LIST = 0x21c1fc, 0x21c450
UNLOCK_NODE, YOYO = 214, 6
AREA_STAGES = (10, 11, 12, 13, 20, 21, 22, 23, 24, 30, 31, 32, 33, 34)   # area table order (level index L)


def derange(pool, rng):
    """A shuffle of pool with nobody in their own place (when the pool has 2+ entries)."""
    new = list(pool)
    for _ in range(1000):
        rng.shuffle(new)
        if len(pool) < 2 or all(a != b for a, b in zip(pool, new)):
            break
    return new


def node_unlocks():
    """{char id: [(mission, node offset)]} of the action-214 unlocks (Yoyo's left out)."""
    out = {}
    for path in sorted(os.listdir(MISSION_DIR)):
        if not (path.startswith("mssn") and path.endswith(".bin")):
            continue
        try:
            ns = nodes(open(os.path.join(MISSION_DIR, path), "rb").read())
        except Exception:
            continue
        for n in ns:
            if n["type"] == UNLOCK_NODE and n["args"][0] != YOYO:
                out.setdefault(n["args"][0], []).append((path[4:8], n["offset"]))
    return out


def xbe_dwords(va, n):
    from challenge_names import Text
    t = Text(open(os.path.join(ROOT, "extracted", "default.xbe"), "rb").read())
    o = t.va2off(va)
    return list(struct.unpack_from(f"<{n}i", t.data, o))


def swap_models(run, swap, name, mode="challenges"):
    """The in-level challenge shows who it unlocks.
    "challenges" (default): only the story missions (0100-0999) whose node 73 [slot, id, start,
    1] puts a swapped character on an AI slot (Beat's race 0112, Soda's 0x71, Cube's 0x46):
    the node gets the new character and a load request (2, new) is added, the vanilla load
    stays (the mission's cutscenes need the vanilla model: RANDO8 crashed in 0111's "Beat
    arrives" cutscene with Beat's load swapped to Clutch).
    "all" (experimental, cutscene crashes): every load request (2, id) in header +52 (the
    loader hands the requested characters to the AI slots) and node 73 swapped in place."""
    out = {}
    if not swap:
        return out
    if mode == "challenges":
        for path in sorted(os.listdir(MISSION_DIR)):
            if not (path.startswith("mssn") and path.endswith(".bin")) or not 100 <= int(path[4:8]) < 1000:
                continue
            m = path[4:8]
            try:
                if not any(n["type"] == 73 and n["args"][1] in swap
                           for n in nodes(open(os.path.join(MISSION_DIR, path), "rb").read())):
                    continue
            except Exception:
                continue
            data = run.mission(m)   # (offsets from the edited file: blocks may have moved)
            hits = [(n["offset"] + 24, n["args"][1]) for n in nodes(data) if n["type"] == 73 and n["args"][1] in swap]
            for o, c in hits:
                struct.pack_into("<I", data, o, swap[c])
            off, cnt = struct.unpack_from("<2I", data, 52)
            tail = cnt   # (appended after the vanilla loads: their order hands out the AI slots)
            for c in sorted({swap[c] for _, c in hits}):
                if (2, c) not in [struct.unpack_from("<2I", data, off + 32 * i) for i in range(cnt)]:
                    r = bytearray(data[off:off + 32])
                    struct.pack_into("<2I", r, 0, 2, c)
                    grow_block(data, 52, 32, [bytes(r)], at=tail)
                    off, cnt = struct.unpack_from("<2I", data, 52)
                    tail = cnt
            out[m] = sorted({f"{name(c)} -> {name(swap[c])} (AI slot; {name(c)} still loaded)" for _, c in hits})
        return out
    for path in sorted(os.listdir(MISSION_DIR)):
        if not (path.startswith("mssn") and path.endswith(".bin")) or not 100 <= int(path[4:8]) < 1000:
            continue
        m = path[4:8]
        vanilla = bytes(run.missions[m]) if m in run.missions else open(os.path.join(MISSION_DIR, path), "rb").read()
        off, cnt = struct.unpack_from("<2I", vanilla, 52)   # (the edited file's offsets)
        hits = []
        for i in range(cnt):
            kind, arg = struct.unpack_from("<2I", vanilla, off + 32 * i)
            if kind == 2 and arg in swap:
                hits.append(("load", off + 32 * i + 4, arg))
        try:
            ns = nodes(vanilla)
        except Exception:
            ns = []
        for n in ns:
            if n["type"] == 73 and n["args"][1] in swap:
                hits.append(("slot", n["offset"] + 24, n["args"][1]))
        if not hits:
            continue
        data = run.mission(m)
        for what, o, c in hits:
            struct.pack_into("<I", data, o, swap[c])
        out[m] = sorted({f"{name(c)} -> {name(swap[c])}" for _, _, c in hits})
    return out


def randomize_unlocks(run):
    on, ot = run.opts("unlocks"), run.opts("testrun_unlocks")
    if on is None and ot is None:
        return
    import chars
    name = lambda c: chars.IDS[c][1]
    lst = xbe_dwords(CHAR_LIST, 24)
    table = xbe_dwords(UNLOCK_TABLE, 14)
    by_node = node_unlocks()
    node_chars = sorted(by_node)
    tr_chars = sorted({lst[p] for p in table if p >= 0})
    mix = on is not None and ot is not None and on.get("mix")
    perm = {}
    if mix:
        pool = node_chars + tr_chars
        new = list(pool)
        run.rng("unlocks").shuffle(new)
        perm = dict(zip(pool, new))
    else:
        for opts, pool, feat in ((on, node_chars, "unlocks"), (ot, tr_chars, "testrun_unlocks")):
            if opts is not None:
                new = list(pool)   # (a plain shuffle: the vanilla pairing as likely as any, user)
                run.rng(feat).shuffle(new)
                perm.update(zip(pool, new))
    log = {}
    if on is not None:
        # (the nodes are looked up in the edited file: other features move blocks to the file's
        # end, e.g. goals' radio message moves 0110's block 388, so the vanilla offsets point at
        # a dead copy: RANDO9 still unlocked Beat after his race)
        for m in sorted({m for where in by_node.values() for m, _ in where}):
            data = run.mission(m)
            hits = [(n["offset"], n["args"][0]) for n in nodes(data)
                    if n["type"] == UNLOCK_NODE and n["args"][0] in by_node]
            assert len(hits) == sum(1 for w in by_node.values() for mm, _ in w if mm == m), m
            for o, c in hits:
                struct.pack_into("<i", data, o + 20, perm[c])
        for c, where in by_node.items():
            log[name(c)] = {"now_unlocks": name(perm[c]), "missions": [m for m, _ in where]}
        models = on.get("models", "challenges")   # the challenge's rival is the character it unlocks
        if models:
            log["models"] = swap_models(run, {c: perm[c] for c in by_node if perm[c] != c}, name,
                                        "all" if models == "all" else "challenges")
    if ot is not None:
        from level_doc import STAGES
        new_table = [lst.index(perm[lst[p]]) if p >= 0 else p for p in table]
        run.unlock_table = new_table
        rows = {}
        for L, (p, q) in enumerate(zip(table, new_table)):
            if p >= 0:
                rows[STAGES[AREA_STAGES[L]][1]] = {"was": name(lst[p]), "now": name(lst[q])}
        log["test_runs"] = rows
    run.spoiler["unlocks"] = log


# ---- build ----------------------------------------------------------------------------------
def build(spec_path):
    import chars
    import recolour
    import trails
    from check import check_paths, report
    from exits import make_iso
    spec = json.load(open(spec_path))
    run = Run(spec)
    print(f"{run.name}: seed {run.seed}")
    randomize_tags(run)
    randomize_tape_souls(run)
    randomize_fights(run)
    randomize_goals(run)
    randomize_outfits(run)
    randomize_starter(run)
    randomize_tutorial(run)
    randomize_unlocks(run)
    randomize_cans(run)
    randomize_archetypes(run)

    extra, iso_paths = {}, []
    for m, data in sorted(run.missions.items()):   # missions (checked here: make_iso gets them as files)
        local = os.path.join(run.out_dir, f"mssn{m}.bin")
        open(local, "wb").write(data)
        extra[f"Media/Mission/mssn{m}.bin"] = local
        iso_paths.append(f"d:\\media\\mission\\mssn{m}.bin")
    for m, local in sorted(run.mission_dats.items()):
        extra[f"Media/Mission/mssn{m}.dat"] = local
        iso_paths.append(f"d:\\media\\mission\\mssn{m}.dat")
    if run.missions:
        report(*check_paths([os.path.join(run.out_dir, f"mssn{m}.bin") for m in run.missions]), spec.get("force"))
    for c, data in sorted(run.player_bins.items()):
        local = os.path.join(run.out_dir, f"{c}.bin")
        open(local, "wb").write(data)
        extra[f"Media/Player/{c}.bin"] = local
        iso_paths.append(f"d:\\media\\player\\{c}.bin")

    def trail(c, dat):   # each character's .dat (with the outfit tables): its trail colour
        if c not in run.trails:
            return dat
        d = bytearray(dat)
        b = trails.trail_offset(d)
        d[b + trails.HEADER:b + trails.SIZE] = trails.recolour(bytes(d[b + trails.HEADER:b + trails.SIZE]), run.trails[c])
        return bytes(d)
    menu_spec = {"name": run.name, "quicksave": False, "colours": run.colours or {},
                 "new_game": run.colours is None, "label": spec.get("label", f"{run.name} seed {run.seed}")}
    xbe, dats = recolour.menu_build(spec=menu_spec, iso=False, dat_transform=trail)
    patch_xbe(run, xbe)
    for iso_path, local in dats.items():
        extra[iso_path] = local
        iso_paths.append("d:\\" + iso_path.replace("/", "\\").lower())
    extra.update(bypass_tables(iso_paths, run.out_dir))   # one bypass for missions + player files

    json.dump(run.spoiler, open(os.path.join(run.out_dir, "spoiler.json"), "w"), indent=1)
    write_spoiler_text(run)
    make_iso(run.name, {"quicksave": False, "xbe": xbe, "patch": [], "extra_files": extra}, {}, run.out_dir)


def write_spoiler_text(run):
    import chars
    from level_doc import STAGES as LEVELS
    s = run.spoiler
    name = lambda f: chars.DISPLAY.get(f.lower(), f)
    level = lambda st: LEVELS.get(int(st), (None, str(st)))[1]
    lines = [f"JSRF randomizer: {run.name}, seed {run.seed}", ""]
    if "starter" in s:
        lines += [f"Starting character: {s['starter']}", ""]
    if "archetypes" in s:
        lines.append("Archetypes (characters with identical stats):")
        for k, (an, members) in enumerate(s["archetypes"]["archetypes"].items()):
            lines.append(f"  {k + 1:2}. " + " / ".join(name(c) for c in members))
        lines.append("Stats given:")
        for c, g in s["archetypes"]["given"].items():
            lines.append(f"  {name(c):14} plays like {' / '.join(name(x) for x in g['to'].split('/'))}")
        lines.append("")
    if "unlocks" in s:
        u = s["unlocks"]
        lines.append("Character unlocks (story / in-level challenges):")
        for c, e in u.items():
            if c not in ("test_runs", "models"):
                lines.append(f"  {c}'s challenge -> unlocks {e['now_unlocks']}"
                             + (f" (races as {e['now_unlocks']})" if any(v.startswith(f"{c} -> ") for vs in u.get("models", {}).values()
                                                                         for v in vs) else "")
                             + f"  (missions {', '.join(e['missions'])})")
        if "test_runs" in u:
            lines.append("Test Run unlocks (Jet rank in every Test Run of the level):")
            for lv, e in u["test_runs"].items():
                lines.append(f"  {lv:40} {e['was']:14} -> {e['now']}")
        lines.append("")
    if "cans" in s:
        lines.append("Spray cans (spray-can total vanilla -> now; health pickups):")
        for k, e in s["cans"].items():
            lines.append(f"  {e['level']:40} ({e['mode']}): {e['spray_cans'][0]} -> {e['spray_cans'][1]} cans, "
                         f"health {e['health'][0]} -> {e['health'][1]}")
        lines.append("")
    if "tutorial" in s:
        t = s["tutorial"]
        lines += ["Garage tutorial: jump {jump_1}, then {jump_2} times; grind {grind_1} s, then {grind_2} s; "
                  "collect {cans} cans; spray {tags} tag(s); boost {boosts} time(s)".format(**t), ""]
    if "goals" in s:
        lines.append("Main goals (story missions ending on 'spray every tag'):")
        for m, e in s["goals"].items():
            lines.append(f"  mssn{m}  Chapter {e['chapter']}, {e['level']}: {e['goal']}: {e['description']}")
            if "notebook" in e:
                lines.append(f"           GG-notebook: \"{e['notebook']}\"   radio: \"{e['radio']}\"")
        lines.append("")
    if "fights" in s:
        lines.append("Fights:")
        for m, ch in s["fights"].items():
            lines.append(f"  mssn{m}: " + "; ".join(ch))
        lines.append("")
    if "tags" in s:
        lines.append("Graffiti tags (per group: vanilla -> now; groups 0/1 from the first visit, 2 from Chapter 7):")
        for st, e in s["tags"].items():
            pg = ", ".join(f"g{g} {a}->{b}" for g, (a, b) in e["per_group"].items())
            lines.append(f"  {level(st)} ({e['mode']}): {pg}; {len(e['resized'])} resized, "
                         f"{len(e['regrouped'])} from another group, {len(e['added'])} new spots")
        lines.append("")
    if "tape" in s:
        lines.append("Mystery tape (swapped with a soul spot):")
        for st, e in s["tape"].items():
            lines.append(f"  {level(st)}: {tuple(e['tape'])} (soul record {e['swapped_with_soul']}'s spot)")
        lines.append("")
    if "souls" in s:
        lines.append("Graffiti souls:")
        for st, e in s["souls"].items():
            how = f"record k takes record {e['record_gets_spot_of']}[k]'s spot" if e["mode"] == "shuffle" else \
                f"{e['moved']} of {e['of']} at new spots"
            lines.append(f"  {level(st)} ({e['mode']}): {how}")
            for k, p in enumerate(e["souls"]):
                lines.append(f"      record {k}: {tuple(p)}")
        lines.append("")
    if "trails" in s:
        lines.append("Trails: " + ", ".join(f"{name(c)} #{v}" for c, v in s["trails"].items()))
        lines.append("")
    open(os.path.join(run.out_dir, "spoiler.txt"), "w").write("\n".join(lines) + "\n")


def main(argv):
    if len(argv) == 3 and argv[1] == "build":
        return build(argv[2])
    if len(argv) == 2 and argv[1] == "archetypes":
        for name, members, stats in archetypes():
            print(name, {k: v for k, v in stats.items() if k in ("health", "cans", "accel", "turn_rate", "grind_magnet")})
        return
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
