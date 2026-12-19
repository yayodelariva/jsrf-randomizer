"""Draws: the setlists, the Death Ball and Garage songs."""
import os
import struct

from rando.settings import F_MUSIC, F_STREAMER, F_XMUSIC, ROOT
from rando.rng import Rng
from rando.missions import SET_04
from rando.prep.music import BGM_TABLE, CR_BGM, DB_SONGS, GARAGE_SONGS, MUSIC_VANILLA, XMUS, XMUS_CLEAN, XMUS_ID


def bgm_cr(b):
    return b - XMUS_ID not in XMUS_CLEAN if b >= XMUS_ID else b in CR_BGM


def streamer(opt):
    return len(opt) > F_STREAMER and opt[F_STREAMER]


def music_table(seed, opt):
    """rando.c rando_music_table (all expanded setlists installed)."""
    out = music_shuffle(seed, opt)
    if not streamer(opt):
        return out
    clean = [b for b in MUSIC_VANILLA + [SET_04] if not bgm_cr(b)]
    if len(opt) > F_XMUSIC and opt[F_XMUSIC]:
        clean += [XMUS_ID + k for k in range(len(XMUS)) if not bgm_cr(XMUS_ID + k)]
    if not clean:
        return out
    r = Rng(seed, F_MUSIC, 4)
    for i, b in enumerate(out):
        if bgm_cr(b):
            c = [x for x in clean if x not in out]
            out[i] = c[r.below(len(c))] if c else clean[r.below(len(clean))]
    return out


def music_shuffle(seed, opt):
    out = MUSIC_VANILLA + [SET_04]
    if opt[F_MUSIC] and len(opt) > F_XMUSIC and opt[F_XMUSIC]:
        pool = out + [XMUS_ID + k for k in range(len(XMUS))]
        Rng(seed, F_MUSIC, 3).shuffle(pool)
        return pool[:len(out)]
    if opt[F_MUSIC]:
        Rng(seed, F_MUSIC, 0).shuffle(out)
    return out


def db_songs(seed, opt):
    """rando.c rando_db_songs: races 1-3's songs, three different Garage songs, stream (seed, Music, 2)."""
    if not opt[F_MUSIC]:
        return list(DB_SONGS)
    r, out = Rng(seed, F_MUSIC, 2), []
    while len(out) < len(DB_SONGS):
        c = 0x1e + r.below(GARAGE_SONGS)
        if c not in out and not (streamer(opt) and bgm_cr(c)):
            out.append(c)
    return out


def garage_song(seed, opt=()):
    r = Rng(seed, F_MUSIC, 1)
    c = 0x1e + r.below(GARAGE_SONGS)
    while streamer(opt) and bgm_cr(c):   # (Streamer mode: draw again)
        c = 0x1e + r.below(GARAGE_SONGS)
    return c


def bgm_names():
    from xbe import Xbe
    x = Xbe(os.path.join(ROOT, "extracted", "default.xbe"))
    out = {}
    o = x.va2off(BGM_TABLE)
    while True:
        bid, p = struct.unpack_from("<iI", x.data, o)
        if bid < 0:
            out.update({XMUS_ID + k: f for k, (f, _) in enumerate(XMUS)})
            return out
        po = x.va2off(p)
        out[bid] = x.data[po:x.data.index(b"\0", po)].decode().split("\\")[-1][:-4]
        o += 8
