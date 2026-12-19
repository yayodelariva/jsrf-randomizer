#!/usr/bin/env python3
"""Story flag battles (Jet Flag vs a gang) moved to another level (docs/rivals.md "Flag battles").

As tagbattle.py: per battle a file per pool level, its own level = the vanilla file.
* a story level (the other flag battle's: 99th Street 0252, Hikage 0726): tagbattle.host_file with that
  file as the host: its level, flags (+260), routes (behaviour 0 kept: route_mode 0) and start points; the
  battle's mode, masks, logic, exits, gang and spawn args; the HUD node 203 kept (flag battles have it),
  the battle's HUD icon loads (13, n) added;
* a VS map (Showa 2500, Raden 2510, Tsuzura 2520: Jet Flag vs CPU): vsmap.battle, the battle's own file on
  the map with the map's flags and the VS CPU's flag route (route 1, 5 plain sections) for all three rivals,
  its behaviour 99 -> 0 (the story flag battles' routes).

Usage:
  flagbattle.py build <spec.json>   {"name": "FB1", "battle": "0252", "host": "2510", "as": "0273", "quicksave": true}
    (entered from the battle's own entrance, BATTLES)
"""
import os
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import tagbattle  # noqa: E402
import vsmap  # noqa: E402

# the story flag battles and their entrance (mission, exit record: (251, battle))
BATTLES = {"0252": ("0250", 2), "0726": ("0725", 1), "0926": ("0925", 1)}
HOSTS = {13: "0726", 30: "0252"}   # (stage -> its flag battle)
VS_HOSTS = {50: "2500", 51: "2510", 52: "2520"}   # (stage -> its Jet Flag vs CPU file)
VS_ROUTE, VS_CPU_MODE = 1, 99
NAMES = dict(tagbattle.VS_NAMES)
# test (rando spec "flag_test", never a release): the levels with only a Jet Flag Test Run's flags (stage -> that run),
# first in the pool; the Skyscraper District's rivals on its tag battle's routes (0472, behaviour 5 -> 0), the
# others with no route (no mission there has one)
TEST = False
TEST_HOSTS = {10: "3310", 20: "3320", 21: "3321", 24: "3324", 34: "3334"}
TEST_ROUTES = {"3334": "0472"}


def levels():
    """The pool, in rd_tagb's file order: (the test levels,) the story hosts, then the VS maps."""
    return (sorted(TEST_HOSTS) if TEST else []) + sorted(HOSTS) + sorted(VS_HOSTS)


def host_of(st):
    return HOSTS.get(st) or VS_HOSTS.get(st) or TEST_HOSTS[st]


def make_file(battle, host, as_):
    if host in TEST_HOSTS.values():
        v = {"battle": battle, "map": host, "level_off": True, "flags": True, "stage_loads": True, "as": as_,
             "route_mode": 0, "route_from": (5,)}
        if host in TEST_ROUTES:   # (the map = the routes' mission (its start points by the routes), the flags the run's)
            v.update(map=TEST_ROUTES[host], flags_src=host, slot_routes={"1": 0, "2": 1, "3": 2})
        else:
            v["no_routes"] = True
        return vsmap.battle(v)[0]
    if host in VS_HOSTS.values():
        d, _ = vsmap.battle({"battle": battle, "map": host, "route": VS_ROUTE, "level_off": True, "flags": True,
                             "route_mode": 0, "route_from": (VS_CPU_MODE,), "as": as_})
        return d
    return tagbattle.host_file({"battle": battle, "host": host, "as": as_, "route_mode": 0, "route_from": (), "keep": (203, 120, 206), "icons": True})[0]


def plan():
    """[(battle, entrance mission, exit, [file per levels() level])]: new files at the chapter's free level
    codes after the tag battles' (tagbattle.plan)."""
    used = {f for _, _, _, files in tagbattle.plan() for f in files}
    return tagbattle.plan_free(BATTLES, lambda b: levels(), used)


def plan_files():
    return tagbattle.new_files(plan(), lambda b: levels(), host_of)


def build(spec_path):
    tagbattle.build_moved(spec_path, "battle", BATTLES, make_file, "flag battle {b} in {h}")


def main(argv):
    if len(argv) >= 3 and argv[1] == "build":
        return build(argv[2])
    sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
