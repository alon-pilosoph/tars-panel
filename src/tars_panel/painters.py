"""Who paints what you ask for. Each costs money and needs your own key; nothing here is used unless you pass it to
`Panel.draw`. Anything with the same methods will do."""

import base64
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol

from .errors import PaintError
from .tank.palette import N

if TYPE_CHECKING:
    import httpx
    from openai import OpenAI

_GRID = (
    f"Draw on an exact {N}x{N} grid: the 1024x1024 image is {N} columns and {N} rows of solid 16x16-pixel squares, "
    "every square one flat color, no anti-aliasing, no border, no text unless asked for. Every feature at least 2 "
    "squares thick."
)
_STYLE = f"retro pixel art for a {N}x{N} LED matrix, in a limited palette of about 8 to 12 colors"


@dataclass(frozen=True)
class Painting:
    """An image as it came from the model, before it's fitted to the panel."""

    image: bytes
    painter: str
    prompt: str
    cost: float | None = None  # in dollars, when the service says
    usage: dict[str, Any] = field(default_factory=dict)  # what the service counted: model, tokens, images


class Painter(Protocol):
    name: str

    def paint(self, goal: str) -> Painting: ...


class Redrawer(Protocol):
    """One that can also start from a photo."""

    name: str

    def redraw(self, goal: str, photo: bytes) -> Painting: ...


class RetroDiffusion:
    """Retro Diffusion (retrodiffusion.ai), a pixel art model: true 64x64, about 10 seconds, $0.10 with RD Core. Your
    words are sent as they are, for its own prompt writer to fill in."""

    URL = "https://api.retrodiffusion.ai/v2/inferences"

    def __init__(
        self,
        key: str,
        style: str = "rd_core__default",
        timeout: float = 120,
        client: "httpx.Client | None" = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        try:
            import httpx
        except ImportError:
            raise PaintError("Retro Diffusion needs httpx: pip install 'tars-panel[draw]'") from None
        self._key, self.style, self._timeout, self._sleep = key, style, timeout, sleep
        self._http = client or httpx.Client(timeout=30)
        self.name = f"Retro Diffusion, {style}"

    def paint(self, goal: str) -> Painting:
        import httpx

        body = {"prompt": goal, "prompt_style": self.style, "width": N, "height": N, "num_images": 1}
        # The same idempotency key on a retry gets the same task, never a second charge.
        headers = {"X-RD-Token": self._key, "Idempotency-Key": str(uuid.uuid4())}
        try:
            asked = self._http.post(self.URL, headers=headers, json=body).raise_for_status().json()
            state = self._wait(f"{self.URL}/tasks/{asked['task_id']}")
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise PaintError(f"Retro Diffusion didn't draw it: {e}") from e
        if state.get("status") != "succeeded":
            why = (state.get("error") or {}).get("message") or state.get("status")
            raise PaintError(f"Retro Diffusion didn't draw it: {why}")
        result = state.get("result") or {}
        images = result.get("base64_images") or []
        if not images:
            raise PaintError("Retro Diffusion answered with no picture")
        usage = {
            "service": "retrodiffusion",
            "model": result.get("model") or self.style.partition("__")[0],
            "images": 1,
        }
        return Painting(base64.b64decode(images[0]), self.name, goal, result.get("balance_cost"), usage)

    def _wait(self, task: str) -> dict[str, Any]:
        deadline = time.monotonic() + self._timeout
        while True:
            state = self._http.get(task, headers={"X-RD-Token": self._key}).raise_for_status().json()
            if state.get("status") not in ("accepted", "pending", "running"):
                return state
            if time.monotonic() > deadline:
                raise PaintError("Retro Diffusion took too long, so no picture this time")
            self._sleep(1.5)


class OpenAIImages:
    """OpenAI's image model, asked for pixel art on a 64x64 grid (it doesn't keep to it exactly: pictures.pixel_art
    reads it). About 20 seconds and a few cents. It can redraw a photo too, keeping who and what is in it."""

    def __init__(self, client: "OpenAI | str", model: str = "gpt-image-2.6-sunburst", quality: str = "medium"):
        try:
            import openai
        except ImportError:
            raise PaintError("OpenAI needs its package: pip install 'tars-panel[openai]'") from None
        self._client: OpenAI = (
            openai.OpenAI(api_key=client, timeout=120, max_retries=1) if isinstance(client, str) else client
        )
        self.model, self.quality = model, quality
        self.name = f"OpenAI, {model}"

    def paint(self, goal: str) -> Painting:
        prompt = f"Draw {_STYLE}. {_GRID} Subject: {goal}."
        return self._ask(prompt, self._client.images.generate)

    def redraw(self, goal: str, photo: bytes) -> Painting:
        prompt = (
            f"Redraw the given photo as {_STYLE}. {_GRID} Keep who and what is in the photo recognizable: the same "
            "people (faces, hair, glasses, beards, skin tones, clothes and their colors), animals and things, in the "
            f"same poses; crop to what matters, so faces fill the square. What to make of it: {goal}."
        )
        return self._ask(prompt, self._client.images.edit, image=("photo.png", _as_png(photo), "image/png"))

    def _ask(self, prompt: str, call: Callable[..., Any], **more: Any) -> Painting:
        from openai import OpenAIError

        try:
            answer = call(model=self.model, prompt=prompt, size="1024x1024", quality=self.quality, n=1, **more)
        except OpenAIError as e:
            raise PaintError(f"OpenAI didn't draw it: {e}") from e
        data = answer.data[0].b64_json if answer.data else None
        if not data:
            raise PaintError("OpenAI answered with no picture")
        counted = getattr(answer, "usage", None)
        usage = {
            "service": "openai",
            "model": self.model,
            "images": 1,
            "input": int(getattr(counted, "input_tokens", 0) or 0),
            "output": int(getattr(counted, "output_tokens", 0) or 0),
            "reported": counted is not None,
        }
        return Painting(base64.b64decode(data), self.name, prompt, None, usage)


def _as_png(photo: bytes) -> bytes:
    """The photo upright, as a PNG no bigger than the model works at."""
    import io

    from .pictures import _open

    image = _open(photo)
    image.thumbnail((1536, 1536))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()
