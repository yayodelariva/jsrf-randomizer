"""Build time: the Garage tutorial's steps and lessons."""
import struct


def tutorial_prep(t, read):
    """mssn0101 (the Garage tutorial): every Roboy text the steps change in a slot of its own
    (the vanilla text, room for the longest amounts), the steps' reset fix (randomizer.py); the
    steps (offset, kind, lo, hi, more) and the texts' templates for the C."""
    from events import ON, append, nodes, write_list
    from randomizer import RESET_SIGNAL, TUTORIAL, TUTORIAL_STEPS, TUTORIAL_TEXTS, archetypes
    data = bytearray(t["rooms"].get(TUTORIAL) or read(TUTORIAL))
    ns = {(n["block"], n["index"]): n for n in nodes(data)}
    cap = min(st["cans"][0] for _, _, st in archetypes())
    steps, names = [], list(TUTORIAL_STEPS)
    for name, (idx, kind, vanilla, (lo, hi)) in TUTORIAL_STEPS.items():
        n = ns[(380, idx)]
        if name == "cans":
            hi = min(hi, cap)
        if kind == "float":
            assert n["type"] == 34 and struct.unpack_from("<f", data, n["offset"] + 28)[0] == vanilla
            steps.append((n["offset"] + 28, 0, lo, hi, 0))
        elif kind == "tags":
            assert n["type"] == 7 and n["args"][1] == vanilla
            steps.append((n["offset"] + 24, 1, lo, hi, 0))
        else:
            assert n["type"] == 34 and n["args"][1] == 3 and n["args"][2] == 0
            steps.append((n["offset"] + 28, 2, lo, hi, 0))
        if name == "jump_2":
            steps[-1] = steps[-1][:4] + (1,)
    units = {"jump_1": ("time", "times"), "grind_1": ("second", "seconds"), "grind_2": ("second", "seconds"),
             "tags": ("tag", "tags"), "boosts": ("time", "times")}
    def token(field):
        if field in names:
            return bytes([1, names.index(field)])
        if field == "dashes":
            return bytes([2, names.index("boosts")]) + b"Dash\x03Dashes\x03"
        one, many = units[field[:-2]]
        return bytes([2, names.index(field[:-2])]) + one.encode() + b"\x03" + many.encode() + b"\x03"
    def tokens(new):
        out, k = b"", 0
        while k < len(new):
            if new[k] == "{":
                e = new.index("}", k)
                out += token(new[k + 1:e])
                k = e + 1
            else:
                out += new[k].encode("latin-1")
                k += 1
        return out
    texts = []
    for idx, reps in TUTORIAL_TEXTS.items():
        n = ns[(388, idx)]
        ptr = struct.unpack_from("<I", data, n["offset"] + 24)[0]
        van = bytes(data[ptr:data.index(b"\0", ptr)])
        tmpl = van
        for old, new in reps:
            o = old.encode("latin-1")
            assert o in tmpl, (idx, old)
            tmpl = tmpl.replace(o, tokens(new))
        room = len(tmpl) + 16
        slot = append(data, van.ljust(room, b"\0"))
        struct.pack_into("<I", data, n["offset"] + 24, slot)
        texts.append((slot, room, tmpl))
    again = next(n for n in nodes(data) if n["block"] == 388 and n["type"] == 191 and
                 bytes(data[struct.unpack_from("<I", data, n["offset"] + 24)[0]:][:20]).startswith(b"Not bad."))
    write_list(data, again, "B", list(again["B"]) + [RESET_SIGNAL | ON])
    t["rooms"][TUTORIAL] = bytes(data)
    t["tut_steps"], t["tut_texts"], t["tut_names"] = steps, texts, names


TUTORIAL_M = "0101"
TUTORIAL_LESSONS = ("Knock over and tag a cop", "Sharp turn", "Wallride", "Pole grind", "Lock-on, Dash Attack",
                    "Shuffle, grind speed control", "Grind tricks", "No steps: scenes only", "Handplant",
                    "Jump off a pole grind", "Lock onto and tag a moving target", "Air tricks")
