"""The tank: a place, whoever's in it this time, and what goes on. `step(dt)` moves it on, `frame()` draws it."""

import math
import random
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw

from . import scenery
from .creature import Creature, Food
from .habitats import DUSK, HABITATS, Habitat
from .light import Light
from .palette import FLOOR, Frame, Mask, N, put
from .species import SPECIES

_NOTHING = (1, 2, 3)  # a colour no creature has
_SHADOW, _SHADOW_ALPHA = np.array((24, 16, 52)), 30


@dataclass
class Bubble:
    x: float
    y: float
    phase: float
    fast: bool


@dataclass
class Crab:
    """Scuttles, then sits."""

    x: float = 40.0
    goal: float = 40.0
    wait: float = 2.0

    @property
    def scuttling(self) -> bool:
        return abs(self.goal - self.x) > 0.5

    def step(self, dt: float, rng: random.Random) -> None:
        if self.scuttling:
            self.x += math.copysign(dt * 6, self.goal - self.x)
            return
        self.wait -= dt
        if self.wait <= 0:
            self.wait, self.goal = rng.uniform(3, 9), rng.uniform(16, 50)


@dataclass
class Giant:
    """Something huge, crossing the deep: only its shape, and an eye."""

    name: str
    way: int  # 1 to the right, -1 to the left
    y: float
    t: float = 0.0
    seconds: float = 17.0


