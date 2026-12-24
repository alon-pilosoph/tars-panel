"""The panel, as a program uses it."""

import os
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol, Self

import numpy as np

from . import pictures, text
from .errors import PanelError
from .outputs import Output, open_output
from .painters import Painter, Painting, Redrawer
from .player import NO_FISH, Player, Status
from .tank.palette import Frame

if TYPE_CHECKING:
    from PIL import Image

WORDS_MINUTES = 1.0  # words are for the moment
PICTURE_MINUTES = 15.0

URL = "TARS_PANEL"
KEY = "TARS_PANEL_KEY"
FOLDER = "TARS_PANEL_FOLDER"


@dataclass(frozen=True)
class Picture:
    """What `Panel.draw` made: the frame that's shown, and the painting it's from."""

    frame: Frame
    painting: Painting


class _Plays(Protocol):
    def tank(self, place: str | None, seconds: float | None, seed: int | None, sunset: bool | None) -> Status: ...
    def still(self, frame: Frame, seconds: float | None, what: str) -> Status: ...
    def feed(self) -> Status: ...
    def off(self, still_only: bool) -> Status: ...
    def status(self) -> Status: ...
    def frame(self) -> Frame: ...
    def brightness(self) -> int | None: ...


class _Shared:
    """The player in its own process (server.py)."""

    def __init__(self, url: str, key: str | None, folder: Path | None):
        from .server import Remote

        self._remote = Remote(url, key, folder)

    def _status(self, ask: str, payload: bytes = b"", /, **args: Any) -> Status:
        answer, _ = self._remote.ask(ask, payload, **args)
        return Status(**(answer | {"cast": tuple(answer["cast"])}))

    def tank(self, place: str | None, seconds: float | None, seed: int | None, sunset: bool | None) -> Status:
        return self._status("tank", place=place, seconds=seconds, seed=seed, sunset=sunset)

    def still(self, frame: Frame, seconds: float | None, what: str) -> Status:
        return self._status("still", np.ascontiguousarray(frame, np.uint8).tobytes(), seconds=seconds, what=what)

    def feed(self) -> Status:
        if not self._remote.running():
            raise PanelError(NO_FISH)
        return self._status("feed")

    def off(self, still_only: bool) -> Status:
        return self._status("off", still_only=still_only)

    def status(self) -> Status:
        # With no server there's nothing showing: none's started to say so.
        return self._status("status") if self._remote.running() else Status(None)

    def frame(self) -> Frame:
        if not self._remote.running():
            return np.zeros((64, 64, 3), np.uint8)
        _, data = self._remote.ask("frame")
        return np.frombuffer(data, np.uint8).reshape(64, 64, 3).copy()

    def brightness(self) -> int | None:
        return self._remote.ask("brightness")[0]


