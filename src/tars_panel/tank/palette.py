"""The canvas, the colours, and the few ways of putting pixels down that everything in the tank shares."""

import random
from collections.abc import Mapping, Sequence

import numpy as np
import numpy.typing as npt

N = 64  # pixels a side
FLOOR = 56  # where the bottom starts, unless a place says otherwise

Frame = npt.NDArray[np.uint8]
Mask = npt.NDArray[np.bool_]
RGB = tuple[int, int, int]
Colours = Mapping[str, RGB]

Y, X = np.mgrid[:N, :N]
COLUMNS = np.arange(N)
# Ordered dithering: a gradient on LEDs shows its steps, and this breaks them up.
_BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16.0
DITHER = _BAYER[Y % 4, X % 4]

COLOURS: dict[str, RGB] = {
    "red": (255, 40, 40),
    "crimson": (180, 10, 30),
    "orange": (255, 110, 0),
    "rust": (190, 60, 0),
    "yellow": (255, 215, 0),
    "gold": (215, 140, 0),
    "lime": (170, 255, 40),
    "green": (50, 215, 70),
    "forest": (0, 120, 50),
    "teal": (0, 200, 180),
    "cyan": (0, 240, 255),
    "sky": (110, 190, 255),
    "blue": (40, 90, 255),
    "navy": (20, 20, 130),
    "violet": (150, 90, 255),
    "purple": (120, 30, 190),
    "pink": (255, 100, 190),
    "magenta": (200, 30, 150),
    "white": (255, 255, 255),
    "silver": (180, 195, 215),
    "slate": (100, 120, 155),
    "sand": (235, 190, 110),
    "black": (0, 0, 0),
}

# What props are made of.
WOOD: Colours = {
    "A": (150, 90, 45),
    "a": (95, 55, 30),
    "T": (120, 75, 40),
    "K": (15, 10, 15),
    "Y": (255, 205, 40),
    "W": (255, 255, 230),
}
STONE: Colours = {"A": (150, 155, 175), "a": (90, 95, 120), "K": (15, 15, 25), "Y": (255, 205, 70)}
MARBLE: Colours = {"A": (205, 215, 215), "a": (125, 145, 160)}
BONE: Colours = {"A": (225, 220, 195), "a": (160, 150, 130), "K": (10, 20, 35)}
WHALE_BONE: Colours = {
    "H": (235, 230, 199),
    "A": (200, 196, 173),
    "a": (135, 137, 137),
    "s": (77, 85, 107),
    "K": (7, 15, 33),
}


def rgb(code: str) -> RGB:
    """An "rrggbb" as numbers."""
    r, g, b = bytes.fromhex(code)
    return r, g, b


def tint(body: str, shade: str | None = None) -> Colours:
    """A prop in one of the named colours."""
    return {"A": COLOURS[body], "a": COLOURS[shade or body], "K": (10, 10, 20)}


def put(a: Frame, x: float, y: float, colour: Sequence[int]) -> None:
    """One pixel, if it's on the canvas."""
    px, py = round(x), round(y)
    if 0 <= px < N and 0 <= py < N:
        a[py, px] = colour


def stamp(a: Frame, art: Sequence[str], x: int, y: int, colours: Colours) -> None:
    """A drawing (a letter a pixel) with its top left at x, y."""
    for row, line in enumerate(art):
        for col, key in enumerate(line):
            if key != ".":
                put(a, x + col, y + row, colours[key])


def gradient(stops: Sequence[Sequence[int]], top: int = 0, bottom: int = FLOOR) -> Frame:
    """From one colour to the next, down the canvas, dithered between a few steps of each."""
    w = np.array(stops, float)
    level = np.clip((Y - top) / (bottom - top), 0, 1) * (len(w) - 1)
    low = level.astype(int)
    mix = np.floor((level - low) * 4 + DITHER) / 4
    return (w[low] + (w[np.minimum(low + 1, len(w) - 1)] - w[low]) * mix[..., None]).astype(np.uint8)


def smooth(stops: str, top: int = 0, bottom: int = 58) -> npt.NDArray[np.float64]:
    """The same from "rrggbb rrggbb ...", smooth and in fractions: a column, to spread across the canvas."""
    colours = np.array([rgb(c) for c in stops.split()])
    levels = np.linspace(top, bottom, len(colours))
    y = np.arange(N)
    return np.stack([np.interp(y, levels, c) for c in colours.T], axis=-1)[:, None, :]


def seeded(name: str) -> random.Random:
    """Chance that falls the same way every time, for what shouldn't change between visits."""
    return random.Random(name)
