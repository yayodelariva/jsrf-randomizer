#!/usr/bin/env python3
"""Generate per-level graffiti tag documentation (docs/levels/) and vanilla Blender exports.

Usage:
  level_doc.py [stage ...]          default: every stage with tags
Hand-written notes in docs/levels/notes/stageNN.md are inserted into that level's page.

For each stage: the missions that use it, grouped by identical tag sets (.dat), the
tag groups of each set, Graffiti Stops, and one row per tag (size, class, markers,
flat mesh, position, facing, group, own id, Test Run counterpart). Writes
docs/levels/stageNN_<name>.md, docs/levels/README.md and out/levels/stageNN_vanilla.obj.
"""
import glob
import hashlib
import math
import os
import struct
import subprocess
import sys
from collections import Counter, defaultdict

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
from mission_header import MISSION_DIR  # noqa: E402
from mission_bin import tag_objects
from mission_dat import HEADER_SIZE, read_spots, stage_id
from tagmove import tag_frame

ROOT = os.path.dirname(TOOLS)
STAGE_DIR = os.path.join(ROOT, "extracted", "Media", "Stage")
DOC_DIR = os.path.join(ROOT, "docs", "levels")
OBJ_DIR = os.path.join(ROOT, "out", "levels")

# Stage number -> (internal name, display name). Order verified against the pointer table
# at default.xbe file offset 1968116 (15 internal names, stage 0, 10-13, 20-24, 30-34).
STAGES = {
    0: ("Garage Park", "Garage"),
    10: ("Sibuya Terminal", "Shibuya Terminal"),
    11: ("Sibuya Central Town", "Chuo Street"),
    12: ("Sibuya Dougen Slope", "Dogenzaka Hill"),
    13: ("Sibuya Hikage Street", "Hikage Street"),
    20: ("Kogane Rokkaku Hills", "Rokkaku-dai Heights"),
    21: ("Kogane Underground 1", "Tokyo Underground Sewage Facility"),
    22: ("Kogane kibou Hills", "Kibogaoka Hill"),
    23: ("Kogane Underground 2", "The Bottom Point of Sewage Facility"),
    24: ("Kogane Fortified Residence Area", "The Fortified Residential Zone"),
    30: ("Benten 99 Street", "99th Street"),
    31: ("Benten Dinosaur Town", "Sky Dinosaurian Square"),
    32: ("Benten Stadium", "The Future Site of Rokkaku Expo Stadium"),
    33: ("Benten Root 0", "Highway Zero"),
    34: ("Benten Farao Park", "The Skyscraper District and Pharaoh Park"),
}
# Missions whose header stage code does not decode to their stage (same tag set as it).
STAGE_OVERRIDE = {"0811": 10, "0812": 10, "0813": 10}
CLASSES = {0: "SS", 1: "S", 2: "M", 3: "L", 4: "XL", 5: "Stop"}


def mission_kind(m):
    n = int(m)
    if 100 <= n < 1000:
        return f"Ch {n // 100}"
    if 3000 <= n < 3100:
        return "Test Run"
    if 3400 <= n < 3500:
        return "Garage tutorial"
    if 2000 <= n < 3000:
        return "multiplayer/other"
    return "other"


def missions_by_stage():
    out = defaultdict(list)
    for b in sorted(glob.glob(os.path.join(MISSION_DIR, "mssn*.bin"))):
        m = os.path.basename(b)[4:8]
        if not os.path.exists(b[:-4] + ".dat"):
            continue
        out[STAGE_OVERRIDE.get(m, stage_id(b))].append(m)
    return out


def tag_sets(missions):
    """{dat md5: [missions]} for missions with at least one tag."""
    sets = defaultdict(list)
    for m in missions:
        p = os.path.join(MISSION_DIR, f"mssn{m}.dat")
        if read_spots(p):
            sets[hashlib.md5(open(p, "rb").read()).hexdigest()].append(m)
    return sets


