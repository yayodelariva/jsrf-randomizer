#!/usr/bin/env python3
"""Street challenge names shown in the Start menu (default.xbe / quicksave XBE).

The XBE has a table at file offset TABLE: one row of 6 text pointers per level (level
goal, grind combo, air combo, tricks, score, route challenge), 14 rows in story order
(23 English rows in all, one per area-table entry: 22 = the Garage, write_row),
followed by the Japanese text's rows. Names like "Grind Combo x 10" are shared by
several levels, so a level gets new names by writing new strings into space taken by
Japanese strings and pointing only that level's row at them (English text elsewhere
is untouched; the Japanese language setting would show the English text there).

Rows are matched to stages by their challenge values (from the level's mission files).

Usage:
  challenge_names.py <xbe>                  list rows and their stage
  (library) rename(xbe_bytes, stage, values) -> new xbe bytes
"""
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
from mission_extras import challenges

ROOT = os.path.dirname(TOOLS)
TABLE = 2172248
ROWS = 14
ROW = 24
FIELDS = ("goal", "grind", "air", "tricks", "score", "route")


class Text:
    def __init__(self, data):
        self.data = bytearray(data)
        self.sections = _sections(bytes(data))

    def va2off(self, va):
        for _, v, vs, raw, rs in self.sections:
            if v <= va < v + min(vs, rs):
                return raw + va - v
        return None

    def off2va(self, off):
        for _, v, vs, raw, rs in self.sections:
            if raw <= off < raw + min(vs, rs):
                return v + off - raw
        return None

    def string(self, va):
        o = self.va2off(va)
        if o is None:
            return None
        return bytes(self.data[o:self.data.index(b"\0", o)])

    def ptr(self, off):
        return struct.unpack_from("<I", self.data, off)[0]


def _sections(data):
    base = struct.unpack_from("<I", data, 0x104)[0]
    n, hdrs = struct.unpack_from("<II", data, 0x11C)
    out = []
    for i in range(n):
        off = hdrs - base + i * 0x38
        flags, va, vs, raw, rs, name_addr = struct.unpack_from("<IIIIII", data, off)
        nm = name_addr - base
        out.append((data[nm:data.index(b"\0", nm)].decode("latin-1"), va, vs, raw, rs))
    return out


def rows(t):
    out = []
    for r in range(ROWS):
        o = TABLE + ROW * r
        out.append({f: (o + 4 * k, t.ptr(o + 4 * k)) for k, f in enumerate(FIELDS)})
    return out


def parse_row(t, row):
    def num(f):
        s = t.string(row[f][1]) or b""
        digits = "".join(c for c in s.decode("latin-1") if c.isdigit())
        return int(digits) if digits else None
    return {"grind": num("grind"), "air": num("air"), "tricks": num("tricks"), "score": num("score")}


def stage_values(stage):
    from level_doc import MISSION_DIR, story_sets
    m = story_sets(stage)[0][0]
    data = open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read()
    return {k: v for k, (_, v) in challenges(data).items() if k != "special_score"}


def row_of_stage(t, stage):
    want = stage_values(stage)
    hits = [r for r, row in enumerate(rows(t)) if parse_row(t, row) == want]
    if len(hits) != 1:
        raise ValueError(f"stage {stage}: {len(hits)} name rows match its challenge values {want}")
    return hits[0]


def donor_slots(t):
    """(file offset, capacity) of strings only the Japanese rows use (non-ASCII text)."""
    english = {t.ptr(TABLE + 4 * k) for k in range(ROWS * 6)}
    slots, o = {}, TABLE + ROW * ROWS
    while True:
        va = t.ptr(o)
        s = t.string(va)
        if s is None or not s:
            if s is None:
                break
            o += 4
            continue
        if any(c >= 0x80 for c in s) and va not in english:
            slots[t.va2off(va)] = len(s) + 1
        o += 4
        if o > TABLE + 4096:
            break
    return sorted(slots.items())


def label(field, value):
    return {"grind": f"Grind Combo x {value}", "air": f"Air Combo x {value}",
            "tricks": f"{value} TRICKS", "score": f"{value}"}[field]


def slot_size(t, off):
    """Bytes available at a string: its text, its NUL and the zero padding after it."""
    k = t.data.index(b"\0", off)
    while k < len(t.data) and t.data[k] == 0:
        k += 1
    return k - off


def rename(data, stage, values, t=None, texts=None):
    """Point the stage's row at new names for the given challenge values.

    texts: explicit names per field ("goal", "grind", "air", "tricks", "score",
    "route"); they override the names made from values. A name is written in place
    when its old string is used by this row only and fits, else into a free slot.
    """
    t = t or Text(data)
    r = row_of_stage(t, stage)
    # "special_score" (stages 21 / 23: the 5th challenge is a 2nd score) is shown in the route field
    wanted = {("route" if f == "special_score" else f): label("score" if f == "special_score" else f, v)
              for f, v in values.items()}
    wanted.update(texts or {})
    return write_row(t, r, wanted), r


def write_row(t, r, wanted):
    """Point row r's fields at the texts in `wanted` ({field: text}); returns the XBE bytes.
    Row r may be past the 14 story rows: the English table has 23 rows (0-22, the area
    table's entries; 22 = the Garage, all its texts empty), the Japanese rows follow."""
    o = TABLE + ROW * r
    row = {f: (o + 4 * k, t.ptr(o + 4 * k)) for k, f in enumerate(FIELDS)}
    free = donor_slots(t)
    used = getattr(t, "used", set())
    existing = {}
    for rr in rows(t):  # reuse an identical English string when there is one
        for f in FIELDS:
            st = t.string(rr[f][1])
            if st:
                existing.setdefault(st, rr[f][1])
    all_ptrs = struct.unpack_from(f"<{len(t.data) // 4}I", t.data)
    for field, name in wanted.items():
        text = name.encode("latin-1") + b"\0"
        old_va = row[field][1]
        old_off = t.va2off(old_va)
        if old_off is not None and sum(1 for v in all_ptrs if v == old_va) == 1 \
                and slot_size(t, old_off) >= len(text):
            t.data[old_off:old_off + slot_size(t, old_off)] = text + b"\0" * (slot_size(t, old_off) - len(text))
            continue
        if text[:-1] in existing:
            struct.pack_into("<I", t.data, row[field][0], existing[text[:-1]])
            continue
        for off, cap in free:
            if off not in used and cap >= len(text):
                break
        else:
            raise ValueError("no free string space left for challenge names")
        used.add(off)
        t.data[off:off + len(text)] = text
        struct.pack_into("<I", t.data, row[field][0], t.off2va(off))
    t.used = used
    return bytes(t.data)


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    t = Text(open(argv[1], "rb").read())
    from level_doc import STAGES
    by_row = {}
    for st in sorted(STAGES):
        if st == 0:
            continue
        try:
            by_row[row_of_stage(t, st)] = st
        except Exception as e:
            print(f"stage {st}: {e}")
    for r, row in enumerate(rows(t)):
        names = [(t.string(row[f][1]) or b"").decode("latin-1") for f in FIELDS]
        print(f"row {r:2d} stage {by_row.get(r, '?')}: " + " | ".join(names))
    print(f"{len(donor_slots(t))} Japanese string slots available for new names")


if __name__ == "__main__":
    main(sys.argv)
