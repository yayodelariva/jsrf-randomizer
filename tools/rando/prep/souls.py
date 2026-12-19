"""Build time: the generated soul spots, the souls' order and gates."""
import json
import os

from mission_header import MISSION_DIR
from rando.settings import ROOT, SOUL_POOL
from rando.rng import f32
from rando.missions import mission_ids


def soul_pool(stage, tp):
    """SOUL_POOL new soul spots of a stage (randomizer.new_soul_spots: reachable floors, 250
    apart and from the tape), from a fixed stream: the seed only picks among them in game.
    Cached in out/rando_soul_pool.json."""
    import random
    from randomizer import new_soul_spots
    path = os.path.join(ROOT, "out", "rando_soul_pool.json")
    try:
        cache = json.load(open(path))
    except (OSError, ValueError):
        cache = {}
    key = f"{stage}:{SOUL_POOL}"
    if key not in cache:
        cache[key] = [list(map(float, p)) for p in new_soul_spots(stage, SOUL_POOL, [tp] if tp else [],
                                                                   random.Random(0x5001 + stage))]
        json.dump(cache, open(path, "w"))
    return [tuple(f32(c) for c in p) for p in cache[key]]


def soul_order():
    """rando.c rd_soul_ids: every story mission's soul ids, the first chapter that has one first."""
    from mission_extras import souls
    out = []
    for m in mission_ids():
        for _, sid, *_ in souls(open(os.path.join(MISSION_DIR, f"mssn{m:04d}.bin"), "rb").read()):
            if sid < 255 and sid not in out:
                out.append(sid)
    return out


def soul_gates():
    """rando.c rd_ch_souls: per chapter the most souls a story gate (condition 29 [n]) up to it asks for."""
    from events import nodes
    gate = {}
    for m in mission_ids():
        try:
            ns = nodes(open(os.path.join(MISSION_DIR, f"mssn{m:04d}.bin"), "rb").read())
        except Exception:
            continue
        for n in ns:
            if n["block"] == 380 and n["type"] == 29:
                gate[m // 100] = max(gate.get(m // 100, 0), n["args"][0])
    return [max([v for c, v in gate.items() if c <= ch] or [0]) for ch in range(10)]


def chapter_flags():
    """[(chapter, signal)]: every bank 2 / 3 flag a Chapter 1-8 mission switches on and none
    switches off, with the first chapter that switches it on (rando.c chapter_start: Start chapter n
    applies those of chapters < n)."""
    from flag_deps import scan
    first, off = {}, set()
    for m, (_, sets) in scan().items():
        c = int(m[:2])
        if not 1 <= c <= 8:
            continue
        for f, how in sets.items():
            if f & 7 in (2, 3):
                if "+" in how:
                    first[f] = min(first.get(f, 9), c)
                if "-" in how:
                    off.add(f)
    out = sorted((c, f) for f, c in first.items() if f not in off)
    assert len(out) < 192
    return out
