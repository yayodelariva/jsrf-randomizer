"""Leftover debug: the "Key Data" input recorder, switched on (xbe_patch.py "key_recorder"; docs/executable.md, "Leftover debug").

New Game sets game kind 2 instead of 0 (story), so the session object (fn_4ecd0) starts at its state 0xa: the load screen
(Player 0-3, key numbers 0-99, Start; drawn over Now Loading), the level, a replay, the save screen. The files go to T:\\ (the
title's own writable drive) instead of D:\\ (the disc). The recorder never hides Now Loading (KD1): run 1's level-ready end
(0xd -> 0xe) and the recorded run (0xf) hide it. RT + Back (kill_combo's hook) ends run 1 (releases the level: state 0xe reloads
it, recorded) and the recorded run (-> the save screen). One function per hook below; the history of what failed is in them.
"""
import struct

from asm import GAME_OBJECT, GAME_PTR, JA, JAE, JB, JE, JMP, JNE, SLOT_GET, SLOT_SET, Asm, rel, u32

KEY_KIND = 0x7c324      # imm8 of New Game's "push 0; push 0xb; call game_slot_set" (0x7c327): the game kind
KEY_LEVEL_SLOT = 0x7c3c8  # imm8 of New Game's "push 1; push 3; call game_slot_set" (level slot 3 = 1: mssn0101)
KEY_PATH = 0x1cab38     # "D:\\Key%02d.dat", the recorder's file name (load 0x4f466, save 0x4f86a)
LOADING, HIDE_LOADING = 0x251f24, 0x667d0   # the Now Loading / transition object: 0x666f0 (a, b) shows it, 0x667d0 hides it
KEY_LEVEL_KIND = 0x516af  # fn_51630 (the level's destructor): "test eax,eax" on the game kind before handing over
KEY_DRAW = 0x4f9a0      # the session object's draw (vtable 0x1caaf8): the Player / save screens' text
FONT = 0x251d68         # the debug font object (the Player screen's, the main loop's overlay)
KEY_LOAD_SLOT = 0x4f4f2  # state 0xb's load: game_slot_set(0x14d + i, the file's buffer)
KEY_BUILD, KEY_BUILD_NEXT = 0xa84d5, 0xa854c   # game_object(0xb)'s update: build player k from its request / the loop's next
KEY_START = 0x4f555     # state 0xb (the Player screen), Start: "mov [esi+0x44],0xc"
KEY_RUN = 0x4f5b0       # state 0xf (the recorded run, kind 3): waits for game_object(9) to go
KEY_READY = 0x556c4     # 0xd -> 0xe "mov [esi+0x44],0xe" (7 bytes): run 1's level is ready (as story state 1)
# KD1 (no hide): the Player 0-3 screen draws over Now Loading, A starts the level, but Now Loading never goes. KD2-KD6
# hid it at 0xa -> 0xb (the real hide 0x667d0 or a soft one, with / without a show before or after fn_4e930): all ✘
# crash on A (the level start). KD7: no early hide, only the real one when the level is ready, as story mode.
KEY_LOADED = 0x4f4d7     # state 0xb's load: "lea edx,[eax+0x34]; mov [eax+0x2c],edx" (6 bytes; eax = the file's buffer)
KEY_SPAWN = 0x84710      # the skater's constructor fn_84200: "mov ecx,[esi+0x14]; mov edx,[esi]" before fn_836f0
KEY_SNAP = 0xa827f       # the spawn state's refresh, its end: "mov eax,[esp+0x14]; mov ecx,[esp+0x18]"

CONSTANTS = [(KEY_KIND, b"\x00", b"\x02"), (KEY_PATH, b"D:", b"T:"),
             # run 1 = mssn0196 (Chapter 1's opening: its cutscenes, skippable with the build's skip_cutscenes, then the Garage
             # 0100 at start 0) instead of the Garage tutorial 0101 (user: the tutorial takes too long). New Game's "push 1;
             # push 3; call game_slot_set" (0x7c3c7): level slot 3 = 96 (as rando.c's Start chapter). The load after run 1's
             # level is ready (0196 → 0100) is the recorded run: recorded in the Garage from start 0
             (KEY_LEVEL_SLOT, b"\x01", b"\x60"),
             # the level change in kind 2 (KD16-KD19: Now Loading forever, the new level at mission state 2, "req 0"): the
             # new level (game_object(0xa)) waits at state 2 (0x520d0: +0x44 set) until the old level's destructor (fn_51630)
             # sets it to 3 (0x51711), only in kind 0 ("test eax,eax; jne" at 0x516af on slot 0xb). "test al,0xfd" lets kinds
             # 0 and 2 through (the block also writes the level's area into 0x1fa05c, the in-memory save state)
             (KEY_LEVEL_KIND, b"\x85\xc0", b"\xa8\xfd")]
