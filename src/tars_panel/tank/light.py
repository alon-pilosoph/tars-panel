"""Light in the water: how it fades with depth, the shafts that fall and drift across it, lamps, and what glows."""

import math
import random
from typing import TYPE_CHECKING

import numpy as np

from .habitats import DUSK, Habitat
from .palette import COLUMNS, Frame, Mask, X, Y, seeded, smooth

if TYPE_CHECKING:
    from .tank import Tank

_GLOWS = ("jellyfish", "anglerfish", "squid")


class Light:
    """A place's light. Painting it takes two goes: the water when it's made (into `back`, with `mask` where it's open),
    then `settle` once everything else stands in it."""

    def __init__(self, habitat: Habitat, sunset: bool, back: Frame, open_water: Mask):
        self.habitat, self.water = habitat, open_water
        self.beam = np.array(DUSK.beam if sunset else habitat.beam)
        self._spots = DUSK.glows if sunset else habitat.glows
        self._theme = "dusk" if sunset else habitat.name
        self.depth = np.maximum(0, Y - habitat.surface)
        self.mask = open_water & (habitat.surface <= Y)
        if habitat.ramp:
            base = smooth(DUSK.ramp if sunset else habitat.ramp, habitat.surface)
            base = base * (1 - 0.28 * ((X - 32) / 32) ** 2)[..., None]  # dimmer at the sides
            self._shape(base)
            self._base = np.clip(base, 0, 255).astype(np.uint8)
            back[self.mask] = self._base[self.mask]

    def _shape(self, base: np.ndarray) -> None:
        """What's far behind, as a darker shape in the water."""
        name, shelf = self.habitat.name, self.habitat.shelf
        if name == "sunlit well":
            axis = X - 27 - Y * 0.17
            strength = 0.65 * np.exp(-((axis / (7 + Y * 0.22)) ** 2))
            strength += 0.35 * np.exp(-(((axis + 3) / (16 + Y * 0.3)) ** 2))
            base += (strength * np.exp(-Y / 40))[..., None] * (93, 146, 86)
        if shelf == "arches":
            from_column = np.abs((X - 3) % 16 - 8)
            span = np.hypot((X - 3) % 16 - 8, Y - 35)
            arches = (span > 5) & (span < 8.5) & (Y <= 35)
            base[((from_column > 5) & (Y > 29)) | arches] *= (0.49, 0.63, 0.76)
        elif shelf:
            rng = seeded("shelf " + name)
            for k in (0, 1):  # two ridges, one behind the other
                base[self._ridge(rng, k) < Y] *= (0.70, 0.72, 0.82)

    def _ridge(self, rng: random.Random, k: int) -> np.ndarray:
        """The height of a ridge, column by column."""
        phase = rng.random() * math.tau
        line = 46 + 7 * k + 3 * np.sin(X * 0.16 + phase) + 2 * np.cos(X * 0.41 - phase) - 6 * (abs(X - 32) / 32) ** 3
        shelf = self.habitat.shelf
        if shelf == "peaks":
            peaks = rng.choices(range(25 + 9 * k, 49 + 7 * k), k=12)
            line = np.interp(X, np.linspace(0, 63, len(peaks)), peaks)
        elif shelf == "reeds":
            line -= 8 * np.maximum(0, np.sin(X * 0.91 + phase)) ** 6
        elif shelf == "slope":
            line += 3 - 12 * (abs(X - 32) / 32) ** 1.6
        elif shelf == "steps":
            line = np.floor(line / 4) * 4 + 2
        return line

    def settle(self, back: Frame, sun: Mask) -> None:
        """Everything's in place: light only what's still open water."""
        if not self.habitat.ramp:
            return
        self.mask &= (back == self._base).all(-1) & (self.depth < 50)
        self._axis = X + self.depth * self.habitat.tilt
        self._offset = random.Random(self._theme).uniform(0, math.tau)
        self._fade = np.maximum(0, 1 - self.depth / 50) ** 1.45 * self.mask
        self._diffusion = np.exp(-self.depth / 33)
        self._halos = []
        for glow in self._spots:
            near = np.maximum(0, 1 - np.hypot(X - glow.x, Y - glow.y) / glow.radius)[..., None]
            halo = near**2 * glow.colour
            halo[sun] = 0
            self._halos.append(halo)

    def shine(self, t: "Tank", a: Frame) -> None:
        """This moment's light, over the still scenery."""
        if not self.habitat.ramp:
            self._cave(t, a)
            return
        theta = t.phase(0.76)
        u = self._axis + 2.4 * math.sin(theta)
        broad = np.cos(u * 0.13 + self._offset + 0.23 * math.sin(theta + self._offset))
        shafts = np.cos(u * 0.29 - self._offset + 0.45 * math.cos(theta))
        fine = np.cos(u * 0.57 + 0.65 * math.sin(theta - self._offset))
        beams = 0.52 + 0.24 * broad + (0.33 * shafts + 0.13 * fine) * self._diffusion
        if self.habitat.name == "sunlit well":  # it has its own
            beams *= 0.35
        light = (beams * self._fade)[..., None] * self.beam
        for j, halo in enumerate(self._halos):
            light += halo * (0.91 + 0.14 * math.sin(t.phase(2.3) + 2 * j))
        a[:] = np.minimum(255, a + light)
        if self.habitat.ripples:
            self._ripples(t, a, theta)

    def _ripples(self, t: "Tank", a: Frame, theta: float) -> None:
        y = self.habitat.surface
        waves = np.sin(COLUMNS * 0.35 + t.phase(1.55)) + 0.55 * np.sin(COLUMNS * 0.77 - theta)
        for k in range(4):
            glints = np.sin(COLUMNS * 0.48 + theta + k * 4) > k * 0.26 if k % 2 else waves > -0.35 + k * 0.46
            glints &= self.water[min(63, y + k + 1)]
            a[y + k, glints] = np.minimum(255, a[y + k, glints].astype(int) + self.beam * (2.1 - 0.45 * k))

    def _cave(self, t: "Tank", a: Frame) -> None:
        axis = X + Y * 0.45
        net = np.sin(axis / 6.5 + t.phase(0.25)) + 0.6 * np.sin(axis / 11 - t.phase(0.17))
        lit = np.clip((net + 0.3) / 1.9, 0, 1) ** 2 * (1 - Y / 64) * self.water
        a[:] = np.minimum(255, a + lit[..., None] * (8, 18, 20))

    def glow(self, t: "Tank", a: Frame) -> None:
        """What the creatures light up around them."""
        if not self.habitat.lit_by_creatures:
            return
        for f in t.fish:
            if f.name not in _GLOWS:
                continue
            x, y = round(f.x), round(f.y) - 2
            hue, strength = np.array(f.colours["A"]) / 255, 55.0
            if f.name == "anglerfish":  # its lure
                x, y = x + round(f.face * 3), y - 2
                hue, strength = np.array([1, 0.92, 0.25]), 91.0
            strength *= 1 + 0.22 * math.sin(f.wave)
            ys, xs = slice(max(0, y - 13), y + 14), slice(max(0, x - 13), x + 14)
            near = np.maximum(0, 1 - np.hypot(X[ys, xs] - x, Y[ys, xs] - y) / 13) ** 2 * strength
            a[ys, xs] = np.minimum(255, a[ys, xs] + near[..., None] * hue)
