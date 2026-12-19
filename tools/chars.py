#!/usr/bin/env python3
"""Character stats: the parameter block in Media/Player/<name>.bin (docs/characters.md).

Each character file is a MULT container; its first item is a NORM with one 14584-byte
entry: the character's parameters. The player object points at it ([player+0xc90]).
QS speed display units = speed field × 108 (CH1b). Offsets below are into that block. Movement fields come in two sets 0x98 apart: set 0
(normal) and set 1 (+0x98: the lightning speed power-up, item 2). Names marked "(sheet)"
come from the community spreadsheet "JSRF player stats.xlsx" (character-stats/, found by
in-game testing; all 4872 of its values match these files), the rest from the code.

Usage:
  chars.py                         the named stats of every character
  chars.py dump <name>             every field of one character's block (first 0x210 bytes)
  chars.py build <spec.json> [--force]
      {"name": "CH1", "chars": {"Beat": {"health": 300, "accel": 0.2}, "all": {"cans": 99}}}
      a stat name changes set 0 and set 1 alike; "set0:accel" / "set1:accel" change one;
      "0x0b4": value writes a raw field (float or int as the field's type).
"""
import glob
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from cache_tbl import bypass_tables  # noqa: E402
from test_iso import open_spec, pack  # noqa: E402
PLAYER_DIR = os.path.join(ROOT, "extracted", "Media", "Player")
SET = 0x98
# character id -> (file, English name): XBE tables 0x1ee5f8 (files) and 0x21ba80 + 24*4 (names)
IDS = [("Beat", "Beat"), ("Corn", "Corn"), ("Gum", "Gum"), ("Combo", "Combo"), ("Bis", "Rhyth"),
       ("Soda", "Soda"), ("Yoyo", "Yoyo"), ("YoyoB", "NT-3000"), ("Galam", "Garam"), ("Sugar", "Boogie"),
       ("Cube", "Cube"), ("LShocker", "Love Shockers"), ("PJam", "Poison Jam"), ("NTank", "Noise Tank"),
       ("Immortal", "Immortals"), ("HellMets", "Doom Riders"), ("Rapid99", "Rapid 99"), ("Pots", "Pots"),
       ("Gouji", "Gouji"), ("TypeA", "Roboy"), ("Clutch", "Clutch"), ("Jazz", "Jazz"), ("TypeB", "A.KU.MU"),
       ("ZeroBeat", "Zero Beat")]
DISPLAY = {f.lower(): n for f, n in IDS}
ALIASES = {"size": "grind_magnet", "air_turn_max": "turn_max", "air_turn_rate": "turn_rate"}

