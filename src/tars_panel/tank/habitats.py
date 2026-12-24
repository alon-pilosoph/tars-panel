"""The places a tank can be: who lives there, what stands and sways in it, and how its light falls. What's painted for
one place only is in scenery.py; everything that can be said in numbers is here."""

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from .palette import BONE, MARBLE, RGB, STONE, WHALE_BONE, WOOD, Colours, tint

Stops = tuple[RGB, ...]


@dataclass(frozen=True)
class Floor:
    light: RGB
    mid: RGB
    dark: RGB
    start: int  # the row it starts at


@dataclass(frozen=True)
class Glow:
    """A soft light somewhere: a lantern, a vent, the sun on the water."""

    x: int
    y: int
    radius: int
    colour: RGB


@dataclass(frozen=True)
class Habitat:
    name: str
    about: str  # a few words, for whoever chooses one
    residents: Mapping[str, float]  # who lives here, and how often each is picked
    schools: tuple[str, ...]
    school_size: tuple[int, int]
    ramp: str  # the water's colours, surface to floor, "rrggbb rrggbb ..."
    water: Stops = ()  # the same before its light, which decides what counts as open water
    floor: Floor | None = None
    props: tuple[tuple[str, int, Colours], ...] = ()  # what stands on the floor: its drawing, where, its colours
    sway: tuple[tuple[int, int, str, str], ...] = ()  # weeds: where, how tall, two colours
    crab: bool = False
    bubbles: bool = True
    motes: str = ""  # what drifts down: "snow" or "leaves"
    lost: tuple[str, ...] = ()  # body colours that would vanish against this water
    pack: tuple[str, int] | None = None  # a few of a kind, usually, and one more
    pack_chance: float = 0.8
    cast: Callable[[random.Random], list[str]] | None = None  # who's in, for a place with its own idea of it
    sizes: tuple[int, ...] = (3, 4, 4)  # how many are picked, when it's not a pack
    surface: int = 0  # the row the water starts at: above it is sky
    ceiling: int = 5  # the highest a creature swims
    school_depth: int = 18
    shelf: str = ""  # the shape of the ground far behind (light.py)
    settled: bool = True  # the floor darkens towards the bottom
    beam: RGB = (25, 56, 56)  # what the light from above adds
    tilt: float = 0.25  # how far it leans
    ripples: bool = False  # light plays on the surface
    glows: tuple[Glow, ...] = ()
    sparkles: tuple[tuple[int, int], ...] = ()  # where something glints now and then
    lit_by_creatures: bool = False  # jellyfish, anglerfish and squid glow
    leaf: tuple[str, str, str] = ("084353", "138974", "79c85d")  # the foreground plants: shade, middle, tip


_GOLDEN: tuple[RGB, RGB, RGB] = ((235, 185, 100), (200, 145, 70), (160, 105, 50))
_PALE: tuple[RGB, RGB, RGB] = ((250, 235, 200), (225, 200, 155), (190, 160, 115))
_GREY: tuple[RGB, RGB, RGB] = ((110, 110, 135), (78, 78, 102), (55, 55, 78))
_BLUES = ("sky", "cyan", "blue")
_DARK_SPARKLES = ((7, 25), (55, 42), (15, 50), (44, 8), (27, 33))
_SEA: Stops = ((0, 110, 190), (0, 84, 165), (0, 62, 140), (0, 46, 115), (0, 36, 92))


def _arctic_cast(rng: random.Random) -> list[str]:
    """Penguins, mostly; else a narwhal, which has the water to itself."""
    if rng.random() < 0.38:
        return ["narwhal", "squid", "seal"]
    return ["penguin", "penguin", "penguin", rng.choice(["squid", "seal"])]


