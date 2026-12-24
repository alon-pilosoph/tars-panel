"""This terminal, for trying it without a panel: half blocks, two pixels to a character, in true colour."""

import sys
from typing import TextIO

from ..tank.palette import Frame, N
from .base import Output


class Terminal(Output):
    max_fps = 15

    def __init__(self, out: TextIO | None = None):
        self._out = out or sys.stdout
        self._drawn = False

    def show(self, frame: Frame) -> None:
        lines = []
        for y in range(0, N, 2):
            line, last = [], None
            for (r, g, b), (r2, g2, b2) in zip(frame[y].tolist(), frame[y + 1].tolist(), strict=True):
                colours = f"\x1b[38;2;{r};{g};{b};48;2;{r2};{g2};{b2}m"
                line.append("▀" if colours == last else colours + "▀")
                last = colours
            lines.append("".join(line) + "\x1b[0m")
        # Over the last one, the cursor out of sight.
        start = f"\x1b[{N // 2}A\r" if self._drawn else "\x1b[?25l"
        self._out.write(start + "\n".join(lines) + "\n")
        self._out.flush()
        self._drawn = True

    def clear(self) -> None:
        if self._drawn:
            self._out.write(f"\x1b[{N // 2}A\r\x1b[J")
            self._drawn = False
        self._out.write("\x1b[?25h")
        self._out.flush()
