"""Edits for Level exits: the doors' arrows, auto-skates, the Tokyo Line door."""
import struct

from rando.settings import F_EXITS
from rando.tables import tables


def skates_apply(seed, opt, d, m):
    """rando.c mission_skates: with Level exits Same levels, where a story exit (Ch8 Garage -> 0812, Ch7 Sewage -> 0750)
    moved to another door of its level, that door's and its vanilla door's auto-skates follow (exitshuffle.skate_sites)."""
    import exitshuffle
    if not (len(opt) > F_EXITS and opt[F_EXITS]):
        return
    rows = [x for x in tables()["skates"] if x[0] == m]
    if not rows:
        return
    perm = exitshuffle.level_perm(seed) if opt[F_EXITS] == 3 else None
    for _, v, h, off, val in rows:   # (v = h = 0xFF: any Level exits but Vanilla, the gates going (gate_moves))
        if (v, h) == (0xFF, 0xFF) or (perm and perm[v] == h):
            struct.pack_into("<I", d, off, val)


_SLOT_KINDS = []


def slot_kinds():
    """exitshuffle.slot_kinds, once (rando.c rd_slot_kind)."""
    import exitshuffle
    if not _SLOT_KINDS:
        _SLOT_KINDS.append(exitshuffle.slot_kinds())
    return _SLOT_KINDS[0]


def tokyo_apply(seed, opt, d, m):
    """rando.c mission_tokyo (TL1): with Fixed map + Chapter 8 Custom, Ch8 Skyscraper's Tokyo Line push-back no longer
    cancels its exit (its out list emptied, as open_entrance): door_exit sends it along the door's map link."""
    import exitshuffle
    if not exitshuffle.tokyo_open(opt):
        return
    o = exitshuffle.tokyo_node(d, m)
    if o is not None:
        struct.pack_into("<I", d, o + 12, 0)


def guides_apply(seed, opt, d, m):
    """rando.c mission_guides: with Level exits Per chapter, a door's guide arrows name the level its link leads to when the link is
    open in this chapter, else no arrow (23); Fixed map / Same levels: every door with a link names it (open yet or not, user LE7)."""
    import exitshuffle
    if not (len(opt) > F_EXITS and opt[F_EXITS]):
        return
    ch = m // 100
    if ch not in exitshuffle.CHAPTERS:
        return
    rows = [(s, off, fl) for gm, s, off, fl in tables()["guides"] if gm == m]
    if not rows:
        return
    ci = exitshuffle.CHAPTERS.index(ch)
    link = exitshuffle.links(seed, opt[F_EXITS], ci)
    sl = exitshuffle.rando_map()["slots"]
    for s, off, fl in rows:
        q = link.get(s)
        kind = 23
        if q is not None and (opt[F_EXITS] >= 2 or (sl[s]["usable"] & sl[q]["usable"]) >> ci & 1):   # (one map: every linked door names it, LE8)
            kind = exitshuffle.GUIDE_KIND.get(sl[q]["stage"], 23)
            if kind != 23 and q in slot_kinds():   # (a door's own label: arrow and pause map)
                kind = slot_kinds()[q]
        if kind == 23:   # (a door holding a story exit into a level outside its chapter names it: Ch7 Sewage [26] -> FRZ, user 2026-12-20)
            for n, v, *_ in exitshuffle.rando_map()["stories"]:
                vp = sl[v]["vpair"]
                if n != ci or vp >= len(sl) or sl[vp]["usable"] >> ci & 1 \
                        or exitshuffle.story_door(seed, opt[F_EXITS], n, v) != s:
                    continue
                kind = exitshuffle.GUIDE_KIND.get(sl[vp]["stage"], 23)
                if kind != 23 and vp in slot_kinds():
                    kind = slot_kinds()[vp]
                break
        struct.pack_into("<I", d, off, (0 if kind == 23 else 12 + kind) if fl else kind)   # (fl: a pause-map label)
