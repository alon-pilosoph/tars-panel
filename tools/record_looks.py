"""Records how every place looks (tests/looks.json), for the tests to hold the art to. Look at them first:

uv run python tools/record_looks.py SHEET.png   # draws them, records nothing
uv run python tools/record_looks.py             # records them"""

import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from tars_panel import pictures
from tars_panel.tank import HABITATS, Tank

LOOKS = Path(__file__).parents[1] / "tests" / "looks.json"


def main() -> None:
    tanks = {place: Tank(place, seed=1) for place in HABITATS}
    if len(sys.argv) > 1:
        sheet = Image.new("RGB", (6 * 324, 4 * 344), (12, 12, 16))
        draw = ImageDraw.Draw(sheet)
        for i, (place, tank) in enumerate(tanks.items()):
            tank.step(6)
            x, y = i % 6 * 324, i // 6 * 344
            sheet.paste(Image.open(io.BytesIO(pictures.preview(tank.frame(), cell=5))), (x, y + 20))
            draw.text((x + 4, y + 4), place, fill=(255, 255, 255))
        sheet.save(sys.argv[1])
        return
    looks = {}
    for place, tank in tanks.items():
        blocks = tank.frame().reshape(8, 8, 8, 8, 3).mean(axis=(1, 3)).round(1)
        looks[place] = {"cast": tank.cast, "blocks": blocks.tolist()}
    LOOKS.write_text(json.dumps(looks, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
