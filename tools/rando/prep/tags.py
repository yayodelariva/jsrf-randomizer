"""Build time: the graffiti spots and their size variants."""
import json
import os
import struct
import sys

from mission_header import MISSION_DIR
from build_options import OPTIONS
from rando.settings import ROOT, TOOLS

TAG_IDS = 64   # (rando.c rd_tag_levels: a level's tags outside its Graffiti Stop group)
# (stage, chapter) -> own ids that never show then (rando.c rd_tag_bar; user 2026-11-12: 99th Street's tag 34 (own id 40,
# M, at -1366.0 130.4 -803.9) is behind Chapter 2's barricade; 2026-11-13: tag 35 (own id 41, S, at 1321.0 225.8 -826.6;
# the user's mark 1320.8 226.9 -837.0) out of Chapter 2's pool too)
TAG_BARS = {(30, 2): (40, 41)}
# (stage, own id) -> size classes (TAG_CLASSES' index; 4 = the largest, XL in game) a tag never takes (user 2026-11-12:
# 99th Street's tag 51 (own id 60, vanilla S, at 608.4 82.3 -97.4) can't be finished as XL)
TAG_NO_SIZES = {(30, 60): (4,)}


def tags_prep(t, read):
    """The levels with tags outside the Graffiti Stops' group (the last): 4 groups (0 / 1 from
    the first visit, 2 from Chapter 7, 3 the Stops) or 2 (0, 1 the Stops); graffiti_tags.md.
    Per level its tags' own ids outside the last group (the union of the level's missions:
    Hikage's differ by one), the group count and the save's tag level (the stage's place in
    the stage list + 1: Garage 1, Shibuya Terminal 2, Dogenzaka 4, read from the QS saves)."""
    from level_doc import STAGES
    from mission_bin import tag_groups, tag_list
    from randomizer import story_missions
    lv = 0
    for stage in sorted(STAGES):
        if stage == 0:
            continue   # (the Garage: the opening tutorial's tags)
        ms = [m for m in story_missions(stage) if int(m) < 1000 and os.path.exists(os.path.join(MISSION_DIR, f"mssn{m}.bin"))]
        ids, ngs, mine = set(), set(), []
        for m in ms:
            d = read(m)
            g = tag_groups(d)
            if len(g) not in (2, 4):
                continue
            base = g[0][0]
            assert all(g[k][0] == base + 12 * sum(n for _, n in g[:k]) for k in range(len(g))), m   # (one contiguous list)
            ids |= {gid for gi, _, gid, _ in tag_list(d) if gi < len(g) - 1}
            ngs.add(len(g))
            mine.append(m)
        if not mine or not ids:
            continue
        assert len(ids) <= TAG_IDS and max(ids) < 80 and len(ngs) == 1, stage
        t["tag_levels"][lv] = dict(stage=stage, ids=sorted(ids), ng=ngs.pop(), save=sorted(STAGES).index(stage) + 1)
        for m in mine:
            t["tag_set"][int(m)] = lv
        lv += 1


TAG_CLASSES = ("tiny", "SS", "S", "M", "L")
VAR_MARK = 0x100   # (a size variant's tag list entry: word 0 = VAR_MARK | class; vanilla 0)


