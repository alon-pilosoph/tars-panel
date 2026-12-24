"""Decides what the panel shows, and shows it: one thread, the only one that talks to it.

Two layers. Underneath, the fish tank, if it's on. Over it, one still (words, a picture, a drawing in progress) for a
time or for good. When the still's time is up the fish are back, or the panel is dark. A new still replaces the last."""

import logging
import math
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from .errors import PanelError
from .outputs import Output
from .tank import Tank
from .tank.palette import Frame

log = logging.getLogger(__name__)

NO_FISH = "the fish tank isn't on, so there are no fish to feed"

RETRY = 5.0  # seconds until a panel that stopped answering is tried again
ANSWER = 20.0  # how long whoever asked waits to hear that it's up
WATCH = 1.0  # how often, while the fish swim, to look whether the panel was turned off with its buttons


@dataclass(frozen=True)
class Status:
    showing: str | None  # "tank", "still", or None when it's dark
    what: str = ""  # a still's name, as it was given
    until: float | None = None  # when it ends (time.time()); None for good
    tank: str | None = None  # the place, when the tank is on, even under a still
    cast: tuple[str, ...] = ()  # who's in it
    seed: int | None = None  # what makes the same tank again
    error: str = ""  # why the panel isn't showing it, when it isn't

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class _Still:
    frame: Frame
    what: str
    until: float
    number: int


@dataclass
class _Fish:
    tank: Tank
    seed: int
    until: float
    number: int


