/* In-game randomizer (docs/randomizer.md "In-game settings and seeds"), phase 1.
 * Included at the end of recolour.c (one unit, one flat section; it uses the editor's text /
 * pad helpers and the outfit colours).
 *
 * The seed and the settings are chosen on the title menu (Y opens the panel), become the run's
 * at New Game and are saved with the save (JSRFRAND.SAV next to JSRFOUTF.SAV, per slot); Load
 * brings a slot's run back (a slot without one: the randomizer is off). The run's edits:
 *   - every mission .bin, right after it is read (hook 0x3059d, rando_mission): spray-can
 *     kinds, graffiti souls / tape, character unlock nodes (214), the challenge rivals (node 73
 *     + a load request in the room the build left after the load list);
 *   - New Game (hook 0x7c3ef, after the starter is set): the starter + its unlock bit, the
 *     outfits;
 *   - New Game and Load: the Test Run unlock table (0x21c1fc).
 * Random numbers: rando_init(seed, feature, key) + rando_next (fmix32 of a Weyl sequence),
 * below(n) = next % n, shuffle = Fisher-Yates from the end. tools/randomizer.py ("ingame"
 * spoiler) has the same functions: the same seed and settings give the same result there.
 * The build fills the rd_* tables (symbols) from the vanilla files. */

/* The parts, by feature (each uses the ones above it; the order is the code's order in the payload) */
#include "rando/data.c"              /* the settings' numbers, the run, the tables the build fills, the option names */
#include "rando/crew.c"              /* random numbers, the starter, who unlocks whom */
#include "rando/souls.c"             /* a mission file's cans, graffiti souls and load list */
#include "rando/mission_crew.c"      /* the characters in a mission: unlock spots, the opening, radio faces, gangs */
#include "rando/names.c"             /* the randomized characters' names in the English texts */
#include "rando/tutorial.c"          /* the Garage tutorial's amounts and texts */
#include "rando/fights.c"            /* the enemies of a fight */
#include "rando/stats.c"             /* characters' stats, tricks, the Garage's bars */
#include "rando/trails.c"            /* trails, outfits colours in the .dat files, particles */
#include "rando/goals.c"             /* main goals, street challenge values, their texts */
#include "rando/tags.c"              /* graffiti spots */
#include "rando/people.c"            /* cars and people */
#include "rando/chapter8.c"          /* Chapter 8 Custom */
#include "rando/switches.c"          /* sewer switches, FRZ devices, Noise Tanks */
#include "rando/billboards.c"        /* billboards */
#include "rando/skybox.c"            /* skyboxes and stage objects */
#include "rando/enemies.c"           /* enemy colours, the Chuo tank / car fight, spotlights, Kibo helicopters */
#include "rando/clutch.c"            /* Chapter 7's Clutch hunt */
#include "rando/apply.c"             /* every edit of one mission (rando_apply) */
#include "rando/drone_marks.c"       /* test only: marks on the ground (drones, traces, fire) */
#include "rando/mission.c"           /* the mission read hook */
#include "rando/new_game.c"          /* New Game: the starter, Test Run unlocks, the tutorial's lesson */
#include "rando/exits.c"             /* level exits */
#include "rando/pickups.c"           /* enemy drops and power-up boxes */
#include "rando/music.c"             /* music */
#include "rando/run.c"               /* what a run changes in memory, the soul count, a chapter's start */
#include "rando/graffiti_wars.c"     /* Clutch's Graffiti Wars round */
#include "rando/save.c"              /* your graffiti, the files on the disc, the save slots */
#include "rando/title.c"             /* the title menu, QOL settings, save anywhere */
#include "rando/test_aids.c"         /* test only: the debug pad, stage tour, sky reload */
#include "rando/level_frames.c"      /* per-frame work of single levels: the FRZ timer, Clutch's talk */
#include "rando/fire.c"              /* the flame chick's fire: fewer flames, its colour, the flame lab */
#include "rando/drone_lab.c"         /* the Terror Drone's laser, the drone lab */
#include "rando/fight_bench.c"       /* Chapter 8's pool of fights, the fight bench */
#include "rando/bosses.c"            /* the Bosses / Mini bosses rows */
#include "rando/akumu.c"             /* A.KU.MU outside its own fight */
#include "rando/helicopters.c"       /* helicopters outside Kibogaoka */
#include "rando/lab_lines.c"         /* test only: the labs' pads and lines */
#include "rando/pad.c"               /* the pad hook */
#include "rando/talks.c"             /* the speakers of talks and cutscenes */
#include "rando/files.c"             /* the panel's backdrop, file opens, free memory, the cache partitions */
#include "rando/frame_checks.c"      /* per-frame checks: Jet Tech scores, the Terror Drones' turns */
#include "rando/logs.c"              /* CRASH / FREEZE / STALL / STATE.TXT */
#include "rando/triggers.c"          /* TRIGGER.TXT: triggers passed without being counted */
#include "rando/debug_lines.c"       /* the lines on screen: every build's, the debug builds' */
#include "rando/pixel_text.c"        /* text without the game's renderer, the disc error */
#include "rando/counters.c"          /* the frame rate, Graffiti Stops, sprayed tags and devices */
#include "rando/igt.c"               /* the in-game time */
#include "rando/frame.c"             /* every frame (rando_frame) */
#include "rando/panel.c"             /* the panel */
#include "rando/pause_map.c"         /* the pause map: exit names, toggles */
#include "rando/spoiler.c"           /* SPOILER.TXT */
