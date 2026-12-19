"""rando.c against this package: every vanilla file, a few settings."""
import ctypes
import os
import re
import sys

import chars
import exitshuffle
from mission_header import MISSION_DIR
from rando import settings
from rando.settings import (
    CODE_FEATS, DEFAULTS, FEATURES, F_ARCH, F_BOSSPOOL, F_DIFF, F_EXITS, F_MINIBOSS, F_STREAMER, F_TRAFFIC,
    F_XMUSIC, OPT_NAMES, PAGES, RD_OPTS, ROBOY_MS, ROOT, ROWS, TOOLS)
from rando.prep.clutch import CLUTCH_GOT, CLUTCH_TALK
from rando.prep.names import EVENT_DIR, JOIN_TALKS, SPEAKER_OF, SPEAKER_TABLE, TALK_DIR
from rando.tables import tables
from rando.battles import tagb_pick
from rando.characters import starter
from rando.talks import event_edit, talk_edit
from rando.colours import bb_variant, dat_apply, enemy_colour
from rando.stats import GARAGE_DISP, bin_apply, garage_bars
from rando.music import db_songs, garage_song, music_table
from rando.mission import apply, mission_file, testrun_table
from rando.native import Run, native

def c_source():
    """rando.c with its parts (rando/*.c) in their places."""
    d = os.path.join(TOOLS, "recolour")
    read = lambda f: open(os.path.join(d, f)).read()
    return re.sub(r'^#include "(rando/\w+\.c)".*$', lambda m: read(m[1]), read("rando.c"), flags=re.M)


def settings_diff():
    """The settings are written in both rando.c (the panel) and here (seeds, codes, spoilers): the tables that differ."""
    src = re.sub(r"/\*.*?\*/", "", c_source(), flags=re.S)
    def body(name):
        return re.search(rf"\b{name}(?:\[\w*\])+ = \{{(.*?)\}};", src, re.S)[1]
    def rows(text):
        return tuple(getattr(settings, w.strip()) for w in text.split(","))
    strings = lambda text: tuple(re.findall(r'"([^"]*)"', text))
    features = [w.strip() for w in re.search(r"enum \{ (F_STARTER.*?), F_COUNT \}", src, re.S)[1].split(",")]
    pages = {"pn_p4": 0, "pn_p3": 1, "pn_p0": 2, "pn_p2": 3, "pn_p1": 4}
    pairs = {"F_* numbers": ([getattr(settings, f) for f in features], list(range(len(FEATURES)))),
             "ROWS": (strings(body("opt_rows")), ROWS),
             "OPT_NAMES": (tuple(strings(v) for v in re.findall(r"\{([^{}]*)\}", body("opt_names"))), OPT_NAMES),
             "opt_count": ([int(v) for v in body("opt_count").split(",")], [len(v) for v in OPT_NAMES]),
             "DEFAULTS": (tuple(int(v) for v in re.search(r"define RANDO_DEFAULTS_LIST ([\d, ]+)", src)[1].split(",")), DEFAULTS),
             "CODE_FEATS": (rows(body("pn_feat")), tuple(CODE_FEATS)),
             "RD_OPTS": (int(re.search(r"define RD_OPTS (\d+)", src)[1]), RD_OPTS)}
    pairs.update({f"PAGES {PAGES[k][0]}": (rows(body(p)), tuple(PAGES[k][1])) for p, k in pages.items()})
    return [name for name, (c, py) in pairs.items() if c != py]


def variations():
    """The settings checked: the defaults, mixed ones, the defaults with one row changed."""
    def row(f, *values):
        return list(DEFAULTS[:f]) + list(values)
    return (list(DEFAULTS),
            [1, 1, 1, 0, 2, 2, 1, 1, 1, 0, 1, 0, 1, 0, 1, 1, 2, 0],
            [0, 1, 0, 0, 0, 0, 1, 0, 0, 1, 0, 1, 0, 1, 1, 0, 0],
            [1, 1, 0, 1, 1, 1, 1, 1, 1, 1, 1, 2, 2, 1, 1, 1, 1, 1],
            [0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 3, 0, 1, 0, 0, 2],
            [1, 1, 0, 1, 1, 1, 1, 1, 2, 1, 1, 1, 3, 1, 1, 1, 1, 1],
            row(F_TRAFFIC, 1),                                  # Random cars (the default: Cars + speeds since 2026-11-12)
            row(F_STREAMER, 1), row(F_XMUSIC, 0, 1),            # Streamer mode with / without Expanded music
            row(F_ARCH, 2) + list(DEFAULTS[F_ARCH + 1:]),       # Random per stat, 2026-11-20
            row(F_DIFF, 1),                                     # Hard, 2026-11-21: the challenge ranges, 99th Street's barred tags
            row(F_EXITS, 1), row(F_EXITS, 3),                   # Per chapter; Same levels, 2026-11-27
            row(F_BOSSPOOL, 1), row(F_MINIBOSS, 0))             # Shuffle, 2026-12-07; Vanilla (the default is Random), 2026-12-09


