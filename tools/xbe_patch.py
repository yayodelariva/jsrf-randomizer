"""Code patches for default.xbe (docs/vanilla.md: these are **code patches**, not vanilla).

Each patch checks the bytes it replaces first, so it refuses an XBE it doesn't know.

* "cross_chapter" (to-do 20): a level exit whose record holds a full mission number
  (>= 100) loads that chapter, not the current one. Vanilla (0x53a42) loads
  (chapter = current mission's [+0x4c], level = record), so an exit can only reach the
  same chapter (EX2). The patch jumps from 0x53a42 to a cave that splits the record
  into chapter = n / 100, level = n % 100 when n >= 100, then calls the loader 0x4e9b0
  as before, and sets the **story chapter** (save_state +4, 0x1effb4) to the new chapter:
  without it the save kept the old chapter and the next chapter end went from there
  (EX5b: Ch6 save → Ch3 via the exit → Ch3's end led to Ch7). Vanilla same-chapter
  records give the same result; records < 100 (the Garage exits' 0) keep the current
  chapter and leave the story chapter alone, as do chapters >= 10 (Test Runs 30xx,
  multiplayer).

* "garage_page" (to-do 14, step 1): the GG-notebook level list includes the Garage
  (0x7792f: the skip bound 0x21c438 -> 0x21c424; no cave).

* "garage_challenges" (to-do 14, step 2): the Garage's area record gets tape flag 22 and
  done flags 302-306 (tools/garage.py adds the tape and the challenge nodes).

* "skip_intro": no boot logos (0x7e39c, as the QS XBE); applied to every plain-XBE build
  (exits.make_iso; spec "intro": true keeps them).
* "enemy_drops" (count, kind[, kind2]): what every enemy drops (vanilla: 2 blue cans):
  0 / 1 / 2 drops; each 0 yellow, 1 blue, 2 / 3 health, 5 a power-up box, or "ball".
* "menu_label" (text): the ISO name on the main menu of the plain XBE (cave + hook at the
  game update 0x136c4; exits.make_iso / garage.py add it to plain builds).
* "skip_cutscenes": every cutscene skippable with A, seen or not (0x3a8e5, as the QS XBE);
  applied to every plain-XBE build (spec "cutscenes": "vanilla" keeps the seen check).
* "kill_combo": LT held + Back pressed = back to the main menu, as the QS XBE's default kill
  combo (cave + hook at the pad poll's end 0x65c73); applied to every plain-XBE build (the
  randomizer's builds do it in rando.c rando_pad, which owns that site).

Where the cave goes: **after the XBE header**. The kernel copies the first
SizeOfHeaders bytes of the file to the base address (0x10000) and .text starts at
0x11000, so the rest of that page is zeros nobody uses (QS XBE: header ends at 0xa48).
The cave is written there (16-aligned) and SizeOfHeaders grows to cover it.
(EX5's first version wrote it over a function at 0xbdae0 believed unused; it is called
from 0xbe193: black screen at the Continue Game menu.)

Usage:
  xbe_patch.py <in.xbe> <out.xbe> <patch> [...]
"""
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
from asm import GAME_OBJECT, GAME_PTR, JA, JE, JNE, SLOT_GET, Asm, rel  # noqa: E402
from key_recorder import key_recorder  # noqa: E402
from xbe import Xbe  # noqa: E402

LOADER, EXIT_LOAD, EXIT_BACK = 0x4e9b0, 0x53a42, 0x53a51
SAVE_CHAPTER = 0x1effb4   # save_state (0x1effb0) +4: the story chapter (Continue: game slot 2 <- it;
                          # chapter end: inc at 0x53b48 via fn_39c70)
EXIT_ORIG = bytes.fromhex("8b46548b4e4c6a015051e85fafffff")
BASE_OFF, HEADERS_SIZE_OFF, PAGE = 0x104, 0x108, 0x1000


