# How it works

```
your programs ──┐
tars-panel CLI ─┼─ Unix socket ─ server ─ player ─ output ─ the panel
a web page ─────┘                          │
                                         tank, stills
```

- **`tank/`** is the fish tank and nothing else: `step(dt)`, `frame()`. No I/O, no clock, no threads.
- **`text.py`** and **`pictures.py`** make frames from words and images.
- **`player.py`** decides what's shown, and is the only thing that talks to the panel. Two layers: the tank, and over it
  one still for a time. Whoever asks waits until the panel has really shown it, or hears why not.
- **`outputs/`** is a class for each kind of panel.
- **`server.py`** is the player in a process of its own, for sharing.
- **`panel.py`** is what you import.

## Sharing a panel

A panel can be driven by one connection at a time, but a house has several things that want it. So the first program
to ask for something starts a server (`python -m tars_panel.server`), and the rest find it:

- They meet at a Unix socket in a folder only your user can open (`/run/user/UID/tars-panel-UID`, or the temporary
  folder where there's none). There's one a panel; a lock file decides who owns it when several start at once.
- The key is passed to it through a pipe, so it's never on a command line.
- It ends 30 seconds after there's nothing to show and nobody asking.
- Told to end (`SIGTERM`), it darkens the panel first. A crash leaves the panel as it was: the ESP32 firmware goes dark
  within the hour, and the next program to ask starts a new server.

A service that's locked down (`PrivateTmp`, `ProtectHome`) can write to neither, or has a temporary folder nobody else
sees, and each would start a server of its own: give them all the same `Panel(..., folder=...)`, or `TARS_PANEL_FOLDER`,
somewhere they can all write.

Under systemd, the server belongs to the service that started it and ends when that's restarted. To have it outlive
them, run `tars-panel serve` as a service of its own.

`Panel(..., shared=False)` does without all this: the player runs in your program, and `close()` darkens the panel.

## When the panel goes away

What was asked for while it's gone fails, with the reason. What was already showing is kept, and tried again every 5
seconds: after a power cut the fish are back by themselves. `status().error` says what's wrong meanwhile.

## Another kind of panel

Subclass `Output`, and give it to `Panel`:

```python
from tars_panel import Output, Panel, PanelError


class MyMatrix(Output):
    size = (64, 64)

    def show(self, frame):  # 64x64x3 uint8; self.fitted(frame) for other sizes
        ...  # raise PanelError("why") when it doesn't work

    def clear(self): ...


with Panel(MyMatrix()) as panel:
    panel.tank()
```

`brightness`, `keep`, `rest` and `close` are there to override too. Your own output runs in your program; one that would
suit others deserves a URL in `outputs/__init__.py`, and a pull request.
