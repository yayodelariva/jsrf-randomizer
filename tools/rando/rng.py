"""Random numbers (rando.c rando_init / rando_next, line for line), hashes, floats."""
import struct

M = 0xFFFFFFFF


def fmix(h):
    h ^= h >> 16
    h = h * 0x85EBCA6B & M
    h ^= h >> 13
    h = h * 0xC2B2AE35 & M
    return h ^ h >> 16


class Rng:
    def __init__(self, seed, feature, key):
        self.s = fmix(fmix(seed ^ 0x52414E44) ^ (feature + 1) * 0x9E3779B1 & M) ^ (key + 1) * 0x7FEB352D & M

    def next(self):
        self.s = (self.s + 0x9E3779B9) & M
        return fmix(self.s)

    def below(self, n):
        return self.next() % n if n else 0

    def shuffle(self, a):
        for i in range(len(a) - 1, 0, -1):
            j = self.below(i + 1)
            a[i], a[j] = a[j], a[i]


FP_LEN = 900   # (rando.c rd_fps: the read hook checks the loader's mission id against the file)


def fnv1a(b):
    h = 0x811C9DC5
    for c in b:
        h = ((h ^ c) * 0x01000193) & M
    return h


def f32(v):
    return struct.unpack("<f", struct.pack("<f", v))[0]
