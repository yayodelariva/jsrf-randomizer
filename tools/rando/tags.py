"""Draws and edits: the graffiti spots."""
import struct

from rando.settings import F_TAGS
from rando.rng import Rng
from rando.prep.tags import TAG_BARS, VAR_MARK
from rando.tables import tables
from rando.goals import hard


def tag_plan(seed, opt, lv, ch):
    """{own id: 0 / 1 (the group a Chapter 7 tag gets), 2 (new in Chapter 7) or None (left out)} of a tag level in
    chapter ch (rando.c tag_plan; TK1: the level's first chapter's draw in all of them, + more from Chapter 7)."""
    L = tables()["tag_levels"][lv]
    n = len(L["ids"])
    r = Rng(seed, F_TAGS, lv * 16 + min(int(m) for m, l in tables()["tag_set"].items() if l == lv) // 100)
    count = 1 + r.below(n)
    if opt[F_TAGS] == 3:   # ("One spot (test)": a single tag, the draw's first, one more from Chapter 7)
        count = 1
    ordr = list(range(n))
    r.shuffle(ordr)
    grp = [r.below(2) for _ in range(n)]
    size = {}
    for i, gid in enumerate(L["ids"]):   # 0 = the vanilla size, else a variant's class
        vs = sorted(L.get("var", {}).get(gid, []))
        k = r.below(1 + len(vs)) if vs else 0
        size[gid] = vs[k - 1] if k and opt[F_TAGS] == 2 else None
    bars = lambda chs: set() if hard(opt) else {i for (st, c), ids in TAG_BARS.items() if st == L["stage"] and c in chs for i in ids}   # (Difficulty Hard: in the pool, user 2026-11-21)
    barred = bars(range(7))
    for k in ordr:   # (the first `count` that may show: a barred tag's place goes to the next one)
        if L["ids"][k] in barred:
            grp[k] = None
        elif count > 0:
            count -= 1
        else:
            grp[k] = None
    if ch >= 7 and L["ng"] == 4:   # (the new ones)
        late = bars(range(7, 10))
        ordr = [k for k in range(n) if grp[k] is None and L["ids"][k] not in late]
        r = Rng(seed, F_TAGS, lv * 16 + 7)
        count = r.below(len(ordr) + 1)
        if opt[F_TAGS] == 3:
            count = int(bool(ordr))
        r.shuffle(ordr)
        for k in ordr[:count]:
            grp[k] = 2
    return {gid: grp[i] for i, gid in enumerate(L["ids"])}, size


def tag_apply(seed, opt, d, m):
    """rando.c mission_tags: the size variants out of the list, then (tags on) the chapter's
    draw: a drawn tag in its new group, at the picked size (its variant in its place)."""
    from mission_bin import GROUP_DIR
    lv = tables()["tag_set"].get(m)
    if lv is None:
        return
    L = tables()["tag_levels"][lv]
    table, ng = struct.unpack_from("<2I", d, GROUP_DIR)
    if ng != L["ng"]:
        return
    gs = [struct.unpack_from("<2I", d, table + 8 * k) for k in range(ng)]
    if not all(gs[k][0] == gs[0][0] + 12 * sum(n for _, n in gs[:k]) for k in range(ng)):
        return
    ents = [(k, bytearray(d[st + 12 * i:st + 12 * i + 12])) for k, (st, n) in enumerate(gs) for i in range(n)]
    present = {(struct.unpack_from("<I", e, 4)[0], struct.unpack_from("<I", e, 0)[0] & 0xFF)
               for k, e in ents if struct.unpack_from("<I", e, 0)[0] & VAR_MARK}
    on = bool(opt[F_TAGS])
    if not on and not present:
        return
    plan, size = tag_plan(seed, opt, lv, m // 100) if on else ({}, {})
    vgroup = {struct.unpack_from("<I", e, 4)[0]: k for k, e in ents
              if k + 1 < ng and not struct.unpack_from("<I", e, 0)[0] & VAR_MARK}
    newg = lambda k0, gid: 0 if ng == 2 else k0 if k0 < 2 and plan[gid] != 2 else plan[gid]
    out = []
    for k, e in ents:
        w0, gid = struct.unpack_from("<2I", e, 0)
        if k + 1 == ng:
            out.append((k, e))
        elif w0 & VAR_MARK:
            if on and plan.get(gid) is not None and size.get(gid) == (w0 & 0xFF) and gid in vgroup:
                struct.pack_into("<I", e, 0, 0)
                out.append((newg(vgroup[gid], gid), e))
        elif not on or gid not in plan:
            out.append((k, e))
        elif plan[gid] is not None and not (size.get(gid) is not None and (gid, size[gid]) in present):
            out.append((newg(k, gid), e))
    pos, total = gs[0][0], len(ents)
    for k in range(ng):
        mine = [e for g, e in out if g == k]
        struct.pack_into("<2I", d, table + 8 * k, pos, len(mine))
        for e in mine:
            d[pos:pos + 12] = e
            pos += 12
    d[pos:gs[0][0] + 12 * total] = bytes(gs[0][0] + 12 * total - pos)
