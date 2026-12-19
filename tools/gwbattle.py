#!/usr/bin/env python3
"""Graffiti Wars from the story (Clutch souls, user 2026-11-13): a 1-minute round of the VS mode Graffiti Wars
(mode 10: 2700 Showa Park, 2710 Raden Park, 2720 Tsuzura Park; one CPU) as a story file, played right after Clutch's
hand-in in place of his hiding phase (docs/rivals.md "Graffiti Wars", docs/randomizer.md).

A VS file draws black from the story (rivals.md VS2); a story battle file on a VS map draws (vsmap.battle). So:
the base = the story tag battle 0371 on the map (as the Tag battles' VS files: the map's stage, start points, cans,
.dat, CPU route), then
  * the map's tag group (+68: its list, the tag objects with their sub-markers / markers / triggers, relocated) and
    tag count (+540); its .dat (the tag meshes) ships with the file;
  * block +372: the rivals' slots 2 / 3 off; slot 1 = CHAR (Clutch: the randomizer's unlock map swaps him, the
    rival sites); + the map's 134 [0] (spawn the tag group), 83 [ROUND] (the timer, seconds), 206 [6] and 203 (HUD);
  * the battle's logic blocks replaced: +380 the player's health (condition 16 -> F), +388 84 (the timer counts down),
    +396 end 228 on F / L (fail screen, retry; L with 388's node 78 [0, 2]), end 229 on W (the story's tag-battle win screen, then exit 0 = WIN_EXIT: Kibogaoka, where Clutch's join plays,
    with +0x81: his spot there), W / L set by rando.c (gw_frame) at time-up from the tag scores;
  * the CPU's route behaviour kept the map's (VS CPU 101).
"""
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import vsmap  # noqa: E402
from battle_blocks import EXITS, EXIT_SIZE, load_requests, music_node, read, switch_off  # noqa: E402
from events import NODE, ON, append, free_signals, grow_block, node, nodes  # noqa: E402
from fights import add_loads  # noqa: E402
from mission_bin import LIST_ENTRY, MARKER_SIZE, OBJ_SIZE, SUB_SIZE  # noqa: E402

BASE = "0371"              # (the story tag battle: draws on a VS map, Tag battles' VS files)
MAPS = ("2700", "2710", "2720")   # (Graffiti Wars vs CPU: Showa, Raden, Tsuzura Park)
CHAR = 20                  # (Clutch; the build's sites swap him for the seed's pick)
ROUND = 60                 # (user: 1 minute; the VS files' 83 [240])
WIN_EXIT = (251, 740, -1)  # (0743's win: next chapter -> Kibogaoka 0740, Clutch's join there)
WIN_SCREEN = [0, 0, 15, 0, 10]   # (user 2026-11-16, GW23: the win felt abrupt (end 230 [0], no screen): the story battles' own win
                                 # screen, end 229 [player, stand at start point 0, result kind 15 = tag battle, exit 0, transition 10],
                                 # as 0371's [0, 7, 15, 0, 10] / 0472's [0, 12, 15, 0, 10])
LOSE_SCREEN = [0, 3, 1, 11]   # (user 2026-11-16, GW24: a loss screen with retry: the flag battles' time-up fail (0252: 388 node 78
                              # [0, 2] + 396 end 228 [0, 3, 1, 11] on one signal). GW4 / GW5 soft-locked with this 228 alone: it
                              # waits for the player down, node 78 [0, 2] (0x5970b: player +0x8b4 = 12) does that. Was: GW9's bounce
                              # through the Garage, no screen)
CLUTCH_SPOT = 0x81 | ON    # (bank 1: Clutch in Kibogaoka: 0740's talk spot 0 -> TE138 -> 214 [20], +0x191)
# GW2 (user, GW1: no vanilla scoreboard; the player could spray / kill the CPU): the header masks +4 / +8 / +12 = the
# map's (TB1: +4's 0x30000100 = the battle's G-stamina / spraying the rivals); the scoreboard per map, one setup each:
# A the masks only, B + the mode word +32 = 10, C + the VS rule words +412..+475 too
# GW3 (user, GW2: no scoreboard in any of A / B / C, sprayable either way): A everywhere
VARIANT = {}
TRIGGER_BOX, TRIGGER_MATRIX = 208 - 64, 64   # (a Graffiti Stop's trigger: box 144 bytes, then the 4x4 matrix)


