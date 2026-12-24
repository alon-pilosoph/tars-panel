"""What can go wrong, each with a message fit to show whoever asked."""


class PanelError(RuntimeError):
    """The panel didn't do it: it doesn't answer, won't take the key, or said no."""


class TextError(ValueError):
    """Why the words can't be written."""


class PictureError(ValueError):
    """Why that can't be shown as a picture."""


class PaintError(RuntimeError):
    """The image model didn't paint it."""
