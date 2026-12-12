import numpy as np
import pytest

from blockmacro.interpreter import MacroError, run_workspace
from tests.helpers import (blk, img_block, log, make_ctx, num, scene_with_patch, stmt, texts, val,
                           workspace)

SCENE, PATCH = scene_with_patch()
BLANK = np.full((200, 300, 3), 40, np.uint8)


def run(frames, *body):
    ctx, fake, logs = make_ctx(frames=frames)
    ctx.storage.save_template("btn", PATCH)
    run_workspace(ctx, workspace(*body))
    return ctx, fake, logs


def test_if_image_found_clicks_it():
    cond = blk("controls_if", inputs={"IF0": val(img_block("image_found")),
                                      "DO0": stmt(img_block("image_click", BUTTON="left", OFFSET_X=0, OFFSET_Y=0,
                                                            ON_MISSING="skip"))})
    _, fake, _ = run([SCENE], cond)
    assert fake.calls == [("move", 65, 50), ("click", "left", 1)]


def test_image_found_false_and_sets_no_match():
    _, _, logs = run([BLANK], log(img_block("image_found")))
    assert texts(logs) == ["false"]


def test_image_appears_on_third_frame():
    ctx, _, logs = run([BLANK, BLANK, SCENE], log(img_block("image_appears", inputs={"SECONDS": val(num(5))})))
    assert texts(logs) == ["true"]
    assert ctx.screen.grabs == 3


def test_image_appears_times_out_false():
    _, _, logs = run([BLANK], log(img_block("image_appears", inputs={"SECONDS": val(num(0.2))})))
    assert texts(logs) == ["false"]


def test_image_wait_timeout_stop():
    b = img_block("image_wait", inputs={"TIMEOUT": val(num(0.3))}, ON_TIMEOUT="stop")
    with pytest.raises(MacroError, match="did not appear within") as e:
        run([BLANK], b)
    assert e.value.block_id == b["id"]


def test_image_wait_timeout_continue_logs_warning():
    _, _, logs = run([BLANK], img_block("image_wait", inputs={"TIMEOUT": val(num(0.1))}, ON_TIMEOUT="continue"),
                     log(blk("text", fields={"TEXT": "after"})))
    assert any("did not appear" in t for t in texts(logs, "warning"))
    assert texts(logs) == ["after"]


def test_image_wait_found_then_match_xy():
    _, _, logs = run([BLANK, SCENE], img_block("image_wait", inputs={"TIMEOUT": val(num(5))}, ON_TIMEOUT="stop"),
                     log(blk("match_x")), log(blk("match_y")))
    assert texts(logs) == ["65", "50"]


def test_image_click_missing_skip_logs_warning():
    _, fake, logs = run([BLANK], img_block("image_click", BUTTON="left", OFFSET_X=0, OFFSET_Y=0, ON_MISSING="skip"))
    assert fake.calls == []
    assert any("not found" in t for t in texts(logs, "warning"))


def test_image_click_missing_stop():
    with pytest.raises(MacroError, match="'btn' not found"):
        run([BLANK], img_block("image_click", BUTTON="left", OFFSET_X=0, OFFSET_Y=0, ON_MISSING="stop"))


def test_missing_template_errors_on_block():
    b = img_block("image_found", template="deleted")
    with pytest.raises(MacroError) as e:
        run([SCENE], log(b))
    assert e.value.block_id == b["id"] and "Template 'deleted' not found" in e.value.message


def test_empty_template_name():
    with pytest.raises(MacroError, match="Pick a template"):
        run([SCENE], log(img_block("image_found", template="")))


def test_region_and_offset():
    _, fake, _ = run([SCENE], img_block("image_click", BUTTON="right", OFFSET_X=5, OFFSET_Y=-5, ON_MISSING="stop",
                                        RX=30, RY=30, RW=100, RH=60))
    assert fake.calls == [("move", 70, 45), ("click", "right", 1)]


def test_region_excluding_image():
    _, _, logs = run([SCENE], log(img_block("image_found", RX=150, RY=100, RW=100, RH=80)))
    assert texts(logs) == ["false"]


def test_confidence_clamped():
    # confidence 5 would make everything fail; clamped to 0.99 the exact patch still matches
    _, _, logs = run([SCENE], log(img_block("image_found", CONFIDENCE=5)))
    assert texts(logs) == ["true"]


def test_match_x_before_any_match_errors():
    with pytest.raises(MacroError, match="No image has been matched yet"):
        run([SCENE], log(blk("match_x")))


def test_black_capture_warns_once():
    black = np.zeros((200, 300, 3), np.uint8)
    _, _, logs = run([black], log(img_block("image_found")), log(img_block("image_found")))
    warnings = texts(logs, "warning")
    assert len(warnings) == 1 and "Foreground mode" in warnings[0]
