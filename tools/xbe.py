#!/usr/bin/env python3
"""Minimal XBE section parser with file-offset <-> virtual-address mapping.

Usage:
  xbe.py sections <xbe>
  xbe.py va2off   <xbe> <va_hex>
  xbe.py off2va   <xbe> <off_hex>
  xbe.py xrefs    <xbe> <va_hex>    find 32-bit little-endian references to a VA
"""
import struct
import sys


class Xbe:
    def __init__(self, path):
        with open(path, "rb") as f:
            self.data = f.read()
        d = self.data
        if d[:4] != b"XBEH":
            raise ValueError("not an XBE")
        self.base = struct.unpack_from("<I", d, 0x104)[0]
        num_sections, section_headers = struct.unpack_from("<II", d, 0x11C)
        self.sections = []
        for i in range(num_sections):
            off = section_headers - self.base + i * 0x38
            flags, va, vsize, raw, rsize, name_addr = struct.unpack_from("<IIIIII", d, off)
            name_off = name_addr - self.base
            name = d[name_off:d.index(b"\0", name_off)].decode("latin-1")
            self.sections.append((name, va, vsize, raw, rsize))

    def va2off(self, va):
        for name, sva, vsize, raw, rsize in self.sections:
            if sva <= va < sva + rsize:
                return raw + va - sva
        if self.base <= va < self.base + 0x1000:
            return va - self.base
        return None

    def off2va(self, off):
        for name, sva, vsize, raw, rsize in self.sections:
            if raw <= off < raw + rsize:
                return sva + off - raw
        return None

    def section_of(self, off):
        for name, sva, vsize, raw, rsize in self.sections:
            if raw <= off < raw + rsize:
                return name
        return None


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__)
    x = Xbe(argv[2])
    cmd = argv[1]
    if cmd == "sections":
        print(f"base 0x{x.base:08X}")
        for name, va, vsize, raw, rsize in x.sections:
            print(f"{name:12} va 0x{va:08X} vsize 0x{vsize:07X} raw 0x{raw:07X} rsize 0x{rsize:07X}")
    elif cmd == "va2off":
        print(hex(x.va2off(int(argv[3], 16))))
    elif cmd == "off2va":
        print(hex(x.off2va(int(argv[3], 16))))
    elif cmd == "xrefs":
        needle = struct.pack("<I", int(argv[3], 16))
        pos = x.data.find(needle)
        while pos != -1:
            va = x.off2va(pos)
            print(f"off 0x{pos:07X} va 0x{va or 0:08X} {x.section_of(pos)}")
            pos = x.data.find(needle, pos + 1)


if __name__ == "__main__":
    main(sys.argv)
