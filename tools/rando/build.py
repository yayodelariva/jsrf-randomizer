"""The ISO."""
import glob
import os
import struct

import credits
import deathball
import flagbattle
import outfit_model
import racebattle
import recolour
import sprnorm
import stage_tex
import testruns
import xiso_build
from asm import rel
from build_options import OPTIONS
from cache_tbl import CACHE_DIR, bypass_tables, read_tbl
from exits import make_iso
from mission_header import MISSION_DIR
from test_iso import SRC_ISO, open_spec
from trails import items
from xbe import Xbe
from rando.settings import QS_TEXT_JMP, QS_TIMER_INIT, ROOT
from rando.prep.stats import trick_bank_file
from rando.prep.names import AKUMU_NAME
from rando.prep.music import XMUS, XMUS_DIR
from rando.tables import tables
from rando.fill import fill

GRAFFITI_MODE = (0x7c4ca, 0x7c52a)   # the title's kind-25 mode for New Game (the (0, 1, 3)[slot 0x1cc] array's 0: start / wait)


TEST_SPEC = ("open_log", "fire_watch", "sky_cycle", "flame_lab")   # (spec keys recolour.menu_build wants in "rando")
TEST_OPTIONS = ("drone_lab", "fight_bench", "boss_bench")


def use_test_spec(spec):
    """The test builds' switches in the battle modules, before the tables are made."""
    if spec.get("stadium_test") and spec.get("test_chapter"):   # (per-race load variants on the Secondary Stadium)
        racebattle.STADIUM_TEST.update(spec.get("stadium_variants") or {"0112": "A", "0232": "B", "0721": "C"})
    if spec.get("dball_diag"):   # (round 1's pool = deathball.DIAG_VARIANTS, IG59r's crash)
        deathball.DIAG = True
    if spec.get("flag_test"):   # (the Test Run levels first in the Flag battles pool)
        flagbattle.TEST = True


def edit_xbe(xbe, edits):
    """[(address, the bytes there, the new ones)] in the XBE file."""
    data, off = bytearray(open(xbe, "rb").read()), Xbe(xbe).va2off
    for va, old, new in edits:
        o = off(va)
        assert data[o:o + len(old)] == old, f"{va:#x}: {data[o:o + len(old)].hex()}"
        data[o:o + len(new)] = new
    open(xbe, "wb").write(data)


def fixed_edits(qs):
    """The edits that depend on no setting."""
    # A.KU.MU's speaker name "A\xa5KU\xa5MU": the English font has no 0xa5, the name drew as garbage once a swapped talk gave
    # it a page (user, IG59g)
    edits = [(AKUMU_NAME, b"A\xa5KU\xa5MU\0", b"A.KU.MU\0")]
    # New Game's atlas build: mode 0 -> 1, the Load build that draws every slot (rando.c graffiti_new_game)
    edits += [(va - 4, b"\xc7\x44\x24\x04" + bytes(4), b"\xc7\x44\x24\x04" + struct.pack("<I", 1)) for va in GRAFFITI_MODE]
    if qs:   # (the QS segment timer off by default, user (IG60j: drawn over the debug block); the QS menu's HUD > Timer
        # still turns it on: its init 0x2899e6 mov [0x28fe60], 1 -> 0; the menu's flags 0x28fe40 + 4 id, Timer id 8)
        edits.append((QS_TIMER_INIT, bytes.fromhex("c70560fe280001000000"), bytes.fromhex("c70560fe280000000000")))
        to = next(int(l.split()[0], 16) for l in open(os.path.join(ROOT, "out", "recolour_xbox.syms")) if l.split()[-1] == "rando_qs_text")
        edits.append((QS_TEXT_JMP, b"\xe9" + rel(QS_TEXT_JMP, 0x3d5d0), b"\xe9" + rel(QS_TEXT_JMP, to)))
    return edits


def set_rando_ranks(xbe):
    """The randomizer's Jet requirements (testruns.RANDO_JET, every build)."""
    data = open(xbe, "rb").read()
    for m in testruns.RANDO_JET:
        data = testruns.set_ranks(data, m, testruns.rando_ranks(data, m))
    open(xbe, "wb").write(data)


def set_test_ranks(xbe, ranks):
    """Quick tests: lower rank thresholds."""
    data = open(xbe, "rb").read()
    for m, v in ranks.items():
        data = testruns.set_ranks(data, m, v)
        print(f"test ranks {m}: {v}")
    open(xbe, "wb").write(data)


