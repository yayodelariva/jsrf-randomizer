#!/usr/bin/env python3
"""Build a test ISO from a JSON tag layout for any level.

Usage:
  layout.py <layout.json> [--no-iso] [--no-copy]

Full reference with examples: docs/layout_editor.md.

Layout file (see layouts/example.json):
  {
    "name": "my_layout",
    "stage": 12,                                     level (default 12 = Dogenzaka Hill)
    "tags": [
      {"id": 17, "wall": [x, y, z]},                 game coordinates
      {"id": 4,  "blender": [X, Y, Z]},              Blender cursor coordinates
      {"id": 0,  "wall": [x, y, z], "normal": [nx, 0, nz]},
      {"id": 9,  "player": [x, y, z, angle]},        QS mod readout, standing at the wall
      {"id": 42, "floor": [x, y, z], "rotate": 90}   Graffiti Stop
      {"new": "extra1", "clone": 17, "group": 0, "player": [x, y, z, a]}
    ],
    "remove": [1, 21]
  }

* "group" on an existing tag moves it to another tag group, which decides from which
  chapter it spawns: 0 and 1 from Chapter 1, 2 from Chapter 7 (3 = Graffiti Stop).
  Can be given without moving the tag: {"id": 30, "group": 1}.
* "tape": {"player": [x, y, z, a]} (QS reading where you stand; the tape floats 10
  above, "height" to change) or {"pos": [x, y, z]} moves the level's mystery tape.
* "challenges": {"grind": 15, "air": 5, "tricks": 40, "score": 120000} sets street
  challenge targets 1-4 (any subset; "special_score" = the 5th challenge where it is a
  2nd score target, stages 21 and 23). The Start-menu names are updated to match
  (patched copy of the quicksave XBE; "rename_challenges": false to skip).
* "challenge_names": {"route": "...", "goal": "...", "grind": "...", ...} sets any of
  a level's 6 Start-menu texts explicitly (overrides the generated ones).
* "souls": [{"index": 7, "player": [x, y, z, a]}, ...] moves graffiti souls (index 0-7
  as listed by mission_extras.py; soul 9 above your feet, "height" to change; or "pos").
* "zones": [{"index": 18, "copy": 7}, {"index": 5, "move": [dx, dy, dz]},
  {"index": 6, "corners": [[x,y,z] x 4]}, {"index": 9, "player": [x,y,z,a], "size": 50}]
  edits event zone quads ("player": square of "size" centred where you stand, 2 above) (route challenges,
  e.g. Shibuya Terminal's 13 platforms = zones 6-18; list with mission_extras.py).
* "platform_challenge": {"platforms": [{"player": [...], "size": 50} | {"corners": [...]}
  | {"zone": 7}, ...], "ground": {...}} rebuilds a platform-style route challenge
  (Shibuya Terminal) to need exactly these platforms (any number: extra platforms get
  new zones and nodes appended to the mission file).
* "slot_platform_challenges": [{"slot": 4, "zones": [6, ..., 18], "ground": 19}] turns
  street challenge 1-5 into a platform challenge on existing zone indices, or on new
  ones ("platforms": [zone specs]). Untested extras: "catch": "fence" (walking onto a
  platform counts too), {"gate": [[x,y,z], [x,y,z]], "facing": angle, "both": true}
  zone specs (vertical checkpoints), "ordered": true (in order = a race).
* "souls": [{"new": true, "id": 13, "player": [...], "unlock": "visit" | {"slot": k}}]
  adds a graffiti soul (untested; spare ids in SPARE_SOUL_IDS).
* "zone_challenges": [{"slot": 1, "zone_index": 15, "zone": {zone spec}}] turns street
  challenge 1-4 into "stand in this zone" (keeps its done/reward wiring).
* "stage": stage number of the level (docs/levels/README.md). Tag numbers are those
  of the level's main story tag set (docs/levels/stageNN_*.md). Every story mission
  set of the level is edited; sets with a different tag list (e.g. Hikage Street's
  52-tag variant) get the same edits, tags matched by position. Test Run sets are
  left alone. A Graffiti Stop is any tag with a Start-menu trigger (there can be
  several); "tutorial" is only known for Dogenzaka Hill.
* Tag numbers are the vanilla ones (Dogenzaka: 0-42). "new" adds a tag: a copy of tag "clone"
  (its size class, mesh and spray data), appended as tag 43, 44, ...; "group" is the
  tag group (0-3; default: the clone's) and "gid" its own id (default: next free).
  "remove" deletes tags; the remaining tags are renumbered (written to
  out/layouts/<name>/numbering.json). The Graffiti Stop cannot be removed or cloned.

* "wall"/"blender": the tag's new bottom-centre point on a wall. The wall
  direction is found from the stage collision unless "normal" is given.
  Blender coordinates are for vanilla_tags.obj imported with the default
  Forward -Z / Up Y; game = (X, Z, -Y).
* "player": the QS mod's 4 values while standing in front of the wall: the tag
  goes on the nearest wall, its bottom "height" (default 5) above your feet.
  For tag 42 it is the floor point. The 4th value is the facing angle (0 = +Z,
  90 = +X): the tag goes on the wall you face, else on the nearest wall.
* "quicksave": false builds with the game's own XBE and no QS folder (no QS menu,
  readings or main-menu label). Use it for Roboy's menu in the Garage (graffiti list,
  Test Runs), which crashes with the QS mod.
* "route": {"steps": [{"do": "grind", "seconds": 0.1, "boxes": [{"player": [x, y, z, a],
  "size": [w, h, d]}], "fail": [...]}, {"do": "land", "boxes": [...]}]} replaces the
  level's route challenge (the 5th challenge of most levels; tools/routes.py). Works (DG10).
* "missions": ["3012"] edits these missions instead of the level's story tag set
  (e.g. a Jet Graffiti Test Run, which has its own tags and numbering; tools/testruns.py).
* "guides": [{"box": {"centre": [x, y, z], "size": [w, h, d]}, "target": [x, y, z],
  "kind": 22}]: while the player is inside the box, a 3D arrow points at the target
  (header +196 guide areas, vanilla: level exits with a destination label; kind =
  label; tools/routes.py). Works (DG11).
* "objects": [{"class": 5, "subtype": 2074, "pos": [x, y, z], "group": 0}] places
  objects (48-byte records, items.add_objects) in an object group (0 = spawned at
  level load in most levels). subtype // 1024 is the district bank (0 Shibuya-cho,
  1 Kogane, 2 Benten): only use objects of the level's own district (DG13: a Benten
  object in Dogenzaka crashed at load). UNTESTED otherwise.
* "ball": {"player": [x, y, z, a]} puts the Chapter 5 stadium ball there (10 above
  the reading; header +276 + an action type-122 node). Works in any level (BALL1).
* "ball_challenge": {"slot": k, "checkpoints": [{"player": [...]}, ...]} makes street
  challenge k "carry the ball round the lap" (Chapter 5 rule: lap lists at header +204,
  the slot node -> condition 41 [1, 0]). >= 4 checkpoints, the last is the finish.
  Needs "ball". ✔ BALL3 (BALL2 failed only because it replaced vanilla race laps).
* "lap_challenge": {"slot": k, "checkpoints": [...], "laps": 1} makes street challenge
  k a gates-only lap (lap lists at header +204, the slot node -> condition 19 [0, laps],
  as the Jet Dash). >= 4 checkpoints; the LAST is the finish, and it must be away from
  where you start (passing it first counts a lap backwards, BALL3). Confirmed in-game (LAP1).
* "teleports": [{"from": {"player": [x, y, z, a], "width": "auto"}, "to": [x, y, z]}]
  adds portals (header +108): passing the "from" gate (built like a Jet Dash
  checkpoint, facing a) moves the player to "to" (the floor there), keeping speed;
  "lift" (default 20) raises the arrival so you drop onto the floor. Blue cans mark
  the gate ("cans": false). Works (TP1); the build warns where the exit has no floor.
* "label": text shown on the main menu, under the quicksave mod's title (QS XBE) or by
  the `menu_label` code patch at the top left (plain XBE, with `skip_intro` and
  `skip_cutscenes`; "intro": true / "cutscenes": "vanilla" leave those out) (default: the
  layout's name; false = none).
* "retype": {"id": 1, "retype": 17, ...} turns a tag into a copy of another in place.
* "cache_table": "bypass" (default: Cache01.tbl with the Chapter 1 mission entries
  swapped for duplicates, all positions kept), "vanilla" (clear the cache before
  booting) or "bypass_old" (the original table with the entries removed).
* Tag 42 is the Graffiti Stop: give "floor" (or "blender") for the point on
  the floor and optionally "rotate" in degrees about the vertical axis. Its
  Start-menu trigger, character spawn entries and the Chapter 1 tutorial
  trigger boxes move with it, unless "tutorial" says otherwise: "follow" (default),
  "stay" (vanilla spot), "off" (moved far below the level, never triggers) or a
  spot {"player"/"floor"/"blender": [...], "rotate": deg} of its own.
* Tags whose mesh was shaped to a curved/uneven wall are flattened, and their
  spray data (spray boxes, sub-markers, 5-point spray path) is rebuilt from the
  layout the game uses for flat tags of the same size class.
* Moved wall tags get spray data rebuilt for their size class with the spray box
  fitted to the ground in front ("keep_spray": true keeps the tag's own data,
  which is tied to its vanilla spot).
* "slide": units to nudge the tag along its wall (+ = towards the tag's right).
* "tilt": "auto" (follow the ground slope along the wall) or degrees (+ raises
  the tag's right end). Everything tilts with the tag, about its bottom-centre.
* "spray_from": <tag id> copies that tag's vanilla spray data (placed relative to
  the moved tag), e.g. when taking over a vanilla spot reached from a rail.
* "path" / "path_blender": five points for a custom spray path (the line the
  player travels while spraying), e.g. along a rail.

Steps: check every spot against the stage collision, write all story missions of
the level to out/layouts/<name>/ (numbering per set in numbering.json), build
out/JSRF_<name>.xiso.iso (quicksave XBE, QS folder, cache tables listing those
missions with the entries swapped for duplicates so the files are read from disc),
copy it to the VirtualBox share, and write a Blender preview <name>_tags.obj.
"""
import json
import os
import subprocess
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
from challenge_names import rename  # noqa: E402
from events import challenge_slots  # noqa: E402
from items import cans  # noqa: E402
from layout_challenges import edit_cans, edit_challenges, place_cans  # noqa: E402
from layout_extras import TAPE_HEIGHT, Courses, add_tapes, edit_objects, edit_souls, floating, soul_id, spawn_tag_group  # noqa: E402
from layout_tags import build_set  # noqa: E402
from level_doc import STAGES, missions_by_stage, stage_file, story_sets  # noqa: E402
from menu_label import label_xbe  # noqa: E402
from mission_dat import read_spots  # noqa: E402
from mission_extras import set_tape  # noqa: E402
from mission_header import MISSION_DIR  # noqa: E402
from routes import add_guides, set_route  # noqa: E402
from tagmove import Collision  # noqa: E402
from test_iso import base_xbe, cache_mods, check_missions, copy_to_share, layout_dir, make  # noqa: E402

