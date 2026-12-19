"""Edits of a mission file used by several features: nodes, load lists, texts."""
import os
import re
import struct

from mission_header import MISSION_DIR
from rando.settings import LOAD_DIR, SITE_FREE, SITE_ROOM

NEVER = 0xf00   # (a signal no node sets: trchallenge's "quiet")


def win_spot(data, host):
    """A moved battle's win screen: end 229 [player, start point to stand at (header +60), ...]. The moved file has the host's
    start points but kept the battle's index (a (0, 0, 0) record or past the list's end, user IG74): now the host's own win spot,
    else (a VS map, a VS Ball Hog file: no 229 of their own) its start point 0. Where the player goes after it: win_next."""
    from events import nodes
    d = bytearray(data)
    o, c = struct.unpack_from("<2I", d, 60)
    pos = lambda k: struct.unpack_from("<3f", d, o + 44 * k + 8)
    own = [n["args"][1] for n in nodes(host) if n["block"] == 396 and n["type"] == 229]
    spot = own[0] if own else 0
    assert spot < c and any(pos(spot)), spot
    for n in nodes(d):
        if n["block"] == 396 and n["type"] == 229:
            struct.pack_into("<i", d, n["offset"] + 24, spot)
    return bytes(d)


LOAD_ROOM = 9   # (7 enemy files: the foot kinds' + Hayashi's, a rival, a talk-spot challenger)
GOAL_TEXT_ROOM, NOTE_ROOM = 96, 96
RADIO_FROM = "0110"   # (goals_prep: the goal message's radio node template, DJ K)


def mission_ids():
    return sorted(int(p[4:8]) for p in os.listdir(MISSION_DIR)
                  if p.startswith("mssn") and p.endswith(".bin") and int(p[4:8]) < 1000)


def mission_names():
    """The story files' numbers ("0101"), in order."""
    return [f"{m:04d}" for m in mission_ids()]


def nodes_or_none(d):
    """The mission's nodes, None where the file's node blocks don't read."""
    try:
        return nodes_of(d)
    except Exception:
        return None


def talk_spots(d):
    """The characters at its talk spots: [(spot, character, its entry's offset)]."""
    from npcs import SPOTS, SPOT_SIZE
    so, sn = struct.unpack_from("<2I", d, SPOTS)
    out = []
    for k in range(sn if sn <= 64 else 0):
        co, cn = struct.unpack_from("<2i", d, so + SPOT_SIZE * k + 360)
        for j in range(max(cn, 0) if cn < 16 else 0):
            out.append((k, struct.unpack_from("<i", d, co + 72 * j)[0], co + 72 * j))
    return out


def load_list(d):
    """The load requests' (kind, argument) pairs, in order."""
    lo, cnt = struct.unpack_from("<2I", d, LOAD_DIR)
    return [struct.unpack_from("<2I", d, lo + 32 * k) for k in range(min(cnt, 256))]


def _bs_file(d, f, file):
    """rando.c bs_file."""
    lo, cnt = struct.unpack_from("<2I", d, LOAD_DIR)
    drop, have, tmpl = -1, False, -1
    for k in range(cnt):
        q = lo + 32 * k
        if struct.unpack_from("<I", d, q)[0] != 5:
            continue
        tmpl = k
        n = struct.unpack_from("<I", d, q + 4)[0]
        if n == file:
            have = True
        if n in f["drop"][:3] and drop < 0:
            drop = k
    if drop >= 0 and not have:
        struct.pack_into("<I", d, lo + 32 * drop + 4, file)
    elif drop >= 0:
        d[lo + 32 * drop:lo + 32 * (cnt - 1)] = d[lo + 32 * (drop + 1):lo + 32 * cnt]
        d[lo + 32 * (cnt - 1):lo + 32 * cnt] = bytes(32)
        struct.pack_into("<I", d, LOAD_DIR + 4, cnt - 1)
    elif not have and tmpl >= 0 and struct.unpack_from("<I", d, lo + 32 * cnt)[0] == 0:
        d[lo + 32 * cnt:lo + 32 * cnt + 32] = d[lo + 32 * tmpl:lo + 32 * tmpl + 32]
        struct.pack_into("<I", d, lo + 32 * cnt + 4, file)
        struct.pack_into("<I", d, LOAD_DIR + 4, cnt + 1)


def char_icons():
    """rando.c rd_char_icon: per character id its HUD icon (Media/Disp/charicon/char<n>.dat, load request
    (13, n)): the XBE's [0x21c4b0][[0x21c510][id]]."""
    from randomizer import xbe_dwords
    pos, icon = xbe_dwords(0x21c510, 24), xbe_dwords(0x21c4b0, 24)
    return [icon[pos[c]] for c in range(24)]


CHAR_ICON = char_icons()


def replace_load(d, kind, old, new):
    """rando.c replace_load: the (kind, old) load request becomes (kind, new), unless (kind, new) is there;
    True when done."""
    lo, rq = struct.unpack_from("<I", d, LOAD_DIR)[0], load_list(d)
    if (kind, new) in rq or (kind, old) not in rq:
        return False
    struct.pack_into("<I", d, lo + 32 * rq.index((kind, old)) + 4, new)
    return True


def add_char_load(t, d, m, c, kind=2):
    """rando.c add_load: a (kind, c) load request (2 = the character's model) in the room after the list,
    unless it's there."""
    lo, cnt = struct.unpack_from("<2I", d, LOAD_DIR)
    if (kind, c) in load_list(d):
        return
    room = lo + 32 * cnt   # (the next free request in the room after the list)
    if any(q[:3] == (m, SITE_ROOM, 0) and q[3] <= room < q[3] + 32 * LOAD_ROOM for q in t["sites"]) \
            and struct.unpack_from("<I", d, room)[0] == 0:
        d[room:room + 32] = d[lo:lo + 32]
        struct.pack_into("<2I", d, room, kind, c)
        struct.pack_into("<I", d, room + 12, 0)
        struct.pack_into("<I", d, room + 20, 0)
        struct.pack_into("<I", d, LOAD_DIR + 4, cnt + 1)


def swap_model(t, d, m, old, new, shared=False):
    """Character old became new in mission m: the model's load request is replaced when nothing else there needs old's (SITE_FREE;
    shared: another character of the mission turned into old), else new's is added."""
    if shared or (m, SITE_FREE, old, 0) not in t["sites"] or not replace_load(d, 2, old, new):
        add_char_load(t, d, m, new)


def swap_icon(t, d, m, old, new):
    """The HUD icon too, where old's is loaded (rando.c: Jazz in Death Ball, the gangs; user)."""
    if (13, CHAR_ICON[old]) in load_list(d):
        add_char_load(t, d, m, CHAR_ICON[new], 13)


def nodes_of(d):
    from events import nodes
    return nodes(d)


WRAP_NOTE, WRAP_RADIO = 40, 28


def wrap(s, w, page=0):
    """rando.c wrap: "$n" before a word that would pass w visible characters ($c<d> codes don't count);
    with page, every page-th break is "$a$r" (the radio box's next page; user, IG59g: the challenge-soul
    goal's lines ran off the screen)."""
    out, col, lines = "", 0, 1
    for word in s.split():
        n = len(re.sub(r"\$c.", "", word))
        if col and col + 1 + n > w:
            out += "$a$r" if page and lines % page == 0 else "$n"
            lines += 1
            col = 0
        elif col:
            out += " "
            col += 1
        out += word
        col += n
    return out


SET_04, SEWER_CODE = 26, 108   # (the Sewage missions' 197 [26] ship as 197 [108] = rd_music[16], in the shuffle)
