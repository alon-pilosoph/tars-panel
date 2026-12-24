"""Any image as 64x64 LEDs, and a picture of what the LEDs will look like.

Three ways in: `photo` for a photo (its brightness stretched, its colours lifted), `pixel_art` for art an image model
drew (its own grid found, however it drifts, and read cell by cell), and `picture`, which takes either."""

import io
from pathlib import Path
from typing import Literal, NamedTuple

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from .errors import PictureError
from .tank.palette import Frame, N

DIMMEST = 34  # the dimmest a coloured pixel is shown: below about 8 a panel lights nothing, and its curve eats more
_OFF = 9  # darker than this is an LED that's off
_PHOTO_COLOUR = 1.15  # more turned skin orange on a real panel
_PHOTO_CONTRAST = 1.15
_PHOTO_SHARPEN = 1.6  # after shrinking: eyes and glasses stay lines, not smudges
_MIN_GRID = 0.7  # how well a grid must rebuild an image for it to count as pixel art
# How much worse than the best grid 64x64 may rebuild the image and still be read. A model paints a few details (an
# eye's glint) on half cells, so a finer grid always explains a little more; shrinking that grid averages them away.
_PREFER_64 = 0.03
_ON_LINES = 0.12  # less than this, and what's not said to be pixel art is taken for a photo


def picture(
    source: "np.ndarray | Image.Image | bytes | str | Path", kind: Literal["auto", "photo", "art"] = "auto"
) -> Frame:
    """An image (a file, its bytes, a Pillow image, or an array) as a 64x64 RGB frame. A 64x64 array is shown exactly
    as it is. Raises PictureError when it isn't a picture."""
    if isinstance(source, np.ndarray):
        if source.shape == (N, N, 3):
            return np.ascontiguousarray(np.clip(source, 0, 255), dtype=np.uint8)
        if source.ndim != 3 or source.shape[2] != 3:
            raise PictureError(f"an array must be height x width x 3, not {source.shape}")
        source = Image.fromarray(np.clip(source, 0, 255).astype(np.uint8))
    image = _open(source)
    return _photo(image) if kind == "photo" else _art(image, photo_otherwise=kind == "auto")


def photo(source: "Image.Image | bytes | str | Path") -> Frame:
    """A photo as a frame, squeezed square: crop it first."""
    return _photo(_open(source))


def pixel_art(source: "Image.Image | bytes | str | Path") -> Frame:
    """Pixel art as a frame: art of 64x64 or less as it is, bigger read on its own grid, anything else shrunk."""
    return _art(_open(source))


def _open(source: "Image.Image | bytes | str | Path") -> Image.Image:
    """The image upright (a phone's photo is often stored sideways), on black: what's see-through is an LED that's
    off."""
    try:
        image = (
            source
            if isinstance(source, Image.Image)
            else Image.open(io.BytesIO(source) if isinstance(source, bytes) else source)
        )
        image = ImageOps.exif_transpose(image).convert("RGBA")
    except FileNotFoundError:
        raise PictureError(f"there's no file {str(source)!r}") from None
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
        raise PictureError("that isn't a picture that can be opened") from e
    black = Image.new("RGBA", image.size, (0, 0, 0, 255))
    black.alpha_composite(image)
    return black.convert("RGB")


def _photo(image: Image.Image) -> Frame:
    # Its brightness only, channels together, or skin turns orange.
    image = ImageOps.autocontrast(image, cutoff=1, preserve_tone=True)
    image = ImageEnhance.Contrast(ImageEnhance.Color(image).enhance(_PHOTO_COLOUR)).enhance(_PHOTO_CONTRAST)
    small = ImageEnhance.Sharpness(image.resize((N, N), Image.Resampling.LANCZOS)).enhance(_PHOTO_SHARPEN)
    return lift(np.asarray(small))


def _art(image: Image.Image, photo_otherwise: bool = False) -> Frame:
    whole = np.asarray(image)
    if whole.shape[0] <= N and whole.shape[1] <= N:  # already pixel for pixel, or coarser: as it is
        return lift(np.asarray(image.resize((N, N), Image.Resampling.NEAREST)))
    trimmed = _trim_border(whole)
    tries = [whole] if trimmed.shape == whole.shape else [whole, trimmed]
    # A dark edge may be a frame or the art's own (a night sky): read both ways, keep what explains the image better.
    a, read = max(((t, _grid(t)) for t in tries), key=lambda r: r[1].score)
    if photo_otherwise and read.on_lines < _ON_LINES:
        return _photo(image)
    if read.score >= _MIN_GRID:
        return lift(_onto_panel(read.cells))
    return lift(np.asarray(Image.fromarray(a).resize((N, N), Image.Resampling.LANCZOS)))


def lift(a: np.ndarray) -> Frame:
    """Dark colours brought up to where an LED lights them; near-black stays off."""
    m = a.max(axis=2, keepdims=True).astype(float)
    k = np.where((m > _OFF) & (m < DIMMEST), DIMMEST / np.maximum(m, 1), 1.0)
    out = np.clip(np.rint(a * k), 0, 255)
    out[m[:, :, 0] <= _OFF] = 0
    return out.astype(np.uint8)