# name: (offset, type "i"/"f", in both movement sets?, meaning)
STATS = {
    "low_stamina":   (0x020, "i", False, "low stamina threshold: panting below it (sheet)"),
    "dmg_cop_grab":  (0x024, "i", False, "damage: cop grab / bump (sheet)"),
    "dmg_cop_tick":  (0x028, "i", False, "damage: cop damage tick / release (sheet)"),
    "dmg_car":       (0x02c, "i", False, "damage: car, claw, Akumu punch, laser, bumps (sheet)"),
    "dmg_fence":     (0x030, "i", False, "damage: fence (sheet)"),
    "dmg_fire":      (0x034, "i", False, "damage: fire (sheet)"),
    "dmg_gun":       (0x038, "i", False, "damage: guns (cops, Hayashi, golden rhinos, tank cannon) (sheet)"),
    "dmg_explosion": (0x03c, "i", False, "damage: explosions (MP bomb, terror drone) (sheet)"),
    "dmg_fall":      (0x040, "i", False, "damage: falling (sheet)"),
    "dmg_water":     (0x048, "i", False, "damage: water / void (sheet)"),
    "boost_cans":    (0x04c, "i", False, "cans one boost costs (10) (sheet)"),
    "gravity":       (0x05c, "f", False, "gravity without A held / falling (sheet)"),
    "hop_frames":    (0x060, "i", False, "length in frames of a full hop (sheet)"),
    "min_hop":       (0x07c, "i", False, "minimum hop height, rising frames? (sheet)"),
    "max_fall":      (0x080, "f", False, "max fall speed (sheet)"),
    "flat_speed":    (0x0b0, "f", True,  "flat-ground skate speed, capped at top_speed (sheet). Raise it to go faster unboosted"),
    "hitbox":        (0x130, "f", True,  "hitbox size (sheet)"),
    "wallride_box":  (0x134, "f", True,  "wallride hitbox (sheet)"),
    "g_stamina":     (0x1dc, "f", False, "G-stamina: seconds of spraying (sheet)"),
    "grab_time":     (0x014, "f", False, "seconds pinned when 3 grab slots are taken (code 0x92ed0; probably 3 cops)"),
    "grab_release":  (0x018, "f", False, "grab timer drop per frame (x60), normally"),
    "grab_mash":     (0x01c, "f", False, "grab timer drop per frame (x60) while A (input bit 0x10000, the jump button) is held"),
    "health":        (0x000, "i", False, "maximum health (copied to player +0xf98 / +0xf9c) ✔ code"),
    "cans":          (0x00c, "i", False, "spray can capacity (player +0xfa4, caps can pickups) ✔ code"),
    "spray_delay":   (0x010, "f", False, "seconds between spray shots (x60 -> frames, player +0x44c) ✔ code"),
    "speed_sound":   (0x008, "f", False, "seconds (x30 frames) into an animation flagged 0x100 at which sound 8 plays (0x9fbd1); not a speed"),
    "boost_speed":   (0x0ac, "f", True,  "top speed while boosting ([player+0xe60] > 0) ✔ code; raise with top_speed (CH1)"),
    "accel":         (0x0b4, "f", True,  "acceleration: speed moves (target - speed) / top * accel per frame ✔ code"),
    "top_speed":     (0x0b8, "f", True,  "max skate speed (downhill, ramps; caps flat_speed) ✔ code; the speed bar's full mark (CH1, sheet)"),
    "uphill":        (0x0c4, "f", True,  "uphill drag: how much facing uphill slows you (sheet; lower climbs better). Set 1 (0x15c) is the same for all"),
    "steer":         (0x104, "f", True,  "steering at top speed (factor = (1 - speed/top) * steer_slow + steer)"),
    "steer_slow":    (0x108, "f", True,  "extra steering at low speed (see steer)"),
    "steer_boost":   (0x10c, "f", True,  "steering at boost speed"),
    "steer_boost_slow": (0x110, "f", True, "extra steering while boosting, at low speed"),
    "turn_max":      (0x124, "i", True,  "max turn speed (65536 = 360°; 1820 = 10°); sheet: air cornering (10°)"),
    "turn_rate":     (0x128, "i", True,  "turn acceleration per frame (player +0xcc0); sheet: air cornering per frame"),
    "grind_magnet":  (0x13c, "f", True,  "grind magnet: how far rails catch you (sheet; ~1.0 makes grinds hard). "
                                          "Code: a collision query with the player position (0x87773)"),
}


def block_range(data):
    """(offset, size) of the parameter block in a character .bin."""
    if data[:4] != b"MULT":
        raise ValueError("not a MULT container")
    start = struct.unpack_from("<I", data, 16)[0]
    if data[start:start + 4] != b"NORM":
        raise ValueError("first item isn't a NORM")
    ns, _, nsize, _ = struct.unpack_from("<4I", data, start + 16)
    return start + ns, nsize


def characters():
    return sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(PLAYER_DIR, "*.bin")))


def read(name):
    data = open(os.path.join(PLAYER_DIR, f"{name}.bin"), "rb").read()
    off, size = block_range(data)
    return data, off


def get(data, off, field, typ):
    return struct.unpack_from("<" + typ, data, off + field)[0]


