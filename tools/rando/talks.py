"""Edits: the speakers of talks and cutscenes."""
import struct

from rando.settings import (
    F_CLUTCH, F_GANGS, F_UNLOCKS, ROBOY, SITE_CSCENE, SITE_GANG, SITE_GSCENE, SITE_RIVAL, SITE_SPOT, YOYO)
from rando.prep.clutch import CLUTCH, CLUTCH_GOT, CLUTCH_GOT_TEXT, CLUTCH_OLD, CLUTCH_TALK
from rando.prep.names import JOIN_TALKS, SPEAKER_OF, scene_chain
from rando.tables import tables
from rando.battles import tagb_key
from rando.characters import cast_any, cast_char, gang_pick, start_swaps, unlock_map
from rando.names import names_line
from rando.clutch import clutch_line


def talk_speakers(seed, opt, b, at, m):
    """rando.c talk_speakers: the talk at b[at:] (words 4-8 = page counts per language, from word 9
    the line counts, then the speakers = pause-list positions): in mission m a speaker that is a
    challenger swapped there becomes the new character."""
    gangs = len(opt) > F_GANGS and opt[F_GANGS]
    op = cast_any(seed, opt, m)
    if not (opt[F_UNLOCKS] or gangs or op) or (m >= 1000 and not op) or struct.unpack_from("<I", b, at)[0] != 20:
        return
    n = sum(struct.unpack_from("<5I", b, at + 16))
    if n > 64:
        return
    t = tables()
    mp = unlock_map(seed, opt) if opt[F_UNLOCKS] else None
    pos = lambda c: t["char_list"].index(c) if c in t["char_list"] else -1

    to = {}   # (old speaker -> new, the first swap wins, applied once below: rando.c swap_speaker)

    def swap(c, nc):
        a, z = pos(c), pos(nc)
        if not (0 <= a <= 23 and 0 <= z <= 23):
            return
        to.setdefault(SPEAKER_OF[a], SPEAKER_OF[z])
    for c in (1, 2, YOYO, ROBOY):   # (the crew's lines: Yoyo's the starter's in the opening, Corn's / Gum's / Roboy's their picks')
        if op and cast_char(seed, opt, m, c) is not None:
            swap(c, cast_char(seed, opt, m, c))
    for sm, kind, c, _ in sorted(t["sites"]):   # (rando.c: a swapped challenger's, or a swapped gang's, in rd_sites' order; user, IG59)
        if sm != m:
            continue
        if mp and kind in (SITE_RIVAL, SITE_SPOT, SITE_CSCENE) and mp[c] != c:
            swap(c, mp[c])
        elif gangs and kind in (SITE_GANG, SITE_GSCENE):
            swap(c, gang_pick(seed, tagb_key(m, c), c, opt))
    for p in range(n):
        o = at + 36 + 4 * (n + p)
        v = struct.unpack_from("<I", b, o)[0]
        if v in to:
            struct.pack_into("<I", b, o, to[v])


def talk_edit(seed, opt, b, tid, m):
    """The join talk's last line names the character the unlock gives, and the speakers follow
    the swapped challengers of mission m (rando.c rando_talk_edit; b = the read buffer, a 4 KB page)."""
    b = bytearray(b)
    talk_speakers(seed, opt, b, 0, m)
    if tid in (CLUTCH_TALK, CLUTCH_GOT) and len(opt) > F_CLUTCH and opt[F_CLUTCH] and m in CLUTCH:   # (Clutch souls)
        old, new = (CLUTCH_OLD, clutch_line(seed)) if tid == CLUTCH_TALK else CLUTCH_GOT_TEXT
        i = b.find(old)
        if i >= 0:
            end = b.find(b"\0", i)
            if end >= 0 and end - len(old) + len(new) < 4000:   # (rando.c TALK_ROOM, talk_replace)
                rest = bytes(b[i + len(old):end])
                b[i:i + len(new) + len(rest) + 1] = new + rest + b"\0"
    for i, o, n, at in tables()["nt_talks"]:   # (the names in its lines: rando.c talk_names)
        s = names_line(seed, opt, m, at) if i == tid else None
        if s is not None:
            end = b.index(0, o + n)
            rest = bytes(b[o + n:end])
            b[o:o + len(s) + len(rest) + 1] = s + rest + b"\0"
    if tid not in JOIN_TALKS or not (opt[F_UNLOCKS] or start_swaps(seed, opt)):
        return bytes(b)
    c = JOIN_TALKS[tid]
    mp = unlock_map(seed, opt)
    if mp[c] == c:
        return bytes(b)
    nm = tables()["names"]
    tail = b'" has joined you!$r$e$r'
    old = b'"' + nm[c].encode() + tail
    i = b.find(old)
    if 0 <= i and i + len(nm[c]) + 24 < 4000:   # (rando.c TALK_ROOM)
        new = b'"' + nm[mp[c]].encode() + tail + b"\0"
        b[i:i + len(new)] = new
    return bytes(b)


