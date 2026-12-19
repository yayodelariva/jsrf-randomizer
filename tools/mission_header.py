#!/usr/bin/env python3
"""The mission .bin header: every (offset, count) table, with what it is.

Usage:
  mission_header.py <mssnNNNN.bin | NNNN>   the tables of one mission (offset, count, size)
  mission_header.py stats                    how many vanilla missions use each table
  mission_header.py doc                      write docs/mission_header.md

The header is 544 bytes. From +52 to +288 and +372 to +408 it is a row of 8-byte
(u32 file offset, u32 count) pairs. The game loads the file as is and reads the
pairs at the same offsets ([mission+0x1040] + offset in the code). Mission init
(0x517d8) allocates one handle per entry for most tables (MISSION_FIELD).
"""
import glob
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
MISSION_DIR = os.path.join(ROOT, "extracted", "Media", "Mission")
HEADER_SIZE = 544

# offset -> (name, entry size or None, node types that use it, notes). ✔ = confirmed in-game.
TABLES = {
    20: ("Test Run / multiplayer words", None, "", "+20 = an offset in 45 missions, +24 = 120 in the 39 Test Runs "
         "(mission init allocates +24 handles at mission+0xff4), +28 = 1; not a plain table"),
    52: ("load requests", 32, "", "always at +544; (kind, arg, list A, count, list B, count, 0, 0): mission "
         "load runs cut_start(kind, arg) for each (0x52438, handlers 0x1ec068). Kind 5 = enemy file "
         "Media\\Enemy\\<name>.bin, name table 0x1ec310 (0 Keikan, 1 Hayashi, 2 Patcar, 3 Zako, 4 Armed, "
         "5 Kigurumi, 6 Heli, 7 Harrier, 8 Tank, 9 Benz, 10 Fire, 11 Arm, 12 Robo, 13 Train, 15 Noise, "
         "16 Light, 17 Barricad, 18 Effect, 19 Akumu, …)"),
    60: ("character start / respawn points", 44, "72-79, 90, end 228/247", "kind (0 point + angle, 1 camera only, "
         "2 both), 0, x, y, z, 0, angle (65536 = 360°), 0, camera x, y, z. Type 74 [k, r] makes record r "
         "character k's start / respawn point; the Graffiti Stop respawn is one of these"),
    68: ("tag groups ✔", 8, "132-137", "(list offset, count) of 12-byte tag list entries; docs/graffiti_tags.md"),
    76: ("enemy spawns", 20, "162 (via +92)", "(kind, ?, ?, count, list offset); kind = enemy file "
         "index (+52), spawned by loader 0x215d68[kind]. Kind 15 = Noise Tanks, 28-byte records "
         "(xyz, rotation xyz, flags; docs/noise_tanks.md)"),
    84: ("enemy movement grids", 12, "160, 161", "(cell count, cells, 4x4 transform); cell 44 bytes: box, "
         "centre, link count, links (16 bytes: cell, portal xyz); action 160 [k] switches one on. Without "
         "one cops stand still (FT1; docs/fights.md)"),
    92: ("enemy spawn groups", 8, "162-165, 170, conditions 10-15, 30", "(list, count) of u32 +76 entry "
         "indices; action 162 spawns a group; conditions 10/13 = every object of the group gone "
         "(probably enemies defeated)"),
    100: ("event zones ✔", 48, "92, 93, condition 1", "4 corners (x, y, z); docs/challenges_tapes.md"),
    108: ("portals", 64, "(registered at mission init)", "quad (4 corners) + a vector + 0: crossing the quad "
          "shifts the player (and its history) by the vector — seamless teleport (Dogenzaka: ±1306.7 in y; Bottom Point VS 2140: ±1587.1). [C] also how the stage draws: a race moved to Bottom Point without its portals lost half the stage, a race level's portals on Chuo showed a white square (randomizer.md IG109b / IG109c)"),
    116: ("areas for manager 0x1ebabc", 96, "124, 125", "39 missions; player tracker [player+0xf00]"),
    124: ("chains for manager 0x1fb8cc", 8, "112, 113, conditions 24, 25", "(list, count); 33 missions "
          "(probably story race checkpoints)"),
    132: ("spray cans ✔", 8, "94, 95", "(list, count) of 16-byte cans (x, y, z, kind)"),
    140: ("placed object groups ✔", 8, "98, 99", "(list, count) of 48-byte objects; docs/executable.md"),
    148: ("groups for object 0xeb", 8, "96, 97", "67 missions"),
    156: ("lists for object 0x12b1", 8, "102, 103", "(list, count) of 20-byte entries, hundreds per list "
          "(probably enemy / NPC scripts)"),
    164: ("368-byte entries", 368, "100, 101", "matrices and point pairs, 75 missions (fn_6cd00)"),
    172: ("graffiti souls ✔", 48, "110, 111, 140", "docs/challenges_tapes.md"),
    180: ("routes ✔", 8, "106, 107, conditions 17, 18", "special 5th challenge; docs/executable.md"),
    188: ("unused", None, "", "always 0"),
    196: ("guide areas ✔", 160, "114, 115", "arrow + label; docs/executable.md"),
    204: ("Jet Dash checkpoint lists ✔", 8, "116, 117", "docs/testruns.md"),
    212: ("camera boxes (probable)", 204, "104, 105",
          "144-byte box (min corner ×3, max corner ×3, 2 axis vectors…) then +144 mode (0-3), "
          "+148 point, +160… 8 more values, +192 …. Inside a box (manager 0x1efc74, tracker "
          "[player+0x3c4], 0x80f7a) the player copies mode / point / values to +0xecc / +0xed0 / "
          "+0xedc, which the camera code (0xa3890, 0x50320) switches on. Dogenzaka: mode 1 at both "
          "exits, mode 0 around the loop. Not tested"),
    220: ("AI routes", 16, "75, 82", "(section list, count, area list, count): race rivals / CPU "
          "routes, graphs of 208-byte node boxes (docs/rivals.md); node 75 [k, r] = AI slot k follows r"),
    228: ("character entries", 4, "76", "22 missions"),
    236: ("exit gate points", 16, "", "(kind, x, y, z): one point at each level exit, kind = a connection id "
          "(Shibuya: 14 Dogenzaka side, 15 Hikage, 13 99th Street, 34 Garage; Dogenzaka: 12, 34). The same in "
          "chapters where an entrance is closed and where it's open; moving one away doesn't stop the push-back (GATE1) "
          "(to-do 23). Copied to mission +0x1060 / +0x105c by fn_4ca20 (load node 239)"),
    244: ("out-of-bounds planes", 48, "108, 109", "kind (0 / 2), quad list, count, 0, return point x, y, z, 0, "
          "0, angle: crossing a quad puts the player back at the point (Dogenzaka: a floor at y −1290 and 4 "
          "walls around the map, back to the start). Kind 0 = instant (fn_92580)"),
    252: ("64-byte entries", 64, "", "15 missions"),
    260: ("Jet Flag record ✔", 32, "120, 121", "docs/testruns.md"),
    268: ("mystery tape ✔", 16, "118, 119", "docs/challenges_tapes.md"),
    276: ("stadium ball ✔", 16, "122", "docs/executable.md"),
    284: ("Garage character roster", 8, "82", "(list, count) of 24 32-byte records, one per character "
          "id (+0 id, Garage talk spot …); node 82 (object 0x12ac) in the Garage missions (docs/rivals.md)"),
    372: ("node block: load list ✔", 84, "", "run in order at load; some types stop it"),
    380: ("node block: conditions ✔", 84, "", "every frame"),
    388: ("node block: actions ✔", 84, "", "every frame, when the inputs hold"),
    396: ("node block: mission end list ✔", 84, "", "first node whose inputs hold ends the mission"),
    404: ("level exits / transitions ✔", 68, "end 229 args[3], end 230 args[0]",
          "(type, mission, entry point, 14 × 0): 252 = go to that mission at that entry point (a level "
          "exit; only the last two digits count, the chapter is kept: docs/exits.md); 251 = switch mission "
          "with the progress call; 254 = leave"),
}
# mission object field -> header table (mission init 0x517d8)
MISSION_FIELD = {
    0x64: 52, 0x74: 108, 0x78: 100, 0x7c: 124, 0x80: 196, 0x84: 204, 0x88: 212, 0x8c: 244,
    0x90: 116, 0x94: 180, 0x218: 92, 0x21c: 140, 0x220: 148, 0x224: 132, 0x228: 172,
    0x22c: 68, 0x1044: 164, 0x230: 156, 0x234: 268, 0xff4: 20}


