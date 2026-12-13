"""Image recognition blocks: search for template images inside the target window."""
from __future__ import annotations

import time
from dataclasses import dataclass

from ..interpreter import MacroError, eval_input, field, to_number, to_text
from ..vision import Match, Region, find_template, is_black
from .input_blocks import _button
from .registry import statement, value

POLL_SECONDS = 0.1
BLACK_HINT = ("The window capture is black: the window isn't drawing. Windows doesn't draw minimized windows, "
              "and some programs stop drawing while their window is on another virtual desktop or the PC is locked. "
              "Keep the window on the desktop you're looking at, or try Foreground mode.")


@dataclass
class ImageOptions:
    template: str
    confidence: float
    use_color: bool
    region: Region


def _num_field(block, name, default=0.0) -> float:
    try:
        return to_number(field(block, name, default))
    except ValueError:
        return default


def image_options(block) -> ImageOptions:
    conf = min(0.99, max(0.50, _num_field(block, "CONFIDENCE", 0.85)))
    rw = int(_num_field(block, "RW"))
    region = None
    if rw > 0:
        region = (int(_num_field(block, "RX")), int(_num_field(block, "RY")), rw, int(_num_field(block, "RH")))
    return ImageOptions(
        template=to_text(field(block, "TEMPLATE", "")).strip(),
        confidence=conf,
        use_color=str(field(block, "COLOR", "FALSE")).upper() == "TRUE",
        region=region,
    )


def look(ctx, block) -> Match | None:
    opts = image_options(block)
    if not opts.template:
        raise MacroError(block.get("id", ""), "Pick a template")
    try:
        template = ctx.storage.load_template(opts.template)
    except (FileNotFoundError, ValueError):
        raise MacroError(block.get("id", ""), f"Template '{opts.template}' not found") from None
    frame = ctx.screen.grab()
    if is_black(frame) and "black" not in ctx.warned:
        ctx.warned.add("black")
        ctx.log(BLACK_HINT, "warning")
    m = find_template(frame, template, opts.confidence, opts.use_color, opts.region)
    if m is not None:
        ctx.last_match = m
    return m


def look_until(ctx, block, seconds: float) -> Match | None:
    deadline = time.monotonic() + max(0.0, seconds)
    while True:
        m = look(ctx, block)
        if m is not None:
            return m
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        ctx.sleep(min(POLL_SECONDS, remaining))


def _seconds_text(s: float) -> str:
    return to_text(float(s))


@value("image_found")
def image_found(ctx, block):
    return look(ctx, block) is not None


@value("image_appears")
def image_appears(ctx, block):
    return look_until(ctx, block, to_number(eval_input(ctx, block, "SECONDS", 0))) is not None


@statement("image_wait")
def image_wait(ctx, block):
    timeout = to_number(eval_input(ctx, block, "TIMEOUT", 10))
    if look_until(ctx, block, timeout) is None:
        name = image_options(block).template
        msg = f"'{name}' did not appear within {_seconds_text(timeout)} s"
        if field(block, "ON_TIMEOUT", "continue") == "stop":
            raise MacroError(block.get("id", ""), msg)
        ctx.log(msg, "warning")


@statement("image_click")
def image_click(ctx, block):
    m = look(ctx, block)
    if m is None:
        msg = f"'{image_options(block).template}' not found"
        if field(block, "ON_MISSING", "skip") == "stop":
            raise MacroError(block.get("id", ""), msg)
        return  # skipped quietly (user request: no log line for this)
    button = _button(block)
    ox, oy = int(_num_field(block, "OFFSET_X")), int(_num_field(block, "OFFSET_Y"))
    ctx.input.move(m.x + ox, m.y + oy)
    ctx.input.click(button, 1)


def _last(ctx, block) -> Match:
    if ctx.last_match is None:
        raise MacroError(block.get("id", ""), "No image has been matched yet")
    return ctx.last_match


@value("match_x")
def match_x(ctx, block):
    return float(_last(ctx, block).x)


@value("match_y")
def match_y(ctx, block):
    return float(_last(ctx, block).y)
