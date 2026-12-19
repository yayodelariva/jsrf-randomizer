"""Build time: what each goal mission's main goal can be."""
import os
import struct

from challenge_names import ROW, TABLE, Text, row_of_stage
from events import (ON, challenge_slots, free_signals, grow_block, node, nodes, radio_node, rewards_at,
                    write_list)
from mission_bin import tag_list
from mission_extras import souls, tape
from mission_header import MISSION_DIR, stage_of
from xbe import Xbe
from rando.settings import ROOT
from rando.missions import GOAL_TEXT_ROOM, RADIO_FROM
from rando.prep.fixes import PJ_INTRO
from rando.prep.challenges import chal_kinds

GOAL_FLAG = 100   # (bank-3 save flag ids 97-157: no mission uses them; 100-115 = the 8 goal missions' S / shown,
                  #  116-123 their AND's D, 124-126 the sewers', 130-132 Rokkaku-dai's fight wins)
GOAL_KINDS = ("graffiti", "tape", "default_souls", "random_soul", "all_souls", "challenge_soul", "unlock", "fights", "stops", "special")   # (randomizer.GOALS order + the street challenge soul + the area's secret character)
SWITCH_GOAL = "0360"   # (the 9th goal mission: its main task is the switches, not the graffiti)


def goal_flags(i):
    """(S, the message's "shown", D) of goal mission i: bank-3 flags GOAL_FLAG + 2 i / + 1 and
    GOAL_FLAG + 16 + i for the first 8; the sewers (9th) 124 / 125 / 126 (the 8's keep theirs)."""
    ids = (GOAL_FLAG + 2 * i, GOAL_FLAG + 2 * i + 1, GOAL_FLAG + 16 + i) if i < 8 else \
          (GOAL_FLAG + 24 + 3 * (i - 8), GOAL_FLAG + 25 + 3 * (i - 8), GOAL_FLAG + 26 + 3 * (i - 8))
    assert ids[2] <= 157
    return tuple(f * 8 + 3 for f in ids)


# "Unlock the secret character in this area" (user, 2026-11-20): the goal missions whose area has an optional character
# challenge (its talk spot open from the mission's start, not after the story): mission -> (the file with the unlock
# node 214, the vanilla character). Not Beat 0110 (his race opens in 0111, after the graffiti), Combo 0120 (his
# challenge ends the chapter) or Garam 0360 (the sewers' story end) [V data]
UNLOCK_GOALS = {"0240": ("0240", 4), "0460": ("0462", 9)}


def unlock_flag(m, v, read):
    """The goal's AND input for "unlock" (0 = none): the save flag (| ON) the area's unlock node 214 switches on and
    the goal mission's own talk-spot gate reads (0240 Rhyth 0x52, 0460 Boogie 0x5a)."""
    if m not in UNLOCK_GOALS:
        return 0
    f, c = UNLOCK_GOALS[m]
    u = next(n for n in nodes(read(f)) if n["type"] == 214 and n["args"][0] == c)
    reads = {q & 0x7FFFF for n in nodes(v) for q in n["A"]}
    hit = [q for q in u["B"] if q & ON and q & 0x7FFFF in reads]
    assert len(hit) == 1, (m, [hex(q) for q in u["B"]])
    return hit[0]


# "Clear all the fights in this area" (user, 2026-11-20: e.g. Chapter 2's 99th Street: both spotlight fights and Hayashi
# before Rapid 99 comes): the goal levels whose fights start before the main goal (the police radio arms them, +0x3c0 /
# 0240 +0x370): mission -> [(fight file, its win's save flag)], the flags the fight's win sets and the level's own
# chain gates read [V data]. Not the Skyscraper District 0470 (user), Dogenzaka 0110 (0113 is the chapter end) or Shibuya Terminal 0120 (0122, Combo's).
# Kibogaoka's four helicopter chains are one fight (one win sets all four). Rokkaku-dai's 0241 sets no flag of its own
# per entry (only +0x99, any fight's): its three wins get bank-3 flags FIGHT_FLAG + 0..2 (None below)
FIGHT_GOALS = {"0230": [("0231", 0x69)],
               "0240": [("0241", None)] * 3,
               "0250": [("0251", 0x4d9), ("0251", 0x4e1), ("0251", 0x4e9)],
               "0450": [("0451", 0x361), ("0452", 0x351), ("0452", 0x359)],
               "0460": [("0461", 0x4d9)]}