def story_sets(stage):
    """Story tag sets of a stage: [[missions with identical .dat], ...], largest first.

    Sets used only by Test Run / multiplayer missions are left alone (own numbering).
    """
    by_stage = missions_by_stage()
    sets = {}
    for h, ms in tag_sets(by_stage.get(stage, [])).items():
        if any(mission_kind(m).startswith("Ch") for m in ms):
            sets[h] = ms
    return sorted(sets.values(), key=lambda ms: (-len(ms), ms[0]))


def describe(m):
    """Per-tag info for mission m's tag set."""
    dp = os.path.join(MISSION_DIR, f"mssn{m}.dat")
    dat = open(dp, "rb").read()
    spots = read_spots(dp)
    objs = list(tag_objects(open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read(), len(spots)))
    rows = []
    for s, o in zip(spots, objs):
        n, right, up, w, h, flat = tag_frame(dat, s)
        stop = bool(o["trigger_box"])
        if stop:  # floor tag: the mesh lies in its local x/z plane
            vs = [struct.unpack_from("<3f", dat, s["offset"] + HEADER_SIZE + k * s["vsize"] + 4) for k in range(s["verts"])]
            w = (max(v[0] for v in vs) - min(v[0] for v in vs)) * math.sqrt(sum(c * c for c in s["right"]))
            h = (max(v[2] for v in vs) - min(v[2] for v in vs)) * math.sqrt(sum(c * c for c in s["normal"]))
        if abs(n[1]) > 0.5 or stop:
            facing = "floor" if stop else ("up (slope)" if n[1] > 0 else "down")
        else:
            facing = f"{math.degrees(math.atan2(n[0], n[2])) % 360:.0f}°" + (" tilted" if abs(n[1]) > 0.1 else "")
        rows.append(dict(id=s["id"], w=w, h=h, cls=CLASSES.get(s["count"], str(s["count"])), subs=o["sub_count"],
                         flat=flat, pos=s["pos"], facing=facing, group=o["group"], gid=o["gid"], stop=stop))
    return rows


def match(rows, other):
    """Map tag id in rows -> id in other by position (within 3 units), else None."""
    out = {}
    for r in rows:
        best = min(other, key=lambda o: math.dist(o["pos"], r["pos"]), default=None)
        out[r["id"]] = best["id"] if best and math.dist(best["pos"], r["pos"]) < 3 else None
    return out


def stage_file(stage):
    for name in (f"Stg{stage:02d}_.bin", f"stg{stage:02d}_.bin"):
        p = os.path.join(STAGE_DIR, name)
        if os.path.exists(p):
            return p
    return None


def slug(text):
    return "".join(c if c.isalnum() else "_" for c in text.lower()).strip("_").replace("__", "_")


def ranges(ids):
    ids, out, start = sorted(ids), [], None
    for i, k in enumerate(ids):
        if start is None:
            start = k
        if i + 1 == len(ids) or ids[i + 1] != k + 1:
            out.append(f"{start}–{k}" if k != start else f"{k}")
            start = None
    return ", ".join(out)


def mission_table(sets, story, main_h, main):
    """The "Missions" table: every tag set, its groups' sizes and its missions."""
    L = ["| Tag set | Tags | Groups (sizes) | Missions |", "|---|---|---|---|"]
    for h, ms in sorted(sets.items(), key=lambda kv: (kv[0] != main_h, kv[1][0])):
        rows = main if h == main_h else describe(ms[0])
        groups = Counter(r["group"] for r in rows)
        label = "main story set" if h == main_h else ("story variant" if h in story else "Test Run / other")
        by_kind = defaultdict(list)
        for m in ms:
            by_kind[mission_kind(m)].append(m)
        L.append(f"| {label} | {len(rows)} | {', '.join(str(groups[g]) for g in sorted(groups))} | "
                 + "; ".join(f"{k}: {' '.join(v)}" for k, v in sorted(by_kind.items())) + " |")
    return L


