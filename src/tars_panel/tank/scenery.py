"""What each place looks like: its still scenery, painted once, and what moves in it, painted every frame.

A place is painted in this order, back to front: its water, what stands in it, its light (light.py), the sky if it has
one, then the foreground. Everything's placed by hand: at 64x64, a pixel matters."""

import math
import random
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, NamedTuple

import numpy as np
from PIL import Image, ImageDraw

from .habitats import DUSK, Habitat
from .palette import (
    COLOURS,
    DITHER,
    FLOOR,
    MARBLE,
    RGB,
    WHALE_BONE,
    WOOD,
    Colours,
    Frame,
    Mask,
    N,
    X,
    Y,
    gradient,
    put,
    rgb,
    seeded,
    smooth,
    stamp,
    tint,
)
from .sprites import BRANCHES, CORALS, CRAB, PROPS

if TYPE_CHECKING:
    from .tank import Tank

_WAVE = (225, 255, 255)
_CRAB: Colours = {"R": (255, 30, 40), "W": (255, 255, 255)}
_REEF_BEHIND = (0, 48, 105)
_LAVA = (255, 120, 20)


# The still part


class Still(NamedTuple):
    back: Frame  # the place's water and what stands in it
    open_water: Mask  # where water shows
    anemone: int = 0  # where the reef's is


def still(habitat: Habitat, rng: random.Random, sunset: bool) -> Still:
    painter = {"tank": _home, "deep": _deep, "lagoon": _lagoon}.get(habitat.name)
    if habitat.name == "reef":
        return _reef(habitat, rng)
    if painter is None:
        return _built(habitat)
    a = painter(habitat, sunset)
    if habitat.name == "deep":
        return Still(a, a[..., 0] == 0)
    open_water = (a[..., 2] > a[..., 0]) & (habitat.surface < Y)
    if habitat.name == "tank":
        open_water &= a[..., 0] == 0
        a[open_water] = gradient(habitat.water)[open_water]
        open_water[0] = True
    return Still(a, open_water)


def finish(a: Frame, habitat: Habitat, sunset: bool) -> Mask:
    """Over the lit water: the sky, a darker bottom, the foreground. Returns where the setting sun is."""
    sun = np.zeros((N, N), bool)
    if not habitat.ramp:  # a cave: dark all round
        return sun
    if habitat.surface:
        sun = _sky(a, habitat, sunset)
    if habitat.settled:
        low = Y >= 56
        shade = np.clip(1 - (Y - 56) * 0.052, 0.5, 1)
        a[low] = (a[low] * shade[low, None] + (6, 0, 12)).clip(0, 255)
    _foreground(a, habitat, sunset)
    return sun


def _sand(a: Frame, dunes: int, light: RGB, mid: RGB, dark: RGB, start: int) -> None:
    """A bottom of grains from row `start`, its top edge rolling; `dunes`, any number, is where it rolls."""
    rng = random.Random(dunes)
    for x in range(N):
        top = start + round(1.2 * math.sin(x / 9 + dunes) + 0.6 * math.sin(x / 4))
        for y in range(top, N):
            a[y, x] = light if y == top else rng.choice([mid] * 6 + [dark, light])


def _home(habitat: Habitat, sunset: bool) -> Frame:
    a = gradient(habitat.water)
    a[..., 0] = 0
    rng = random.Random(4)
    light, mid, dark = (235, 180, 90), (200, 140, 60), (160, 100, 40)
    for x in range(N):
        top = FLOOR + round(1.2 * math.sin(x / 9) + 0.6 * math.sin(x / 4))
        for y in range(top, N):
            a[y, x] = light if y == top else rng.choice([mid] * 5 + [dark, light])
    for cx, cy, radius in ((44, 57, 9), (34, 58, 5)):  # rocks, lit from above
        lit = (cy - Y) / radius + (cx - X) / radius * 0.4 + DITHER * 0.5
        inside = (((X - cx) / radius) ** 2 + ((Y - cy) / radius) ** 2 < 1) & (cy + 2 > Y)
        a[inside] = (70, 58, 90)
        a[inside & (lit > 0.5)] = (110, 95, 125)
        a[inside & (lit > 0.95)] = (165, 150, 170)
    for y in range(52, 59):  # a dark cave in the big one
        half = 3 if y > 53 else 2 if y == 53 else 1
        a[y, 44 - half : 44 + half + 1] = 0
    for x, y in BRANCHES:
        a[y, x] = (255, 30, 40) if y > 52 else (255, 120, 80)
    return a


def _reef(habitat: Habitat, rng: random.Random) -> Still:
    a = gradient(habitat.water)
    far = 43 + 4 * np.sin(X / 7.0 + 1) + 2 * np.sin(X / 3.1)  # the reef going on behind
    a[(far < Y) & (Y < 58)] = _REEF_BEHIND
    _sand(a, 3, (250, 220, 160), (215, 170, 105), (180, 130, 80), 58)
    before = a.copy()
    tints = [("pink", "magenta"), ("orange", "rust"), ("yellow", "gold"), ("violet", "purple")]
    tints += [("red", "crimson"), ("lime", "forest")]
    rng.shuffle(tints)
    kinds = ["brain", "tubes", "fan", "table", "stag"]
    rng.shuffle(kinds)
    # Either way leaves a gap for the anemone.
    corals, anemone = ((0, 13, 38, 51), 32) if rng.random() < 0.5 else ((-2, 12, 27, 51), 45)
    for x, kind, (body, shade) in zip(corals, kinds, tints, strict=False):
        # A touch dimmer than the fish, who come first.
        r, g, b = COLOURS[body]
        dark_r, dark_g, dark_b = COLOURS[shade]
        colours: Colours = {
            "A": (int(r * 0.85), int(g * 0.85), int(b * 0.85)),
            "a": (int(dark_r * 0.75), int(dark_g * 0.75), int(dark_b * 0.75)),
            "K": (20, 10, 20),
        }
        stamp(a, CORALS[kind], x, 60 - len(CORALS[kind]) + rng.randint(-1, 1), colours)
    solid = (a != before).any(-1)
    open_water = (a[..., 2] > a[..., 0]) & (Y > 0) & ~solid & ~(a == _REEF_BEHIND).all(-1)
    return Still(a, open_water, anemone)