TALKS = [16, 17, 18, 19, 25, 31, 33, 42, 57, 58, 59, 112, 151, CLUTCH_TALK, CLUTCH_GOT]   # (42 / 57-59 / 112 / 151: the gangs')
TALK_MISSIONS = (100, 101, 110, 111, 120, 230, 250, 360, 675, 700, 796, 875)
EVENT_MISSIONS = (110, 111, 120, 121, 122, 196, 240, 243, 250, 296, 340, 370, 396, 480, 496, 510, 596, 661, 720, 725, 812, 875,
                  896, 898, 920, 925)   # (196: the opening; 250 ... 898: gang scenes; 122 / 370 / 661: SITE_CSCENE; 296 ... 925: NT4's)


class Comparison:
    """rando.c against the Python twin for one seed and settings: one method per kind of data, each result through same()."""

    def __init__(self, so, seed, opt):
        self.so, self.seed, self.opt, self.bad, self.total = so, seed, opt, 0, 0
        self.run = ctypes.byref(self.make_run(seed))

    def make_run(self, seed):
        return Run(1, seed, (ctypes.c_uint8 * RD_OPTS)(*self.opt))

    def same(self, c, python, what):
        self.total += 1
        if c != python:
            self.bad += 1
            print(f"{what} {self.opt}: C and Python differ", difference(c, python))

    def buffer(self, data, *args, fn, size=None):
        """data after the C function's edits."""
        size = size or len(data)
        buf = ctypes.create_string_buffer(data, size)
        fn(self.run, buf, *args)
        return buf.raw[:size]

    def number(self, name, *args):
        fn = getattr(self.so, name)
        fn.restype = ctypes.c_uint32
        return fn(self.run, *args)

    def numbers(self, name, n):
        out = (ctypes.c_int * n)()
        getattr(self.so, name)(self.run, out)
        return list(out)

    def missions(self):
        for path in sorted(os.listdir(MISSION_DIR)) + [f"mssn{f}.bin" for f in sorted(tables()["tagb_files"])]:
            if not (path.startswith("mssn") and path.endswith(".bin")) or (int(path[4:8]) >= 1000 and path[4:8] not in ROBOY_MS):
                continue
            m, data = int(path[4:8]), mission_file(path[4:8])
            self.same(self.buffer(data, m, fn=self.so.rando_apply), apply(self.seed, self.opt, data, m), path[:8])

    def talks(self):
        named = {e[0] for e in tables()["nt_talks"] if e[0] < 0x8000}
        for tid in list(JOIN_TALKS) + TALKS + sorted(named):
            raw = open(os.path.join(TALK_DIR, f"TE{tid:03d}.bin"), "rb").read().ljust(4096, b"\0")
            for m in TALK_MISSIONS:
                self.same(self.buffer(raw, tid, m, fn=self.so.rando_talk_edit, size=4096),
                          talk_edit(self.seed, self.opt, raw, tid, m), f"TE{tid:03d} {m}")

    def events(self):
        for name in sorted(os.listdir(EVENT_DIR)) if os.path.isdir(EVENT_DIR) else []:
            if not name.endswith(".dat"):
                continue
            raw = open(os.path.join(EVENT_DIR, name), "rb").read()
            if b"EventEditor" not in raw:
                continue
            cap = (len(raw) + 0xFFF) & ~0xFFF   # (the game's buffer: whole 4 KB pages; NT3 writes past the file's end)
            for m in EVENT_MISSIONS:
                self.same(self.buffer(raw, m, fn=self.so.rando_event_edit, size=cap),
                          event_edit(self.seed, self.opt, raw, m).ljust(cap, b"\0"), f"{name} {m}")

    def picks(self):
        """What isn't in a file: the starter, the Test Runs, the moved battles, the billboards, the music, the enemies' colours."""
        seed, opt = self.seed, self.opt
        self.same(self.number("rando_starter"), starter(seed), "starter")
        self.same(self.numbers("rando_testrun_table", 14), testrun_table(seed, opt), "Test Run table")
        for i, (b, em, ex, files, feat) in enumerate(tables()["tagb"]):   # tag / flag battles (rando_exit's pick)
            self.same(self.number("rando_tagb_file", i), files[tagb_pick(seed, b)], f"tag battle {b}")
        for i in range(4):
            self.same(self.number("rando_bb_variant", i), bb_variant(seed, i), f"billboard sheet {i}")
        self.same((self.numbers("rando_music_table", 17), self.number("rando_garage_song"), self.numbers("rando_db_songs", 3)),
                  (music_table(seed, opt), garage_song(seed, opt), db_songs(seed, opt)), "music")
        for k in (1, 10, 11):
            for row in range(8):
                self.same(self.number("rando_enemy_colour", k, row), enemy_colour(seed, k, row), f"enemy {k} colour {row}")

    def level_exits(self, seeds=20):
        """The fixed map, `seeds` seeds (Per chapter: every chapter)."""
        sl = exitshuffle.slots()
        mode = self.opt[F_EXITS] if len(self.opt) > F_EXITS else 0
        for sd in range(self.seed, self.seed + seeds):
            for ci in range(len(exitshuffle.CHAPTERS) if mode == 1 else 1):
                link = (ctypes.c_uint8 * 48)()
                self.so.rando_links(ctypes.byref(self.make_run(sd)), ci, link)
                m = exitshuffle.links(sd, mode, ci, sl)
                self.same(list(link)[:len(sl)], [m.get(i, 0xFF) for i in range(len(sl))],
                          f"level exits (seed {sd:08X}, chapter index {ci})")

    def characters(self):
        """The Garage's stat bars; each character's stats (.bin) and trail (.dat)."""
        gd = open(GARAGE_DISP, "rb").read()
        self.same(self.buffer(gd, fn=self.so.rando_garage_bars), garage_bars(self.seed, self.opt, gd), "Stage00.bin bars")
        for c, (f, _) in enumerate(chars.IDS):
            for ext, fn, twin in ((".bin", self.so.rando_bin_apply, bin_apply), (".dat", self.so.rando_dat_apply, dat_apply)):
                path = os.path.join(ROOT, "extracted", "Media", "Player", f + ext)
                if os.path.exists(path):
                    data = open(path, "rb").read()
                    self.same(self.buffer(data, c, fn=fn), twin(self.seed, self.opt, data, c), f + ext)

    def all(self):
        for part in (self.missions, self.talks, self.events, self.picks, self.level_exits, self.characters):
            part()
        sys.stdout.flush()
        return self.bad, self.total


