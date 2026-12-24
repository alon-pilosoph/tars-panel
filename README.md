# tars-panel

A live fish tank for a 64x64 LED matrix, in 24 places with 43 species, never the same twice. Also words in 29 pixel
fonts, photos and pixel art, and live drawing, all sharing one panel without getting in each other's way.

![Six of the places: a reef, a koi pond, a lagoon at sunset, the deep sea, a sunken temple and the arctic](docs/images/tour.gif)

Try it now, without a panel, in any terminal with true colour:

```sh
uvx --from git+https://github.com/alon-pilosoph/tars-panel tars-panel demo
uvx --from git+https://github.com/alon-pilosoph/tars-panel tars-panel demo koi pond
```

## Which LED matrix

| Yours | Its URL | Tried on a real one |
|---|---|---|
| A HUB75 panel on an Adafruit MatrixPortal S3, with [this repo's firmware](docs/hardware.md#an-esp32) | `tcp://tars-panel.local` | yes |
| The same on another ESP32 | `tcp://tars-panel.local` | the firmware builds; not run |
| Any matrix running [WLED](https://kno.wled.ge) | `wled://192.0.2.10` | no: written to its DDP protocol |
| A HUB75 panel on a [Raspberry Pi's pins](docs/hardware.md#a-raspberry-pis-pins) | `rpi://?gpio_slowdown=4` | no: written to the library's API |
| None | `terminal://` | yes |

If you try one that says no, please open an issue saying how it went.

Everything's drawn for 64x64. For another size, add it: `wled://192.0.2.10?size=128x128`. A bigger matrix shows it as
large as whole pixels allow, centred; a smaller one shows it shrunk, which loses detail.

## Install

Python 3.11 or later, on Linux or macOS (on Windows, one program at a time can use the panel).

```sh
pip install git+https://github.com/alon-pilosoph/tars-panel
export TARS_PANEL=tcp://tars-panel.local
export TARS_PANEL_KEY=...   # only the ESP32 firmware has one
```

## From the command line

```sh
tars-panel tank                 # a surprise
tars-panel tank koi pond
tars-panel feed
tars-panel words "Dinner!" --font jersey --colour orange
tars-panel picture cat.jpg --minutes 30
tars-panel status
tars-panel off
tars-panel gif reef.gif reef    # save one, as the LEDs would show it
```

`tars-panel places` and `tars-panel fonts` list what there is, and `tars-panel --help` the rest.

## From Python

```python
from tars_panel import Panel

panel = Panel("tcp://tars-panel.local", key="...")

status = panel.tank("koi pond")  # or tank() for a surprise
print(status.cast, status.seed)  # tank(..., seed=...) brings the same one back
panel.feed()

panel.words("Dinner!", font="Jersey", colours=["orange"], minutes=1)  # then the fish are back
panel.picture("cat.jpg", minutes=15)  # a file, bytes, a Pillow image or a 64x64x3 array

with panel.live() as canvas:  # your own animation, or someone drawing
    for frame in frames:
        canvas.show(frame)

panel.off()
```

- **It's up when the call returns.** If the panel didn't show it, you get a `PanelError` that says why, and what was
  there before stays.
- **Two layers.** The tank is underneath; words, pictures and drawings go over it for their time, then the fish are
  back.
- **Any number of programs can use it at once.** The last thing asked for is what's shown. A small process of its own
  owns the panel: it's started when it's first needed and ends when there's nothing left to show
  ([how](docs/design.md)).

Just the art, for a screen or anything else:

```python
from tars_panel import Tank, text

tank = Tank("reef", seed=7)
tank.step(1 / 20)
frame = tank.frame()  # 64x64x3 uint8
hello = text.words("Hello", font="Jacquard 12", colours=["gold"])
```

And to drive something this doesn't know, [write an output](docs/design.md#another-kind-of-panel): it's one class.

### Having it drawn

With your own key, an image model can draw what you ask for. This is the only part that costs money, and nothing calls
it unless you do.

```python
from tars_panel import RetroDiffusion  # pip install 'tars-panel[draw]'

picture = panel.draw("a fox in the snow", RetroDiffusion(key))  # about $0.10
picture.frame, picture.painting.cost
```

`OpenAIImages` works too (`tars-panel[openai]`), and can redraw a photo: `panel.draw("as astronauts", painter,
photo=...)`.

## The places

![All 24 places](docs/images/places.png)

Who's in it, how many, and their colours are picked each time from those who'd live there. They mind their own
business: they look for room, turn back, school, race for food, and now and then a dolphin leaps out of the lagoon or
something huge passes in the deep. It's rules and chance, no model, about 7 ms a frame on a Raspberry Pi 4.

## The fonts

![The 29 fonts](docs/images/fonts.png)

All open-licensed pixel fonts; [NOTICE.md](NOTICE.md) says who made each. A family with several sizes (Jersey, Galmuri,
Spleen...) is one font here: the biggest that fits is used.

## Contributing

`uv sync`, then `uv run pytest`, `uv run ruff check .`, `uv run ruff format .` and `uv run mypy`. No panel is needed:
the tests bring their own. For a new place or creature, see [docs/art.md](docs/art.md).

## License

The code and the tank's art are [MIT](LICENSE). The fonts keep [their own licenses](src/tars_panel/data/fonts.LICENSES.md),
all of which allow any use.