# a key file is loaded by the Player screen's Start into session +0x90 + 4 i, but not put in slot 0x14d + i there
# (0x4f4f2 "call game_slot_set" -> "add esp,8"): a stream in the slot at the first level load crashes (KD20-KD23:
# replay in run 1, replay in state 0xe (kind 3), type 1 or 2: ✘ black screen on A). The level-ready cave puts it
# in the slot instead, so the tutorial's own reload spawns the player with it, as a recording (KD20 ✔)
NO_LOAD_SLOT = (KEY_LOAD_SLOT, b"\xe8" + rel(KEY_LOAD_SLOT, SLOT_SET), b"\x83\xc4\x08\x90\x90")


def level_ready(a):
    """The record stream (state 0xe's, 0x5570b: 0x20034 bytes, the 0x34 header copied from game_object(0xb) +0x544 +
    0x34 i = the spawn state run 1 left there, type 2, +0x28 = 0, +0x2c = +0x34, +0x30 = 0; slot 0x14d + i) is
    built when run 1's level is ready (0xd -> 0xe, 0x556c4, 7 bytes: 0x556cb after it is a branch target), for each
    player with a character and no key file, and the session goes to story's in-level state 7 (0x4f0e0: a loader
    -> 4 -> 5 -> 6: the loader's level becomes object 9 -> 7; KD15 idled at 0x15: ✘ the tutorial's loader never
    finished, black screen). The next spawn (the tutorial's own reload) takes the stream: recorded. KD12-KD14: state 0xe's reload
    came too late (the loader's level spawned the player first: "rec 0") or, after releasing the level by hand,
    left only the backdrop."""
    edit = a.hook(KEY_READY, bytes.fromhex("c746440e000000"))
    a.add("535755 33db")                                         # push ebx/edi/ebp; xor ebx,ebx
    a.label("loop")
    a.add("837c9e6000")                                         # cmp [esi+0x60+ebx*4],0 (no character)
    a.short(JE, "next")
    a.add("837c9e7000")                                         # cmp [esi+0x70+ebx*4],0 (a key file)
    a.short(JNE, "loaded")
    a.add("6a04 68", u32(0x3000), "68", u32(0x20034), "6a00")
    a.call(0x145a2f)                                            # VirtualAlloc(0, size, 0x3000, 4)
    a.add("85c0")
    a.short(JE, "next")
    a.add("89849e90000000 8be8")                                # mov [esi+0x90+ebx*4],eax; mov ebp,eax
    a.game(GAME_OBJECT, 0xb)
    a.add("6bcb34 56 8db40844050000")                           # imul ecx,ebx,0x34; push esi; lea esi,[eax+ecx+0x544]
    a.add("8bfd b90d000000 f3a5 5e")                            # mov edi,ebp; mov ecx,0xd; rep movsd; pop esi
    a.add("c7450002000000 33c0 894528 894530")                  # [ebp] = 2; [ebp+0x28] = [ebp+0x30] = 0
    a.add("8d4534 89452c")                                      # lea eax,[ebp+0x34]; mov [ebp+0x2c],eax
    a.label("set slot")
    a.add("55 8d834d010000")                                    # push ebp; lea eax,[ebx+0x14d]
    a.slot_set()
    a.short(JMP, "next")
    a.label("loaded")                                           # a key file: its buffer (type 1 = replay)
    a.add("8bac9e90000000 85ed")                                # mov ebp,[esi+0x90+ebx*4]; test ebp,ebp
    a.short(JNE, "set slot")
    a.label("next")
    a.add("43 83fb04")                                          # inc ebx; cmp ebx,4
    a.jcc(JB, a.va + a.labels["loop"])
    a.add("5d5f5b", "c7464407000000")                           # pop ebp/edi/ebx; mov [esi+0x44],7 (story's in-level state)
    a.add("8b0d", u32(LOADING), "5e")                           # mov ecx,[0x251f24]; pop esi
    a.jmp(HIDE_LOADING)                                         # (the hide; its ret = ours)
    return edit