def difference(c, python):
    if not isinstance(c, bytes):
        return f"{c} {python}"
    at = [i for i in range(len(python)) if c[i] != python[i]]
    return f"at {len(at)} bytes, first {at[:6]}"


_NATIVE = None   # the compiled rando.c, made once, before the processes split


def _compare(job):
    return Comparison(_NATIVE, *job).all()


def check(seed=0x1234ABCD):
    """Everything; returns the number of differences."""
    import multiprocessing

    import exitlogic
    from randomizer import xbe_dwords
    wrong = [f"settings: {name} differs between rando.c and rando/settings.py" for name in settings_diff()]
    if tuple(xbe_dwords(SPEAKER_TABLE, 24)) != SPEAKER_OF:
        wrong.append("SPEAKER_OF differs from the XBE's table")
    for line in wrong:
        print(line)
    global _NATIVE
    _NATIVE = native()
    tables()
    jobs = [(seed, list(opt)) for opt in variations()]
    with multiprocessing.get_context("fork").Pool(min(os.cpu_count() or 1, len(jobs))) as pool:   # (one settings combination a process)
        results = pool.map(_compare, jobs, 1)
    bad, total = len(wrong) + sum(b for b, _ in results), sum(n for _, n in results)
    changed = 0
    for p in os.listdir(MISSION_DIR):
        if p.startswith("mssn") and p.endswith(".bin") and int(p[4:8]) < 1000:
            data = mission_file(p[4:8])
            changed += apply(seed, DEFAULTS, data, int(p[4:8])) != data
    print(f"{total} runs, {bad} differences; default settings change {changed} missions")
    # (Level exits: can each seed's door map be played through? 200 seeds a mode; exitlogic.py for more)
    lb = exitlogic.run(200, seed, (1, 2, 3), quiet=True)
    print(f"Level exits seed checker: {'every seed playable' if not lb else f'{lb} unplayable'} (200 seeds x 3 modes)")
    return bad + lb
