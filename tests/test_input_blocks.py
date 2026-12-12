import pytest

from blockmacro.interpreter import MacroError, run_workspace
from tests.helpers import blk, log, make_ctx, num, txt, val, workspace


def run(*body):
    ctx, fake, logs = make_ctx()
    run_workspace(ctx, workspace(*body))
    return fake.calls, logs


def xy(**kw):
    return {k: val(num(v)) for k, v in kw.items()}


def test_mouse_move_rounds():
    calls, _ = run(blk("mouse_move", inputs=xy(X=10.4, Y=20.6)))
    assert calls == [("move", 10, 21)]


def test_mouse_click():
    calls, _ = run(blk("mouse_click", fields={"BUTTON": "middle", "COUNT": "2"}))
    assert calls == [("click", "middle", 2)]


def test_mouse_click_at():
    calls, _ = run(blk("mouse_click_at", fields={"BUTTON": "right", "COUNT": "2"}, inputs=xy(X=10.4, Y=20.6)))
    assert calls == [("move", 10, 21), ("click", "right", 2)]


def test_mouse_button_down_up():
    calls, _ = run(blk("mouse_button", fields={"BUTTON": "left", "ACTION": "down"}),
                   blk("mouse_button", fields={"BUTTON": "left", "ACTION": "up"}))
    assert calls == [("button_down", "left"), ("button_up", "left")]


def test_mouse_drag():
    calls, _ = run(blk("mouse_drag", inputs=xy(X1=1, Y1=2, X2=30, Y2=40)))
    assert calls == [("move", 1, 2), ("button_down", "left"), ("move", 30, 40), ("button_up", "left")]


def test_mouse_scroll():
    calls, _ = run(blk("mouse_scroll", inputs=xy(CLICKS=-3)))
    assert calls == [("scroll", -3)]


def test_mouse_x_after_move():
    _, logs = run(blk("mouse_move", inputs=xy(X=15, Y=7)), log(blk("mouse_x")), log(blk("mouse_y")))
    assert [t for t, _ in logs] == ["15", "7"]


def test_key_press():
    calls, _ = run(blk("key_press", fields={"KEY": "Enter"}))
    assert calls == [("press", "enter")]


def test_key_hold():
    calls, _ = run(blk("key_hold", fields={"KEY": "w", "ACTION": "down"}),
                   blk("key_hold", fields={"KEY": "w", "ACTION": "up"}))
    assert calls == [("key_down", "w"), ("key_up", "w")]


def test_key_combo():
    calls, _ = run(blk("key_combo", fields={"COMBO": "ctrl+shift+s"}))
    assert calls == [("hotkey", ("ctrl", "shift", "s"))]


def test_key_type():
    calls, _ = run(blk("key_type", inputs={"TEXT": val(txt("héllo 1"))}))
    assert calls == [("type_text", "héllo 1")]


def test_unknown_key_errors_on_block():
    b = blk("key_press", fields={"KEY": "banana"})
    with pytest.raises(MacroError) as e:
        run(b)
    assert e.value.block_id == b["id"] and "Unknown key 'banana'" in e.value.message


def test_bad_button_errors():
    b = blk("mouse_click", fields={"BUTTON": "side", "COUNT": "1"})
    with pytest.raises(MacroError, match="Unknown mouse button"):
        run(b)