def stage_of(data):
    """The stage number a mission file loads (header +0: area << 16 | level)."""
    raw = struct.unpack_from("<I", data, 0)[0]
    return (raw >> 16) % 10 * 10 + (raw & 0xFFFF) % 10


def pairs(data):
    """{offset: (file offset, count)} for every header table."""
    return {o: struct.unpack_from("<2I", data, o) for o in TABLES}


def load(arg):
    path = arg if os.path.exists(arg) else os.path.join(MISSION_DIR, f"mssn{arg}.bin")
    return open(path, "rb").read()


def missions():
    for f in sorted(glob.glob(os.path.join(MISSION_DIR, "mssn*.bin"))):
        yield os.path.basename(f)[4:8], open(f, "rb").read()


def stats():
    use = {o: [] for o in TABLES}
    for m, d in missions():
        for o, (off, cnt) in pairs(d).items():
            if cnt:
                use[o].append(m)
    return use


def write_doc():
    use = stats()
    L = ["# Mission header", "",
         "Generated by `tools/mission_header.py doc`. The 544-byte header of every `mssnNNNN.bin`:",
         "8-byte (u32 file offset, u32 count) pairs at +52…+288 and +372…+408. The game reads",
         "them in place (`[mission+0x1040] + offset`); mission init (0x517d8) allocates one handle per",
         "entry for most tables (\"mission field\"). Node types that use a table: `docs/node_types.md`.",
         "", "✔ = format confirmed by in-game edits; the rest is read from the code and data.", "",
         "| Header | Table | Entry | Nodes | Mission field | Used in | Notes |", "|---|---|---|---|---|---|---|"]
    rev = {v: k for k, v in MISSION_FIELD.items()}
    for o, (name, size, nodes_, note) in TABLES.items():
        fld = f"+{rev[o]:#x}" if o in rev else ""
        L.append(f"| +{o} / +{o + 4} | {name} | {size or ''} | {nodes_} | {fld} | {len(use[o])} | {note} |")
    L += ["", "Other header words: +0…+12 (flags / ids, unknown), +412…+472 (45 missions, unknown), "
          "+540 (204 missions, small numbers).", "",
          "`python3 tools/mission_header.py <mission>` lists one mission's tables.", ""]
    path = os.path.join(ROOT, "docs", "mission_header.md")
    open(path, "w").write("\n".join(L))
    print(f"wrote {path}")


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    if argv[1] == "doc":
        return write_doc()
    if argv[1] == "stats":
        for o, ms in stats().items():
            print(f"+{o:3d} {TABLES[o][0]:40s} {len(ms):3d} missions")
        return
    d = load(argv[1])
    for o, (off, cnt) in pairs(d).items():
        if cnt:
            print(f"+{o:3d} {TABLES[o][0]:40s} offset {off:7d} count {cnt:4d}")


if __name__ == "__main__":
    main(sys.argv)
