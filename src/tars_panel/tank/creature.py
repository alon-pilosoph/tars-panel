"""One creature: a mind of its own (where to go, when to turn back, an appetite) and a body that shows it."""

import math
import random
from collections.abc import Sequence

from .palette import COLOURS, FLOOR, RGB, Frame, N, put
from .species import ColourSet, Species
from .sprites import CREATURES, HEAD_ON

Food = list[list[float]]  # pellets: x, y, and what makes each drift its own way

_AXOLOTL_STEP = (".....A.A....A.A..", ".....AA.AA..A.AA.")
_ANGLER_LURE = (".....BBYY..", ".....B.YW..")


def _mix(a: RGB, b: RGB, share: float) -> RGB:
    """`share` of a, the rest of b."""
    r, g, blue = (round(x * share + y * (1 - share)) for x, y in zip(a, b, strict=True))
    return r, g, blue


def _palette(species: Species, colours: ColourSet) -> dict[str, RGB]:
    """What each letter of its drawing (sprites.py) is, for one set of colours."""
    name, shade_name, second = colours
    body = COLOURS[name]
    r, g, b = body
    shade = COLOURS[shade_name] if shade_name else (int(r * 0.71), int(g * 0.71), int(b * 0.71))
    low = tuple(round(0.65 * x + 0.3 * y + 0.05 * z) for x, y, z in zip(body, shade, (38, 16, 87), strict=True))
    palette: dict[str, RGB] = {
        "A": body,
        "a": shade,
        "B": COLOURS[second or name],
        "W": (255, 253, 235),
        "K": (8, 6, 20),
        "Y": (255, 250, 104),
        "P": (197, 224, 232),
        "D": (23, 25, 60),
        "X": (42, 131, 98),
        "H": _mix(body, (255, 249, 202), 0.57),
        "L": (low[0], low[1], low[2]),
    }
    if species.name == "penguin":  # black would be LEDs that are off
        palette |= {"A": (11, 15, 35), "H": (48, 62, 96), "L": (5, 6, 18)}
    if species.name == "betta" and name == "red":
        palette |= {"B": (218, 22, 85), "a": (111, 24, 107)}
    return palette


