import threading
import time

import numpy as np
import pytest
from conftest import until

from tars_panel import Panel, PanelError
from tars_panel.player import Player

RED, BLUE = (np.full((64, 64, 3), c, np.uint8) for c in ((255, 0, 0), (0, 0, 255)))


@pytest.fixture
def player(output):
    player = Player(output)
    yield player
    player.close()


def test_a_still(player, output):
    status = player.still(RED, what="red")
    assert np.array_equal(output.shown[-1], RED)  # already up when it returns
    assert (status.showing, status.what, status.until) == ("still", "red", None)
    time.sleep(0.1)
    assert len(output.shown) == 1  # sent once, and the connection let go
    assert output.rested


def test_the_tank_swims(player, output):
    status = player.tank("koi pond", seed=4)
    assert status.showing == "tank" and status.tank == "koi pond" and "koi" in status.cast and status.seed == 4
    until(lambda: len(output.shown) > 8)
    assert len({f.tobytes() for f in output.shown}) > 5


def test_a_still_goes_over_the_fish_and_they_come_back(player, output):
    player.tank("reef")
    status = player.still(RED, seconds=0.3, what="red")
    assert status.showing == "still" and status.tank == "reef" and status.until > time.time()
    assert np.array_equal(player.frame(), RED)
    until(lambda: player.status().showing == "tank")
    many = len(output.shown)
    until(lambda: len(output.shown) > many + 2)
    assert not np.array_equal(output.shown[-1], RED)


def test_dark_when_its_time_is_up(player, output):
    player.still(RED, seconds=0.1)
    until(lambda: output.cleared == 1)
    assert player.status().showing is None and not player.frame().any() and player.idle


def test_the_tank_for_a_while(player, output):
    player.tank("deep", seconds=0.3)
    until(lambda: output.cleared == 1)
    assert player.status().tank is None


def test_off_and_back_to_the_fish(player, output):
    player.tank("reef")
    player.still(RED)
    assert player.off(still_only=True).showing == "tank"
    assert player.off().showing is None
    assert output.cleared == 1


def test_feeding(player):
    with pytest.raises(PanelError, match="no fish to feed"):
        player.feed()
    player.tank("tank")
    player.feed()
    assert player._fish.tank.food


def test_a_still_is_told_to_stay(player, output):
    output.refresh = 0.05
    player.still(RED)
    until(lambda: output.kept >= 3)
    assert len(output.shown) == 1


def test_its_frame_is_its_own(player, output):
    """A drawing goes on in the same array once it's been handed over."""
    canvas = RED.copy()
    player.still(canvas)
    canvas[:] = 0
    assert np.array_equal(player.frame(), RED)


def test_a_panel_that_isnt_there(player, output):
    output.broken = True
    with pytest.raises(PanelError, match="unplugged"):
        player.still(RED)
    assert player.status().showing is None
    with pytest.raises(PanelError, match="unplugged"):
        player.tank("reef")
    output.broken = False
    player.still(BLUE)
    assert player.status().error == ""


def test_what_was_up_stays_when_the_next_fails(player, output, monkeypatch):
    monkeypatch.setattr("tars_panel.player.RETRY", 0.05)
    player.tank("reef", seed=9)
    output.broken = True
    with pytest.raises(PanelError):
        player.still(RED)
    assert player.status().seed == 9
    until(lambda: "unplugged" in player.status().error)
    output.broken = False
    until(lambda: player.status().error == "")
    many = len(output.shown)
    until(lambda: len(output.shown) > many + 2)  # the same fish, swimming again by themselves


def test_turned_off_at_the_panel_the_fish_wait(player, output, monkeypatch):
    """A frame would light it again."""
    monkeypatch.setattr("tars_panel.player.WATCH", 0.05)
    player.tank("reef")
    output.level = 0
    until(lambda: (n := len(output.shown)) and (time.sleep(0.25) or len(output.shown) == n))
    output.level = 40
    many = len(output.shown)
    until(lambda: len(output.shown) > many + 2)
    output.level = 0
    player.tank("deep")  # asked for, so it's to be seen
    assert player.status().tank == "deep"


def test_many_at_once_the_last_wins(player, output):
    errors = []

    def ask(i):
        try:
            for _ in range(5):
                player.still(np.full((64, 64, 3), i, np.uint8), what=str(i))
        except (PanelError, ValueError) as e:
            errors.append(e)

    threads = [threading.Thread(target=ask, args=(i,)) for i in range(1, 9)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert not errors
    player.still(RED, what="last")
    assert np.array_equal(output.shown[-1], RED) and player.status().what == "last"


@pytest.mark.parametrize("seconds", [0, -1])
def test_no_time_at_all(player, seconds):
    with pytest.raises(ValueError):
        player.still(RED, seconds)


def test_closing_darkens_it(output):
    player = Player(output)
    player.still(RED)
    player.close()
    assert output.cleared == 1 and output.closed
    with pytest.raises(PanelError, match="closed"):
        player.still(RED)


# As a program uses it


def test_panel(output):
    with Panel(output) as panel:
        panel.words("Hi", colours=["red"])
        assert panel.status().what == "Hi" and panel.status().until
        panel.picture(BLUE, minutes=None, name="blue")
        assert np.array_equal(panel.frame(), BLUE) and panel.status().until is None
        with panel.live() as canvas:
            canvas.show(RED)
            canvas.show(BLUE)
        assert panel.status().what == "a drawing"
        assert panel.brightness() == 40
        assert panel.back_to_tank().showing is None
        assert panel.tank("lava").tank == "lava"
        panel.feed()
        assert panel.off().showing is None
    assert output.closed


def test_which_panel():
    with pytest.raises(ValueError, match="which panel"):
        Panel()
