"""Builds src/tars_panel/data/fonts.json: the pixel fonts, as exact bitmaps of the letters, digits and punctuation they
need, so the fonts themselves (some are megabytes of CJK glyphs) don't ship. Each is credited in NOTICE.md, its licence
in fonts.LICENSES.md.

    uv run python tools/build_fonts.py [download folder]

Fonts are fetched into the folder (by default ~/.cache/tars-panel-fonts) from where their authors publish them. A
family's sizes are its variants: text.py takes the biggest that fits."""

import io
import json
import sys
import tarfile
import zipfile
from pathlib import Path

import httpx
from PIL import BdfFontFile, ImageFont

from tars_panel.text import glyphs

OUT = Path(__file__).parents[1] / "src" / "tars_panel" / "data" / "fonts.json"
GF = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
GH = "https://github.com/"
PLAIN_HTTP = {"unscii16.ttf"}  # its author's site has no HTTPS

# Where each font comes from: a direct file, or (an archive, the member inside it).
SOURCES = {
    "pressstart2p.ttf": GF + "pressstart2p/PressStart2P-Regular.ttf",
    "vt323.ttf": GF + "vt323/VT323-Regular.ttf",
    "pixelify.ttf": GF + "pixelifysans/PixelifySans%5Bwght%5D.ttf",
    "silkscreen.ttf": GF + "silkscreen/Silkscreen-Regular.ttf",
    "silkscreen-bold.ttf": GF + "silkscreen/Silkscreen-Bold.ttf",
    "jersey10.ttf": GF + "jersey10/Jersey10-Regular.ttf",
    "jersey15.ttf": GF + "jersey15/Jersey15-Regular.ttf",
    "jersey20.ttf": GF + "jersey20/Jersey20-Regular.ttf",
    "tiny5.ttf": GF + "tiny5/Tiny5%5BBLED,JITT,ROND,wdth,wght%5D.ttf",
    "handjet.ttf": GF + "handjet/Handjet%5BELGR,ELSH,wght%5D.ttf",
    "jacquard12.ttf": GF + "jacquard12/Jacquard12-Regular.ttf",
    "micro5.ttf": GF + "micro5/Micro5-Regular.ttf",
    "bastarda.ttf": GF + "jacquardabastarda9/JacquardaBastarda9-Regular.ttf",
    "monocraft.ttf": (GH + "IdreesInc/Monocraft/releases/latest/download/Monocraft-ttf.zip", "Monocraft.ttf"),
    "ark10.ttf": (
        GH + "TakWolf/ark-pixel-font/releases/download/2026.11.10/ark-pixel-font-10px-proportional-ttf-v2026.11.10.zip",
        "ark-pixel-10px-proportional-latin.ttf",
    ),
    "ark12.ttf": (
        GH + "TakWolf/ark-pixel-font/releases/download/2026.11.10/ark-pixel-font-12px-proportional-ttf-v2026.11.10.zip",
        "ark-pixel-12px-proportional-latin.ttf",
    ),
    "cozette.bdf": GH + "slavfox/Cozette/releases/latest/download/cozette.bdf",
    "departure.otf": (
        GH + "rektdeckard/departure-mono/releases/download/v1.500/DepartureMono-1.500.zip",
        "DepartureMono-Regular.otf",
    ),
    "creep.bdf": GH + "romeovs/creep/releases/latest/download/creep.bdf",
    "spleen-5x8.bdf": (GH + "fcambus/spleen/releases/download/2.3.0/spleen-2.3.0.tar.gz", "spleen-5x8.bdf"),
    "spleen-6x12.bdf": (GH + "fcambus/spleen/releases/download/2.3.0/spleen-2.3.0.tar.gz", "spleen-6x12.bdf"),
    "spleen-8x16.bdf": (GH + "fcambus/spleen/releases/download/2.3.0/spleen-2.3.0.tar.gz", "spleen-8x16.bdf"),
    "spleen-12x24.bdf": (GH + "fcambus/spleen/releases/download/2.3.0/spleen-2.3.0.tar.gz", "spleen-12x24.bdf"),
    "pixelcode.ttf": (GH + "qwerasd205/PixelCode/releases/latest/download/ttf.zip", "PixelCode.ttf"),
    "galmuri7.ttf": (GH + "quiple/galmuri/releases/download/v2.40.4/Galmuri-v2.40.4.zip", "Galmuri7.ttf"),
    "galmuri9.ttf": (GH + "quiple/galmuri/releases/download/v2.40.4/Galmuri-v2.40.4.zip", "Galmuri9.ttf"),
    "galmuri11.ttf": (GH + "quiple/galmuri/releases/download/v2.40.4/Galmuri-v2.40.4.zip", "Galmuri11.ttf"),
    "galmuri11-bold.ttf": (GH + "quiple/galmuri/releases/download/v2.40.4/Galmuri-v2.40.4.zip", "Galmuri11-Bold.ttf"),
    "galmuri11-condensed.ttf": (
        GH + "quiple/galmuri/releases/download/v2.40.4/Galmuri-v2.40.4.zip",
        "Galmuri11-Condensed.ttf",
    ),
    "galmuri14.ttf": (GH + "quiple/galmuri/releases/download/v2.40.4/Galmuri-v2.40.4.zip", "Galmuri14.ttf"),
    "gohufont-11.bdf": "https://raw.githubusercontent.com/hchargois/gohufont/master/gohufont-11.bdf",
    "gohufont-14b.bdf": "https://raw.githubusercontent.com/hchargois/gohufont/master/gohufont-14b.bdf",
    "cherry-11-r.bdf": "https://raw.githubusercontent.com/turquoise-hexagon/cherry/master/cherry-11-r.bdf",
    "cherry-13-b.bdf": "https://raw.githubusercontent.com/turquoise-hexagon/cherry/master/cherry-13-b.bdf",
    "retro-arcade.ttf": (
        GH + "TakWolf/retro-pixel-font/releases/download/2026.09.18/retro-pixel-font-ttf-v2026.09.18.zip",
        "retro-pixel-arcade.ttf",
    ),
    "retro-cute.ttf": (
        GH + "TakWolf/retro-pixel-font/releases/download/2026.09.18/retro-pixel-font-ttf-v2026.09.18.zip",
        "retro-pixel-cute-prop.ttf",
    ),
    "retro-thick.ttf": (
        GH + "TakWolf/retro-pixel-font/releases/download/2026.09.18/retro-pixel-font-ttf-v2026.09.18.zip",
        "retro-pixel-thick.ttf",
    ),
    "retro-petty.ttf": (
        GH + "TakWolf/retro-pixel-font/releases/download/2026.09.18/retro-pixel-font-ttf-v2026.09.18.zip",
        "retro-pixel-petty-5x5.ttf",
    ),
    "boutique7.ttf": GH + "scott0107000/BoutiqueBitmap7x7/releases/download/1.71/BoutiqueBitmap7x7_1.71.ttf",
    "unscii16.ttf": "http://viznut.fi/unscii/unscii-16.ttf",
}