def copy_tags(d, src):
    """src's tag groups (+68) into d: each tag object (184 bytes) with its sub-markers, marker and trigger, relocated;
    d's own groups dropped. Returns the tag count."""
    groups = []
    so, sn = struct.unpack_from("<2I", src, 68)
    new_obj = {}
    for g in range(sn):
        lo, n = struct.unpack_from("<2I", src, so + 8 * g)
        entries = b""
        for k in range(n):
            z, gid, obj = struct.unpack_from("<3I", src, lo + LIST_ENTRY * k)
            if obj not in new_obj:
                o = bytearray(src[obj:obj + OBJ_SIZE])
                sub, sc = struct.unpack_from("<2I", src, obj + 156)
                marker, tbox, tmat = struct.unpack_from("<3I", src, obj + 172)
                if sc:
                    struct.pack_into("<I", o, 156, append(d, bytes(src[sub:sub + SUB_SIZE * sc])))
                if marker:
                    struct.pack_into("<I", o, 172, append(d, bytes(src[marker:marker + MARKER_SIZE])))
                if tbox:
                    struct.pack_into("<I", o, 176, append(d, bytes(src[tbox:tbox + TRIGGER_BOX])))
                if tmat:
                    struct.pack_into("<I", o, 180, append(d, bytes(src[tmat:tmat + TRIGGER_MATRIX])))
                new_obj[obj] = append(d, bytes(o))
            entries += struct.pack("<3I", z, gid, new_obj[obj])
        groups.append(struct.pack("<2I", append(d, entries), n))
    struct.pack_into("<2I", d, 68, append(d, b"".join(groups)), sn)
    count = struct.unpack_from("<I", src, 540)[0]
    struct.pack_into("<I", d, 540, count)
    assert len(new_obj) == count, (len(new_obj), count)
    return count


def block(d, hdr, recs):
    """Header block hdr (+380 / +388 / +396) = recs (a -1 group marker first, as the vanilla blocks)."""
    mark = bytearray(NODE)
    struct.pack_into("<i", mark, 16, -1)
    body = [bytes(mark)] + list(recs)
    off = append(d, b"".join(body))
    for k in range(len(body)):   # (a -1 node's list pointers = the next node's)
        if struct.unpack_from("<i", d, off + NODE * k + 16)[0] == -1 and k + 1 < len(body):
            struct.pack_into("<4I", d, off + NODE * k, *struct.unpack_from("<4I", d, off + NODE * (k + 1)))
    struct.pack_into("<2I", d, hdr, off, len(body))



def set_skaters(d):
    """One CPU (slot 1) = CHAR, and nobody can spray the other."""
    ns = nodes(d)
    music = music_node(ns)
    for n in ns:
        if n["block"] != 372:
            continue
        if n["type"] in (73, 75) and n["args"][0] in (2, 3):   # (one CPU: slot 1)
            switch_off(d, n, music)
        elif n["type"] == 73 and n["args"][0] == 1:
            struct.pack_into("<i", d, n["offset"] + 24, CHAR)
            struct.pack_into("<i", d, n["offset"] + 36, 0)   # (GW8: args[4] 0, as races / VS files: the battle's 1 = sprayable)
        if n["type"] == 72:   # (GW8: args[5] 0 too, the battle's 1: user, no spraying each other)
            struct.pack_into("<i", d, n["offset"] + 40, 0)
        if n["type"] == 72 and n["B"] == [0xa2 | ON]:   # (GW3: the story battle's "battle / race running" (bank 2) off:
            struct.pack_into("<I", d, n["offset"] + 12, 0)   # the VS file's 72 sets nothing; user, GW2: you and the CPU spray each other)
    for at, kind, arg in load_requests(d):   # (the rivals' model (2, 12) -> Clutch's)
        if (kind, arg) == (2, 12):
            struct.pack_into("<I", d, at + 4, CHAR)


