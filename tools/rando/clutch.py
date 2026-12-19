"""Draws and edits: Chapter 7's Clutch hunt."""
import struct

from rando.settings import F_CLUTCH
from rando.rng import Rng
from rando.prep.clutch import CLUTCH, CLUTCH_GATE, CLUTCH_HUNT_MARK, CLUTCH_ROOM
from rando.tables import tables


def clutch_pick(seed):
    """rando.c mission_clutch: the pool index of the soul Clutch asks for."""
    return Rng(seed, F_CLUTCH, 0).below(len(tables()["clutch"]))


def clutch_soul(seed):
    return tables()["clutch"][clutch_pick(seed)]


def clutch_line(seed, banner=False):
    """TE123's second page (rando.c clutch_text): the soul and its area, two lines; banner: the levels' banner."""
    t, k = tables(), clutch_pick(seed)
    no, area = f"{t['clutch'][k] + 1:03d}", t["clutch_names"][t["clutch_lvl"][k]]
    if banner == 2:
        return t["clutch_radio"][t["clutch_lvl"][k]].replace(b"~~~", no.encode())
    if banner:
        return f"Find $c5default soul No. {no}$c1$nin $c5{area}$c1!$r$e$r".encode()
    return f"Go find default soul No. {no}$nin {area}.$r".encode()


def clutch_apply(seed, opt, d, m):
    """Condition 29 [CLUTCH_GATE] (block +380) -> condition 5 [0, the soul] (its bit in save +0x118, as condition 29
    counts) in CLUTCH's missions."""
    if len(opt) <= F_CLUTCH or not opt[F_CLUTCH]:
        return
    for mm, at, slot, kind in tables()["clutch_msg"]:   # (the banner / the radio: every language's text -> the slot)
        if mm != m:
            continue
        off, n = struct.unpack_from("<2I", d, 388 if kind == 0 else 372)
        for i in range(n):
            q = off + 84 * i
            if struct.unpack_from("<i", d, q + 16)[0] == (192 if kind == 0 else 191) and struct.unpack_from("<I", d, q + 24)[0] == at and slot + CLUTCH_ROOM <= len(d):
                txt = clutch_line(seed, 1 + kind)
                d[slot:slot + len(txt) + 1] = txt + b"\0"
                struct.pack_into("<7I", d, q + 20, *([slot] * 7))
    for h in tables()["chunt"]:   # (the hunt's soul checks)
        if h["mission"] != m:
            continue
        k = clutch_pick(seed)
        sid, slv = tables()["clutch"][k], tables()["clutch_slv"][k]
        off, n = struct.unpack_from("<2I", d, 380)
        for i in range(n):
            q = off + 84 * i
            if struct.unpack_from("<i", d, q + 16)[0] != 5 or struct.unpack_from("<I", d, q + 28)[0] != CLUTCH_HUNT_MARK:
                continue
            rec = struct.unpack_from("<I", d, q + 32)[0]
            if rec >= len(h["ids"]) or h["ids"][rec] >= 255:
                continue
            b, nb = struct.unpack_from("<2I", d, q + 8)
            if nb != 3:
                continue
            one = h["ids"][rec] == sid
            struct.pack_into("<I", d, q + 24, h["ids"][rec])
            struct.pack_into("<2I", d, b + 4, h["one"] if one else h["close"] if h["level"] == slv else h["far"],
                             h["got"] if one else struct.unpack_from("<I", d, b)[0])
    # (the Graffiti Wars round's edits (the hiding cycle's timers inert, 0700's hand-in exit to the round) are gone, user
    # 2026-12-05: after the hand-in, vanilla's chase)
    if m not in CLUTCH:
        return
    off, n = struct.unpack_from("<2I", d, 380)
    sid = clutch_soul(seed)
    for i in range(n):
        q = off + 84 * i
        if struct.unpack_from("<2i", d, q + 16) == (29, CLUTCH_GATE):
            struct.pack_into("<3i", d, q + 16, 5, 0, sid)
