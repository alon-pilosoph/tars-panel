"""A live fish tank, words, pictures and live drawing on a 64x64 LED matrix.

from tars_panel import Panel

panel = Panel("tcp://tars-panel.local", key="...")
panel.tank("koi pond")
panel.words("Dinner!", font="Jersey", colours=["orange"])
"""

from .errors import PaintError, PanelError, PictureError, TextError
from .outputs import Output
from .painters import OpenAIImages, Painting, RetroDiffusion
from .panel import Canvas, Panel, Picture
from .player import Status
from .tank import HABITATS, SPECIES, Tank
from .text import fonts

__version__ = "0.1.0"
__all__ = [
    "HABITATS",
    "SPECIES",
    "Canvas",
    "OpenAIImages",
    "Output",
    "PaintError",
    "Painting",
    "Panel",
    "PanelError",
    "Picture",
    "PictureError",
    "RetroDiffusion",
    "Status",
    "Tank",
    "TextError",
    "fonts",
]