def set_rules(d, src, var):
    """The header's masks and mode: Graffiti Wars' rules and HUD in a story file."""
    # GW4 (user, GW3: the VS pause menu, its Settings -> the main menu): the story battle's masks again, but +4 (the
    # characters' HUD / feature mask -> each player's +0x16ac) without 0x30000100 (G-stamina / spraying the rivals, TB1)
    # and with the scoreboard's 0x400000 (206 [6]'s bit; fn_1011e0 draws it when the player's +0x16ac has it)
    m4 = (struct.unpack_from("<I", d, 4)[0] & ~0x30000100) | 0x400000
    struct.pack_into("<2I", d, 4, m4, struct.unpack_from("<I", d, 8)[0] | 0x400000)
    # GW5 (user, GW4: the pause menu named it Taggers Tag and the spraying stayed; the timer gone): the mode word +32 =
    # the map's (10, Graffiti Wars; 0371's 6 = the tag battle's rules) and +8 with the map's HUD bits (the timer's) too
    struct.pack_into("<I", d, 32, struct.unpack_from("<I", src, 32)[0])
    struct.pack_into("<I", d, 8, struct.unpack_from("<I", d, 8)[0] | struct.unpack_from("<I", src, 8)[0])
    # GW6 (user, GW5: still "Taggers Tag" in the pause menu and spraying each other): header +548 (0371 10, the VS files
    # 0) = the map's; +544 (2 / 1) kept: the story pause menu
    struct.pack_into("<I", d, 548, struct.unpack_from("<I", src, 548)[0])
    if var == "C":
        d[412:476] = src[412:476]


def add_map_hud(d, src):
    """The map's tag group spawn (134) and timer (83, ROUND seconds) after the battle's music node.
    (GW12: 203 [0] (the 3-2-1 GO: fn_10e120 starts its audio stream at creation, its visuals wait for that stream and the
    map screen's A) not in the load list: it played the sound on the map screen, user GW11; +388 builds it with 206)"""
    extra = []
    for n in nodes(src):
        if n["block"] != 372 or n["type"] not in (134, 83):
            continue
        rec = bytearray(src[n["offset"]:n["offset"] + NODE])
        struct.pack_into("<4I", rec, 0, 0, 0, 0, 0)
        if n["type"] == 83:
            struct.pack_into("<i", rec, 20, ROUND)
        extra.append(bytes(rec))
    grow_block(d, 372, NODE, extra, at=music_node(nodes(d))["index"] + 1)


def set_texts(d, src):
    """The start screen's objective and the pause screen's area name."""
    # (GW7: the objective text, node 239's strings (Japanese, English, 2 more): 0371's "Spray the backs of Poison Jam!" ->
    # the map's Japanese one and an English line; user GW6)
    texts = [n for n in nodes(src) if n["type"] == 239][0]["args"][:4]
    strs = [bytes(src[o:src.index(b"\0", o)]) for o in texts]
    strs[1] = b"Tag more graffiti than your rival!"
    strs[2] = strs[3] = b""   # (GW8: the story's empty ones, not the VS "NON": a suspect of the loss's crash)
    for n in nodes(d):
        if n["block"] == 372 and n["type"] == 239:
            struct.pack_into("<4I", d, n["offset"] + 20, *[append(d, s_ + b"\0") for s_ in strs])
            # (239's args[8] -> mission +0x1054 (fn_4ca20) = the mission kind, the pause screen's banner: 0371 6 (Tagger's
            # Tag), 0252 4, the VS maps 5. Kept 0371's 6: the kind also sets up the mission's rank / result object (0x73572
            # -> +0x8c, fn_73660's switch on kind 4-12); the VS maps' 5 crashed the loss screen's Retry (user GW30b).
            # rando.c gw_frame writes 5 (Graffiti Wars) from the first frame (the map screen) until the decision, then 6)
    # (user clutchpause.png: 0371's area name "Underground Storage Facility" over the map's "Showa Park": header +0xec /
    # +0xf0 = its area-name list and count (fn_4ca20 -> mission +0x1060 / +0x105c, only when +0xec != 0). The VS maps'
    # (0, 0) left the previous mission's stale list pointer: the loss screen's Retry crashed (user GW30a). 0371's list,
    # count 0: no extra name)
    struct.pack_into("<I", d, 0xf0, 0)


