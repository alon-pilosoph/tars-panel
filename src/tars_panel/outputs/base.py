"""What every kind of panel can do."""

from abc import ABC, abstractmethod

import numpy as np
from PIL import Image

from ..tank.palette import Frame, N


class Output(ABC):
    """Somewhere 64x64 frames are shown. Every method raises PanelError when the panel doesn't do it. Not for two
    threads at once: the player (player.py) sees to that."""

    size: tuple[int, int] = (N, N)
    refresh: float = 20 * 60  # a still picture is told to stay this often, in seconds
    max_fps: float = 20

    @abstractmethod
    def show(self, frame: Frame) -> None:
        """This frame, until another."""

    @abstractmethod
    def clear(self) -> None:
        """All dark."""

    def keep(self, frame: Frame) -> None:  # noqa: B027
        """What's shown (`frame`) is still wanted. For panels that go dark, or back to something else, by themselves."""

    def brightness(self) -> int | None:
        """How bright it is now, 0-255: 0 when it's been turned off at the panel. None when it can't say."""
        return None

    def rest(self) -> None:  # noqa: B027 - most have nothing to let go of
        """Nothing's moving: let go of any connection. The next frame makes it again."""

    def close(self) -> None:
        """Done with it."""
        self.rest()

    def fitted(self, frame: Frame) -> Frame:
        """The frame at this panel's size: as big as whole pixels allow and centred, or shrunk when it's smaller."""
        w, h = self.size
        if (w, h) == (N, N):
            return np.ascontiguousarray(frame, dtype=np.uint8)
        out = np.zeros((h, w, 3), np.uint8)
        scale = min(w, h) // N
        if scale:
            art = frame.repeat(scale, 0).repeat(scale, 1)
        else:
            side = min(w, h)
            art = np.asarray(Image.fromarray(frame).resize((side, side), Image.Resampling.BOX))
        top, left = (h - art.shape[0]) // 2, (w - art.shape[1]) // 2
        out[top : top + art.shape[0], left : left + art.shape[1]] = art
        return out
