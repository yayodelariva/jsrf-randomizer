#!/usr/bin/env python3
"""The names in the game's English lines follow the seed (user, 2026-12-14: "can we make all the text in the game reference
the right randomized characters?"; talks, goals and radio first, the cutscenes' subtitles later).

LINES = hand-written versions of every line that names a swappable character, used only when one of its characters is
swapped (else the vanilla text stays, byte for byte). Slots ({X:ID}), ID a vanilla character of IDS:
  N the name            S the name's possessive
  T the gang, mid-sentence ("the Immortals", "Poison Jam", "the Gouji crew")   C the same at a sentence's start
  P / Q T's / C's possessive
  {M:ID} nothing shown: the line is about ID without a name
  {V:ID|one|many} the verb: many for the gangs with a plural name
Singles' lines have no he / she; a person standing in for a gang is a crew. Pages ($r, $a) are kept as vanilla's (the
talk header counts them); $n is put in by the game (rando.c nt_wrap), so a page must fit 2 lines for every name: check().
The story's own Yoyo, Hayashi, Gouji and the Noise Tanks aren't swapped in the text."""
import re

IDS = {"BEAT": 0, "CORN": 1, "GUM": 2, "COMBO": 3, "RHYTH": 4, "GARAM": 8, "BOOGIE": 9, "CUBE": 10, "LS": 11, "PJ": 12, "IM": 14, "DR": 15,
       "R99": 16, "ROBOY": 19, "CLUTCH": 20, "JAZZ": 21, "ZB": 23}
CODE = {"N": 1, "S": 2, "T": 3, "C": 4, "P": 5, "Q": 6, "V": 7}
SEP = 8           # (the verb's forms: 7 id one 8 many 8; id = 0x10 + the character: never a 0)
W_TALK, W_RADIO, W_BANNER, W_SCENE = 34, 34, 40, 45   # (W_SCENE: the event subtitles' longest vanilla line)
THE = (11, 14, 15)          # (gangs whose name takes "the")
MANY = (11, 13, 14, 15)     # (plural names)
PLAIN = (12, 16, 23)        # (gangs named without it)

