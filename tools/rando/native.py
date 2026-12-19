"""The payload compiled for this machine (check, cspoiler)."""
import ctypes
import os
import subprocess

from build_options import OPTIONS
from rando.settings import RD_GANG_KEYS, RD_OPTS, RD_POOL, RD_SITES, RD_TAGB, ROOT, SOUL_POOL, TOOLS
from rando.prep.enemies import KIBO_N
from rando.prep.clutch import CLUTCH_HUNT_N, CLUTCH_ROOM
from rando.prep.tags import TAG_IDS
from rando.prep.stats import trick_bank
from rando.prep.names import NT_SCENES, NT_SITES, NT_TALKS, NT_TXT
from rando.stats import RD_BAR_KEYS
from rando.fill import RD_SP_SIZE, fill


def cspoiler(seed, opt, so=None):
    """The game's own spoiler log (rando.c rando_spoiler_text, SPOILER.TXT since v0.9) for seed + settings, run natively."""
    so = so or native()
    run = Run(1, seed, (ctypes.c_uint8 * RD_OPTS)(*(list(opt) + [0] * RD_OPTS)[:RD_OPTS]))
    ctypes.memmove(ctypes.addressof(Run.in_dll(so, "rando_cur")), ctypes.addressof(run), ctypes.sizeof(Run))
    buf = ctypes.create_string_buffer(1 << 18)
    n = so.rando_spoiler_text(ctypes.byref(run), buf, len(buf))
    return buf.raw[:n].decode("latin-1").replace("\r\n", "\n")