class Files:
    """The files the ISO ships edited: {iso path: local file}, and the paths the game's HDD cache tables must not list."""

    def __init__(self, out_dir):
        self.out_dir, self.files, self.uncached = out_dir, {}, []

    def add(self, iso_path, local, cached=True):
        """cached: the game could take the file from its HDD cache."""
        self.files[iso_path] = local
        if cached:
            self.uncached.append("d:\\" + iso_path.replace("/", "\\").lower())

    def write(self, iso_path, name, data):
        local = os.path.join(self.out_dir, name)
        open(local, "wb").write(data)
        self.add(iso_path, local)


def tag_mesh_sizes(data):
    """A mission .dat's (vertices, indices), all of its sprayed graffiti together (graffiti_tags.md 2)."""
    o, verts, indices = 0, 0, 0
    while struct.unpack_from("<i", data, o)[0] >= 0:
        verts += struct.unpack_from("<I", data, o + 248)[0]
        indices += struct.unpack_from("<I", data, o + 264)[0]
        o += struct.unpack_from("<I", data, o + 4)[0]
    return verts, indices


def tag_buffers_check(dats):
    """Every mission's .dat, as shipped, fits the loader's smaller buffers (recolour.py TAG_VERTS)."""
    files = {os.path.basename(p): p for p in glob.glob(os.path.join(MISSION_DIR, "mssn*.dat"))}
    files.update({f"mssn{m}.dat": p for m, p in dats.items()})
    for name, path in files.items():
        verts, indices = tag_mesh_sizes(open(path, "rb").read())
        if verts >= recolour.TAG_VERTS or indices >= recolour.TAG_INDICES:
            raise SystemExit(f"{name}: {verts} vertices, {indices} indices: over recolour.py TAG_VERTS / TAG_INDICES")


def shipped_files(spec, t, dats, out_dir):
    f = Files(out_dir)
    tag_buffers_check(t["dats"])
    for m, data in sorted(t["rooms"].items()):
        f.write(f"Media/Mission/mssn{m}.bin", f"mssn{m}.bin", data)
    for m, local in sorted(t["dats"].items()):
        f.add(f"Media/Mission/mssn{m}.dat", local)
    for iso_path, local in dats.items():
        f.add(iso_path, local)
    f.files.update(billboard_files())   # (the billboard variants, rando.c rando_stage_chunk)
    f.files.update(trick_bank_file())   # (the air tricks' motions, rando.c bin_trick_motions)
    enemy_files(f)   # (the enemies' texture tables, rando.c rando_enemy_dat)
    if not spec.get("flame_lab"):   # (test spec "flame_lab": the vanilla effect, the lab's knobs change it live)
        f.write("Media/Effect/ptclE016.dat", "ptclE016.dat", flame_dat())   # (the flame chick's fire, shorter-lived particles)
    f.files.update(sprnorm.files(out_dir, f.uncached))   # (the pause map hints' L stick / White button models, PM2)
    f.files.update(bypass_tables(f.uncached, out_dir))
    f.files.update(credits.files(out_dir))   # (the end credits' randomizer block; Media/Ending isn't cached)
    if spec.get("expanded_music"):
        music_files(f, spec["expanded_music"] if isinstance(spec["expanded_music"], str) else XMUS_DIR)
    return f.files


def music_files(f, folder):
    """Test ISOs: the user's setlists in the ISO, as an installed pack (the patcher never ships them)."""
    for name, _ in XMUS:
        local = os.path.join(ROOT, folder, name + ".adx")
        if os.path.exists(local):
            f.add(f"Media/Z_ADX/BGM/{name}.adx", local, cached=False)
        else:
            print(f"expanded music: {name}.adx missing in {folder}")