def cross_chapter(cave):
    c = bytearray()
    c += bytes.fromhex("8b4654")            # mov eax,[esi+0x54]   record mission
    c += bytes.fromhex("8b4e4c")            # mov ecx,[esi+0x4c]   current chapter
    c += bytes.fromhex("3d64000000")        # cmp eax,100
    c += bytes.fromhex("7218")              # jb keep
    c += bytes.fromhex("31d2")              # xor edx,edx
    c += bytes.fromhex("b964000000")        # mov ecx,100
    c += bytes.fromhex("f7f1")              # div ecx            eax = chapter, edx = level
    c += bytes.fromhex("89c1")              # mov ecx,eax
    c += bytes.fromhex("89d0")              # mov eax,edx
    c += bytes.fromhex("83f90a")            # cmp ecx,10         story chapters only (not 30xx Test Runs)
    c += bytes.fromhex("7306")              # jae keep
    c += b"\x89\x0d" + struct.pack("<I", SAVE_CHAPTER)   # mov [save chapter],ecx
    c += bytes.fromhex("6a01")              # keep: push 1
    c += bytes.fromhex("50")                # push eax (level)
    c += bytes.fromhex("51")                # push ecx (chapter)
    c += b"\xe8" + rel(cave + len(c), LOADER)
    c += b"\xe9" + rel(cave + len(c), EXIT_BACK)
    hook = b"\xe9" + rel(EXIT_LOAD, cave) + b"\x90" * 10
    return [(EXIT_LOAD, EXIT_ORIG, hook)], bytes(c)


GARAGE_SKIP = 0x7792f   # imm32 of "cmp edi,0x21c438" (0x7792d): level-list entries with
                        # 0x21c384 < edi <= it are skipped; the Garage (entry 22) has edi 0x21c434


def garage_page(cave):
    """To-do 14, step 1: let the GG-notebook level list (0x778d0) include the Garage
    (area table 0x21c274 entry 22: visited flag 455, no tape). Entries 14-21 stay
    skipped (edi <= 0x21c424). Untested: the page's name (no English name row 22) and
    3D map."""
    return [(GARAGE_SKIP, struct.pack("<I", 0x21c438), struct.pack("<I", 0x21c424))], b""


GARAGE_RECORD = 0x21c274 + 20 * 22   # area table entry 22: visited, tape, goal, challenge 1, ?
GARAGE_L, GARAGE_DONE = 22, 302      # tape flag = L; done flags 302-306 (= active 142-146 + 160)
GARAGE_GOAL = 307                    # the page's "goal done" flag (CLEARED over the Graffiti text):
                                     # vanilla 0 = save flag 0, already set (GAR3); 307 is set by nothing


def garage_challenges(cave):
    """To-do 14, step 2 (with garage_page): give the Garage's area record a tape flag (22)
    and challenge done flags 302-306 (goal flag 307, never set), so its notebook page lists the challenges once the
    tape (L = 22) is collected. The tape sets flags 22 and 142-146 (active) itself."""
    orig = struct.pack("<5i", 455, -1, 0, 0, -1)
    return [(GARAGE_RECORD, orig, struct.pack("<5i", 455, GARAGE_L, GARAGE_GOAL, GARAGE_DONE, -1))], b""


INTRO_STATE = 0x7e39c   # fn_7e2f0 (the boot logo sequence): mov eax,[esi+0x98] (its state 0-15)


def skip_intro(cave):
    """The boot logos (fn_7e2f0: 4 logos x (fade in, hold 0x78 frames or a button, fade
    out) = states 0-11, a last screen of up to 0x2d0 frames = 12-14, 15 = release the
    object): read the state as 15, so the sequence ends on its first frame. The same
    6 bytes as the QS XBE (b8 0f 00 00 00 90 = mov eax,15; nop)."""
    return [(INTRO_STATE, bytes.fromhex("8b8698000000"), bytes.fromhex("b80f00000090"))], b""


SEEN_TEST = 0x3a8e5      # fn_3a8c0 (cutscene id seen? save +0x34cc, 512 bits): je not_seen


def skip_cutscenes(cave):
    """Every cutscene skippable with A, also the first time: the cutscene player (fn_233a0,
    0x238f4) and end type 249 (0x57e8b) end it when fn_3a8c0(id) (seen; set by fn_3a890)
    holds and a button is down (0x251ee8 & 5). The seen test always passes (je -> 2 nops),
    as in the QS XBE."""
    return [(SEEN_TEST, bytes.fromhex("7408"), bytes.fromhex("9090"))], b""


