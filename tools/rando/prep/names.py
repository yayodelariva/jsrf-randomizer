"""Build time: the lines that name a character, the talks and the scenes."""
import os
import struct

from mission_header import MISSION_DIR
from rando.settings import DB_RADIO, ROBOY_MS, ROOT, SITE_DBRADIO, SITE_DBTEXT

NT_SITES, NT_TALKS, NT_TXT, NT_SCENES = 384, 96, 8192, 16   # (rando.c)


def names_prep(t, cur, read):
    """The names in the English goals, radio messages and talks (nametext.py; rando.c mission_names / talk_names): each such
    text gets a slot of its own at its mission file's end (the vanilla text, room for the longest result)."""
    import nametext as N
    from events import append, nodes
    txt, at = bytearray(), {}

    def tpl(src, w):
        b = N.compile_line(src, w)
        if b not in at:
            at[b] = len(txt)
            txt.extend(b)
        return at[b], b
    bad = N.check(t["names"])
    assert not bad, bad[:3]
    msg = {v.encode("latin-1"): tpl(s, N.W_RADIO) for v, s in N.RADIO}
    ban = {v.encode("latin-1"): tpl(s, N.W_BANNER) for v, s in N.BANNERS}
    les = [(v, v.decode("latin-1"), s) for v, s in N.LESSON]
    t["nt_sites"], t["nt_slots"], hit = [], set(), set()
    files = {p[4:8] for p in os.listdir(MISSION_DIR) if p.startswith("mssn") and p.endswith(".bin") and int(p[4:8]) < 1000}
    for m in sorted(files | {f for f in t["rooms"] if int(f) < 1000} | set(ROBOY_MS)):
        d, slots = bytearray(cur(m)), {}
        for n in nodes(d):
            if n["type"] not in (191, 192, 239):
                continue
            o = n["args"][1]
            if not 0 < o < len(d):
                continue
            text = bytes(d[o:d.index(0, o)])
            e = (ban if n["type"] == 239 else msg).get(text)
            if e is None:
                for v, vs, s in les:
                    if v in text:
                        e = tpl(text.decode("latin-1").replace(vs, s), 0)
                        hit.add(v)
            else:
                hit.add((n["type"] == 239, text))
            if e is None:
                continue
            if o not in slots:
                slots[o] = append(d, text + bytes(max(N.room(e[1], t["names"]) + 4 - len(text), 4)))
                t["nt_sites"].append((int(m), e[0], slots[o]))
                t["nt_slots"].add((int(m), slots[o]))
            struct.pack_into("<i", d, n["offset"] + 24, slots[o])
        if slots:
            t["rooms"][m] = bytes(d)
    want = {(False, v) for v in msg} | {(True, v) for v in ban} | {v for v, _, _ in les}
    assert hit == want, want - hit
    t["nt_talks"] = []
    for ids, van, s in N.TALKS:
        for i in ids:
            b, v = open(os.path.join(TALK_DIR, f"TE{i:03d}.bin"), "rb").read(), van.encode("latin-1")
            assert b.count(v) == 1, (i, van)
            t["nt_talks"].append((i, b.index(v), len(v), tpl(s, N.W_TALK)[0]))
    t["nt_scenes"] = []   # (NT3: the event subtitles: (the scene file's size, 0x8000 | scene); rando.c knows a scene by its size)
    sizes = {}
    for name in os.listdir(EVENT_DIR):
        if name.endswith(".dat"):
            sizes.setdefault(os.path.getsize(os.path.join(EVENT_DIR, name)), []).append(name)
    for ids, van, s in N.SCENES:
        for e in ids:
            b, v = open(os.path.join(EVENT_DIR, f"e{e:03d}.dat"), "rb").read(), van.encode("latin-1")
            assert sizes[len(b)] == [f"e{e:03d}.dat"], (e, sizes[len(b)])   # (its size names it alone)
            r2, r3 = scene_chain(b)[2:4]
            base = r2 + 0x30   # (the record, its NORM chunk at +0x10, the talk at the chunk's +0x20)
            assert b[base:r3].count(v) == 1, (e, van)
            t["nt_talks"].append((0x8000 | e, b.index(v, base) - base, len(v), tpl(s, N.W_SCENE)[0]))
            if (len(b), 0x8000 | e) not in t["nt_scenes"]:
                t["nt_scenes"].append((len(b), 0x8000 | e))
    t["nt_talks"].sort(key=lambda e: (e[0], -e[1]))   # (a file's last first: the offsets hold)
    t["nt_txt"] = bytes(txt)
    assert len(txt) <= NT_TXT and len(t["nt_sites"]) < NT_SITES and len(t["nt_talks"]) < NT_TALKS and len(t["nt_scenes"]) < NT_SCENES, (len(txt), len(t["nt_sites"]), len(t["nt_talks"]))