def start_pressed(a):
    """A key file for player 0 (session +0x70 != 0): played as the attract demo plays its streams (0x7ba40: kind 1,
    slots 0x14d + i, fn_4e930(slot 2, slot 3, 0), fn_55530(1)), from the Player screen's Start (0x4f555 "mov
    [esi+0x44],0xc", 7 bytes; 0x4f555 is a branch target, 0x4f55c after it isn't) -> state 0xf (waits for the level
    to go; RT + Back -> the save screen); else run 1 (state 0xc). KD20-KD26: the recorder's kinds 2 / 3 crash with a stream at
    the first load or after the replay starts (KD25-KD26 breadcrumbs: the first records play, then the crash).
    Every player's stream slot (0x14d + i) is set first: its key file's buffer, else 0. The title's attract demo
    leaves its own streams in slots 0x14d-0x150 (playdemo00.dat, freed since): KD28's breadcrumbs showed a second
    replay player (slot 1, header game_object(0xb) +0x578) reading a dangling pointer into Key01's buffer = the
    crash in every replay (KD20-KD27)"""
    run_1 = "c746440c000000"                                    # mov [esi+0x44],0xc
    edit = a.hook(KEY_START, bytes.fromhex(run_1))
    a.add("60 33db")                                            # pushad; xor ebx,ebx
    a.label("slots")
    a.add("8b849e90000000")                                     # mov eax,[esi+0x90+ebx*4] (the buffer)
    a.add("837c9e7000 7502 33c0")                               # cmp [esi+0x70+ebx*4],0; jne +2; xor eax,eax
    a.add("50 8d834d010000")                                    # push eax; lea eax,[ebx+0x14d]
    a.slot_set()
    a.add("43 83fb04")                                          # inc ebx; cmp ebx,4
    a.short(JB, "slots")
    a.add("61", "837e7000")                                     # popad; cmp [esi+0x70],0
    a.short(JNE, "replay")
    a.add(run_1)
    a.short(JMP, "back")
    a.label("replay")
    a.add("60 6a01 6a0b 8b0d", u32(GAME_PTR))                   # pushad; game slot 0xb (the kind) = 1
    a.call(SLOT_SET)
    a.add("6a00")
    for slot in (3, 2):                                         # fn_4e930(slot 2, slot 3, 0) (cdecl)
        a.game(SLOT_GET, slot)
        a.add("50")
    a.call(0x4e930)
    a.add("83c40c", "6a01")                                     # fn_55530(1) (cdecl)
    a.call(0x55530)
    a.add("83c404 61 c746440f000000")                           # add esp,4; popad; mov [esi+0x44],0xf
    a.label("back")
    a.jmp(KEY_START + 7)                                        # 0x4f55c
    return edit


def recorded_run(a):
    """State 0xf's entry (9 bytes, no branch into them): Now Loading hidden once the level is ready (game_object(9)
    +0x48 >= 2, as story state 1) and still shown ([0x251f24] +0x98)."""
    orig = bytes.fromhex("568bf18b0d") + u32(GAME_PTR)           # push esi; mov esi,ecx; mov ecx,[game_ptr]
    edit = a.hook(KEY_RUN, orig)
    a.add("51")                                                 # push ecx
    a.game(GAME_OBJECT, 9)                                      # the level
    a.add("85c0")
    a.short(JE, "shown")
    a.add("83784802")                                           # cmp [eax+0x48],2
    a.short(JB, "shown")
    a.add("8b0d", u32(LOADING), "83b99800000000")               # mov ecx,[0x251f24]; cmp [ecx+0x98],0
    a.short(JE, "shown")
    a.call(HIDE_LOADING)
    a.label("shown")
    a.add("59", orig)                                           # pop ecx; the 9 bytes
    a.jmp(KEY_RUN + len(orig))
    return edit


COPY_STATE = "8d7204 83c704 b909000000 f3a5"   # lea esi,[edx+4]; add edi,4; mov ecx,9; rep movsd: the spawn state into the buffer


