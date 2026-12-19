#!/usr/bin/env python3
"""Minimal read-only XDVDFS (Xbox ISO) reader.

Usage:
  xiso.py list    <iso>
  xiso.py extract <iso> <out_dir> [path_prefix ...]
  xiso.py replace <iso> <path_in_iso> <new_file>   (in place; new file must fit
                                                    in the old file's sectors)
"""
import os
import struct
import sys

SECTOR = 2048
MAGIC = b"MICROSOFT*XBOX*MEDIA"
# Game partition offsets: trimmed XISO, XGD1 redump, XGD2 redump, XGD3 redump
PARTITION_OFFSETS = (0, 0x18300000, 0xFD90000, 0x2080000)


def find_partition(f):
    for base in PARTITION_OFFSETS:
        f.seek(base + 32 * SECTOR)
        if f.read(len(MAGIC)) == MAGIC:
            return base
    raise ValueError("XDVDFS volume descriptor not found")


def walk(f, base, sector, size, prefix="", entry_offsets=None):
    """Yield (path, start_sector, size, is_dir) for every entry in a directory.

    If entry_offsets is a dict, it is filled with path -> absolute offset of the
    directory entry (its size field is at +8)."""
    if size == 0:
        return
    f.seek(base + sector * SECTOR)
    data = f.read(size)
    stack = [0]
    seen = set()
    while stack:
        off = stack.pop()
        if off in seen or off + 14 > len(data):
            continue
        seen.add(off)
        left, right, start, length, attr, nlen = struct.unpack_from("<HHIIBB", data, off)
        if left == 0xFFFF and right == 0xFFFF:
            continue
        name = data[off + 14:off + 14 + nlen].decode("latin-1")
        path = f"{prefix}/{name}" if prefix else name
        is_dir = bool(attr & 0x10)
        if entry_offsets is not None:
            entry_offsets[path] = base + sector * SECTOR + off
        yield path, start, length, is_dir
        if is_dir:
            yield from walk(f, base, start, length, path, entry_offsets)
        if left:
            stack.append(left * 4)
        if right:
            stack.append(right * 4)


def entries(f, entry_offsets=None):
    base = find_partition(f)
    f.seek(base + 32 * SECTOR + len(MAGIC))
    root_sector, root_size = struct.unpack("<II", f.read(8))
    return base, sorted(walk(f, base, root_sector, root_size, "", entry_offsets))


def replace(iso_path, target, new_path):
    with open(new_path, "rb") as nf:
        new = nf.read()
    with open(iso_path, "r+b") as f:
        offsets = {}
        base, items = entries(f, offsets)
        match = [i for i in items if i[0].lower() == target.lower() and not i[3]]
        if not match:
            sys.exit(f"{target} not found in ISO")
        path, start, length, _ = match[0]
        allocated = -(-length // SECTOR) * SECTOR
        if len(new) > allocated:
            sys.exit(f"{path}: new file is {len(new)} bytes but only {allocated} are allocated; "
                     "rebuild the ISO instead")
        f.seek(base + start * SECTOR)
        f.write(new + b"\0" * (allocated - len(new)))
        f.seek(offsets[path] + 8)
        f.write(struct.pack("<I", len(new)))
    print(f"replaced {path}: {length} -> {len(new)} bytes")


def main(argv):
    if len(argv) < 3 or argv[1] not in ("list", "extract", "replace"):
        sys.exit(__doc__)
    if argv[1] == "replace":
        replace(argv[2], argv[3], argv[4])
        return
    with open(argv[2], "rb") as f:
        base, items = entries(f)
        if argv[1] == "list":
            print(f"# partition offset 0x{base:X}")
            for path, start, length, is_dir in items:
                kind = "DIR " if is_dir else "FILE"
                print(f"{kind} {length:>11} 0x{base + start * SECTOR:010X}  {path}")
            return
        out_dir = argv[3]
        prefixes = argv[4:]
        for path, start, length, is_dir in items:
            if is_dir or (prefixes and not any(path.lower().startswith(p.lower()) for p in prefixes)):
                continue
            dest = os.path.join(out_dir, *path.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            f.seek(base + start * SECTOR)
            remaining = length
            with open(dest, "wb") as out:
                while remaining:
                    chunk = f.read(min(remaining, 1 << 20))
                    out.write(chunk)
                    remaining -= len(chunk)
            print(f"extracted {path} ({length} bytes)")


if __name__ == "__main__":
    main(sys.argv)
