"""Build time: where each mission holds a character the randomizer can swap (t["sites"]: mission, kind SITE_*, vanilla character,
offset), the room after its load list for the swaps' models, its fights' gun records."""
import struct

from rando.settings import (
    GANGS, LOAD_DIR, RADIO_FACES, RD_SITES, ROBOY, ROBOY_MS, SITE_CREW, SITE_CSCENE, SITE_FREE, SITE_GANG, SITE_GSCENE,
    SITE_RADIO, SITE_RIVAL, SITE_ROOM, SITE_SPOT, SITE_UNLOCK)
from rando.missions import LOAD_ROOM, load_list, mission_names, nodes_or_none, talk_spots
from rando.prep.enemies import FOOT
from rando.prep.chapter8 import ch8_prep
from rando.prep.names import scene_actors

GANG_IDS = set(GANGS.values())
# node 73 / its variant 79 [slot, id, ...] (game_slot_set(0x2d + slot, id)): 79 places the scripted challengers (Beat in 0111's scenes
# between talks: IG17 screenshots, Combo 0121, Rhyth x43 / x31, Boogie x42, Clutch 0716 / 0743 / 0776, 0701)
PLACE = (73, 79)
PLACE_ID = 24   # (in the node: args[1])


def chapter(m):
    return int(m) // 100


def add(hits, m, *site):
    hits.setdefault(m, []).append(site)


def unlock_sites(t, cur, by_node):
    """The unlock nodes (214) of the characters in by_node."""
    from events import nodes
    for m in sorted({m for where in by_node.values() for m, _ in where}):
        assert int(m) < 1000, m
        for n in nodes(cur(m)):
            if n["type"] == 214 and n["args"][0] in by_node:
                t["sites"].append((int(m), SITE_UNLOCK, n["args"][0], n["offset"] + 20))


def placed(cur, names, challengers, gang_of):
    """({m: the challengers' nodes}, {m: its own gang's nodes})."""
    rivals, gangs = {}, {}
    for m in names:
        for n in nodes_or_none(cur(m)) or () if int(m) >= 100 else ():
            if n["type"] in PLACE and n["args"][1] in challengers:
                add(rivals, m, SITE_RIVAL, n["args"][1], n["offset"] + PLACE_ID)
            if n["type"] in PLACE and n["args"][1] == gang_of.get(m):
                add(gangs, m, SITE_GANG, n["args"][1], n["offset"] + PLACE_ID)
    return rivals, gangs


def gun_units(cur, names):
    """{mission with foot units: how many need a gun record room}."""
    import fights as F
    foot = {}
    for m in names:
        try:
            es = F.entries(cur(m))
        except Exception:
            continue
        mine = [e for e in es if e["kind"] in FOOT and e["records"]]
        if mine:
            foot[m] = sum(1 for e in mine if not (e["kind"] in (24, 25) and e["mode"] != 0))
    return foot


class Encounters:
    """Which encounter of a gang another mission's copy of it follows (its pick: rd_gang_keys)."""
    def __init__(self, cur):
        from mission_header import stage_of
        self.at = {(chapter(m), stage_of(cur(m)), c): int(m) for m, c in GANGS.items()}
        # (a chapter where the gang has a vanilla encounter of its own, not in GANGS (Doom Riders' races 0721 /
        # 0921, Love Shockers' 0726 / 0926): its crowds and scenes there stay vanilla too, as the race)
        self.own = {(chapter(m), n["args"][1]) for m in mission_names() if m not in GANGS
                    for n in nodes_or_none(cur(m)) or () if n["type"] == 73 and n["args"][1] in GANG_IDS}

    def of(self, m, stage, c):
        """The gang's encounter in m's chapter and level, else its latest one up to m's chapter; None: it stays vanilla."""
        e = self.at.get((chapter(m), stage, c))
        if e is not None or (chapter(m), c) in self.own:
            return e
        return max((em for (ch, _, gc), em in self.at.items() if gc == c and ch <= chapter(m)), default=None)