def scene_names(seed, opt, b, m):
    """rando.c scene_names (NT3): the subtitles' names; b = the read buffer (the file, 4 KB pages)."""
    if b[:4] != b"MULT" or struct.unpack_from("<I", b, 4)[0] < 4:
        return
    ch = scene_chain(b)
    size = ch[-1]
    ids = [i for s, i in tables()["nt_scenes"] if s == size]
    if not ids:
        return
    r1, r2, r3 = ch[1:4]
    cap, ln = (size + 0xFFF) & ~0xFFF, r3 - r2
    if r3 <= r2 or size + ln + 0x40 > cap:
        return
    ents = [(o, n, names_line(seed, opt, m, at)) for i, o, n, at in tables()["nt_talks"] if i == ids[0]]
    if all(s is None for *_, s in ents):
        return
    b[size:size + ln] = b[r2:r3]
    struct.pack_into("<I", b, size, size + 0x10)
    struct.pack_into("<I", b, r1 + 4, size)
    talk, room = size + 0x30, cap - (size + 0x30)
    for o, n, s in ents:
        if s is None:
            continue
        end = o + n
        while end < room and b[talk + end]:
            end += 1
        rest = end - (o + n)
        if end >= room or o + len(s) + rest >= room:
            continue
        tail = bytes(b[talk + o + n:talk + end])
        b[talk + o:talk + o + len(s) + rest + 1] = s + tail + b"\0"


def event_edit(seed, opt, b, m):
    """An event scene's .dat (rando.c rando_event_edit): in mission m, the character actors
    (`2, id, 0` before the model's "D:\\EventEditor\\" path) of a challenger swapped there (its
    rival / talk-spot sites) become the new character."""
    b = bytearray(b)
    gangs = len(opt) > F_GANGS and opt[F_GANGS]
    op = cast_any(seed, opt, m)
    if not (opt[F_UNLOCKS] or gangs or op) or m >= 1000 or b[:4] != b"MULT":
        return bytes(b)
    n, end = struct.unpack_from("<I", b, 4)[0], 0x10
    for _ in range(min(n, 64)):
        if end >= 0x10000:
            break
        end = struct.unpack_from("<I", b, end + 4)[0]
    end = min(end, 0x10000, len(b))   # (big scenes, e.g. e094 1.5 MB: the actors are in the first chunk; rando.c reads the first 64 KB)
    mp = unlock_map(seed, opt) if opt[F_UNLOCKS] else None
    here = {v for sm, k, v, _ in tables()["sites"] if sm == m and k in (SITE_RIVAL, SITE_SPOT, SITE_CSCENE)}
    gang = {v for sm, k, v, _ in tables()["sites"] if sm == m and k in (SITE_GANG, SITE_GSCENE)}
    tag = b"D:\\EventEditor\\"
    o = b.find(tag, 12)
    while 0 <= o and o + 16 < end:
        kind, c, z = struct.unpack_from("<3I", b, o - 12)
        if kind == 2 and z == 0 and op and c < 32 and cast_char(seed, opt, m, c) is not None:   # (the crew: the starter as Yoyo, the picks as Corn / Gum)
            struct.pack_into("<I", b, o - 8, cast_char(seed, opt, m, c))
        elif kind == 2 and z == 0 and c < 32 and mp and mp[c] != c and c in here:
            struct.pack_into("<I", b, o - 8, mp[c])
        elif kind == 2 and z == 0 and gangs and c in gang:   # (a swapped gang's scenes: Zero Beat's e094 in 0875; user, IG59c)
            struct.pack_into("<I", b, o - 8, gang_pick(seed, tagb_key(m, c), c, opt))
        o = b.find(tag, o + 1)
    rec = 0x10   # chunk 2: the scene's subtitles (a talk)
    for _ in range(2):
        if rec < end:
            rec = struct.unpack_from("<I", b, rec + 4)[0]
    if n > 2 and rec + 16 <= end:
        ch = struct.unpack_from("<I", b, rec)[0]
        if ch + 0x20 + 36 + 4 * 64 < end and struct.unpack_from("<I", b, ch + 4)[0] == 1 \
                and struct.unpack_from("<I", b, ch + 0x20)[0] == 20:
            talk_speakers(seed, opt, b, ch + 0x20, m)
    b.extend(bytes(((len(b) + 0xFFF) & ~0xFFF) - len(b)))   # (the read buffer's pages)
    scene_names(seed, opt, b, m)
    return bytes(b)