def build(spec_path):
    spec, name, out_dir = open_spec(spec_path)
    OPTIONS.use(spec)
    use_test_spec(spec)
    qs, label = OPTIONS.value("quicksave"), spec.get("label", name)
    t = tables()
    # (the tutorial's boost step counts; exits to full mission numbers: the story Test Runs. "pause_save": Save anywhere on at
    # boot (rando.c rd_save_test; the setting: Save anywhere, QOL page; user))
    menu_spec = {"name": name, "quicksave": qs, "colours": {}, "new_game": True, "label": label,
                 "patch": ["boost_count", "cross_chapter"]}
    xbe, dats = recolour.menu_build(spec=menu_spec, iso=False, rando={
        "fill": fill, **{k: spec.get(k) for k in TEST_SPEC}, **{k: OPTIONS.on(k) for k in TEST_OPTIONS}})
    symmap(name, label)   # (tools/crashread.py: our functions' names in CRASH / FREEZE / STATE.TXT)
    edit_xbe(xbe, fixed_edits(qs))
    set_rando_ranks(xbe)
    if OPTIONS.value("test_ranks"):
        set_test_ranks(xbe, OPTIONS.value("test_ranks"))
    extra = shipped_files(spec, t, dats, out_dir)
    zcache_fill(xbe, extra)   # (rando.c rando_zcache: the Z: copies the game may read; after every edited file is known)
    print(f"{len(t['rooms'])} missions shipped edited (rooms), {len(t['fights'])} fight missions, {len(t['sites'])} sites, "
          f"{len(set(t['can_set'].values()))} can sets, {len(t['tape'])} soul levels")
    if spec.get("iso", True):
        make_iso(name, {"quicksave": qs, "xbe": xbe, "label": False, "patch": [], "extra_files": extra}, {}, out_dir)


ZOK_MARK, ZOK_SIZE = b"ZCACHE-ALLOW-LIST\0", 10240   # (rando.c rd_zok)
SYMMAPS = os.path.join(ROOT, "layouts", "symmaps")


def symmap(name, label):
    """layouts/symmaps/<name>.txt: the build's label (as rd_label shows it in the logs), then the linked code's symbols
    ("<address> <name>", recolour.link's last map). tools/crashread.py picks the map whose label the log names."""
    os.makedirs(SYMMAPS, exist_ok=True)
    src = os.path.join(ROOT, "out", "recolour_xbox.syms")
    with open(os.path.join(SYMMAPS, name + ".txt"), "w") as f:
        f.write(f"label {label}\n" + open(src).read())


def zcache_fill(xbe, extra):
    """rando.c rd_zok in the built XBE: the paths the game may read from its HDD cache (Z:) = every vanilla cache table's
    entry (Media/Cache/*.tbl, demo tables too) minus each file the ISO ships edited (extra: the tables themselves, the
    missions, .dat files, ...), lower case, without "d:\\media\\", NUL-separated, an empty string at the end."""
    edited = {("d:\\" + p.replace("/", "\\")).lower() for p in extra}
    names = set()
    for path in glob.glob(os.path.join(CACHE_DIR, "*.tbl")):
        names |= {n.lower() for n in read_tbl(path)}
    pre = "d:\\media\\"
    keep = sorted(n[len(pre):] for n in names if n.startswith(pre) and n not in edited)
    blob = b"".join(n.encode("latin-1") + b"\0" for n in keep) + b"\0"
    assert len(blob) <= ZOK_SIZE, len(blob)
    d = bytearray(open(xbe, "rb").read())
    at = d.find(ZOK_MARK)
    assert at >= 0 and d.find(ZOK_MARK, at + 1) < 0, "rd_zok marker"
    d[at:at + ZOK_SIZE] = blob.ljust(ZOK_SIZE, b"\0")
    open(xbe, "wb").write(d)
    print(f"cache: {len(keep)} of {len(names)} table paths may come from Z: ({len(names) - len(keep)} shipped edited)")


def billboard_files():
    """{iso path: local file} of the billboard variants (stage_tex.variants; made once into out/rdbb, the same each
    build: a fixed seed)."""
    d = os.path.join(ROOT, "out", "rdbb")
    want = {stage_tex.BB_FILE.format(tid, v): os.path.join(d, os.path.basename(stage_tex.BB_FILE.format(tid, v)))
            for tid, _, _ in stage_tex.BILLBOARDS for v in range(stage_tex.VARIANTS)}
    if not all(os.path.exists(f) for f in want.values()):
        stage_tex.variants(d)
    return want


def enemy_files(f):
    """The enemy files with their texture tables (recolour.enemy_dat)."""
    for name in recolour.ENEMY_FILES:
        f.write(f"Media/Enemy/{name}.dat", f"{name}.dat", recolour.enemy_dat(name))
    f.write("Media/Enemy/Akumu.dat", "Akumu.dat", recolour.akumu_dat())   # (the boss wears the playable A.KU.MU's outfit)


