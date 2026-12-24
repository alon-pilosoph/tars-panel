"""Who can live in the tank: how each swims, where it likes to be, and the colours it comes in."""

from dataclasses import dataclass

# Body, shade ("" for a darker body) and second colour ("" for the body's), by name (palette.COLOURS).
ColourSet = tuple[str, str, str]


@dataclass(frozen=True)
class Species:
    name: str
    speed: float  # pixels a second, unhurried
    depth: float  # the row it keeps to
    colours: tuple[ColourSet, ...]
    tail: int = 0  # how many columns of its drawing beat from side to side
    big: bool = False  # takes room: at most one in a tank, unless a place says so
    schools: bool = False  # tiny, and swims in a school
    languid: bool = False  # moves its fins slowly
    shadow: bool = True  # shades the water just under it
    size: tuple[int, int] | None = None  # for those drawn in motion rather than from a sprite
    margin: tuple[int, int] = (0, 0)  # extra room it needs at the sides, and above and below


def _all(*species: Species) -> dict[str, Species]:
    return {s.name: s for s in species}


_ORANGE = ("orange", "rust", "white")
_BLUE_TANG = ("sky", "blue", "yellow")

SPECIES: dict[str, Species] = _all(
    Species(
        "clownfish", 7.5, 40, (_ORANGE, _ORANGE, _ORANGE, ("red", "crimson", "white"), ("yellow", "gold", "white")), 2
    ),
    Species(
        "tang", 9, 32, (_BLUE_TANG, _BLUE_TANG, ("yellow", "gold", "white"), ("violet", "purple", "yellow")), tail=3
    ),
    Species(
        "angelfish",
        5,
        20,
        (("yellow", "gold", ""), ("silver", "slate", ""), ("sky", "blue", ""), ("pink", "magenta", "")),
        tail=3,
    ),
    Species(
        "butterflyfish",
        7,
        28,
        (("yellow", "gold", "orange"), ("white", "silver", "yellow"), ("cyan", "teal", "yellow")),
        tail=2,
    ),
    Species(
        "puffer",
        4.5,
        36,
        (("sand", "rust", "gold"), ("lime", "forest", "green"), ("sky", "blue", "blue")),
        tail=2,
        margin=(2, 2),
    ),
    Species(
        "seahorse",
        2,
        38,
        (("yellow", "gold", "orange"), ("pink", "magenta", "violet"), ("orange", "rust", "yellow")),
        shadow=False,
    ),
    Species("shark", 8, 18, (("silver", "slate", ""), ("sky", "blue", "")), tail=4, big=True),
    Species(
        "betta",
        4.5,
        26,
        (
            ("red", "crimson", "crimson"),
            ("blue", "navy", "violet"),
            ("cyan", "teal", "magenta"),
            ("white", "silver", "red"),
        ),
        tail=3,
    ),
    Species(
        "ray",
        6,
        44,
        (("silver", "slate", "white"), ("violet", "purple", "white"), ("gold", "rust", "yellow")),
        big=True,
        languid=True,
        margin=(0, 2),
    ),
    Species("turtle", 3.5, 24, (("green", "forest", "lime"), ("gold", "rust", "green")), big=True, languid=True),
    Species(
        "jellyfish",
        2,
        22,
        (("pink", "magenta", "white"), ("violet", "purple", "white"), ("cyan", "teal", "white")),
        languid=True,
        shadow=False,
        size=(9, 11),
    ),
    Species(
        "octopus",
        3,
        44,
        (("red", "crimson", ""), ("violet", "purple", ""), ("orange", "rust", "")),
        big=True,
        languid=True,
        shadow=False,
        size=(15, 13),
        margin=(2, 0),
    ),
    Species("anglerfish", 3.5, 46, (("violet", "purple", "silver"),), tail=2),
    Species("dolphin", 13, 32, (("silver", "slate", ""),), tail=3, big=True),
    Species("hatchet", 5, 30, (("silver", "slate", "slate"), ("cyan", "blue", "teal")), tail=2),
    Species("viper", 8, 40, (("blue", "navy", "violet"), ("teal", "forest", "blue")), tail=2),
    Species(
        "lionfish",
        3.4,
        36,
        (("orange", "rust", "crimson"), ("pink", "magenta", "purple")),
        tail=3,
        big=True,
        languid=True,
    ),
    Species(
        "axolotl", 3.2, 44, (("white", "pink", "magenta"), ("pink", "magenta", "red")), tail=4, big=True, languid=True
    ),
    Species(
        "whale-shark", 5.5, 31, (("slate", "navy", "silver"), ("blue", "navy", "cyan")), tail=5, big=True, languid=True
    ),
    Species(
        "koi",
        5,
        36,
        (("white", "", "orange"), ("white", "", "red"), ("yellow", "", "white"), ("orange", "", "white")),
        tail=2,
    ),
    Species(
        "goldfish", 5, 34, (("orange", "rust", "red"), ("yellow", "gold", "orange"), ("white", "silver", "red")), tail=3
    ),
    Species("piranha", 9, 34, (("slate", "navy", "red"), ("silver", "slate", "orange")), tail=2),
    Species("trout", 8, 34, (("sand", "rust", "pink"), ("silver", "slate", "pink")), tail=3),
    Species("catfish", 4, 50, (("slate", "purple", "silver"), ("sand", "rust", "gold")), tail=3),
    Species("discus", 4, 28, (("orange", "", "cyan"), ("red", "", "white"), ("sky", "", "blue"))),
    Species("penguin", 13, 28, (("black", "", "orange"),)),
    Species("narwhal", 6, 36, (("silver", "slate", ""),), tail=3, big=True),
    Species("manatee", 3, 34, (("silver", "slate", ""),), big=True, languid=True),
    Species("swordfish", 13, 24, (("blue", "navy", ""), ("violet", "purple", "")), tail=3, big=True),
    Species("sunfish", 3, 28, (("silver", "slate", "slate"), ("sand", "gold", "gold")), tail=1, big=True),
    Species("tuna", 12, 30, (("blue", "", ""), ("silver", "", "")), tail=3),
    Species("nautilus", 2.5, 34, (("white", "", "rust"), ("sand", "", "crimson"))),
    Species("squid", 7, 26, (("pink", "", "magenta"), ("orange", "", "rust")), tail=4),
    Species("parrotfish", 6, 34, (("teal", "blue", "pink"), ("lime", "forest", "orange")), tail=2),
    Species("grouper", 4, 42, (("orange", "rust", "crimson"), ("sand", "rust", "gold")), tail=2, big=True),
    Species("seal", 9, 30, (("slate", "", ""), ("silver", "", "")), tail=3, big=True),
    Species("moray", 4, 48, (("lime", "forest", ""), ("yellow", "gold", "")), big=True),
)


def _school(name: str, *colours: tuple[str, str]) -> Species:
    return Species(name, 13, 14, tuple((body, "", fin) for body, fin in colours), tail=1, schools=True, shadow=False)


SPECIES |= _all(
    _school("tetra", ("cyan", "red"), ("lime", "blue"), ("yellow", "magenta")),
    _school("minnow", ("silver", "slate"), ("gold", "rust")),
    _school("lantern", ("blue", "violet"), ("teal", "blue")),
    _school("chromis", ("lime", "yellow"), ("orange", "pink"), ("violet", "yellow")),
    _school("sardine", ("silver", ""), ("sky", "")),
    _school("cardinal", ("cyan", "red"), ("lime", "orange")),
)
