"""Build time: the setlists and the Death Ball songs."""
import struct

# music (rando.c rando_music_table / rando_garage_song): the 8 chapter setlist codes' sides A / B
# (node 197 [100 + k], fn_117350 reads 0x1d37b0 + 8 k; the build repoints it at rd_music) and the
# Garage song (save +0x29f8: BGM id 0x1e + 0..29, Roboy's list)
MUSIC_TABLE, MUSIC_VANILLA = 0x1d37b0, [60, 61, 62, 63, 64, 75, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74]
# (user: each Death Ball race plays a random one of the Garage's 30 songs instead of its own, with its own code: vanilla
# race 1 sneakman, race 2 pathetic (Teknopathetic), race 3 buttrfly (Fly Like a Butterfly); 0514, the fight right after
# race 3, plays race 3's in vanilla and still does)
DB_SONGS = (52, 55, 37)
DB_MUSIC = {"0511": (52, 109), "0512": (55, 110), "0513": (37, 111), "0514": (37, 111)}


def db_music(data, m):
    """The race's 197 [its song] nodes -> 197 [its code]; a moved round has several (its switched-off nodes are copies)."""
    from events import nodes
    d = bytearray(data)
    if m in DB_MUSIC:
        song, code = DB_MUSIC[m]
        for n in nodes(d):
            if n["type"] == 197 and n["args"][0] == song:
                struct.pack_into("<i", d, n["offset"] + 20, code)
    return bytes(d)


BGM_TABLE, GARAGE_SONGS = 0x1d3878, 30
MUSIC_CHAPTERS = ["Chapter 1", "Chapter 2", "Chapter 3", "Chapter 4", "Chapter 5", "Chapter 6", "Chapter 7",
                  "Chapters 8 / 9"]
# Expanded music (rando.c xmus_files, F_XMUSIC; user, 2026-11-17): the user's setlists, BGM ids XMUS_ID + k, installed
# separately (not in the patcher); the game checks which files are on the disc (rando.c xmus_probe). The spoiler and the
# check assume all are. Their tracks (the user's "song list.txt"; C / D = Jet Set Radio, E / F = Bomb Rush Cyberfunk)
XMUS_ID = 0x100
XMUS = (("s_set_01c", "Everybody Jump Around, That's Enough, Funky Radio"),
        ("s_set_01d", "Rock it on, Up-Set Attack, O.K!HOUSE!!!!!"),
        ("s_set_01e", "JACK DA FUNK, Big City Life OV, Next To Me"),
        ("s_set_01f", "I Wanna Know, State of Mind, AGUA"),
        ("s_set_02c", "Miller Ball Breakers, Electric Tooth Brush, On the Bowl (A.Fargus Mix)"),
        ("s_set_02d", "'Bout the City, Magical Girl, Mischievous Boy, Super Brothers"),
        ("s_set_02e", "Funk Express, Watch Ya Back, Bounce Upon A Time"),
        ("s_set_02f", "Condensed Milk, hwbouths, Hair Dun Nails Dun"),
        ("s_set_03c", "Sneakman, Let Mom Sleep, Yappie Feet"),
        ("s_set_03d", "Dunny Boy Williamson Show, Magical Girl, Sweet Soul Brother"),
        ("s_set_03e", "Operate, Trinitron, Anime Break"),
        ("s_set_03f", "Last Hoorah, GET ENUF, DA PEOPLE"),
        ("set_04a", "Yellow Bream, Patrol Knob, Just Got Wicked, Slow, O.K!HOUSE!!!!!, The Scrappy"),
        ("set_04b", "Precious Thing, Chromebies, Two Days Off, In The Pocket, you can say hi"),
        ("s_set_05c", "Sweet Soul Brother, Super Brothers, Let Mom Sleep, Rock it On"),
        ("s_set_05d", "Mischievous Boy, Funky Radio, Electric Tooth Brush, Up-Set Attack"),
        ("s_set_05e", "Feel The Funk, Watch Ya Back, Operate, Refuse"),
        ("s_set_05f", "AGUA, Last Hoorah, Two Days Off, Condensed Milk"),
        ("s_set_06a", "Recipe for the Perfect Afro, Patrol Knob, 'Bout the City"),
        ("s_set_06b", "you can say hi, Condensed Milk, Hair Dun Nails Dun"),
        ("s_set_07c", "Sneakman, Up-Set Attack, That's Enough"),
        ("s_set_07d", "Yappie Feet, Miller Ball Breakers, On the Bowl (A.Fargus Mix)"),
        ("s_set_07e", "GET ENUF, Funk Express, Chromebies"),
        ("s_set_07f", "Chuckin Up, Scraped On The Way Out, I Wanna Kno"),
        ("s_set_08c", "Funky Plucker, Many Styles, Improvise"),
        ("s_set_08d", "Dragula, Slow, Just Got Wicked"),
        ("s_set_08e", "Da People, Watch Ya Back, Big City Life OV"),
        ("s_set_08f", "Two Days Off, Plume, Bounce Upon A Time"),
        ("s_set_09c", "Let Mom Sleep, Sneakman, Rock It On, Super Brothers, Sweet Soul Brother"),
        ("s_set_09d", "'Bout the City, That's Enough, Everybody Jump Around, Miller Ball Breakers, Funky Radio"),
        ("s_set_09e", "JACK DA FUNK, I Wanna Kno, Feel The Funk, Next to Me"),
        ("s_set_09f", "GET ENUF, Big City Life OV, Precious Thing, Da People"))
XMUS_DIR = "setlists"   # (the user's files; spec "expanded_music": ship them in the ISO)
# Streamer mode (rando.c xmus_cr / cr_bgm, F_STREAMER; user, 2026-11-18): the setlists and songs with a copyrighted track
# (the user's copyrightsongs.txt). Expanded files by pair (a C / D or E / F file plays its partner's half too); the
# vanilla setlists: s_set_02a / b, 05a / b, 08a / b (user, 2026-11-18)
XMUS_CLEAN = {2, 3, 10, 11, 28, 29, 30, 31}   # (s_set_01e/f, 03e/f, 09c/d, 09e/f)
CR_BGM = {0x1a, 0x1f, 0x22, 0x29, 0x2f, 0x3e, 0x3f, 0x41, 0x42, 0x47, 0x48, 0x49, 0x4a}   # (aisle10, birthday, intent, model; the setlists with them (the user's song list.txt): s_set_02a / b, 05a / b, 08a / b, 09a / b (intent at 19:28 / 6:01: found in the audio, 2026-12-18, seed 4c824388); set_04 = the Sewage setlist has aisle 10, user 2026-11-26)