def native():
    lib = os.path.join(ROOT, "out", "rando_native.so")
    src = os.path.join(TOOLS, "recolour", "recolour.c")
    subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-w", "-o", lib, src], check=True)
    so = ctypes.CDLL(lib)
    syms = {}
    sizes = {"rd_can_set": 1000, "rd_soul_set": 1000, "rd_tape": 1024, "rd_soul_pool": 16 * SOUL_POOL * 12, "rd_soul_pool_n": 16, "rd_tag_set": 1000, "rd_tag_levels": 16 * (4 + TAG_IDS), "rd_tag_var": 16 * TAG_IDS, "rd_tag_bar": 16 * TAG_IDS * 2, "rd_sites": 8 * RD_SITES, "rd_names": 384, "rd_nt_sites": 8 * NT_SITES, "rd_nt_talks": 8 * NT_TALKS, "rd_nt_txt": NT_TXT, "rd_nt_scenes": 8 * NT_SCENES,
             "rd_unlock_table": 56, "rd_char_list": 96, "rd_node_pool": RD_POOL, "rd_tr_pool": RD_POOL,
             "rd_starters": RD_POOL, "rd_tut_steps": 64, "rd_tut_texts": 2048, "rd_fights": 12 * 128,
             "rd_kind_files": 192, "rd_ring": 240, "rd_arch_offs": 192, "rd_arch_vals": 16 * 96 * 4,
             "rd_arch_own": 24, "rd_arch_block": 96, "rd_arch_check": 96, "rd_arch_count": 4,
             "rd_bar_off": 4, "rd_bar_stat": 8, "rd_bar_stat2": 8, "rd_bar_n": 8, "rd_bar_key": 7 * 4 * RD_BAR_KEYS, "rd_bar_key2": 7 * 4 * RD_BAR_KEYS, "rd_bar_val": 7 * 4 * RD_BAR_KEYS, "rd_bar_check": 8,
             "rd_goals": 212 * 12, "rd_chals": 24 * 192, "rd_chal_van": 48 * 20, "rd_chal_row": 48 * 20,
             "rd_chal_ptr": 48 * 20, "rd_chal_lo": 2 * 48 * 5, "rd_chal_hi": 2 * 48 * 5,
             "rd_trick_pool": 96, "rd_trick_n": 4, "rd_trick_nx": 4, "rd_ch8_group": 4, "rd_ch8_never": 4, "rd_ch8_and": 8, "rd_stage_list": 16, "rd_ch8_radio": 4, "rd_ch8_radio_delay": 4, "rd_ch8_n": 4, "rd_ch8_files": 8, "rd_ch8_nfiles": 4, "rd_ch8_nav": 8, "rd_ch8_air": 8, "rd_fb_picks": 32 * 32, "rd_fb_words": 32 * 48, "rd_fb_n": 4, "rd_trick_idx": 150, "rd_trick_drop": 150, "rd_banners": 12 * 64, "rd_tech": 128,
             "rd_tagb": 36 * RD_TAGB, "rd_gang_keys": 8 * RD_GANG_KEYS, "rd_char_icon": 24,
             "rd_tanks": 68 * 8, "rd_army": 40, "rd_bs": 9 * 88, "rd_bs_n": 4, "rd_spot": 2 * 36, "rd_kibo": 44 + 4 * KIBO_N, "rd_kibo_row": 4, "rd_clutch": 4 + 96 + 16 * 24 + 8 * 12 + 48 + 3 * CLUTCH_ROOM, "rd_chunt": 28 * CLUTCH_HUNT_N, "rd_gw": 4 + 20 * 3, "rd_clutch_test": 4, "rd_ch1_end": 4, "rd_gw_force": 4, "rd_gw_cycle": 4, "rd_drones": 28, "rd_practice": 4, "rd_bb_n": 4,
             "rd_slots": 40 * 48, "rd_slot_n": 4, "rd_tokyo": 16, "rd_map_levels": 8 * 16, "rd_door_ex": 16 * 320, "rd_routes": 4 * 16, "rd_gates": 16 * 16, "rd_guides": 8 * 1024, "rd_guide_kind": 64, "rd_slot_kind": 48, "rd_stories": 20 * 4, "rd_skates": 12 * 256, "rd_bounce": 48 * 8 * 12, "rd_skate_out": 48 * 8 * 12, "rd_door_lbl": 48 * 14, "rd_lvl_name": 64 * 12, "rd_sp": RD_SP_SIZE}
    for name in sizes:
        syms[name] = ctypes.addressof(ctypes.c_char.in_dll(so, name))
    for name, a in syms.items():   # (each table filled on its own: a bytearray per symbol)
        blob = bytearray(sizes[name])
        fill_one = {name: 0}
        fill(fill_one, Window(blob, sizes[name]), 0)
        ctypes.memmove(a, bytes(blob), sizes[name])
    so.rd_kibo_row_fix = ctypes.c_uint32.in_dll(so, "rd_kibo_row")   # (the zero fill above hid Kibo Helicopters from the C
    so.rd_kibo_row_fix.value = 0 if OPTIONS.on("no_kibo") else 1                # since "no_kibo" (v0.8): rando.c's own 1, as the build)
    so._trick_bank = ctypes.create_string_buffer(trick_bank()[0])   # (RdTricks.bin: no files here, rando.c rd_trick_mem)
    ctypes.c_void_p.in_dll(so, "rd_trick_mem").value = ctypes.addressof(so._trick_bank)
    return so


class Window:
    """fill()'s buffer for one table: writes to other symbols are dropped."""
    def __init__(self, blob, n):
        self.blob, self.n = blob, n

    def __setitem__(self, k, v):
        if k.start == 0:
            assert len(v) <= self.n, (len(v), self.n)
            self.blob[0:len(v)] = v


class Run(ctypes.Structure):
    _fields_ = [("active", ctypes.c_uint32), ("seed", ctypes.c_uint32), ("opt", ctypes.c_uint8 * RD_OPTS),
                ("tag_mark", ctypes.c_uint8 * 16), ("igt", ctypes.c_uint32), ("igt_skip", ctypes.c_uint32)]   # (igt: the IGT Timer's frames, bit 31 = stopped, v0.8)
