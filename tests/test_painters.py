import base64
import io
import json
from types import SimpleNamespace

import httpx
import numpy as np
import openai
import pytest
from PIL import Image

from tars_panel import OpenAIImages, PaintError, Panel, RetroDiffusion

ART = np.zeros((64, 64, 3), np.uint8)
ART[20:40, 20:40] = (255, 120, 0)


def encoded(size: int = 64) -> str:
    out = io.BytesIO()
    Image.fromarray(ART).resize((size, size), Image.Resampling.NEAREST).save(out, "PNG")
    return base64.b64encode(out.getvalue()).decode()


def retro(*states, first=200):
    """Retro Diffusion, answering with each of these in turn."""
    asked, left = [], list(states)

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        if request.method == "POST":
            return httpx.Response(first, json={"task_id": "t1"})
        return httpx.Response(200, json=left.pop(0))

    client = httpx.Client(transport=httpx.MockTransport(answer))
    return RetroDiffusion("secret", client=client, sleep=lambda _: None), asked


def test_retro_diffusion(output):
    done = {"status": "succeeded", "result": {"base64_images": [encoded()], "balance_cost": 0.1, "model": "rd_core"}}
    painter, asked = retro({"status": "running"}, done)
    with Panel(output) as panel:
        picture = panel.draw("a fox", painter)
        assert np.array_equal(output.shown[-1], ART) and panel.status().what == "a fox"
    assert (picture.painting.cost, picture.painting.prompt) == (0.1, "a fox")
    assert picture.painting.usage == {"service": "retrodiffusion", "model": "rd_core", "images": 1}
    body = json.loads(asked[0].content)
    assert body["width"] == body["height"] == 64 and body["prompt"] == "a fox"
    assert asked[0].headers["X-RD-Token"] == "secret" and asked[0].headers["Idempotency-Key"]


@pytest.mark.parametrize(
    ("states", "first", "why"),
    [
        ([{"status": "failed", "error": {"message": "no credit"}}], 200, "no credit"),
        ([{"status": "succeeded", "result": {}}], 200, "no picture"),
        ([], 402, "402"),
    ],
)
def test_retro_diffusion_doesnt(states, first, why):
    with pytest.raises(PaintError, match=why) as e:
        retro(*states, first=first)[0].paint("a fox")
    assert "secret" not in str(e.value)


def fake_openai(data, error=None):
    asked = []

    def call(**args):
        asked.append(args)
        if error:
            raise error
        return SimpleNamespace(data=data, usage=SimpleNamespace(input_tokens=50, output_tokens=900))

    return SimpleNamespace(images=SimpleNamespace(generate=call, edit=call)), asked


def test_openai():
    client, asked = fake_openai([SimpleNamespace(b64_json=encoded(1024))])
    painter = OpenAIImages(client)
    painting = painter.paint("a fox")
    assert "64x64 grid" in asked[0]["prompt"] and "a fox" in asked[0]["prompt"]
    assert painting.usage["output"] == 900 and painting.usage["reported"]
    from tars_panel.panel import make

    make("as astronauts", painter, base64.b64decode(encoded(2000)))
    _, sent, kind = asked[1]["image"]
    assert kind == "image/png" and max(Image.open(io.BytesIO(sent)).size) == 1536


def test_openai_doesnt():
    with pytest.raises(PaintError, match="no picture"):
        OpenAIImages(fake_openai([])[0]).paint("a fox")
    with pytest.raises(PaintError, match="didn't draw it"):
        OpenAIImages(fake_openai(None, openai.OpenAIError("policy"))[0]).paint("a fox")


def test_a_photo_needs_one_that_takes_them():
    from tars_panel.panel import make

    with pytest.raises(ValueError, match="can't start from a photo"):
        make("a cartoon", retro()[0], b"photo")