# Finding the grid of a model's pixel art, which it never draws quite evenly


def _trim_border(a: np.ndarray, tol: int = 24, share: float = 0.97) -> np.ndarray:
    """Without a thin frame of (nearly) the corners' colour the model drew around its art, if there is one."""
    corner = np.median(np.stack([a[0, 0], a[0, -1], a[-1, 0], a[-1, -1]]), axis=0)
    flat = np.abs(a.astype(int) - corner).sum(axis=2) <= tol
    rows, cols = flat.mean(axis=1) >= share, flat.mean(axis=0) >= share
    if rows.all() or cols.all():
        return a
    top, bottom = int(np.argmin(rows)), len(rows) - int(np.argmin(rows[::-1]))
    left, right = int(np.argmin(cols)), len(cols) - int(np.argmin(cols[::-1]))
    # Only a thin frame: a dark background filling half the picture is part of the art.
    if min(top, len(rows) - bottom, left, len(cols) - right) == 0 or max(top, left) > a.shape[0] * 0.08:
        return a
    return a[top:bottom, left:right]


def _edges(g: np.ndarray, axis: int) -> np.ndarray:
    """How much the colour changes across each boundary along an axis: e[i] is between i and i + 1."""
    return np.abs(np.diff(g, axis=axis)).sum(axis=1 - axis)


