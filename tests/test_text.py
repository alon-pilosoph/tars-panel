import numpy as np
import pytest

from tars_panel import TextError, fonts, text


def test_every_font_writes():
    assert len(fonts()) == 29
    for font in fonts():
        frame = text.words("Hi 5!", font, ["white"])
        lit = frame.any(-1)
        ys, xs = np.nonzero(lit)
        assert lit.any() and not lit[0].any() and not lit[:, 0].any(), font
        assert abs((ys.min() + ys.max()) / 2 - 31.5) <= 1 and abs((xs.min() + xs.max()) / 2 - 31.5) <= 1, (
            font
        )  # centred


def test_every_font_has_every_letter_it_needs():
    for font in fonts():
        for variant in text._variants(font):
            missing = [c for c in map(chr, range(33, 127)) if c not in variant["glyphs"]]
            # Some have no lowercase of their own shape, but all have something for each.
            assert "?" in variant["glyphs"] and len(missing) <= 3, (font, missing)


def test_the_biggest_size_that_fits():
    assert text.words("Hi", "Ark Pixel").any(-1).sum() > text.words("Hi there everyone", "Ark Pixel").any(-1).sum() / 4
    assert text._layout("Hi", "Press Start 2P")[0]["scale"] == 2
    assert text._layout("Hello you", "Press Start 2P")[0]["scale"] == 1


def test_a_colour_a_line():
    frame = text.words("one\ntwo", "Ark Pixel", ["#ff0000", "blue"])
    colours = {tuple(int(v) for v in c) for c in frame[frame.any(-1)]}
    assert colours == {(255, 0, 0), (0, 0, 255)}


@pytest.mark.parametrize(
    ("name", "rgb"), [("warm amber", (255, 191, 0)), ("Sky Blue", (135, 206, 235)), ("#0f0", (0, 255, 0))]
)
def test_loose_colours(name, rgb):
    assert text._colour(name) == rgb


@pytest.mark.parametrize(
    ("words", "font", "colours", "why"),
    [
        ("  ", "Ark Pixel", ["red"], "nothing to write"),
        (
            "far too many words to ever fit on such a small panel " * 3,
            "Ark Pixel",
            ["red"],
            "too much to fit in Ark Pixel",
        ),
        ("hello", "wingdings", ["red"], "no font called 'wingdings'"),
        ("hello", "Ark Pixel", ["heliotropic mauve"], "isn't a colour"),
    ],
)
def test_why_not(words, font, colours, why):
    with pytest.raises(TextError, match=why):
        text.words(words, font, colours)


def test_letters_it_hasnt_got():
    assert np.array_equal(text.words("it’s…", "Creep"), text.words("it's...", "Creep"))
    assert text.words("שלום", "Ark Pixel").any()  # question marks, not a crash


def test_fits():
    assert text.fits("Hi", "Jersey") and not text.fits("Extraordinarily", "Jacquard 12")


@pytest.mark.parametrize(
    ("said", "font"),
    [
        ("press start 2p", "Press Start 2P"),
        ("PressStart2P", "Press Start 2P"),
        ("Jersey 10", "Jersey"),
        ("pixelify", "Pixelify Sans"),
        ("galmuri 9", "Galmuri"),
        ("Galmuri Bold", "Galmuri Bold"),
        ("silkscreen", "Silkscreen"),
    ],
)
def test_names_as_people_write_them(said, font):
    assert text.font_named(said) == font


def test_the_one_that_keeps_its_name_is_as_its_authors_made_it():
    import hashlib
    from importlib.resources import files

    data = (files("tars_panel") / "data" / "pressstart2p.ttf").read_bytes()
    assert hashlib.sha256(data).hexdigest() == "034c77f1f05ec89421e4a63f0e3a4ca1ecf852cc6d2bf611f126f275728e017d"
