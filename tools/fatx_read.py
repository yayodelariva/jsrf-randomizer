#!/usr/bin/env python3
"""Read a file from the E: (Data) partition of an Xbox hard disk image: xemu's qcow2 (uncompressed clusters) or a raw
image. Read-only.

Usage:
  fatx_read.py <image> 'TDATA\\5345000a\\CRASH.TXT' <out>   one file (the path from E:\\, backslashes)
  fatx_read.py <image> 'TDATA\\5345000a\\'                  list a folder

As a module: FatxImage(path).read('TDATA\\5345000a\\CRASH.TXT') -> bytes, or None if missing; .ls(path) -> entries.
tools/patcher/jsrfpatch.c has the same reader in C (the patcher's "Get logs" button).
"""
import struct
import sys

E_START = 0xABE80000                 # E: (Data) on a retail-layout disk
E_SIZE = 0x1312D6000


class FatxImage:
    def __init__(self, path):
        self.f = open(path, "rb")
        h = self._rd(0, 104)
        self.qcow = h[:4] == b"QFI\xfb"
        if self.qcow:
            cb = struct.unpack(">I", h[20:24])[0]
            l1n = struct.unpack(">I", h[36:40])[0]
            l1o = struct.unpack(">Q", h[40:48])[0]
            self.cs = 1 << cb
            self.l2n = self.cs // 8
            self.l1 = struct.unpack(">%dQ" % l1n, self._rd(l1o, 8 * l1n))
            self.l2cache = {}
        sb = self.vread(E_START, 0x1000)
        if sb[:4] != b"FATX":
            raise ValueError("no FATX E: partition at 0x%x (not an Xbox disk image?)" % E_START)
        spc = struct.unpack("<I", sb[8:12])[0]
        self.root = struct.unpack("<I", sb[12:16])[0]
        self.clus = spc * 512
        nclus = E_SIZE // self.clus
        self.fat32 = nclus >= 0xfff0
        fatsz = ((nclus + 1) * (4 if self.fat32 else 2) + 0xfff) & ~0xfff
        self.fat_off = E_START + 0x1000
        self.data_off = self.fat_off + fatsz

    def _rd(self, o, n):
        self.f.seek(o)
        return self.f.read(n)

    def vread(self, off, n):
        if not self.qcow:
            return self._rd(off, n)
        out = bytearray()
        while n:
            ci, co = off // self.cs, off % self.cs
            take = min(n, self.cs - co)
            e1 = self.l1[ci // self.l2n] & 0x00fffffffffffe00 if ci // self.l2n < len(self.l1) else 0
            data = None
            if e1:
                if e1 not in self.l2cache:
                    self.l2cache[e1] = self._rd(e1, self.cs)
                k = (ci % self.l2n) * 8
                e2 = struct.unpack(">Q", self.l2cache[e1][k:k + 8])[0]
                if e2 & (1 << 62):
                    raise ValueError("compressed qcow2 cluster")
                ho = e2 & 0x00fffffffffffe00
                if ho and not (e2 & 1):
                    data = self._rd(ho + co, take)
            out += data if data is not None else b"\0" * take
            off += take
            n -= take
        return bytes(out)

    def _next(self, c):
        e = 4 if self.fat32 else 2
        return struct.unpack("<I" if self.fat32 else "<H", self.vread(self.fat_off + c * e, e))[0]

    def _chain(self, c):
        out, end = [], 0xfffffff0 if self.fat32 else 0xfff0
        while 0 < c < end and len(out) < 100000:
            out.append(c)
            c = self._next(c)
        return out

    def _readc(self, c, n=None):
        b = b"".join(self.vread(self.data_off + (x - 1) * self.clus, self.clus) for x in self._chain(c))
        return b if n is None else b[:n]

    def _ls(self, c):
        d, r = self._readc(c), []
        for i in range(0, len(d), 64):
            nl = d[i]
            if nl in (0, 0xff):
                break
            if nl == 0xe5:
                continue
            fc, sz = struct.unpack("<II", d[i + 44:i + 52])
            r.append((d[i + 2:i + 2 + nl].decode("latin-1"), d[i + 1], fc, sz))
        return r

    def _dir(self, parts):
        cur = self.root
        for part in parts:
            ents = {e[0].lower(): e for e in self._ls(cur)}
            if part.lower() not in ents:
                return None
            cur = ents[part.lower()][2]
        return cur

    def ls(self, path):
        """[(name, attr, first cluster, size)] of the folder path ('TDATA\\5345000a'), or None"""
        c = self._dir([p for p in path.split("\\") if p])
        return None if c is None else self._ls(c)

    def read(self, path):
        parts = [p for p in path.split("\\") if p]
        c = self._dir(parts[:-1])
        if c is None:
            return None
        ents = {e[0].lower(): e for e in self._ls(c)}
        e = ents.get(parts[-1].lower())
        return None if e is None else self._readc(e[2], e[3])


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__)
    img = FatxImage(argv[1])
    if argv[2].endswith("\\") or len(argv) < 4:
        for name, attr, _, size in img.ls(argv[2]) or []:
            print(f"{size:10d}  {name}{'/' if attr & 0x10 else ''}")
        return
    data = img.read(argv[2])
    if data is None:
        sys.exit("not found: " + argv[2])
    open(argv[3], "wb").write(data)
    print("wrote", len(data), file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv)