# (talk ids, the vanilla text (whole pages), ours)
TALKS = [
    ((0, 1), "Heh... Tell you what. Find Gum.$nShe's the one you wanna talk to.$rJust get close to her and pull$nthe ",
     "Heh... Go find {N:GUM}. That's who you wanna talk to.$rJust get close and pull the "),
    ((5,), "But hey, if you ever feel like$npracticin', just find Roboy.$rHe can be a real pain$nsometimes... actually,$r"
           "he's a real pain all the time,$rbut he should be able to help$nyou out.$rHe'll help you set your game$nsettings$r"
           "and show you how to save your$ngame , too. He's cool like that.$r",
     "But if you feel like practicin', just find {N:ROBOY}.$rA real pain sometimes... actually,$ra real pain all the time,$r"
     "but you'll get some help there.$rYou can set your game settings$rand learn how to save your game, too. Cool like that.$r"),
    ((6,), "Gum said WHAT about me??$rHeh... Anyway, the name's Roboy,$nbut I'm sure you knew that.$r",
     "{N:GUM} said WHAT about me??$rAnyway, the name's {N:ROBOY}, but I'm sure you knew that.$r"),
    ((32,), "Did Poison Jam take the$ngoddess statue?$r", "Did {T:PJ} take the goddess statue?$r"),
    ((35,), "Man, those Poison Jam freaks$nare out of control.$r", "Man, {T:PJ} {V:PJ|is|are} out of control.$r"),
    ((38,), "Rapid 99 of 99th Street.$r", "{C:R99} of 99th Street.$r"),
    ((38,), "Some say Rapid 99 and Poison Jam$nare sworn enemies$r", "Some say {T:R99} and {T:PJ} are sworn enemies$r"),
    ((38,), "A friend of mine told me that$nthe girls in Rapid 99 are real$rlookers.$r",
     "A friend of mine told me that {T:R99} {V:R99|is|are} real$rlookers.$r"),
    ((41, 56), "So you think Poison Jam is$nafter us?$r", "So you think {T:PJ} {V:PJ|is|are} after us?$r"),
    ((51,), "We actually found Roboy in a$ndumpster.$rCorn fixed him up real nice.$r",
     "We actually found {N:ROBOY} in a dumpster.$r{N:CORN} did a real nice fix-up job.$r"),
    ((53,), "You meet Rapid 99 yet?$r", "You meet {T:R99} yet?$r"),
    ((54,), "I heard Rapid 99 used to run$nunder a leader named Cube...$r", "I heard {T:R99} used to follow {N:CUBE}...$r"),
    ((60,), "I had a feeling Poison Jam$nwould have their hideout$r", "I had a feeling {T:PJ} would have their hideout$r"),
    ((62,), "that Poison Jam took.$nWe better hurry, or things are$r", "that {T:PJ} took. We better hurry, or things are$r"),
    ((63,), "is it true that Poison Jam$nused to cause trouble in$r", "is it true that {T:PJ} used to cause trouble in$r"),
    ((68,), "But we gotta take care of$nthose Immortals.$r", "But we gotta take care of {T:IM}.$r"),
    ((69, 78), "He'll be back soon, I'm sure.$nI heard the Immortals hang out$r",
     "He'll be back soon, I'm sure. I heard {T:IM} {V:IM|hangs|hang} out$r"),
    ((71, 80), "Thing that ticks me off most$nis, the Immortals ain't worth$r", "Thing that ticks me off most is, {T:IM} ain't worth$r"),
    ((75,), "When it comes down to it, the$nImmortals are just dried up$rmummies, man.$rI bet they all nasty under$nthose bandages.$r",
     "When it comes down to it, {T:IM} ain't all$rthat, man.$rI bet they're all talk and no bite, anyway.$r"),
    ((77,), "I'll send those Immortals back$nto the grave as many times as$r", "I'll send {T:IM} packin' as many times as$r"),
    ((95,), "Actually, they say that Roboy$nis actually a Noise Tank$rprototype. Don't tell him that$nthough, ok?$r"
            "We don't wanna make him cry or$nnothin'.$r",
     "They say that {N:ROBOY} is actually a Noise Tank$rprototype. Don't spread that around, ok?$rWe don't want any tears or nothin'.$r"),
    ((108,), "Poison Jam knows something$nabout Yoyo. I know they do.$r",
     "{C:PJ} {V:PJ|knows|know} something about Yoyo. I know they do.$r"),
    ((114,), "I hear that Poison Jam's woman$nleader has been showin' her$rface in town.$r",
     "I hear that {P:PJ} leader has been showin' up$raround town.$r"),
    ((136,), "So is that Clutch guy in with$nRokkaku too?$rOr is he just a little punk?$r",
     "So is {N:CLUTCH} in with Rokkaku too?$rOr just a little punk?$r"),
    ((179,), "My name is Roboy. $rOh, my real name is Roboy, and$nmy nickname is Roboy.$rBut you can call me Roboy...$nor Master Roboy.$r",
     "My name is {N:ROBOY}. $rOh, my real name is {N:ROBOY}, and my nickname is {N:ROBOY}.$rBut you can call me Boss... or Master {N:ROBOY}.$r"),
    ((21,), "Roboy's training changes as$nyour skill level changes,$r", "{S:ROBOY} training changes as your skill level changes,$r"),
    ((50,), "Roboy told you, right?$r", "{N:ROBOY} told you, right?$r"),
    ((57,), "and I'll tell you where Poison$nJam's hide out is.$r", "and I'll tell you where {P:PJ} hideout is.$r"),
    ((58,), "I'll tell you where Poison$nJam's hideout is.$r", "I'll tell you where {P:PJ} hideout is.$r"),
    ((66,), "Poison Jam are... kinda cute!$r", "{C:PJ} {V:PJ|is|are}... kinda cute!$r"),
    ((79,), "Those Immortals really get on$nmy nerves", "{C:IM} really {V:IM|gets|get} on my nerves"),
    ((226,), 'Oh? Is the Immortals sleeping $nin the coffin or what?$rGo and conquer "Hikage Street",$n"Kibogaoka Hill", and $r'
             '"The skyscraper district"...$nwhile those mummies are sleeping! $r',
     'Oh? {V:IM|Is|Are} {T:IM} sleeping on the job or what?$rGo and conquer "Hikage Street",$n"Kibogaoka Hill", and $r'
     '"The skyscraper district"...$nwhile they are sleeping! $r'),
    # (no name in the line, only he / she / girl / guy: {M:ID} says who it is about; user 2026-12-14)
    ((3,), "Why don't you talk to her now? $r", "{M:GUM}Why don't you talk to them now? $r"),
    ((11,), "I heard there's some headphone$rwearin' freak creepin' up$nin here.$rIf I could just find him,$nI'd show him what's up....$r",
     "{M:BEAT}I heard there's some$rfreak creepin' up in here.$rIf I could just find 'em, I'd show 'em what's up....$r"),
    ((24,), "Now that you mention it, there$rwas this huge guy wandering$naround there...$r",
     "{M:COMBO}Now that you mention it, there$rwas somebody wandering around there...$r"),
    ((37,), "that some weird-lookin' girl's$rbeen hangin' out at$nRokkaku-dai Heights.$r",
     "{M:RHYTH}that somebody weird's$rbeen hangin' out at$nRokkaku-dai Heights.$r"),
    ((72, 81), "There's this lightning-quick$ngirl over at Kibogaoka Hill.$rDunno if she's still there.$n",
     "{M:BOOGIE}There's somebody lightning-quick over at Kibogaoka Hill.$rDunno if they're still there.$n"),
    ((85,), "they've got the wrong girl!$n", "{M:JAZZ}they've got the wrong person!$n"),
    ((98,), "Oh yeah, that girl from the$nstadium\x81c$rI heard she's been lookin' for$nus.$rYou seen her yet?$r",
     "{M:JAZZ}Oh yeah, somebody from the stadium...$rI heard they've been lookin' for us.$rYou seen 'em yet?$r"),
    ((99,), "Oh yeah, that girl from the$nstadium...$rI heard she's been lookin' for$nus.$rYou seen her yet?$r",
     "{M:JAZZ}Oh yeah, somebody from the stadium...$rI heard they've been lookin' for us.$rYou seen 'em yet?$r"),
    ((111,), "By the way, that girl from the$nstadium is looking for us.$r", "{M:JAZZ}By the way, somebody from the stadium is looking for us.$r"),
    ((133,), "I think he's hiding something.$r", "{M:CLUTCH}I think they're hiding something.$r"),
]