def group_table(groups):
    """The "Tag groups" table of the main set."""
    L = ["| Group | Tags | Count | Classes | Own ids |", "|---|---|---|---|---|"]
    order = list(CLASSES.values())
    for g in sorted(groups):
        rs = groups[g]
        cls = Counter(r["cls"] for r in rs)
        L.append(f"| {g} | {ranges(r['id'] for r in rs)} | {len(rs)} | "
                 + ", ".join(f"{c} ×{n}" for c, n in sorted(cls.items(), key=lambda kv: order.index(kv[0]) if kv[0] in order else 9))
                 + f" | {', '.join(str(r['gid']) for r in rs)} |")
    return L


def tag_table(main, test_map):
    """The main set's tags."""
    L = ["| Tag | Size | Class | Markers | Flat | Position (x, y, z) | Facing | Group | Own id | Test Run |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for r in main:
        x, y, z = r["pos"]
        note = " (Graffiti Stop)" if r["stop"] else ""
        L.append(f"| {r['id']}{note} | {r['w']:.0f}×{r['h']:.0f} | {r['cls']} | {r['subs']} | {'yes' if r['flat'] else 'no'} | "
                 f"({x:.0f}, {y:.0f}, {z:.0f}) | {r['facing']} | {r['group']} | {r['gid']} | {', '.join(test_map.get(r['id'], [])) or '—'} |")
    return L


def test_section(ms, rows, mp):
    """A Test Run's tag set: how much of it is the main set's, its own tags."""
    used = {v for v in mp.values() if v is not None}
    own = [r for r in rows if r["id"] not in used]
    L = ["", f"## Tag set of {', '.join(ms)} ({mission_kind(ms[0])})", "",
         f"{len(rows)} tags; {len(used)} are main-set tags at the same spot (Test Run column above)."]
    if own:
        L += ["Tags of its own (not in the main set):", "",
              "| Tag | Size | Class | Position (x, y, z) | Facing | Group |", "|---|---|---|---|---|---|"]
        for r in own:
            x, y, z = r["pos"]
            L.append(f"| {r['id']} | {r['w']:.0f}×{r['h']:.0f} | {r['cls']} | ({x:.0f}, {y:.0f}, {z:.0f}) | {r['facing']} | {r['group']} |")
    return L


def variant_section(ms, main):
    """A story tag set that isn't the main one: what it lacks and adds."""
    rows = describe(ms[0])
    mp = match(rows, main)
    extra = [r for r in rows if mp[r["id"]] is None]
    missing = sorted(set(r["id"] for r in main) - {v for v in mp.values() if v is not None})
    return ["", f"## Story variant {', '.join(ms)}", "",
            f"{len(rows)} tags. Main-set tags missing here: {', '.join(map(str, missing)) or 'none'}."
            f" Extra tags: {', '.join(f'{r['id']} ({r['cls']} at {tuple(round(c) for c in r['pos'])}, group {r['group']})' for r in extra) or 'none'}."]


def export_level(stage, mission, col):
    """The level's .obj with that mission's tags; returns its name."""
    name = f"stage{stage:02d}_vanilla.obj"
    if col:
        os.makedirs(OBJ_DIR, exist_ok=True)
        subprocess.run([sys.executable, os.path.join(TOOLS, "export_obj.py"), col,
                        os.path.join(MISSION_DIR, f"mssn{mission}.dat"), os.path.join(OBJ_DIR, name)],
                       check=True, stdout=subprocess.DEVNULL)
    return name


def document(stage, missions):
    """Write a level's page (and its .obj); returns its row for the index."""
    internal, name = STAGES.get(stage, (f"stage {stage}", f"Stage {stage}"))
    sets = tag_sets(missions)
    story = {h: ms for h, ms in sets.items() if any(mission_kind(m).startswith("Ch") for m in ms)}
    main_h = max(story or sets, key=lambda h: len(sets[h]))
    main = describe(sets[main_h][0])
    col = stage_file(stage)
    obj_name = export_level(stage, sets[main_h][0], col)

    test_map, test_info = {}, []
    for h, ms in sets.items():
        if h in story:
            continue
        rows = describe(ms[0])
        mp = match(main, rows)
        for k, v in mp.items():
            if v is not None:
                test_map.setdefault(k, []).append(f"{v}")
        test_info.append((ms, rows, mp))
    groups = defaultdict(list)
    for r in main:
        groups[r["group"]].append(r)
    stops = [r for r in main if r["stop"]]

    L = [f"# {name} (stage {stage})", "",
         f"Internal name: *{internal}*. Collision: `Media/Stage/{os.path.basename(col) if col else '—'}`."
         f" Blender export with tag numbers: `out/levels/{obj_name}` (import Forward −Z, Up Y)." , "",
         "Generated by `tools/level_doc.py`; format and terms as in `docs/graffiti_tags.md` and"
         " `docs/dogenzaka_tag_list.md`.", ""]
    notes = os.path.join(DOC_DIR, "notes", f"stage{stage:02d}.md")
    if os.path.exists(notes):  # hand-written notes, kept across regenerations
        L += ["## Notes", "", open(notes).read().rstrip(), ""]
    L += ["## Missions", ""] + mission_table(sets, story, main_h, main)
    no_tags = [m for m in missions if m not in sum(sets.values(), [])]
    if no_tags:
        L += ["", f"Missions on this stage without tags: {' '.join(no_tags)}."]
    L += ["", "## Tag groups (main set)", "",
          "Groups decide from which chapter a tag spawns (Dogenzaka: groups 0–1 from Chapter 1,"
          " group 2 from Chapter 7; **not verified for this level**).", ""] + group_table(groups)
    L += ["", f"Graffiti Stops: {', '.join(f'tag {r['id']} at ({r['pos'][0]:.0f}, {r['pos'][1]:.0f}, {r['pos'][2]:.0f})' for r in stops) or 'none'}.",
          f"Flat meshes (movable without flattening): {', '.join(str(r['id']) for r in main if r['flat'] and not r['stop']) or 'none'}."]
    L += ["", "## Tags (main set)", ""] + tag_table(main, test_map)
    for info in test_info:
        L += test_section(*info)
    for h, ms in story.items():
        if h != main_h:
            L += variant_section(ms, main)

    os.makedirs(DOC_DIR, exist_ok=True)
    fn = f"stage{stage:02d}_{slug(name)}.md"
    open(os.path.join(DOC_DIR, fn), "w").write("\n".join(L) + "\n")
    n_story = sum(1 for ms in story.values() for m in ms if mission_kind(m).startswith("Ch"))
    return dict(stage=stage, name=name, file=fn, tags=len(main), groups=[len(groups[g]) for g in sorted(groups)],
                stops=len(stops), story=n_story, obj=obj_name if col else None)


def main(argv):
    by_stage = missions_by_stage()
    stages = [int(a) for a in argv[1:]] or sorted(STAGES)
    summary = []
    for st in stages:
        if not tag_sets(by_stage.get(st, [])):
            print(f"stage {st}: no tags")
            continue
        info = document(st, by_stage[st])
        summary.append(info)
        print(f"stage {st:2d} {info['name']}: {info['tags']} tags, groups {info['groups']}, stops {info['stops']} -> {info['file']}")
    index = os.path.join(DOC_DIR, "README.md")
    old = {}
    if os.path.exists(index):
        for line in open(index):
            if line.startswith("| ") and line.split("|")[1].strip().isdigit():
                old[int(line.split("|")[1])] = line.rstrip("\n")
    for info in summary:
        old[info["stage"]] = (f"| {info['stage']} | [{info['name']}]({info['file']}) | {info['tags']} | "
                              f"{', '.join(map(str, info['groups']))} | {info['stops']} | {info['story']} | "
                              f"{info['obj'] or '—'} |")
    lines = ["# Graffiti tags per level", "",
             "Generated by `tools/level_doc.py` (`python3 tools/level_doc.py [stage ...]`). Main story tag",
             "set per level; see each page for Test Run and variant sets. Stage numbers ↔ names come from",
             "the executable's stage name table (default.xbe offset 1968116).", "",
             "| Stage | Level | Tags | Group sizes | Graffiti Stops | Story missions | Blender export (out/levels/) |",
             "|---|---|---|---|---|---|---|"] + [old[k] for k in sorted(old)]
    open(index, "w").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main(sys.argv)
