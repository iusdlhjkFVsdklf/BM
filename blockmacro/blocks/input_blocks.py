"""Mouse and keyboard blocks. Coordinates are target-window coordinates."""
from __future__ import annotations

from ..input_backends import BUTTONS
from ..interpreter import eval_input, field, to_number, to_text
from ..keys import check_key, parse_combo
from .registry import statement, value


def _int(ctx, block, name) -> int:
    return int(round(to_number(eval_input(ctx, block, name, 0))))


def _button(block) -> str:
    b = str(field(block, "BUTTON", "left")).lower()
    if b not in BUTTONS:
        raise ValueError(f"Unknown mouse button '{b}'")
    return b


def _count(block) -> int:
    return 2 if str(field(block, "COUNT", "1")) == "2" else 1


@statement("mouse_move")
def mouse_move(ctx, block):
    ctx.input.move(_int(ctx, block, "X"), _int(ctx, block, "Y"))


@statement("mouse_click")
def mouse_click(ctx, block):
    ctx.input.click(_button(block), _count(block))


@statement("mouse_click_at")
def mouse_click_at(ctx, block):
    button, count = _button(block), _count(block)
    ctx.input.move(_int(ctx, block, "X"), _int(ctx, block, "Y"))
    ctx.input.click(button, count)


@statement("mouse_button")
def mouse_button(ctx, block):
    button = _button(block)
    if field(block, "ACTION", "down") == "up":
        ctx.input.button_up(button)
    else:
        ctx.input.button_down(button)


@statement("mouse_drag")
def mouse_drag(ctx, block):
    x1, y1 = _int(ctx, block, "X1"), _int(ctx, block, "Y1")
    x2, y2 = _int(ctx, block, "X2"), _int(ctx, block, "Y2")
    ctx.input.move(x1, y1)
    ctx.input.button_down("left")
    ctx.sleep(0.05)
    ctx.input.move(x2, y2)
    ctx.input.button_up("left")


@statement("mouse_scroll")
def mouse_scroll(ctx, block):
    ctx.input.scroll(_int(ctx, block, "CLICKS"))


@value("mouse_x")
def mouse_x(ctx, block):
    return float(ctx.input.position()[0])


@value("mouse_y")
def mouse_y(ctx, block):
    return float(ctx.input.position()[1])


@statement("key_press")
def key_press(ctx, block):
    ctx.input.press(check_key(field(block, "KEY", "")))


@statement("key_hold")
def key_hold(ctx, block):
    key = check_key(field(block, "KEY", ""))
    if field(block, "ACTION", "down") == "up":
        ctx.input.key_up(key)
    else:
        ctx.input.key_down(key)


@statement("key_combo")
def key_combo(ctx, block):
    ctx.input.hotkey(parse_combo(field(block, "COMBO", "")))


@statement("key_type")
def key_type(ctx, block):
    ctx.input.type_text(to_text(eval_input(ctx, block, "TEXT", "")))