GAME_UPDATE, GAME_UPDATE_BACK = 0x136c4, 0x136ca   # fn_131f0: mov eax,[esi+0x7f9c] (the QS XBE hooks here too)
DRAW_TEXT = 0x3d5d0
PLAYER_OBJECT = 0xC                                # game_object(0xc + n) = player n (fn_4ec30)


def menu_label(cave, text):
    """A text label on the main menu of the plain XBE (the QS XBE has its own title line:
    tools/menu_label.py). Every frame (hook at the game update, 0x136c4, as the QS XBE)
    while there is no player object (menus, loading; not in levels or the Garage), the
    cave calls the game's text draw fn_3d5d0(x 46, y 36, z 1.1, colour -1, scale 1, 1,
    text): the QS XBE's call for its title."""
    f = lambda v: struct.unpack("<I", struct.pack("<f", v))[0]
    c = bytearray()
    c += bytes.fromhex("60")                                    # pushad
    c += b"\x8b\x0d" + struct.pack("<I", GAME_PTR)                # mov ecx,[game_ptr]
    c += b"\x6a" + bytes([PLAYER_OBJECT])                       # push 0xc
    c += b"\xe8" + rel(cave + len(c), GAME_OBJECT)               # call game_object (thiscall)
    c += bytes.fromhex("85c0")                                  # test eax,eax
    skip_at = len(c)
    c += bytes.fromhex("7500")                                  # jnz skip (patched below)
    text_at = None
    c += b"\x68" + b"\0\0\0\0"                                   # push text (patched below)
    text_push = len(c) - 4
    for v in (1.0, 1.0):
        c += b"\x68" + struct.pack("<I", f(v))                   # push scale y, x
    c += bytes.fromhex("6aff")                                  # push -1 (colour)
    for v in (1.1, 36.0, 46.0):
        c += b"\x68" + struct.pack("<I", f(v))                   # push z, y, x
    c += b"\xe8" + rel(cave + len(c), DRAW_TEXT)                 # call fn_3d5d0 (cdecl)
    c += bytes.fromhex("83c41c")                                # add esp,28
    c[skip_at + 1] = len(c) - (skip_at + 2)
    c += bytes.fromhex("61")                                    # skip: popad
    c += bytes.fromhex("8b869c7f0000")                          # mov eax,[esi+0x7f9c] (moved)
    c += b"\xe9" + rel(cave + len(c), GAME_UPDATE_BACK)
    text_at = len(c)
    c += text.encode("latin-1", "replace") + b"\0"
    struct.pack_into("<I", c, text_push, cave + text_at)
    hook = b"\xe9" + rel(GAME_UPDATE, cave) + b"\x90"
    return [(GAME_UPDATE, bytes.fromhex("8b869c7f0000"), hook)], bytes(c)