# family: (its letters' shape, and about how many fit a line of 64 at its smallest,
# [(file, size (None: a bitmap font), scale), ...] smallest first)
FAMILIES = {
    "Silkscreen": (
        "thin, widely spaced capitals, no lowercase; about 11 a line",
        [("silkscreen.ttf", 8, 1), ("silkscreen.ttf", 8, 2)],
    ),
    "Tiny5": ("small, plain, rounded letters; about 16 a line", [("tiny5.ttf", 8, 1), ("tiny5.ttf", 8, 2)]),
    "Micro 5": ("small, angular letters; about 16 a line", [("micro5.ttf", 11, 1), ("micro5.ttf", 11, 2)]),
    "Jersey": (
        "thick letters, the heaviest here; about 8 a line",
        [("jersey10.ttf", 20, 1), ("jersey15.ttf", 27, 1), ("jersey20.ttf", 34, 1)],
    ),
    "Jacquard 12": ("large, heavy, ornate gothic letters; about 7 a line", [("jacquard12.ttf", 21, 1)]),
    "Jacquarda Bastarda 9": (
        "thin, curly old-style letters, like cross-stitch; about 9 a line",
        [("bastarda.ttf", 13, 1)],
    ),
    "Monocraft": (
        "thin, evenly spaced letters, the Minecraft look; about 10 a line",
        [("monocraft.ttf", 9, 1), ("monocraft.ttf", 9, 2)],
    ),
    "Ark Pixel": (
        "thin, simple sans-serif letters; about 12 a line",
        [("ark10.ttf", 10, 1), ("ark12.ttf", 12, 1), ("ark12.ttf", 12, 2)],
    ),
    "VT323": ("tall, narrow old computer terminal letters", [("vt323.ttf", 16, 1)]),
    "Pixelify Sans": ("light, modern letters with stepped corners", [("pixelify.ttf", 13, 1)]),
    "Silkscreen Bold": (
        "thick, square capitals, no lowercase",
        [("silkscreen-bold.ttf", 8, 1), ("silkscreen-bold.ttf", 8, 2)],
    ),
    "Handjet": ("tall, narrow letters", [("handjet.ttf", 17, 1)]),
    "Cozette": ("soft, slightly rounded, evenly spaced letters", [("cozette.bdf", None, 1)]),
    "Departure Mono": ("wide, evenly spaced letters with sharp corners", [("departure.otf", 11, 1)]),
    "Creep": ("thin, small, widely spaced letters", [("creep.bdf", None, 1)]),
    "Spleen": (
        "plain, evenly spaced letters in four sizes",
        [
            ("spleen-5x8.bdf", None, 1),
            ("spleen-6x12.bdf", None, 1),
            ("spleen-8x16.bdf", None, 1),
            ("spleen-12x24.bdf", None, 1),
        ],
    ),
    "Pixel Code": ("a programmer's font: evenly spaced, tidy", [("pixelcode.ttf", 9, 1)]),
    "Galmuri": (
        "handheld game console letters in four sizes",
        [("galmuri7.ttf", 8, 1), ("galmuri9.ttf", 10, 1), ("galmuri11.ttf", 12, 1), ("galmuri14.ttf", 15, 1)],
    ),
    "Galmuri Bold": ("handheld game console letters, thick", [("galmuri11-bold.ttf", 12, 1)]),
    "Galmuri Condensed": ("handheld game console letters, narrow", [("galmuri11-condensed.ttf", 12, 1)]),
    "Gohufont": (
        "evenly spaced letters with a typewriter's proportions",
        [("gohufont-11.bdf", None, 1), ("gohufont-14b.bdf", None, 1)],
    ),
    "Cherry": (
        "evenly spaced letters with pointed corners",
        [("cherry-11-r.bdf", None, 1), ("cherry-13-b.bdf", None, 1)],
    ),
    "Retro Pixel Arcade": ("wide arcade cabinet letters", [("retro-arcade.ttf", 8, 1)]),
    "Retro Pixel Cute": ("small, bubbly letters", [("retro-cute.ttf", 11, 1)]),
    "Retro Pixel Thick": ("big, thick letters", [("retro-thick.ttf", 16, 1)]),
    "Retro Pixel Petty": (
        "the smallest: capitals 5 pixels tall",
        [("retro-petty.ttf", 5, 1), ("retro-petty.ttf", 5, 2)],
    ),
    "Boutique Bitmap 7x7": ("small, light letters 7 pixels tall", [("boutique7.ttf", 8, 1)]),
    "Unscii": ("tall home computer letters", [("unscii16.ttf", 16, 1)]),
}
# One keeps its name for the unmodified font, so it ships as it is, and text.py draws from it.
WHOLE = {"Press Start 2P": ("wide, heavy 8-bit video game letters; about 8 a line", "pressstart2p.ttf", 8, [1, 2])}
ORDER = ["Press Start 2P", *FAMILIES]


