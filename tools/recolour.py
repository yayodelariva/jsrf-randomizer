#!/usr/bin/env python3
"""In-game outfit recolour: the data table and the C core (to-do 27; tools/recolour/recolour.c).

The .rcl table lists every block (every stored level) of a character's body sheet that
covers a part's pixels, with the 16 pixels' part labels; the C core recolours those
blocks in place. Mip levels: a pixel's label is the label of the level-0 pixel at the
centre of the area it stands for.

Usage:
  recolour.py table <name> [out.rcl]     write the table (default out/<name>.rcl)
  recolour.py test <name>                compile the core natively, recolour the body sheet
                                         with test colours, compare with the Python
                                         reference (outfit_areas.recolour_parts); out/rcl_<name>.png
  recolour.py xbox                       compile the core for the Xbox (out/recolour_xbox.o)
  recolour.py blob <name>                engine v2: the tables appended to the character's .dat
                                         (prints sizes; out/<name>_v2.dat)
  recolour.py check2 [name ...]          engine v2, natively: the .dat + blob recoloured by
                                         outfit_apply2 == the offline build (outfit.py build)
  recolour.py menu <spec.json>           engine v2 in-game build: every character's .dat with its
                                         blob, the XBE with the core + a RAM colour table (24 x 16
                                         menu colours) preset from the spec: {"name": ..., "colours":
                                         {"Beat": {"Shirt": "ff2020"}}} (as outfit.py build) or
                                         "menu": true (MENU_COLOURS by position); "quicksave"
  recolour.py ingame <spec.json>         {"name": "OUTFIT2", "chars": {"Beat": {"7": "ff0000"}}} or
                                         "auto": {"top": "ff2020", "trousers": "2040ff"} (every character,
                                         its biggest part of each garment):
                                         the executable recolours the characters itself when it
                                         loads them (new section .outfit + 2 hooks); builds an ISO
"""
import ctypes
import os
import struct
import subprocess
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import outfit_areas  # noqa: E402
import outfit_model  # noqa: E402
from rando_stubs import rando_stub  # noqa: E402
from trails import PLAYER_DIR  # noqa: E402
from test_iso import base_xbe, layout_dir  # noqa: E402

SRC = os.path.join(TOOLS, "recolour", "recolour.c")
NONE = 255   # a pixel's label: its part, or none


def table(name, only=None, parts=None, labels=None, sheet=None):
    """(rcl bytes, parts, sheet offset in the .dat, sheet data length). only: a set of part
    indices, or a function of the parts list giving one: keep only the blocks over those
    parts (a build with fixed colours needs nothing else; the full table is ~400 KB per
    character)."""
    d = outfit_model.player_dat(name)
    if parts is None or labels is None or sheet is None:   # (else: outfit_areas.menu_parts' pieces,
        px, found, own_labels, groups = outfit_areas.outfit_parts(name)   # labels and sheet; the head's too)
        labels = own_labels if labels is None else labels
        sheet = sheet or outfit_areas.outfit_parts.sheet
        if parts is None:
            parts = [g for g in groups if g[2] >= outfit_areas.MAIN_PX]
    return rcl_table(name, d, outfit_model.sheet_offsets(d)[sheet - 1], parts, labels, only)