class Creature:
    """Swims to a goal of its own and changes its mind about it, races for food, and keeps off the others."""

    def __init__(self, species: Species, rng: random.Random, colours: ColourSet | None = None, top: float = 5):
        self.species, self.rng, self.top = species, rng, top
        self.name = species.name
        self.colours = _palette(species, colours or rng.choice(species.colours))
        art = CREATURES.get(self.name)
        self.w, self.h = species.size or (len(art[0]), len(art)) if art else species.size or (1, 1)
        self.speed = species.speed * rng.uniform(0.85, 1.15)
        self.depth = species.depth + rng.uniform(-4, 4)
        self.x, self.y = rng.uniform(10, 54), self.depth
        self.vx, self.vy = rng.choice((-1, 1)) * self.speed, 0.0
        self.face = math.copysign(1, self.vx)  # -1 left .. 1 right, passing through 0 as it turns
        self.goal = (self.x, self.y)
        self.think = self.full = 0.0  # until it changes its mind; until it's hungry again
        self.wave = rng.uniform(0, 6)  # where its tail (fins, arms) is in its beat
        self.others: list[Creature] = []
        self.fright, self.calm = 0.0, rng.uniform(5, 14)  # a puffer's: still puffed up for; until something startles it
        self.leaping: float | None = None  # a dolphin's: how far through its leap, 0 to 1
        self.rest = 4.0  # until its next
        self.way = 1.0
        self.launched = 0.0

    # Its mind

    def bounds(self) -> tuple[float, float, float, float]:
        """How far left, right, up and down its middle can go."""
        side = math.ceil(self.w / 2) + self.species.margin[0]
        over = math.ceil(self.h / 2) + self.species.margin[1]
        return side, N - side, self.top + over, FLOOR - over

    def step(self, dt: float, food: Food) -> None:
        before = self.goal
        self._decide(dt, food)
        if self.goal != before and not (food and self.full <= 0):
            self._find_room()
        for o in self.others:
            dx, dy = self.x - o.x, self.y - o.y
            near = 1 - math.hypot(dx / (self.w + o.w + 6), dy / (self.h + o.h + 6)) * 2
            if near > 0:
                self.vx += math.copysign(near * 35 * dt, dx)
                self.vy += math.copysign(near * 30 * dt, dy)
        self.wave += dt * (3.5 + abs(self.vx) * 0.7) * (0.65 if self.species.languid else 1)
        if abs(self.vx) > 0.8:
            self._turn(dt * 3)
        if self.name == "puffer":
            self.calm -= dt
            self.fright = max(0, self.fright - dt)
            if self.calm <= 0:
                self.fright, self.calm = 2.5, self.rng.uniform(12, 25)
        elif self.name in ("jellyfish", "octopus"):  # a squeeze lifts it, then it sinks
            _, _, y0, y1 = self.bounds()
            self.y = min(y1, max(y0, self.y - dt * 4 * max(0, math.sin(self.wave)) + dt * 1.3))
        elif self.name == "seahorse":
            self.y += math.sin(self.wave * 0.5) * dt * 1.5

    def _decide(self, dt: float, food: Food) -> None:
        x0, x1, *_ = self.bounds()
        self.think -= dt
        self.full -= dt
        near = min(food, key=lambda f: math.hypot(f[0] - self.x, f[1] - self.y), default=None)
        hurry = 1.0
        if near and self.full <= 0:
            self.goal, hurry = (near[0], near[1]), 2.4
            mouth = self.x + self.face * self.w / 2
            if min(abs(near[0] - mouth), abs(near[0] - self.x)) < 2.5 and abs(near[1] - self.y) < 2.5:
                food.remove(near)
                self.full = self.rng.uniform(1.0, 2.5)
                self.think = 0
        elif self.think <= 0 or math.hypot(self.goal[0] - self.x, self.goal[1] - self.y) < 3:
            self.think = self.rng.uniform(3, 8)
            self.goal = (self.rng.uniform(x0, x1), self.depth + self.rng.uniform(-9, 9))
            if self.rng.random() < 0.25:  # hangs still a moment
                self.goal = (self.x + self.face * 2, self.y)
        self.swim(dt, *self.goal, self.speed * hurry)

    def _find_room(self) -> None:
        """Its new goal, moved to where the others aren't."""
        x0, x1, y0, y1 = self.bounds()
        spots = [(self.rng.uniform(x0, x1), min(y1, max(y0, self.depth + self.rng.uniform(-10, 10)))) for _ in range(6)]

        def room(spot: tuple[float, float]) -> float:
            apart = min((math.hypot(spot[0] - o.x, spot[1] - o.y) for o in self.others), default=0)
            return apart + self.rng.uniform(0, 14)

        self.goal = max(spots, key=room)

    def swim(self, dt: float, x: float, y: float, top_speed: float) -> None:
        """Towards x, y, easing in and out, never out of bounds."""
        dx, dy = x - self.x, y - self.y
        far = math.hypot(dx, dy) or 1
        want = top_speed * min(1, far / 8)
        ease = min(1, dt * 2.2)
        self.vx += (dx / far * want - self.vx) * ease
        self.vy += (dy / far * want * 0.6 - self.vy) * ease
        x0, x1, y0, y1 = self.bounds()
        self.x = min(x1, max(x0, self.x + self.vx * dt))
        self.y = min(y1, max(y0, self.y + self.vy * dt))
        if abs(self.vx) > 0.8:
            self._turn(dt * 4)
        elif self.face:  # never left half turned
            self.face = max(-1, min(1, self.face + math.copysign(dt * 4, self.face)))

    def _turn(self, by: float) -> None:
        self.face = max(-1, min(1, self.face + math.copysign(by, self.vx)))

    # Its body

    def rows(self) -> Sequence[str]:
        """Its drawing at this moment of its beat, facing right."""
        beat = math.sin(self.wave)
        if self.name == "puffer" and self.fright:
            return CREATURES["inflating" if self.fright > 2.32 or self.fright < 0.24 else "puffed"]
        if abs(beat) < 0.45 and (between := CREATURES.get(self.name + "_mid")):
            return between
        if beat < 0 and (second := CREATURES.get(self.name + "2")):
            return second
        rows = list(CREATURES[self.name])
        if self.name in ("lionfish", "axolotl"):  # spines and gills sway
            cut = 4 if self.name == "lionfish" else 8
            for y in range(3):
                shift = round(math.sin(self.wave - y * 0.37) * (1 - y * 0.34))
                loose = "." + rows[y][cut:] + "."
                rows[y] = rows[y][:cut] + loose[1 - shift : len(loose) - 1 - shift]
        if self.name == "axolotl" and beat > 0:
            rows[-2:] = _AXOLOTL_STEP
        if self.name == "whale-shark":  # the fin under it
            for y in (9, 10, 11):
                shift = round(beat * (y - 9))
                rows[y] = rows[y][:8] + (".." + rows[y][8:] + "..")[2 - shift : len(rows[y]) - 6 - shift]
        if self.name == "anglerfish" and beat < -0.15:
            rows[:2] = _ANGLER_LURE
        if self.species.tail >= 2:
            return self._beat_tail(rows)
        return rows

    def _beat_tail(self, rows: Sequence[str]) -> Sequence[str]:
        """The tail's columns moved up and down, more the further back, a ripple running along them."""
        tail = self.species.tail
        strength = 1.6 if tail > 2 else 1.25
        bend = [round(math.sin(self.wave - 0.65 * x / tail) * strength * (1 - x / tail)) for x in range(tail)]
        return [
            "".join(rows[y - d][x] if 0 <= y - d < len(rows) else "." for x, d in enumerate(bend)) + row[tail:]
            for y, row in enumerate(rows)
        ]

    def draw(self, a: Frame) -> None:
        if self.leaping is not None:  # tipped along its arc
            angle = -0.72 * math.sin(math.tau * self.leaping)
            self._rotated(a, self.rows(), angle, mirror=self.face < 0)
        elif self.name == "moray":
            self._ribbon(a)
        elif self.species.size:
            self._with_arms(a)
        elif self.name == "ray" and abs(self.face) < 0.96:  # seen from above, it turns on the spot
            self._rotated(a, self.rows(), math.acos(self.face))
        else:
            self._side_on(a)

    def _head_on(self) -> Sequence[str]:
        if self.name == "puffer" and self.fright:
            return HEAD_ON["puffed"]
        if self.name in HEAD_ON:
            return HEAD_ON[self.name]
        if self.h <= 3:
            return (".A.", "BAB", ".A.") if self.h == 3 else ("AAA", ".B.")
        belly = "W" if any("W" in row for row in CREATURES[self.name]) else "a"
        below = ("AKAKA", "AAAAA", "A" + belly * 3 + "A", "." + belly * 3 + ".")
        return (".AAA.", *("AAAAA",) * (min(9, self.h) - 5), *below)

    def _side_on(self, a: Frame) -> None:
        facing = abs(self.face)
        front = facing < 0.41
        rows = self._head_on() if front else self.rows()
        w, h = len(rows[0]), len(rows)
        cols = w if front else max(3, round((0.36 + 0.64 * facing) * w))  # narrower as it turns
        left, top = round(self.x) - cols // 2, round(self.y) - h // 2
        source = [min(w - 1, int((i + 0.5) / cols * w)) for i in range(cols)]
        if cols < w:  # whatever narrowing drops, it's not the eye
            for row in rows:
                eye = row.rfind("K")
                if eye >= w // 2:
                    source[min(cols - 1, int((eye + 0.5) * cols / w))] = eye
                    break
        for y, row in enumerate(rows):
            for i, s in enumerate(source):
                c = row[s]
                if c == ".":
                    continue
                if h >= 5:  # lit from above
                    if c == "A" and y < h // 2 and (y == 0 or rows[y - 1][s] == "."):
                        c = "H"
                    elif c == "A" and y > h // 2 and (y == h - 1 or rows[y + 1][s] == "."):
                        c = "L"
                    elif c == "W" and y == h - 1:
                        c = "P"
                put(a, left + (i if self.face > 0 else cols - 1 - i), top + y, self.colours[c])

    def _rotated(self, a: Frame, rows: Sequence[str], angle: float, mirror: bool = False) -> None:
        h, w = len(rows), len(rows[0])
        co, si = math.cos(angle), math.sin(angle)
        mx, my = (w - 1) / 2, (h - 1) / 2
        rx = math.ceil((abs(co) * w + abs(si) * h) / 2)
        ry = math.ceil((abs(si) * w + abs(co) * h) / 2)
        for dy in range(-ry, ry + 1):
            for dx in range(-rx, rx + 1):
                sx = math.floor(mx + co * dx + si * dy + 0.5)
                sy = math.floor(my - si * dx + co * dy + 0.5)
                if 0 <= sx < w and 0 <= sy < h and (c := rows[sy][sx]) != ".":
                    put(a, round(self.x) + (-dx if mirror else dx), round(self.y) + dy, self.colours[c])

    def _ribbon(self, a: Frame) -> None:
        """A moray: a line of itself, waving."""
        facing = math.copysign(max(0.36, abs(self.face)), self.face)
        for k in range(20):
            y = self.y + math.sin(self.wave * 0.6 - k * 0.5) * 1.6 * (1 - k / 26)
            x = round(self.x) + round((k - 10) * facing)
            for d in (0,) if k < 2 else (-1, 0) if k < 17 else (-1, 0, 1):
                put(a, x, y + d, self.colours["a" if d == -1 or k % 5 == 0 else "A"])
        put(a, round(self.x) + round(8 * facing), self.y, (0, 0, 0))

    def _with_arms(self, a: Frame) -> None:
        """A jellyfish or an octopus: a head that squeezes, and arms that trail and curl."""
        jelly = self.name == "jellyfish"
        pulse = math.sin(self.wave)
        tight = pulse > 0.3
        head = self._jelly_head(pulse) if jelly else self._octopus_head()
        arms, long = ((-3, -1, 1, 3), 6) if jelly else ((-5, -3, -1, 1, 3, 5), 6)
        top = round(self.y) - self.h // 2
        for y, row in enumerate(head):
            for i, c in enumerate(row):
                if c != ".":
                    put(a, round(self.x) - 4 + i, top + y, self.colours[c])
        for n, arm in enumerate(arms):
            spread = arm * (0.72 if tight else 1)
            last: int | None = None
            for k in range(long - n % 2):
                curl = math.sin(self.wave * 0.7 - k * 0.65 + arm * 0.16)
                if not jelly:
                    spread = arm * (0.48 + (0.52 - 0.22 * math.sin(self.wave)) * math.sin(k * 0.45))
                x = round(self.x) + round(spread + (curl - self.face * 0.65) * 0.28 * k)
                y = top + len(head) + k
                if jelly:
                    colour = "H" if k == 5 else "A" if (k + n) % 3 == 0 else "a"
                else:
                    colour = "H" if k == long - n % 2 - 1 else "a" if abs(arm) == 3 else "A"
                if last is not None and abs(last - x) > 1:  # no gap in the arm
                    put(a, (last + x) // 2, y, self.colours[colour])
                put(a, x, y, self.colours[colour])
                last = x

    @staticmethod
    def _jelly_head(pulse: float) -> Sequence[str]:
        if pulse > 0.3:
            return ("...HHH...", "..HWAAH..", ".HWAAAAH.", ".AaAaAaA.", "..H.A.H..")
        if pulse > -0.3:
            return ("...HHH...", ".HHWAAAH.", ".HWAAAAH.", "AAaAaAaAA", ".H.A.A.H.")
        return ("..HHHHH..", ".HWWAAAH.", "HWAAaAAAH", "AaAaAaAaA", "H.A.H.A.H")

    def _octopus_head(self) -> Sequence[str]:
        eyes = "AAWKAWKAa" if self.face >= 0 else "AAKWAKWAa"
        return ("...HHH...", ".AHHAAAA.", "AHAAAAAaA", "AAAAAAAaa", eyes, ".AAaAaAa.", "..aaaaa..")