def set_logic(d, src):
    """The battle's logic blocks = Graffiti Wars' own (+380 / +388 / +396); returns the signals rando.c uses."""
    W, L, F, G = free_signals(d, 4, start=0x900)
    block(d, 380, [node([F], [F | ON], 16, [0], d)])
    # (the 3-2-1 GO (206 [6]) once play begins: in the load list it ran before the map screen's A and froze both, GW1)
    go = next(n for n in nodes(src) if n["block"] == 372 and n["type"] == 206)
    cd = next(n for n in nodes(src) if n["block"] == 372 and n["type"] == 203)
    # (GW7: 207 [6] first (hide), then 206 [6]: a restart keeps the HUD bit on and the countdown didn't run again, user GW6)
    # (GW7d: the 207 toggle off again to bisect the loss's crash (GW7b / GW7c, user); 206 once as GW6)
    # (GW8: the timer counts from GO: 206 -> G, 3 s later (delay 87) T, the countdown 84 only on T; user: it ran during 3-2-1)
    T = free_signals(d, 1, start=0x940)[0]
    # (GW11: no delay node 87 (its pending timer on the mission object: the pause menu's retry crashed since GW8, user):
    # rando.c gw_frame switches T on 3 s (180 running frames) after G)
    # (GW12: H = the countdown 203 built once, right after G; rando.c gw_frame: T when the countdown frees the skaters)
    H = free_signals(d, 1, start=0x948)[0]
    block(d, 388, [node([G], [G | ON], 206, go["args"][:4], d), node([G | ON, H], [H | ON], 203, cd["args"][:4], d),
                   node([T | ON], [], 84, [0], d),
                   node([L | ON], [], 78, [0, 2], d)])   # (GW25: the loss puts the player down (+0x8b4 = 12), what 228 waits for)
    # (the loss: GW3-GW5's 228 soft-locked without node 78 (above); GW6-GW24 restarted the round by an exit (its own file,
    # then GW9's Garage bounce); GW25+: the fail screen, its Retry fine once gw_frame leaves the reload alone (GW28a))
    block(d, 396, [node([F | ON], [], 228, [0, 1, 1, 11], d), node([L | ON], [], 228, LOSE_SCREEN, d),
                   node([W | ON], [CLUTCH_SPOT], 229, WIN_SCREEN, d)])
    return {"W": W | ON, "L": L | ON, "G": G | ON, "T": T | ON}


def make_file(gmap, as_):
    """(the file's bytes, {"W", "L", "G", "T"}: the signals rando.c sets or reads) of the round on gmap as file as_."""
    d, _ = vsmap.battle({"battle": BASE, "map": gmap, "route": 1, "level_off": True, "as": as_,
                         "route_mode": 101})
    src = read(gmap)
    copy_tags(d, src)
    set_skaters(d)
    set_rules(d, src, VARIANT.get(gmap, "A"))
    add_map_hud(d, src)
    set_texts(d, src)
    # (GW15: the VS scoreboard's portraits (fn_25700(0xd, 0x21c4b0[0x21c510[char +0xfbc]]))); without them its draw
    # (fn_10ca60) skips a panel, user GW14. GW16: (16, 0) (the VS players' icons, game slots 0xd-0x2c) drew only the
    # player's (always loaded) and the round crashed on winning (user GW15, suspect); a story mission loads its rival's
    # icon with (13, n) as 0252 does (13, 13): Clutch (character 20) -> 0x21c510[20] = 10 -> 0x21c4b0[10] = icon 10)
    add_loads(d, [(16, 0), (13, 10)])   # (GW17: (16, 0) back: it drew the player's icon (GW15), GW16 crashed without it)
    signals = set_logic(d, src)
    xo, xc = struct.unpack_from("<2I", d, EXITS)
    assert xc >= 2
    struct.pack_into("<3i", d, xo, *WIN_EXIT)
    struct.pack_into("<3i", d, xo + EXIT_SIZE, 251, int(as_), 0)
    return d, signals


if __name__ == "__main__":
    for m in MAPS:
        d, s = make_file(m, "0790")
        print(m, len(d), s, [(n["block"], n["type"], n["args"][:2]) for n in nodes(d) if n["block"] in (380, 388, 396)])