# The layout keys edited mission by mission (the tags are edited per tag set, layout_tags.py).
PER_MISSION = ("tape", "challenges", "souls", "zones", "platform_challenge", "zone_challenges", "slot_platform_challenges", "cans",
               "spawn_tag_groups", "extra_tapes", "route", "guides", "objects", "ball", "ball_challenge", "lap_challenge", "teleports")



def patch_xbe(layout, stage, xbe, out_dir):
    """The layout's Start-menu challenge names written into a copy of xbe (out_dir/default.xbe);
    returns the XBE to use (xbe itself when there is nothing to rename)."""
    if ("challenges" in layout or "challenge_names" in layout) and layout.get("rename_challenges", True):
        try:
            data, row = rename(open(xbe, "rb").read(), stage, layout.get("challenges", {}),
                               texts=layout.get("challenge_names"))
            xbe = os.path.join(out_dir, "default.xbe")
            open(xbe, "wb").write(data)
            print(f"Start-menu challenge names updated (XBE name row {row})")
        except ValueError as e:
            print(f"WARNING: challenge names not updated: {e}")
    return xbe


def label_xbe_file(xbe, label, out_dir):
    """The main-menu label (quicksave XBE only) written into out_dir/default.xbe."""
    try:
        data = label_xbe(open(xbe, "rb").read(), label)
        xbe = os.path.join(out_dir, "default.xbe")
        open(xbe, "wb").write(data)
        print(f"main-menu label: {label}")
    except ValueError as e:
        print(f"WARNING: main-menu label not added: {e}")
    return xbe


