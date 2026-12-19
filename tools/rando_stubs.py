"""The stubs of the randomizer's hooks: the few bytes a hook jumps to, which call the C function (tools/recolour/rando/) and
go back to the game. recolour.py menu_build places one per hook.

Most hooks take the same stub (call_stub: save the registers, call rando_<kind>, restore, the moved bytes, back); SPECIAL
holds the ones with their own code."""
import struct

from asm import GAME_PTR, JE, JNE, SLOT_SET, Asm, u32

PUSH = {**dict.fromkeys(("mission", "player_bin", "stage_chunk", "stage_obj", "enemy_dat", "stage_disp", "switch_done", "action",
                         "igt", "radio_end"), b"\x56"),                          # (the kinds' C argument: push esi /
        "talk": b"\x53", **dict.fromkeys(("event", "radio", "notice"), b"\x55")}   # ebx / ebp, the object)


class Stub(Asm):
    """A stub at `at` for the hook at `site`, whose moved bytes are orig; syms: the C code's symbols, prefix + kind = its
    function."""

    def __init__(self, kind, at, syms, site, orig, prefix):
        super().__init__(at)
        self.kind, self.syms, self.site, self.orig = kind, syms, site, orig
        self.fn = prefix + kind

    def flag(self, name):
        """cmp dword [name],0"""
        self.add(b"\x83\x3d" + u32(self.syms[name]) + b"\x00")

    def back(self, at=None):
        """On with the game after the moved bytes (or at `at`)."""
        self.jmp(self.site + len(self.orig) if at is None else at)


def new_game(s):   # (only New Game runs these 9 bytes: 0x7c3f8 is also another choice's jump target)
    s.add("6a066a0d")                              # push 6; push 0xd (ecx = the game)
    s.call(SLOT_SET)
    s.add("60")
    s.call(s.syms[s.fn])
    s.add("61")
    s.back()


def rank(s):       # rd_rank = [esi+0x74] | [esi+0x78] (Jet Tech / the time modes; 5 = Jet), then the cmp / jne
    s.add("8b46740b4678a3", u32(s.syms["rd_rank"]))
    s.add("395e5c7505")                            # cmp [esi+0x5c],ebx; jne +5
    s.back(s.site + 5)                             # (equal: on at 0x738a8)
    s.back(s.site + 5 + s.orig[4])                 # (the jne's target 0x738b6)


def open_file(s):  # jmp rando_open; the trampoline (the 6 moved bytes, jmp back) at +8 = rd_open_tramp
    s.jmp(s.syms["rando_open"])
    s.add("909090", s.orig)
    s.back()


def load_fail(s):  # rando_load_fail(esi = the loader, edi = the size, its path = [esp+0x358] = fn_25dd0's arg 1)
    s.add("60" "ffb42478030000" "57" "56")         # pushad; push [esp+0x378]; push edi; push esi
    s.call(s.syms["rando_load_fail"])
    s.add("83c40c61", s.orig)                      # add esp,12; popad; the moved inc
    s.back()


def level_exit(s):  # push esi; mov esi,[esp+8] (k); k = rando_exit(ecx = the mission, k)
    s.add(s.orig, "605651")                        # (the moved bytes); pushad; push esi; push ecx
    s.call(s.syms["rando_exit"])
    s.add("83c4088944240461")                      # add esp,8; mov [esp+4],eax (esi); popad
    s.back()


def pause_icon(s):  # cmp [flag],0; jne +3; the icon's greying (3 bytes); the next instruction; back
    s.flag("rd_" + s.kind)
    s.add("7503", s.orig)
    s.back()


def pause_list(s):  # sub eax,ebp; mode 0: rd_pause_chars ? the list : skip it; mode 1: the list; else on at 0x78918
    LIST, SKIP, OTHER = 0x7890a, 0x78911, 0x78918
    s.add("2bc5")                                  # sub eax,ebp
    s.short(JE, "mode0")
    s.add("48")                                    # dec eax
    s.jcc(JNE, OTHER)
    s.jmp(LIST)
    s.label("mode0")
    s.flag("rd_pause_chars")
    s.jcc(JE, SKIP)
    s.jmp(LIST)