# (the whole vanilla text of a goal (239) / radio (191 / 192) node, ours)
BANNERS = [
    ("Go look for gigantic socio-trouble, Poison Jam!", "Go look for gigantic socio-trouble, {T:PJ}!"),
    ("Trace Combo as the same way as he did without falling down.", "Follow {S:COMBO} path without falling down."),
    ("Cover up all that Poison Jam graffiti!", "Cover up all of {P:PJ} graffiti!"),
    ("Make a lap around Chuo Street! and make a goal before Poison Jam! ", "Make a lap around Chuo Street! and make a goal before {T:PJ}!"),
    ("Collect more flags than Rapid 99!", "Collect more flags than {T:R99}!"),
    ("Collect more flags than the Love Shockers!", "Collect more flags than {T:LS}!"),
    ("Spray the backs of Poison Jam!", "Spray the backs of {T:PJ}!"),
    ("Spray the backs of all the Immortals!", "Spray the backs of {T:IM}!"),
    ("Cover up all of the Immortals' graffiti!", "Cover up all of {P:IM} graffiti!"),
    ("Go look for Immortals!", "Go look for {T:IM}!"),
    ("Find Poison Jams secret hideout!", "Find {P:PJ} secret hideout!"),
]
RADIO = [
    ("The little punk, Beat took off$ntoward the sewer.$a$rYou might wanna chase after him.$r$e$r",
     "The little punk, {N:BEAT} took off toward the sewer.$a$rYou might wanna give chase.$r$e$r"),
    ("Go look for gigantic socio-trouble, Poison Jam! $r$e$r", "Go look for gigantic socio-trouble, {T:PJ}!$r$e$r"),
    ("Trace Combo as the same way as$nhe did without falling down.$r$e$r", "Follow {S:COMBO} path without falling down.$r$e$r"),
    ("Poison Jam is now getting out of$ncontrol at Rokkaku-dai Heights!$r$e$r",
     "{C:PJ} {V:PJ|is|are} out of control at Rokkaku-dai Heights!$r$e$r"),
    ("Poison Jam's worst enemy, $c5Rapid99$c1,$nhas been seen on 99th Street.$r$e$r",
     "{Q:PJ} rivals, $c5{T:R99}$c1, hit 99th Street!$r$e$r"),
    ("$c5Go talk to Rapid 99$c1 after collecting $c5$g25$nmore Graffiti Souls$c1.$r$e$r",
     "$c5Go talk to {T:R99}$c1 after $c5$g25 more Graffiti Souls$c1.$r$e$r"),
    ("What? Can't get out? $a$rDid Rapid 99 send you to your$ndoom? Ha, ha, ha!$r$e$r",
     "What? Can't get out? $a$rDid {T:R99} send you to your doom? Ha, ha, ha!$r$e$r"),
    ("Smells like Poison Jam, alright.$r$e$r", "Smells like {T:PJ}, alright.$r$e$r"),
    ("You.$a$rThe great Roboy shall teach you$na lesson. Come here.$r$e$r",
     "You.$a$rThe great {N:ROBOY} shall teach you a lesson. Come here.$r$e$r"),
    ("Wipe out the Immortals' graffiti$nat Hikage Street, Kibogaoka Hill,$a$rand the skyscraper district.$r$e$r",
     "Wipe out {P:IM} tags at Hikage Street, Kibogaoka Hill,$a$rand the skyscraper district.$r$e$r"),
    ("The territory of the Immortals$nis located beyond Tokyo$a$rUnderground Sewage Facility!$nYou know how to get there,$a$rdon't ya?$r$e$r",
     "{Q:IM} territory is located beyond Tokyo$a$rUnderground Sewage Facility!$nYou know how to get there,$a$rdon't ya?$r$e$r"),
    ("Have you gotten a chance to$nsay Hello! to the Immortals?$a$rIf you wanna go see them now,$ndon't you go out of your way,$a$rbut move on!$r$e$r",
     "Have you gotten a chance to say Hello! to {T:IM}?$a$rIf you wanna go see them now,$ndon't you go out of your way,$a$rbut move on!$r$e$r"),
    ("Those nasty Immortals have$narisen from their tombs and$a$rshowed up in the skyscraper$ndistrict and Pharaoh Park!$r$e$r",
     "{C:IM} {V:IM|has|have} come out of hiding and$a$rshowed up in the skyscraper$ndistrict and Pharaoh Park!$r$e$r"),
    ("Will we get to see the Immortals$nfinally work their magic tonight?$r$e$r", "Will we see {T:IM} finally work their magic tonight?$r$e$r"),
    ("Those Immortal punks are actually$nstupid enough to think...$a$rI'm, sorry, I mean, they actually$nbelieve they're part of$a$rthe Egyptian royal family...$nngimme a break.$r$e$r",
     "{C:IM} {V:IM|is|are} actually stupid enough to think...$a$rI'm, sorry, I mean, they actually$nbelieve they're$a$rthe greatest gang in Tokyo...$ngimme a break.$r$e$r"),
    ('The Doom Riders used to be called$n"Hell Bikers", but it seems they$a$rgot their skulls pulverized in$na tangle with the Rokkaku Police$a$r? No, seriously - and now they\'ve$nhad their skulls replaced$a$rwith helmets. Oh...scary! $r$e$r',
     '{C:DR} used to be called "Hell Bikers", but they$a$rgot their skulls pulverized in$na tangle with the Rokkaku Police$a$r? No, seriously - and now they\'ve$nhad their skulls replaced$a$rwith helmets. Oh...scary! $r$e$r'),
    ("Damn, those Immortals are ugly...$a$rSo ugly, not even their mother$ncould love them!$r$e$r",
     "Damn, {T:IM} {V:IM|is|are} ugly...$a$rSo ugly, not even their mother$ncould love them!$r$e$r"),
    ("We are not called Immortals$nby coincidence, you infidels.$a$rStrike us down,$nand we will rise again!$r$e$r",
     "We're not called {T:IM} by coincidence, you infidels.$a$rStrike us down,$nand we will rise again!$r$e$r"),
    ("Preaching a message of love$nand death ?$a$rIt's that loveable team of$npsychos ? the Love Shockers!!$a$rWho's gonna bear the brunt of$ntheir message today?$r$e$r",
     "Preaching a message of love$nand death ?$a$rIt's that loveable team of psychos, {T:LS}!!$a$rWho's gonna bear the brunt of$ntheir message today?$r$e$r"),
    ("Haha! You have the honor to be$ndefeated by the Love Shockers!$a$rPerhaps you should just roll$nover now and save yourselves$a$rthe trouble?$r$e$r",
     "Haha! You have the honor to be defeated by {T:LS}!$a$rPerhaps you should just roll$nover now and save yourselves$a$rthe trouble?$r$e$r"),
    ("Seems like Clutch is hanging$nout at $c5Kibogaoka Hill$c1.$r$e$r", "Seems like {N:CLUTCH} is hanging out at $c5Kibogaoka Hill$c1.$r$e$r"),
    ("Seems like this time,$a$rthe elusive $c5Clutch$c1 is kickin' it$nover in $c5the skyscraper district$c1.$r$e$r",
     "Seems like this time,$a$rthe elusive $c5{N:CLUTCH}$c1 is over in $c5the skyscraper district$c1.$r$e$r"),
    ("Pssst. I heard that $c5Clutch$c1$nescaped to $c5Chuo Street$c1 now that$a$rhe's been burned by the GG's.$r$e$r",
     "Pssst. I heard that $c5{N:CLUTCH}$c1 escaped to $c5Chuo Street$c1 after$a$rgetting burned by the GG's.$r$e$r"),
    ("Get $c5Clutch$c1 and take back$nthose $c5Graffiti Souls$c1!$r$e$r", "Get $c5{N:CLUTCH}$c1 and take back those $c5Graffiti Souls$c1!$r$e$r"),
    ("This is it! Now return to$nthe $c5Garage$c1 and talk to$a$r$c5Clutch$c1.$r$e$r",
     "This is it! Now return to$nthe $c5Garage$c1 and talk to$a$r$c5{N:CLUTCH}$c1.$r$e$r"),
    ("Yo! It's time to head off to$nPoison Jam's hideout, the $c5Tokyo$a$rUnderground Sewage Facility$c1$nunder Rokkaku-dai Heights!$r$e$r",
     "Yo! It's time to head off to {P:PJ} hideout, the $c5Tokyo$a$rUnderground Sewage Facility$c1$nunder Rokkaku-dai Heights!$r$e$r"),
    ("Cover up all that $c5Poison Jam graffiti$c1!$r$e$r", "Cover up all of $c5{P:PJ} graffiti$c1!$r$e$r"),
    ("Cover up all of the $c5Immortals' graffiti$c1!$r$e$r", "Cover up all of $c5{P:IM} graffiti$c1!$r$e$r"),
    ("Cover up all of the $c5Immortals' graffiti$c1!$r$e$r ", "Cover up all of $c5{P:IM} graffiti$c1!$r$e$r "),
    ("Man! Poison Jams are getting$nout of hands at Chuo Street!$a$rYou are not gonna leave 'em$nalone like that, are ya?$r$e$r",
     "Man! {C:PJ} {V:PJ|is|are} getting out of hand at Chuo Street!$a$rYou are not gonna leave 'em$nalone like that, are ya?$r$e$r"),
    ("Man! Poison Jams are getting $nout of hands at Chuo Street!$a$rYou are not gonna leave 'em$nalone like that, are ya?$r$e$r",
     "Man! {C:PJ} {V:PJ|is|are} getting out of hand at Chuo Street!$a$rYou are not gonna leave 'em$nalone like that, are ya?$r$e$r"),
]
# (the move tutorial 3411 and the Death Ball practice 0515: pictures above the text, so its own line breaks)
# the event scenes' subtitles (scene numbers, the vanilla text (whole pages), ours; NT3, user 2026-12-14: a trial first).
# The game reads the scene file whole; rando.c scene_names moves the subtitle chunk past the file's end, so a line may grow.
SCENES = [
    ((10,), "Damn! It's Poison Jam!$r", "Damn! It's {T:PJ}!$r"),   # (Shibuya Terminal Ch1, 0120: Poison Jam show up; ✔ NT3)
    # (the rest, NT4; e063 "The Doom Riders have been knocked out cold!" and e080 "The Immortals have arrived!" have no
    # room past their file's end: vanilla)
    ((60,), "Spray your tag on the backs of$nthe Immortals and rescue Yoyo!$r",
     "Spray your tag on the backs of {T:IM} and rescue Yoyo!$r"),   # (0480)
    ((64,), "The bringers of the seven plagues$nthe Immortals!!$r", "The bringers of the seven plagues,$n{T:IM}!!$r"),   # (0510 Death Ball)
    ((66,), "The missionaries of love and death,$nthe Love Shockers!!$r", "The missionaries of love and death,$n{T:LS}!!$r"),
    ((113,), "those hard-headed bikers,$nthe Doom Riders!!$r", "those hard-headed bikers,$n{T:DR}!!$r"),
    ((78,), "It's the Doom Riders!$r", "It's {T:DR}!$r"),   # (0720 / 0920)
    ((79,), "Whoa! The Love Shockers just$nshowed up from outta nowhere!$r",
     "Whoa! {C:LS} just showed up from outta nowhere!$r"),   # (0725 / 0925)
    ((212,), "And Poison Jam has been heating up $nthe streets$r",
     "And {T:PJ} {V:PJ|has|have} been heating up the streets$r"),   # (0296, DJ K)
    ((212,), "with their rivalry with the queens of $n99th Street,$r", "{M:R99}with their rivalry with the crew of$n99th Street,$r"),
    ((212,), "Rapid 99!$r", "{C:R99}!$r"),
    ((212,), "These ladies hate seafood with a passion$r", "{M:R99}They hate seafood with a passion$r"),
    ((212,), "and fight with those fish-faced fools,$nPoison Jam,like cats and dogs.$r",
     "and fight with {T:PJ} like cats and dogs.$r"),
    ((220,), "The GG's defeated Rapid 99$r", "The GG's defeated {T:R99}$r"),   # (0396)
    ((220,), "and forced them to fess up about the$nwhereabouts of Poison Jam's hideout.$r",
     "and forced them to fess up about the$nwhereabouts of {P:PJ} hideout.$r"),
    ((230,), "and crashed Poison Jam's$nlittle sewer party.$r", "and crashed {P:PJ} little sewer party.$r"),   # (0496)
    ((230,), "Their boss, Cube, got away,$r", "Their boss, {N:CUBE}, got away,$r"),
    ((230,), "but it was obviously Poison Jam$nwho kidnapped the statue.$r", "but it was obviously {T:PJ} who kidnapped the statue.$r"),
    ((240,), "The GG's fell for the Immortals' trap$nhook, line, and sinker, baby!$r",
     "The GG's fell for {P:IM} trap$nhook, line, and sinker, baby!$r"),   # (0596)
    ((240,), "The Immortals sure played it smooth?$r", "{C:IM} sure played it smooth?$r"),
]