# (not the Skyscraper District 0470: removed, user 2026-11-20; its 0471 is one fight (the cops wave's win spawns Hayashi))
FIGHT_FLAG = 130   # (bank-3 ids 130-132: unused, GOAL_FLAG's range 97-157)
# 99th Street's Hayashi chain (0250 388/112 [2]) registers only after the graffiti step (+0x109, end 229 [0, 12]):
# with the fights goal it takes the radio's +0x3c0 instead, as the spotlight chains
FIGHT_UNGATE = {"0250": (2, 0x109, 0x3c0)}


def fight_goal(m, data, t, read):
    """(the AND inputs for "fights", [gate entry offset, new value]) of goal mission m (data: its shipped bytes)."""
    if m not in FIGHT_GOALS:
        return [], [0, 0]
    flags, k = [], 0
    for f, flag in FIGHT_GOALS[m]:
        src = nodes(t["rooms"].get(f) or read(f))
        if flag is None:   # (0241: the k-th win end, 238 on the wave's beaten signal, gets its own bank-3 flag)
            d = bytearray(t["rooms"].get(f) or read(f))
            wins = [n for n in nodes(d) if n["block"] == 396 and n["type"] == 238]
            assert len(wins) == 3, f
            flag = (FIGHT_FLAG + k) * 8 + 3
            write_list(d, wins[k], "B", wins[k]["B"] + [flag | ON])
            t["rooms"][f] = bytes(d)
            k += 1
        else:
            assert any(flag | ON in n["B"] for n in src if n["block"] == 396), (m, f, hex(flag))
        flags.append(flag | ON)
    gate = [0, 0]
    if m in FIGHT_UNGATE:
        chain, old, new = FIGHT_UNGATE[m]
        n = next(n for n in nodes(data) if n["block"] == 388 and n["type"] == 112 and n["args"][0] == chain)
        i = n["A"].index(old | ON)
        gate = [n["a_off"] + 4 * i, new | ON]
    return flags, gate


# "Spray the Graffiti Stops" (user, 2026-11-20): the goal levels with 2 or more Graffiti Stops (tags of own id 0-2, size
# class 5): 0240 / 0460 / 0470 two, the sewers 0360 three. rando.c stops_frame sets the mission's bank-3 flag
# STOP_FLAG + i (133-136) once all are sprayed; the AND waits for it
STOP_FLAG = 133


def stop_count(data):
    """The mission's Graffiti Stops (tags of own id < 3, size class 5)."""
    n = sum(1 for _, _, gid, obj in tag_list(data) if gid < 3)
    assert n == sum(1 for _, _, gid, obj in tag_list(data) if struct.unpack_from("<I", data, obj + 164)[0] == 5)
    return n


def goal_missions(read):
    """[(mission, its main goal's node test, 1 = switches)]: every story mission that ends on "spray every tag" (condition 8
    in block +380), then the Chapter 3 sewers (user): condition 13 [0, 0] = every switch sprayed, the same shape (armed by
    +0x448, its guard -0x448, the story outputs); last, so the 8 keep their flags."""
    is_tags = lambda n: n["block"] == 380 and n["type"] == 8
    is_switches = lambda n: n["block"] == 380 and n["type"] == 13 and n["args"][:2] == [0, 0]
    todo = []
    for path in sorted(os.listdir(MISSION_DIR)):
        if not (path.startswith("mssn") and path.endswith(".bin")) or path[4] == "3" or int(path[4:8]) >= 1000:
            continue
        try:
            if any(is_tags(n) for n in nodes(read(path[4:8]))):
                todo.append((path[4:8], is_tags, 0))
        except Exception:
            continue
    return todo + [(SWITCH_GOAL, is_switches, 1)]