def seen(s):       # seen (ZF clear) or rd_skip_cut: return 1, else 0 (ret 4; the flags of fn_3a8c0's test)
    s.short(JE, "not seen")
    s.label("yes")
    s.add("b801000000" "c20400")                   # mov eax,1; ret 4
    s.label("not seen")
    s.flag("rd_skip_cut")
    s.short(JNE, "yes")
    s.add("33c0" "c20400")                         # xor eax,eax; ret 4


def gw_count(s):   # mov eax,[rd_gw_count]; mov [edi+0x47c],eax; back (eax is dead there: the next call's result)
    s.add("a1", u32(s.syms["rd_gw_count"]), "89877c040000")
    s.back()


def stop_spray(s):  # pushad; push ebx; push edi; call; add esp,8; popad; the cmp; jb 0x8dd94; jmp 0x8dd83
    s.add("605357")
    s.call(s.syms["rando_stop_spray"])
    s.add("83c40861", s.orig[:7])
    s.add(b"\x0f\x82" + struct.pack("<i", s.site + 9 + s.orig[8] - (s.here + 6)))
    s.back(s.site + 9)


def zcache(s):     # pushad; push ebp (the D: path); call; add esp,4; test eax,eax; popad;
    s.add("6055")  # jz the disc read (0x25edc, the jne's target); jmp the Z: try (0x25dfe)
    s.call(s.syms[s.fn])
    s.add("83c40485c061")
    s.jcc(JE, s.site + 10 + struct.unpack_from("<i", s.orig, 6)[0])
    s.back(s.site + 10)


def norail(s):     # rd_norail on and arg 1 = the player's +0x1e0: no rail (xor eax,eax; ret 0x24); else the query
    s.flag("rd_norail")                            # (eax is free at the entry: the query sets it at 0x18926)
    s.short(JE, "on")
    s.add("a1", u32(GAME_PTR))                     # mov eax,[game_ptr]
    s.add("8b8048010000" "05e0010000" "3b442404")  # mov eax,[eax+0x148] (the player); add eax,0x1e0; cmp eax,[esp+4]
    s.short(JNE, "on")
    s.add("31c0" "c22400")                         # xor eax,eax; ret 0x24
    s.label("on")
    s.add(s.orig)                                  # sub esp,0x13c
    s.back()


SPECIAL = {"new_game": new_game, "rank": rank, "open": open_file, "load_fail": load_fail, "exit": level_exit,
           "pause_save": pause_icon, "pause_chars": pause_icon, "pause_list": pause_list, "seen": seen, "gw_count": gw_count,
           "stop_spray": stop_spray, "zcache": zcache, "norail": norail}


def call_stub(s, chain):
    arg = PUSH.get(s.kind, b"")
    s.add("60", arg)                               # pushad (; push it)
    s.call(s.syms[s.fn])
    s.add("83c404" if arg else "", "61")           # (add esp,4); popad
    if s.kind == "pad":
        s.add(s.orig, "c3")                        # the epilogue; ret
    elif chain is not None:
        s.jmp(chain)
    else:
        s.add(s.orig)
        s.back()


def rando_stub(kind, at, syms, site, orig, chain=None, prefix="rando_"):
    """The stub's bytes. chain: the QS XBE's own hook at the site (its jmp's target): the stub ends in a jump there instead
    of the replayed instruction (the QS code runs it and jumps back itself)."""
    s = Stub(kind, at, syms, site, bytes.fromhex(orig), prefix)
    if kind in SPECIAL:
        SPECIAL[kind](s)
    else:
        call_stub(s, chain)
    return bytes(s.code)
