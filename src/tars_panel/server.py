"""The player in a process of its own, so several programs can share one panel: whoever asks first starts it, it ends by
itself a while after there's nothing left to show, and it darkens the panel on its way out.

They talk over a Unix socket only this user can open. Each message is a line of JSON, then, if it says "bytes", that
many of them: a frame."""

import contextlib
import fcntl
import hashlib
import json
import logging
import os
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from .errors import PanelError
from .outputs import open_output
from .player import Player
from .tank.palette import Frame

log = logging.getLogger(__name__)

PROTOCOL = 1  # a server speaking another is asked to go, and a new one started
LINGER = 30.0  # seconds with nothing to show and nobody asking until it ends
START = 30.0  # how long a new one may take to be ready
_FRAME = 64 * 64 * 3
_LONGEST = 103  # bytes in a socket's path, on macOS; Linux has a few more
_ASKS = ("tank", "still", "feed", "off", "status", "frame", "brightness")


# Both ends


class Stream(Protocol):
    def read(self, size: int, /) -> bytes: ...
    def readline(self, size: int, /) -> bytes: ...
    def write(self, data: bytes, /) -> int: ...
    def flush(self) -> None: ...
    def close(self) -> None: ...


def _send(stream: Stream, message: dict[str, Any], payload: bytes = b"") -> None:
    if payload:
        message = message | {"bytes": len(payload)}
    stream.write(json.dumps(message).encode() + b"\n" + payload)
    stream.flush()


def _receive(stream: Stream) -> tuple[dict[str, Any], bytes]:
    line = stream.readline(65536)
    if not line.endswith(b"\n"):
        raise EOFError
    message = json.loads(line)
    size = message.pop("bytes", 0)
    if not isinstance(size, int) or not 0 <= size <= _FRAME:
        raise ValueError("that's not a frame")
    payload = stream.read(size) if size else b""
    if len(payload) != size:
        raise EOFError
    return message, payload


def _folder(inside: Path | None = None) -> Path:
    """Where the sockets are: a folder only this user can look into."""
    # The same one for a service and a login shell, which may not agree on XDG_RUNTIME_DIR or /tmp.
    runtime = Path(f"/run/user/{os.getuid()}")
    base = runtime if os.access(runtime, os.W_OK) else Path(tempfile.gettempdir())
    folder = inside / "tars-panel" if inside else base / f"tars-panel-{os.getuid()}"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    found = folder.lstat()
    if not stat.S_ISDIR(found.st_mode) or found.st_uid != os.getuid() or found.st_mode & 0o077:
        raise PanelError(f"{folder} isn't a folder of this user's alone: remove it")
    return folder


def _address(url: str, key: str | None, folder: Path | None = None) -> Path:
    """One server a panel (and key: a wrong one mustn't get in the way of the right one)."""
    path = _folder(folder) / (hashlib.sha256(f"{url}\n{key or ''}".encode()).hexdigest()[:16] + ".sock")
    if len(os.fsencode(path)) > _LONGEST:
        raise ValueError(f"{path.parent} is too long a path for a socket: a shorter folder, please")
    return path


# Asking


class Remote:
    """A Player in another process, asked the same way. Starts it when it isn't there."""

    def __init__(self, url: str, key: str | None = None, folder: Path | None = None):
        open_output(url, key)  # says now if it means nothing
        self._url, self._key, self._folder = url, key, folder
        self._path = _address(url, key, folder)

    def ask(self, what: str, payload: bytes = b"", /, **args: Any) -> tuple[Any, bytes]:
        """The answer, and the frame with it if there is one. Raises what the player raised."""
        for attempt in range(3):
            stream = self._connect()
            with contextlib.closing(stream):
                try:
                    _send(stream, {"ask": what, "args": args}, payload)
                    answer, frame = _receive(stream)
                except (OSError, EOFError, ValueError):
                    if attempt == 2:  # it was ending just as it was asked, and the next one too
                        break
                    continue
            if "error" in answer:
                raise {"ValueError": ValueError}.get(answer.get("kind", ""), PanelError)(answer["error"])
            return answer.get("answer"), frame
        raise PanelError("the panel's process keeps ending: run `tars-panel serve` to see why")

    def running(self) -> bool:
        try:
            self._open().close()
        except (OSError, EOFError, ValueError):
            return False
        return True

    def stop(self) -> None:
        """The server ends, darkening the panel."""
        with contextlib.suppress(OSError, EOFError, ValueError), contextlib.closing(self._open()) as stream:
            _send(stream, {"ask": "stop", "args": {}})
            _receive(stream)

    def _open(self) -> Stream:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(60)
            s.connect(str(self._path))
            stream = s.makefile("rwb")
        try:
            hello, _ = _receive(stream)
            if hello.get("protocol") != PROTOCOL:
                _send(stream, {"ask": "stop", "args": {}})
                raise ValueError("an older tars-panel")
        except BaseException:
            stream.close()
            raise
        return stream

    def _connect(self) -> Stream:
        deadline = time.monotonic() + START
        while True:
            try:
                return self._open()
            except (OSError, EOFError, ValueError):
                self._start()
            if time.monotonic() > deadline:
                raise PanelError("the panel's process didn't start: run `tars-panel serve` to see why")

    def _start(self) -> None:
        """A server, unless someone else is just starting one."""
        command = [sys.executable, "-m", "tars_panel.server"]
        process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True, close_fds=True
        )
        assert process.stdin and process.stdout
        # The key goes in through a pipe: other users can read a command line.
        with contextlib.suppress(BrokenPipeError):
            wanted = {"url": self._url, "key": self._key, "folder": str(self._folder) if self._folder else None}
            process.stdin.write(json.dumps(wanted).encode() + b"\n")
            process.stdin.close()
        said = process.stdout.readline().decode(errors="replace").strip()
        process.stdout.close()
        threading.Thread(target=process.wait, daemon=True).start()  # no zombie when it ends
        if said not in ("ready", "taken"):
            raise PanelError(f"the panel's process didn't start: {said or 'it said nothing'}")
        if said == "taken":
            time.sleep(0.1)