LESSON = [
    (b"and$npull the $c5\x81gLeft Trigger\x81h$c1 when$nthe cursor is $c5locked onto Roboy$c1!", "and$npull the $c5\x81gLeft Trigger\x81h$c1 when$nyou're $c5locked onto {N:ROBOY}$c1!"),
    (b"Lock onto $c5Roboy while moving$c1!", "Lock onto $c5{N:ROBOY} while moving$c1!"),
    (b"$c5Lock your sight onto Roboy$c1", "$c5Lock your sight onto {N:ROBOY}$c1"),
    (b"on $c5Jazz$c1,$n$c5pass it to her$c1 with", "on $c5{N:JAZZ}$c1,$n$c5pass the ball$c1 with"),
    (b"$c5Tag Roboy$c1!", "$c5Tag {N:ROBOY}$c1!"),
]


def compile_line(src, width):
    """rando.c's template: u32 mask of its characters, u8 width (0 = its own breaks), the text with slot codes, 0."""
    mask = 0

    def slot(m):
        nonlocal mask
        kind, rest = m.group(1), m.group(2).split("|")
        c = IDS[rest[0]]
        mask |= 1 << c
        if kind == "M":
            return ""
        s = chr(CODE[kind]) + chr(0x10 + c)
        return s + (f"{rest[1]}{chr(SEP)}{rest[2]}{chr(SEP)}" if kind == "V" else "")
    txt = re.sub(r"\{([NSTCPQVM]):([^}]*)\}", slot, src)
    assert "{" not in txt, src
    return mask.to_bytes(4, "little") + bytes([width]) + txt.encode("latin-1") + b"\0"