def _lagoon(habitat: Habitat, sunset: bool) -> Frame:
    a = np.full((N, N, 3), (0, 150, 176), np.uint8)
    if sunset:
        a[habitat.surface] = (239, 122, 116)
    _sand(a, 5, (255, 235, 185), (235, 200, 140), (205, 165, 110), 56)
    stamp(a, ("..A..", "AAAAA", ".AAA.", ".A.A."), 14, 59, {"A": (255, 90, 60)})
    stamp(a, (".AA.", "AaAa", "AAAA"), 47, 60, {"A": (255, 190, 210), "a": (220, 120, 160)})
    return a


def _deep(habitat: Habitat, sunset: bool) -> Frame:
    a = gradient(habitat.water)
    rng = random.Random(2)
    for x in range(N):
        top = 58 + round(1.5 * math.sin(x / 8) + math.sin(x / 3))
        for y in range(top, N):
            a[y, x] = (60, 55, 85) if y == top else rng.choice([(38, 34, 60)] * 4 + [(50, 45, 75)])
    for x, h in enumerate((2, 4, 7, 9, 12, 13, 13, 11, 8, 6, 4, 2, 1), start=8):  # the vent
        a[60 - h : 61, x] = (55, 45, 65) if x % 3 else (80, 65, 85)
    a[47:49, 12:15] = _LAVA
    a[49:54, 13] = (200, 50, 10)
    return a


def _built(habitat: Habitat) -> Still:
    """A place made of its water, whatever's above it, its floor and its props."""
    a = gradient(habitat.water, habitat.surface, 60)
    sea = a.copy()
    rng = random.Random(7)
    above = {"moonlight": _night, "arctic": _ice, "blue cave": _cave, "mangrove": _roots, "harbour": _pier}
    if habitat.name == "sunlit well":
        sea = _shaft(a)
    elif habitat.name in above:
        above[habitat.name](a, habitat, rng)
    ground = N
    if habitat.floor:
        f = habitat.floor
        _sand(a, len(habitat.name), f.light, f.mid, f.dark, f.start)
        ground = f.start + 1
    elif habitat.name == "goldfish bowl":
        ground = 57
        for y in range(ground, N):
            for x in range(N):
                a[y, x] = (150, 110, 220) if rng.random() < 0.8 else (225, 130, 200)
    if habitat.name == "whale bones":
        _whale_spine(a)
    if habitat.name == "lava":
        _vents(a)
    if habitat.name == "sunken temple":
        for x in (4, 51):
            a[30:33, x - 2 : x + 11] = MARBLE["a"]
            a[30, x - 2 : x + 11] = MARBLE["A"]
            for j in range(4):
                a[31 : 33 + j * 2, x + j * 2] = (39, 116, 89)
    if habitat.name in _REEDS:
        colour, shortest, longest = _REEDS[habitat.name]
        for x in range(0, N, 3):
            for k in range(rng.randrange(shortest, longest)):
                a[56 - k, round(x + math.sin(k / 5 + x) * k / 15) % N] = colour
    for name, x, colours in habitat.props:
        stamp(a, PROPS[name], x, ground + 1 - len(PROPS[name]), colours)
    return Still(a, (a == sea).all(-1))


# Reeds going on behind: their colour, and how short and tall.
_REEDS = {
    "kelp forest": ((10, 69, 64), 15, 51),
    "seagrass": ((10, 69, 64), 4, 16),
    "jungle river": ((14, 54, 35), 4, 16),
    "autumn lake": ((50, 51, 36), 4, 16),
}


def _night(a: Frame, habitat: Habitat, rng: random.Random) -> None:
    a[: habitat.surface] = 0  # painted by _sky


def _ice(a: Frame, habitat: Habitat, rng: random.Random) -> None:
    edge = 6 + np.round(2.5 * np.sin(X / 5.0) + 1.8 * np.sin(X / 2.3 + 1))
    a[edge > Y] = (215, 240, 255)
    a[(edge > Y) & (edge - 3 < Y)] = (140, 200, 235)


def _cave(a: Frame, habitat: Habitat, rng: random.Random) -> None:
    rim = ((X - 32) / 27.0) ** 2 + ((Y - 28) / 22.0) ** 2 + 0.10 * np.sin(X / 2.7) + 0.09 * np.sin(Y / 2.1 + X / 6.0)
    for edge, colour in ((0.96, (23, 89, 143)), (1.05, (30, 45, 80)), (1.2, (18, 24, 48)), (1.5, (10, 13, 28))):
        a[rim > edge] = colour


