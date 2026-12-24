"""What the frames go to. `open_output` picks one from a URL:

    tcp://tars-panel.local            a HUB75 panel on an ESP32 running firmware/ (needs its key)
    wled://192.0.2.10                 a WLED matrix, over DDP
    rpi://?gpio_slowdown=4            a HUB75 panel on a Raspberry Pi's pins (rpi-rgb-led-matrix)
    terminal://                       this terminal, two pixels to a character

Add `?size=128x64` for a matrix that isn't 64x64."""

from urllib.parse import parse_qsl, urlsplit

from .base import Output
from .esp32 import Esp32Panel
from .rpi import RpiMatrix
from .terminal import Terminal
from .wled import Wled

__all__ = ["Esp32Panel", "Output", "RpiMatrix", "Terminal", "Wled", "open_output"]


def open_output(url: str, key: str | None = None) -> Output:
    """The output a URL means. Nothing is connected to yet. Raises ValueError for one that means nothing."""
    parts = urlsplit(url)
    options = dict(parse_qsl(parts.query))
    size = _size(options.pop("size", "64x64"))
    if parts.scheme in ("tcp", "wled") and not parts.hostname:
        raise ValueError(f"{url!r} has no host in it, as in {parts.scheme}://tars-panel.local")
    if parts.scheme == "tcp":
        if not key:
            raise ValueError("this panel needs its key: the PANEL_KEY in its firmware's secrets.h")
        output: Output = Esp32Panel(parts.hostname or "", key, parts.port or Esp32Panel.PORT, size=size)
    elif parts.scheme == "wled":
        output = Wled(parts.hostname or "", parts.port or Wled.PORT, size=size)
    elif parts.scheme == "rpi":
        return RpiMatrix(size=size, **options)
    elif parts.scheme == "terminal":
        output = Terminal()
    else:
        raise ValueError(f"{url!r} isn't a panel: tcp://, wled://, rpi:// or terminal://")
    if options:
        raise ValueError(f"{url!r}: {parts.scheme} takes no {', '.join(options)}")
    return output


def _size(text: str) -> tuple[int, int]:
    try:
        w, h = (int(n) for n in text.lower().split("x"))
    except ValueError:
        raise ValueError(f"size is WIDTHxHEIGHT, as in 128x64, not {text!r}") from None
    if not (8 <= w <= 1024 and 8 <= h <= 1024):
        raise ValueError(f"size {text} is out of range")
    return w, h
