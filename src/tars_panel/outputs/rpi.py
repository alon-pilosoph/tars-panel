"""A HUB75 panel wired to a Raspberry Pi's pins, through hzeller's rpi-rgb-led-matrix and its Python bindings, which
are installed from its own repo (docs/hardware.md) and need root."""

from typing import Any

from PIL import Image

from ..errors import PanelError
from ..tank.palette import Frame, N
from .base import Output

# Its options that are numbers, and those that are words.
_NUMBERS = ("chain_length", "parallel", "gpio_slowdown", "brightness", "pwm_bits", "row_address_type", "multiplexing")
_WORDS = ("hardware_mapping", "led_rgb_sequence", "pixel_mapper_config", "panel_type")


class RpiMatrix(Output):
    def __init__(self, size: tuple[int, int] = (N, N), **options: str):
        """`size` is the whole matrix. The options are the library's own names: rows and cols, a panel's (the whole
        matrix when they're not given), chain_length, gpio_slowdown, hardware_mapping, brightness..."""
        self.size = size
        self._options: dict[str, Any] = {"rows": size[1], "cols": size[0]}
        for name, value in options.items():
            if name in _WORDS:
                self._options[name] = value
            elif name in ("rows", "cols", *_NUMBERS):
                try:
                    self._options[name] = int(value)
                except ValueError:
                    raise ValueError(f"{name} is a number, not {value!r}") from None
            else:
                raise ValueError(f"rpi takes no {name}; it takes: rows, cols, {', '.join((*_NUMBERS, *_WORDS))}")
        self._matrix: Any = None
        self._canvas: Any = None

    def show(self, frame: Frame) -> None:
        matrix = self._open()
        self._canvas.SetImage(Image.fromarray(self.fitted(frame)))
        self._canvas = matrix.SwapOnVSync(self._canvas)

    def clear(self) -> None:
        self._open().Clear()

    def brightness(self) -> int | None:
        return round(self._matrix.brightness * 255 / 100) if self._matrix else None

    def close(self) -> None:
        if self._matrix:
            self._matrix.Clear()
            self._matrix = self._canvas = None

    def _open(self) -> Any:
        if self._matrix:
            return self._matrix
        try:
            from rgbmatrix import RGBMatrix, RGBMatrixOptions
        except ImportError:
            raise PanelError("the rgbmatrix library isn't installed: see docs/hardware.md") from None
        options = RGBMatrixOptions()
        options.drop_privileges = False  # it would lose the socket other programs reach this one through
        for name, value in self._options.items():
            setattr(options, name, value)
        try:
            self._matrix = RGBMatrix(options=options)
        except Exception as e:  # whatever the C library makes of the options
            raise PanelError(f"the matrix didn't start: {e}") from e
        self._canvas = self._matrix.CreateFrameCanvas()
        return self._matrix