def exact_spawn(a):
    """The exact spawn (KD40): the skater's constructor fn_84200 places the skater from its stream header with
    fn_836f0(header, entry +0x14) (0x84719; the stream code calls it again after writing the header, 0xa78f2 /
    0x91b8f). esi = the spawn entry, [esi] = the header (game_object(0xb) +0x544 + 0x34 i, the working copy; its
    +0x2c = the stream's records = its buffer + 0x34, which fn_a61c0 reads, 0xa6234). For a recording (type 2)
    its +4-+0x27 are copied into the buffer then and the buffer's +0x30 set (first_frame then skips): the replay's fn_836f0
    gets the same values. (The recording after 0196 spawned at the origin = a zero header there.) Hook 0x84710, 5 bytes, no
    branch into them. Then the recording's character (KD41, user: keydemo.py reads it instead of --chars): player k = (header -
    game_object(0xb) - 0x544) / 0x34, its character = game slot 0xd + k (New Game: 6 = Yoyo); the buffer's +0x30 =
    0x100 + the id (keydemo.py: (+0x30 & ~0xff) == 0x100), else stays 1."""
    orig = bytes.fromhex("8b4e148b16")
    edit = a.hook(KEY_SPAWN, orig)
    a.add("60 8b16 85d2")                                       # pushad; mov edx,[esi]; test edx,edx
    a.short(JE, "spawned")
    a.add("833a02")                                             # cmp dword [edx],2
    a.short(JNE, "spawned")
    a.add("8b7a2c 85ff")                                        # mov edi,[edx+0x2c]; test edi,edi
    a.short(JE, "spawned")
    a.add("83ef34 8d4734 39472c")                               # sub edi,0x34 (the buffer); lea eax,[edi+0x34]; cmp [edi+0x2c],eax
    a.short(JNE, "spawned")
    a.add("8bdf c7473001000000", COPY_STATE)                    # mov ebx,edi; mov dword [edi+0x30],1 (done)
    a.add("8bea")                                               # mov ebp,edx
    a.game(GAME_OBJECT, 0xb)
    a.add("85c0")
    a.short(JE, "spawned")
    a.add("8bcd 2bc8 81e944050000")                             # mov ecx,ebp; sub ecx,eax; sub ecx,0x544
    a.add("8bc1 33d2 b934000000 f7f1 83f804")                   # mov eax,ecx; xor edx,edx; mov ecx,0x34; div ecx; cmp eax,4
    a.short(JAE, "spawned")
    a.add("83c00d 50 8b0d", u32(GAME_PTR))                      # add eax,0xd; push eax; mov ecx,[game_ptr]
    a.call(SLOT_GET)
    a.add("3dff000000")                                         # cmp eax,0xff (also -1 = none)
    a.short(JA, "spawned")
    a.add("0d00010000 894330")                                  # or eax,0x100; mov [ebx+0x30],eax
    a.label("spawned")
    a.add("61", orig)
    a.jmp(KEY_SPAWN + len(orig))
    return edit