def soul_warnings(layout):
    visits = [soul_id(sl) for sl in layout.get("souls", []) if sl.get("new") and sl.get("unlock", "visit") == "visit"]
    if len(visits) < 2:  # SS1_shibuya_15_spare_souls: 15 reveals overlapped (dark, slow, then fine)
        return []
    return [f"souls {visits} all unlock on the first visit: their reveal cuts play at the "
            "same time (dark screen, slowdown; harmless). Use \"unlock\": {\"slot\": k} to spread them"]


def build_tags(layout, sets, stage, col, out_dir):
    """Every story tag set's files, and the numbering of their tags (numbering.json). Returns the warnings."""
    ref_spots = read_spots(os.path.join(MISSION_DIR, f"mssn{sets[0][0]}.dat"))
    plans, problems, numbering = None, [], {}
    for missions in sets:
        plans, probs, info = build_set(missions, layout, ref_spots, col, out_dir, stage, plans)
        problems += probs
        numbering[f"set_{missions[0]}"] = info
    json.dump(numbering, open(os.path.join(out_dir, "numbering.json"), "w"), indent=1)
    return problems


def edit_mission(data, m, layout, courses, tape, col):
    """Everything but the tags in mission m's .bin, in the order the game's tables grow. Returns the can specs used."""
    try:
        slots = challenge_slots(data)  # before any challenge node changes type
    except ValueError:
        slots = None
    if tape:
        set_tape(data, tape)
    add_tapes(data, layout.get("extra_tapes", []))
    for sg in layout.get("spawn_tag_groups", []):   # {"missions": [...], "groups": [...]}
        if m in sg["missions"]:
            for g in reversed(sg["groups"]):
                spawn_tag_group(data, g)
    specs = edit_cans(data, layout, edit_challenges(data, layout, col), col)
    edit_souls(data, layout, slots)
    edit_objects(data, layout)
    courses.edit(data, slots, f"mssn{m}.bin")
    if "guides" in layout:  # arrow areas (header +196)
        add_guides(data, layout["guides"])
    if "route" in layout:  # the level's route challenge (most levels' 5th challenge)
        set_route(data, layout["route"], layout["route"].get("index", 0))
    return specs