def rcl_table(name, d, b, parts, labels, only=None):
    """table(), of the sheet at d[b:]: the .dat need not be a character's."""
    owner = {k: g for g, grp in enumerate(parts) for k in grp[3]}
    _, size, block, lv = outfit_model.sheet_info(d, b)
    if len(parts) > 32:
        raise ValueError(f"{name}: {len(parts)} parts (the mip masks hold 32)")
    keep = only(parts) if callable(only) else only
    keep_mask = sum(1 << k for k in keep) if keep is not None else ~0
    layout = outfit_areas.level_layout(size, block, lv)
    entries, mips = [], []
    n0, off0, nb0 = layout[0]
    for by in range(nb0):   # level 0: every block with a part's pixels, with their labels
        for bx in range(nb0):
            labs = [owner.get(labels[(by * 4 + k // 4) * size + bx * 4 + k % 4], NONE) for k in range(16)]
            for part in sorted({v for v in labs if v != NONE and (keep_mask >> v) & 1}):
                pm = sum(1 << k for k, v in enumerate(labs) if v == part)
                entries.append(struct.pack("<IHBB", off0 + (by * nb0 + bx) * block, pm, part, 0))
    for (sn, soff, snb), (n, off, nb) in zip(layout, layout[1:]):
        # each smaller level's block over any part: rebuilt from the level above in game;
        # mask = the parts in the level-0 area under it
        step = size // n
        for by in range(nb):
            for bx in range(nb):
                y0, x0 = by * 4 * step, bx * 4 * step
                sub = max(1, step // 2)
                mask = 0
                for y in range(y0, min(size, y0 + 4 * step), sub):
                    for x in range(x0, min(size, x0 + 4 * step), sub):
                        g = owner.get(labels[y * size + x])
                        if g is not None:
                            mask |= 1 << g
                if mask & keep_mask:
                    mips.append(struct.pack("<3I2HI", off + (by * nb + bx) * block, soff, sn, bx, by, mask))
    head = b"RCL3" + struct.pack("<4I", len(parts), len(entries), block, len(mips))
    refs = b"".join(struct.pack("<4B", *grp[1], max(grp[1])) for grp in parts)
    total = sum(nb * nb * block for _, _, nb in layout)
    return head + refs + b"".join(entries) + b"".join(mips), parts, b, total


def native():
    lib = os.path.join(ROOT, "out", "recolour_native.so")
    subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", lib, SRC], check=True)
    so = ctypes.CDLL(lib)
    so.recolour.restype = ctypes.c_int
    return so


def test(name):
    from PIL import Image
    from trails import parse_rgb
    rcl, parts, b, total = table(name)
    d = outfit_model.player_dat(name)
    hdr = d[b:b + outfit_model.HEADER]
    _, size, block, lv = outfit_model.sheet_info(d, b)
    test_cols = ["ff0000", "0060ff", "00e000", "ffa000", "c000ff", "00e0e0", "ff00a0", "ffffff",
                 "804000", "a0ff40", "000080", "ff8080", "40a040", "ffff00", "8080ff"]
    want = {g: parse_rgb(test_cols[g % len(test_cols)]) for g in range(len(parts))}
    cols = (ctypes.c_uint32 * len(parts))(*[(r << 16 | g << 8 | bb) for r, g, bb in (want[k] for k in range(len(parts)))])
    buf = ctypes.create_string_buffer(bytes(d[b + outfit_model.HEADER:b + outfit_model.HEADER + total]), total)
    tab = ctypes.create_string_buffer(rcl, len(rcl))
    n = native().recolour(buf, tab, cols)
    out = buf.raw
    rt = outfit_model.decode(out[:size * size * block // 16], size, size, block)
    px, found, labels, groups = outfit_areas.outfit_parts(name)
    ref = outfit_areas.recolour_parts(px, labels, parts, want)
    err = [sum(abs(a - q) for a, q in zip(p1[:3], p2[:3])) for p1, p2 in zip(rt, ref)]
    print(f"{name}: table {len(rcl)} bytes, "
          f"{n} blocks recoloured; vs the reference: mean error {sum(err) / len(err):.1f}, "
          f"{sum(1 for e in err if e > 90)} of {len(err)} pixels off by more than 90")
    im = Image.new("RGBA", (size, size))
    im.putdata([tuple(int(v) for v in p) for p in rt])
    path = os.path.join(ROOT, "out", f"rcl_{name}.png")
    im.save(path)
    print("drawn:", path)
    return hdr


def xbox(defines=()):
    obj = os.path.join(ROOT, "out", "recolour_xbox.o")
    subprocess.run(["gcc", "-m32", "-O2", "-ffreestanding", "-fno-pic", "-fno-stack-protector",
                    "-fno-asynchronous-unwind-tables", "-mno-sse", "-mno-mmx", "-fno-builtin",
                    "-fno-tree-loop-distribute-patterns"] + [f"-D{d}" for d in defines] + ["-c", SRC, "-o", obj],
                   check=True)
    text = subprocess.run(["size", "-A", obj], capture_output=True, text=True).stdout
    print(text)
    return obj


NAMES = 0x1ee5f8                       # character index -> .dat name ([loader+0x260])
HOOKS = ((0x322f1, "8b8eec010000", 0x322f7),   # the two .dat loads: mov ecx / edx,[esi+0x1ec]
         (0x32f0c, "8b96ec010000", 0x32f12))   # right before call 0x31950 (process the file)
STUB, CODE = 0x30, 0x60                 # stub size; code offset in the section


def char_indices(xbe):
    """{.dat name (lower case): character index} from the XBE's name table."""
    from xbe import Xbe
    x = Xbe(xbe)
    out = {}
    for i in range(32):
        o = x.va2off(NAMES + 4 * i)
        p = struct.unpack_from("<I", x.data, o)[0]
        so = x.va2off(p)
        if so is None:
            break
        out[x.data[so:x.data.index(b"\0", so)].decode().lower()] = i
    return out


def link(va, fn="outfit_apply", symbols=False, defines=()):
    """The core linked at va: (flat bytes, address of fn) [+ {symbol: address}]. Code, constants,
    data and bss in one flat block (the saving part has globals and strings). defines: -D names."""
    obj = xbox(defines)
    elf = os.path.join(ROOT, "out", "recolour_xbox.elf")
    flat = os.path.join(ROOT, "out", "recolour_xbox.bin")
    script = os.path.join(ROOT, "out", "recolour_xbox.ld")
    open(script, "w").write(f"SECTIONS {{ . = {va:#x}; .text : {{ *(.text*) *(.rodata*) *(.data*) *(.bss*) *(COMMON) }}"
                            " /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) } }\n")
    subprocess.run(["ld", "-m", "elf_i386", "-T", script, "-e", fn, "-o", elf, obj], check=True)
    subprocess.run(["objcopy", "-O", "binary", "-j", ".text", elf, flat], check=True)
    nm = [l.split() for l in subprocess.run(["nm", "-n", elf], capture_output=True, text=True).stdout.splitlines()]
    syms = {l[2]: int(l[0], 16) for l in nm if len(l) == 3}
    code = open(flat, "rb").read()
    kinds = {l[2]: l[1] for l in (x.split() for x in subprocess.run(["nm", obj], capture_output=True, text=True).stdout.splitlines())
             if len(l) == 3}   # (the object's own types: the link script puts data in .text too, so the ELF says t for all)
    with open(os.path.join(ROOT, "out", "recolour_xbox.syms"), "w") as f:   # (the last link's map, "<address> <type> <name>"
        f.writelines(f"{l[0]} {kinds.get(l[2], l[1])} {l[2]}\n" for l in nm if len(l) == 3)   # + its end: rando_ingame.py
        f.write(f"{va + len(code):08x} - end\n")                          # build keeps it for crashread.py)
    return (code, syms[fn], syms) if symbols else (code, syms[fn])


MENU_SLOTS = 16   # menu colours per character in the RAM table (the most today: Gum, 10)
MENU_CODE = 0x900   # menu_build: stubs (STUB bytes each) before the code (0x780 full with the UR4 rail-query stub; 0x400 was 21 stubs: full at IG60d; 0x600 was 32: full with open_log at IG98; 0x700 full with open_log + the ground fire stub, LE8)
# (call site, its target, kind): saving (recolour.c "Saving and New Game"), all in the save
# menu fn_67b60 / fn_67a40 and the title menu fn_7bc90; the same bytes in the QS XBE
SAVE_HOOKS = ((0x67b14, 0x46a60, "read"),      # fn_67a40: the game reads JSRFDATA.SAV
              (0x67f15, 0x678d0, "save_slot"),  # encode slot k into the file buffer
              (0x67f1c, 0x678b0, "write"),      # write JSRFDATA.SAV
              (0x67fa4, 0x67940, "load_slot"),  # decode slot k
              (0x7c3ad, 0x39c70, "new_game"),   # New Game: right after the chapter is set
              (0x5bbb0, 0x5ba60, "frame"))      # every frame of a mission (gameplay and pause): outfit_frame


PAUSE_HOOK, PAUSE_INPUT = 0x78a54, 0x79740   # fn_78520's `jmp fn_79740` (the pause menu's input)
ROBOY_HOOK, ROBOY_INPUT = 0x75d97, 0x77000   # Roboy's menu update (fn_75a30): `jmp fn_77000` (its input)


def save_stub(kind, at, target, syms):
    """The stub replacing `call target` at a SAVE_HOOKS site (at = the stub's address)."""
    from xbe_patch import rel
    s = bytearray()
    def call(fn):
        s.extend(b"\xe8" + rel(at + len(s), fn))
    if kind == "read":         # stdcall (3 args): forward them, then outfit_read_file(ok)
        s += bytes.fromhex("ff74240c" * 3)               # push [esp+0xc] x 3
        call(target)
        s += b"\x60\x50"                                  # pushad; push eax
        call(syms["outfit_read_file"])
        s += bytes.fromhex("83c40461c20c00")             # add esp,4; popad; ret 0xc
    elif kind == "save_slot":  # thiscall (slot): outfit_save_slot(slot), then the game's
        s += bytes.fromhex("60ff742424")                 # pushad; push [esp+0x24]
        call(syms["outfit_save_slot"])
        s += bytes.fromhex("83c40461")                   # add esp,4; popad
        s += b"\xe9" + rel(at + len(s), target)          # jmp target
    elif kind == "write":      # thiscall (): the game's, then outfit_write_file(ok)
        call(target)
        s += b"\x60\x50"
        call(syms["outfit_write_file"])
        s += bytes.fromhex("83c40461c3")                 # add esp,4; popad; ret
    elif kind == "load_slot":  # thiscall (slot): the game's, then outfit_load_slot(slot, its result: 0 = loaded)
        s += bytes.fromhex("ff742404")                   # push [esp+4]
        call(target)
        s += bytes.fromhex("6050ff742428")               # pushad; push eax; push [esp+0x28]
        call(syms["outfit_load_slot"])
        s += bytes.fromhex("83c40861c20400")             # add esp,8; popad; ret 4
    elif kind == "frame":      # thiscall (): outfit_frame(), then the game's
        s += b"\x60"
        call(syms["outfit_frame"])
        s += b"\x61"
        s += b"\xe9" + rel(at + len(s), target)
    elif kind == "new_game":   # thiscall (): the game's, then outfit_new_game()
        call(target)
        s += b"\x60"
        call(syms["outfit_new_game"])
        s += b"\x61\xc3"                                  # popad; ret
    assert len(s) <= STUB, (kind, len(s))
    return bytes(s)


def blob(name):
    """Engine v2: the character's tables, as appended to its .dat (recolour.c "OTF1")."""
    d = outfit_model.player_dat(name)
    tabs = []
    for sheet, labels, pieces, pmap in outfit_areas.sheet_pieces(name):
        rcl, parts, b, total = table(name, parts=pieces, labels=labels, sheet=sheet)
        tid = struct.unpack_from("<I", d, b)[0]
        tabs.append((tid, rcl, bytes(x for m, mode in pmap for x in (m, mode)), len(pieces)))
    out = bytearray(b"OTF1" + struct.pack("<3I", 1, len(tabs), 0) + b"\0" * 16 * len(tabs))
    for t, (tid, rcl, pm, n) in enumerate(tabs):
        r = len(out)
        out += rcl
        m = len(out)
        out += pm
        while len(out) % 4:
            out.append(0)
        struct.pack_into("<4I", out, 16 + 16 * t, tid, r, m, n)
    return bytes(out)


def cached_blob(name):
    """blob(name), saved in out/cache (about 8 s a character; build time, user). The key covers everything it reads: the code
    that makes it and the character's own files. A new key replaces the character's old file."""
    import hashlib
    h = hashlib.sha256()
    for f in ("recolour.py", "outfit_areas.py", "outfit_model.py", "trails.py"):
        h.update(open(os.path.join(TOOLS, f), "rb").read())
    h.update(bytes(outfit_model.player_dat(name)))
    for ext in (".bin", ".dat"):
        p = os.path.join(PLAYER_DIR, name + ext)
        if os.path.exists(p):
            h.update(open(p, "rb").read())
    folder = os.path.join(ROOT, "out", "cache")
    path = os.path.join(folder, f"blob_{name}_{h.hexdigest()[:16]}.bin")
    if os.path.exists(path):
        return open(path, "rb").read()
    data = blob(name)
    os.makedirs(folder, exist_ok=True)
    for old in os.listdir(folder):
        if old.startswith(f"blob_{name}_"):
            os.remove(os.path.join(folder, old))
    open(path + ".tmp", "wb").write(data)
    os.replace(path + ".tmp", path)
    return data


ENEMY_FILES = {"Hayashi": 1, "Fire": 10, "Arm": 11}   # (their file index, XBE 0x1ec310; rando.c rando_enemy_dat)


def enemy_rows(file):
    """The picker's colour rows of ENEMIES[file], as outfit_picker.enemy_views shows them: their names."""
    import outfit_picker as P
    spec = P.ENEMIES[file][2]
    follow = P.enemy_follow(spec)
    return [e[0] for k, e in enumerate(spec) if follow[k] == k]


def enemy_blob(file):
    """The OTF1 tables of an enemy file: one sheet, parts = outfit_picker.ENEMIES. Map: (row, 0) a part, (its main part's row,
    16 + 50 x its share of the colour) a shade, 4th / 5th items there. Saved in out/cache, as cached_blob."""
    import hashlib
    import outfit_picker as P
    path = os.path.join(ROOT, "extracted", "Media", "Enemy", f"{file}.dat")
    d = open(path, "rb").read()
    h = hashlib.sha256(d)
    for f in ("recolour.py", "outfit_areas.py", "outfit_model.py", "outfit_picker.py", "trails.py"):
        h.update(open(os.path.join(TOOLS, f), "rb").read())
    folder = os.path.join(ROOT, "out", "cache")
    cached = os.path.join(folder, f"enemy_{file}_{h.hexdigest()[:16]}.bin")
    if os.path.exists(cached):
        return open(cached, "rb").read()
    title, spec, px, size, owner, main, ms, tid = P.enemy_data(file)
    from trails import items
    top = items(d, 0)
    b = items(d, top[0][0])[0][0]
    follow = P.enemy_follow(spec)
    rows = [k for k in range(len(spec)) if follow[k] == k]
    pieces = [[None, tuple(m), 0, [k], {}] for k, m in enumerate(main)]
    rcl, _, _, _ = rcl_table(file, d, b, pieces, owner)
    pm = bytearray()
    for k, e in enumerate(spec):
        if follow[k] == k:
            pm += bytes((rows.index(k), 0))
        else:
            share = e[4] if len(e) > 4 else min(P.SHADE_MAX, max(main[k]) / (max(main[follow[k]]) or 1))
            pm += bytes((rows.index(follow[k]), 16 + round(share * 50)))
    out = bytearray(b"OTF1" + struct.pack("<3I", 1, 1, 0) + b"\0" * 16)
    r = len(out)
    out += rcl
    m = len(out)
    out += pm
    while len(out) % 4:
        out.append(0)
    struct.pack_into("<4I", out, 16, tid, r, m, len(spec))
    os.makedirs(folder, exist_ok=True)
    for old in os.listdir(folder):
        if old.startswith(f"enemy_{file}_"):
            os.remove(os.path.join(folder, old))
    open(cached + ".tmp", "wb").write(out)
    os.replace(cached + ".tmp", cached)
    return bytes(out)


def enemy_dat(file):
    """The enemy's .dat with its blob appended (16-aligned after the last item)."""
    d = bytearray(open(os.path.join(ROOT, "extracted", "Media", "Enemy", f"{file}.dat"), "rb").read())
    while len(d) % 16:
        d.append(0)
    return bytes(d + enemy_blob(file))


def akumu_dat():
    """Media/Enemy/Akumu.dat (the boss) with the playable A.KU.MU's (TypeB) OTF1 tables appended (user 2026-12-01: "akumu
    (the boss) also getting its randomized texture"): its item 0 holds TypeB's two sheets byte for byte (0x58362a0e,
    0x58362a2f), so TypeB's tables recolour them; rando.c rando_enemy_dat applies TypeB's outfit (character 22) on load."""
    d = bytearray(open(os.path.join(ROOT, "extracted", "Media", "Enemy", "Akumu.dat"), "rb").read())
    while len(d) % 16:
        d.append(0)
    return bytes(d + cached_blob("TypeB"))


def dat_v2(name):
    """The character's .dat with its blob appended (16-aligned after the last item)."""
    d = bytearray(outfit_model.player_dat(name))
    while len(d) % 16:
        d.append(0)
    return bytes(d + cached_blob(name))


def menu_words(name, picks):
    """MENU_SLOTS u32 colours for picks ({menu name: rgb} or a list by position), 0xFFFFFFFF = vanilla."""
    words = [0xFFFFFFFF] * MENU_SLOTS
    if isinstance(picks, dict) and outfit_areas.TRAIL in picks:   # (slot 15: the trail, recolour.c TRAIL_SLOT)
        r, g, b = picks[outfit_areas.TRAIL]
        words[MENU_SLOTS - 1] = r << 16 | g << 8 | b
        picks = {k: v for k, v in picks.items() if k != outfit_areas.TRAIL}
    for m, (r, g, b) in outfit_areas.menu_rgb(name, picks).items():
        words[m] = r << 16 | g << 8 | b
    return words


def check2(names):
    """outfit_apply2 on the .dat + blob (natively) against the offline build's recolour."""
    so = native()
    so.outfit_apply2.restype = ctypes.c_int
    from trails import parse_rgb
    picks = [parse_rgb(c) for c in outfit_areas.MENU_COLOURS] + [(20, 20, 24)]   # (one near-black: contrast)
    bad = 0
    for name in names:
        v2 = dat_v2(name)
        buf = ctypes.create_string_buffer(v2, len(v2))
        menu = (ctypes.c_uint32 * MENU_SLOTS)(*menu_words(name, picks))
        n = so.outfit_apply2(buf, menu)
        got = buf.raw[:len(outfit_model.player_dat(name))]
        ref = bytearray(outfit_model.player_dat(name))   # the offline build's way (outfit.build)
        mr = outfit_areas.menu_rgb(name, picks)
        for sheet, jl, jp, pm in outfit_areas.sheet_pieces(name):
            jw = outfit_areas.piece_colours(pm, mr)
            rcl, rparts, b, total = table(name, parts=jp, labels=jl, sheet=sheet)
            cols = (ctypes.c_uint32 * len(rparts))(*[(jw[k][0] << 16 | jw[k][1] << 8 | jw[k][2]) if k in jw
                                                      else 0xFFFFFFFF for k in range(len(rparts))])
            sb = ctypes.create_string_buffer(bytes(ref[b + outfit_model.HEADER:b + outfit_model.HEADER + total]), total)
            so.recolour(sb, ctypes.create_string_buffer(rcl, len(rcl)), cols)
            ref[b + outfit_model.HEADER:b + outfit_model.HEADER + total] = sb.raw
        same = got == bytes(ref)
        bad += not same
        print(f"{name}: blob {len(v2) - len(outfit_model.player_dat(name))} bytes, {n} blocks, "
              f"{'same as offline' if same else 'DIFFERENT from offline'}")
    return bad


# the in-game randomizer's hooks (recolour/rando.c): (site, the bytes there, kind); kinds with
# esi pass it (the loader); the bytes at the site are moved into the stub, except at "new_game"
# (its call is re-made) and "pad" (the poll's epilogue + ret)
RANDO_HOOKS = ((0x3059d, "8b96a0010000", "mission"),          # fn_2f7f0: the mission .bin just read
               (0x7c3ef, "6a066a0de8c863f9ff", "new_game"),   # New Game: push 6; push 0xd; call game_slot_set (the starter)
               (0x65c73, "5f5e5d5b83c40c", "pad"),            # the pad poll's end (fn_659c0)
               (0x136c4, "8b869c7f0000", "draw"),             # the game update (the label's place)
               (0x13a32, "a16c1d2500", "frame"),               # fn_13930 before the present: the debug block when the draw was skipped (Now Loading)
               (0x3227e, "8b86ec010000", "player_bin"),       # the player's <name>.bin just read (before fn_31750)
               (0x32e94, "8b86ec010000", "player_bin"),       # another character's (type-2 load)
               (0x38973, "8b8b4c070000", "talk"),             # fn_38890 state 1: a talk event TE<id>.bin just read (ebx)
               (0x2ae5f, "8bbd50070000", "event"),            # the event loader's state 1: an event scene eNNN.dat just read (ebp)
               (0x738a3, "395e5c750e", "rank"),               # fn_73500, the Test Run results: after the rank compares (rd_rank)
               (0x53fb0, "568b742408", "exit"),               # fn_53fb0(k): an exit record taken (rando_exit: the battles' levels)
               (0x77899, "8968088b8ba4000000", "pause_chars"),# fn_777a0 mode 0: CHANGE CHARACTERS greyed (mov [eax+8],ebp) unless rd_pause_chars
               (0x78903, "2bc5740a48750e", "pause_list"),     # fn_78b50: mode 1 (a stop) builds the character list (fn_77ae0), mode 0 not; also mode 0 while rd_pause_chars (IG60e crashed without it)
               (0x778a2, "8969288b9358040000", "pause_save"), # fn_777a0 mode 0: SAVE greyed (mov [ecx+0x28],ebp) unless rd_pause_save
               (0x3a8e5, "7408b801000000", "seen"),           # fn_3a8c0 (cutscene seen?): je not_seen; mov eax,1 -> rd_skip_cut
               (0x364cb, "8b86d8010000", "stage_chunk"),      # fn_36280 (a stage loader) state 7: a chunk file read (esi; rando_stage_chunk: billboards)
               (0x366d8, "8b8ed8010000", "stage_chunk"),      # fn_36640, the levels' chunk loader (IG60h: 0x364cb saw no level): chunk +0x1dc read
               (0x2870f, "8b8e00070000", "enemy_dat"),        # fn_27f70: an enemy's .dat read into +0x700, not processed yet (rando_enemy_dat)
               (0x37c0a, "8b86e4150000", "stage_obj"),
               (0x35739, "8b9698160000", "stage_disp"),       # fn_33b70: Media\\Disp\\map\\stage<nn>.bin read + fixed up (fn_252e0) into +0x1698 (rando_stage_disp: the Garage's stat bars)        # fn_36f10 state 0x18: StgObj<a><b>.dat read into +0x15e4 (rando_stage_obj: 99th Street's fist sign, user IG67)
               (0x10c8c1, "c7877c04000004000000", "gw_count"),
               (0x8dd7a, "83bfbc000000037211", "stop_spray"),
               (0xed5ad, "8b8e90000000", "switch_done"),   # fn_ed570 (kind-22 Switch, vtable 0x1cef68 slot 2): its tag just fully sprayed (fn_c1d40 = 1), before the done flag 0x2000: rando_switch_done(esi) (FRZ devices' counter, RS4; MG2f-RS3b hooked 0xee91d, another object's state (table 0x21a900): never ran)   # fn_8d280, a tag fully sprayed: cmp [edi+0xbc],3; jb (a Graffiti Stop: no counter) -> rando_stop_spray(edi, ebx) first (Main goals: the stops' counter)   # fn_10c610 (the VS scoreboard) state 0, a story mission: mov [edi+0x47c],4 (the skaters it waits for) -> rd_gw_count (GW13: 2 in Clutch's round)        # fn_36f10 state 0x18: StgObj<a><b>.dat read into +0x15e4 (rando_stage_obj: 99th Street's fist sign, user IG67)
               # fn_25dd0 (a file's open): cmp byte [path],'D'; jne disc -> rando_zcache(path): the HDD cache copy (Z:) only
               # for the files our shipped cache tables list (user 2026-12-02: a tester's Cxbx cache held a foreign mssn0241.bin,
               # read instead of ours: 0241 '?', the fights goal never done; executable.md "Foreign cache files")
               (0x25df4, "807d00440f85de000000", "zcache"),
               # fn_a76e0 (a skater's controller update): its action bits +0x8c4 built, before mov eax,[esi+0x8d4]:
               # rando_action(esi) (a grinding player at a door gets A / the stick click: off the rail, user 2026-12-03 UR1)
               (0xa8168, "8b86d4080000", "action"),
               # fn_18920 (the rail query, thiscall, 9 args, ret 0x24; arg 1 = the skater +0x1e0): no rail for the player
               # while rd_norail (rando_action: after a grinding player is thrown off at a door, UR4)
               (0x18920, "81ec3c010000", "norail"),
               # fn_123e0 (the game's per-frame update, esi = the game object; the main loop calls it once a loop): before its
               # state switch (mov eax,[esi+0x40]; test eax,eax), rando_igt(esi): the IGT Timer's count (v0.8; the speedrun IGT
               # mod's site; the QS XBE patches the main loop's call 0x13b1f, not this function)
               (0x12418, "8b464085c0", "igt"),
               # fn_57de0 (the end list), end 249 taken on A / Start: rando_cut_skip() adds the skipped scene's rest to the timer
               (0x57e9d, "8d4c241453", "cut_skip"),
               # the radio box that stays on screen (vanilla bug, user 2026-12-14; vanilla.md "The stuck radio box"): node 191 /
               # 192 starting a message (ebp = the mission), before mov [ebp+0x264 / 0x280],edi; fn_4ceb0 (the mission's
               # clean-up, esi) before it closes its open boxes: rando.c rando_radio / rando_notice / rando_radio_end
               (0x5ad46, "89bd64020000", "radio"),
               (0x5addc, "89bd80020000", "notice"),
               (0x4d413, "39ae48020000", "radio_end"))
# (IG60c: rando.c wrote these bytes in game; .text is read-only [D] and it crashed, also through MmSetAddressProtect)


# the open log (a diagnostic, rando_ingame spec "open_log"): CreateFileA's entry (push ebp; mov ebp,esp;
# sub esp,0x20) -> rando_open, which opens through the trampoline after the stub's jump
OPEN_HOOK = (0x1455a3, "558bec83ec20", "open")
# + the load-failure log: fn_25dd0's failed start (inc [esi+0x180]; executable.md "When the disc error shows")
FAIL_HOOK = (0x25fcd, "ff8680010000", "load_fail")


AKUMU_LEASH_CMP, AKUMU_LEASH_CLAMP = 0xce835, 0xce85e   # (fn_ce770: the leash's compare; mov ecx / push 200.0 / add ecx)

# fixed byte edits in rando builds: (site, the bytes there, the new bytes)
RANDO_BYTES = (
    # the beaten Terror Drone (fn_e9e20, eax = the actor, ecx = the AI): the crash spot (0x2191e8) goes to the actor's
    # position (the drawn wreck) as vanilla; the collision (its grind rails) follows the AI's +0x14, left where it died
    # (user: "grindable but invisible"). Its y no longer moves here (user, 2026-11-18: grinding on the drone as it died
    # took the player down with the rails, to y -100000: a black screen until a retry): rando.c rando_drone_frame
    # sinks them once the player is clear (the call at 0xea706, RANDO_CALLS below)
    (0xe9e3b, "8b41048b15e891210083c04489108b15ec9121008950048b15f0912100895008",
     "8b15e8912100895044" "8b15ec912100895048909090" "8b15f091210089504c" "9090"),
)


# the graffiti stop's character page (pause mode 1; user: an unlocked character alone in its row / column was hard or
# impossible to reach, the cursor skipping every disabled space): each direction takes the next space, enabled or
# not (the handlers' first test `cmp [entry+8],0; jne take` -> jmp take); A on a disabled space (locked, or the
# current character) does nothing: PICK_SITE -> pick_stub
RANDO_BYTES += ((0x7939b, "75", "eb"),   # up (entry +0x18)
                (0x7947b, "75", "eb"),   # down (+0x1c)
                (0x795e9, "75", "eb"),   # left (+0x10)
                (0x79702, "75", "eb"))   # right (+0x14)
PICK_SITE = (0x78d27, "8b0de0fc2200", 0x78d2d, 0x78d98)   # fn_78cc0 page 1 (A): mov ecx,[game_ptr]; back; the return
# its draw: a sprite for every space (fn_115770: `jne make` -> jmp), and the draw loop's `cmp [edi],0; je next`
# -> cell_stub -> rando.c rando_char_cell (the cursor on an empty space: a dark silhouette; user, IG64)
RANDO_BYTES += ((0x115842, "75", "eb"),)
# the Manikins' particle set (user, IG110b: a white square over the Garage after the randomized tutorial; docs/particles.md):
# fn_27f70's enemy -> particle set table 0x1ec430 gives kind 23 (Manikin, Roboy's lessons) set 0 = ptcl01, the Garage's own
# stage set (14, 0): loading it found the set loaded (no count), unloading the Manikins freed it under the Garage, and the
# Garage's stale (14, 0) release (0x37370) then freed set 0 + the player set 6 after the next load: no player effects, the
# glare drawn as a white square. -1 (as Tower / LastStage): the Manikins use the stage's set, never load or free one
RANDO_BYTES += ((0x1ec48c, "00000000", "ffffffff"),)
# the flame chick's flame (user: her fire lags the game, IG81): fn_dae30 adds a particle (effect 0x46) every 2nd frame, a toggle at +0x6e8;
# now every 4th: spawn when the counter is 0 (je -> jne), counter = (counter + 1) & 3
RANDO_BYTES += ((0xdae3b, "746f", "756f"),
                (0xdaeac, "8b83e806000033d285c00f94c28993e8060000", "8b83e8060000" "40" "83e003" "8983e8060000" "909090"),)
FLAME_RATE_SITES = (0xdae3b, 0xdaeac)   # (left out by the test spec "flame_lab": rando.c flame_lab)
# TANK_BITS (user, 2026-10-31: more Noise Tanks, "max out every map"): the tanks' save field (1024 bits at save_state
# +0x2a1c) starts 256 bits earlier, at +0x29fc (the 256-bit block only the unused action 200 writes, read by nothing),
# and holds 1280 bits: tank_bit_set / tank_bit_test's limit 0x400 -> 0x500 and offset, tank_bits_count's offset and
# words 0x20 -> 0x28, the New Game clear (fn_3aed0) likewise. The save's size is unchanged (both inside +4..+0x350c)
RANDO_BYTES += ((0x3a556, "81f900040000", "81f900050000"),       # tank_bit_set: cmp ecx,0x500
                (0x3a563, "8d84901c2a0000", "8d8490fc290000"),   # lea eax,[eax+edx*4+0x29fc]
                (0x3a584, "3d00040000", "3d00050000"),           # tank_bit_test: cmp eax,0x500
                (0x3a59d, "85b4821c2a0000", "85b482fc290000"),   # test [edx+eax*4+0x29fc],esi
                (0x3a5c7, "8d991c2a0000", "8d99fc290000"),       # tank_bits_count: lea ebx,[ecx+0x29fc]
                (0x3a5cd, "c744241020000000", "c744241028000000"),   # 0x28 words
                (0x3b2f9, "8dbe1c2a0000", "8dbefc290000"),       # New Game: lea edi,[esi+0x29fc]
                (0x3b2ff, "b920000000", "b928000000"))           # mov ecx,0x28
# TAG_VERTS / TAG_INDICES (player report, 2026-12-21, seed 4c6ad9f1: a crash back in 0250 after 0251's fights):
# the sprayed graffiti's loader (a mission .dat, resource 0x1d, fn_30850) collects its meshes in two temporary buffers of a
# fixed size (fn_42cc0): 0x10000 vertices x 32 = 2 MB + 0x40000 indices x 2 = 512 KB. The next mission's .dat loads while
# the old level's enemy files are still there; when a buffer doesn't fit, every mesh is skipped, the file counts as loaded,
# and the first tag's update reads its null mesh (0x4019f). No .dat comes near those sizes (vanilla's most: 14726 vertices,
# 52551 indices; ours 18280 / 68100; rando/build.py checks each): 768 KB + 160 KB. A mesh past the limits is left out (fn_42d80)
TAG_VERTS, TAG_INDICES = 0x6000, 0x14000
RANDO_BYTES += ((0x42cd1, "6800002000", "68" + struct.pack("<I", TAG_VERTS * 32).hex()),      # push the vertices' bytes
                (0x42ce5, "6800000800", "68" + struct.pack("<I", TAG_INDICES * 2).hex()),     # push the indices' bytes
                (0x42d9b, "3d00000100", "3d" + struct.pack("<I", TAG_VERTS).hex()),           # fn_42d80: cmp eax,vertices
                (0x42da6, "81fd00000400", "81fd" + struct.pack("<I", TAG_INDICES).hex()))     # cmp ebp,indices
CELL_SITE = (0x115b54, "833f000f84b0010000", 0x115b5d, 0x115d0d)   # cmp [edi],0; je next; on; next


def cell_stub(at, syms):
    """fn_115a40's portrait loop (ebp = entry, edi = &sprite, ebx = its position, [esp+0x14] = the pause):
    rando_char_cell(pause, i, &sprite, pos): 0 -> the vanilla draw, 1 -> the next entry."""
    from xbe_patch import rel
    site, orig, back, skip = CELL_SITE
    s = bytearray(bytes.fromhex("833f00"))                          # cmp [edi],0
    s += b"\x0f\x84" + rel(at + len(s) + 1, skip)                   # je next
    s += bytes.fromhex("60" "53" "57" "55" "ff742440")              # pushad; push ebx; push edi; push ebp; push [esp+0x40] (pause)
    s += b"\xe8" + rel(at + len(s), syms["rando_char_cell"])
    s += bytes.fromhex("83c410" "8944241c" "61" "85c0")             # add esp,0x10; mov [esp+0x1c],eax; popad; test eax,eax
    s += b"\x0f\x85" + rel(at + len(s) + 1, skip)                   # jnz next
    s += b"\xe9" + rel(at + len(s), back)                           # jmp on (the vanilla draw)
    assert len(s) <= STUB, len(s)
    return bytes(s)


def pick_stub(at):
    """A on the character page: on only when the cursor's entry is enabled ([pause+0xa8] + 32 x cursor + 8)."""
    from xbe_patch import rel
    site, orig, back, skip = PICK_SITE
    s = bytearray(bytes.fromhex("8b86a0000000" "8b4818" "c1e105"))   # mov eax,[esi+0xa0]; mov ecx,[eax+0x18] (cursor); shl ecx,5
    s += bytes.fromhex("8b96a8000000" "837c110800" "740b")           # mov edx,[esi+0xa8]; cmp [ecx+edx+8],0; je skip
    s += bytes.fromhex(orig)                                          # mov ecx,[game_ptr] (the moved instruction)
    s += b"\xe9" + rel(at + len(s), back)                            # jmp on (the switch)
    s += b"\xe9" + rel(at + len(s), skip)                            # skip: jmp to the handler's return
    assert len(s) <= STUB
    return bytes(s)


RANDO_CALLS = ((0xc6a04, 0xc6690, "drop"),   # fn_c6950 (an enemy's 2 can drops): call fn_c6690 (the drop object)
               (0xc6a75, 0xc6690, "drop"))   # (the second drop; both share one stub)
# a power-up box picked up (fn_8e5a0): call fn_8ae00 (the draw, thiscall on the player) -> rando.c
# rando_powerup straight (thiscall too, no stub): story missions' all-zero weights get its own
PU_CALL = (0x8e775, 0x8ae00, "rando_powerup")


def ground_stub(at, syms):
    """The ground fire's spawns of effect 0x48 (fn_da3e0, thiscall fn_651e0(id, pos, dir), esi = the ground fire):
    rando_ground_fire(mgr, esi, id, pos, dir), thiscall, ret 0x10: esi goes in front of the args."""
    from xbe_patch import rel
    s = bytearray(bytes.fromhex("585650"))                           # pop eax (return); push esi; push eax
    s += b"\xe9" + rel(at + len(s), syms["rando_ground_fire"])      # jmp rando_ground_fire
    assert len(s) <= STUB
    return bytes(s)


def drop_stub(at, syms):
    """Cop drops (rando.c rando_drop): with fn_c6690's 6 args on the stack (thiscall, ret 0x18),
    rando_drop(&args) may change the kind (arg 6); 0 -> on to fn_c6690, 1 (the ball was moved there)
    -> return as it would (eax = this)."""
    from xbe_patch import rel
    s = bytearray(bytes.fromhex("608d44242450"))                     # pushad; lea eax,[esp+0x24]; push eax
    s += b"\xe8" + rel(at + len(s), syms["rando_drop"])
    s += bytes.fromhex("83c4048944241c61")                          # add esp,4; mov [esp+0x1c],eax; popad
    s += bytes.fromhex("85c07505")                                  # test eax,eax; jnz +5
    s += b"\xe9" + rel(at + len(s), 0xc6690)                         # jmp fn_c6690
    s += bytes.fromhex("89c8c21800")                                # mov eax,ecx; ret 0x18
    assert len(s) <= STUB
    return bytes(s)


# data reads moved to the randomizer's tables: (site, the instruction's bytes, symbol, + offset):
# the instruction's last 4 bytes (its disp32) become the symbol's address
RANDO_REPOINTS = ((0x1173d0, "8bb8b4371d00", "rd_music", 4),   # fn_117350: setlist code n >= 100: side B [0x1d37b4 + 8 (n - 100)]
                  (0x1173d8, "8bb8b0371d00", "rd_music", 0),   # side A [0x1d37b0 + ...]
                  (0x1173e2, "8bb8b0371d00", "rd_music", 0),   # (side A when B < 0)
                  # the BGM table 0x1d3878 ((id, path), -1 ends) -> rando.c rd_bgm, vanilla's rows + Expanded music's
                  (0x1160f0, "8b14c578381d00", "rd_bgm", 0),   # fn_1160d0 (type 0): the id lookup's end test
                  (0x1160fd, "390cc578381d00", "rd_bgm", 0),   # its compare
                  (0x116af6, "8b04dd7c381d00", "rd_bgm", 4),   # fn_116ab0: the row's path
                  (0x1170e7, "8b0cfd7c381d00", "rd_bgm", 4),   # fn_117060's
                  # the HUD timer's (class 0x1d23f0) paused draw slot +0x24 (0x11c80, nothing) -> rando.c rando_timer_pause
                  # (FRZ devices: the game's own timer over the pause screen, FT3)
                  (0x1d2414, "801c0100", "rando_timer_pause", 0))


def next_section_va(data):
    """Where add_section will put a new section: the page after the XBE's last one."""
    from xbe_patch import PAGE
    base = struct.unpack_from("<I", data, 0x104)[0]
    n, sh = struct.unpack_from("<2I", data, 0x11C)
    secs = [struct.unpack_from("<3I", data, sh - base + 56 * i) for i in range(n)]
    return (max(v + vs for _, v, vs in secs) + PAGE - 1) & ~(PAGE - 1)


def hook_outfits(data, off, va):
    """HOOKS' sites jump to their stubs at the section's start."""
    from xbe_patch import rel
    for k, (hook, orig, back) in enumerate(HOOKS):
        o = off(hook)
        if data[o:o + 6] != bytes.fromhex(orig):
            sys.exit(f"unexpected bytes at {hook:#x}")
        data[o:o + 6] = b"\xe9" + rel(hook, va + STUB * k) + b"\x90"


# calls that go to the randomizer's own functions: (call site, its target, rando.c's function: same arguments as the original)
RANDO_FN_CALLS = (
    PU_CALL,
    # the cleanup switches' save bits: the switch's two tank-field calls
    (0xed642, 0x3a550, "rando_switch_set"),
    (0xed97d, 0x3a580, "rando_switch_test"),
    (0x84b5c, 0x3ee90, "rando_body_tag"),   # (a skater's G-stamina at their spawn: Taggers Tag rivals 8+ -> 7.5)
    (0x23910, 0x1e8c0, "rando_cut_end"),    # (an event scene ends or is skipped: the In-game Timer gets the rest of its length)
    (0x5bbea, 0x39c90, "rando_save_spot"),  # (Save anywhere: the start point the pause menu puts in the save = the nearest Graffiti Stop)
    # Skyboxes: fn_36280's name calls for "t.bin" / "t.dat"; a borrowed backdrop bigger than the stage's own is dropped
    (0x3635a, 0x36210, "rando_sky_name"),
    (0x363c4, 0x36210, "rando_sky_name"),
    (0x3640d, 0x6a3c0, "rando_sky_dat"),
    # the AI's Jet Flag section check fn_a6400 -> fn_3bf90; a rival's own flag tour where there's no flag manager: the Hikage tag
    # battle's gated routes
    (0xa6417, 0x3bf90, "rando_flag_count"),
    # the Terror Drone's rails / collision update, every frame (fn_ea570); a beaten drone's rails sink once the player is clear of them
    (0xea706, 0xe9fe0, "rando_drone_frame"),
    # the pause map: the tag / soul icons on / off (White / LS click); the CHANGE MAP text, then the hint rows (PM2 / PM3; the C entry
    # is an asm stub that keeps ebx = the panel); the ROTATE MAP text, left out under the outfit editor / spoiler log (PM3e); the
    # panel's L / R keys and R stick at the rows' size (PM3h)
    (0x114c80, 0x113d00, "rando_map_tags"),
    (0x114c8e, 0x113e90, "rando_map_souls"),
    (0x112f62, 0x3d5d0, "rando_map_hint"),
    (0x112e9a, 0x3d5d0, "rando_map_rotate_text"),
    (0x112ecb, 0x1baa60, "rando_map_key_move"),
    (0x112f0c, 0x1baa60, "rando_map_key_move"),
    (0x112e44, 0x1baa60, "rando_map_stick_move"),
    # helicopters outside Kibogaoka, FB6: the heli's 5 path samples (spawn, attack check, swoop x2, return): a marked heli's baked
    # path shifted onto its point; vanilla records unmarked
    *((site, 0x5e110, "rando_heli_path") for site in (0xe0aa3, 0xe0b7f, 0xe127f, 0xe12e4, 0xe1538)),
    (0xe187c, 0xe1110, "rando_heli_hover"),   # (the Zero Beat fight's helicopters, FB16: the hover's aim call, the circuit's clock)
    (0xe0b4b, 0x5e030, "rando_heli_step"),    # (FB21: the flight's clock by the leg's length)
    # the flame chick's fire spawns, fn_651e0(id, position, direction): her stream 0x46 (fn_dae30) and the ground fire's first 0x48
    # (its ctor fn_da1e0): the fire colour (FC1); the lab's rate knob in there
    (0xdae69, 0x651e0, "rando_fire_spawn"),
    (0xda2d2, 0x651e0, "rando_fire_spawn"),
    # the drone's 4 beam nails, fn_ea570: none in Chapter 8 Custom's 0812; the lab's knobs there too
    *((site, 0x651e0, "rando_drone_nail") for site in (0xea81e, 0xea848, 0xea872, 0xea89c)))
# the flame chick's ground fire, fn_da3e0's two spawns of effect 0x48 (every frame): ground_stub -> rando.c rando_ground_fire, every
# 8th frame with 8x the particles (FL4, GF_EVERY); the lab's g / gs / gn knobs there too
GROUND_CALLS = ((0xda4c2, 0x651e0), (0xda525, 0x651e0))
# test spec "drone_lab": the Terror Drone's laser effects, fn_ea570's spawns (DL3: + 0x3a-0x3d, the o knob)
DRONE_LAB_CALLS = tuple((site, 0x651e0, "rando_drone_spawn") for site in (
    0xea7f4, 0xeaa02, 0xeaac9, 0xeab0d, 0xea23b, 0xec308, 0xec31d, 0xec4b8, 0xec9ed))
# test spec "fire_watch": the flame chick's position and route on the debug block; fn_d8d80's call of her animation step, every frame
FIRE_WATCH_CALL = (0xd8d90, 0xd97d0, "rando_fire_watch")
# test spec repoints: "drone_lab": the laser class 0x1cee90's slot 3 fn_eae40, its draw knob; the body class 0x1cef20's slot 3 fn_ebe70
# (DL3), the m knob; "sky_cycle": the resource manager's kind 3 (stage) "request" entry, 0x1ec074 = fn_36050
TEST_REPOINTS = {"drone_lab": ((0x1cee9c, "40ae0e00", "rando_laser_msg", 0), (0x1cef2c, "70be0e00", "rando_drone_body_msg", 0)),
                 "sky_cycle": ((0x1ec074, "50600300", "rando_stage_req", 0),)}
# Akumu outside 0890: his state 28 (fn_ce2a0; FB4: hidden after 60 frames whatever his flags, + the AK line), his draw handler fn_cdcf0
# ignores the flag (FB8: a flagged Akumu skipped), his AI's destructor fn_cec70 (FB11: the AK line's ak_st dropped first (FB10 CRASH.TXT))
AKUMU_JUMPS = ((0xce2a0, "8b41048b90a4000000", "rando_akumu_s28"), (0xcdcf0, "568bf18b4e04", "rando_akumu_draw"),
               (0xcec70, "6aff68188a1800", "rando_akumu_dtor"))


class Section:
    """The .outfit section being built: room for the stubs (STUB bytes each), then the linked code."""
    def __init__(self, va, code, syms):
        self.va, self.syms, self.data = va, syms, bytearray(MENU_CODE) + bytearray(code)

    def put(self, sym, blob):
        o = self.syms[sym] - self.va
        self.data[o:o + len(blob)] = blob

    def u32(self, sym, v):
        self.put(sym, struct.pack("<I", v))

    def at(self, k):
        """Stub k's address."""
        assert STUB * (k + 1) <= MENU_CODE, k
        return self.va + STUB * k

    def stub(self, k, code, pad=b"\x90"):
        assert len(code) <= STUB, (k, len(code))
        at = self.at(k)
        self.data[at - self.va:at - self.va + STUB] = bytes(code).ljust(STUB, pad)
        return at


PAUSE_STUB = len(HOOKS) + len(SAVE_HOOKS)   # (the stubs' order: the .dat loads', saving's, the pause menu's, then the mod's)
MOD_STUBS = PAUSE_STUB + 1


def replace(data, o, old, new, site):
    """data[o:] = new where it holds old (site: the address, for the message)."""
    if data[o:o + len(old)] != old or len(new) != len(old):
        sys.exit(f"unexpected bytes at {site:#x}")
    data[o:o + len(new)] = new


def menu_dats(spec, idx, out_dir, dat_transform):
    """Every character's .dat with its colour tables: (the RAM colour table's start values, {ISO path: local file})."""
    from trails import parse_rgb, characters
    custom = outfit_areas.custom_colours(spec)
    state = [0xFFFFFFFF] * (MENU_SLOTS * len(idx))
    extra = {}
    for char in characters():
        if char not in outfit_areas.CHAR_PARTS or char.lower() not in idx:
            continue
        picks = custom.get(char) if custom is not None else [parse_rgb(c) for c in outfit_areas.MENU_COLOURS]
        ci = idx[char.lower()]
        if picks:
            state[ci * MENU_SLOTS:(ci + 1) * MENU_SLOTS] = menu_words(char, picks)
        local = os.path.join(out_dir, f"{char}.dat")
        dat = dat_v2(char)
        open(local, "wb").write(dat_transform(char, dat) if dat_transform else dat)
        extra[f"Media/Player/{char}.dat"] = local
        print(f"{char} (index {ci}): {os.path.getsize(local) - len(outfit_model.player_dat(char))} bytes of tables; "
              + ", ".join(f"{lab} {state[ci * MENU_SLOTS + m]:06x}" for lab, m in outfit_areas.menu_index(char).items()
                          if state[ci * MENU_SLOTS + m] != 0xFFFFFFFF))
    return state, extra


def editor_tables(sec, idx):
    """The pause-menu editor's names and palette (recolour.c "outfit editor")."""
    import json
    from chars import DISPLAY
    from trails import characters
    names, counts, cnames = bytearray(24 * MENU_SLOTS * 48), bytearray(24), bytearray(24 * 16)
    for char in characters():
        if char not in outfit_areas.CHAR_PARTS or char.lower() not in idx:
            continue
        ci = idx[char.lower()]
        parts = sorted(outfit_areas.menu_index(char).items(), key=lambda kv: kv[1])
        counts[ci] = len(parts)
        for lab, m in parts:
            b = lab.encode("latin-1")[:47]
            o = (ci * MENU_SLOTS + m) * 48
            names[o:o + len(b)] = b
        b = DISPLAY.get(char.lower(), char).encode("latin-1")[:15]
        cnames[ci * 16:ci * 16 + len(b)] = b
    pal = [int(h, 16) for _, h, _ in json.load(open(os.path.join(TOOLS, "picker_palette.json")))]
    sec.put("outfit_names", names)
    sec.put("outfit_counts", counts)
    sec.put("outfit_char_names", cnames)
    sec.put("outfit_palette", struct.pack("<128I", *pal))


def hook_stubs(sec, data, off, hooks, prefix):
    """A stub per hook (site, original bytes, kind): [(site, the bytes there, stub)]. A site another mod already jumps from
    (the QS XBE's mission read / draw, the plain label's draw) is chained."""
    jumps = []
    for k, (site, orig, kind) in enumerate(hooks):
        o, n = off(site), len(bytes.fromhex(orig))
        chain = None
        if kind == "seen" and prefix == "rando_" and data[o:o + 2] == b"\x90\x90":   # (the QS XBE's / plain skip_cutscenes' nops: the stub decides)
            orig = "9090" + orig[4:]
        if data[o:o + n] != bytes.fromhex(orig) and data[o] == 0xE9:
            chain = site + 5 + struct.unpack_from("<i", data, o + 1)[0]
            orig = data[o:o + n].hex()
        at = sec.at(MOD_STUBS + k)
        sec.stub(MOD_STUBS + k, rando_stub(kind, at, sec.syms, site, orig, chain, prefix))
        if kind == "open":
            sec.u32("rd_open_tramp", at + 8)
        jumps.append((site, orig, at))
    return jumps


def rando_section(sec, data, off, rando, label):
    """The randomizer's tables, label and stubs: (the jumps, the calls to point at them)."""
    syms = sec.syms
    rando["fill"](syms, sec.data, sec.va)
    sec.u32("rd_enabled", 1)
    sec.put("rd_label", label.encode("latin-1", "replace")[:63].ljust(64, b"\0"))
    hooks = RANDO_HOOKS + ((OPEN_HOOK, FAIL_HOOK) if rando.get("open_log") else ())
    jumps = hook_stubs(sec, data, off, hooks, "rando_")
    k = MOD_STUBS + len(hooks)
    drop = sec.stub(k, drop_stub(sec.at(k), syms))
    jumps.append((*PICK_SITE[:2], sec.stub(k + 1, pick_stub(sec.at(k + 1)))))          # (the character page's A)
    jumps.append((*CELL_SITE[:2], sec.stub(k + 2, cell_stub(sec.at(k + 2), syms))))    # (the character page's draw)
    ground = sec.stub(k + 3, ground_stub(sec.at(k + 3), syms))
    jumps += [(site, orig, syms[fn]) for site, orig, fn in AKUMU_JUMPS]
    calls = [(site, target, drop) for site, target, _ in RANDO_CALLS]   # (IG64 pointed them at pick_stub: every can drop froze)
    calls += [(site, target, ground) for site, target in GROUND_CALLS]
    fns = RANDO_FN_CALLS + (DRONE_LAB_CALLS if rando.get("drone_lab") else ()) + ((FIRE_WATCH_CALL,) if rando.get("fire_watch") else ())
    return jumps, calls + [(site, target, syms[fn]) for site, target, fn in fns]


def rando_patches(data, off, syms, rando):
    """The randomizer's patches of the game's own code and tables."""
    from fights import AKUMU_HIDE
    for site, orig, sym, add in RANDO_REPOINTS + tuple(p for k, ps in TEST_REPOINTS.items() if rando.get(k) for p in ps):
        orig = bytes.fromhex(orig)
        replace(data, off(site), orig, orig[:-4] + struct.pack("<I", syms[sym] + add), site)
    for site, orig, new in RANDO_BYTES:
        if not (rando.get("flame_lab") and site in FLAME_RATE_SITES):   # (test: the lab spawns at vanilla's rate, its own knob)
            replace(data, off(site), bytes.fromhex(orig), bytes.fromhex(new), site)
    # (Akumu outside 0890: the 0812 pool's fight bench, the Bosses row (bosses.py, v0.8: every rando build). His leash, a sphere round
    # his home (enemies.md "Akumu's leash"): fn_ce770's compare with 200 (fcomp [0x1ca598], a constant other code shares) and the
    # clamp's push 200.0 read rando.c rd_akumu_leash (200 = vanilla but where a boss fight or the fight bench sets it). The clamp:
    # mov ecx,[esi+4]; push 200.0; add ecx,0x44 -> push [rd_akumu_leash]; mov ecx,eax (eax = the actor + 0x44 there already: 0xce84d); 3 nops)
    leash = struct.pack("<I", syms["rd_akumu_leash"])
    for site, old, new in ((AKUMU_HIDE[0], bytes.fromhex(AKUMU_HIDE[1]), bytes.fromhex(AKUMU_HIDE[2])),
                           (AKUMU_LEASH_CMP, bytes.fromhex("d81d98a51c00"), b"\xd8\x1d" + leash),
                           (AKUMU_LEASH_CLAMP, bytes.fromhex("8b4e04" "6800004843" "83c144"), b"\xff\x35" + leash + bytes.fromhex("8bc8909090"))):
        replace(data, off(site), old, new, site)


def dat_stub(at, k, entry, state, count):
    """HOOKS[k]'s stub: outfit_apply2(the .dat's buffer, the character's colours), then the moved mov."""
    from xbe_patch import rel
    stub = bytearray(b"\x60")                                      # pushad
    stub += bytes.fromhex("8b8660020000")                         # mov eax,[esi+0x260] (character)
    stub += b"\x83\xf8" + bytes([count])                           # cmp eax,count
    stub += b"\x73\x00"                                            # jae done (patched below)
    jae = len(stub) - 1
    stub += bytes.fromhex("c1e006")                               # shl eax,6 (16 u32 per character)
    stub += b"\x05" + struct.pack("<I", state)                    # add eax,state
    stub += b"\x50"                                                # push eax
    stub += bytes.fromhex("ffb668020000")                         # push [esi+0x268] (.dat buffer)
    stub += b"\xe8" + rel(at + len(stub), entry)                  # call outfit_apply2
    stub += bytes.fromhex("83c408")                               # add esp,8
    stub[jae] = len(stub) - jae - 1
    stub += b"\x61"                                                # done: popad
    stub += bytes.fromhex("8b" + ("8e" if k == 0 else "96") + "ec010000")   # the moved mov
    assert MENU_SLOTS == 16
    return stub + b"\xe9" + rel(at + len(stub), HOOKS[k][2])


def pause_stub(at, syms):
    """The pause menu's input jump (PAUSE_HOOK): outfit_pause first."""
    from xbe_patch import rel
    st = bytearray(b"\x60\x51")                               # pushad; push ecx (the pause object)
    st += b"\xe8" + rel(at + len(st), syms["outfit_pause"])
    st += bytes.fromhex("83c4048944241c61")                  # add esp,4; mov [esp+0x1c],eax; popad
    st += bytes.fromhex("85c07505")                          # test eax,eax; jnz +5
    st += b"\xe9" + rel(at + len(st), PAUSE_INPUT)           # jmp fn_79740
    return st + b"\xc3"                                       # ret


def debug_label(data, work, label, to):
    """The main menu label's text at address to (outfit_debug), in levels too: its "player object? skip" jump, test eax,eax / jnz, off."""
    from xbe import Xbe
    at = bytes(data).index(label.encode() + b"\0")
    tva = Xbe(work).off2va(at) or struct.unpack_from("<I", data, 0x104)[0] + at   # (the label's cave is in the header area, mapped at base)
    o = bytes(data).index(b"\x68" + struct.pack("<I", tva))
    data[o + 1:o + 5] = struct.pack("<I", to)
    k = bytes(data).rindex(bytes.fromhex("85c075"), 0, o)
    assert o - k < 12, hex(o - k)
    data[k + 2:k + 4] = b"\x90\x90"


def menu_build(spec_path=None, spec=None, iso=True, dat_transform=None, rando=None):
    """Engine v2 in-game build (see the usage). With iso=False: (the XBE's path, {ISO path:
    local .dat}) for another build to use (tools/randomizer.py); dat_transform(char, bytes) ->
    bytes edits each character's .dat (+ tables) before it is written (trail colours).
    spec "new_game": false leaves the New Game randomize hook out (a preset decides).
    rando: the in-game randomizer (tools/rando_ingame.py): fill(syms, payload, va) writes its
    tables; the build adds RANDO_HOOKS and its label replaces the menu_label patch.
    """
    import json
    from exits import make_iso
    from xbe_patch import add_section, patch_file, va_to_off, rel
    spec = spec if spec is not None else json.load(open(spec_path))
    name, qs = spec["name"], spec.get("quicksave", True)
    label = spec.get("label", name)
    out_dir = layout_dir(name)
    src = base_xbe(qs)
    work = os.path.join(out_dir, "work.xbe")
    plain = [] if qs else ["skip_intro", "skip_cutscenes"] + ([] if rando else [("menu_label", label)]) \
        + ([] if rando else ["kill_combo"])   # (the randomizer does LT + Back in its pad hook)
    va = next_section_va(bytearray(open(src, "rb").read()))   # (the section goes after the last one: patch_file adds none)
    code, entry, syms = link(va + MENU_CODE, "outfit_apply2", symbols=True)
    patch_file(src, work, list(spec.get("patch", [])) + plain)
    data = bytearray(open(work, "rb").read())
    idx = char_indices(src)
    assert len(idx) == 24, idx
    state, extra = menu_dats(spec, idx, out_dir, dat_transform)
    sec = Section(va, code, syms)
    sec.put("outfit_state", struct.pack(f"<{len(state)}I", *state))
    editor, debug = spec.get("editor", True), spec.get("debug") and not qs
    if editor:
        editor_tables(sec, idx)
    jumps, calls = rando_section(sec, data, va_to_off(work), rando, label) if rando else ([], [])
    if debug:   # the main-menu label shows the saving status (recolour.c)
        text = (label + " R- S- W- L-- E-- C- A--").encode()
        assert len(text) < 96
        sec.put("outfit_debug", text.ljust(96, b"\0"))
        sec.u32("outfit_debug_at", len(label))
    for k in range(len(HOOKS)):
        sec.stub(k, dat_stub(sec.at(k), k, entry, syms["outfit_state"], len(idx)), pad=b"\0")
    for k, (site, target, kind) in enumerate(SAVE_HOOKS if spec.get("save", True) else ()):   # the save / new-game hooks
        if kind != "new_game" or spec.get("new_game", True):
            k += len(HOOKS)
            calls.append((site, target, sec.stub(k, save_stub(kind, sec.at(k), target, syms))))
    if editor:
        sec.stub(PAUSE_STUB, pause_stub(sec.at(PAUSE_STUB), syms), pad=b"\0")
    got = add_section(data, ".outfit", bytes(sec.data))
    assert got == va, (hex(got), hex(va))
    open(work, "wb").write(data)
    off = va_to_off(work)
    jmp = lambda site, to: b"\xe9" + rel(site, to)
    hook_outfits(data, off, va)
    if editor:
        replace(data, off(PAUSE_HOOK), jmp(PAUSE_HOOK, PAUSE_INPUT), jmp(PAUSE_HOOK, sec.at(PAUSE_STUB)), PAUSE_HOOK)
        if not qs:   # Roboy's menu (plain XBE only): its input jump -> outfit_roboy_input
            replace(data, off(ROBOY_HOOK), jmp(ROBOY_HOOK, ROBOY_INPUT), jmp(ROBOY_HOOK, syms["outfit_roboy_input"]), ROBOY_HOOK)
    if debug:
        debug_label(data, work, label, syms["outfit_debug"])
    if rando:
        rando_patches(data, off, syms, rando)
    for site, orig, at in jumps:
        orig = bytes.fromhex(orig)
        replace(data, off(site), orig, jmp(site, at).ljust(len(orig), b"\x90"), site)
    for site, target, at in calls:
        replace(data, off(site), b"\xe8" + rel(site, target), b"\xe8" + rel(site, at), site)
    final = os.path.join(out_dir, "default.xbe")
    open(final, "wb").write(data)
    print(f"section .outfit at {va:#x}: {len(sec.data)} bytes (code {len(code)} at {va + MENU_CODE:#x}, "
          f"entry {entry:#x}, colour table at {syms['outfit_state']:#x}; {len(calls)} save / new-game hooks)")
    if not iso:
        return final, extra
    make_iso(name, dict(spec, xbe=final, patch=[], extra_files=extra), {}, out_dir)


def ingame(spec_path):
    """{"name": "OUTFIT2", "chars": {"Beat": {"7": "ff0000", ...}}, "quicksave": true}: the
    executable recolours the characters' body sheets itself when it loads their .dat (the
    C core + tables + colours in a new section, two hooks); builds the ISO."""
    import json
    from exits import make_iso
    from trails import parse_rgb
    from xbe_patch import add_section, patch_file, va_to_off, rel, PAGE
    spec = json.load(open(spec_path))
    name, qs = spec["name"], spec.get("quicksave", True)
    out_dir = layout_dir(name)
    src = base_xbe(qs)
    work = os.path.join(out_dir, "work.xbe")
    plain = [] if qs else ["skip_intro", "skip_cutscenes"] + [("menu_label", spec.get("label", name)), "kill_combo"]
    patch_file(src, work, list(spec.get("patch", [])) + plain)
    data = bytearray(open(work, "rb").read())
    va = next_section_va(data)
    code, entry = link(va + CODE)
    dir_off = (CODE + len(code) + 15) & ~15
    idx = char_indices(src)
    blobs, ents = [], []
    chars = spec.get("chars", {})
    if spec.get("auto"):   # every character: its biggest part of each garment named in "auto"
        from trails import characters
        chars = {c: "auto" for c in characters() if c.lower() in idx and c.lower() not in ("djk",)}
    for char, cols in chars.items():
        def pick(parts, cols=cols):
            if cols != "auto":
                return {int(k) for k in cols}
            out = {}
            for garment, rgb in spec["auto"].items():
                cand = [k for k, g in enumerate(parts) if g[0] == garment]
                if cand:
                    out[max(cand, key=lambda k: parts[k][2])] = rgb
            pick.chosen = out
            return set(out)
        try:
            rcl, parts, b, total = table(char, pick)
        except ValueError as e:
            print(f"{char}: skipped ({e})")
            continue
        if cols == "auto":
            cols = {str(k): v for k, v in pick.chosen.items()}
        d = outfit_model.player_dat(char)
        tid = struct.unpack_from("<I", d, b)[0]
        colours = [0xFFFFFFFF] * len(parts)
        for k, v in cols.items():
            r, g, bb = parse_rgb(v)
            colours[int(k)] = r << 16 | g << 8 | bb
        blobs.append((idx[char.lower()], tid, rcl, struct.pack(f"<{len(parts)}I", *colours)))
        print(f"{char} (index {idx[char.lower()]}): {len(parts)} parts, table {len(rcl)} bytes, colours "
              + ", ".join(f"{k} {parts[int(k)][0]} {'%02x%02x%02x' % parts[int(k)][1]} -> {v}" for k, v in cols.items()))
    dirb = bytearray(struct.pack("<I", len(blobs)) + b"\0" * 16 * len(blobs))
    for i, (ci, tid, rcl, colours) in enumerate(blobs):
        t = len(dirb)
        dirb += rcl
        c = len(dirb)
        dirb += colours
        while len(dirb) % 4:
            dirb.append(0)
        struct.pack_into("<4I", dirb, 4 + 16 * i, ci, tid, t, c)
    payload = bytearray(dir_off + len(dirb))
    payload[CODE:CODE + len(code)] = code
    payload[dir_off:] = dirb
    for k, (hook, orig, back) in enumerate(HOOKS):
        at = va + STUB * k
        reg = "8e" if k == 0 else "96"
        stub = bytearray(b"\x60")                                      # pushad
        stub += b"\x68" + struct.pack("<I", va + dir_off)              # push dir
        stub += bytes.fromhex("ffb660020000")                         # push [esi+0x260] (character)
        stub += bytes.fromhex("ffb668020000")                         # push [esi+0x268] (.dat buffer)
        stub += b"\xe8" + rel(at + len(stub), entry)                  # call outfit_apply
        stub += bytes.fromhex("83c40c61")                             # add esp,12; popad
        stub += bytes.fromhex("8b" + reg + "ec010000")                # the moved mov
        stub += b"\xe9" + rel(at + len(stub), back)
        assert len(stub) <= STUB
        payload[STUB * k:STUB * k + len(stub)] = stub
    got = add_section(data, ".outfit", bytes(payload))
    assert got == va, (hex(got), hex(va))
    open(work, "wb").write(data)
    off = va_to_off(work)
    hook_outfits(data, off, va)
    final = os.path.join(out_dir, "default.xbe")
    open(final, "wb").write(data)
    print(f"section .outfit at {va:#x}: {len(payload)} bytes (code {len(code)} at {va + CODE:#x}, entry {entry:#x})")
    make_iso(name, dict(spec, xbe=final, patch=[]), {}, out_dir)


def main(argv):
    if len(argv) == 3 and argv[1] == "menu":
        return menu_build(argv[2])
    if len(argv) >= 2 and argv[1] == "check2":
        names = argv[2:] or sorted(outfit_areas.CHAR_PARTS)
        sys.exit(1 if check2(names) else 0)
    if len(argv) == 3 and argv[1] == "blob":
        v2 = dat_v2(argv[2])
        path = os.path.join(ROOT, "out", f"{argv[2]}_v2.dat")
        open(path, "wb").write(v2)
        print(f"{path}: {len(v2)} bytes ({len(v2) - len(outfit_model.player_dat(argv[2]))} of tables)")
        return
    if len(argv) == 3 and argv[1] == "ingame":
        return ingame(argv[2])
    if len(argv) >= 3 and argv[1] == "table":
        rcl, parts, _, _ = table(argv[2])
        path = argv[3] if len(argv) > 3 else os.path.join(ROOT, "out", f"{argv[2]}.rcl")
        open(path, "wb").write(rcl)
        print(f"{path}: {len(parts)} parts, {len(rcl)} bytes")
        return
    if len(argv) == 3 and argv[1] == "test":
        return test(argv[2])
    if len(argv) == 2 and argv[1] == "xbox":
        return xbox()
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
