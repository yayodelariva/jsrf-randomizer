"""Build time: Chapter 7's Clutch hunt and his clock."""
import os
import struct

from events import (NODE, ON, append, free_signals, grow_block, node, nodes, radio_node, rewards_at,
                    write_list)
from mission_header import MISSION_DIR
from rando.missions import RADIO_FROM, WRAP_RADIO, wrap

CLUTCH = (700, 796)
VS_MAP_NAMES = {2700: "Showa Park", 2710: "Raden Park", 2720: "Tsuzura Park"}   # (Chapter 7's start: the Garage 0700 and 0796; condition 29 [40] = souls collected >= 40 -> Clutch joins)
CLUTCH_GATE = 40
CLUTCH_NO_LEVELS = (8,)   # (soul levels left out: 8 = the Fortified Residential Zone (0750-0752), locked at that point; user)
CLUTCH_TALK = 123   # (TE123: Clutch's "go find $g40 more Graffiti Souls" talk, 0700's scene 123 without the souls)
CLUTCH_OLD = b"Tell ya what... go find $g40$nmore Graffiti Souls.$r"
CLUTCH_GOT = 127    # (TE127: the souls delivered, scene 127; user: "collected it")
CLUTCH_GOT_TEXT = (b"Heh... You actually collected$nthis many, huh.$rLemme see 'em real quick.$nThanks. I'll just take these...$r",
                   b"Heh... You actually collected$nit, huh.$rLemme see it real quick.$nThanks. I'll just take it...$r")   # (user: singular)
CLUTCH_AREAS = ("Shibuya-Cho", "Kogane-Cho", "Benten-Cho")   # (user: the area, not the level: stage // 10 = 1 / 2 / 3; "-Cho": user 2026-12-09)
CLUTCH_TALK_NAMES = ("the Shibuya-Cho area", "the Kogane-Cho area", "the Benten-Cho area")   # (Clutch's talk + the levels' banner: "in <name>"; user 2026-12-09:
# Clutch asking for a Shibuya soul says "Shibuya-Cho area"; rando.c rd_clutch.name, 24 bytes each)
CLUTCH_BANNER = ("0710", "0720", "0730", "0755")   # (Chapter 7's levels' banner, a type-192 node in block +388:
CLUTCH_BANNER_OLD = b"Score $c5$g40 more Graffiti Souls$c1!$r$e$r"   # $g40 = the souls still missing)
CLUTCH_ROOM = 256
CLUTCH_GATHER_OLD = b"Gather up all those $c5Graffiti$nSouls$c1 and let me see just how$a$rsmooth you really are!!$r$e$r"   # (the same
# levels' radio on entering, a type-191 node in block +372; user: name the soul, its area and the area's levels)
CLUTCH_HUNT_MARK = 0x434C55   # (the hunt's soul checks: condition 5 [0, 255 (none), mark, record])
CLUTCH_HUNT_N = 32            # (rando.c rd_chunt: Chapter 7's soul missions but the FRZ: 27)
CLUTCH_RADIO = ("Hey! I don't think the $c5Graffiti Soul$c1 we are looking for is in this area.",
                "I'm sure the $c5Graffiti Soul$c1 we are looking for is close to here. Don't give up!",
                "This is it! Now return to the $c5Garage$c1 and talk to $c5Clutch$c1.")   # (user: far, close, the one)