def tag_variants(stage):
    """[(tag number, own id, class, template tag number, wall point, normal)] of a level's
    size variants: every other size class (randomizer.level_tags' templates) that fits at the
    tag's wall point (randomizer.placeable) and overlaps no other tag in any size, so any mix
    of sizes the seed picks is safe. Cached in out/rando_tag_variants.json."""
    path = os.path.join(ROOT, "out", "rando_tag_variants.json")
    try:
        cache = json.load(open(path))
    except (OSError, ValueError):
        cache = {}
    if str(stage) not in cache:
        import randomizer as RZ
        from level_doc import story_sets
        from mission_bin import tag_objects
        col, tags, templates = RZ.level_tags(stage)
        m0 = story_sets(stage)[0][0]
        gid = {o["idx"]: o["gid"] for o in tag_objects(open(os.path.join(MISSION_DIR, f"mssn{m0}.bin"), "rb").read())}
        normal = [x for x in tags if not x["stop"] and x["wall"] is not None]
        cand = []
        for x in normal:
            for c, tp in sorted(templates.items()):
                if c != x["cls"] and RZ.placeable(col, x["wall"], x["n"], tp["w"], tp["h"]):
                    cand.append((x, dict(x, w=tp["w"], h=tp["h"], cls=c), tp["id"]))
        everything = [(x["id"], x) for x in normal] + [(x["id"], v) for x, v, _ in cand]
        out = []
        for x, v, clone in cand:
            if not any(j != x["id"] and RZ.overlaps(v, o) for j, o in everything):
                out.append((x["id"], gid[x["id"]], v["cls"], clone, [round(c, 3) for c in x["wall"]],
                            [round(x["n"][0], 4), 0, round(x["n"][2], 4)]))
        cache[str(stage)] = out
        json.dump(cache, open(path, "w"))
    return [tuple(v) for v in cache[str(stage)]]


def tag_variants_prep(t):
    """The tag levels' missions shipped with every size variant (layout.py: a clone of the
    class's template at the tag's wall point, own id = the tag's, in the last tag group
    before the Stops, its .dat record added) and each variant's list entry marked (word 0 =
    VAR_MARK | class). rando.c mission_tags always takes the marked entries out again and
    puts the one the seed picks in the vanilla entry's place."""
    import subprocess
    from mission_bin import tag_list
    for lv, L in t["tag_levels"].items():
        stage = L["stage"]
        vs = [v for v in (tag_variants(stage) if OPTIONS.value("tag_sizes") else []) if v[2] not in TAG_NO_SIZES.get((stage, v[1]), ())]
        L["var"] = {}
        for num, gid, cls, clone, wall, n in vs:
            L["var"].setdefault(gid, []).append(cls)
        if not vs:
            continue
        name = f"RANDO_IGTAGS_s{stage:02d}"
        spec = {"name": name, "stage": stage, "quicksave": False, "label": False, "rename_challenges": False,
                "tags": [{"new": f"v{num}c{cls}", "clone": clone, "group": 2 if L["ng"] == 4 else 0, "gid": gid,
                          "wall": wall, "normal": n} for num, gid, cls, clone, wall, n in vs]}
        lay = os.path.join(ROOT, "out", "layouts", name)
        sp = os.path.join(ROOT, "out", f"{name}.json")
        old = None
        try:
            old = json.load(open(sp))
        except (OSError, ValueError):
            pass
        if old != spec or not os.path.exists(os.path.join(lay, "numbering.json")):
            json.dump(spec, open(sp, "w"), indent=1)
            r = subprocess.run([sys.executable, os.path.join(TOOLS, "layout.py"), sp, "--no-iso"],
                               capture_output=True, text=True)
            if r.returncode:
                raise SystemExit(f"stage {stage}: layout failed\n{r.stdout[-1500:]}{r.stderr[-1500:]}")
        numbering = json.load(open(os.path.join(lay, "numbering.json")))
        cls_of = {f"v{num}c{cls}": cls for num, gid, cls, clone, wall, n in vs}
        for info in numbering.values():
            idx_cls = {idx: cls_of[nm] for nm, idx in info["new_tags"].items()}
            for m in info["missions"]:
                if int(m) not in t["tag_set"]:
                    continue
                data = bytearray(open(os.path.join(lay, f"mssn{m}.bin"), "rb").read())
                for g, e, gid, obj in tag_list(data):
                    c = idx_cls.get(struct.unpack_from("<I", data, obj + 168)[0])
                    if c is not None:
                        struct.pack_into("<I", data, e, VAR_MARK | c)
                t["rooms"][m] = bytes(data)
                t["dats"][m] = os.path.join(lay, f"mssn{m}.dat")
