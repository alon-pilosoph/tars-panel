"""A matrix running WLED (kno.wled.ge), over DDP: UDP, no answers, so a panel that's off or unplugged can't be told
from one that's showing. WLED goes back to its own effects a few seconds after the last frame, so stills are sent again
every second."""

import socket
import struct

import numpy as np

from ..errors import PanelError
from ..tank.palette import Frame, N
from .base import Output


class Wled(Output):
    PORT = 4048
    refresh = 1.0
    _MOST = 1440  # bytes of pixels a packet: whole pixels, and within an Ethernet frame

    def __init__(self, host: str, port: int = PORT, size: tuple[int, int] = (N, N)):
        self.host, self.port, self.size = host, port, size
        self._socket: socket.socket | None = None
        self._sequence = 0

    def show(self, frame: Frame) -> None:
        self._send(self.fitted(frame))

    def keep(self, frame: Frame) -> None:
        self.show(frame)

    def clear(self) -> None:
        w, h = self.size
        self._send(np.zeros((h, w, 3), np.uint8))

    def close(self) -> None:
        if self._socket:
            self._socket.close()
            self._socket = None

    def _send(self, pixels: Frame) -> None:
        data = pixels.tobytes()
        self._sequence = self._sequence % 15 + 1
        try:
            if not self._socket:
                family, kind, proto, _, address = socket.getaddrinfo(self.host, self.port, type=socket.SOCK_DGRAM)[0]
                self._socket = socket.socket(family, kind, proto)
                self._socket.connect(address)
            for at in range(0, len(data), self._MOST):
                part = data[at : at + self._MOST]
                last = at + self._MOST >= len(data)
                # Version 1, "show it now" on the last; 8-bit RGB; the default display; where it goes, and how much.
                header = struct.pack(">BBBBIH", 0x40 | last, self._sequence, 0x0B, 1, at, len(part))
                self._socket.send(header + part)
        except OSError as e:
            self.close()
            raise PanelError(f"the WLED matrix at {self.host} can't be reached ({e.strerror or e})") from None