PAD_END, PAD_END_ORIG = 0x65c73, bytes.fromhex("5f5e5d5b83c40c")   # fn_659c0's end: pop x4; add esp,0xc (then ret)
PAD_WORD, PAD_PRESSED = 0x251ee0, 0x251ee8   # (the QS XBE's reads: LT 0x100 in the first word, Back 0x2 pressed)
KILL_OBJECT, KILL_STATE, KILL_CLEAR = 0x148, 0xe50, 0xf98
def kill_combo(cave, recorder=False):
    """LT + Back = back to the main menu (the QS XBE's kill combo, 0x288df5 [V]): when LT is held
    and Back pressed, game object 0x2c ([game_ptr + 0x148]) gets state 0x16 (+0xe50) and
    +0xf98 = 0. Hooked at the end of the pad poll fn_659c0, right after the pad words are
    copied; the cave replays the epilogue and returns itself. recorder ("key_recorder" in the same build): RT + Back too."""
    a = Asm(cave)
    edit = a.hook(PAD_END, PAD_END_ORIG)
    a.add("60")                                                     # pushad

    def held(bit, skip):
        a.add(b"\xf6\x05" + struct.pack("<I", PAD_WORD + 1) + bytes([bit]))   # test byte [pad+1],bit (1 LT 0x100, 2 RT 0x200)
        a.short(JE, skip)
        a.add(b"\xf6\x05" + struct.pack("<I", PAD_PRESSED) + b"\x02")        # test byte [pressed],2 (Back)
        a.short(JE, skip)
    if recorder:
        # RT held + Back pressed in the recorded run (session game_object(8) state 0xf) = state 0x10, the run's end (KD9
        # checked it in the session update: ✘ nothing, the pressed word is only good here, right after the poll)
        held(2, "kill")
        a.game(GAME_OBJECT, 8)                                      # the session
        a.add("85c0")
        a.short(JE, "kill")
        a.add("50")                                                 # push eax
        a.game(SLOT_GET, 0xb)                                       # the game kind
        a.add("8bd058", "83ea01 83fa02")                            # mov edx,eax; pop eax; kind - 1 > 2 (not 1-3): no
        a.short(JA, "kill")
        a.add("8378440f")                                           # cmp dword [eax+0x44],0xf (the recorded run)
        a.short(JE, "end")
        a.add("83784407")                                           # cmp dword [eax+0x44],7 (KD16: run 1 handed to
        a.short(JNE, "kill")                                        # story's state 7; only in kinds 2 / 3 here)
        a.label("end")
        a.add("c7404410000000")                                     # mov dword [eax+0x44],0x10 (-> the save screen)
        # (KD14 also released the level at state 0xe: ✘ only the backdrop reloaded, "rec 0")
        a.label("kill")
    held(1, "done")
    a.add(b"\xa1" + struct.pack("<I", GAME_PTR), "85c0")            # mov eax,[game_ptr]; test eax,eax
    a.short(JE, "done")
    a.add(b"\x8b\x80" + struct.pack("<I", KILL_OBJECT), "85c0")     # mov eax,[eax+0x148]; test eax,eax
    a.short(JE, "done")
    a.add(b"\xc7\x80" + struct.pack("<II", KILL_STATE, 0x16))       # mov [eax+0xe50],0x16
    a.add(b"\xc7\x80" + struct.pack("<II", KILL_CLEAR, 0))          # mov [eax+0xf98],0
    a.label("done")
    a.add("61", PAD_END_ORIG, "c3")                                 # popad; the moved epilogue + ret
    return [edit], bytes(a.code)


DROP_KINDS = (0xc69f1, 0xc6a62)   # fn_c6950 (an enemy's drop: 2 cans, 10 apart): push 0x1 = can kind
DROP_CALLS = (0xc6a04, 0xc6a75)   # its two call fn_c6690 (the drop object: one-can group)
DROP_START, DROP_SECOND, DROP_END = 0xc6950, 0xc6a09, 0xc6a7a
DROP_CTOR = 0xc6690
BALL_MANAGER, BALL_RESET, BALL_PLACE = 0x1eb938, 0x149b0, 0x14a40


def enemy_drops(cave, count=2, kind=1, kind2=None):
    """What enemies drop (to-do 18): fn_c6950 (called by five enemy routines: fn_c8680,
    fn_d38d0, fn_d8ca0, fn_ddef0, fn_f60c0) makes two drops 10 apart, each a one-can group
    (fn_c6690 -> fn_44740) of kind 1 (blue). count: 0 (fn_c6950 returns at once: it is
    cdecl), 1 (jump from after the first drop to the end) or 2. kind / kind2 (kind2
    defaults to kind): 0 yellow (1 can), 1 blue (5), 2 / 3 health, 5 a power-up box (the
    multiplayer item box, works in story mode: PU1), or "ball": the drop's fn_c6690 call
    goes to a cave stub that moves the stadium ball there instead (ball_reset +
    ball_place(position), as mission action 122; there is one ball)."""
    kind2 = kind if kind2 is None else kind2
    edits = []
    if count == 0:
        return [(DROP_START, bytes.fromhex("6aff"), bytes.fromhex("c390"))], b""
    if count == 1:
        edits.append((DROP_SECOND, bytes.fromhex("8b4e048b56"), b"\xe9" + rel(DROP_SECOND, DROP_END)))
    c = bytearray()
    for i, k in enumerate((kind, kind2)[:count]):
        if k == "ball":
            if not c:   # thiscall like fn_c6690 (ecx = the new 0xd0 bytes, unused), 6 args, ret 0x18
                c += bytes.fromhex("60")                                     # pushad
                c += b"\xb9" + struct.pack("<I", BALL_MANAGER)                # mov ecx, ball manager
                c += b"\xe8" + rel(cave + len(c), BALL_RESET)                 # call ball_reset
                c += bytes.fromhex("8b442430")                               # mov eax,[esp+0x30] (arg 4: position)
                c += bytes.fromhex("50")                                     # push eax
                c += b"\xb9" + struct.pack("<I", BALL_MANAGER)
                c += b"\xe8" + rel(cave + len(c), BALL_PLACE)                 # call ball_place
                c += bytes.fromhex("61c21800")                               # popad; ret 0x18
            edits.append((DROP_CALLS[i], b"\xe8" + rel(DROP_CALLS[i], DROP_CTOR), b"\xe8" + rel(DROP_CALLS[i], cave)))
        else:
            edits.append((DROP_KINDS[i], bytes.fromhex("6a01"), bytes([0x6a, int(k)])))
    return edits, bytes(c)


