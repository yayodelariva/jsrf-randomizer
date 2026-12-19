#!/usr/bin/env python3
"""Add and remove graffiti tags in a JSRF mission (.dat + .bin), without moving existing bytes.

How the mission .bin finds its tags (see docs/graffiti_tags.md):
  header +68 -> group table (u32 list offset, u32 count per group; group count at +72)
  each group -> run of 12-byte tag list entries (u32 0, u32 own id, u32 tag object offset)
  tag object -> sub-markers, marker record (+ Graffiti Stop trigger), .dat index at +168
  header 0x21C: number of tags = number of .dat records

Removing a tag drops its list entry and .dat record and renumbers the rest; its old .bin
data stays in place, unreferenced. Adding a tag clones another tag's .dat record and .bin
data; the .bin copies are appended to the end of the file. The rebuilt tag list is
written in place when it fits, else appended too, and the group table is updated.

Library use (layout.py): add_tag(...), remove_tags(...).
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mission_bin import GROUP_DIR, LIST_ENTRY, OBJ_SIZE, SUB_SIZE, MARKER_SIZE, tag_groups, tag_list, tag_objects
from mission_dat import SPOT_COUNT_OFFSET

DAT_END = b"\xff\xff\xff\xff"


# ---------- .dat ----------

def dat_records(dat):
    """[(offset, size)] of the records; the trailer follows the last one."""
    recs, i = [], 0
    while i + 8 <= len(dat):
        sid, size = struct.unpack_from("<ii", dat, i)
        if sid == -1 or size <= 0:
            break
        recs.append((i, size))
        i += size
    return recs


def dat_rebuild(dat, records):
    """New .dat from a list of record byte strings (ids renumbered 0..N-1), keeping the trailer."""
    recs = dat_records(dat)
    tail = dat[recs[-1][0] + recs[-1][1]:]
    out = bytearray()
    for k, rec in enumerate(records):
        rec = bytearray(rec)
        struct.pack_into("<i", rec, 0, k)
        out += rec
    return bytes(out + tail)


# ---------- .bin ----------

def write_list(data, entries_by_group, capacity_offset, capacity):
    """Write the tag list (entries grouped) and point the group table at it.

    entries_by_group: [[(own id, tag object offset), ...] per group]. Written at
    capacity_offset if it fits in capacity entries, else appended to the end.
    """
    total = sum(len(g) for g in entries_by_group)
    if total <= capacity:
        base = capacity_offset
        struct.pack_into(f"<{capacity * 3}I", data, base, *([0] * capacity * 3))
    else:
        while len(data) % 4:
            data.append(0)
        base = len(data)
        data.extend(b"\0" * LIST_ENTRY * total)
    table, ngroups = struct.unpack_from("<2I", data, GROUP_DIR)
    if ngroups != len(entries_by_group):
        raise ValueError("group count changed")
    pos = base
    for g, entries in enumerate(entries_by_group):
        struct.pack_into("<2I", data, table + 8 * g, pos, len(entries))
        for gid, obj in entries:
            struct.pack_into("<3I", data, pos, 0, gid, obj)
            pos += LIST_ENTRY
    return base


def list_capacity(data):
    """(offset, entries) of the original contiguous tag list."""
    groups = tag_groups(data)
    return min(s for s, _ in groups), sum(n for _, n in groups)


def grouped_entries(data):
    groups = [[] for _ in tag_groups(data)]
    for g, _, gid, obj in tag_list(data):
        groups[g].append((gid, obj))
    return groups


def append_block(data, block):
    while len(data) % 4:
        data.append(0)
    off = len(data)
    data.extend(block)
    return off


def clone_object(data, src):
    """Append copies of a tag object, its sub-markers and marker record; return the new object offset."""
    o = src["offset"]
    subs = bytes(data[src["sub_offset"]:src["sub_offset"] + SUB_SIZE * src["sub_count"]])
    sub_off = append_block(data, subs)
    marker = append_block(data, bytes(data[src["marker"]:src["marker"] + MARKER_SIZE])) if src["marker"] else 0
    obj = bytearray(data[o:o + OBJ_SIZE])
    struct.pack_into("<I", obj, 156, sub_off)
    struct.pack_into("<3I", obj, 172, marker, 0, 0)  # never clone a Graffiti Stop trigger
    return append_block(data, obj)


def retype_tag(dat, bins, target, clone):
    """Turn tag `target` into a copy of tag `clone` without growing any file.

    The .dat record of target is replaced by clone's (id kept); in each .bin, clone's tag
    object, sub-markers and marker record are copied into target's existing storage
    (target must have at least as many sub-markers and a marker record if clone has one).
    target keeps its list entry, group and own id. Returns the new .dat bytes.
    """
    recs = dat_records(dat)
    records = [dat[o:o + s] for o, s in recs]
    records[target] = dat[recs[clone][0]:recs[clone][0] + recs[clone][1]]
    for m, data in bins.items():
        objs = list(tag_objects(data))
        t, c = objs[target], objs[clone]
        if c["sub_count"] > t["sub_count"] or (c["marker"] and not t["marker"]) or t["trigger_box"] or c["trigger_box"]:
            raise ValueError(f"tag {target} has no room for a copy of tag {clone}")
        data[t["sub_offset"]:t["sub_offset"] + SUB_SIZE * c["sub_count"]] = \
            data[c["sub_offset"]:c["sub_offset"] + SUB_SIZE * c["sub_count"]]
        if c["marker"]:
            data[t["marker"]:t["marker"] + MARKER_SIZE] = data[c["marker"]:c["marker"] + MARKER_SIZE]
        obj = bytearray(data[c["offset"]:c["offset"] + OBJ_SIZE])
        struct.pack_into("<I", obj, 156, t["sub_offset"])
        struct.pack_into("<I", obj, 168, target)
        struct.pack_into("<3I", obj, 172, t["marker"] if c["marker"] else 0, 0, 0)
        data[t["offset"]:t["offset"] + OBJ_SIZE] = obj
    return dat_rebuild(dat, records)


# ---------- operations on a whole mission set ----------

def add_tag(dat, bins, clone, group=None, gid=None, capacity=None):
    """Clone tag `clone` as a new last tag. bins: {mission: bytearray} (edited in place).

    Returns (new .dat bytes, new tag index, own id used).
    """
    recs = dat_records(dat)
    new_idx = len(recs)
    records = [dat[o:o + s] for o, s in recs] + [dat[recs[clone][0]:recs[clone][0] + recs[clone][1]]]
    used_gid = gid
    for m, data in bins.items():
        objs = list(tag_objects(data))
        if len(objs) != new_idx:
            raise ValueError(f"mssn{m}: .bin has {len(objs)} tags, .dat {new_idx}")
        src = objs[clone]
        g = src["group"] if group is None else group
        if used_gid is None:
            used_gid = max(o["gid"] for o in objs) + 1
        new_obj = clone_object(data, src)
        struct.pack_into("<I", data, new_obj + 168, new_idx)
        entries = grouped_entries(data)
        entries[g].append((used_gid, new_obj))
        cap_off, cap = capacity[m] if capacity else list_capacity(data)
        write_list(data, entries, cap_off, cap)
        struct.pack_into("<i", data, SPOT_COUNT_OFFSET, new_idx + 1)
    return dat_rebuild(dat, records), new_idx, used_gid


def set_groups(bins, groups, capacity=None):
    """Move tags (current index -> group) to another tag group; the list keeps its size."""
    for m, data in bins.items():
        objs = list(tag_objects(data))
        by_obj = {o["offset"]: o for o in objs}
        entries = grouped_entries(data)
        moving = []
        for g, grp in enumerate(entries):
            for gid, obj in list(grp):
                idx = by_obj[obj]["idx"]
                if idx in groups and groups[idx] != g:
                    if by_obj[obj]["trigger_box"]:
                        raise ValueError("the Graffiti Stop cannot change group")
                    grp.remove((gid, obj))
                    moving.append((groups[idx], gid, obj))
        for g, gid, obj in moving:
            if not 0 <= g < len(entries):
                raise ValueError(f"group {g} does not exist (0-{len(entries) - 1})")
            entries[g].append((gid, obj))
        cap_off, cap = capacity[m] if capacity else list_capacity(data)
        write_list(data, entries, cap_off, cap)


def remove_tags(dat, bins, indices, capacity=None):
    """Remove tags (current indices). Returns (new .dat bytes, {old index: new index})."""
    gone = set(indices)
    recs = dat_records(dat)
    keep = [k for k in range(len(recs)) if k not in gone]
    renumber = {old: new for new, old in enumerate(keep)}
    records = [dat[recs[k][0]:recs[k][0] + recs[k][1]] for k in keep]
    for m, data in bins.items():
        objs = list(tag_objects(data))
        if len(objs) != len(recs):
            raise ValueError(f"mssn{m}: .bin has {len(objs)} tags, .dat {len(recs)}")
        if any(objs[k]["trigger_box"] for k in gone):
            raise ValueError("the Graffiti Stop cannot be removed")
        by_obj = {o["offset"]: o for o in objs}
        cap_off, cap = capacity[m] if capacity else list_capacity(data)
        entries = [[(gid, obj) for gid, obj in grp if by_obj[obj]["idx"] not in gone]
                   for grp in grouped_entries(data)]
        for o in objs:
            if o["idx"] in renumber:
                struct.pack_into("<I", data, o["offset"] + 168, renumber[o["idx"]])
        write_list(data, entries, cap_off, cap)
        struct.pack_into("<i", data, SPOT_COUNT_OFFSET, len(keep))
    return dat_rebuild(dat, records), renumber