# Answering


class Server:
    def __init__(self, player: Player, path: Path, linger: float = LINGER):
        self._player, self._path, self._linger = player, path, linger
        self._ended = threading.Event()
        self._heard = time.monotonic()
        self._listener = socket.socket(socket.AF_UNIX)
        path.unlink(missing_ok=True)  # the lock says nobody's using it
        self._listener.bind(str(path))
        self._listener.listen(16)
        self._listener.settimeout(0.5)

    def run(self) -> None:
        """Until it's told to stop, or there's been nothing to do for a while."""
        try:
            while not self._ended.is_set():
                try:
                    client, _ = self._listener.accept()
                except TimeoutError:
                    if self._player.idle and time.monotonic() - self._heard > self._linger:
                        break
                    continue
                self._heard = time.monotonic()
                threading.Thread(target=self._serve, args=(client,), daemon=True).start()
        finally:
            self._path.unlink(missing_ok=True)
            self._listener.close()
            self._player.close()

    def stop(self) -> None:
        self._ended.set()

    def _serve(self, client: socket.socket) -> None:
        client.settimeout(60)
        with client, client.makefile("rwb") as stream, contextlib.suppress(OSError, EOFError, ValueError):
            _send(stream, {"protocol": PROTOCOL})
            while not self._ended.is_set():
                message, payload = _receive(stream)
                self._heard = time.monotonic()
                if message.get("ask") == "stop":
                    self.stop()
                    _send(stream, {"answer": None})
                    return
                try:
                    answer, frame = self._answer(message.get("ask", ""), message.get("args") or {}, payload)
                except (PanelError, ValueError, TypeError) as e:
                    kind = "PanelError" if isinstance(e, PanelError) else "ValueError"
                    _send(stream, {"error": str(e), "kind": kind})
                    continue
                _send(stream, {"answer": answer}, b"" if frame is None else frame.tobytes())

    def _answer(self, ask: str, args: dict[str, Any], payload: bytes) -> tuple[Any, Frame | None]:
        if ask not in _ASKS:
            raise ValueError(f"there's nothing called {ask!r}")
        if ask == "frame":
            return None, self._player.frame()
        if ask == "brightness":
            return self._player.brightness(), None
        if ask == "still":
            if len(payload) != _FRAME:
                raise ValueError("a still needs its frame")
            frame = np.frombuffer(payload, np.uint8).reshape(64, 64, 3)
            return self._player.still(frame, **args).as_dict(), None
        return getattr(self._player, ask)(**args).as_dict(), None


def serve(url: str, key: str | None, ready: Any = None, linger: float = LINGER, folder: Path | None = None) -> bool:
    """Owns the panel until it's done. False, at once, when another process has it."""
    path = _address(url, key, folder)
    with open(path.with_suffix(".lock"), "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        server = Server(Player(open_output(url, key)), path, linger)
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: server.stop())
        if ready:
            ready()
        server.run()
    return True


def main() -> None:
    """Started by Remote: what to show on comes in on stdin, and "ready" goes out once it can be asked."""
    logging.basicConfig(level=logging.INFO, format="tars-panel: %(message)s")

    def say(line: str) -> None:
        print(line, flush=True)
        # Nothing more goes there: whoever started it stops listening.
        os.dup2(os.open(os.devnull, os.O_WRONLY), 1)

    try:
        wanted = json.loads(sys.stdin.readline())
        if hasattr(os, "nice"):
            os.nice(5)  # whatever else this machine does comes first
        folder = Path(wanted["folder"]) if wanted["folder"] else None
        if not serve(wanted["url"], wanted["key"], lambda: say("ready"), folder=folder):
            say("taken")
    except (PanelError, ValueError, OSError) as e:
        say(str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
