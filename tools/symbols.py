"""Names for known default.xbe addresses (VA), collected from docs/executable.md,
docs/testruns.md and docs/challenges_tapes.md. Used by tools/dis.py to annotate
disassembly. Add a name here whenever a new function or object is identified.

The quicksave XBE has the same game code at the same addresses.
"""

SYMBOLS = {
    # ---- event graph ----
    0x39d40: "node_inputs_met",          # checks a node's input signal list
    0x39d80: "signals_apply",            # (list, count): switch a node's outputs
    0x585e0: "action_execute",           # (nodes, index): one action node (blocks +372, +388)
    0x5b3f0: "load_list_step",           # walks block +372 with the cursor [mission+0x2b0]
    0x5b570: "action_list_run",          # block +388 each frame (and waits, types 44-57)
    0x5ba60: "mission_events_update",
    0x56b52: "condition_true",           # apply the condition node's outputs
    0x57ca4: "condition_next",
    0x5b135: "action_apply_outputs",
    0x5b154: "wait_jump_table",          # types 44-57 in action_execute
    0x5b4e4: "load_list_jump_table",     # types 126-239 in load_list_step (byte table 0x5b4f0)
    0x57f5c: "end_list_jump_table",      # types 226-249 (byte table 0x57f6c)
    0x569e7: "condition_switch",         # jmp [type*4 + 0x57cc8], types 0-43
    0x57cc8: "condition_jump_table",
    0x58780: "action_switch",            # type-58 -> byte table 0x5b334 -> jump table 0x5b18c
    0x5b334: "action_case_bytes",
    0x5b18c: "action_jump_table",
    0x5b13f: "action_default",
    0x57e00: "mission_end_list",         # block +396: first node whose inputs are met ends the mission
    # ---- core helpers ----
    0x22fce0: "game_ptr",                # global: the game object (object table at +0x98)
    0x128c0: "game_object",              # (id): [game+0x98+4*id], 0 for id < 0
    0x127c0: "game_slot_set",            # (k, value): [game+0x7868+4k]
    0x127e0: "game_slot_get",            # (k)
    0x11be0: "object_release",
    0x11c20: "object_release_tree",
    0x4a8f0: "operator_new",
    0x4a900: "operator_delete",
    0x25680: "cut_busy",                 # game_object(7)+0x44: a cut / wait in progress
    0x256a0: "cut_start",                # (kind, arg): start wait kind 1-16 on object 7
    0x256c0: "cut_done",                 # (kind, arg): handler table 0x1ec178 (33 kinds)
    0x1ec178: "cut_handlers",
    # ---- event zones ----
    0x1fb804: "zone_manager",
    0x656d0: "zone_register",
    0x65730: "zone_unregister",
    0x65770: "zone_mover_add",
    0x657e0: "zone_mover_update",
    0x65800: "zone_manager_update",
    0x14be70: "triangle_build",
    0x14bd80: "triangle_plane",
    0x14c100: "segment_plane_intersect",
    0x14b800: "point_between",
    0x14bcb0: "point_in_triangle_2d",
    0x14b910: "segment_set",
    # ---- player ----
    0x80230: "player_frame",             # per-frame player update (area trackers, zones, routes)
    0x80768: "player_zone_mover_call",   # inside player_frame
    0x7ea25: "player_update_copy_prev_pos",
    0x80db2: "player_guide_area_check",
    0x106c10: "player_show_guide_arrow",
    0x106bd0: "player_hud_mask_set",
    0x106d00: "player_hud_mask_apply",
    0x108870: "player_hud_setup",
    0x108080: "player_make_arrow",
    # ---- start menu ----
    0x115510: "challenge_menu_ctor",
    0x77e40: "challenge_menu_create",
    0x778d0: "challenge_level_list_build",  # 23 areas from the flag table 0x21c274
    0x43950: "tape_collected",  # sets bank-3 flag L and 32+5L+k
    0x44840: "tape_cut_create",
    0x77f70: "start_menu_mode_set",  # slot 0x1b3 bits 31 / 0 / 30 / 29
    0x1154f0: "challenge_menu_bit_cases",
    0x22220c: "challenge_name_tables",   # per-language pointers
    0x221cb8: "challenge_names_en",
    0x221e08: "challenge_names_jp",
    0x21b988: "level_name_table",
    # ---- souls / save ----
    0x1effb0: "save_state",              # +0xd8 available bits, +0xf8 collected, +0x118 new
    0x39e10: "soul_make_available",
    0x39e40: "soul_is_available",
    0x39e80: "soul_collect",
    0x39ef0: "soul_should_show",
    0x114250: "pause_map_ctor",           # the pause map page (vtable 0x1d2b28; draw [9] fn_114a80)
    0x114a80: "pause_map_draw",
    0x114790: "pause_map_player",
    0x113d00: "pause_map_tags",            # icon +0xa8 (HUD sprite 0x6c)
    0x113e90: "pause_map_souls",           # icon +0xbc (HUD sprite 0x71)
    0x113fd0: "pause_map_flags",
    0x447c0: "soul_spawn",
    0x44250: "soul_ctor",
    0x43660: "soul_visibility",
    0x42c40: "soul_reveal",
    0x42a67: "soul_pickup_end",
    0x1efdc8: "new_game_soul_ids",
    0x1ca748: "vtable_soul",
    0x1ca630: "vtable_soul_pickup",
    # ---- routes ----
    0x1eb994: "route_tracker",
    0x14ed0: "route_register",
    0x15010: "route_report_state",       # (position, state, amount) from move code
    0x15130: "route_tracker_update",
    0x151e2: "route_step_switch",
    0x4a6f0: "point_in_box",
    0x9874e: "route_state1_grind",
    0xa27b1: "route_state2_wallride",
    0x9ac31: "route_state3_site",
    0x8ddab: "route_state4_site",
    0x9ab34: "route_state6_site",
    0x99fa2: "route_state7_landing",
    0x80763: "route_state_var_site",
    # ---- guide areas / arrows ----
    0x1ebaa8: "guide_manager",
    0x1dcf0: "guide_tracker_update",
    0x1022c0: "arrow_ctor",
    0x1d1dd0: "vtable_arrow",
    # ---- Jet Flag / ball / Dash ----
    0x3bdc0: "flag_manager_code",
    0x3bdd0: "flag_setup",               # action 120
    0x3bf40: "flag_position_current",
    0x1eb938: "ball_manager",
    0x149b0: "ball_reset",
    0x14a40: "ball_place",
    0x851a0: "ball_object_set_pos",
    0x1fb8e8: "lap_manager",
    0x66bb0: "dash_checkpoint_loader",
    0x66d80: "dash_lap_code",
    0x66e88: "dash_lap_tracker",
    0x14ca0: "ball_lap_result",          # condition 41 [1, k]: ball held and lapped by holder k
    0x66ff0: "lap_target",
    # ---- area managers (player crossing / inside tests each frame) ----
    0x20cc58: "portal_manager",          # header +108: crossing shifts the player by a vector
    0x6f8c0: "portal_update",
    0x1ec050: "oob_manager",             # header +244: crossing returns the player to a point
    0x92580: "oob_return_instant",       # kind 0
    0x1efc74: "box_area_manager",        # header +212
    0x1fb8cc: "chain_manager",           # header +124
    0x1ebabc: "area_manager_116",        # header +116
    0x2314b0: "tag_manager",
    0x20c750: "scene_manager",           # condition 4 (unknown entries)
    # ---- mission state machine ----
    0x1f9888: "mission_state_handlers",  # [mission+0x5c] -> handler (119 states)
    0x57f90: "mission_state_from_type",  # load-list stop / end node type -> state
    0x517d8: "mission_init_tables",      # allocates handles per header table
    # ---- Noise Tanks / enemies (docs/noise_tanks.md) ----
    0x3a550: "tank_bit_set",             # (bit): save_state+0x2a1c, 1024 bits (randomizer builds: +0x29fc, 1280: TANK_BITS)
    0x3a580: "tank_bit_test",
    0x3a5c0: "tank_bits_count",          # condition 31
    0xc0b30: "enemy_spawn_entry",        # action 162: one +76 entry -> loader 0x215d68[kind]
    0x215d68: "enemy_loaders",           # per +76 kind; 15 = 0xe7d70
    0xe7d70: "noise_tanks_load",         # spawns the 28-byte records not yet destroyed
    0xe7a60: "noise_tank_ctor",
    0xed7e0: "kind22_switch_ctor",  # flags 2 = sewer switch, save bit = record index
    0xeda40: "kind22_load",
    0xed420: "kind22_switch_sprayed",
    0xe78f0: "noise_tank_destroyed",     # sets the tank's save bit
    0x27d40: "enemy_file_load_start",    # cut_start kind 5: Media\Enemy\<0x1ec310[arg]>.bin
    0x1ec310: "enemy_file_names",
    0x1ec068: "cut_start_handlers",
    0x52438: "mission_load_requests",    # header +52: cut_start(kind, arg) per entry
    # ---- objects ----
    0x59c11: "action98_spawn_objects",
    0xbb270: "objects_sort_by_class",
    0xba290: "objects_spawn_classes_4_5_7",
    0xbae10: "objects_spawn_other",
    0xbbd10: "object_class7_prop",
    0x51d4e: "mission_alloc_soul_arrays",
    # ---- main loop ----
    0x12486: "main_loop_zone_update_call",
    # ---- rank tables ----
    0x21c638: "rank_table_graffiti",
    0x21c7a4: "rank_table_tech",
    0x21c8a8: "rank_table_dash",
    0x21c938: "rank_table_flag",
}

# node action-case entry points (type -> VA), confirmed meanings
ACTION_NAMES = {
    83: "timer_set_seconds", 84: "timer_count_down", 86: "timer_count_up",
    92: "zone_enable", 93: "zone_disable", 98: "objects_spawn", 99: "objects_remove",
    106: "route_start", 107: "route_stop", 110: "soul_spawn", 111: "soul_remove",
    114: "guide_register", 115: "guide_remove", 116: "dash_load", 120: "flag_setup",
    121: "flag_cleanup", 122: "ball_place", 140: "soul_reward", 162: "enemy_group_spawn",
    191: "radio_message",
}
CONDITION_NAMES = {
    1: "player_in_zone", 3: "score", 6: "tricks", 8: "all_tags_sprayed", 17: "route_done",
    18: "route_failed", 19: "lap_count", 21: "timer_zero", 32: "and", 33: "timer_compare",
    34: "combo", 41: "manager_result", 31: "noise_tanks_destroyed",
}


def name(va):
    return SYMBOLS.get(va)