class Panel:
    """A 64x64 LED panel, by its URL (outputs.open_output), or by an Output of your own.

    Any number of programs and threads can use the same panel at once: the last thing asked for is what's shown. That's
    a process of its own doing the showing; `shared=False` keeps it in this one, and then `close` it when you're done.
    `folder` is where they meet, for programs that can't see each other's temporary folder (docs/design.md).

    Whatever's asked for is on the panel once the call returns. PanelError says why it isn't. `minutes=None` means until
    something else, or `off`."""

    def __init__(
        self,
        panel: str | Output | None = None,
        key: str | None = None,
        *,
        shared: bool = True,
        folder: str | Path | None = None,
    ):
        panel = panel or os.environ.get(URL)
        if not panel:
            raise ValueError(f"which panel? Give its URL, as in tcp://tars-panel.local, or set {URL}")
        self._own: Player | None = None
        if isinstance(panel, str):
            key = key or os.environ.get(KEY)
            alone = panel.startswith("terminal:") or sys.platform == "win32"  # no Unix sockets there
            if shared and not alone:
                folder = folder or os.environ.get(FOLDER)
                self._player: _Plays = _Shared(panel, key, Path(folder) if folder else None)
                return
            panel = open_output(panel, key)
        self._player = self._own = Player(panel)

    # What to show

    def tank(
        self,
        place: str | None = None,
        minutes: float | None = None,
        seed: int | None = None,
        sunset: bool | None = None,
    ) -> Status:
        """A live fish tank: in `place` (tank.HABITATS), or a surprise. A new one each time, unless you give the seed
        its status told you."""
        return self._player.tank(place, _seconds(minutes), seed, sunset)

    def feed(self) -> Status:
        """Food for the fish. They're never hungry enough to come to harm."""
        return self._player.feed()

    def words(
        self,
        words: str,
        font: str = text.DEFAULT_FONT,
        colours: Sequence[str] = text.DEFAULT_COLOURS,
        minutes: float | None = WORDS_MINUTES,
    ) -> Status:
        """A few words, in one of text.fonts(), a colour a line. Raises TextError when they don't fit."""
        return self._player.still(text.words(words, font, colours), _seconds(minutes), words)

    def picture(
        self,
        picture: "np.ndarray | Image.Image | bytes | str | Path",
        minutes: float | None = PICTURE_MINUTES,
        kind: Literal["auto", "photo", "art"] = "auto",
        name: str = "a picture",
    ) -> Status:
        """An image: a file, its bytes, a Pillow image or an array. Pixel art is read pixel by pixel, anything else is
        treated as a photo; `kind` says which when you know."""
        return self._player.still(pictures.picture(picture, kind), _seconds(minutes), name)

    def draw(
        self,
        goal: str,
        painter: "Painter | Redrawer",
        minutes: float | None = PICTURE_MINUTES,
        photo: bytes | None = None,
    ) -> Picture:
        """Has an image model paint it (painters.py: it costs money), and shows it. With `photo`, from that photo."""
        painting = make(goal, painter, photo)
        frame = pictures.pixel_art(painting.image)
        self._player.still(frame, _seconds(minutes), goal)
        return Picture(frame, painting)

    @contextmanager
    def live(self, minutes: float | None = PICTURE_MINUTES, name: str = "a drawing") -> Iterator["Canvas"]:
        """A canvas to show frame after frame on, as something's drawn or animated: the newest wins. What it showed last
        stays up for `minutes`."""
        yield Canvas(self._player, _seconds(minutes), name)

    def off(self) -> Status:
        """All dark, the fish tank too."""
        return self._player.off(False)

    def back_to_tank(self) -> Status:
        """Takes down the words or picture: the fish are back if they were on, else it's dark."""
        return self._player.off(True)

    # What it's showing

    def status(self) -> Status:
        return self._player.status()

    def frame(self) -> Frame:
        """What it shows now, 64x64 RGB."""
        return self._player.frame()

    def brightness(self) -> int | None:
        """The panel's brightness, 0-255: 0 when its own buttons turned it off, None when it can't say."""
        return self._player.brightness()

    def close(self) -> None:
        """Only does anything with `shared=False` or an Output: the panel goes dark."""
        if self._own:
            self._own.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


class Canvas:
    def __init__(self, player: _Plays, seconds: float | None, name: str):
        self._player, self._seconds, self._name = player, seconds, name

    def show(self, frame: Frame) -> None:
        """This frame now (64x64x3). Returns once it's up, so a slow panel sets the pace."""
        self._player.still(frame, self._seconds, self._name)


def make(goal: str, painter: "Painter | Redrawer", photo: bytes | None = None) -> Painting:
    """Has it painted, without showing it."""
    if photo is not None:
        if not hasattr(painter, "redraw"):
            raise ValueError(f"{painter.name} can't start from a photo")
        return painter.redraw(goal, photo)
    if not hasattr(painter, "paint"):
        raise ValueError(f"{painter.name} needs a photo to start from")
    return painter.paint(goal)


def _seconds(minutes: float | None) -> float | None:
    return None if minutes is None else minutes * 60
