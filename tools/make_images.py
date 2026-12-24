"""Makes the pictures in the README and docs (docs/images): run it after changing the art or the fonts.

uv run python tools/make_images.py"""

import io
from pathlib import Path

from PIL import Image, ImageDraw

from tars_panel import fonts, pictures, text
from tars_panel.tank import HABITATS, Tank

OUT = Path(__file__).parents[1] / "docs" / "images"
FPS = 12
TOUR = ("reef", "koi pond", "lagoon", "deep", "sunken temple", "arctic")
SECONDS = 4
COLOURS = ("#ffb84d", "#7ad7ff", "#ff7a9c", "#9dff8a", "#c9a2ff", "#ffe066")


def leds(frame, cell: int) -> Image.Image:
    return Image.open(io.BytesIO(pictures.preview(frame, cell=cell))).convert("RGB")


def tour() -> None:
    """Six places at once, moving."""
    side, gap = 64 * 4, 6
    films = []
    for i, place in enumerate(TOUR):
        tank = Tank(place, seed=i + 2, sunset=True)
        tank.step(6)
        film = []
        for _ in range(SECONDS * FPS):
            tank.step(1 / FPS)
            film.append(leds(tank.frame(), 4))
        films.append(film)
    frames = []
    for k in range(SECONDS * FPS):
        sheet = Image.new("RGB", (3 * side + 2 * gap, 2 * side + gap), (13, 17, 23))
        for i, film in enumerate(films):
            sheet.paste(film[k], (i % 3 * (side + gap), i // 3 * (side + gap)))
        frames.append(sheet)
    palette = frames[0].quantize(255)
    first, *rest = (f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames)
    first.save(OUT / "tour.gif", save_all=True, append_images=rest, duration=round(1000 / FPS), loop=0, optimize=True)


def sheet(name: str, tiles: list[tuple[str, Image.Image]], across: int) -> None:
    side = tiles[0][1].width
    out = Image.new("RGB", (across * (side + 6) - 6, -(-len(tiles) // across) * (side + 24)), (13, 17, 23))
    draw = ImageDraw.Draw(out)
    for i, (label, tile) in enumerate(tiles):
        x, y = i % across * (side + 6), i // across * (side + 24)
        draw.text((x + 2, y + 5), label, fill=(230, 237, 243))
        out.paste(tile, (x, y + 20))
    out.quantize(255).save(OUT / name, optimize=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    tour()
    tiles = []
    for place in HABITATS:
        tank = Tank(place, seed=1)
        tank.step(6)
        tiles.append((place, leds(tank.frame(), 4)))
    sheet("places.png", tiles, 6)
    written = []
    for i, font in enumerate(fonts()):
        words = next(w for w in ("Hello world", "Hello", "Hi") if text.fits(w, font))
        written.append((font, leds(text.words(words, font, [COLOURS[i % len(COLOURS)]]), 3)))
    sheet("fonts.png", written, 8)


if __name__ == "__main__":
    main()