def goal_logic(data, n8, recs, S, D):
    """Main goal node n8 switches S instead of the story outputs; after it one condition 5 per soul record (S -> T k) and
    the AND (condition 32). Returns (the T signals, the block +380 place after them)."""
    own = {q & 0x7FFFF for q in n8["A"]}
    guard = [q for q in n8["B"] if q & 0x7FFFF in own]
    story = [q for q in n8["B"] if q & 0x7FFFF not in own]
    _, *T = free_signals(data, 1 + 8, start=0x900)   # (the first = the message's X, goal_message)
    write_list(data, n8, "B", guard + [S | ON])
    new = [node([S | ON], [T[k] | ON], 5, [0, recs[k][1]], data) for k in range(len(recs))]
    new.append(node([S | ON, D] + [S | ON] * 8, story + [D | ON], 32, [], data))
    grow_block(data, 380, 84, new, at=n8["index"] + 1)
    return T, n8["index"] + 1 + len(new)


def goal_message(data, at, X, done, D, radio):
    """The one-time radio message (fights.message_nodes, with its own text slot and input X), after the AND, and only with D
    off: a goal already met when the last tag is sprayed starts the story at once, and its cutscene cut the message off:
    RANDO_IG4. radio = the file whose radio node is copied: always Dogenzaka's DJ K one (0110: [.., 19, 3, 120, 3, 0, 0,
    33]); the missions' own were the cop radio (20, voice clips 203-208: Chuo, 99th, Hikage, Kibogaoka, the Skyscraper
    District) and the game crashed when the goal message played; user, IG59. Returns (its input list, its text slot)."""
    show = free_signals(data, 1, start=0x880)[0]
    cond = node([done, X | ON, D], [show | ON, done | ON], 32, [], data)
    grow_block(data, 380, 84, [cond], at=at)
    msg = radio_node(data, show, b"\0" * GOAL_TEXT_ROOM, radio)
    grow_block(data, 388, 84, [msg], at=rewards_at(data))
    return struct.unpack_from("<I", cond, 0)[0], struct.unpack_from("<I", msg, 20)[0]


def armed_input(m, main, ns):
    """(the nodes whose count "No graffiti" zeroes, the AND's input then in place of D; 0 = D)."""
    # (the sewers, user IG61: 0360's story goes on only after the first switch: condition 12 [0, 0, 1] (object
    # 0x12b1's count >= args[2], unsigned) -> cutscene 44 / its save flag 0xef9 (the nodes' other input), groups
    # 2 / 3, radio 45 -> +0x448; "No graffiti" sets their count to 0 and the AND waits for 0xef9 instead of D)
    firsts = [n for n in ns if main and n["block"] == 380 and n["type"] == 12 and n["args"][:3] == [0, 0, 1]]
    if firsts:
        ins = [set(n["A"]) for n in firsts]   # (+0x428 both; -0xef9 / +0xef9)
        armed = (min(set.union(*ins) - set.intersection(*ins)) & 0x7FFFF | ON) if len(firsts) > 1 else 0
        assert armed, m
        return firsts, armed
    if m == PJ_INTRO:
        # (Shibuya Terminal, tester 2026-12-11: the graffiti step also waits for the Poison Jam intro (+0xa9) and event
        # 23's preload; "No graffiti" dropped both: the goal met first played event 23 unloaded = black screen. Its
        # AND waits for that preload's other output (node 50 [23] -> +0x3c0, never switched off) instead of D)
        pre = next(n for n in ns if n["block"] == 388 and n["type"] == 50 and n["args"][0] == 23)
        assert 0xA9 | ON in pre["A"] and 0x3C0 | ON in pre["B"], m
        return firsts, 0x3C0 | ON
    return firsts, 0