def clutch_prep(t):
    """Clutch souls (user, 2026-11-13): the pool of souls Clutch can ask for: the default (free-standing: records 5-7)
    souls of every soul level but CLUTCH_NO_LEVELS, in level order (each level's first story mission's soul table;
    the Souls / Tape options move a level's souls only within it, records 5-7 stay free-standing)."""
    from mission_header import stage_of
    from mission_extras import souls
    lv = {}
    for m, level in t["soul_set"].items():
        lv.setdefault(level, []).append(m)
    ids, where, lvl = [], {}, []
    for level in sorted(lv):
        if level in CLUTCH_NO_LEVELS:
            continue
        d = open(os.path.join(MISSION_DIR, f"mssn{min(lv[level]):04d}.bin"), "rb").read()
        ss = list(souls(d))
        for k in (5, 6, 7):
            if k < len(ss) and ss[k][1] < 255:
                ids.append(ss[k][1])
                where[ss[k][1]] = stage_of(d)
                lvl.append(stage_of(d) // 10 - 1)
    assert len(ids) <= 48 and all(0 <= a < len(CLUTCH_AREAS) for a in lvl)
    t["clutch"], t["clutch_where"], t["clutch_lvl"], t["clutch_names"] = ids, where, lvl, list(CLUTCH_TALK_NAMES)
    t["clutch_slv"] = [level for level in sorted(lv) if level not in CLUTCH_NO_LEVELS for k in (5, 6, 7)
                       if k < len(list(souls(open(os.path.join(MISSION_DIR, f"mssn{min(lv[level]):04d}.bin"), "rb").read())))]
    assert len(t["clutch_slv"]) == len(ids)
    clutch_hunt_prep(t)
    # the banner (kind 0) and the entering radio (kind 1): a text slot each per mission; the node is found at load by its
    # English text's offset (args[1])
    t["clutch_msg"] = []
    for m in CLUTCH_BANNER:
        d = bytearray(t["rooms"].get(m) or open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read())
        for kind, old in enumerate((CLUTCH_BANNER_OLD, CLUTCH_GATHER_OLD)):
            at = d.find(old)
            assert at > 0 and d[at - 1] == 0, m
            t["clutch_msg"].append((int(m), at, append(d, bytes(CLUTCH_ROOM)), kind))
        t["rooms"][m] = bytes(d)
    # the radio's text per area ("~~~" = the soul's number): its levels (the pool's, by stage)
    from level_doc import STAGES as LEVELS
    t["clutch_radio"] = []
    for a, area in enumerate(CLUTCH_AREAS):
        st = sorted({where[i] for i, l in zip(ids, lvl) if l == a})
        names = [LEVELS[s][1].replace("The ", "the ", 1).replace(" and Pharaoh Park", "") for s in st]
        txt = (f"Collect $c5Graffiti Soul #~~~$c1 in the $c5{area}$c1 area, made up of "
               + (", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]) + ".")
        txt = (wrap(txt, WRAP_RADIO, 2) + "$r$e$r").encode()
        assert len(txt) < CLUTCH_ROOM, txt
        t["clutch_radio"].append(txt)


def clutch_hunt_prep(t):
    """Clutch souls, the hunt's radio (user, 2026-11-13): in every Chapter 7 soul mission but the FRZ's, per soul
    record k a condition 5 [0, 255, CLUTCH_HUNT_MARK, k] (255: no soul, inert) in [-done_k, -got] out [+done_k, +show,
    +done_k] and three one-line DJ K radio messages (0110's node 191, as the goals'; in [+show] out [-show]):
    far / close / the one (CLUTCH_RADIO). rando.c mission_clutch fills the checks at load: the record's soul id and
    show = the one (+ got as the third output: no more messages) / close (the asked soul is in this level) / far;
    clutch_sync (the game) empties the checks of souls already collected, and all of them once the asked one is."""
    from mission_extras import souls
    src = open(os.path.join(MISSION_DIR, f"mssn{RADIO_FROM}.bin"), "rb").read()
    t["chunt"] = []
    for mi in sorted(m for m, lv in t["soul_set"].items() if 700 <= m < 800 and lv not in CLUTCH_NO_LEVELS):
        m = f"{mi:04d}"
        d = bytearray(t["rooms"].get(m) or open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb").read())
        recs = list(souls(d))[:8]
        far, close, one, got, *done = free_signals(d, 4 + len(recs), start=0x880)
        new = [node([done[k], got], [done[k] | ON, far | ON, done[k] | ON], 5, [0, 255, CLUTCH_HUNT_MARK, k], d)
               for k in range(len(recs))]
        first = next(n["index"] for n in nodes(d) if n["block"] == 380 and n["type"] == -1)
        grow_block(d, 380, 84, new, at=first + 1)   # (inside the first node group)
        msgs = []
        for sig, text in zip((far, close, one), CLUTCH_RADIO):
            msgs.append(radio_node(d, sig, (wrap(text, WRAP_RADIO, 2) + "$r$e$r\0").encode(), src))
        grow_block(d, 388, 84, msgs, at=rewards_at(d))
        t["rooms"][m] = bytes(d)
        t["chunt"].append(dict(mission=mi, level=t["soul_set"][mi], ids=[r[1] for r in recs],
                               far=far | ON, close=close | ON, one=one | ON, got=got | ON))
    assert len(t["chunt"]) <= CLUTCH_HUNT_N


CLUTCH_LEAVES = {"0716": 333, "0743": 331, "0776": 332}   # (Chuo, Kibogaoka, Skyscraper District: the scene of him leaving)


def clutch_leave_prep(t, read):
    """Clutch's leaving cutscenes can't be skipped (user, 2026-11-18: arriving too late in Chapter 7's chase, he leaves for
    another level in a cutscene; skipping it with A = no Clutch anywhere, a soft-lock). Same as 3413: the end 249 [scene]
    (396/1) takes exit 0 on A / Start once the scene counts as seen (always, skip_cutscenes), before the normal end 230
    (396/0) sets the next hiding flag (0716 +0x79, 0743 +0x89, 0776 +0x99). 396/1 becomes a separator (-1)."""
    for m, scene in CLUTCH_LEAVES.items():
        d = bytearray(t["rooms"].get(m) or read(m))
        n = next(n for n in nodes(d) if (n["block"], n["index"]) == (396, 1))
        assert n["type"] == 249 and n["args"][0] == scene, (m, n["type"], n["args"][0])
        struct.pack_into("<i", d, n["offset"] + 16, -1)
        t["rooms"][m] = bytes(d)


CLUTCH_CLOCK_ON = ("0745", 2)   # (The Bottom Point of Sewage Facility: its block +388 group 0 ends at node 2 (the -1))
CLUTCH_CLOCK_FROM = "0740"      # (Kibogaoka's node 85 [1] (on +0x51 -0x191), copied)
CLUTCH_SWALLOW = ("0730", (10, 13))   # (Rokkaku-dai's 2 blank radios that also clear +0x99)


def clutch_clock_prep(t, read):
    """Chapter 7's chase clock (save timer 1, docs/vanilla.md; user 2026-12-08: "make the bottom point count time and fix
    the rokkaku bug"). (1) 0745 has the cycle's windows but not node 85 (the +1 a frame), so the clock stopped there: a
    copy of 0740's goes in its 388 group 0 (as 0740's, before the first -1). (2) 0730's blank radios 388[10] (+0x630
    +0x99) and 388[13] (the first-entry "Get Clutch" inputs + +0x99) cleared +0x99 (the Skyscraper -> Chuo move) before
    388[25] (node 88 on +0x99) could see it: Clutch never reached Chuo. Their -0x99 output goes; they still play (blank)
    in its place and clear their own signal, as vanilla."""
    src = read(CLUTCH_CLOCK_FROM)
    n85 = next(n for n in nodes(src) if n["block"] == 388 and n["type"] == 85 and n["args"][0] == 1)
    m, at = CLUTCH_CLOCK_ON
    d = bytearray(t["rooms"].get(m) or read(m))
    ns = nodes(d)
    assert not any(n["type"] == 85 for n in ns)
    assert next(n for n in ns if (n["block"], n["index"]) == (388, at))["type"] == -1
    ins = append(d, struct.pack(f"<{len(n85['A'])}I", *n85["A"]))
    rec = bytearray(src[n85["offset"]:n85["offset"] + NODE])
    struct.pack_into("<4I", rec, 0, ins, len(n85["A"]), 0, 0)
    grow_block(d, 388, NODE, [bytes(rec)], at=at)
    assert sum(n["type"] == 85 for n in nodes(d)) == 1
    t["rooms"][m] = bytes(d)
    m, idx = CLUTCH_SWALLOW
    d = bytearray(t["rooms"].get(m) or read(m))
    ns = nodes(d)
    for k in idx:
        n = next(n for n in ns if (n["block"], n["index"]) == (388, k))
        assert n["type"] == 192 and 0x99 | ON in n["A"] and 0x99 in n["B"], (m, k)
        write_list(d, n, "B", [v for v in n["B"] if v != 0x99])
    t["rooms"][m] = bytes(d)
