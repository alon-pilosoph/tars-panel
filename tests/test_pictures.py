import io
import random

import numpy as np
import pytest
from PIL import Image

from tars_panel import PictureError, pictures

ART = np.random.default_rng(1).choice(
    np.array([[250, 60, 40], [40, 200, 90], [240, 240, 250], [60, 80, 240]]), (64, 64)
)
ART = ART.astype(np.uint8)


def png(a) -> bytes:
    out = io.BytesIO()
    Image.fromarray(np.asarray(a, np.uint8)).save(out, "PNG")
    return out.getvalue()


def test_a_frame_is_shown_as_it_is():
    frame = np.arange(64 * 64 * 3).reshape(64, 64, 3) % 256
    assert np.array_equal(pictures.picture(frame), frame)
    assert np.array_equal(pictures.picture(png(ART)), ART)


def test_a_models_pixel_art_is_read_on_its_own_grid():
    """1024 across, its cells drifting a pixel or two and its edges blurred, as a model draws it."""
    rng = random.Random(2)
    lines = [0, *(round(k * 16 + rng.uniform(-2, 2)) for k in range(1, 64)), 1024]
    widths = np.diff(lines)
    big = Image.fromarray(ART.repeat(widths, 0).repeat(widths, 1)).resize((1000, 1000), Image.Resampling.BILINEAR)
    read = pictures.pixel_art(big.resize((1024, 1024), Image.Resampling.BILINEAR))
    assert (np.abs(read.astype(int) - ART).max(-1) < 30).mean() > 0.97


def test_a_photo():
    y, x = np.mgrid[:300, :400]
    photo = np.stack([x / 400 * 120 + 60, y / 300 * 90 + 50, 90 + 0 * x], -1)
    frame = pictures.photo(png(photo))
    assert frame.shape == (64, 64, 3) and frame.max() > 200  # its brightness stretched
    assert np.array_equal(pictures.picture(png(photo), "photo"), frame)
    assert np.array_equal(pictures.picture(png(photo)), frame)  # no grid in it: taken for the photo it is


def test_dark_colours_light_up_and_black_stays_off():
    a = np.zeros((64, 64, 3), np.uint8)
    a[0, 0], a[0, 1] = (12, 6, 0), (5, 5, 5)
    lifted = pictures.lift(a)
    assert lifted[0, 0].tolist() == [34, 17, 0] and not lifted[0, 1].any()


def test_see_through_is_off_and_sideways_is_turned():
    clear = Image.new("RGBA", (8, 8), (255, 0, 0, 0))
    assert not pictures.picture(clear).any()
    sideways = Image.new("RGB", (64, 64))
    sideways.paste((255, 255, 255), (0, 0, 64, 32))  # white on top, stored for turning a quarter clockwise
    out = io.BytesIO()
    exif = Image.Exif()
    exif[0x0112] = 6
    sideways.save(out, "PNG", exif=exif)
    frame = pictures.picture(out.getvalue())
    assert frame[:, 40:].all() and not frame[:, :24].any()


@pytest.mark.parametrize("bad", [b"not a picture", b"", np.zeros((10, 10)), np.zeros((4, 4, 4))])
def test_not_a_picture(bad):
    with pytest.raises(PictureError):
        pictures.picture(bad)


def test_no_such_file(tmp_path):
    with pytest.raises(PictureError, match="no file"):
        pictures.picture(tmp_path / "nothing.png")


def test_previews():
    image = Image.open(io.BytesIO(pictures.preview(ART, cell=4)))
    assert image.size == (256, 256)
    dim = np.asarray(Image.open(io.BytesIO(pictures.preview(ART, cell=4, brightness=20)))).mean()
    assert dim < np.asarray(image).mean() / 1.5
    assert np.array_equal(np.asarray(Image.open(io.BytesIO(pictures.png(ART)))), ART)