BOOST_END, BOOST_TEST = 0x813b5, 0x5734a   # player_frame: boost ended -> +0x106c; condition 34 case 3
COND_SUCCESS, COND_NEXT = 0x5730d, 0x57ca4  # (a `jmp` to condition 34's success path; condition_next)


def boost_count(cave):
    """Boosts counted (randomizer: the Garage tutorial's "boost x times"). player_frame sets
    +0x1068 while a boost runs (+0xe60 > 0) and, after it, +0x106c = 1, a flag never cleared
    in the level; condition 34 case 3 (0101 / 3400's boost step) only tests it non-zero.
    Now the boost's end does `shr [+0x1068], 1; adc [+0x106c], 0` (ebp is 0 there): one
    count per boost, the flag cleared; and case 3 tests count > args[2] as an integer
    (vanilla args[2] = 0 in both missions: "at least once", unchanged)."""
    end_orig = bytes.fromhex("39ab68100000" "7406" "89b36c100000")
    end_new = bytes.fromhex("d1ab68100000" "11ab6c100000" "9090")
    test_orig = bytes.fromhex("8b836c100000" "85c0" "0f844c090000" "e96c010000")
    t = BOOST_TEST
    test_new = (bytes.fromhex("8b461c")                       # mov eax, [esi+0x1c]   (args[2])
                + bytes.fromhex("39836c100000")               # cmp [ebx+0x106c], eax
                + b"\x7f" + struct.pack("<b", COND_SUCCESS - (t + 11))   # jg success
                + b"\xe9" + rel(t + 11, COND_NEXT)            # jmp condition_next
                + b"\x90" * 3)
    assert len(test_new) == len(test_orig)
    return [(BOOST_END, end_orig, end_new), (BOOST_TEST, test_orig, test_new)], b""


PAUSE_SAVE_OFF = 0x778a2   # fn_777a0 (the pause menu's right-side icons), mode 0: mov [ecx+0x28],ebp


def pause_save(cave):
    """SAVE in the normal pause menu (user): the pause object's icons (fn_777a0) copy a 4-icon template
    (0x20d1a0, 32 bytes each: page, ?, enabled, ...: CHANGE CHARACTERS, SAVE, READ GG-notebook, …); at a
    Graffiti Stop (mode 1, start_menu_mode_set(1, 1) from player_frame 0x8101c) all stay enabled, the normal
    pause (mode 0) zeroes icon 0's (+0x8) and icon 1's (+0x28) enabled. This drops the SAVE one (3 NOPs);
    CHANGE CHARACTERS stays greyed (it switches to the gang members loaded at a stop). The SAVE page (fn_78cc0,
    page 2 at 0x78e33) doesn't check the mode."""
    return [(PAUSE_SAVE_OFF, bytes.fromhex("896928"), bytes.fromhex("909090"))], b""


PATCHES = {"key_recorder": key_recorder, "pause_save": pause_save, "cross_chapter": cross_chapter, "boost_count": boost_count, "enemy_drops": enemy_drops, "garage_page": garage_page, "garage_challenges": garage_challenges,
           "skip_intro": skip_intro, "skip_cutscenes": skip_cutscenes, "menu_label": menu_label,
           "kill_combo": kill_combo}


