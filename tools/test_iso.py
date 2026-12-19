"""Packing a test ISO: the one place that knows how (which XBE, the QS folder, the cache tables, xiso_build.py, the copy to
the share). The builders (rivals.py, fights.py, exits.py, ...) write their edited files and hand them over.

  spec, name, out_dir = open_spec(path)      the spec and its out/layouts/<name>/
  write_missions(out_dir, {id: bytes}, force)  mssn<id>.bin files, checked (check.py)
  pack_missions(name, out_dir, ids, ...)     the ISO of those missions (+ other files), copied to the share
  build_missions(path, edit)                 the whole build of a spec {"missions": {id: edits}}; mission_cli: its command line
  pack(name, mods, ...)                      the ISO of any "<iso path>=<local path>" list
"""
import json
import os
import shutil
import subprocess
import sys

from cache_tbl import cache_tables

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
SRC_ISO = os.path.join(ROOT, "JSRF - Jet Set Radio Future (USA).xiso.iso")


def base_xbe(qs):
    """The XBE a build starts from: the user's quicksave one, or the game's own."""
    return os.path.join(ROOT, "JSRFQS", "default_quicksave7.xbe") if qs else os.path.join(ROOT, "extracted", "default.xbe")


def layout_dir(name):
    out_dir = os.path.join(ROOT, "out", "layouts", name)
    os.makedirs(out_dir, exist_ok=True)
    return out_dir


def open_spec(path):
    """(spec, its name, its output folder)."""
    with open(path) as f:
        spec = json.load(f)
    return spec, spec["name"], layout_dir(spec["name"])


def check_missions(out_dir, missions, force=False):
    from check import check_paths, report
    report(*check_paths([os.path.join(out_dir, f"mssn{m}.bin") for m in missions]), force)


def write_missions(out_dir, files, force=False):
    """Write the {mission id: bytes} files and check them; an error stops the build unless force."""
    for m, data in files.items():
        with open(os.path.join(out_dir, f"mssn{m}.bin"), "wb") as f:
            f.write(data)
    check_missions(out_dir, files, force)


def cache_mods(missions, out_dir, mode="bypass"):
    """The edited cache tables, so the game reads these missions from the disc and not from its HDD cache."""
    return [f"{iso_path}={local}" for iso_path, local in cache_tables(list(missions), mode, out_dir).items()]


def make(name, mods, qs=True, xbe=None):
    """Build out/JSRF_<name>.xiso.iso: the vanilla disc with mods over it. Returns its path."""
    iso = os.path.join(ROOT, "out", f"JSRF_{name}.xiso.iso")
    mods = [f"default.xbe={xbe or base_xbe(qs)}"] + ([f"QS={ROOT}/JSRFQS/QS"] if qs else []) + list(mods)
    subprocess.run([sys.executable, os.path.join(TOOLS, "xiso_build.py"), SRC_ISO, iso] + mods,
                   check=True, stdout=subprocess.DEVNULL)
    return iso


def share_dir():
    """Where the VirtualBox JSRF share is mounted (None: it isn't)."""
    with open("/proc/mounts") as f:
        for line in f:
            dev, mnt, fstype = line.split()[:3]
            if fstype == "vboxsf" and "JSRF" in dev:
                return mnt.replace("\\040", " ")
    return None


def copy_to_share(files):
    """The files on the VirtualBox share: (the share's folder, [their copies]), (None, []) when it isn't mounted. A file in use
    there (an ISO open in xemu: "text file busy") is copied as <name>_new.<ext>."""
    share, copies = share_dir(), []
    for f in files if share else ():
        dst = os.path.join(share, os.path.basename(f))
        try:
            shutil.copyfile(f, dst)
        except OSError:
            root, ext = os.path.basename(f).split(".", 1)
            dst = os.path.join(share, f"{root}_new.{ext}")
            shutil.copyfile(f, dst)
            print(f"{os.path.basename(f)} is in use on the share; copied as {os.path.basename(dst)}")
        if os.path.getsize(f) != os.path.getsize(dst):
            sys.exit(f"copy to {dst} looks wrong")
        copies.append(dst)
    return share, copies


def pack(name, mods, qs=True, xbe=None, copy=True):
    """make(), then the copy to the VirtualBox share (when it is mounted)."""
    iso = make(name, mods, qs, xbe)
    print(f"built {iso}")
    if copy:
        share, _ = copy_to_share([iso])
        if share:
            print(f"copied to {share}")
    return iso


def pack_missions(name, out_dir, missions, qs=True, xbe=None, extra=(), copy=True):
    """The ISO of out_dir's mssn<id>.bin files + extra ("<iso path>=<local path>")."""
    missions = list(missions)
    mods = [f"Media/Mission/mssn{m}.bin={out_dir}/mssn{m}.bin" for m in missions]
    return pack(name, mods + list(extra) + cache_mods(missions, out_dir), qs, xbe, copy)


def build_missions(spec_path, edit, make_xbe=None):
    """A spec's {"missions": {id: edits}}: edit(id, edits, data) changes each mission's bytes (a bytearray) in place; the
    files written, checked ("--force" on the command line: errors don't stop it) and packed. make_xbe(spec, out_dir) ->
    the XBE to ship (None: the plain one)."""
    from mission_header import MISSION_DIR
    spec, name, out_dir = open_spec(spec_path)
    files = {}
    for m, edits in spec["missions"].items():
        m = f"{int(m):04d}"
        with open(os.path.join(MISSION_DIR, f"mssn{m}.bin"), "rb") as f:
            files[m] = bytearray(f.read())
        edit(m, edits, files[m])
    write_missions(out_dir, files, "--force" in sys.argv)
    pack_missions(name, out_dir, files, spec.get("quicksave", True), make_xbe(spec, out_dir) if make_xbe else None)


def mission_cli(argv, doc, build, show, survey):
    """The command line of a mission tool: `build <spec>`, `all` (survey) or a mission number (show)."""
    if len(argv) >= 3 and argv[1] == "build":
        return build(argv[2])
    if len(argv) != 2:
        sys.exit(doc)
    if argv[1] == "all":
        return survey()
    show(f"{int(argv[1]):04d}")


def every_mission():
    """The vanilla missions' numbers, in order."""
    import glob
    from mission_header import MISSION_DIR
    return [os.path.basename(f)[4:8] for f in sorted(glob.glob(os.path.join(MISSION_DIR, "mssn*.bin")))]
