#!/usr/bin/env python3
"""Show a label under the quicksave mod's title on the main menu (quicksave XBE only).

The QS mod draws "Quicksave v7.B - by fuse and 7thAce" from one pointer in its code
(`mov dword [esp+0x18], <text>` at file offset TITLE_CODE). The label is written as
"<title>$n$n<label>" ($n = JSRF's line break; the label goes on the third line,
below the mod's "Normal saves" line) into space used only by Japanese help text
(the graffiti editor's colour-control help, file offset DONOR, 136 bytes + NUL, only
referenced from the Japanese help table) and the pointer is redirected to it.

Usage:
  menu_label.py <in.xbe> <out.xbe> "<label>"
  (library) label_xbe(data, label) -> new data
"""
import struct
import sys

from challenge_names import _sections

TITLE_CODE = 2288884          # c7 44 24 18 <imm32>: mov dword [esp+0x18], title
TITLE = b"Quicksave v7.B - by fuse and 7thAce"
DONOR = 1888632
DONOR_SIZE = 136              # text bytes available (+ NUL)


def label_xbe(data, label):
    data = bytearray(data)
    secs = _sections(bytes(data))

    def off2va(o):
        for _, v, vs, raw, rs in secs:
            if raw <= o < raw + min(vs, rs):
                return v + o - raw
        raise ValueError("offset not mapped")

    if data[TITLE_CODE:TITLE_CODE + 4] != b"\xc7\x44\x24\x18":
        raise ValueError("unexpected code at the title pointer: not the quicksave v7.B XBE?")
    title_va = struct.unpack_from("<I", data, TITLE_CODE + 4)[0]
    title_off = next(raw + title_va - v for _, v, vs, raw, rs in secs if v <= title_va < v + rs)
    if data[title_off:title_off + len(TITLE)] != TITLE:
        raise ValueError("title text not found where the code points")
    # two line breaks: the line right under the title is where the mod draws its save mode
    # ("Normal saves"), so one $n made the label overlap it (user, TC11)
    text = TITLE + b"$n$n" + label.encode("latin-1", "replace")
    if len(text) > DONOR_SIZE:
        raise ValueError(f"label too long (max {DONOR_SIZE - len(TITLE) - 4} characters)")
    data[DONOR:DONOR + DONOR_SIZE + 1] = text + b"\0" * (DONOR_SIZE + 1 - len(text))
    struct.pack_into("<I", data, TITLE_CODE + 4, off2va(DONOR))
    return bytes(data)


def main(argv):
    if len(argv) != 4:
        sys.exit(__doc__)
    open(argv[2], "wb").write(label_xbe(open(argv[1], "rb").read(), argv[3]))
    print(f"wrote {argv[2]}")


if __name__ == "__main__":
    main(sys.argv)
