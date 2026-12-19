"""Draws and edits: people and traffic."""
import struct

from rando.settings import F_PEOPLE, F_TRAFFIC
from rando.rng import Rng, f32

PEOPLE_STAND = (6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 23, 24, 25, 30, 31)   # (rando.c people_stand: not 16-21, sitting)


def people_mix(seed, stage):
    """rando.c mission_people: a level's mix (dog, cat, pigeon, run, pigeon -> cat, -> dog, -> person, dog / cat -> person),
    the thresholds of one roll of 100."""
    r = Rng(seed, F_PEOPLE, 0x10000 + stage)
    dog = r.below(46)
    cat = dog + r.below(46)
    pig, run = r.below(31), r.below(76)
    p_cat = r.below(16)
    p_dog = p_cat + r.below(16)
    p_man = p_dog + r.below(16)
    back = r.below(61)
    return dog, cat, min(100, cat + pig), run, p_cat, p_dog, p_man, back


def people_apply(seed, opt, d, m):
    """rando.c mission_people (docs/people.md): the level's mix, then the +156 lists' records, stream (seed, F_PEOPLE, m * 16 + list)."""
    from mission_header import stage_of
    lo, cnt = struct.unpack_from("<2I", d, 156)
    if len(opt) <= F_PEOPLE or not opt[F_PEOPLE] or not cnt:
        return
    dog, cat, pig, run, p_cat, p_dog, p_man, back = people_mix(seed, stage_of(d))
    for k in range(cnt):
        e, n = struct.unpack_from("<2I", d, lo + 8 * k)
        r = Rng(seed, F_PEOPLE, m * 16 + k)
        person = lambda: (lambda v: v if v < 33 else v + 2)(r.below(37))
        def animal(e, is_cat):
            d[e] = (44 if is_cat else 40) + r.below(4)
            d[e + 1] = (38 if is_cat else 36) + r.below(2)
        while n and d[e] != 0xFF:
            roll, md, mo = r.below(100), d[e], d[e + 1]
            if md in (33, 34):
                if roll < p_cat:
                    animal(e, 1)
                elif roll < p_dog:
                    animal(e, 0)
                elif roll < p_man:
                    d[e] = person()
                    d[e + 1] = PEOPLE_STAND[r.below(15)]
                else:
                    d[e] = 33 + r.below(2)
            elif 40 <= md <= 47:
                if roll < back:
                    d[e] = person()
                    d[e + 1] = PEOPLE_STAND[r.below(15)]
                else:
                    animal(e, r.below(2))
            elif md < 39:
                walk = mo <= 5 or 26 <= mo <= 35
                if not walk and roll < dog:
                    animal(e, 0)
                elif not walk and roll < cat:
                    animal(e, 1)
                elif not walk and d[e + 3] == 1 and roll < pig:
                    d[e], d[e + 1] = 33 + r.below(2), 22
                else:
                    d[e] = person()
                    if 26 <= mo <= 29 and roll < run:
                        d[e + 1] = 32 + r.below(4)
            n -= 1
            e += 20


TRAFFIC_SPEED = (0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0)   # (rando.c traffic_speed)


def traffic_apply(seed, opt, d, m):
    """rando.c mission_traffic: each car (node 166) a type from the mission's own (sorted), key = its
    place among the cars; option 2 also each route's speeds times one factor (key 0x10000 + route)."""
    from traffic import cars
    if len(opt) <= F_TRAFFIC or not opt[F_TRAFFIC]:
        return
    cs = cars(d)
    pool = sorted(list(dict.fromkeys(t for *_, t in cs))[:16])   # (the first 16 types seen, as the C)
    for k, (o, route, speed, _, _) in enumerate(cs):
        struct.pack_into("<I", d, o + 32, pool[Rng(seed, F_TRAFFIC, k).below(len(pool))])
        if opt[F_TRAFFIC] == 2:
            struct.pack_into("<f", d, o + 24, f32(f32(speed) * TRAFFIC_SPEED[Rng(seed, F_TRAFFIC, 0x10000 + route).below(7)]))