def first_frame(a):
    """The fallback (KD35-KD39), if the constructor's copy didn't happen: the header's +4-+0x27 (the spawn state: +8 the angle,
    +0xc-+0x14 the position, +0x1c the area id) snapshotted once, on the recorded run's first refreshed frame. The game
    refreshes the working copy ([esi+0x8d0] = game_object(0xb) +0x544 + 0x34 i) from the skater (game_object([esi+0x8d4]) +0xca4
    position, +0xcd4 angle, ...) every frame at 0xa8182-0xa827c, after the record step: hooked at its end 0xa827f (8 bytes;
    0xa827f is a branch target, nothing jumps into 0xa8280-0xa8286). Recording only ([esi+0x8b4] == 2); the buffer =
    [esi+0x58] (the current record) - 8 [esi+0x54] (records so far) - 0x2c, checked by its +0x2c == buffer + 0x34; its +0x30 (0
    from the stream build) = 1 once done (keydemo.py clears it). KD22-KD31 copied the header at state 0x10 = the run's END
    (KDM20: the replay spawned there); KD32 at the first record write (0xa7f88) = before the first refresh: a zero header.
    Not yet while the position is all zero (the skater not made on the first frames: 0xa817c skips the refresh, the
    working copy stays zero, KD34). The first refreshed frame = the spawn after one frame of fall (KD35: (0, -0.043,
    0) in the Garage after 0196). KD36-KD38 waited longer (|x| / |z| > 1, the 2nd record): the snapshot then had the
    skater already landed (y -9) = the replay starts on the floor while the recording fell first: out of step
    (KDM23 ✔ the place, ✘ the moves drift; KDM25 = the KD38 recording with y 0)"""
    orig = bytes.fromhex("8b4424148b4c2418")
    edit = a.hook(KEY_SNAP, orig)
    a.add("60 83beb408000002")                                  # pushad; cmp [esi+0x8b4],2
    a.short(JNE, "kept")
    a.add("8b96d0080000 85d2")                                  # mov edx,[esi+0x8d0]; test edx,edx
    a.short(JE, "kept")
    a.add("8b420c 0b4210 0b4214")                               # x | y | z == 0: not yet
    a.short(JE, "kept")
    a.add("8b4654 c1e003 8b7e58 2bf8 83ef2c")                   # eax = [esi+0x54]*8; edi = [esi+0x58]-eax-0x2c
    a.add("8d4734 39472c")                                      # lea eax,[edi+0x34]; cmp [edi+0x2c],eax
    a.short(JNE, "kept")
    a.add("837f3000")                                           # cmp dword [edi+0x30],0
    a.short(JNE, "kept")
    a.add("c7473001000000", COPY_STATE)                         # mov dword [edi+0x30],1
    a.label("kept")
    a.add("61", orig)                                           # popad; the 8 bytes
    a.jmp(KEY_SNAP + len(orig))
    return edit


def loaded_as_record(a):
    """KD23 (a split test): a loaded key file marked type 2 (record) instead of 1: no crash on A = the crash is the replay
    itself (KD20-KD22: ✘ black screen on A with a key file)."""
    orig = bytes.fromhex("8d503489502c")
    edit = a.hook(KEY_LOADED, orig)
    a.add(orig, "c70002000000")                                 # the 6 bytes; mov dword [eax],2
    a.jmp(KEY_LOADED + 6)
    return edit


def no_stale_player(a):
    """A stale replay player skipped (KD28-KD30 breadcrumbs: game_object(0xb)'s update built two players from spawn
    requests, slot 0x6d (player 0, Key01) and **0x6e (player 1, type 1, a stream pointer 0x8c1a70 that isn't
    Key01's: stale)**): at 0xa84d5 (about to build player k = ebx - 0xad from its request; esi = the entry,
    [esi] = the header, [[esi]] = the type), a type-1 stream for k = 1-3 whose Player-screen row is "Nothing"
    (session game_object(8) +0x60 + 4k == 0) jumps to the loop's next (0xa854c: clears slots 0x6d + k / 0x8d + k)."""
    orig = bytes.fromhex("8b4c24148d835fffffff")                 # mov ecx,[esp+0x14]; lea eax,[ebx-0xa1]
    edit = a.hook(KEY_BUILD, orig)
    a.add("60 9c 8dbb53ffffff", "83ff01")                       # pushad; pushfd; lea edi,[ebx-0xad] (k); cmp edi,1
    a.short(JB, "go")
    a.add("83ff03")                                             # cmp edi,3
    a.short(JA, "go")
    a.add("8b16 833a01")                                        # mov edx,[esi]; cmp dword [edx],1
    a.short(JNE, "go")
    a.game(GAME_OBJECT, 8)                                      # the session
    a.add("85c0")
    a.short(JE, "go")
    a.add("837cb86000")                                         # cmp [eax+0x60+edi*4],0
    a.short(JNE, "go")
    a.add("9d61")                                               # popfd; popad
    a.jmp(KEY_BUILD_NEXT)                                       # (skip)
    a.label("go")
    a.add("9d61", orig)                                         # popfd; popad; the 10 bytes
    a.jmp(KEY_BUILD + len(orig))
    return edit


DEBUG_TEXT = b"KD st %x kind %d lvl %x ldr %x rec %d n %x h %x %x %x ls %x ms %x req %x %x %x\0"