def gang_name(c, names, cap=False):
    n = names[c] + ("s" if c == 13 else "")
    if c in PLAIN:
        return n
    return ("The " if cap else "the ") + (n if c in THE or c == 13 else n + " crew")


def own(n):
    return n + ("'" if n.endswith("s") else "'s")


def expand(tpl, who, names):
    """rando.c nt_expand + nt_wrap: who(c) = who vanilla c is in this run. Returns bytes (no 0)."""
    width, t = tpl[4], tpl[5:tpl.index(b"\0", 5)].decode("latin-1")
    out, i = "", 0
    while i < len(t):
        k = ord(t[i])
        if not 1 <= k <= 7:
            out += t[i]
            i += 1
            continue
        c = who(ord(t[i + 1]) - 0x10)
        i += 2
        if k == 7:
            one, many = t[i:].split(chr(SEP), 2)[:2]
            i += len(one) + len(many) + 2
            out += many if c in MANY else one
        else:
            n = names[c] if k <= 2 else gang_name(c, names, k in (4, 6))
            out += own(n) if k in (2, 5, 6) else n
    return (wrap(out, width) if width else out).encode("latin-1")


def wrap(s, width):
    out, col, sp, spcol, i = [], 0, -1, 0, 0
    while i < len(s):
        if s[i] == "$" and i + 1 < len(s):
            n = 3 if s[i + 1] == "c" else 2
            out += s[i:i + n]
            if s[i + 1] in "nra":
                col, sp = 0, -1
            i += n
            continue
        out.append(s[i])
        col += 1
        if s[i] == " ":
            sp, spcol = len(out) - 1, col
        elif col > width and sp >= 0:
            out[sp:sp + 1] = "$n"
            col -= spcol
            sp = -1
        i += 1
    return "".join(out)


