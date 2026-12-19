#!/usr/bin/env python3
"""Build a modified Xbox ISO from an existing one.

The source image is copied unchanged; added or replaced files and freshly built
directory tables are appended after it, and the volume descriptor is pointed at
the new root. Files can therefore grow, and new files/folders can be added.

Usage:
  xiso_build.py <src_iso> <out_iso> <iso_path>=<local_path> ...

A local file replaces/adds that file; a local directory is added recursively
under iso_path (e.g. QS=JSRFQS/QS). Paths use '/' and are case-insensitive.
"""
import os
import shutil
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xiso import SECTOR, MAGIC, entries

ATTR_DIR = 0x10
ATTR_FILE = 0x20


def sectors(n):
    return -(-n // SECTOR)


class Node:
    def __init__(self, name, is_dir, start=0, size=0, local=None):
        self.name, self.is_dir, self.start, self.size, self.local = name, is_dir, start, size, local
        self.children = {}  # upper-case name -> Node

    def child(self, name, is_dir):
        key = name.upper()
        node = self.children.get(key)
        if node is None or node.is_dir != is_dir:
            node = self.children[key] = Node(name, is_dir)
        return node


def add_path(root, iso_path, **kw):
    parts = [p for p in iso_path.split("/") if p]
    node = root
    for p in parts[:-1]:
        node = node.child(p, True)
    leaf = node.child(parts[-1], kw.pop("is_dir", False))
    for k, v in kw.items():
        setattr(leaf, k, v)
    return leaf


def add_local(root, iso_path, local):
    if os.path.isdir(local):
        add_path(root, iso_path, is_dir=True)
        for name in sorted(os.listdir(local)):
            add_local(root, f"{iso_path}/{name}", os.path.join(local, name))
    else:
        add_path(root, iso_path, local=local, size=os.path.getsize(local), start=0)


def dir_table(node):
    """Serialize a directory as an XDVDFS binary search tree."""
    kids = sorted(node.children.values(), key=lambda n: n.name.upper().encode("latin-1"))
    if not kids:
        return b"\xff" * SECTOR
    # entry layout: in-order of a balanced tree, each entry 4-byte aligned and not crossing sectors
    order = []

    def build(lo, hi):
        if lo >= hi:
            return None
        mid = (lo + hi) // 2
        order.append(mid)
        return (mid, build(lo, mid), build(mid + 1, hi))

    tree = build(0, len(kids))
    offsets, pos = {}, 0
    for i in order:
        length = (14 + len(kids[i].name) + 3) & ~3
        if pos // SECTOR != (pos + length - 1) // SECTOR:
            pos = sectors(pos) * SECTOR
        offsets[i] = pos
        pos += length
    out = bytearray(b"\xff" * (sectors(pos) * SECTOR))

    def emit(t):
        if t is None:
            return
        i, left, right = t
        k = kids[i]
        name = k.name.encode("latin-1")
        struct.pack_into("<HHIIBB", out, offsets[i],
                         offsets[left[0]] // 4 if left else 0,
                         offsets[right[0]] // 4 if right else 0,
                         k.start, k.size, ATTR_DIR if k.is_dir else ATTR_FILE, len(name))
        out[offsets[i] + 14:offsets[i] + 14 + len(name)] = name
        emit(left)
        emit(right)

    emit(tree)
    return bytes(out)


def main(argv):
    if len(argv) < 4:
        sys.exit(__doc__)
    src, dst, mods = argv[1], argv[2], argv[3:]

    root = Node("", True)
    with open(src, "rb") as f:
        base, items = entries(f)
        f.seek(base + 32 * SECTOR)
        volume = bytearray(f.read(SECTOR))
    if base:
        sys.exit("only trimmed XISO sources are supported")
    for path, start, size, is_dir in items:
        add_path(root, path, is_dir=is_dir, start=start, size=size)
    for mod in mods:
        iso_path, local = mod.split("=", 1)
        add_local(root, iso_path, local)

    shutil.copyfile(src, dst)
    with open(dst, "r+b") as out:
        out.seek(0, 2)
        end = out.tell()
        next_sector = sectors(end)
        out.write(b"\0" * (next_sector * SECTOR - end))

        def append(data):
            nonlocal next_sector
            start = next_sector
            out.seek(start * SECTOR)
            out.write(data + b"\0" * (sectors(len(data)) * SECTOR - len(data)))
            next_sector += max(1, sectors(len(data)))
            return start

        def place(node):
            """Write new files, then this directory (children first so their sectors are known)."""
            for k in node.children.values():
                if k.is_dir:
                    place(k)
                elif k.local:
                    with open(k.local, "rb") as lf:
                        data = lf.read()
                    k.size = len(data)
                    k.start = append(data) if data else 0
                    print(f"wrote {k.local} ({k.size} bytes)")
            table = dir_table(node)
            node.size = len(table)
            node.start = append(table)

        place(root)
        struct.pack_into("<II", volume, len(MAGIC), root.start, root.size)
        out.seek(32 * SECTOR)
        out.write(volume)
        out.truncate(next_sector * SECTOR)
    print(f"built {dst} ({next_sector * SECTOR} bytes)")


if __name__ == "__main__":
    main(sys.argv)