def _best_counts(e: np.ndarray, top: int, lo: int = 16, hi: int = 128) -> list[int]:
    """The `top` cell counts whose evenly spaced lines sit on the most edge, against the edge everywhere."""
    n_px, base = len(e) + 1, e.mean() + 1e-9
    scores = {}
    for n in range(lo, min(hi, n_px // 2) + 1):
        lines = np.rint(np.arange(1, n) * n_px / n).astype(int) - 1
        at = np.maximum.reduce([e[np.clip(lines + d, 0, len(e) - 1)] for d in (-1, 0, 1)])
        scores[n] = float(at.mean() / base)
    return sorted(scores, key=lambda n: -scores[n])[:top]


def _snapped(e: np.ndarray, n: int) -> np.ndarray:
    """n cells' boundaries, 0 and the end included, each inner line moved to the strongest edge within a third of a
    cell: a model's grid drifts."""
    n_px = len(e) + 1
    p = n_px / n
    lines = [0]
    for k in range(1, n):
        guess, r = round(k * p), max(1, int(p * 0.3))
        lo, hi = max(lines[-1] + 2, guess - r), min(n_px - 2, guess + r)
        lines.append(lo + int(np.argmax(e[lo - 1 : hi])) if hi > lo else guess)
    lines.append(n_px)
    return np.array(lines)


def _rebuild(af: np.ndarray, spread: float, xl: np.ndarray, yl: np.ndarray) -> float:
    """How well one flat colour per cell rebuilds the image (`af`, as floats; `spread`, its mean distance from its
    mean colour): 1 is exactly (true pixel art)."""
    dy, dx = np.diff(yl), np.diff(xl)
    sums = np.add.reduceat(np.add.reduceat(af, yl[:-1], axis=0), xl[:-1], axis=1)
    means = sums / (dy[:, None] * dx[None, :])[:, :, None]
    err = np.abs(af - np.repeat(np.repeat(means, dy, axis=0), dx, axis=1)).mean()
    return float(1 - err / spread)


def _cells(a: np.ndarray, xl: np.ndarray, yl: np.ndarray) -> np.ndarray:
    """Each cell's colour: the median of its middle half, away from the boundaries' blur."""
    out = np.zeros((len(yl) - 1, len(xl) - 1, 3), np.uint8)
    for j in range(len(yl) - 1):
        for i in range(len(xl) - 1):
            x0, x1, y0, y1 = xl[i], xl[i + 1], yl[j], yl[j + 1]
            qx, qy = max(1, (x1 - x0) // 4), max(1, (y1 - y0) // 4)
            patch = a[y0 + qy : max(y0 + qy + 1, y1 - qy), x0 + qx : max(x0 + qx + 1, x1 - qx)]
            out[j, i] = np.median(patch.reshape(-1, 3), axis=0)
    return out


class _Reading(NamedTuple):
    cells: np.ndarray
    score: float  # how well they rebuild the image
    on_lines: float  # how much of its edges the grid's lines account for: about 1 for pixel art, 0 for a photo


def _on_lines(e: np.ndarray, lines: np.ndarray) -> float:
    """The share of the edge that's on the lines, less what chance would put there."""
    near = np.zeros(len(e), bool)
    for line in lines[1:-1]:
        near[max(0, line - 2) : line + 1] = True
    by_chance = near.mean()
    if by_chance > 0.8 or not e.any():  # lines everywhere: that says nothing
        return 0.0
    return float((e[near].sum() / e.sum() - by_chance) / (1 - by_chance))


def _grid(a: np.ndarray, top: int = 6) -> _Reading:
    """The art's cells: on 64x64, as asked, when that rebuilds it within _PREFER_64 of the best grid; else on the grid
    that rebuilds it best, of those within 0.01 of the best the one with the fewest cells (more cells always rebuild a
    little better)."""
    af = a.astype(np.float32)
    spread = float(np.abs(af - af.mean(axis=(0, 1))).mean()) + 1e-9
    g = af.mean(axis=2)
    ex, ey = _edges(g, 1), _edges(g, 0)
    found = []
    for nx in _best_counts(ex, top):
        xl = _snapped(ex, nx)
        for ny in _best_counts(ey, top):
            yl = _snapped(ey, ny)
            found.append((_rebuild(af, spread, xl, yl), nx * ny, xl, yl))
    best = max(f[0] for f in found)
    if a.shape[0] >= 2 * N and a.shape[1] >= 2 * N:
        xl, yl = _snapped(ex, N), _snapped(ey, N)
        if (score := _rebuild(af, spread, xl, yl)) >= best - _PREFER_64:
            return _Reading(_cells(a, xl, yl), score, min(_on_lines(ex, xl), _on_lines(ey, yl)))
    score, _, xl, yl = min((f for f in found if f[0] >= best - 0.01), key=lambda f: f[1])
    return _Reading(_cells(a, xl, yl), score, min(_on_lines(ex, xl), _on_lines(ey, yl)))


def _onto_panel(cells: np.ndarray) -> np.ndarray:
    """The art's cells onto 64x64: as they are at 64, nearest when coarser, and when finer shrunk and snapped back to
    the art's own colours (shrinking mustn't invent muddy in-between shades)."""
    ny, nx = cells.shape[:2]
    if (nx, ny) == (N, N):
        return cells
    im = Image.fromarray(cells)
    if nx <= N and ny <= N:
        return np.asarray(im.resize((N, N), Image.Resampling.NEAREST))
    small = np.asarray(im.resize((N, N), Image.Resampling.BOX)).astype(int)
    colours = np.unique(cells.reshape(-1, 3), axis=0).astype(int)
    nearest = ((small[:, :, None, :] - colours[None, None]) ** 2).sum(axis=3).argmin(axis=2)
    return colours[nearest].astype(np.uint8)


# How a panel shows it


def _cie(v: int) -> int:
    """The library's lumConvTab_8bit: the CIE 1931 lightness curve, on by default."""
    lightness = v / 255 * 100
    y = lightness / 902.3 if lightness <= 8 else ((lightness + 16) / 116) ** 3
    return round(y * 255)


def _srgb(y: float) -> int:
    c = 12.92 * y if y <= 0.0031308 else 1.055 * y ** (1 / 2.4) - 0.055
    return round(255 * min(1.0, c))


def _lut(brightness: int) -> list[int]:
    """A drawing value to what a screen shows of the LED, per channel: RGB565 (5, 6 and 5 bits, refilled from the top
    bits), the curve, then the brightness window (64 clocks wide, 4 blanked at each latch)."""
    active_max = 64 - 2 * 4
    share = max(active_max * brightness // 255, 1 if brightness else 0) / active_max
    out = []
    for bits in (5, 6, 5):
        for v in range(256):
            top = v & (0xFF << (8 - bits)) & 0xFF
            out.append(_srgb(_cie(top | (top >> bits)) / 255 * share))
    return out


def preview(frame: Frame, cell: int = 10, brightness: int = 255) -> bytes:
    """A PNG of the frame as a HUB75 panel shows it: round LEDs, `cell` pixels apart, on black plastic, light bleeding
    only into the gaps."""
    im = Image.fromarray(frame).point(_lut(brightness))
    w = N * cell
    dots = Image.new("RGB", (w, w), (8, 8, 9))
    mask = Image.new("L", (w, w), 0)
    d, md = ImageDraw.Draw(dots), ImageDraw.Draw(mask)
    r = cell * 0.38
    px = np.asarray(im)
    for y in range(N):
        for x in range(N):
            r8, g8, b8 = c = tuple(int(v) for v in px[y, x])
            cx, cy = x * cell + cell / 2, y * cell + cell / 2
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=c if r8 or g8 or b8 else (22, 22, 24))
            md.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
    glow = dots.filter(ImageFilter.GaussianBlur(cell * 0.9))
    gaps = Image.blend(dots, Image.eval(glow, lambda v: min(255, v * 2)), 0.35)
    out = io.BytesIO()
    Image.composite(dots, gaps, mask).save(out, "PNG")
    return out.getvalue()


def png(frame: Frame, scale: int = 1) -> bytes:
    """The frame itself as a PNG, each pixel `scale` across."""
    out = io.BytesIO()
    Image.fromarray(frame).resize((N * scale, N * scale), Image.Resampling.NEAREST).save(out, "PNG")
    return out.getvalue()
