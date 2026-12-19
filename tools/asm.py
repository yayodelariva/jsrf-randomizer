"""Small pieces of x86 code for the XBE patches: bytes with their addresses, calls, short jumps to labels, hooks."""
import struct

GAME_PTR, GAME_OBJECT = 0x22fce0, 0x128c0      # [GAME_PTR] = the game; its thiscalls (one argument, ret 4): object n,
SLOT_GET, SLOT_SET = 0x127e0, 0x127c0          # game slot n, (two arguments) game slot n = v
JE, JNE, JB, JAE, JA, JMP = 0x74, 0x75, 0x72, 0x73, 0x77, 0xEB   # short jumps


def rel(frm, to, size=5):
    """The displacement of a `size`-byte call / jump at frm to `to`."""
    return struct.pack("<i", to - (frm + size))


def jump(frm, to, size=5):
    """A hook: "jmp to" at frm over `size` bytes (the rest: nops)."""
    return b"\xe9" + rel(frm, to) + b"\x90" * (size - 5)


def u32(v):
    return struct.pack("<I", v)


class Asm:
    """Code being written at address va."""

    def __init__(self, va):
        self.va, self.code, self.waiting, self.labels = va, bytearray(), {}, {}

    @property
    def here(self):
        return self.va + len(self.code)

    def add(self, *parts):
        """Raw bytes, or hex text."""
        for p in parts:
            self.code += bytes.fromhex(p) if isinstance(p, str) else p

    def call(self, to):
        self.code += b"\xe8" + rel(self.here, to)

    def jmp(self, to):
        self.code += b"\xe9" + rel(self.here, to)

    def jcc(self, op, to):
        """A near conditional jump (op: the short form's opcode)."""
        self.code += bytes([0x0F, op + 0x10]) + rel(self.here, to, 6)

    def short(self, op, label):
        """A short jump to a label, before or after it."""
        self.code += bytes([op, 0])
        if label in self.labels:
            self.code[-1] = (self.labels[label] - len(self.code)) & 0xFF
        else:
            self.waiting.setdefault(label, []).append(len(self.code))

    def label(self, name):
        self.labels[name] = len(self.code)
        for j in self.waiting.pop(name, ()):
            self.code[j - 1] = len(self.code) - j

    def game(self, fn, n):
        """eax = fn(n) of the game (GAME_OBJECT, SLOT_GET)."""
        self.add(b"\x8b\x0d" + u32(GAME_PTR) + b"\x6a" + bytes([n]))   # mov ecx,[game_ptr]; push n
        self.call(fn)

    def slot_set(self):
        """Game slot eax = the value pushed."""
        self.add(b"\x50\x8b\x0d" + u32(GAME_PTR))                      # push eax; mov ecx,[game_ptr]
        self.call(SLOT_SET)

    def hook(self, va, orig):
        """The edit that sends `va` here: (va, the bytes there, a jump)."""
        return va, orig, jump(va, self.here, len(orig))