def db_radio_prep(t, cur):
    """The Death Ball radio (user, IG74: the portraits stayed vanilla, and the names in the lines): the gang's messages in
    races 0511-0513, Jazz's in the practice 0515. SITE_DBRADIO = a 191's portrait (args[7]: its speaker); SITE_DBTEXT = an
    English text naming them, moved to a slot of its own with room for the longest name per mention (rando.c
    mission_db_radio). The moved rounds have no radio messages."""
    from events import append, nodes
    for m, c in DB_RADIO.items():
        d = bytearray(cur(m))
        name = t["names"][c].encode()
        sp = SPEAKER_OF[t["char_list"].index(c)]
        for n in nodes(d):
            if n["type"] not in (191, 192):
                continue
            if n["type"] == 191 and n["args"][7] == sp:
                t["sites"].append((int(m), SITE_DBRADIO, c, n["offset"] + 48))
            o = n["args"][1]
            text = bytes(d[o:d.index(0, o)])
            if name in text and (int(m), o) not in t["nt_slots"]:
                new = append(d, text + bytes(1 + 16 * text.count(name)))
                struct.pack_into("<i", d, n["offset"] + 24, new)
                t["sites"].append((int(m), SITE_DBTEXT, c, new))
        t["rooms"][m] = bytes(d)


JOIN_TALKS = {20: 0, 34: 3, 46: 4, 67: 8, 76: 9, 105: 21, 107: 5, 125: 10, 138: 20}   # TE id -> vanilla character
TALK_DIR = os.path.join(ROOT, "extracted", "Media", "Event", "TalkEvent")
# pause-list position -> speaker (rando.c speaker_of: the XBE's table at 0x21c4b0; names 0x20c8bc:
# 0-18 the pause list up to Pots, then DJ K, police, ..., Zero Beat 34, Roboy 35, NT-3000 39, Gouji 40, A.KU.MU 41)
SPEAKER_OF = tuple(range(19)) + (34, 35, 39, 40, 41)
SPEAKER_TABLE = 0x21c4b0
AKUMU_NAME = 0x1cc318   # speaker name 41 (all 5 languages' tables point here)
EVENT_DIR = os.path.join(ROOT, "extracted", "Media", "Event", "Event")


def scene_actors(n):
    """The character ids of event scene e<n>'s actors (`2, id, 0` before "D:\\EventEditor\\", as event_edit)."""
    p = os.path.join(EVENT_DIR, f"e{n:03d}.dat")
    if not os.path.exists(p):
        return set()
    b = open(p, "rb").read(0x10000)
    tag, out = b"D:\\EventEditor\\", set()
    o = b.find(tag, 12)
    while 0 <= o and o + 16 < len(b):
        kind, c, z = struct.unpack_from("<3I", b, o - 12)
        if kind == 2 and z == 0 and c < 32:
            out.add(c)
        o = b.find(tag, o + 1)
    return out


def scene_chain(b):
    """An event scene's records (MULT: from +0x10, each +4 = the next one's offset) and, last, where the chain ends (= the file's size)."""
    n, r, out = struct.unpack_from("<I", b, 4)[0], 0x10, []
    for _ in range(n):
        out.append(r)
        r = struct.unpack_from("<I", b, r + 4)[0]
    return out + [r]
