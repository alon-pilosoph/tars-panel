"""The command line: everything the panel can do, by hand or from a script."""

import argparse
import logging
import os
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from . import __version__, pictures, text
from .errors import PaintError, PanelError, PictureError, TextError
from .outputs import Terminal
from .painters import OpenAIImages, RetroDiffusion
from .panel import FOLDER, KEY, PICTURE_MINUTES, URL, WORDS_MINUTES, Panel, make
from .player import Player, Status
from .tank import HABITATS, Tank

RETRO_KEY, OPENAI_KEY = "RETRO_DIFFUSION_API_KEY", "OPENAI_API_KEY"


def _minutes(value: str) -> float | None:
    """0 is until something else."""
    minutes = float(value)
    if minutes < 0:
        raise argparse.ArgumentTypeError("minutes can't be negative")
    return minutes or None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tars-panel",
        description="A live fish tank, words, pictures and drawings on a 64x64 LED matrix.",
        epilog=f"The panel is --panel, or ${URL}; its key, if it has one, ${KEY}. `tars-panel demo` needs neither.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--panel", help="its URL: tcp://tars-panel.local, wled://192.0.2.10, rpi://, terminal://")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def command(name: str, run: Callable[[argparse.Namespace], int | None], about: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=about, description=about)
        sub.set_defaults(run=run)
        return sub

    def minutes(sub: argparse.ArgumentParser, usual: float | None) -> None:
        said = f"{usual:g}" if usual else "until something else"
        sub.add_argument("--minutes", type=_minutes, default=usual, help=f"how long (0: until something else; {said})")

    def a_tank(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("place", nargs="*", help="where (tars-panel places); none: a surprise")
        sub.add_argument("--seed", type=int, help="the same tank again")

    sub = command("demo", _demo, "a fish tank in this terminal, until Ctrl+C")
    a_tank(sub)
    sub = command("tank", _tank, "turn the fish tank on, a new one each time")
    a_tank(sub)
    minutes(sub, None)
    command("feed", _feed, "feed the fish")
    sub = command("words", _words, "write a few words")
    sub.add_argument("words", nargs="+")
    sub.add_argument("--font", default=text.DEFAULT_FONT, help="which (tars-panel fonts)")
    sub.add_argument("--colour", "--color", action="append", help="by name or #rrggbb; again for the next line")
    minutes(sub, WORDS_MINUTES)
    sub = command("picture", _picture, "show an image file")
    sub.add_argument("file", type=Path)
    sub.add_argument("--kind", choices=("auto", "photo", "art"), default="auto")
    minutes(sub, PICTURE_MINUTES)
    sub = command("draw", _draw, f"have an image model draw it (it costs money: ${RETRO_KEY} or ${OPENAI_KEY})")
    sub.add_argument("goal", nargs="+")
    sub.add_argument("--photo", type=Path, help="start from this photo (OpenAI only)")
    sub.add_argument("--save", type=Path, help="keep it, as a 64x64 PNG")
    minutes(sub, PICTURE_MINUTES)
    command("off", _off, "all dark")
    command("status", _status, "what it's showing")
    command("places", _places, "where the fish tank can be")
    command("fonts", _fonts, "what words can be written in")
    sub = command("gif", _gif, "save a fish tank as a GIF, as the LEDs would show it")
    sub.add_argument("file", type=Path)
    a_tank(sub)
    sub.add_argument("--seconds", type=float, default=8)
    sub.add_argument("--fps", type=int, default=15)
    command("serve", _serve, "own the panel in this process, saying what goes wrong (otherwise it's started for you)")
    return parser


def _place(args: argparse.Namespace) -> str | None:
    return " ".join(args.place) or None


def _panel(args: argparse.Namespace) -> Panel:
    return Panel(args.panel)


def _say(status: Status) -> None:
    if status.showing is None:
        print("dark")
    elif status.showing == "tank":
        print(f"{status.tank}: {', '.join(status.cast)} (seed {status.seed})")
    else:
        print(status.what + (f" (the fish tank is on under it: {status.tank})" if status.tank else ""))
    if status.until:
        print(f"until {time.strftime('%H:%M', time.localtime(status.until))}")
    if status.error:
        print(f"but {status.error}")


def _demo(args: argparse.Namespace) -> None:
    player = Player(Terminal())
    try:
        player.tank(_place(args), seed=args.seed)
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        player.close()


def _tank(args: argparse.Namespace) -> None:
    _say(_panel(args).tank(_place(args), args.minutes, args.seed))


def _feed(args: argparse.Namespace) -> None:
    _say(_panel(args).feed())


def _words(args: argparse.Namespace) -> None:
    colours = args.colour or text.DEFAULT_COLOURS
    _say(_panel(args).words(" ".join(args.words).replace("\\n", "\n"), args.font, colours, args.minutes))


def _picture(args: argparse.Namespace) -> None:
    _say(_panel(args).picture(args.file, args.minutes, args.kind, args.file.name))


def _draw(args: argparse.Namespace) -> None:
    retro, openai = os.environ.get(RETRO_KEY), os.environ.get(OPENAI_KEY)
    goal, panel = " ".join(args.goal), _panel(args)
    if args.photo:
        if not openai:
            raise PaintError(f"starting from a photo needs ${OPENAI_KEY}")
        painting = make(goal, OpenAIImages(openai), args.photo.read_bytes())
    elif retro:
        painting = make(goal, RetroDiffusion(retro))
    elif openai:
        painting = make(goal, OpenAIImages(openai))
    else:
        raise PaintError(f"drawing needs a key: ${RETRO_KEY} (retrodiffusion.ai) or ${OPENAI_KEY}")
    frame = pictures.pixel_art(painting.image)
    if args.save:  # first: it's paid for, whatever the panel says
        args.save.write_bytes(pictures.png(frame))
    if painting.cost is not None:
        print(f"${painting.cost:.2f}")
    _say(panel.picture(frame, args.minutes, name=goal))


def _off(args: argparse.Namespace) -> None:
    _say(_panel(args).off())


def _status(args: argparse.Namespace) -> None:
    _say(_panel(args).status())


def _places(args: argparse.Namespace) -> None:
    wide = max(map(len, HABITATS))
    for name, habitat in HABITATS.items():
        print(f"{name:{wide}}  {habitat.about}")


def _fonts(args: argparse.Namespace) -> None:
    known = text.fonts()
    wide = max(map(len, known))
    for name, what in known.items():
        print(f"{name:{wide}}  {what} (from {text.font_source(name)})")


def _gif(args: argparse.Namespace) -> None:
    import io

    from PIL import Image

    tank = Tank(_place(args), args.seed)
    tank.step(5)
    frames = []
    for _ in range(max(1, round(args.seconds * args.fps))):
        tank.step(1 / args.fps)
        frames.append(Image.open(io.BytesIO(pictures.preview(tank.frame(), cell=6))).convert("RGB"))
    strip = Image.new("RGB", (frames[0].width, frames[0].height * 4))  # one set of colours, or it flickers
    for i in range(4):
        strip.paste(frames[i * (len(frames) - 1) // 3], (0, i * frames[0].height))
    palette = strip.quantize(255)
    first, *rest = (f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames)
    first.save(args.file, save_all=True, append_images=rest, duration=round(1000 / args.fps), loop=0)
    print(f"{args.file}: {tank.place}, {', '.join(tank.cast)}")


def _serve(args: argparse.Namespace) -> int:
    from .server import serve

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    url = args.panel or os.environ.get(URL)
    if not url:
        raise ValueError(f"which panel? --panel, or ${URL}")
    ready = lambda: print(f"serving {url}; Ctrl+C darkens it and ends", flush=True)
    folder = os.environ.get(FOLDER)
    if serve(url, os.environ.get(KEY), ready, float("inf"), Path(folder) if folder else None):
        return 0
    print("another process is serving it already", file=sys.stderr)
    return 1


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return args.run(args) or 0
    except (PaintError, PanelError, PictureError, TextError, ValueError, OSError) as e:
        print(f"tars-panel: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