class Player:
    """Everything asked of it is thread-safe, and returns once the panel really shows it, or raises PanelError and
    leaves things as they were."""

    def __init__(self, output: Output, clock: Callable[[], float] = time.monotonic):
        self._output, self._clock = output, clock
        self._change = threading.Condition()
        self._io = threading.Lock()  # one at a time on the output
        self._still: _Still | None = None
        self._fish: _Fish | None = None
        self._number = 0  # counts what's been asked for
        self._shown = 0  # the last of them that's up
        self._failed: dict[int, str] = {}
        self._waiting: set[int] = set()
        self._lit = False
        self._error = ""
        self._frame: Frame | None = None
        self._ended = False
        self._thread = threading.Thread(target=self._run, name="tars-panel", daemon=True)
        self._thread.start()

    # Asked from any thread

    def tank(
        self,
        place: str | None = None,
        seconds: float | None = None,
        seed: int | None = None,
        sunset: bool | None = None,
    ) -> Status:
        """The fish tank, new each time, for `seconds` or for good. A still that's up makes way."""
        if seed is None:
            seed = int(np.random.default_rng().integers(1, 2**31))
        tank = Tank(place, seed, sunset)
        for _ in range(20):  # already swimming, not all starting off together
            tank.step(0.1)
        with self._change:
            before = self._still, self._fish
            number = self._next()
            self._still, self._fish = None, _Fish(tank, seed, self._end(seconds), number)
            self._wait(number, before)
        return self.status()

    def still(self, frame: Frame, seconds: float | None = None, what: str = "") -> Status:
        """A frame, over the fish if they're on, for `seconds` or for good."""
        frame = np.array(frame, dtype=np.uint8)  # its own copy: the caller may go on drawing
        if frame.shape != (64, 64, 3):
            raise ValueError(f"a frame is 64x64x3, not {frame.shape}")
        with self._change:
            before = self._still, self._fish
            number = self._next()
            self._still = _Still(frame, what, self._end(seconds), number)
            self._wait(number, before)
        return self.status()

    def feed(self) -> Status:
        with self._change:
            if not self._fish:
                raise PanelError(NO_FISH)
            self._fish.tank.feed()
        return self.status()

    def off(self, still_only: bool = False) -> Status:
        """All dark; `still_only` takes down just the still, so the fish are back if they're on."""
        with self._change:
            before = self._still, self._fish
            number = self._next()
            self._still = None
            if not still_only:
                self._fish = None
            self._wait(number, before)
        return self.status()

    def status(self) -> Status:
        with self._change:
            fish, still = self._fish, self._still
            top = still or fish
            return Status(
                showing="still" if still else "tank" if fish else None,
                what=still.what if still else "",
                until=time.time() + top.until - self._clock() if top and top.until < math.inf else None,
                tank=fish.tank.place if fish else None,
                cast=tuple(fish.tank.cast) if fish else (),
                seed=fish.seed if fish else None,
                error=self._error,
            )

    def frame(self) -> Frame:
        """What the panel shows now."""
        with self._change:
            return np.zeros((64, 64, 3), np.uint8) if self._frame is None else self._frame.copy()

    def brightness(self) -> int | None:
        """The panel's own brightness, 0-255; 0 when it was turned off at the panel; None when it can't say."""
        with self._change:
            swimming = self._fish is not None
        with self._io:
            level = self._output.brightness()
            if not swimming:
                self._output.rest()
            return level

    @property
    def idle(self) -> bool:
        """Nothing to show, and it's dark, or not answering to be told."""
        with self._change:
            return not (self._still or self._fish or (self._lit and not self._error))

    def close(self) -> None:
        """Dark, and done."""
        with self._change:
            self._ended = True
            self._change.notify_all()
        self._thread.join(timeout=ANSWER)

    # Asked, with self._change held

    def _next(self) -> int:
        if self._ended:
            raise PanelError("this panel has been closed")
        self._number += 1
        return self._number

    def _end(self, seconds: float | None) -> float:
        if seconds is None:
            return math.inf
        if not seconds > 0:
            raise ValueError("it has to stay up longer than that")
        return self._clock() + seconds

    def _wait(self, number: int, before: tuple[_Still | None, _Fish | None]) -> None:
        """Until it's up, or something newer is. When the panel won't, back to what was there before."""
        self._waiting.add(number)
        self._change.notify_all()
        try:
            answered = self._change.wait_for(
                lambda: self._shown >= number or number in self._failed or self._ended, timeout=ANSWER
            )
            why = self._failed.pop(number, None if answered else "it's taking too long to answer")
            if self._ended and self._shown < number:
                why = why or "this panel has been closed"
            if why:
                if self._number == number:
                    self._still, self._fish = before
                raise PanelError(why)
        finally:
            self._waiting.discard(number)

    # The thread

    def _run(self) -> None:
        last_step = last_sent = last_watch = -math.inf
        sent = 0  # the number of the still that's up
        retry_at = -math.inf
        turned_off = False
        while True:
            with self._change:
                now = self._clock()
                self._expire(now)
                if self._ended:
                    break
                number, still, fish = self._number, self._still, self._fish
                fresh = number > self._shown and number in self._waiting
                wait = self._until_next(now, sent, last_sent, last_step, retry_at, fresh)
                if wait > 0:
                    self._change.wait(None if wait == math.inf else wait)
                    continue
                if fish and not still:
                    fish.tank.step(min(max(0, now - last_step), 0.2))  # by the clock: a slow frame doesn't slow them
                    last_step = now
                    frame = fish.tank.frame()
                elif still:
                    frame = still.frame
            try:
                with self._io:
                    if still:
                        if sent == still.number:
                            self._output.keep(frame)
                        else:
                            self._output.show(frame)
                        self._output.rest()
                        sent = still.number
                    elif fish:
                        # Off with its buttons, a frame would light it again: wait until it's turned up. Not for a tank
                        # that's just been asked for, which is to be seen.
                        if not fresh and now - last_watch >= WATCH:
                            last_watch, turned_off = now, self._output.brightness() == 0
                        if fresh or not turned_off:
                            turned_off = False
                            self._output.show(frame)
                        sent = 0
                    else:
                        self._output.clear()
                        self._output.rest()
                        sent = 0
            except PanelError as e:
                self._went_wrong(str(e), number, fresh)
                sent, retry_at = 0, now + RETRY
                continue
            retry_at = -math.inf
            last_sent = now
            with self._change:
                self._shown = max(self._shown, number)
                self._lit = bool(still or fish)
                self._frame = frame if self._lit else None
                if self._error:
                    log.info("the panel is back")
                self._error = ""
                self._change.notify_all()
        self._finish()

    def _until_next(
        self, now: float, sent: int, last_sent: float, last_step: float, retry_at: float, fresh: bool
    ) -> float:
        """Seconds until there's something to do; 0 for now, infinity for nothing until asked."""
        if fresh:
            return 0
        if now < retry_at:
            return retry_at - now
        if still := self._still:
            due = last_sent + self._output.refresh if sent == still.number else now
            return max(0, min(due, still.until) - now)
        if self._fish:
            return max(0, last_step + 1 / self._output.max_fps - now)
        return 0 if self._lit else math.inf

    def _expire(self, now: float) -> None:
        if self._still and now >= self._still.until:
            self._still = None
        if self._fish and now >= self._fish.until:
            self._fish = None

    def _went_wrong(self, why: str, number: int, fresh: bool) -> None:
        with self._change:
            if not self._error:
                log.warning("%s", why)
            self._error = why
            if fresh:
                self._failed[number] = why
                self._shown = max(self._shown, number)
                self._change.notify_all()
                self._change.wait_for(lambda: number not in self._waiting, timeout=1)  # what was there before is back

    def _finish(self) -> None:
        with self._io:
            try:
                if self._lit:
                    self._output.clear()
                self._output.close()
            except PanelError as e:
                log.warning("%s", e)
        with self._change:
            self._lit, self._frame = False, None
            self._change.notify_all()