def debug_line(a):
    """The debug line, drawn by the session's draw (0x4f9a0, "sub esp,0x400", 6 bytes, the function's entry) with the
    recorder's own font object [0x251d68] (shows over Now Loading, as the Player screen; KD10-KD17 drew it from the
    update with fn_3d5d0: not over Now Loading): style [vt+0xc](font, 0x14, colour) (stdcall), then printf
    [vt+0x20](font, x, y, fmt, ...) (cdecl, as the main loop's overlay 0x13e3a): "KD st <state> kind <slot 0xb>
    lvl <obj 9> ldr <obj 0xa> rec <obj 0xb +0x544> n <+0x56c> ls <obj 0xa +0x48> ms <obj 0xa +0x5c> req <obj 7
    +0x44 busy> <+0x48 type> <+0x4c arg>" (KD18: the new level at mission state 2 = waits for cut_busy() == 0)."""
    orig = bytes.fromhex("81ec00040000")
    edit = a.hook(KEY_DRAW, orig)
    a.add("60 a1", u32(FONT), "85c0")                           # pushad; mov eax,[font]; test eax,eax
    skip = len(a.code)
    a.add("0f8400000000")                                       # jz skip
    a.add("8b10 6aff 6a14 50 ff520c")                           # mov edx,[eax]; push -1; push 0x14; push eax; call [edx+0xc]
    pushes = 0
    # the scene / load request object (cut_busy = +0x44; +0x48 type, +0x4c arg); the loader; the record header (its +8 / +0xc /
    # +0x1c: the angle, x, the 0x41ed field): each field pushed, last first, 0 if no object
    for obj, offs in ((7, (0x44, 0x48, 0x4c)), (0xa, (0x48, 0x5c)), (0xb, (0x544, 0x56c, 0x54c, 0x550, 0x560))):
        a.game(GAME_OBJECT, obj)
        a.add("85c0")
        a.short(JE, f"no {obj}")
        a.add(*(b"\xff\xb0" + u32(o) for o in reversed(offs)))
        a.short(JMP, f"after {obj}")
        a.label(f"no {obj}")
        a.add(b"\x6a\x00" * len(offs))
        a.label(f"after {obj}")
        pushes += len(offs)
    for fn, n in ((GAME_OBJECT, 0xa), (GAME_OBJECT, 9), (SLOT_GET, 0xb)):
        a.game(fn, n)
        a.add("50")
        pushes += 1
    a.add("8b4424", bytes([4 * pushes + 0x18]), "ff7044")       # mov eax,[esp+..] (pushad's ecx: the session); push [eax+0x44] (the state)
    fmt = len(a.code) + 1
    a.add("6800000000", "6a28 6a32")                            # push fmt; push y 40; push x 50
    a.add("a1", u32(FONT), "50 8b10 ff5220")                    # mov eax,[font]; push eax; call [vt+0x20]
    a.add("83c4", bytes([4 * (pushes + 5)]))                    # add esp,args (cdecl)
    struct.pack_into("<i", a.code, skip + 2, len(a.code) - (skip + 6))
    a.add("61", orig)                                           # skip: popad; sub esp,0x400
    a.jmp(KEY_DRAW + len(orig))
    struct.pack_into("<I", a.code, fmt, a.here)
    a.add(DEBUG_TEXT)
    return edit


def key_recorder(cave, test=None):
    """The patch: (its edits, the code at `cave`). test "loaded_as_record": KD23's split test. The recorded run's end (state 0xf
    waits for game_object(9) to go; nothing ends it in the Garage, KD8): RT + Back, checked in kill_combo's pad-poll hook (KD9
    checked it here at state 0xf's entry 0x4f5b0: ✘ nothing).
    (KD25-KD31 breadcrumb files T:\\K<nnn><x>.txt from hooks at 0xa8028 D / 0xa6b10 G / 0xa8646 C / 0xa8057 H, and
    earlier A 0xa6980 / B 0xa61c0 / E 0x58a8e / F 0xa80d1: removed in KD41 for room; docs/executable.md has the findings)"""
    a = Asm(cave)
    hooks = [level_ready, start_pressed, recorded_run, exact_spawn, first_frame]
    if test == "loaded_as_record":
        hooks.append(loaded_as_record)
    hooks += [no_stale_player, debug_line]
    return CONSTANTS + [NO_LOAD_SLOT] + [hook(a) for hook in hooks], bytes(a.code)
