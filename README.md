# JSRF Randomizer

A free, unofficial randomizer for Jet Set Radio Future (xemu, Cxbx-Reloaded, original Xbox).

**Page and download:** https://yayodelariva.github.io/jsrf-randomizer/

You need your own unmodified copy of the game. No game is included here, and this project isn't affiliated with SEGA.
Bugs: tell us on [Discord](https://discord.gg/bdkSFfMgAa) or open an [issue](https://github.com/yayodelariva/jsrf-randomizer/issues), with the logs folder made by the patcher.

To play, use the patcher from the page. The rest of this file is about the source code, as of v0.9.2 Beta.

## What's here

| Where | What |
|---|---|
| `tools/rando_ingame.py` | the command line: build, self-check, spoilers |
| `tools/rando/` | build steps, and a Python twin of the in-game randomizer (seeds, settings, spoilers) |
| `tools/recolour/` | the C that runs inside the game: `recolour.c` includes `rando.c`, which includes `rando/*.c`, one file per feature |
| `tools/recolour.py`, `tools/rando_stubs.py`, `tools/xbe_patch.py` | put that code in `default.xbe` (a new section, `.outfit`) and hook the game to it |
| `tools/hook_sites.py` | lists every byte of the game's own code the mod changes |
| `tools/patch_kit.py`, `tools/patcher/` | the Windows patcher, which builds the mod from the player's own game |
| `layouts/` | build specs, and `marks/`: in-game positions the build uses |
| `docs/` | the download page |

The other files in `tools/` read and edit the game's formats (missions, textures, ISOs). Comments that point to
`docs/*.md` refer to research notes that aren't part of this repository.

## Building (Linux)

Needs Python 3 with Pillow, gcc (x86, able to compile with `-m32`) and binutils.

1. Put the USA game here as a trimmed ISO named `JSRF - Jet Set Radio Future (USA).xiso.iso`.
2. Extract it: `python3 tools/xiso.py extract "JSRF - Jet Set Radio Future (USA).xiso.iso" extracted`
3. Build: `python3 tools/rando_ingame.py build layouts/RANDO_V092_beta_release.json`

The result is `out/JSRF_RANDO_V092_beta_release.xiso.iso`; its `default.xbe` and edited files are in `out/layouts/`.

| Command | What it does |
|---|---|
| `python3 tools/rando_ingame.py check` | compares the in-game C with its Python twin on every mission |
| `python3 tools/rando_ingame.py spoiler <seed>` | what a seed does |
| `python3 tools/hook_sites.py -v` | after a build: the game code addresses it changes |

## The patcher

See the top of `tools/patch_kit.py`: `make` turns a vanilla ISO and a built ISO into a patch, `exe` packs patches into the
Windows program compiled from `tools/patcher/jsrfpatch.c` (mingw-w64).

## Credits

The mission and stage file layouts build on the [JSRF ModTool](https://github.com/neodoso/JSRF_ModTool) by neodos.

## License

[MIT](LICENSE). It covers this project's own code, not Jet Set Radio Future, which belongs to SEGA.