def _shaft(a: Frame) -> Frame:
    """Light falling through a well's opening, and stalactites round it. Returns the lit water alone."""
    d = np.abs(X - 30 - Y * 0.12) / (6 + Y * 0.16)
    light = np.floor(6 * np.clip(1.25 - d, 0, 1) * (1 - Y / 90))
    a += (light[..., None] * (9, 13, 12)).astype(np.uint8)
    sea = a.copy()
    for x, long in ((3, 14), (9, 8), (15, 11), (48, 9), (54, 15), (60, 10)):
        for k in range(long):
            half = (long - k) // 4
            a[k, max(0, x - half) : x + half + 1] = (66, 62, 82) if k % 4 else (84, 80, 102)
    return sea


def _roots(a: Frame, habitat: Habitat, rng: random.Random) -> None:
    a[0:3] = (70, 48, 30)
    trunks = ((4, 0.18, 52), (11, -0.12, 56), (17, 0.10, 34), (44, -0.16, 40), (51, 0.08, 56), (59, -0.10, 54))
    for x, lean, long in trunks:
        for k in range(long):
            px = round(x + lean * k + 1.2 * math.sin(k / 6 + x))
            put(a, px, k + 2, (82, 55, 34))
            put(a, px + 1, k + 2, (120, 82, 48))
            if k in (8, 19, 30):
                for j in range(11):
                    a[k + j + 2, px + (1 if x < 32 else -1) * round(5 * math.sin(j / 7))] = (89, 65, 35)
    for x in (1, 8, 15, 19, 38, 45, 51, 58):
        stamp(a, (".AAAAA", "AAaaAA", ".aa.a."), x, rng.randint(1, 3), tint("forest", "green"))


def _pier(a: Frame, habitat: Habitat, rng: random.Random) -> None:
    a[0:3] = WOOD["A"]
    a[3] = WOOD["a"]
    a[0:3, ::8] = WOOD["a"]
    for x in (6, 54):
        for y in range(4, 60):
            a[y, x : x + 4] = WOOD["a"]
            a[y, x + 1 : x + 3] = WOOD["A"] if y % 7 else WOOD["a"]


def _vents(a: Frame) -> None:
    for x in range(N):
        h = 53 + round(2 * math.sin(x / 4) + 1.4 * math.cos(x / 2))
        a[h:60, x] = (101, 32, 40)
        a[h + 1 : 60, x] = (55, 25, 42)
        a[h + 3 : h + 5, x] = (198, 46, 12)
        if x % 9 > 1:
            a[h + 3, x] = _LAVA
    for cx, tall in ((6, 14), (14, 8), (55, 11), (60, 18)):
        for k in range(tall):
            w = 2 + (tall - k) // 4
            a[56 - k, max(0, cx - w) : cx + w] = (35, 20, 40)
            a[56 - k, cx - w] = (119, 39, 38)
        a[57 - tall, cx - 2 : cx + 2] = _LAVA


_RIBS = {  # where each rib hangs from the spine, and how far back each of its pixels is
    15: (0, -1, -1, -1, 0),
    19: (0, -1, -2, -2, -2, -2, -1),
    23: (0, -1, -2, -3, -3, -3, -3, -2, -1, 0),
    28: (0, -1, -2, -3, -4, -4, -4, -4, -3, -3, -2, -1, 0),
    34: (0, -1, -2, -3, -4, -4, -4, -4, -4, -3, -3, -2, -1),
    39: (0, -1, -2, -2, -3, -3, -3, -2, -2, -1),
}


def _whale_spine(a: Frame) -> None:
    xs, ys = zip((3, 58), (9, 56), (17, 50), (23, 46), (29, 44), (35, 45), (43, 50), strict=True)
    spine = np.rint(np.interp(np.arange(44), xs, ys)).astype(int)
    for x in range(3, 44):
        y = spine[x]
        a[y, x] = WHALE_BONE["A" if x % 3 else "a"]
        if x >= 11:
            a[y + 1, x] = WHALE_BONE["a" if x % 3 else "s"]
        if x % 3 == 1:
            tall = 2 if 19 <= x <= 34 else 1
            a[y - tall : y, x] = WHALE_BONE["a"]
            a[y - tall, x] = WHALE_BONE["H"]
    for x, offsets in _RIBS.items():
        for k, offset in enumerate(offsets):
            y, px = spine[x] + 1 + k, x + offset
            a[y, px] = WHALE_BONE["A" if k < len(offsets) - 2 else "a"]
            if len(offsets) > 6 and k < len(offsets) - 2:
                a[y, px + 1] = WHALE_BONE["a"]
            if k in (1, 2, 3):
                a[y, px] = WHALE_BONE["H"]


def _sprite(d: ImageDraw.ImageDraw, *, x: int, y: int, rows: Sequence[str], colors: Mapping[str, str]) -> None:
    palette = {k: rgb(v) for k, v in colors.items()}
    for dy, row in enumerate(rows):
        for dx, key in enumerate(row):
            if key != ".":
                d.point((x + dx, y + dy), palette[key])