def flame_dat():
    """ptclE016.dat with the flame's effect (id 75, effect 0x46: "firekai") living two thirds as long: its 2 definitions'
    +0x21c, 45 and 60 frames (user: her fire lags the game, each definition has one particle a spawn: fewer alive at once) [D: the field's
    meaning, from fn_60a40's sizing]."""
    with open(SRC_ISO, "rb") as f:
        base, ents = xiso_build.entries(f)
        _, st, sz, _ = next(e for e in ents if e[0].lower() == "media/effect/ptcle016.dat")
        f.seek(base + st * xiso_build.SECTOR)
        d = bytearray(f.read(sz))
    e = items(d, items(d, 0)[0][0])[0][0]
    p = e + 8
    for want in (45, 60):
        p += 4
        assert struct.unpack_from("<i", d, p + 0x21c)[0] == want
        struct.pack_into("<i", d, p + 0x21c, want * 2 // 3)
        p += 0x66c
    struct.pack_into("<I", d, e + 4, 1)   # (user's numbers, IG83: the cost is drawing the flames: each spawn draws its first definition only; fn_36880 reads this count)
    return fire_grey(d)


FIRE_GREY_ID = 0x4e1ee05f   # (the grey flipbook's texture id: in no file of the ISO)


def mult_items(d, b=0):
    """A MULT / NORM container's (magic, item blobs, header bytes 8-16)."""
    return d[b:b + 4], [d[s:s + n] for s, n in items(d, b)], d[b + 8:b + 16]


def mult_build(magic, blobs, mid=b"\0" * 8):
    """mult_items' inverse (vanilla ptclE016 rebuilds byte for byte): per item a header (data offset, next header,
    size, 0) from the container's start, the data padded to 16."""
    out = bytearray(magic + struct.pack("<I", len(blobs)) + mid)
    for bl in blobs:
        do = len(out) + 16
        nx = do + (len(bl) + 15) // 16 * 16
        out += struct.pack("<4I", do, nx, len(bl), 0) + bl
        out += b"\0" * (nx - len(out))
    return bytes(out)


def fire_grey(d):
    """ptclE016's second pack (effect 0x48, the flame chick's ground fire, rando.c fire_spawn): its flipbook c_firepat05
    (texture 0, 256 DXT1, orange baked in; its colour keys are white) gets a grey copy (each texel's brightest channel,
    FIRE_GREY_ID) as texture 2, and the definitions a third, unused emitter: emitter 0's copy reading texture 2 (+0x64c;
    fn_36900 resolves it into +0x658). rando.c takes that handle and cuts the third emitter off the chain before any
    spawn; it also has 1 particle (+0x24c) and the length of 1 frame (+0x21c) should it ever spawn. The other users of
    c_firepat05 (explosions in ptcl00 / ptcl_ply / events) keep theirs: the copy has its own id."""
    magic, kids, mid = mult_items(d)
    _, texs, tmid = mult_items(kids[7])
    t = texs[0]
    assert struct.unpack_from("<I", t, 0)[0] == 0x4eeee05f and len(texs) == 2
    size, fmt = struct.unpack_from("<2I", t, 20)
    assert (size, fmt) == (256, 0x105) and len(t) == 32 + size * size // 2
    px = outfit_model.decode(t[32:], size, size, 8)
    grey = [(max(p[:3]),) * 3 + (255,) for p in px]
    g = bytearray(t[:32])
    struct.pack_into("<I", g, 0, FIRE_GREY_ID)
    g += outfit_model.encode_dxt1(grey, size, size)
    kids[7] = mult_build(b"NORM", texs + [bytes(g)], tmid)
    _, defs, dmid = mult_items(kids[6])
    e = bytearray(defs[0])
    assert struct.unpack_from("<I", e, 4)[0] == 2 and len(e) == 8 + 2 * (4 + 0x66c)
    em0 = bytearray(e[12:12 + 0x66c])
    assert struct.unpack_from("<i", em0, 0x24c)[0] == 25 and struct.unpack_from("<i", em0, 0x64c)[0] == 0
    struct.pack_into("<i", em0, 0x64c, 2)
    struct.pack_into("<i", em0, 0x24c, 1)
    struct.pack_into("<i", em0, 0x21c, 1)
    struct.pack_into("<I", e, 4, 3)
    e += e[8:12] + em0
    kids[6] = mult_build(b"NORM", [bytes(e)] + defs[1:], dmid)
    return mult_build(magic, kids, mid)
