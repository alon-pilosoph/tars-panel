"""A panel on an ESP32 running this repo's firmware, over Wi-Fi (docs/protocol.md)."""

import contextlib
import hashlib
import hmac
import socket
from typing import BinaryIO

from ..errors import PanelError
from ..tank.palette import Frame
from .base import Output


class Esp32Panel(Output):
    """Holds one connection while frames flow: the panel takes one at a time."""

    PORT = 8790

    def __init__(self, host: str, key: str, port: int = PORT, size: tuple[int, int] = (64, 64), timeout: float = 5):
        self.host, self.port, self.size, self.timeout = host, port, size, timeout
        self._key = key.encode()
        self._link: tuple[socket.socket, BinaryIO] | None = None

    def show(self, frame: Frame) -> None:
        self._must(b"frame\n" + self.fitted(frame).tobytes(), "shown")

    def clear(self) -> None:
        self._must(b"clear\n", "cleared")

    def keep(self, frame: Frame) -> None:
        said = self._ask(b"keep\n")
        if said != "kept":
            raise PanelError(f"the panel said {said or 'nothing'}")

    def brightness(self) -> int | None:
        said = self._ask(b"state\n")
        try:
            word, value = said.split()
            if word == "state":
                return max(0, min(255, int(value)))
        except ValueError:
            pass
        if said.startswith("failed unknown"):  # firmware too old to say
            return None
        raise PanelError(f"the panel said {said or 'nothing'}")

    def rest(self) -> None:
        if self._link:
            sock, stream = self._link
            self._link = None
            for part in (stream, sock):
                with contextlib.suppress(OSError):
                    part.close()

    def _must(self, command: bytes, done: str) -> None:
        said = self._ask(command)
        if said != done:
            raise PanelError(f"the panel said {said or 'nothing'}")

    def _ask(self, command: bytes) -> str:
        """The panel's one-line answer. A link that had gone stale (the panel restarted) is made again, once."""
        fresh = self._link is None
        try:
            return self._say(command)
        except OSError as e:
            self.rest()
            if not fresh:
                with contextlib.suppress(OSError):
                    return self._say(command)
                self.rest()
            raise PanelError(f"the panel at {self.host} didn't answer ({e.strerror or e})") from None
        except PanelError:
            self.rest()
            raise

    def _say(self, command: bytes) -> str:
        _, stream = self._link = self._link or self._connect()
        stream.write(command)
        stream.flush()
        line = stream.readline(200)
        if not line.endswith(b"\n"):
            raise OSError("it hung up")
        return line.decode(errors="replace").strip()

    def _connect(self) -> tuple[socket.socket, BinaryIO]:
        """It says "tars-panel 1 <nonce>"; the answer is an HMAC of the nonce under the key both have."""
        sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            stream = sock.makefile("rwb")
            hello = stream.readline(200).split()
            if len(hello) != 3 or hello[0] != b"tars-panel":
                raise PanelError(f"{self.host} isn't a panel")
            if hello[1] != b"1":
                raise PanelError(f"the panel at {self.host} speaks a newer protocol: update tars-panel")
            proof = hmac.new(self._key, hello[2], hashlib.sha256).hexdigest()
            stream.write(b"auth " + proof.encode() + b"\n")
            stream.flush()
            if stream.readline(200).strip() != b"ok":
                raise PanelError("the panel didn't take the key: it must be the PANEL_KEY in its firmware's secrets.h")
        except BaseException:
            sock.close()
            raise
        return sock, stream  # type: ignore[return-value]