def _sky(a: Frame, habitat: Habitat, sunset: bool) -> Mask:
    """Above the water: the sky, what's in it, and the island. Returns where the setting sun is."""
    sun = np.zeros((N, N), bool)
    night = habitat.name == "moonlight"
    dusk = sunset and not night
    horizon = habitat.surface
    stops = "080929 211b57 754587" if night else "542678 c84279 fd7753 ffc366" if dusk else "1978cf 55ccfa c5f6f0"
    a[:horizon] = smooth(stops, bottom=horizon)[:horizon]
    cx, cy = (46, 6) if night else (46, 10) if dusk else (52, 6)
    dist = np.hypot(X - cx, Y - cy)
    area = horizon > Y
    light = (41, 42, 85) if night else (85, 59, 16) if dusk else (85, 66, 7)
    bloom = np.exp(-((dist / 9) ** 2))
    a[area] = np.minimum(255, a[area] + bloom[area, None] * light)
    mask = area & (dist <= (4.5 if night or dusk else 3.6))
    if night:
        mask &= np.hypot(X - cx - 2, Y - cy + 1) > 3.4
    if dusk:
        sun = mask
    a[mask] = (218, 255, 255) if night else (255, 235, 137)
    im = Image.fromarray(a)
    d = ImageDraw.Draw(im)
    if night:
        for x, y in ((4, 4), (11, 7), (17, 2), (32, 4), (38, 8), (54, 11), (60, 3), (24, 8), (28, 1)):
            d.point((x, y), rgb("bbdcfc"))
    else:
        for x, y, w in ((0, 7, 9), (18, 7, 10), (29, 9, 5), (36, 3, 8), (54, 9, 12)):
            d.line((x, y, x + w, y), rgb("fc9676" if dusk else "e7fcfa"))
            d.line((x + 3, y - 1, x + w - 1, y - 1), rgb("d65a79" if dusk else "c4f2ff"))
    for x0, x1, peaks in ((0, 35, [(0, 7), (6, 4), (15, 6), (21, 2), (26, 3)]), (50, 64, [(56, 3), (58, 2), (63, 6)])):
        points = [(x0, horizon)] + [(x, horizon - h) for x, h in peaks] + [(x1, horizon)]
        d.polygon(points, rgb("322450" if night else "93416e" if dusk else "358db0"))
    if night:
        d.polygon([(0, 7), (6, 10), (10, 9), (17, 13), (29, 14), (0, 14)], rgb("100e34"))
        for x, h in ((1, 6), (4, 9), (8, 5), (10, 6), (14, 3), (60, 5), (62, 8)):
            d.polygon([(x - 2, 13), (x, horizon - h), (x + 2, 13)], rgb("0a0b28"))
        for x in (17, 19, 23):
            d.point((x, 12), rgb("ffbd84"))
    else:
        d.polygon([(0, 12), (4, 11), (13, 12), (20, 14), (25, 16), (0, 16)], rgb("412251" if dusk else "ca8b54"))
        d.line([(0, 12), (5, 11), (14, 12), (20, 14)], rgb("793057" if dusk else "ffe087"))
        colors = (
            {"A": "251843", "B": "512452", "T": "311638"} if dusk else {"A": "09675b", "B": "3bab61", "T": "794247"}
        )
        _sprite(
            d,
            x=3,
            y=1,
            colors=colors,
            rows=[
                "...BBB.....BB...",
                "..BAAAB..BAAAB..",
                ".AA..BAAAAA..AA.",
                ".....AAAAA....A.",
                "..BAAAATAAAB....",
                ".AAA...T..AAA...",
                "AA....TT....AA..",
                "A.....TT.....A..",
                ".....TT.........",
                "....TT..........",
                "...TT...........",
                "..TT............",
            ],
        )
        d.line([(15, 12), (16, 9), (18, 7)], rgb(colors["T"]))
        _sprite(d, x=14, y=5, colors=colors, rows=["..AA..BB.", "...AAAAA.", ".BAAAA.AA", "AA.A..A.A"])
    a[:horizon] = np.asarray(im)[:horizon]
    return sun