_ALL = (
    Habitat(
        "tank",
        "the home aquarium: weeds, a rock with a cave, a crab",
        residents={
            "clownfish": 5,
            "tang": 4,
            "angelfish": 4,
            "butterflyfish": 4,
            "puffer": 3,
            "seahorse": 3,
            "shark": 2,
            "betta": 3,
            "ray": 2,
            "turtle": 2,
            "jellyfish": 3,
            "octopus": 2,
            "anglerfish": 0.6,
        },
        schools=("tetra", "minnow"),
        school_size=(4, 7),
        ramp="3bcfd8 086fb8 073382 140f47",
        water=_SEA,
        crab=True,
        ripples=True,
    ),
    Habitat(
        "reef",
        "a coral reef in bright water, with an anemone",
        residents={
            "clownfish": 6,
            "butterflyfish": 5,
            "tang": 5,
            "angelfish": 2,
            "puffer": 3,
            "seahorse": 3,
            "octopus": 2,
            "turtle": 2,
            "ray": 1,
            "lionfish": 4,
        },
        schools=("chromis",),
        school_size=(6, 9),
        ramp="43dacf 088cb6 06438b 191d53",
        water=((0, 150, 200), (0, 130, 190), (0, 105, 175), (0, 80, 150), (0, 62, 130)),
        lost=_BLUES,
        shelf="soft",
        ripples=True,
    ),
    Habitat(
        "lagoon",
        "half above water: a palm island, a sailboat, day or sunset; a dolphin may leap",
        residents={
            "dolphin": 5,
            "turtle": 4,
            "ray": 2,
            "butterflyfish": 4,
            "clownfish": 3,
            "puffer": 4,
            "angelfish": 2,
        },
        schools=("minnow", "chromis"),
        school_size=(4, 6),
        ramp="40e2cd 0a9fb4 07609b 123e78",
        crab=True,
        lost=_BLUES,
        surface=16,
        ceiling=19,
        school_depth=31,
        shelf="slope",
        ripples=True,
    ),
    Habitat(
        "deep",
        "the deep sea: a smoking vent, lights in the dark, and something huge passing now and then",
        residents={"anglerfish": 5, "jellyfish": 5, "hatchet": 5, "viper": 4, "octopus": 2},
        schools=("lantern",),
        school_size=(5, 8),
        ramp="094b78 062852 051435 06091c",
        water=((0, 44, 112), (0, 34, 94), (0, 26, 78), (0, 20, 64), (0, 16, 52)),
        bubbles=False,
        sizes=(3, 3, 4),
        shelf="peaks",
        beam=(3, 14, 24),
        glows=(Glow(13, 47, 12, (102, 27, 8)),),
        sparkles=_DARK_SPARKLES,
        lit_by_creatures=True,
        leaf=("343068", "775b9b", "36c4d1"),
    ),
    Habitat(
        "shipwreck",
        "a wreck and its anchor on the sand",
        residents={
            "grouper": 4,
            "moray": 4,
            "octopus": 3,
            "clownfish": 3,
            "tang": 3,
            "puffer": 3,
            "angelfish": 2,
            "lionfish": 4,
        },
        schools=("sardine",),
        school_size=(6, 9),
        ramp="389cab 14597a 0c2e50 100f2f",
        water=((0, 95, 150), (0, 75, 135), (0, 56, 112), (0, 42, 92)),
        floor=Floor(*_GOLDEN, 57),
        props=(("wreck", 30, WOOD), ("anchor", 6, STONE)),
        sway=((2, 14, "forest", "green"), (20, 10, "green", "forest")),
        crab=True,
        shelf="steps",
        tilt=-0.43,
        ripples=True,
        glows=(Glow(40, 54, 12, (52, 21, 5)),),
    ),
    Habitat(
        "kelp forest",
        "tall kelp swaying up to the light",
        residents={
            "shark": 3,
            "seahorse": 4,
            "octopus": 2,
            "butterflyfish": 3,
            "tang": 3,
            "turtle": 2,
            "puffer": 2,
        },
        schools=("sardine", "chromis"),
        school_size=(6, 9),
        ramp="9cce79 197f72 075465 07233d",
        water=((20, 130, 130), (10, 105, 115), (0, 80, 98), (0, 60, 82)),
        floor=Floor(*_GREY, 58),
        sway=tuple(
            (x, tall, "forest", "green") for x, tall in ((4, 56), (13, 50), (24, 57), (46, 54), (55, 57), (61, 48))
        ),
        shelf="reeds",
        beam=(57, 68, 30),
        ripples=True,
    ),
    Habitat(
        "arctic",
        "under the ice, with penguins or a narwhal",
        residents={"penguin": 9, "narwhal": 5, "seal": 5, "squid": 2},
        schools=("sardine",),
        school_size=(5, 8),
        ramp="88eddc 278bba 1055a2 141e63",
        water=((60, 170, 215), (25, 135, 195), (5, 100, 170), (0, 72, 140), (0, 52, 112)),
        floor=Floor((215, 235, 250), (165, 200, 230), (125, 165, 205), 59),
        bubbles=False,
        motes="snow",
        lost=_BLUES,
        cast=_arctic_cast,
        ceiling=11,
        school_depth=23,
        shelf="peaks",
        tilt=-0.12,
        leaf=("375491", "658cca", "97dced"),
    ),
    Habitat(
        "sunken temple",
        "marble columns and arches, overgrown",
        residents={
            "turtle": 4,
            "angelfish": 4,
            "octopus": 3,
            "butterflyfish": 4,
            "tang": 3,
            "ray": 2,
            "lionfish": 4,
        },
        schools=("tetra", "chromis"),
        school_size=(5, 7),
        ramp="41c9b4 107990 074061 121938",
        water=((0, 125, 155), (0, 100, 142), (0, 78, 122), (0, 58, 100)),
        floor=Floor(*_PALE, 58),
        props=(("column", 4, MARBLE), ("stump", 20, MARBLE), ("column", 51, MARBLE)),
        sway=((33, 9, "green", "forest"),),
        shelf="arches",
        tilt=0.53,
        ripples=True,
    ),
    Habitat(
        "mangrove",
        "among mangrove roots, green light above",
        residents={"catfish": 4, "puffer": 4, "seahorse": 3, "ray": 3, "angelfish": 3, "discus": 2},
        schools=("minnow", "cardinal"),
        school_size=(6, 9),
        ramp="88bc68 317d58 104d51 142543",
        water=((70, 125, 85), (50, 105, 80), (32, 85, 72), (20, 66, 60)),
        floor=Floor((150, 120, 75), (115, 88, 55), (85, 65, 42), 58),
        crab=True,
        shelf="reeds",
        beam=(48, 48, 13),
    ),
    Habitat(
        "jungle river",
        "a green river with a sunken log, and often piranhas",
        residents={"piranha": 6, "catfish": 4, "discus": 5, "angelfish": 4, "axolotl": 4},
        schools=("cardinal",),
        school_size=(7, 10),
        ramp="9cbf51 3a854d 0c554d 0a2839",
        water=((60, 114, 62), (37, 90, 60), (22, 68, 53), (10, 46, 46)),
        floor=Floor((140, 100, 55), (108, 74, 40), (80, 54, 32), 57),
        props=(("log", 36, WOOD),),
        sway=((5, 26, "green", "lime"), (10, 18, "forest", "green"), (15, 22, "green", "lime")),
        pack=("piranha", 3),
        shelf="reeds",
        beam=(50, 53, 18),
        tilt=0.49,
        ripples=True,
    ),
    Habitat(
        "koi pond",
        "koi under lily pads, a stone lantern lit below",
        residents={"koi": 1},
        schools=("minnow",),
        school_size=(3, 5),
        ramp="6dcb95 1a8c83 116065 102e4b",
        water=((35, 135, 125), (22, 112, 112), (12, 90, 98), (5, 70, 82)),
        floor=Floor((165, 165, 160), (125, 128, 128), (92, 96, 100), 57),
        props=(("lantern", 50, STONE), ("stone", 6, STONE)),
        pack=("koi", 4),
        shelf="reeds",
        beam=(44, 58, 27),
        tilt=-0.28,
        ripples=True,
        glows=(Glow(52, 51, 11, (110, 50, 4)),),
        sparkles=((12, 8), (38, 6), (52, 51)),
    ),
    Habitat(
        "moonlight",
        "night, half above water: a moon and its reflection",
        residents={"jellyfish": 4, "squid": 4, "turtle": 3, "ray": 3, "seahorse": 2, "dolphin": 3},
        schools=("sardine",),
        school_size=(5, 8),
        ramp="47449b 252777 121653 090f2e",
        water=((14, 40, 120), (8, 30, 100), (4, 22, 80), (0, 16, 62)),
        floor=Floor((95, 100, 150), (62, 66, 112), (45, 48, 88), 58),
        sway=((6, 16, "teal", "blue"), (58, 20, "teal", "blue")),
        surface=14,
        ceiling=17,
        school_depth=29,
        shelf="slope",
        beam=(11, 14, 32),
        tilt=0.07,
        ripples=True,
        glows=(Glow(46, 14, 20, (20, 44, 83)),),
        sparkles=((17, 2), (32, 4), (60, 3), (44, 18)),
        lit_by_creatures=True,
        leaf=("273995", "1895bf", "55e3cb"),
    ),
    Habitat(
        "blue cave",
        "looking out of a dark cave into blue water",
        residents={
            "ray": 3,
            "turtle": 3,
            "tang": 3,
            "angelfish": 3,
            "shark": 2,
            "clownfish": 2,
            "whale-shark": 4,
        },
        schools=("sardine", "chromis"),
        school_size=(5, 8),
        ramp="",
        water=((0, 150, 230), (0, 125, 215), (0, 98, 190), (0, 74, 160)),
        bubbles=False,
        lost=_BLUES,
    ),
    Habitat(
        "lava",
        "red water over glowing cracks and vents",
        residents={"moray": 3, "nautilus": 4, "octopus": 3, "squid": 3, "puffer": 2},
        schools=("cardinal",),
        school_size=(4, 6),
        ramp="331044 471336 8c2030 d74924",
        water=((62, 14, 66), (56, 12, 52), (58, 12, 36), (68, 16, 22)),
        floor=Floor((90, 50, 50), (48, 28, 36), (34, 20, 28), 55),
        bubbles=False,
        lost=("red",),
        shelf="peaks",
        settled=False,
        beam=(0, 0, 0),
        glows=(Glow(6, 42, 11, (128, 39, 1)), Glow(60, 38, 12, (130, 42, 1)), Glow(31, 53, 19, (86, 24, 0))),
        lit_by_creatures=True,
        leaf=("661740", "af2846", "fc7530"),
    ),
    Habitat(
        "seagrass",
        "a seagrass meadow, where manatees graze",
        residents={"manatee": 6, "turtle": 3, "seahorse": 5, "puffer": 3, "ray": 2, "parrotfish": 3},
        schools=("minnow", "chromis"),
        school_size=(5, 7),
        ramp="5ee8c7 0e9ab4 056486 0a3855",
        water=((0, 165, 185), (0, 140, 175), (0, 112, 160), (0, 90, 140)),
        floor=Floor(*_PALE, 58),
        sway=tuple(
            (x, 7 + x * 7 % 6, "green", "lime") if x % 2 else (x, 5 + x * 5 % 6, "forest", "green")
            for x in range(0, 64, 3)
        ),
        lost=_BLUES,
        shelf="reeds",
        ripples=True,
    ),
    Habitat(
        "treasure",
        "a treasure chest that opens, coins and a skull",
        residents={"octopus": 5, "moray": 3, "clownfish": 4, "tang": 3, "parrotfish": 3, "puffer": 3},
        schools=("tetra",),
        school_size=(4, 7),
        ramp="20babc 076897 103572 17113c",
        water=_SEA,
        floor=Floor(*_GOLDEN, 57),
        props=(("chest", 36, WOOD), ("skull", 8, BONE)),
        sway=((26, 15, "green", "forest"), (58, 18, "purple", "pink")),
        crab=True,
        shelf="soft",
        tilt=-0.21,
        ripples=True,
        glows=(Glow(42, 54, 14, (81, 40, 2)), Glow(20, 59, 6, (44, 14, 37))),
        sparkles=((40, 53), (46, 60), (20, 59), (36, 61)),
    ),
    Habitat(
        "open ocean",
        "nothing but blue, a big school, and big fish",
        residents={
            "swordfish": 5,
            "tuna": 5,
            "sunfish": 4,
            "dolphin": 3,
            "shark": 3,
            "turtle": 2,
            "ray": 2,
            "whale-shark": 4,
        },
        schools=("sardine",),
        school_size=(9, 13),
        ramp="36cefa 0877d0 083a93 060c40",
        water=((20, 140, 235), (5, 112, 215), (0, 88, 190), (0, 64, 158), (0, 44, 122)),
        bubbles=False,
        lost=("sky", "blue"),
        pack=("tuna", 2),
        pack_chance=0.45,
        settled=False,
        tilt=0.43,
        ripples=True,
    ),
    Habitat(
        "jelly garden",
        "jellyfish drifting in purple water",
        residents={"jellyfish": 1},
        schools=("lantern",),
        school_size=(3, 5),
        ramp="8653c7 542990 271259 090d32",
        water=((70, 30, 130), (58, 24, 120), (42, 18, 104), (28, 14, 84)),
        bubbles=False,
        motes="snow",
        pack=("jellyfish", 5),
        shelf="slope",
        settled=False,
        beam=(35, 14, 45),
        sparkles=_DARK_SPARKLES,
        lit_by_creatures=True,
        leaf=("552382", "bf419f", "fd94e4"),
    ),
    Habitat(
        "harbour",
        "under a pier with hanging lamps",
        residents={
            "tuna": 2,
            "puffer": 3,
            "grouper": 3,
            "seal": 3,
            "seahorse": 3,
            "ray": 3,
            "trout": 3,
            "jellyfish": 2,
        },
        schools=("sardine", "minnow"),
        school_size=(6, 9),
        ramp="4bc6b5 146481 103755 0c142e",
        water=((20, 110, 125), (12, 90, 112), (5, 72, 96), (0, 55, 80)),
        floor=Floor(*_GREY, 58),
        props=(("anchor", 28, STONE),),
        sway=((40, 8, "forest", "green"),),
        crab=True,
        shelf="steps",
        tilt=-0.25,
        glows=(Glow(15, 10, 12, (101, 49, 10)), Glow(48, 10, 12, (101, 49, 10))),
    ),
    Habitat(
        "goldfish bowl",
        "goldfish, pink gravel and a castle",
        residents={"goldfish": 1},
        schools=("cardinal",),
        school_size=(0, 0),
        ramp="8ceee9 3bafdd 336ac5 462888",
        water=((110, 190, 235), (80, 165, 225), (55, 140, 210), (35, 115, 195)),
        props=(("castle", 38, tint("pink", "magenta")),),
        sway=((6, 30, "green", "lime"), (12, 20, "lime", "green"), (28, 14, "green", "lime")),
        lost=("white",),
        pack=("goldfish", 3),
        settled=False,
        tilt=-0.33,
        ripples=True,
    ),
    Habitat(
        "autumn lake",
        "amber water, falling leaves, trout",
        residents={"trout": 5, "catfish": 3, "goldfish": 2, "koi": 2},
        schools=("minnow",),
        school_size=(4, 6),
        ramp="ed9841 9b633a 503849 132642",
        water=((120, 95, 50), (92, 82, 52), (64, 68, 52), (42, 52, 48)),
        floor=Floor((130, 95, 55), (98, 70, 42), (72, 52, 34), 57),
        props=(("log", 4, WOOD),),
        sway=((46, 34, "gold", "rust"), (52, 40, "gold", "rust"), (58, 30, "rust", "gold")),
        motes="leaves",
        lost=("sand",),
        pack=("trout", 2),
        shelf="reeds",
        beam=(68, 46, 11),
        ripples=True,
        leaf=("663249", "c25336", "fdae43"),
    ),
    Habitat(
        "tide pool",
        "a shallow pool: starfish, urchins, clear light",
        residents={"clownfish": 5, "seahorse": 4, "butterflyfish": 4, "octopus": 3, "puffer": 3},
        schools=("chromis",),
        school_size=(3, 5),
        ramp="88edd0 2bbdbe 0d87a0 0e527e",
        water=((45, 182, 195), (18, 155, 182), (5, 129, 160), (0, 107, 140)),
        floor=Floor(*_PALE, 55),
        props=(
            ("stone", -3, STONE),
            ("stone", 53, STONE),
            ("urchin", 13, tint("purple")),
            ("star", 25, tint("orange")),
            ("urchin", 46, tint("magenta")),
            ("star", 36, tint("red")),
        ),
        crab=True,
        lost=_BLUES,
        shelf="steps",
        ripples=True,
    ),
    Habitat(
        "whale bones",
        "a whale's skeleton on the dark sea floor",
        residents={"hatchet": 4, "jellyfish": 3, "moray": 3, "nautilus": 4, "octopus": 3, "squid": 3},
        schools=("lantern",),
        school_size=(4, 7),
        ramp="24709a 0d365f 08203e 070c23",
        water=((0, 62, 118), (0, 48, 100), (0, 36, 82), (0, 27, 66)),
        floor=Floor(*_GREY, 57),
        props=(("whale-skull", 41, WHALE_BONE),),
        bubbles=False,
        motes="snow",
        shelf="peaks",
        settled=False,
        beam=(5, 18, 27),
        sparkles=_DARK_SPARKLES,
        lit_by_creatures=True,
        leaf=("272557", "485c98", "51b1bd"),
    ),
    Habitat(
        "sunlit well",
        "a cavern with one shaft of light",
        residents={"turtle": 4, "catfish": 3, "angelfish": 4, "discus": 4, "ray": 2, "axolotl": 4},
        schools=("cardinal", "tetra"),
        school_size=(5, 8),
        ramp="207665 0a4b51 052639 0b1126",
        water=((0, 92, 112), (0, 72, 96), (0, 54, 80), (0, 40, 64)),
        floor=Floor(*_GREY, 57),
        props=(("stone", 26, STONE),),
    ),
)

HABITATS: dict[str, Habitat] = {h.name: h for h in _ALL}


@dataclass(frozen=True)
class Dusk:
    """What sunset changes, in a place that has one."""

    ramp: str = "db627c 774273 333475 151c4b"
    beam: RGB = (45, 18, 19)
    glows: tuple[Glow, ...] = (Glow(46, 16, 18, (80, 40, 7)),)
    leaf: tuple[str, str, str] = ("37245b", "803274", "f36384")
    share: float = field(default=0.4)  # how many of its days are at sunset


DUSK = Dusk()
