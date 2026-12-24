import hashlib
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from tars_panel.tank import HABITATS, SPECIES, Tank
from tars_panel.tank.palette import COLOURS
from tars_panel.tank.sprites import CREATURES, HEAD_ON, PROPS


def run(tank: Tank, seconds: float, fps: int = 20):
    for _ in range(round(seconds * fps)):
        tank.step(1 / fps)
        yield


@pytest.mark.parametrize("place", HABITATS)
def test_a_place_lives(place):
    """A minute in each, fed halfway: whole frames, everyone inside the glass, and never still."""
    tank = Tank(place, seed=3)
    seen = set()
    for i, _ in enumerate(run(tank, 60)):
        if i == 600:
            tank.feed()
        for f in tank.fish:
            assert -2 < f.x < 66 and -14 < f.y < 66, (f.name, f.x, f.y)
        if i % 40 == 0:
            frame = tank.frame()
            assert frame.shape == (64, 64, 3) and frame.dtype == np.uint8
            seen.add(frame.tobytes())
    assert len(seen) == 30
    assert not tank.food  # eaten, or sunk


def test_looks_as_it_was_approved():
    """Every place's first moments, against what was signed off by eye (tools/record_looks.py). A change here is a
    change to the art: look at it, then record it again."""
    looks = json.loads((Path(__file__).parent / "looks.json").read_text())
    assert set(looks) == set(HABITATS)
    for place, look in looks.items():
        tank = Tank(place, seed=1)
        assert tank.cast == look["cast"], place
        # In blocks: what moves goes through floating point, which another machine may round its own way.
        frame = tank.frame()
        small = frame.reshape(8, 8, 8, 8, 3).mean(axis=(1, 3))
        assert np.abs(small - np.array(look["blocks"])).max() < 3, place


def test_the_same_seed_is_the_same_tank():
    def film(seed):
        tank = Tank(seed=seed)
        digest = hashlib.sha256()
        for _ in run(tank, 5):
            digest.update(tank.frame().tobytes())
        return tank.place, tank.cast, digest.hexdigest()

    assert film(11) == film(11)
    assert film(11) != film(12)


def test_surprises():
    tanks = [Tank(seed=s) for s in range(300)]
    assert {t.place for t in tanks} == set(HABITATS)
    assert len({tuple(t.cast) for t in tanks}) > 200


def test_everyone_turns_up_somewhere_and_big_ones_have_room():
    seen = Counter()
    for place, habitat in HABITATS.items():
        for seed in range(40):
            tank = Tank(place, seed)
            seen.update({f.name for f in tank.fish + tank.school})
            if not habitat.cast and not habitat.pack:
                assert sum(f.species.big for f in tank.fish) <= 1
    assert set(seen) == set(SPECIES)


def test_colours_that_would_vanish_are_left_out():
    blues = {COLOURS[c] for c in HABITATS["reef"].lost}
    for seed in range(40):
        assert not blues & {f.colours["A"] for f in Tank("reef", seed).fish}


def test_no_such_place():
    with pytest.raises(ValueError, match="no place called 'bath'; there are: tank, reef"):
        Tank("bath")


def test_they_race_for_food():
    tank = Tank("tank", seed=2)
    tank.feed()
    assert len(tank.food) == 10
    before = len(tank.food)
    eaten_early = False
    for _ in run(tank, 12):
        eaten_early |= len(tank.food) < before and max((p[1] for p in tank.food), default=0) < 50
    assert eaten_early


def test_a_dolphin_leaps_facing_the_way_it_goes():
    leaps = wrong = 0
    for seed in range(30):
        tank = Tank("lagoon", seed)
        dolphin = next((f for f in tank.fish if f.name == "dolphin"), None)
        if not dolphin:
            continue
        was = False
        for _ in run(tank, 40):
            now = dolphin.leaping is not None
            leaps += now and not was
            wrong += now and math.copysign(1, dolphin.face) != dolphin.way
            was = now
    assert leaps > 5 and not wrong


def test_something_huge_passes_in_the_deep():
    tank = Tank("deep", seed=5)
    names = set()
    for _ in run(tank, 200, fps=5):
        if tank.giant:
            names.add(tank.giant.name)
            tank.frame()
    assert names


def test_sunset_is_the_lagoons_only():
    assert Tank("lagoon", 1, sunset=True).sunset and not Tank("lagoon", 1, sunset=False).sunset
    assert not Tank("reef", 1, sunset=True).sunset
    assert 0.2 < sum(Tank("lagoon", s).sunset for s in range(200)) / 200 < 0.6


def test_a_long_step_is_taken_in_parts():
    """A machine that slept doesn't fling the fish through the glass."""
    tank = Tank("reef", seed=1)
    tank.step(30)
    assert tank.t == pytest.approx(30)
    for f in tank.fish:
        x0, x1, y0, y1 = f.bounds()
        assert x0 - 1 <= f.x <= x1 + 1 and y0 - 2 <= f.y <= y1 + 2


def test_drawings_are_whole():
    for drawings in (CREATURES, HEAD_ON, PROPS):
        for name, rows in drawings.items():
            assert len({len(r) for r in rows}) == 1, name
    for name in CREATURES:  # another beat of the same creature is as wide as the first
        for end in ("2", "_mid"):
            if name.endswith(end):
                assert len(CREATURES[name][0]) == len(CREATURES[name.removesuffix(end)][0]), name


def test_places_only_name_what_there_is():
    for habitat in HABITATS.values():
        assert set(habitat.residents) | set(habitat.schools) <= set(SPECIES), habitat.name
        assert all(SPECIES[s].schools for s in habitat.schools)
        assert {name for name, *_ in habitat.props} <= set(PROPS)