def _rock(d: ImageDraw.ImageDraw, *, x: int, y: int, w: int, h: int, tones: str) -> None:
    cap, mid, shade = map(rgb, tones.split())
    d.polygon(
        [
            (x - w, y),
            (x - w + 1, y - h // 2),
            (x - w // 2, y - h),
            (x + w // 3, y - h),
            (x + w - 1, y - h // 2),
            (x + w, y),
        ],
        shade,
    )
    d.polygon([(x - w + 1, y - 1), (x - w // 2, y - h), (x + w // 3, y - h), (x + w // 2, y - h // 2), (x, y - 1)], mid)
    d.line((x - w // 2, y - h, x + w // 3, y - h), cap)
    d.point((x - w // 2 - 1, y - h + 1), cap)


def _fan(d: ImageDraw.ImageDraw, *, x: int, y: int, height: int, colors: str, rng: random.Random) -> None:
    stem, branch, tip = map(rgb, colors.split())
    d.line((x, y, x, y - height + 2), stem, 2)
    for side in (-1, 1):
        for level in range(3, height - 1, 4):
            w = rng.randint(2, 5)
            px = x + side * w
            py = y - level
            d.line([(x, py + 1), (px, py - 2), (px, py - 5)], branch)
            d.line([(px, py - 2), (px + side * 2, py - 3), (px + side * 2, py - 4)], branch)
            for off in (0, 2):
                d.point((px + side * off, py - 5 + off // 2), tip)
    d.line((x, y - height + 4, x, y - height), branch)
    d.point((x, y - height - 1), tip)


def _foreground(a: Frame, habitat: Habitat, sunset: bool) -> None:
    """What's nearest the glass, down the sides and along the bottom."""
    p = habitat.name
    r = seeded(p)
    im = Image.fromarray(a)
    d = ImageDraw.Draw(im)
    slate = "6997aa 34466c 191e46"
    marine = "4caeac 1f627e 163660"
    moss = "84b55b 27665b 163944"
    night = "504b9d 292666 100f3b"
    if p in (
        "reef",
        "tank",
        "treasure",
        "tide pool",
        "lagoon",
        "sunken temple",
        "shipwreck",
        "moonlight",
        "seagrass",
        "jelly garden",
    ):
        evening = p in ("moonlight", "jelly garden") or p == "lagoon" and sunset
        tones = night if evening else marine
        sides = {
            "reef": (0, 63),
            "tank": (),
            "treasure": (63,),
            "lagoon": (0,),
            "tide pool": (0, 63),
            "moonlight": (63,),
            "shipwreck": (0,),
        }.get(p, (0, 63))
        for side in sides:
            height = 13 if p in ("reef", "jelly garden") else 7
            if p == "reef" and side:
                height = 8
            for offset in (0, 5, 10):
                x = abs(side - offset)
                _rock(d, x=x, y=62, w=r.randrange(5, 9), h=height - offset // 2 + r.randrange(3), tones=tones)
            if p not in ("sunken temple", "seagrass", "tide pool", "shipwreck"):
                colors = "532770 ae4da9 ff92d2" if evening else "943a66 e25561 ffaa6d"
                if side:
                    colors = "24548b 1d9fb3 5de9dc" if evening else "552d83 9b53b4 f49fe2"
                _fan(d, x=abs(side - 3), y=59, height=height + r.randrange(1, 6), colors=colors, rng=r)
    if p in (
        "autumn lake",
        "koi pond",
        "mangrove",
        "jungle river",
        "kelp forest",
        "sunlit well",
        "harbour",
        "whale bones",
        "deep",
        "goldfish bowl",
        "arctic",
    ):
        tones = {
            "arctic": "b2ebfa 558bc2 29568c",
            "autumn lake": "dd8643 754346 3d2a42",
            "goldfish bowl": "c27dea 7259b9 392970",
            "whale bones": night,
            "harbour": slate,
            "deep": night,
        }.get(p, moss)
        for x in (1, 6, 13, 49, 56, 63):
            if (p == "whale bones" and x >= 13) or (p == "goldfish bowl" and x >= 49):
                continue
            _rock(d, x=x, y=60 + r.randrange(4), w=r.randrange(4, 9), h=r.randrange(3, 8), tones=tones)
    if p in ("koi pond", "mangrove", "jungle river", "autumn lake", "goldfish bowl"):
        for side in (1, 63):
            if p == "goldfish bowl" and side == 63:
                continue
            for offset in range(0, 12, 3):
                x = abs(side - offset)
                leaf = (
                    {"A": "a94731", "B": "ffaf3f", "C": "773344"}
                    if p == "autumn lake"
                    else {"A": "198260", "B": "8cda56", "C": "13535a"}
                )
                _sprite(
                    d,
                    x=x - 3,
                    y=r.randint(48, 55),
                    colors=leaf,
                    rows=["...B...", "...A..B", "B..A.BA", "AA.A.A.", ".AA.AA.", "..AAC..", "...AC..", "...C..."],
                )
    if p == "koi pond":
        _sprite(
            d,
            x=47,
            y=43,
            colors={"A": "69819a", "B": "c5c5af", "C": "30384e", "Y": "ffad3d", "W": "fff29b"},
            rows=[
                ".....B.....",
                "....BAC....",
                ".....A.....",
                "....BBB....",
                "...BAAAA...",
                "..BAAACCA..",
                "BAAACCCCCCA",
                "...CYYYC...",
                "...AYWYA...",
                "...AYWYA...",
                "..BAAAAAC..",
                "....ACC....",
                "....ACC....",
                "...BAAAC...",
                "..BAAAACC..",
            ],
        )
    if p == "sunken temple":
        for step in range(3):
            x = 19 - 3 * step
            y = 55 + 2 * step
            d.rectangle((x, y, 63 - x, y + 1), rgb("40637c"))
            d.line((x, y, 63 - x, y), rgb("7aaaa4"))
        for x in (7, 54):
            d.line((x, 33, x, 55), rgb("eff6cd"))
            d.line((x + 3, 33, x + 3, 55), rgb("5b8296"))
            for j in range(6):
                y = 31 + r.randrange(3, 12)
                d.line((x - 3 + j, 32, x - 3 + j, y), rgb("246568"))
                d.point((x - 3 + j, y), rgb("7db859"))
    if p == "shipwreck":
        _sprite(
            d,
            x=40,
            y=46,
            colors={"A": "977e66", "B": "605668", "C": "c4a472"},
            rows=["CCCACAA", "BAAAAA.", "BAAAA..", "BAAAA..", "BA.A.A.", "B..A..."],
        )
        for x in (35, 39, 50):
            d.point((x, 54), rgb("e69950"))
    if p == "harbour":
        for x in (8, 56):
            for y in (9, 11, 39, 41):
                d.line((x - 3, y, x + 2, y + 1), rgb("d7ac70"))
            for _ in range(10):
                d.point((x + r.randint(-2, 1), r.randint(44, 54)), rgb("5ea48e"))
        for x in (15, 48):
            d.line((x, 2, x, 7), rgb("513241"))
            _sprite(
                d,
                x=x - 2,
                y=7,
                colors={"D": "64364c", "Y": "ff952d", "W": "ffea98"},
                rows=["..D..", "DDDDD", ".YWY.", ".YWY.", ".YWY.", "DDDDD"],
            )
    if p == "treasure":
        for _ in range(26):
            x, y = r.randint(27, 53), r.randint(59, 62)
            d.line((x, y, x + 1, y), rgb(r.choice(["ffcb41", "e88934", "fff196"])))
        _sprite(
            d,
            x=17,
            y=56,
            colors={"A": "995aa1", "B": "f9aec5", "C": "654581", "W": "fff2c7"},
            rows=["..A.A..", ".BABAB.", "AAAAAAA", ".C.W.C.", "ABBBBBA", ".CAAAC."],
        )
    if p == "arctic":
        for x in range(-3, 67, 4):
            w, h = r.randint(2, 5), r.randint(5, 14)
            d.polygon([(x - w, 0), (x + w, 0), (x, h)], rgb("71b9e6"))
            d.polygon([(x - w, 0), (x, 0), (x, h)], rgb("bcf1ff"))
        d.line((0, 0, 63, 0), rgb("e9faff"), 3)
    if p == "tide pool":
        for x in (3, 9, 49, 57):
            _sprite(
                d,
                x=x,
                y=r.randint(55, 59),
                rows=["..P..", ".PAP.", "PABAP", ".ABA."],
                colors={"P": "f5ac90", "A": "ffe1a6", "B": "af735f"},
            )
        for x in (0, 59):
            _sprite(
                d,
                x=x,
                y=44,
                rows=[".C..C", "CA.C.", "A.C.A", "AA.AA", ".AAA.", "..A.."],
                colors={"C": "ef6e8c", "A": "a33575"},
            )
    if p == "autumn lake":
        for x in (0, 6, 11, 42, 51, 55, 60):
            for _ in range(4):
                w = r.randrange(2, 6)
                h = r.randrange(1, 6)
                d.line((x - w, h, x + w, h - 1), rgb(r.choice(["b04b30", "873243", "fa972c", "ec5130"])), 2)
    if p in ("mangrove", "jungle river"):
        for x in range(0, 64, 3):
            h = r.randint(3, 8) if x < 18 or x > 46 else r.randint(1, 3)
            d.line((x, 0, x + 2, h), rgb("174239"), 4)
            d.line((x, h - 1, x + 2, h), rgb("438347"), 2)
            if x % 2 == 0:
                d.point((x + 1, h + 1), rgb("a0c551"))
    if p in ("deep", "whale bones", "jelly garden"):
        for x in (1, 4, 8, 41, 44, 51, 57, 62):
            if p == "whale bones" and x >= 41:
                continue
            h = r.randint(4, 12)
            end = x + r.randint(-2, 2)
            d.line([(x, 62), (x - 1, 60 - h // 2), (end, 61 - h)], rgb("51468a"))
            d.line((end, 61 - h, end + 1, 61 - h), rgb("4ac2ca" if x % 2 else "c46ad9"))
    if p == "sunlit well":
        for x in (2, 7, 11, 16, 49, 55, 61):
            for y in range(7 + r.randint(4, 14)):
                d.point((x, y), rgb("298065"))
                if y % 4 == 0:
                    d.line((x, y, x + 1, y - 1), rgb("75a145"))
    a[:] = np.asarray(im)


# What moves


def behind(t: "Tank", a: Frame) -> None:
    """Behind the fish."""
    name = t.habitat.name
    if name == "blue cave":
        return
    if t.habitat.motes == "snow":
        for x, y, v in t.motes:
            put(a, x, y, (150, 185, 215) if v > 2 else (95, 130, 170))
    elif t.habitat.motes == "leaves":
        for x, y, _ in t.motes[:8]:
            colour = ((255, 120, 20), (225, 60, 20), (255, 195, 40))[int(x / 6) % 3]
            put(a, x, y, colour)
            put(a, x + 1, y + (1 if math.sin(t.phase(1) + x / 3) > 0 else 0), colour)
    if name == "tank":
        for i, weed in enumerate(_HOME_WEEDS):
            _home_weed(t, a, i, *weed)
    elif name == "deep":
        _vent(t, a)
    elif name == "lava":
        _embers(t, a)
    elif name == "treasure":
        tick = t.t / 2
        if tick % 1 < 0.24:
            put(a, 39 + int(tick) % 3 * 3, 53, (255, 255, 255))
    _weeds(t, a, front=False)


def front(t: "Tank", a: Frame) -> None:
    """In front of them."""
    name = t.habitat.name
    _weeds(t, a, front=True)
    if name == "whale bones":  # they swim through its ribs, but behind its skull
        art = PROPS["whale-skull"]
        for y, row in enumerate(art, start=59 - len(art)):
            for x, key in enumerate(row, start=41):
                if key != "." and x < N:
                    a[y, x] = t.back[y, x]
    elif name == "koi pond":
        _lilies(t, a)
    elif name == "reef":
        _anemone(t, a)
    elif name == "lagoon":
        for x in range(N):
            s = math.sin(x / 5 + t.phase(1.5)) + 0.6 * math.sin(x / 9 - t.phase(1))
            y = t.habitat.surface + round(s * 0.7)
            a[y, x] = (255, 200, 170) if t.sunset else _WAVE
            if s < 0:
                a[y + 1, x] = (235, 115, 115) if t.sunset else (0, 200, 210)


def crab(t: "Tank", a: Frame) -> None:
    rate = 6 if t.crab.scuttling else 0.7
    stamp(a, CRAB[int(t.phase(math.pi * rate) / math.pi) % 2], round(t.crab.x) - 4, 58, _CRAB)


def crab_face(t: "Tank", a: Frame) -> None:
    """Its eyes and shell, over the plants it's among."""
    x, y = round(t.crab.x), 58
    a[y + 4, max(0, x - 3) : x + 4] = (99, 51, 60)
    for side in (-1, 1):
        a[y + 1, x + side] = (255, 242, 184)
        a[y + 2, x + 2 * side] = (255, 136, 59)
        a[y + 3, x + 2 * side] = (191, 28, 41)


# Where, how tall, and two colours.
_HOME_WEEDS = (
    (5, 24, (60, 220, 60), (0, 120, 50)),
    (9, 16, (0, 120, 50), (60, 220, 60)),
    (13, 20, (60, 220, 60), (0, 120, 50)),
    (55, 17, (170, 40, 140), (255, 90, 190)),
    (59, 26, (255, 90, 190), (170, 40, 140)),
)


def _home_weed(t: "Tank", a: Frame, i: int, x: int, tall: int, main: RGB, other: RGB) -> None:
    for k in range(tall):
        lean = math.sin(t.phase(1.1) + i * 1.7 - k * 0.22) * 2.6 * (k / tall) ** 1.2
        y = FLOOR + 1 - k
        put(a, x + lean, y, main)
        if k % 4 in (1, 2) and k < tall - 2:
            put(a, x + lean + (1 if k % 8 < 4 else -1), y, other)


def _weeds(t: "Tank", a: Frame, front: bool) -> None:
    """Every other weed is in front of the fish."""
    for i, (x, tall, main, other) in enumerate(t.habitat.sway):
        if (i % 2 == 1) != front:
            continue
        if tall > 45:
            _kelp(t, a, i, x, tall)
            continue
        for k in range(tall):
            lean = math.sin(t.phase(0.9) + i * 1.7 - k * 0.16) * min(2.6, tall * 0.12) * (k / tall) ** 1.2
            put(a, x + lean, 59 - k, COLOURS[main])
            if tall > 11 and k % 5 in (1, 2) and k < tall - 2:
                put(a, x + lean + (1 if k % 10 < 5 else -1), 59 - k, COLOURS[other])


def _kelp(t: "Tank", a: Frame, i: int, x: int, tall: int) -> None:
    for k in range(tall):
        px = x + round(math.sin(t.phase(0.85) + i * 1.7 - k * 0.145) * 3 * (k / tall))
        put(a, px, 59 - k, (27, 91, 71))
        if k % 6 == 2:
            side = 1 if k % 12 < 6 else -1
            for j in range(1, 5):
                put(a, px + side * j, 59 - k - j, (121, 186, 72) if j == 4 else (55, 143, 61))
                if j < 4:
                    put(a, px + side * j, 60 - k - j, (26, 108, 63))


def _vent(t: "Tank", a: Frame) -> None:
    """The deep's smoking vent, its tube worms, and what drifts down from above."""
    for k in range(12):
        y = 46 - (t.t * 5 + k * 2.2) % 26
        spread = (46 - y) * 0.13
        x = 13 + math.sin(y / 3 + t.phase(0.8) + k) * (1 + spread)
        put(a, x, y, (70, 70, 100) if k % 2 else (45, 48, 80))
    if math.sin(t.phase(6)) > -0.3:
        put(a, 13, 46, (255, 190, 60))
    for i, (x, tall) in enumerate(((23, 7), (25, 10), (27, 8), (29, 5))):
        for k in range(tall):
            lean = math.sin(t.phase(0.8) + i - k * 0.2) * 0.12 * k
            put(a, x + lean, 58 - k, (150, 145, 165) if k < tall - 2 else (255, 40, 50))
    for x, y, v in t.motes:
        put(a, x, y, (90, 120, 160) if v > 2 else (55, 80, 120))


def _embers(t: "Tank", a: Frame) -> None:
    hot = 0.5 + 0.5 * math.sin(t.phase(1.2))
    a[(a[..., 0] == 255) & (a[..., 1] == 120)] = (255, int(70 + 110 * hot), int(10 + 30 * hot))
    for k in range(6):
        x = (k * 11 + 5 + math.sin(t.phase(1) + k) * 2) % N
        put(a, x, 55 - (t.t * 4 + k * 8) % 48, (255, 130, 40) if k % 2 else (200, 70, 30))


_FLOWER = ("..P..", "PPYPP", ".ppp.")
_FLOWER_COLOURS: Colours = {"P": (255, 173, 208), "p": (240, 93, 155), "Y": (255, 230, 90)}


def _lilies(t: "Tank", a: Frame) -> None:
    for i, (x, w) in enumerate(((3, 11), (22, 8), (45, 13))):
        at = x + math.sin(t.phase(0.4) + i * 2) * 1.2
        for k in range(w):
            put(a, at + k, 3, (90, 215, 80))
            if 0 < k < w - 1:
                put(a, at + k, 4, (35, 130, 50))
        for k in range(4 + i):
            put(a, at + w // 2, 5 + k, (40, 120, 70))
        if i != 1:
            for y, row in enumerate(_FLOWER):
                for j, key in enumerate(row):
                    if key != ".":
                        put(a, at + w // 2 + j - 2, y, _FLOWER_COLOURS[key])


def _anemone(t: "Tank", a: Frame) -> None:
    for i in range(9):
        tall = 8 - abs(i - 4) // 2
        for k in range(tall):
            x = t.anemone + (i - 4) * (1 + k * 0.05) + math.sin(t.phase(1.2) + i * 0.5 - k * 0.35) * 0.28 * k
            put(a, x, 60 - k, (255, 215, 245) if k >= tall - 2 else (190, 80, 180) if i % 2 else (150, 50, 150))


def plants(t: "Tank", a: Frame) -> None:
    """Fronds at both sides, nearest the glass."""
    name = t.habitat.name
    if name in ("open ocean", "blue cave"):
        return
    theta = t.phase(1.15)
    shade, mid, tip = map(rgb, DUSK.leaf if t.sunset else t.habitat.leaf)
    fronds = ((0, 13, 1), (2, 7, 1), (6, 5, 1), (11, 4, -1), (52, 4, 1), (57, 6, -1), (60, 11, 1), (63, 15, -1))
    for x, tall, side in fronds:
        if (name == "whale bones" and x >= 50) or (name == "goldfish bowl" and x in (52, 57)):
            continue  # the skull's, and the castle's
        if name in ("arctic", "lava"):
            tall //= 2
        for k in range(tall):
            px = x + round((math.sin(theta + x - k * 0.28) * 1.6 + side * 2.5) * (k / tall) ** 1.5)
            put(a, px, 63 - k, tip if k == tall - 1 else mid)
            if k < tall * 0.7:
                put(a, px - side, 63 - k, shade)
            if k % 4 == 1:
                put(a, px + side, 62 - k, mid)
                put(a, px + 2 * side, 61 - k, tip)


def moments(t: "Tank", a: Frame) -> None:
    """The small things that happen: a boat rocking, a shooting star, a chest opening, something glinting."""
    name = t.habitat.name
    theta = t.phase(0.76)
    if t.habitat.surface:
        _reflection(t, a, theta)
    if name == "lagoon":
        _sailboat(a, round(30 + 5 * math.sin(theta)), t.sunset)
    if name == "moonlight":
        progress = (theta / math.tau) % 1
        if 0.1 < progress < 0.235:  # a shooting star
            x, y = round(36 - (progress - 0.1) * 122), round(1 + (progress - 0.1) * 51)
            for k in range(7):
                put(a, x + k, y - k * 0.4, (240 - 27 * k, 249 - 30 * k, 255 - 21 * k))
    if name == "treasure":
        _chest(t, a)
    for i, (x, y) in enumerate(t.habitat.sparkles):
        strength = math.sin(t.phase(1.6) + i * 2.45)
        if strength > 0.77:
            put(a, x, y, (248, 255, 214))
        if strength > 0.96:
            for dx, dy in ((1, 0), (-1, 0), (0, -1), (0, 1)):
                put(a, x + dx, y + dy, (255, 181, 59) if name == "treasure" else (117, 177, 238))
    if name == "open ocean":
        _rays_far_off(t, a, theta)


def _reflection(t: "Tank", a: Frame, theta: float) -> None:
    """The sun or moon, broken up on the water under it."""
    night = t.habitat.name == "moonlight"
    cx = 46 if night or t.sunset else 52
    colour = (103, 137, 188) if night else (180, 104, 52) if t.sunset else (124, 94, 57)
    for k in range(9):
        x = cx + round(math.sin(t.phase(1.55) + k * 2.6) * 2)
        width = round(1 + (8 - k) * 0.47 + math.cos(theta + k))
        row = a[t.habitat.surface + 1 + 2 * k, x - width : x + width + 1]
        row[:] = np.minimum(255, row + np.array(colour) * (0.85 - 0.085 * k))


def _sailboat(a: Frame, x: int, sunset: bool) -> None:
    y = 14
    a[y, x - 3 : x + 4] = (46, 35, 72)
    a[y + 1, x - 2 : x + 3] = (44, 31, 62)
    for i in range(4):
        a[y - 1 - i, x - max(0, 2 - i) : x + 1] = (255, 212, 157) if sunset else (255, 248, 218)
        a[y - 1 - i, x + 1] = (68, 48, 86)


def _chest(t: "Tank", a: Frame) -> None:
    cycle = (t.t / 18) % 1
    lift = round(3 * min(1, max(0, min(cycle - 0.24, 0.76 - cycle) * 15)))
    if not lift:
        return
    a[51 - lift : 54 - lift, 36:49] = t.back[51:54, 36:49]  # the lid
    a[54 - lift : 54, 37:48] = (64, 20, 37)
    a[53, 38:47:2] = (255, 182, 43)
    a[54, 37:48:2] = (255, 237, 117)
    for j in range(7):  # coins, jumping
        age = (cycle - 0.30 - j * 0.018) * 4
        if 0 < age < 1:
            x, y = 42 + (j - 3) * (1 + age * 2), 54 + 6 * age - 11 * math.sin(math.pi * age)
            put(a, x, y, (255, 183, 36))
            if math.cos(10 * age + j) > 0:
                put(a, x + 1, y, (255, 252, 172))


def _rays_far_off(t: "Tank", a: Frame, theta: float) -> None:
    """Two rays' shadows, crossing far below."""

    def shade(px: int, py: int, colour: RGB) -> None:
        if 0 <= px < N and t.light.mask[py, px]:
            a[py, px] = colour

    progress = (theta / math.tau + 0.26) % 1
    for i in range(2):
        x, y = round(104 * progress - 16 - i * 12), round(42 + 4 * math.sin(theta) + i * 6)
        size = 7 - 2 * i
        for j in range(-size, size + 1):
            width = round((1 - abs(j / size)) * (2.7 + 0.85 * math.sin(t.phase(2.3) + i)))
            for k in range(-width, width + 1):
                shade(x + j, y + k, (6, 34, 86))
        for j in range(1, 6):
            shade(x - size - j, y + round(math.sin(theta + j / 2)), (6, 34, 86))
