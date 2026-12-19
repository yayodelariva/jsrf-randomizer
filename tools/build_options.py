"""The randomizer build's spec options (layouts/RANDO_*.json, rando_ingame.py build): one table. docs/randomizer.md "Test-only
spec options" says what each does.

A new on / off option = one line in SWITCHES (its C flag, or None when only the Python side uses it). A release spec
("release": true) may hold RELEASE_KEYS only, so a new option stays out of releases until it is added there.
"""

# spec key -> rando.c's u32 flag (1 = on)
SWITCHES = {
    "debug": "rd_debug",                  # the debug block + the logs
    "release": "rd_release",              # the logs without the debug text
    "label_always": "rd_label_always",    # the label on every frame, pixel font; needs "debug"
    # the rest: testing only, never a release
    "test_chapter": "rd_chapter_test",    # the Debugging Settings page, Start chapter, the test values
    "test_souls": "rd_soul_test",         # Back + D-pad sets the souls collected
    "crash_test": "rd_crash_test",        # LT + RT + D-pad Down + X crashes on purpose (rando_crash_filter)
    "bb_diag": "rd_bb_diag",              # the billboards' BB line
    "menu_debug": "rd_menu_dbg",          # the pause menu's flags on the debug block
    "pause_save": "rd_save_test",         # Save anywhere on at boot
    "stage_tour": "rd_stage_tour",        # RT + Back: the next small stage's mission
    "tut_cycle": "rd_tut_cycle",          # each New Game the next of the 13 tutorials
    "sky_cycle": "rd_sky_cycle",          # LT + D-pad cycles the sky atlases live
    "flame_lab": "rd_flame_lab",          # RT + D-pad knobs on the flame chick's fire
    "fire_colour": "rd_fire_test",        # her fire a new colour every 10 s
    "drone_lab": "rd_drone_lab",          # RT + D-pad knobs on the Terror Drone's laser effects
    "fight_bench": "rd_fb_bench",         # the 0812 boss pool by hand (RT + D-pad; ch8_pool.py)
    "boss_bench": None,                   # the boss / mini fights by hand (LT + RT + D-pad; bosses.py BS1): rd_bs
    "drone_marks": "rd_drone_marks",      # the mark tool's previews in every mission (drone_prep)
    "trace_marks": "rd_trace_marks",
    "fire_marks": "rd_fire_marks",
    "clutch_test": "rd_clutch_test",      # Start chapter 7 gives Clutch's soul too
    "ch1_end": "rd_ch1_end",              # Start chapter 1 loads 0195, Chapter 1's end (LC2)
    "gw_cycle": "rd_gw_cycle",            # LT + D-pad right / left in Clutch's round: the next / previous map
    "ch8_fire_oob": None,                 # the flame chick's whole route outside the map (rando_ingame.ch8_fire)
    "ch8_fire_fall": None,                # she walks 70000 to the player with no floor (IG88)
    "garam_void_cans": None,              # yellow cans along the out-of-bounds plane's border, to see it
    "no_kibo": None,                      # the Kibo Helicopters row hidden, the fight vanilla (v0.8)
}
# on only together with "test_chapter"
NEEDS_TEST_CHAPTER = {"fire_colour", "drone_lab", "fight_bench", "boss_bench"}
# spec key -> its value when the spec doesn't give one
VALUES = {
    "quicksave": True,    # the user's QS XBE + /QS savestates; false: the plain XBE
    "tag_sizes": True,    # false ships no size variants
    "sky_parts": 15,      # which parts of a borrowed sky pair: 1 sky model + _t.bin, 2 backdrop, 4 atlas item 21 (id 0x100), 8 item 22 (0x101)
    "gw_map": 0,          # e.g. 2700: every seed's round on that map
    "ch8_only": None,     # "arm", "fire" or "drone": a 0812 with that enemy alone (IG80)
    "test_ranks": {},     # {run: [5 thresholds]}, patched into the XBE: quick tests
}
RELEASE_KEYS = {"name", "label", "debug", "open_log", "label_always", "quicksave", "no_kibo", "release"}


class BuildOptions:
    """The options of the build under way (all at their defaults until use())."""

    def __init__(self):
        self._spec = {}

    def use(self, spec):
        if spec.get("release"):   # (user 2026-12-16: no debugging information on screen in a release)
            extra = sorted(set(spec) - RELEASE_KEYS)
            if extra or spec.get("quicksave", True):
                raise SystemExit(f"{spec['name']}: a release spec can't hold "
                                 f"{extra or 'the quicksave XBE (set quicksave: false)'}")
        self._spec = spec

    def on(self, key):
        SWITCHES[key]   # (a KeyError for a misspelt option)
        return bool(self._spec.get(key)) and (key not in NEEDS_TEST_CHAPTER or bool(self._spec.get("test_chapter")))

    def value(self, key):
        return self._spec.get(key, VALUES[key])

    def c_flags(self):
        """{rando.c flag: 0 / 1}."""
        return {flag: int(self.on(key)) for key, flag in SWITCHES.items() if flag}


OPTIONS = BuildOptions()