def edit_missions(layout, missions, stage, col, out_dir):
    """edit_mission() on each mission's file, then what changed. Returns the can specs used."""
    courses = Courses(layout, stage, col)
    tape = floating(layout["tape"], TAPE_HEIGHT) if "tape" in layout else None
    specs = []
    for m in missions:
        path = os.path.join(out_dir, f"mssn{m}.bin")
        data = bytearray(open(path, "rb").read())
        specs = edit_mission(data, m, layout, courses, tape, col)
        open(path, "wb").write(data)
    if tape:
        print(f"mystery tape -> {tuple(round(c, 1) for c in tape)}")
    for sl in layout.get("souls", []):
        gang = f" ({sl['gang']} {sl['size']})" if "gang" in sl else ""
        print(f"graffiti soul {soul_id(sl)}{gang} added" if sl.get("new") else f"graffiti soul {sl['index']} moved")
    for z in layout.get("zones", []):
        print(f"event zone {z['index']} changed")
    if "route" in layout:
        print("route challenge: " + " -> ".join(st["do"] for st in layout["route"]["steps"]) + " -> complete")
    if "platform_challenge" in layout:
        print(f"platform route challenge: {len(layout['platform_challenge']['platforms'])} platforms")
    if "challenges" in layout:
        print("street challenges: " + ", ".join(f"{k} {v}" for k, v in layout["challenges"].items()))
    return specs


def cans_elsewhere(specs, missions, stage, col, out_dir):
    """The cans also go into the level's other missions with the same vanilla cans (Test Run and the unknown 31xx/32xx missions;
    a QS bingo save on chapter 9 didn't show cans added to the story missions only, DG4). Returns those missions."""
    ref, done = cans(open(os.path.join(MISSION_DIR, f"mssn{missions[0]}.bin"), "rb").read()), []
    for m in missions_by_stage().get(stage, []):
        if m in missions:
            continue
        data = bytearray(open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read())
        try:
            same = cans(data) == ref
        except Exception:
            same = False
        if same:
            place_cans(data, specs, col)
            open(os.path.join(out_dir, f"mssn{m}.bin"), "wb").write(data)
            done.append(m)
    if done:
        print(f"cans also added to missions {', '.join(done)} (same vanilla cans)")
    return done


