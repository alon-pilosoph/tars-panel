"""A clock, drawn by hand: what `live` is for. Ctrl+C ends it, and the fish are back if they were on."""

import time

from tars_panel import Panel, text

panel = Panel()  # $TARS_PANEL, or give it a URL
try:
    with panel.live(minutes=None, name="a clock") as canvas:
        while True:
            now = time.localtime()
            frame = text.words(f"{now.tm_hour:02}:{now.tm_min:02}", font="clean", colours=["#7ad7ff"])
            frame[60:62, 2 : 2 + now.tm_sec] = (40, 90, 160)  # the seconds, along the bottom
            canvas.show(frame)
            time.sleep(1 - time.time() % 1)
except KeyboardInterrupt:
    panel.back_to_tank()