class Tank:
    """A live fish tank, 64x64.

    `place` is one of HABITATS (none: any). `seed` makes the same tank again: the same place, fish and colours, behaving
    the same way. `sunset` decides the lagoon's time of day (none: by chance)."""

    def __init__(self, place: str | None = None, seed: int | None = None, sunset: bool | None = None):
        self.rng = rng = random.Random(seed)
        if place is not None and place not in HABITATS:
            raise ValueError(f"no place called {place!r}; there are: {', '.join(HABITATS)}")
        self.habitat: Habitat = HABITATS[place or rng.choice(list(HABITATS))]
        if sunset is None:
            sunset = random.Random(seed).random() < DUSK.share
        self.sunset = self.habitat.name == "lagoon" and sunset
        self.t = 0.0
        self.food: Food = []
        self.bubbles: list[Bubble] = []
        self._next_bubble = 1.0
        self.crab = Crab()
        self.fish = self._residents(self._cast())
        self.school, self.spots, self._course = self._school()
        self.motes = [[rng.uniform(0, N), rng.uniform(0, FLOOR), rng.uniform(1, 3)] for _ in range(16)]
        self.splash: list[list[float]] = []  # drops: x, y, and their speed
        self.giant: Giant | None = None
        self._next_giant = rng.uniform(8, 20)
        self.back, open_water, self.anemone = scenery.still(self.habitat, rng, self.sunset)
        self.light = Light(self.habitat, self.sunset, self.back, open_water)
        self.light.settle(self.back, scenery.finish(self.back, self.habitat, self.sunset))

    @property
    def place(self) -> str:
        return self.habitat.name

    @property
    def cast(self) -> list[str]:
        """Who's in it: each creature by name, and the school as "6 tetra"."""
        school = [f"{len(self.school)} {self.school[0].name}"] if self.school else []
        return [f.name for f in self.fish] + school

    def feed(self) -> None:
        """A pinch of food, dropped on the water: they race for it."""
        rng = self.rng
        self.food += [
            [rng.uniform(14, 50), self.habitat.surface + 4 - rng.random() * 3, rng.uniform(0, 6)] for _ in range(10)
        ]

    # Who's in it

    def _cast(self) -> list[str]:
        """Who's in this time: a pack and one more, or a few different ones; room for one big one at most."""
        rng, habitat = self.rng, self.habitat
        if habitat.cast:
            return habitat.cast(rng)
        pool = dict(habitat.residents)

        def small() -> dict[str, float]:
            return {n: often for n, often in pool.items() if not SPECIES[n].big}

        if habitat.pack and (len(pool) == 1 or rng.random() < habitat.pack_chance):
            name, many = habitat.pack
            pool.pop(name)
            return [name] * many + ([rng.choice(list(small()) or list(pool))] if pool else [])
        cast: list[str] = []
        size = rng.choice(habitat.sizes)
        while pool and len(cast) < size:
            name = rng.choices(list(pool), list(pool.values()))[0]
            cast.append(name)
            pool.pop(name)
            if SPECIES[name].big:  # it takes room: two others with it
                size = min(max(size, len(cast)), 3)
            if SPECIES[name].big or len(cast) >= 3:
                pool = small()
        return cast

    def _make(self, name: str, worn: dict[str, set[tuple[str, str, str]]]) -> Creature:
        """One of them, in colours that show against this water and no other of its kind has on, if there are any."""
        species = SPECIES[name]
        shows = [c for c in species.colours if c[0] not in self.habitat.lost] or list(species.colours)
        others = worn.setdefault(name, set())
        colours = self.rng.choice([c for c in shows if c not in others] or shows)
        others.add(colours)
        return Creature(species, self.rng, colours, self.habitat.ceiling)

    def _residents(self, cast: list[str]) -> list[Creature]:
        worn: dict[str, set[tuple[str, str, str]]] = {}
        fish = [self._make(name, worn) for name in cast]
        by_depth = sorted(fish, key=lambda f: f.depth)
        for i, f in enumerate(by_depth):  # spread out, up and down as well as across
            f.others = [o for o in fish if o is not f]
            x0, x1, y0, y1 = f.bounds()
            lane = y0 + (y1 - y0) * (i + 0.5) / len(by_depth)
            f.depth = min(y1, max(y0, 0.35 * f.depth + 0.65 * lane))
            spots = [(self.rng.uniform(x0, x1), min(y1, max(y0, f.depth + self.rng.uniform(-6, 6)))) for _ in range(24)]
            placed = by_depth[:i]

            def room(spot: tuple[float, float], placed: list[Creature] = placed) -> float:
                return min((math.hypot(spot[0] - o.x, spot[1] - o.y) for o in placed), default=0)

            f.x, f.y = max(spots, key=room)
            f.goal = (f.x, f.y)
        return fish

    def _school(self) -> tuple[list[Creature], list[tuple[float, float]], float]:
        """The school, where each keeps in it, and which way it's off to."""
        rng = self.rng
        name = rng.choice(self.habitat.schools)
        many = rng.randint(*self.habitat.school_size)
        worn: dict[str, set[tuple[str, str, str]]] = {}
        school = [self._make(name, worn) for _ in range(many)]
        for f in school:
            f.colours = school[0].colours
        spots: list[tuple[float, float]] = []
        for _ in range(many):  # not on top of each other
            best, spot = -1.0, (0.0, 0.0)
            for _ in range(64):
                x, y = rng.uniform(-13, 13), rng.uniform(-6, 6)
                gap = min((((x - ox) / 7.4) ** 2 + ((y - oy) / 4.7) ** 2 for ox, oy in spots), default=2)
                if gap > best:
                    best, spot = gap, (x, y)
                if best > 1:
                    break
            spots.append(spot)
        course = rng.uniform(0, math.tau)
        for f, (x, y) in zip(school, spots, strict=True):
            f.x, f.y = self._in_school(x, y, course)
            f.face = math.copysign(1, math.cos(course))
            f.vx = 5 * math.cos(course)
        return school, spots, course

    def _in_school(self, x: float, y: float, course: float) -> tuple[float, float]:
        """Where the one keeping at x, y from the school's middle should be now."""
        t = self.t
        cx = 32 + 16 * math.sin(t * 0.39 + course)
        cy = self.habitat.school_depth + 5 * math.sin(t * 0.32 + course * 2)
        return cx + x + 0.65 * math.sin(t + y), cy + y + 0.55 * math.sin(t * 1.3 + x)

    # What goes on

    def phase(self, rate: float) -> float:
        """How far through its swing something is, `rate` radians a second."""
        return self.t * rate

    def step(self, dt: float) -> None:
        """Everything moves on by `dt` seconds. Up to a fifth of a second at a time: a longer one is taken in parts."""
        while dt > 0.2:
            self._step(0.2)
            dt -= 0.2
        self._step(dt)

    def _step(self, dt: float) -> None:
        rng = self.rng
        for f in self.fish:
            if f.name == "dolphin" and self.habitat.surface and (f.leaping is not None or not self.food):
                self._leap(f, dt)
        leaping = [(f, f.x, f.y) for f in self.fish if f.leaping is not None]
        self.t += dt
        for pellet in self.food:
            pellet[1] += dt * 4
            pellet[0] += math.sin(self.t * 2 + pellet[2]) * dt * 2
        self.food = [p for p in self.food if p[1] < FLOOR]
        for f in self.fish:
            f.step(dt, self.food)
        for f, (x, y) in zip(self.school, self.spots, strict=True):
            f.swim(dt, *self._in_school(x, y, self._course), f.speed)
        self._bubble(dt)
        self.crab.step(dt, rng)
        for f, x, y in leaping:
            f.x, f.y, f.face, f.vx = x, y, f.way, 12 * f.way
        for f in self.school:
            f.wave += dt * 9
        for m in self.motes:
            m[1] += m[2] * dt
            m[0] += math.sin(self.t * 0.4 + m[2] * 5) * dt
            if m[1] > FLOOR:
                m[0], m[1] = rng.uniform(0, N), 0
        for d in self.splash:
            d[0] += d[2] * dt
            d[1] += d[3] * dt
            d[3] += 40 * dt
        self.splash = [d for d in self.splash if d[1] < self.habitat.surface + 1]
        if self.place == "deep":
            self._pass_by(dt)

    def _bubble(self, dt: float) -> None:
        """A string of them now and then, rising."""
        rng = self.rng
        self._next_bubble -= dt
        if self._next_bubble <= 0:
            self._next_bubble = rng.choice((0.25, 0.25, 0.3, 3.5, 5))
            self.bubbles.append(Bubble(46.0, 48.0, rng.uniform(0, 6), rng.random() < 0.35))
        for b in self.bubbles:
            b.y -= dt * (11 if b.fast else 8)
        self.bubbles = [b for b in self.bubbles if b.y > max(3, self.habitat.surface + 2)]

    def _pass_by(self, dt: float) -> None:
        if self.giant:
            self.giant.t += dt
            if self.giant.t > self.giant.seconds:
                self.giant, self._next_giant = None, self.rng.uniform(40, 90)
            return
        self._next_giant -= dt
        if self._next_giant <= 0:
            name = self.rng.choice(list(_GIANTS))
            self.giant = Giant(name, self.rng.choice((-1, 1)), self.rng.uniform(14, 30))

    def _leap(self, f: Creature, dt: float) -> None:
        """A dolphin's leap: out of the water and back in, when it's rested and has the room."""
        surface = self.habitat.surface
        if f.leaping is None:
            f.rest -= dt
            room = f.x <= 21 if f.face > 0 else f.x >= 43
            if f.rest <= 0 and room and abs(f.face) > 0.95:
                f.leaping, f.way, f.launched = 0.0, math.copysign(1, f.face), f.y
            return
        was = f.y
        f.leaping = u = min(1, f.leaping + dt / 2.5)
        f.x += 12 * f.way * dt
        f.y = surface + 9 - 15 * math.sin(math.pi * u) + (f.launched - surface - 9) * max(0, 1 - 2 * u) ** 2
        rng = self.rng
        if (was - surface) * (f.y - surface) < 0:
            self.splash += [
                [f.x + rng.uniform(-3, 3), surface - 1, rng.uniform(-9, 9), rng.uniform(-22, -8)] for _ in range(9)
            ]
        if u >= 1:
            f.leaping, f.rest, f.vx, f.vy = None, rng.uniform(9, 18), 12 * f.way, 6
            f.goal, f.think = (f.x + 14 * f.way, f.y + 10), 1.5

    # Drawing it

    def frame(self) -> Frame:
        """What it looks like now: 64x64 RGB, a new array each time."""
        habitat = self.habitat
        a = self.back.copy()
        self.light.shine(self, a)
        scenery.moments(self, a)
        self.light.glow(self, a)
        if self.giant:
            self._draw_giant(a, self.giant)
        scenery.behind(self, a)
        for f in self.school:
            f.draw(a)
        for f in self.fish:
            self._draw(a, f)
        scenery.front(self, a)
        for x, y, *_ in self.splash:
            put(a, x, y, (255, 255, 255))
        if habitat.crab:
            scenery.crab(self, a)
        scenery.plants(self, a)
        if habitat.crab:
            scenery.crab_face(self, a)
        if habitat.bubbles:
            for b in self.bubbles:
                if habitat.name != "goldfish bowl" or round(b.y) < 48:  # from behind the castle
                    put(a, b.x + math.sin(b.y / 4 + b.phase) * 1.4, b.y, (185, 227, 245))
        for x, y, _ in self.food:
            put(a, x, y, (255, 190, 60))
        return a

    def _draw(self, a: Frame, f: Creature) -> None:
        """A creature, and its shadow on the water just under it."""
        if not f.species.shadow:
            f.draw(a)
            return
        alone = np.full_like(a, _NOTHING)
        f.draw(alone)
        ys = slice(max(0, round(f.y) - max(10, f.h // 2 + 4)), min(N, round(f.y) + max(12, f.h // 2 + 6)))
        xs = slice(max(0, round(f.x) - f.w // 2 - 4), min(N, round(f.x) + f.w // 2 + 5))
        region, pixels = a[ys, xs], alone[ys, xs]
        there = pixels[..., 0] != _NOTHING[0]
        under = there[:-1] & ~there[1:]
        water = region[1:][under].astype(int)
        region[1:][under] = (water * (255 - _SHADOW_ALPHA) + _SHADOW * _SHADOW_ALPHA + 127) // 255
        region[there] = pixels[there]

    def _draw_giant(self, a: Frame, giant: Giant) -> None:
        shape, (eye_x, eye_y) = _GIANTS[giant.name]
        h, w = shape.shape
        left, top = round(-w + giant.t / giant.seconds * (N + w + 4)), round(giant.y - h / 2)
        for c in range(w):
            back = 1 - c / w  # its tail moves the most
            dy = round(3.0 * back**2 * math.sin(self.t * 1.5 - back * 2))
            x = left + c if giant.way > 0 else N - 1 - (left + c)
            if 0 <= x < N:
                rows = np.flatnonzero(shape[:, c]) + top + dy
                a[rows[(rows >= 0) & (rows < 57)], x] = 0  # LEDs that are off
        eye = left + eye_x if giant.way > 0 else N - 1 - (left + eye_x)
        for d in (0, 1):
            put(a, eye + d, top + eye_y, (190, 220, 120))


def _cut_out(w: int, h: int, *polygons: list[tuple[int, int]]) -> Mask:
    image = Image.new("1", (w, h))
    draw = ImageDraw.Draw(image)
    for points in polygons:
        draw.polygon(points, fill=1)
    return np.array(image)


# The shapes that cross the deep, facing right, and where their eye is.
_GIANTS: dict[str, tuple[Mask, tuple[int, int]]] = {
    "whale": (
        _cut_out(
            60,
            24,
            [(12, 11), (22, 6), (38, 3), (52, 3), (58, 7), (59, 13), (56, 17), (40, 19), (24, 17), (12, 13)],
            [(0, 3), (5, 6), (13, 10), (13, 14), (5, 15), (0, 20), (4, 12)],
            [(38, 17), (30, 23), (34, 17)],
        ),
        (49, 11),
    ),
    "shark": (
        _cut_out(
            56,
            24,
            [(10, 12), (20, 8), (34, 6), (48, 9), (55, 13), (46, 17), (30, 18), (18, 15), (10, 14)],
            [(0, 1), (6, 7), (12, 12), (12, 14), (6, 17), (1, 22), (5, 13)],
            [(26, 8), (27, 0), (34, 7)],
            [(36, 16), (28, 23), (31, 16)],
        ),
        (47, 11),
    ),
}