def build_xbe(layout, stage, qs, out_dir):
    """The XBE: the challenge names and the main-menu label; the plain one also gets the QS XBE's comforts (no boot logos,
    skippable cutscenes, LT + Back)."""
    xbe = patch_xbe(layout, stage, base_xbe(qs), out_dir)
    label = layout.get("label", layout["name"])
    if qs:  # (the label: under the quicksave mod's title on the main menu)
        return label_xbe_file(xbe, label, out_dir) if label else xbe
    from xbe_patch import patch_file
    plain = ([] if layout.get("intro") else ["skip_intro"]) + \
            ([] if layout.get("cutscenes") == "vanilla" else ["skip_cutscenes"]) + \
            ([("menu_label", label)] if label else []) + ["kill_combo"]
    xbe = patch_file(xbe, os.path.join(out_dir, "default_plain.xbe"), plain)
    print(f"plain XBE patches: {', '.join(p if isinstance(p, str) else p[0] for p in plain)}")
    return xbe


def share_build(iso, out_dir, name):
    """The ISO and its Blender preview on the share."""
    share, copies = copy_to_share([iso] + [os.path.join(out_dir, f"{name}_tags.{ext}") for ext in ("obj", "mtl")])
    if share is None:
        print("VirtualBox share not mounted; ISO not copied")
        return
    r = subprocess.run(["cmp", iso, copies[0]])
    print(f"copied ISO and preview to {share}" + ("" if r.returncode == 0 else " (cmp FAILED)"))


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    layout = json.load(open(argv[1]))
    layout.setdefault("tags", [])
    name, stage = layout["name"], layout.get("stage", 12)
    out_dir = layout_dir(name)
    # "missions", e.g. ["3012"]: a Test Run's own tag set (Jet Graffiti) instead of the story sets
    stage_bin, sets = stage_file(stage), [list(layout["missions"])] if "missions" in layout else story_sets(stage)
    if not stage_bin or not sets:
        sys.exit(f"stage {stage}: no collision file or no story missions with tags")
    level = STAGES.get(stage, ("", f"stage {stage}"))[1]
    print(f"{level} (stage {stage}): {len(sets)} story tag set(s): " +
          "; ".join(f"{len(ms)} missions ({ms[0]}…)" for ms in sets))
    col = Collision(stage_bin)

    problems = soul_warnings(layout) + build_tags(layout, sets, stage, col, out_dir)
    missions, can_only = [m for ms in sets for m in ms], []
    if any(k in layout for k in PER_MISSION):
        specs = edit_missions(layout, missions, stage, col, out_dir)
        can_only = cans_elsewhere(specs, missions, stage, col, out_dir) if specs else []
    subprocess.run([sys.executable, os.path.join(TOOLS, "export_obj.py"), stage_bin,
                    os.path.join(out_dir, f"mssn{sets[0][0]}.dat"), os.path.join(out_dir, f"{name}_tags.obj")],
                   check=True, stdout=subprocess.DEVNULL)
    if problems:
        print("\nWARNINGS:")
        for p in problems:
            print("  " + p)
    if "--no-iso" in argv:
        print(f"\nwrote missions and preview to {out_dir}")
        return

    check_missions(out_dir, missions + can_only, "--force" in argv)
    qs = layout.get("quicksave", True)  # false: the game's own XBE, no QS folder (QS crashes in Roboy's menu)
    xbe = build_xbe(layout, stage, qs, out_dir)
    mods = cache_mods(missions + can_only, out_dir, layout.get("cache_table", "bypass"))
    mods += [f"Media/Mission/mssn{m}.{ext}={out_dir}/mssn{m}.{ext}" for m in missions for ext in ("dat", "bin")]
    mods += [f"Media/Mission/mssn{m}.bin={out_dir}/mssn{m}.bin" for m in can_only]
    iso = make(name, mods, qs, xbe)
    print(f"\nbuilt {iso}")
    if "--no-copy" not in argv:
        share_build(iso, out_dir, name)


if __name__ == "__main__":
    main(sys.argv)
