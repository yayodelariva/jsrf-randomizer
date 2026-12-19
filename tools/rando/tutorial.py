"""Draws and edits: the Garage tutorial."""
import struct

from rando.settings import F_TUTORIAL
from rando.rng import Rng
from rando.prep.tutorial import TUTORIAL_M
from rando.tables import tables


def tutorial_pick(seed):
    """rando.c rando_tutorial_pick: 0 = vanilla 0101, n = lesson 3400 + n (TUTORIAL_LESSONS[n - 1])."""
    return Rng(seed, F_TUTORIAL, 1).below(13)


def tutorial_values(seed):
    r = Rng(seed, F_TUTORIAL, 0)
    v = []
    for o, kind, lo, hi, more in tables()["tut_steps"]:
        x = lo + r.below(hi - lo + 1)
        if more and v and x <= v[-1]:
            x = v[-1] + 1
        v.append(x)
    return v


def tutorial_text(tmpl, v):
    """A Roboy line from its template: 1 [i] = value i; 2 [i], <text> 3, <text> 3 = the first when value i is 1, else the second."""
    out, k = bytearray(), 0
    while k < len(tmpl):
        if tmpl[k] == 1:
            out += str(v[tmpl[k + 1]]).encode()
            k += 2
        elif tmpl[k] == 2:
            one = v[tmpl[k + 1]] == 1
            k += 2
            for part in range(2):
                e = tmpl.index(3, k)
                if one == (part == 0):
                    out += tmpl[k:e]
                k = e + 1
        else:
            out.append(tmpl[k])
            k += 1
    return out


def tutorial_apply(seed, opt, d, m):
    """rando.c mission_tutorial: the steps' amounts and Roboy's lines."""
    if m != int(TUTORIAL_M) or not opt[F_TUTORIAL]:
        return
    t, v = tables(), tutorial_values(seed)
    for (o, kind, *_), x in zip(t["tut_steps"], v):
        if kind == 0:
            struct.pack_into("<f", d, o, float(x))
        else:
            struct.pack_into("<i", d, o, x - 1 if kind == 2 else x)
    for slot, room, tmpl in t["tut_texts"]:
        out = tutorial_text(tmpl, v)[:room - 1]
        d[slot:slot + len(out) + 1] = out + b"\0"