def fetch(name: str, folder: Path) -> Path:
    path = folder / name
    if path.exists():
        return path
    src = SOURCES[name]
    url, member = (src, None) if isinstance(src, str) else src
    if not (url.startswith("https://") or name in PLAIN_HTTP):
        raise SystemExit(f"{name}: not over HTTPS")
    data = httpx.get(url, timeout=120, follow_redirects=True).raise_for_status().content
    if member:
        if url.endswith((".tar.gz", ".tgz")):
            with tarfile.open(fileobj=io.BytesIO(data)) as t:
                data = t.extractfile(next(m for m in t.getmembers() if m.name.endswith("/" + member))).read()
        else:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                data = z.read(next(n for n in z.namelist() if n.endswith(member)))
    path.write_bytes(data)
    return path


def load(path: Path, size):
    if size is None:
        pil = path.with_suffix(".pil")
        if not pil.exists():
            with open(path, "rb") as f:
                BdfFontFile.BdfFontFile(f).save(str(path.with_suffix("")))
        return ImageFont.load(str(pil))
    return ImageFont.truetype(str(path), size)


def main(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    families = {}
    for family, (what, variants) in FAMILIES.items():
        made = []
        for file, size, scale in variants:
            made.append({"scale": scale, **glyphs(load(fetch(file, folder), size))})
        families[family] = {"what": what, "variants": made}
        print(f"{family}: {len(made)} size(s)")
    for family, (what, file, size, scales) in WHOLE.items():
        (OUT.parent / file).write_bytes(fetch(file, folder).read_bytes())
        families[family] = {"what": what, "file": file, "size": size, "scales": scales}
    families = {name: families[name] for name in ORDER}
    OUT.write_text(json.dumps({"families": families}, separators=(",", ":")))
    print(f"-> {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / ".cache" / "tars-panel-fonts")