def challenge_levels(t, cur, rivals):
    """{challenger: {(chapter, stage) of its unlock / rival sites}}."""
    from mission_header import stage_of
    where = {}
    for sm, kind, value, _ in t["sites"]:
        if kind == SITE_UNLOCK:
            where.setdefault(value, set()).add((sm // 100, stage_of(cur("%04d" % sm))))
    for m, hits in rivals.items():
        for _, c, _ in hits:
            where.setdefault(c, set()).add((chapter(m), stage_of(cur(m))))
    return where


def spot_sites(t, cur, where, enc):
    """({m: challengers at talk spots}, {m: gangs at talk spots}).
    Challengers (user, IG15): a node character standing at a talk spot in a mission of the same chapter and level as one of its
    challenges, so not the Garage hangout spots. Gangs (user: Rapid 99 in 99th Street 0250 kept their look outside the flag battle):
    a gang's entry, keyed to its encounter (outside its encounters, e.g. Poison Jam's hint in the Skyscraper District 0675 (TE112),
    0340 / 0425 / 0630 / 0730 / 0830: the latest one, so a swapped gang stays swapped; user, IG59)."""
    from mission_header import stage_of
    # (the Garage's story spots: a (spot, character) of one chapter only, e.g. Clutch at spot 25 at the start of
    # Chapter 7 (0700 / 0701; user, IG59g screenshot ClutchCh7.png); the hangouts 0-11 / Roboy's 24 are in every chapter)
    garage = {}
    for m in mission_names():
        if m != "0101" and stage_of(cur(m)) == 0:
            for k, c, _ in talk_spots(cur(m)):
                garage.setdefault((k, c), set()).add(chapter(m))
    rivals, gangs = {}, {}
    for m in mission_names():
        v = cur(m)
        stage = stage_of(v)
        for k, c, o in talk_spots(v):
            story = stage == 0 and m != "0101" and len(garage.get((k, c), ())) == 1 and c in where
            if c >= 0 and (story or stage != 0 and (chapter(m), stage) in where.get(c, ())):
                add(rivals, m, SITE_SPOT, c, o)
            e = enc.of(m, stage, c) if c in GANG_IDS and stage != 0 and m not in GANGS else None
            if e is not None:
                add(gangs, m, SITE_GANG, c, o)
                t["gang_keys"][(int(m), c)] = e
    return rivals, gangs


def scene_casts(cur):
    """{m: the characters in its event scenes}: nodes 49 / 50 [n] and the load requests (9, n) (the scene-only missions play
    theirs so: 0896 e273, Zero Beat going into the Tokyo Line; 0898 e280; user, IG59d); the Garage's left out."""
    from mission_header import stage_of
    out = {}
    for m in mission_names():
        ns = nodes_or_none(cur(m))
        if ns is None or stage_of(cur(m)) == 0:
            continue
        scenes = {n["args"][0] for n in ns if n["type"] in (49, 50)} | {x for k, x in load_list(cur(m)) if k == 9}
        out[m] = {c for n in scenes for c in scene_actors(n)}
    return out


def scene_sites(t, cur, casts, enc, gang_spots, rivals, where):
    """({m: gangs}, {m: challengers}) in the event scenes of a mission without their other sites.
    Gangs (0370's e046 before the Bottom Point battle, 0470 e057, 0480 e060 / e061, 0930 e046): the model's load, event_edit
    swaps the actor; keyed to the encounter as the crowds (user, IG59c). Challengers whose model the mission loads
    (user 2026-12-12: Cube stayed Cube in the Bottom Point's Chapter 3 scenes, 0370 e046 / e047; also Combo in the cop fight
    0122 e024, Cube in 0661 e076): the scene's actor, speakers and model follow the unlock map."""
    from mission_header import stage_of
    gangs, challengers = {}, {}
    for m, cast in casts.items():
        have = {c for _, c, _ in gang_spots.get(m, [])} | {GANGS.get(m)}
        for c in sorted(cast & GANG_IDS - have):
            e = enc.of(m, stage_of(cur(m)), c)
            if e is not None:
                add(gangs, m, SITE_GSCENE, c, 0)
                t["gang_keys"][(int(m), c)] = e
        own = {c for _, c, _ in rivals.get(m, [])}
        for c in sorted(cast & set(where) - GANG_IDS - own):
            if (2, c) in load_list(cur(m)):
                add(challengers, m, SITE_CSCENE, c, 0)
    return gangs, challengers


def scripted_gangs(t, cur, enc):
    """{m: a gang placed by a scripted node 79 outside its encounters} (0876: Zero Beat going into the Site of Tokyo Line, an
    in-engine scene after 0875's talk; 0817; user, IG59e screenshot)."""
    from mission_header import stage_of
    out = {}
    for m in mission_names():
        for n in nodes_or_none(cur(m)) or () if m not in GANGS else ():
            c = n["args"][1]
            e = enc.of(m, stage_of(cur(m)), c) if n["type"] == 79 and c in GANG_IDS else None
            if e is not None:
                add(out, m, SITE_GANG, c, n["offset"] + PLACE_ID)
                t["gang_keys"][(int(m), c)] = e
    return out


def merge(*hits):
    """One {m: sites} of several, each mission's in that order."""
    return {m: [s for h in hits for s in h.get(m, [])] for m in {m for h in hits for m in h}}


def rooms(t, cur, sites, foot):
    """The missions the build ships edited: a room of LOAD_ROOM zeroed requests after the load list (shared by the swaps' models
    and the enemy files), the gun records' room."""
    import bosses
    from events import append, grow_block
    for m in sorted(set(sites) | set(foot)):
        data = bytearray(cur(m))
        cnt = struct.unpack_from("<I", data, LOAD_DIR + 4)[0]
        mini = 2 if any(f[0] == m for f in bosses.ALL) else 0   # (Bosses / Mini bosses: 2 slots past the room for the pick's file, bosses.prep)
        grow_block(data, LOAD_DIR, 32, [bytes(32)] * (LOAD_ROOM + mini), at=cnt)
        struct.pack_into("<I", data, LOAD_DIR + 4, cnt)
        room = struct.unpack_from("<I", data, LOAD_DIR)[0] + 32 * cnt
        t["sites"] += [(int(m), *s) for s in sites.get(m, [])]
        if m in sites:
            t["sites"].append((int(m), SITE_ROOM, 0, room))
        if m in foot:
            guns = append(data, bytes(140 * foot[m])) if foot[m] else 0
            t["fights"].append((int(m), foot[m], guns, room))
        t["rooms"][m] = bytes(data)


def free_sites(t, cur):
    """A swapped character's model needed nowhere else in the mission: SITE_FREE (value = the vanilla id), and the swap
    replaces its (2, id) load instead of adding the new one beside it (user: Beat's race 0112 froze at Beat's boost,
    ~10 s, with Rapid 99 / Pots / Clutch racing; 0112 kept Beat's model loaded for nothing; and user, IG61c: "do it
    everywhere so we dont load more models than needed"). Free = every node 73 / 79 and talk-spot entry of it is a
    swapped site of its kind (a challenger's: SITE_RIVAL / SITE_SPOT; a gang's: SITE_GANG); its scenes need no check:
    event_edit swaps its actors in every scene the mission plays, talk_speakers its lines (IG64-69 added a scene check
    after a black screen past the Love Shockers' talk in 0110, seed 53d29cac: that was IG62's (Beat's model loaded);
    IG63, without the check, passed it on xemu and the real Xbox, user 2026-10-31: the check is gone again)."""
    by_m = {}
    for sm, *site in t["sites"]:
        by_m.setdefault(sm, []).append(site)
    for sm, sites in sorted(by_m.items()):
        v = cur(f"{sm:04d}")
        mine = {(k, o) for k, _, o in sites}
        challengers = {c for k, c, _ in sites if k in (SITE_RIVAL, SITE_SPOT, SITE_CSCENE)}
        gangs = {c for k, c, _ in sites if k in (SITE_GANG, SITE_GSCENE)}
        loaded = [c for c in sorted(challengers ^ gangs) if (2, c) in load_list(v)]   # (one with both kinds of site keeps its model)
        ns = nodes_or_none(v) if loaded else None
        for c in loaded:
            node_k, spot_k = (SITE_RIVAL, SITE_SPOT) if c in challengers else (SITE_GANG, SITE_GANG)
            if all((node_k, n["offset"] + PLACE_ID) in mine for n in ns if n["type"] in PLACE and n["args"][1] == c) \
                    and all((spot_k, o) in mine for _, x, o in talk_spots(v) if x == c):
                t["sites"].append((sm, SITE_FREE, c, 0))


def crew_sites(t, cur):
    """Roboy's part (user): his talk-spot entries and character nodes (the move tutorials 3411 / 3413, Roboy as an AI), his and
    Gum's radio portraits (rando.c SITE_CREW / mission_crew, mission_radio)."""
    from events import nodes
    for m in ROBOY_MS:
        v = cur(m)
        for _, c, o in talk_spots(v):
            if c == ROBOY or (m == "0101" and c in (1, 2)):   # (+ Corn / Gum at 0101's spots: their models are replaced
                t["sites"].append((int(m), SITE_CREW, c, o))   # there, so the spots must follow; IG70 froze)
        for n in nodes(v):
            if n["type"] in PLACE and n["args"][1] == ROBOY:
                t["sites"].append((int(m), SITE_CREW, ROBOY, n["offset"] + PLACE_ID))
            elif n["type"] == 191 and n["args"][7] in RADIO_FACES and (RADIO_FACES[n["args"][7]] == ROBOY or m == "0101"):
                t["sites"].append((int(m), SITE_RADIO, RADIO_FACES[n["args"][7]], n["offset"] + 48))   # (the portrait, args[7])


def sites_prep(t, cur, read):
    """t["sites"], t["gang_keys"], t["fights"]; Chapter 8 Custom's files (ch8_prep) before the rooms are added."""
    from randomizer import node_unlocks
    by_node = node_unlocks()
    t["node_pool"] = sorted(by_node)
    t["gang_keys"] = {}
    unlock_sites(t, cur, by_node)
    names = mission_names() + [f for f in sorted(t["tagb_files"]) if int(f) < 1000]
    gang_of = dict(GANGS, **{f: GANGS[b] for f, b in t["tagb_files"].items() if b in GANGS})
    rivals, gangs = placed(cur, names, by_node, gang_of)
    assert sorted(gangs) == sorted(gang_of), sorted(gangs)
    foot = gun_units(cur, names)
    where = challenge_levels(t, cur, rivals)
    enc = Encounters(cur)
    spots, gang_spots = spot_sites(t, cur, where, enc)
    gang_scenes, scenes = scene_sites(t, cur, scene_casts(cur), enc, gang_spots, merge(rivals, spots), where)
    scripted = scripted_gangs(t, cur, enc)
    ch8_prep(t, cur, read)
    rooms(t, cur, merge(rivals, spots, gangs, scripted, gang_spots, gang_scenes, scenes), foot)
    free_sites(t, cur)
    crew_sites(t, cur)
    assert len(t["sites"]) < RD_SITES, len(t["sites"])
