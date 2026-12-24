"""One panel, several processes."""

import os
import signal
import socket
import subprocess
import sys
import threading
import time

import numpy as np
import pytest
from conftest import KEY, until

from tars_panel import Panel, PanelError, server

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="no Unix sockets")
RED = np.full((64, 64, 3), (255, 0, 0), np.uint8)


@pytest.fixture
def shared(esp32, tmp_path_factory, monkeypatch):
    """The panel, through a server of its own that's gone after."""
    yield Panel(esp32.url, KEY)
    server.Remote(esp32.url, KEY).stop()


def test_shared(shared, esp32):
    status = shared.tank("koi pond", seed=2)
    assert status.tank == "koi pond" and isinstance(status.cast, tuple)
    until(lambda: esp32.log.count("frame") > 5)
    other = Panel(esp32.url, KEY)  # another program, as far as the server knows
    other.words("Hi", colours=["red"])
    assert shared.status().what == "Hi" and shared.status().tank == "koi pond"
    assert np.array_equal(shared.frame(), esp32.frame)
    assert shared.brightness() == 40
    other.back_to_tank()
    assert shared.status().showing == "tank"
    shared.off()
    assert esp32.frame is None


def test_another_process(shared, esp32):
    shared.tank("reef")
    code = "from tars_panel import Panel; Panel().words('Hello')"
    env = os.environ | {"TARS_PANEL": esp32.url, "TARS_PANEL_KEY": KEY}
    subprocess.run([sys.executable, "-c", code], env=env, check=True, timeout=30)
    assert shared.status().what == "Hello"  # still up, though who wrote it has gone
    assert esp32.connections <= 3  # one server had the panel all along


def test_all_starting_it_at_once(shared, esp32):
    errors = []

    def ask():
        try:
            Panel(esp32.url, KEY).picture(RED)
        except (PanelError, ValueError, OSError) as e:
            errors.append(e)

    threads = [threading.Thread(target=ask) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(40)
    assert not errors and np.array_equal(esp32.frame, RED)


def test_errors_come_through(shared, esp32):
    with pytest.raises(PanelError, match="no fish to feed"):
        shared.feed()
    with pytest.raises(ValueError, match="no place called 'bath'"):
        shared.tank("bath")
    with pytest.raises(PanelError, match="didn't take the key"):
        Panel(esp32.url, "wrong").picture(RED)
    server.Remote(esp32.url, "wrong").stop()


def test_killed_it_leaves_the_panel_dark(shared, esp32):
    shared.picture(RED)
    found = subprocess.run(
        ["pgrep", "-f", "tars_panel.server"], capture_output=True, text=True, check=False
    ).stdout.split()
    path = server._address(esp32.url, KEY)
    for pid in map(int, found):
        os.kill(pid, signal.SIGTERM)
    until(lambda: esp32.frame is None and not path.exists(), 10)
    shared.picture(RED)  # and the next to ask starts another
    assert np.array_equal(esp32.frame, RED)


def test_crashed_its_socket_is_in_nobodys_way(shared, esp32):
    path = server._address(esp32.url, KEY)
    with socket.socket(socket.AF_UNIX) as left_behind:
        left_behind.bind(str(path))
    shared.picture(RED)
    assert np.array_equal(esp32.frame, RED)


def test_it_ends_by_itself(esp32):
    path = server._address(esp32.url, KEY)
    ready = threading.Event()
    done = []

    def run():
        done.append(serve_quietly(esp32.url, ready))

    threading.Thread(target=run, daemon=True).start()
    assert ready.wait(5)
    panel = Panel(esp32.url, KEY)
    panel.picture(RED)
    time.sleep(1.2)
    assert not done  # there's something up
    panel.off()
    until(lambda: done, 5)
    assert done == [True] and not path.exists()


def serve_quietly(url, ready):
    """serve, on a thread, where signals can't be handled."""
    real, signal.signal = signal.signal, lambda *_: None
    try:
        return server.serve(url, KEY, ready.set, linger=0.5)
    finally:
        signal.signal = real


def test_nothing_is_started_to_say_theres_nothing(shared, esp32):
    assert shared.status().showing is None and not shared.frame().any()
    with pytest.raises(PanelError, match="no fish to feed"):
        shared.feed()
    assert not server.Remote(esp32.url, KEY).running() and esp32.connections == 0


def test_one_owner(shared, esp32):
    shared.off()
    assert server.serve(esp32.url, KEY) is False


def test_a_folder_of_their_own(esp32, monkeypatch):
    """Two services with no temporary folder in common still share one server."""
    import tempfile

    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        first = Panel(esp32.url, KEY, folder=folder)
        first.picture(RED)
        code = f"from tars_panel import Panel; print(Panel(folder={folder!r}).status().what)"
        env = os.environ | {"TARS_PANEL": esp32.url, "TARS_PANEL_KEY": KEY, "TMPDIR": "/nowhere"}
        said = subprocess.run(
            [sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=30, check=True
        )
        assert said.stdout.strip() == "a picture" and esp32.connections <= 2
        server.Remote(esp32.url, KEY, server.Path(folder)).stop()
        until(lambda: not list(server.Path(folder).glob("tars-panel/*.sock")))


def test_too_long_a_folder(esp32, tmp_path):
    with pytest.raises(ValueError, match="too long a path"):
        Panel(esp32.url, KEY, folder=tmp_path / ("x" * 100))


def test_only_this_user(shared):
    shared.off()
    folder = server._folder()
    assert folder.stat().st_mode & 0o077 == 0


def test_the_key_isnt_on_the_command_line(shared):
    shared.off()
    listed = subprocess.run(["ps", "-axo", "command"], capture_output=True, text=True, check=False).stdout
    assert "tars_panel.server" in listed and KEY not in listed