def room(tpl, names):
    """The longest result over every stand-in (+ the 0)."""
    ids = [c for c in range(24) if int.from_bytes(tpl[:4], "little") >> c & 1]
    return 1 + max(len(expand(tpl, lambda c: ids and z if c in ids else c, names)) for z in range(24))


def check(names):
    """Every page of every line fits its width and 2 lines for every stand-in pair; the talks keep their $r count."""
    bad = []
    rows = [(v, s, W_TALK) for _, v, s in TALKS] + [(v, s, W_RADIO) for v, s in RADIO] + [(v, s, W_BANNER) for v, s in BANNERS]
    rows += [(v, s, W_SCENE) for _, v, s in SCENES]
    for van, src, w in rows:
        tpl = compile_line(src, w)
        if van.count("$r") != src.count("$r") or van.count("$a") != src.count("$a"):
            bad.append((src, "pages"))
        ids = [c for c in range(24) if int.from_bytes(tpl[:4], "little") >> c & 1]
        for z in range(24):
            for y in range(24) if len(ids) > 1 else (z,):
                out = expand(tpl, lambda c: z if c == ids[0] else y, names).decode("latin-1")
                for page in re.split(r"\$r|\$a", out):
                    ls = [re.sub(r"\$c.|\$.", "", x) for x in page.split("$n")]
                    if len(ls) > 2 or max(map(len, ls)) > w:
                        bad.append((src, names[z], names[y], page))
    return bad


if __name__ == "__main__":
    import chars
    nm = [n for _, n in chars.IDS]
    b = check(nm)
    seen = set()
    for x in b:
        if x[0] not in seen:
            seen.add(x[0])
            print(x)
    print(len(b), "problems,", len(TALKS), "talk lines,", len(BANNERS), "goals,", len(RADIO), "radio,", len(LESSON), "lesson lines")
    print(sum(len(compile_line(s, 1)) for *_, s in TALKS + BANNERS + RADIO + LESSON), "bytes of templates")
