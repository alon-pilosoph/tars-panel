# Hardware

## An ESP32

What this was made on, and the easiest way: about $20 of board plugged onto the back of a panel, no soldering beyond
one jumper, and nothing but Wi-Fi between it and whatever runs the software.

- **A 64x64 HUB75 panel**, 1/32 scan. Any pitch: P3 (19 cm across) suits a shelf.
- **An Adafruit MatrixPortal S3.** 64-row panels need the address E line, which this board leaves open: bridge its
  jumper to the pin your panel has E on (8 on most, 16 on some).
- **A 5 V, 3 A USB-C supply**, for board and panel together. The firmware caps the brightness to suit it.

1. Plug the board onto the panel's input side. It has to hang over the panel's edge, as in Adafruit's guide: turned
   around, the panel stays dark.
2. Wire the panel's power lead to the board's 5V and GND posts.
3. In `firmware/`, copy `src/secrets.example.h` to `src/secrets.h` and fill in your Wi-Fi and two long random strings.
4. Flash it with [PlatformIO](https://platformio.org): `pio run -e matrixportal-s3 -t upload`, or without installing it,
   `uvx --from platformio pio run -e matrixportal-s3 -t upload`. If it isn't found, hold Boot, tap Reset, and try again.
5. Hold **Up** and tap Reset for the test card: eight colour bars, ramps, and a dot at the bottom right that turns green
   on Wi-Fi. Colours in the wrong order, or a half missing, are wiring: check the E jumper and the ribbon.
6. `tars-panel --panel tcp://tars-panel.local tank`, with `TARS_PANEL_KEY` set to the `PANEL_KEY` from step 3.

The Up and Down buttons set the brightness; the lowest step is off. Later updates go over Wi-Fi: `pio run -e
matrixportal-s3-ota -t upload`.

If `tars-panel.local` isn't found, your network doesn't pass mDNS: use the address your router gave it.

**Another ESP32:** `-e esp32` builds for a plain board with the ribbon wired to it, on the pins in `platformio.ini`; a
64x64 panel and both of its frames only just fit in its memory. Other boards need their pins in `PANEL_PINS`. That
file also says how to set the panel's size, chain several, and set up panels whose chips need it (one that stays dark).

## A Raspberry Pi's pins

For a panel wired to the Pi, straight or through an Adafruit bonnet, this uses Henner Zeller's
[rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix). Get its own demo running first, then install its
Python bindings into the same environment as this package, following its README. It needs root.

```sh
sudo TARS_PANEL='rpi://?hardware_mapping=adafruit-hat&gpio_slowdown=4' tars-panel tank
```

The options are the library's own names. For panels in a chain, give the whole size and one panel's:
`rpi://?size=128x64&rows=64&cols=64&chain_length=2`. It doesn't work on a Pi 5's pins unless that library does by the
time you read this.

## WLED

Set the matrix up in WLED as 2D first (Config, 2D), so the first pixel is the top left. Then
`wled://ITS-ADDRESS?size=32x32`, with its size. Frames go over DDP, which WLED takes without being told to.

WLED doesn't answer, so if it's off or the address is wrong, nothing here can tell. A few seconds after the last frame it
goes back to whatever it was doing, so to have it dark after `off`, turn its own effect off.
