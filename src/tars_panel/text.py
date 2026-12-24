"""A few words, big enough to read across a room: pixel fonts (data/fonts.json, built by tools/build_fonts.py) in colour
on black. The words are wrapped, the font's biggest size that fits is taken, and the block is centred; each line takes
the next colour."""

import json
from collections.abc import Sequence
from functools import cache
from importlib.resources import files
from typing import Any

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont

from .errors import TextError
from .tank.palette import RGB, Frame, N

MARGIN = 1  # pixels kept clear round the edge
DEFAULT_FONT = "Ark Pixel"
DEFAULT_COLOURS = ("#ffb84d",)
_LETTERS = "".join(map(chr, range(32, 127))) + "‘’“”–—…°"
_STAND_IN = {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "…": "...", "°": "o"}
# Colours people name that CSS doesn't.
_MORE_COLOURS = {
    "amber": "#ffbf00",
    "apricot": "#ffb07c",
    "cream": "#fff1c9",
    "lilac": "#c8a2ff",
    "mint": "#98ffc8",
    "peach": "#ffb48a",
    "rose": "#ff6f91",
    "warm white": "#ffd9a8",
}

Variant = dict[str, Any]  # one size of a font: its scale, height, and glyphs


@cache
def _families() -> dict[str, Any]:
    return json.loads((files("tars_panel") / "data" / "fonts.json").read_text(encoding="utf-8"))["families"]


def fonts() -> dict[str, str]:
    """Every font, and what its letters look like."""
    return {name: family["what"] for name, family in _families().items()}


def font_named(name: str) -> str:
    """The font a name means: "jersey 10" is Jersey, "pressstart2p" is Press Start 2P. Raises TextError for none."""

    def plain(text: str) -> str:
        return "".join(c for c in text.lower() if c.isalnum())

    said, known = plain(name), {plain(font): font for font in _families()}
    if said in known:
        return known[said]
    close = [k for k in known if len(said) > 3 and (k.startswith(said) or said.startswith(k))]
    if not close:
        raise TextError(f"no font called {name!r}; the fonts are: {', '.join(_families())}")
    # "Galmuri 9" is Galmuri; "retro pixel thick bold", Retro Pixel Thick, not its shorter relatives.
    return known[max(close, key=lambda k: (said.startswith(k), len(k) if said.startswith(k) else -len(k)))]


@cache
def _variants(font: str) -> list[Variant]:
    """A font's sizes, smallest first."""
    family = _families()[font]
    if "variants" in family:
        return family["variants"]
    with (files("tars_panel") / "data" / family["file"]).open("rb") as f:
        made = glyphs(ImageFont.truetype(f, family["size"]))
    return [{"scale": scale, **made} for scale in family["scales"]]


def glyphs(font: "ImageFont.FreeTypeFont | ImageFont.ImageFont") -> dict[str, Any]:
    """A pixel font's letters as bitmaps, all on one baseline: each [advance, x of its first column, width, rows as
    bit-ints]."""
    pad = 40
    inked = {}
    for ch in _LETTERS:
        image = Image.new("1", (pad * 3, pad * 3))
        draw = ImageDraw.Draw(image)
        draw.fontmode = "1"
        try:
            draw.text((pad, pad), ch, font=font, fill=1)
        except UnicodeEncodeError:  # a bitmap font is Latin-1 only
            continue
        inked[ch] = (np.asarray(image), round(font.getlength(ch)))
    rows = [np.nonzero(a.any(1))[0] for a, _ in inked.values() if a.any()]
    top, bottom = min(r[0] for r in rows), max(r[-1] for r in rows)
    out = {}
    for ch, (a, advance) in inked.items():
        if ch != " " and not a.any():
            continue  # not in this font
        cols = np.nonzero(a.any(0))[0]
        x0, x1 = (int(cols[0]) - pad, int(cols[-1]) - pad + 1) if len(cols) else (0, 0)
        cell = a[top : bottom + 1, pad + x0 : pad + x1]
        bits = [int("".join("1" if v else "0" for v in row) or "0", 2) for row in cell]
        out[ch] = [advance, x0, max(0, x1 - x0), bits]
    return {"height": int(bottom - top + 1), "baseline": int(pad - top), "glyphs": out}


