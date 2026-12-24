"""Panels that aren't there: one that remembers what it's shown, and one that speaks the firmware's protocol."""

import contextlib
import hashlib
import hmac
import socket
import threading
import time

import numpy as np
import pytest

from tars_panel.errors import PanelError
from tars_panel.outputs import Output

KEY = "a long random string"


class FakeOutput(Output):
    def __init__(self):
        self.shown: list[np.ndarray] = []
        self.kept = self.cleared = self.rested = 0
        self.broken = False
        self.level: int | None = 40
        self.closed = False

    def _works(self):
        if self.broken:
            raise PanelError("it's unplugged")

    def show(self, frame):
        self._works()
        self.shown.append(frame.copy())

    def clear(self):
        self._works()
        self.cleared += 1

    def keep(self, frame):
        self._works()
        self.kept += 1

    def brightness(self):
        self._works()
        return self.level

    def rest(self):
        self.rested += 1

    def close(self):
        self.closed = True


class FakeEsp32:
    """The firmware, as far as anyone on the network can tell: one connection at a time, HMAC first."""

    def __init__(self, key: str = KEY):
        self.key, self.frame, self.log, self.level = key, None, [], 40
        self.connections = 0
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.port = self._listener.getsockname()[1]
        self._client: socket.socket | None = None
        threading.Thread(target=self._run, daemon=True).start()

    @property
    def url(self) -> str:
        return f"tcp://127.0.0.1:{self.port}"

    def restart(self) -> None:
        """Drops whoever's connected, as a power cut does."""
        if self._client:
            self._client.shutdown(socket.SHUT_RDWR)

    def close(self) -> None:
        with contextlib.suppress(OSError):
            self._listener.shutdown(socket.SHUT_RDWR)  # on Linux, closing it leaves the thread accepting one more
        self._listener.close()
        with contextlib.suppress(OSError):
            self.restart()

    def _run(self):
        while True:
            try:
                self._client, _ = self._listener.accept()
            except OSError:
                return
            self.connections += 1
            try:
                with self._client, self._client.makefile("rwb") as f:
                    self._talk(f)
            except OSError:
                pass

    def _talk(self, f):
        def say(line: str):
            f.write(line.encode() + b"\n")
            f.flush()

        nonce = "00112233445566778899aabbccddeeff"
        say(f"tars-panel 1 {nonce}")
        proof = hmac.new(self.key.encode(), nonce.encode(), hashlib.sha256).hexdigest()
        if f.readline().strip().decode() != f"auth {proof}":
            return say("failed auth")
        say("ok")
        while line := f.readline():
            command = line.strip().decode()
            self.log.append(command)
            if command == "frame":
                self.frame = np.frombuffer(f.read(64 * 64 * 3), np.uint8).reshape(64, 64, 3)
                say("shown")
            elif command == "clear":
                self.frame = None
                say("cleared")
            elif command == "keep":
                say("kept")
            elif command == "state":
                say(f"state {self.level}")
            else:
                say(f"failed unknown {command}")
        return None


def until(true, seconds: float = 5.0) -> None:
    """Waits for something another thread is doing."""
    deadline = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < deadline, "it never happened"
        time.sleep(0.01)


@pytest.fixture
def output():
    return FakeOutput()


@pytest.fixture
def esp32():
    panel = FakeEsp32()
    yield panel
    panel.close()


@pytest.fixture(autouse=True)
def no_real_panel(monkeypatch):
    """Whatever's set on the machine the tests run on, they don't touch it."""
    for name in ("TARS_PANEL", "TARS_PANEL_KEY", "RETRO_DIFFUSION_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