def va_to_off(xbe_path):
    x = Xbe(xbe_path)
    def f(va):
        for name, sva, vs, raw, rs in x.sections:
            if sva <= va < sva + min(vs, rs):
                return raw + va - sva
        raise ValueError(f"{va:#x} not in the file")
    return f


def patch_file(src, dst, names):
    data = bytearray(open(src, "rb").read())
    off = va_to_off(src)
    base, headers = struct.unpack_from("<2I", data, BASE_OFF)
    if any(n == "key_recorder" or n[0] == "key_recorder" for n in names):
        names = [(n, True) if n == "kill_combo" else n for n in names]
    for n in names:   # a name, or (name, args...) for a patch with parameters ("menu_label", text)
        args = ()
        if isinstance(n, (tuple, list)):
            n, args = n[0], tuple(n[1:])
        cave_off = (headers + 15) & ~15
        edits, cave = PATCHES[n](base + cave_off, *args)
        if cave_off + len(cave) > PAGE or any(data[cave_off:cave_off + len(cave)]):
            raise ValueError(f"{n}: no free room after the XBE header ({headers:#x})")
        for va, orig, new in edits:
            o = off(va)
            if data[o:o + len(orig)] != orig:
                raise ValueError(f"{n}: unexpected bytes at {va:#x} (patched already, or another XBE)")
            data[o:o + len(new)] = new
        if cave:
            data[cave_off:cave_off + len(cave)] = cave
            headers = cave_off + len(cave)
            struct.pack_into("<I", data, HEADERS_SIZE_OFF, headers)
    open(dst, "wb").write(data)
    return dst


IMAGE_SIZE, SECTIONS = 0x10C, 0x11C   # SizeOfImage; section count, section headers address


def add_section(data, name, payload, flags=0x7):
    """data (bytearray, an XBE) + a new section holding payload, at the next page after the
    last section (returns its VA). The section header table is moved into the free space
    after the headers (field 0x120 points at it) with the new 56-byte entry, its name and
    two zero page-reference counters; SizeOfHeaders / SizeOfImage grow; the raw data goes
    at the end of the file (page-aligned). flags 7 = writable, preload, executable. Run it
    after the patches that put caves after the headers."""
    base, headers = struct.unpack_from("<2I", data, BASE_OFF)
    n, sh = struct.unpack_from("<2I", data, SECTIONS)
    secs = [struct.unpack_from("<9I", data, sh - base + 56 * i) for i in range(n)]
    va = (max(v + vs for _, v, vs, *_ in secs) + PAGE - 1) & ~(PAGE - 1)
    raw = (len(data) + PAGE - 1) & ~(PAGE - 1)
    table = (headers + 15) & ~15
    name_off = table + 56 * (n + 1)
    refs_off = (name_off + len(name) + 1 + 3) & ~3
    end = refs_off + 4
    if end > PAGE or any(data[table:end]):
        raise ValueError(f"add_section: no room after the headers ({headers:#x})")
    data[table:table + 56 * n] = data[sh - base:sh - base + 56 * n]
    struct.pack_into("<9I", data, table + 56 * n, flags, va, len(payload), raw, len(payload),
                     base + name_off, 0, base + refs_off, base + refs_off + 2)
    data[name_off:name_off + len(name) + 1] = name.encode() + b"\0"
    struct.pack_into("<2I", data, SECTIONS, n + 1, base + table)
    struct.pack_into("<I", data, HEADERS_SIZE_OFF, end)
    struct.pack_into("<I", data, IMAGE_SIZE, va + len(payload) - base)
    data.extend(b"\0" * (raw - len(data)))
    data.extend(payload)
    data.extend(b"\0" * ((-len(data)) % PAGE))
    return va


def main(argv):
    if len(argv) < 4:
        sys.exit(__doc__)
    patch_file(argv[1], argv[2], argv[3:])
    print(f"wrote {argv[2]} with {', '.join(argv[3:])}")


if __name__ == "__main__":
    main(sys.argv)