def table():
    names = [n for n in characters()]
    cols = ["health", "cans", "spray_delay", "g_stamina", "accel", "flat_speed", "top_speed", "boost_speed",
            "steer_slow", "turn_rate", "grind_magnet"]
    print("file       name          " + " ".join(f"{c[:11]:>11}" for c in cols) + "   set1 accel/magnet")
    for n in names:
        try:
            data, off = read(n)
        except ValueError:
            continue
        vals = []
        for c in cols:
            o, t, _, _ = STATS[c]
            v = get(data, off, o, t)
            vals.append(f"{v:>11}" if t == "i" else f"{v:>11.4g}")
        s1 = f"{get(data, off, 0xb4 + SET, 'f'):.4g}/{get(data, off, 0x13c + SET, 'f'):.4g}"
        print(f"{n:<10} {DISPLAY.get(n.lower(), '-'):<13} " + " ".join(vals) + f"   {s1}")


def dump(name):
    data, off = read(name)
    named = {o: k for k, (o, _, _, _) in STATS.items()}
    named.update({o + SET: "set1:" + k for k, (o, _, both, _) in STATS.items() if both})
    for o in range(0, 0x210, 4):
        i = struct.unpack_from("<i", data, off + o)[0]
        f = struct.unpack_from("<f", data, off + o)[0]
        v = str(i) if -100000 < i < 100000 else f"{f:.6g}"
        print(f"{o:#06x}  {v:>12}  {named.get(o, '')}")


def edits(spec_for_char):
    """[(offset, type, value)] for one character's spec (file name or display name)."""
    out = []
    for key, val in spec_for_char.items():
        if key.startswith("0x"):
            o = int(key, 16)
            out.append((o, "i" if isinstance(val, int) else "f", val))
            continue
        sets = [0, 1]
        if ":" in key:
            s, key = key.split(":")
            sets = [int(s[-1])]
        key = ALIASES.get(key, key)
        if key not in STATS:
            raise ValueError(f"unknown stat {key!r} (chars.py lists them)")
        o, t, both, _ = STATS[key]
        for s in (sets if both else [0]):
            out.append((o + SET * s, t, int(val) if t == "i" else float(val)))
    return out


def build(spec_path):
    spec, name, out_dir = open_spec(spec_path)
    by_name = {n.lower(): f for f, n in IDS}
    files = {f.lower(): f for f in characters()}
    chars = {}
    for k, v in spec["chars"].items():  # accept "Rhyth" as well as "Bis"
        key = k if k == "all" else files.get(k.lower()) or files.get(by_name.get(k.lower(), "").lower())
        if not key:
            raise ValueError(f"unknown character {k!r}")
        chars[key] = v
    targets = characters() if "all" in chars else []
    targets = sorted(set(targets) | {c for c in chars if c != "all"})
    mods, iso_paths = [], []
    for c in targets:
        data, off = read(c)
        data = bytearray(data)
        changes = edits(chars.get("all", {})) + edits(chars.get(c, {}))
        for o, t, v in changes:
            old = get(data, off, o, t)
            struct.pack_into("<" + t, data, off + o, v)
            if c in chars:
                print(f"{c}: {o:#06x} {old} -> {v}")
        local = os.path.join(out_dir, f"{c}.bin")
        open(local, "wb").write(data)
        mods.append(f"Media/Player/{c}.bin={local}")
        iso_paths.append(f"d:\\media\\player\\{c}.bin")
    if "all" in chars:
        print(f"all {len(targets)} character files: {chars['all']}")
    mods += [f"{iso_path}={local}" for iso_path, local in bypass_tables(iso_paths, out_dir).items()]
    pack(name, mods, spec.get("quicksave", True))


def main(argv):
    if len(argv) == 1:
        return table()
    if argv[1] == "dump" and len(argv) == 3:
        return dump(argv[2])
    if argv[1] == "build" and len(argv) >= 3:
        return build(argv[2])
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
