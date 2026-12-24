import io
import socket
import struct
import sys
import types

import numpy as np
import pytest
from conftest import KEY, FakeEsp32

from tars_panel import PanelError
from tars_panel.outputs import Esp32Panel, RpiMatrix, Terminal, Wled, open_output

FRAME = np.random.default_rng(0).integers(0, 256, (64, 64, 3), dtype=np.uint8)


# URLs


def test_urls():
    esp32 = open_output("tcp://panel.local", "key")
    assert isinstance(esp32, Esp32Panel) and (esp32.host, esp32.port) == ("panel.local", 8790)
    wled = open_output("wled://192.0.2.10:1234?size=32x32")
    assert isinstance(wled, Wled) and (wled.port, wled.size) == (1234, (32, 32))
    rpi = open_output("rpi://?size=128x64&rows=64&cols=64&chain_length=2&hardware_mapping=adafruit-hat")
    assert isinstance(rpi, RpiMatrix) and rpi.size == (128, 64)
    assert isinstance(open_output("terminal://"), Terminal)


@pytest.mark.parametrize(
    ("url", "why"),
    [
        ("tcp://panel.local", "needs its key"),
        ("tcp://", "has no host"),
        ("http://panel", "isn't a panel"),
        ("wled://x?size=big", "WIDTHxHEIGHT"),
        ("wled://x?size=1x1", "out of range"),
        ("wled://x?colour=red", "takes no colour"),
        ("rpi://?speed=4", "takes no speed"),
        ("rpi://?gpio_slowdown=lots", "is a number"),
    ],
)
def test_urls_that_mean_nothing(url, why):
    with pytest.raises(ValueError, match=why):
        open_output(url, "key" if "no host" in why else None)


# Sizes


def test_other_sizes():
    wide = Wled("x", size=(128, 64)).fitted(FRAME)
    assert wide.shape == (64, 128, 3) and np.array_equal(wide[:, 32:96], FRAME) and not wide[:, :32].any()
    double = Wled("x", size=(128, 128)).fitted(FRAME)
    assert np.array_equal(double[::2, ::2], FRAME) and np.array_equal(double[1::2, 1::2], FRAME)
    assert Wled("x", size=(32, 32)).fitted(FRAME).shape == (32, 32, 3)


# The ESP32 firmware


def test_esp32(esp32):
    panel = Esp32Panel("127.0.0.1", KEY, esp32.port)
    panel.show(FRAME)
    assert np.array_equal(esp32.frame, FRAME)
    panel.keep(FRAME)
    assert panel.brightness() == 40
    panel.clear()
    assert esp32.frame is None and esp32.connections == 1
    panel.rest()
    panel.show(FRAME)
    assert esp32.connections == 2


def test_esp32_restarts(esp32):
    """Its first frame after a power cut goes through: the old connection is noticed, and made again."""
    panel = Esp32Panel("127.0.0.1", KEY, esp32.port)
    panel.show(FRAME)
    esp32.restart()
    panel.show(FRAME)
    assert esp32.connections == 2


def test_esp32_wrong_key(esp32):
    with pytest.raises(PanelError, match="didn't take the key"):
        Esp32Panel("127.0.0.1", "wrong", esp32.port).show(FRAME)


def test_esp32_gone(esp32):
    esp32.close()
    with pytest.raises(PanelError, match="didn't answer"):
        Esp32Panel("127.0.0.1", KEY, esp32.port, timeout=0.5).show(FRAME)


def test_something_else_on_the_port():
    with socket.create_server(("127.0.0.1", 0)) as listener:
        import threading

        def answer():
            client, _ = listener.accept()
            with client:
                client.sendall(b"HTTP/1.1 400 Bad Request\n")

        threading.Thread(target=answer, daemon=True).start()
        with pytest.raises(PanelError, match="isn't a panel"):
            Esp32Panel("127.0.0.1", KEY, listener.getsockname()[1]).show(FRAME)


def test_old_firmware_cant_say_how_bright_it_is():
    panel = FakeEsp32()
    output = Esp32Panel("127.0.0.1", KEY, panel.port)
    output._ask = lambda command: "failed unknown state"
    assert output.brightness() is None
    panel.close()


# WLED


def test_wled_speaks_ddp():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
        receiver.bind(("127.0.0.1", 0))
        receiver.settimeout(2)
        wled = Wled("127.0.0.1", receiver.getsockname()[1])
        wled.show(FRAME)
        got, last = bytearray(64 * 64 * 3), False
        while not last:
            packet = receiver.recv(2000)
            flags, sequence, kind, where, at, size = struct.unpack(">BBBBIH", packet[:10])
            assert flags & 0xC0 == 0x40 and sequence == 1 and kind == 0x0B and where == 1 and size == len(packet) - 10
            got[at : at + size] = packet[10:]
            last = bool(flags & 1)
        assert bytes(got) == FRAME.tobytes()
        wled.clear()
        assert not any(receiver.recv(2000)[10:])
        wled.close()


# A Raspberry Pi's pins


def test_rpi(monkeypatch):
    seen = {}

    class Matrix:
        brightness = 50

        def __init__(self, options):
            seen["options"] = vars(options)

        def CreateFrameCanvas(self):
            return types.SimpleNamespace(SetImage=lambda image: seen.update(image=np.asarray(image)))

        def SwapOnVSync(self, canvas):
            return canvas

        def Clear(self):
            seen["image"] = None

    fake = types.SimpleNamespace(RGBMatrix=Matrix, RGBMatrixOptions=types.SimpleNamespace)
    monkeypatch.setitem(sys.modules, "rgbmatrix", fake)
    panel = open_output("rpi://?gpio_slowdown=4&hardware_mapping=adafruit-hat")
    panel.show(FRAME)
    assert np.array_equal(seen["image"], FRAME)
    assert seen["options"] == {
        "drop_privileges": False,
        "rows": 64,
        "cols": 64,
        "gpio_slowdown": 4,
        "hardware_mapping": "adafruit-hat",
    }
    assert panel.brightness() == 128
    panel.close()
    assert seen["image"] is None


def test_rpi_without_the_library(monkeypatch):
    monkeypatch.setitem(sys.modules, "rgbmatrix", None)
    with pytest.raises(PanelError, match="isn't installed"):
        open_output("rpi://").show(FRAME)


# A terminal


def test_terminal():
    out = io.StringIO()
    terminal = Terminal(out)
    terminal.show(FRAME)
    first = out.getvalue()
    assert first.count("▀") == 64 * 32 and first.count("\n") == 32
    r, g, b = FRAME[0, 0]
    assert f"38;2;{r};{g};{b};" in first
    terminal.show(FRAME)
    terminal.clear()
    assert out.getvalue().endswith("\x1b[?25h")  # the cursor's back