def _spell(variant: Variant, text: str) -> str:
    """The text in letters this font has: curly quotes and dashes made plain, and "?" for what it can't write."""
    glyphs = variant["glyphs"]
    out = []
    for ch in text:
        plain = ch if ch in glyphs or ch == "\n" else _STAND_IN.get(ch, "?")
        out += [c if c in glyphs or c == "\n" else "?" for c in plain]
    return "".join(out)


def _width(variant: Variant, text: str) -> int:
    """Pixels from the first column to the last lit one."""
    x = right = 0
    for ch in text:
        advance, x0, w, _ = variant["glyphs"][ch]
        if w:
            right = max(right, x + x0 + w)
        x += advance
    return right * variant["scale"]


def _wrap(variant: Variant, text: str, width: int) -> list[str] | None:
    """Word by word within `width`, line breaks kept; None when a word alone is too wide."""
    lines: list[str] = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split():
            if _width(variant, word) > width:
                return None
            longer = f"{line} {word}" if line else word
            if line and _width(variant, longer) > width:
                lines.append(line)
                line = word
            else:
                line = longer
        lines.append(line)
    return lines


def _colour(name: str) -> RGB:
    """A colour by name or #rrggbb, or the one a loose name ends in: "warm amber" is amber."""
    words = name.lower().split()
    for first in range(len(words)):
        rest = words[first:]
        for known in (_MORE_COLOURS.get(" ".join(rest)), "".join(rest)):
            if not known:
                continue
            try:
                r, g, b = ImageColor.getrgb(known)[:3]
            except ValueError:
                continue
            return r, g, b
    raise TextError(f"{name.strip()!r} isn't a colour: a name or #rrggbb")


def fits(text: str, font: str) -> bool:
    """Whether the words fit in that font at all."""
    try:
        _layout(text, font)
    except TextError:
        return False
    return True


def _layout(text: str, font: str) -> tuple[Variant, list[str]]:
    """The font's biggest size the text fits in, and its lines."""
    inner = N - 2 * MARGIN
    font = font_named(font)
    for variant in reversed(_variants(font)):
        lines = _wrap(variant, _spell(variant, text), inner)
        if lines is None:
            continue
        scale = variant["scale"]
        if len(lines) * variant["height"] * scale + (len(lines) - 1) * scale <= inner:
            return variant, lines
    raise TextError(f"too much to fit in {font}: fewer words, or a smaller font (Micro 5, Tiny5, Ark Pixel)")


def words(text: str, font: str = DEFAULT_FONT, colours: Sequence[str] = DEFAULT_COLOURS) -> Frame:
    """The words as a 64x64 RGB frame. Raises TextError, saying why, when they can't be."""
    text = text.strip()
    if not text:
        raise TextError("nothing to write")
    variant, lines = _layout(text, font)
    rgb = [_colour(c) for c in (colours or DEFAULT_COLOURS)]
    scale, height = variant["scale"], variant["height"]
    canvas = np.zeros((N * 2, N * 2, 3), np.uint8)  # drawn with room to spare, then the lit block is centred
    lit = np.zeros(canvas.shape[:2], bool)
    for i, line in enumerate(lines):
        top = i * (height + 1) * scale
        pen = 0
        left = (N * 2 - _width(variant, line)) // 2
        for ch in line:
            advance, x0, w, rows = variant["glyphs"][ch]
            for r, bits in enumerate(rows):
                for c in range(w):
                    if bits >> (w - 1 - c) & 1:
                        x, y = left + (pen + x0 + c) * scale, top + r * scale
                        canvas[y : y + scale, x : x + scale] = rgb[i % len(rgb)]
                        lit[y : y + scale, x : x + scale] = True
            pen += advance
    if not lit.any():
        raise TextError("nothing to write")
    ys, xs = np.nonzero(lit.any(1))[0], np.nonzero(lit.any(0))[0]
    block = canvas[ys[0] : ys[-1] + 1, xs[0] : xs[-1] + 1]
    frame = np.zeros((N, N, 3), np.uint8)
    top, left = (N - block.shape[0]) // 2, (N - block.shape[1]) // 2
    frame[top : top + block.shape[0], left : left + block.shape[1]] = block
    return frame
