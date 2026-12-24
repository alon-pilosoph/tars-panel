import numpy as np
import pytest
from conftest import KEY
from PIL import Image

from tars_panel import HABITATS, fonts, server
from tars_panel.cli import main


@pytest.fixture
def panel(esp32, monkeypatch):
    monkeypatch.setenv("TARS_PANEL", esp32.url)
    monkeypatch.setenv("TARS_PANEL_KEY", KEY)
    yield esp32
    server.Remote(esp32.url, KEY).stop()


def test_by_hand(panel, capsys, tmp_path):
    def said(*args):
        assert main(args) == 0
        return capsys.readouterr().out

    assert said("tank", "koi", "pond", "--seed", "7").startswith("koi pond: koi, koi, koi, koi")
    assert "seed 7" in said("feed")
    out = said("words", "Dinner", "time", "--font", "jersey", "--color", "orange", "--minutes", "2")
    assert out.startswith("Dinner time (the fish tank is on under it: koi pond)\nuntil ")
    file = tmp_path / "red.png"
    Image.new("RGB", (64, 64), "red").save(file)
    assert "until" not in said("picture", str(file), "--minutes", "0")
    assert (panel.frame == (255, 0, 0)).all()
    assert said("off") == "dark\n" == said("status")


def test_lists(capsys):
    assert main(["places"]) == main(["fonts"]) == 0
    out = capsys.readouterr().out
    assert all(name in out for name in [*HABITATS, *fonts()])


def test_gif(tmp_path):
    file = tmp_path / "tank.gif"
    assert main(["gif", str(file), "lava", "--seconds", "1", "--fps", "5"]) == 0
    with Image.open(file) as image:
        assert image.n_frames == 5 and image.size == (384, 384)


@pytest.mark.parametrize(
    ("args", "why"),
    [
        (["tank"], "which panel"),
        (["--panel", "http://x", "off"], "isn't a panel"),
        (["--panel", "wled://127.0.0.1", "words", "hi", "--font", "nope"], "no font called"),
        (["--panel", "wled://127.0.0.1", "picture", "nothing.png"], "no file"),
        (["--panel", "wled://127.0.0.1", "draw", "a", "fox"], "needs a key"),
    ],
)
def test_says_what_went_wrong(args, why, capsys):
    assert main(args) == 1
    err = capsys.readouterr().err
    assert why in err and "Traceback" not in err


def test_the_canvas_is_square(panel):
    main(["tank", "reef"])
    assert panel.frame.shape == (64, 64, 3) and panel.frame.dtype == np.uint8
