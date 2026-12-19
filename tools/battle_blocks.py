"""What the battle tools share (tagbattle.py, vsmap.py, flagbattle.py, racebattle.py, deathball.py, gwbattle.py): reading a
mission file, copying one mission's tables into another, the AI routes' behaviour, the copied logic blocks, the exits."""
import os
import struct

from events import NODE, ON, append
from mission_header import MISSION_DIR

LOADS, EXITS, EXIT_SIZE = 52, 404, 68   # (the load requests, 32 bytes each; the exit records)
KEEP_388 = (78, 80, 86)              # the battle's +388 actions kept (character mode when tagged, reset; 86 the race timer counting: only the races have it, user IG109c: 0:00:00 all race)
OFF_380 = (1, 3, 6, 17, 18, 34)      # its own zones / street challenges (17 / 18: route challenges): off in the host
ROUTES, ROUTE_NODE = 220, 208        # AI routes: node +0xb0 = the AI's behaviour while in it
RACE_MODES, BATTLE_MODE = (3, 101), 5   # race / VS CPU; the tag battles' routes use 5


def read(m):
    return bytearray(open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read())


def take_table(d, src, header, size):
    """src's table `header` (offset, count; records of `size` bytes with no pointers) as d's."""
    o, n = struct.unpack_from("<2I", src, header)
    struct.pack_into("<2I", d, header, append(d, bytes(src[o:o + size * n])) if n else 0, n)
    return n


def take_lists(d, src, header, size):
    """src's table of lists `header` (each entry: offset, count of records of `size` bytes) as d's."""
    o, n = struct.unpack_from("<2I", src, header)
    lists = b""
    for k in range(n):
        lo, ln = struct.unpack_from("<2I", src, o + 8 * k)
        lists += struct.pack("<2I", append(d, bytes(src[lo:lo + size * ln])) if ln else 0, ln)
    struct.pack_into("<2I", d, header, append(d, lists) if n else 0, n)


def load_requests(d):
    """The mission's load requests: [(offset, kind, arg)]."""
    lo, lc = struct.unpack_from("<2I", d, LOADS)
    return [(lo + 32 * i, *struct.unpack_from("<2I", d, lo + 32 * i)) for i in range(lc)]


def music_node(ns):
    """The load list's music node: a no-op to overwrite others with (an unknown type would stop the list)."""
    return next((n for n in ns if n["block"] == 372 and n["type"] == 197), None)


def switch_off(d, n, music):
    """Load-list node n becomes a copy of the music node."""
    d[n["offset"]:n["offset"] + NODE] = d[music["offset"]:music["offset"] + NODE]


def retag_routes(d, to, frm=None):
    """Every +220 route node's AI behaviour (+0xb0, copied to the AI's +0x8dc) of a race (3) or a
    VS CPU (101) -> `to` (5 in the tag battles' routes: TB1c's rivals on race routes never
    sprayed back, user); a route with none of those nor `to` (all 0: Hikage 0726, the Rapid 99
    race) has its 0 nodes changed; `frm` = the values changed instead (flagbattle: the VS flag CPU's 99);
    returns the nodes changed."""
    o, c = struct.unpack_from("<2I", d, ROUTES)
    changed, given = 0, frm
    for r in range(c):
        sl, sc = struct.unpack_from("<2I", d, o + 16 * r)
        at = []
        for s in range(sc):
            grouped, so = struct.unpack_from("<2I", d, sl + 8 * s)
            if grouped:
                continue
            nl, nc = struct.unpack_from("<2I", d, so + 16)
            at += [nl + ROUTE_NODE * k + 0xb0 for k in range(nc)]
        modes = [struct.unpack_from("<I", d, a)[0] for a in at]
        frm = given
        if frm is None:
            frm = RACE_MODES if any(v in RACE_MODES or v == to for v in modes) else (0,)
        for a, v in zip(at, modes):
            if v in frm:
                struct.pack_into("<I", d, a, to)
                changed += 1
    return changed


def copy_block(dst, src, header, never):
    """src's node block `header`, whole, into dst (its A / B lists appended); returns the nodes."""
    off, cnt = struct.unpack_from("<2I", src, header)
    recs = []
    out = []
    for k in range(cnt):
        rec = bytearray(src[off + NODE * k:off + NODE * (k + 1)])
        a_off, a_n, b_off, b_n, typ = struct.unpack_from("<5i", rec, 0)
        A = list(struct.unpack_from(f"<{a_n}I", src, a_off)) if a_n else []
        B = list(struct.unpack_from(f"<{b_n}I", src, b_off)) if b_n else []
        off_ = (header == 380 and typ in OFF_380) or (header == 388 and typ != -1 and typ not in KEEP_388)
        if off_:
            A = [never | ON]
            B = []   # (args that point at the battle level's tables: an empty delay / a dead AND)
            struct.pack_into("<17i", rec, 16, 87 if header == 388 else 32, *([0] * 16))
        struct.pack_into("<2I", rec, 0, append(dst, struct.pack(f"<{len(A)}I", *A)) if A else 0, len(A))
        struct.pack_into("<2I", rec, 8, append(dst, struct.pack(f"<{len(B)}I", *B)) if B else 0, len(B))
        recs.append(bytes(rec))
        out.append((typ, off_))
    new = append(dst, b"".join(recs))
    struct.pack_into("<2I", dst, header, new, cnt)
    return out


def retarget(d, k, battle, as_):
    """Exit record k, which leads to the battle, leads to mission as_."""
    xo, _ = struct.unpack_from("<2I", d, EXITS)
    at = xo + EXIT_SIZE * int(k) + 4
    to = struct.unpack_from("<i", d, at)[0]
    assert to == int(battle), (k, to, battle)
    struct.pack_into("<i", d, at, int(as_))