def special_goal(v, data, recs):
    """1 if the mission can take the Special Challenge goal (user): slot 4 a special challenge (not the sewers' 2nd points, ck
    5) unlocking soul record 4."""
    try:
        done4 = challenge_slots(data)[1][4]
    except ValueError:
        return 0
    return int(len(recs) > 4 and chal_kinds(v)[4] == 0 and any(
        n["block"] == 388 and n["type"] == 140 and n["args"][0] == 4 and (done4 | ON) in n["A"] for n in nodes(data)))


def goals_prep(t, read):
    """The story missions whose goal is "spray every tag" (condition 8 in block +380): every
    goal randomizer.py can give built in, the seed only picks the AND's inputs. Condition 8
    switches a new signal S instead of the story outputs; one condition 5 [0, id] per soul
    record (S -> T k); an AND (condition 32) with room for 10 inputs (S, its guard D, then
    S x 8: vanilla = "spray every tag") switches the story outputs; a one-time radio message
    with a text slot, shown on S once its second input (X, never on) is set to S. The GG-
    notebook row's goal field is pointed at the C's text in game (rd_goal_note)."""
    x = Xbe(os.path.join(ROOT, "extracted", "default.xbe"))
    tx = Text(x.data)
    t["goals"] = []
    for m, main_node, main in goal_missions(read):
        v = read(m)
        data = bytearray(t["rooms"].get(m) or v)
        recs = list(souls(data))[:8]
        tp = tape(data)
        L = struct.unpack_from("<I", data, tp[0] + 12)[0] if tp else None
        # S ("every tag sprayed") and the message's "shown" are bank-3 save flags (GOAL_FLAG +
        # 2 k, + 1): condition 8 only fires as the last tag is sprayed, so a save between that
        # and the goal lost S (IG12, seed 10000011: Beat never came after a reload). The AND's
        # guard D ("story started") too, GOAL_FLAG + 16 + k: a plain D is off again when the
        # mission reloads with S on, so the AND started the story a second time (IG14: 0111 ->
        # 0110 after Beat's first talk replayed his arrival = black screen)
        S, done, D = goal_flags(len(t["goals"]))
        X = free_signals(data, 1, start=0x900)[0]
        T, after = goal_logic(data, next(n for n in nodes(data) if main_node(n)), recs, S, D)
        msg_in, slot = goal_message(data, after, X, done, D, read(RADIO_FROM))
        t["rooms"][m] = bytes(data)
        ns = nodes(data)
        and_n = next(n for n in ns if n["block"] == 380 and n["type"] == 32 and (D | ON) in n["B"])
        # (the soul checks' input lists: "No graffiti" points them at D)
        tin = [next(n["a_off"] for n in ns if n["block"] == 380 and n["type"] == 5 and n["A"] == [S | ON]
                    and n["B"] == [T[k] | ON]) for k in range(len(recs))]
        firsts, armed = armed_input(m, main, ns)
        stage = stage_of(v)
        field = TABLE + ROW * row_of_stage(tx, stage)   # (the goal field: the row's first)
        fl, gate = fight_goal(m, data, t, read)
        stops = stop_count(data)
        stopf = 0
        if stops >= 2:
            stopf = ((STOP_FLAG + sum(1 for g in t["goals"] if g["stopf"])) * 8 + 3) | ON
            assert stopf & 0x7FFFF <= 157 * 8 + 3
        t["goals"].append(dict(mission=int(m), and_a=and_n["a_off"], and_cnt=and_n["offset"] + 4, msg_in=msg_in + 4,
                               text=slot, S=S | ON, X=X | ON, tape=(L * 8 + 3) | ON if L is not None else 0,
                               T=[q | ON for q in T], ids=[c[1] for c in recs], stage=stage,
                               row_va=x.off2va(field), row_ptr=struct.unpack_from("<I", x.data, field)[0],
                               D=D, tin=tin, main=main, ck=chal_kinds(v)[:len(recs)] + [0] * (8 - len(recs)),
                               first=[n["offset"] + 28 for n in firsts], armed=armed, unl=unlock_flag(m, v, read),
                               fights=fl, gate=gate, ns=stops, stopf=stopf, sp=special_goal(v, data, recs)))
