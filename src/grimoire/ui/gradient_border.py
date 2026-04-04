"""Gradient border widgets for the prompt input.

Renders box-drawing border characters with per-character gradient coloring
based on API usage, matching Claude Code's usage fill behavior.
"""

from __future__ import annotations

from rich.style import Style
from rich.text import Text
from textual.widgets import Static

# 4-stop gradient: green -> yellow -> orange -> red
GRADIENT_STOPS: list[tuple[float, tuple[int, int, int]]] = [
    (0.00, (78, 186, 101)),
    (0.33, (255, 193, 7)),
    (0.66, (237, 115, 22)),
    (1.00, (220, 38, 38)),
]

COLOR_UNFOCUSED = (136, 136, 136)
COLOR_FOCUSED = (200, 200, 200)


def _lerp_rgb(
    a: tuple[int, int, int], b: tuple[int, int, int], t: float
) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        round(a[0] + (b[0] - a[0]) * t),
        round(a[1] + (b[1] - a[1]) * t),
        round(a[2] + (b[2] - a[2]) * t),
    )


def _usage_gradient_color(t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    for i in range(len(GRADIENT_STOPS) - 1):
        pos_a, color_a = GRADIENT_STOPS[i]
        pos_b, color_b = GRADIENT_STOPS[i + 1]
        if t <= pos_b:
            seg_t = (t - pos_a) / (pos_b - pos_a) if pos_b > pos_a else 0.0
            return _lerp_rgb(color_a, color_b, seg_t)
    return GRADIENT_STOPS[-1][1]


def _rgb_style(r: int, g: int, b: int) -> Style:
    return Style(color=f"rgb({r},{g},{b})")


def _build_gradient_border(
    left_char: str,
    fill_char: str,
    right_char: str,
    width: int,
    fill_ratio: float,
    focused: bool,
) -> Text:
    if width < 2:
        return Text("")

    inner_width = width - 2
    border_str = left_char + fill_char * inner_width + right_char
    text = Text(border_str)

    default_rgb = COLOR_FOCUSED if focused else COLOR_UNFOCUSED
    total_len = len(border_str)
    fill_end = round(max(0.0, min(1.0, fill_ratio)) * total_len)

    # Style filled region with gradient
    for i in range(fill_end):
        if fill_ratio > 0:
            t = i / (total_len - 1) if total_len > 1 else 0.0
            r, g, b = _usage_gradient_color(t)
            text.stylize(_rgb_style(r, g, b), i, i + 1)

    # Style unfilled region in one call
    if fill_end < total_len:
        r, g, b = default_rgb
        text.stylize(_rgb_style(r, g, b), fill_end, total_len)

    return text


class _GradientBorder(Static):
    """Base class for gradient border lines."""

    DEFAULT_CSS = """
    _GradientBorder {
        height: 1;
        margin: 0;
        padding: 0;
    }
    """

    _left_char: str
    _fill_char: str = "\u2500"
    _right_char: str

    def __init__(self, **kwargs) -> None:
        super().__init__("", **kwargs)
        self._fill_ratio: float = 0.0
        self._focused: bool = False

    def on_resize(self) -> None:
        self._redraw()

    def update_fill_ratio(self, ratio: float) -> None:
        if ratio != self._fill_ratio:
            self._fill_ratio = ratio
            self._redraw()

    def update_focused(self, focused: bool) -> None:
        if focused != self._focused:
            self._focused = focused
            self._redraw()

    def _redraw(self) -> None:
        width = self.size.width
        if width > 0:
            text = _build_gradient_border(
                self._left_char, self._fill_char, self._right_char,
                width, self._fill_ratio, self._focused,
            )
            self.update(text)


class GradientBorderTop(_GradientBorder):
    """Top border line: box-drawing with usage gradient."""

    DEFAULT_CSS = """
    GradientBorderTop {
        height: 1;
        margin: 0;
        padding: 0;
    }
    """

    _left_char = "\u256d"
    _right_char = "\u256e"


class GradientBorderBottom(_GradientBorder):
    """Bottom border line: box-drawing with usage gradient."""

    DEFAULT_CSS = """
    GradientBorderBottom {
        height: 1;
        margin: 0;
        padding: 0;
    }
    """

    _left_char = "\u2570"
    _right_char = "\u256f"
