# Adding to the tank

At 64x64, every pixel matters, and anything shrunk or smoothed turns to mush. So creatures are placed by hand, a letter
a pixel, in a few flat colours: small, simple, and clear from across a room.

## A creature

1. Draw it in `tank/sprites.py`, facing right:

   ```python
   "sardine": ("A.AAA.", "AAAAKA"),
   ```

   `A` is its body, `a` the shade, `B` a second colour, `K` the eye; the rest are listed there. It's lit from above by
   itself.
2. Add it to `SPECIES` in `tank/species.py`: its speed, the depth it likes, how many columns of tail beat, and the
   colours it comes in. One without a tail that beats needs a second drawing, `"name2"`, the same width.
3. Let it live somewhere: add it to a place's `residents` in `tank/habitats.py`.

Mind the scale. A clownfish is 9 wide, a turtle 20, a whale shark 28.

## A place

Most are only numbers: a `Habitat` in `tank/habitats.py`, with its water, floor, props, weeds, and who lives there. What
can't be said in numbers is a function in `tank/scenery.py`.

One clear idea and few pieces: a place should be recognized at a glance. Then look at it as the LEDs will show it, with
fish in it:

```sh
uv run tars-panel gif /tmp/new.gif my place
```

## Then

`uv run pytest` checks that drawings are whole and that every place can live for a minute. It also compares every place
with how it looked when it was last approved. When you meant to change one, look at them all, and record them:

```sh
uv run python tools/record_looks.py /tmp/all.png
uv run python tools/record_looks.py
uv run python tools/make_images.py    # the README's
```
