"""Builders that emit Blockly JSON for tests."""
from __future__ import annotations

import itertools
import tempfile
from pathlib import Path

import numpy as np

from blockmacro.input_backends import FakeInput, TrackingInput
from blockmacro.interpreter import Context
from blockmacro.storage import Storage
from blockmacro.vision import FakeScreen

_ids = itertools.count(1)


def blk(type, id=None, fields=None, inputs=None, nxt=None, extra=None, enabled=True):
    b = {"type": type, "id": id or f"b{next(_ids)}"}
    if fields:
        b["fields"] = fields
    if inputs:
        b["inputs"] = inputs
    if nxt is not None:
        b["next"] = {"block": nxt}
    if extra is not None:
        b["extraState"] = extra
    if not enabled:
        b["enabled"] = False
    return b


def stack(*blocks):
    for a, b in zip(blocks, blocks[1:]):
        a["next"] = {"block": b}
    return blocks[0] if blocks else None


def stmt(*blocks):
    return {"block": stack(*blocks)}


def val(block):
    return {"block": block}


def num(n):
    return blk("math_number", fields={"NUM": n})


def txt(s):
    return blk("text", fields={"TEXT": s})


def var_get(vid):
    return blk("variables_get", fields={"VAR": {"id": vid}})


def var_set(vid, value_block):
    return blk("variables_set", fields={"VAR": {"id": vid}}, inputs={"VALUE": val(value_block)})


def var_change(vid, delta):
    return blk("math_change", fields={"VAR": {"id": vid}}, inputs={"DELTA": val(num(delta))})


def log(value_block):
    return blk("macro_log", inputs={"TEXT": val(value_block)})


def compare(op, a, b):
    return blk("logic_compare", fields={"OP": op}, inputs={"A": val(a), "B": val(b)})


def repeat(n_block, *body):
    inputs = {"DO": stmt(*body)} if body else {}
    if n_block is not None:
        inputs["TIMES"] = val(n_block)
    return blk("controls_repeat_ext", inputs=inputs)


def forever(*body):
    return blk("macro_forever", inputs={"DO": stmt(*body)})


def wait(seconds):
    return blk("macro_wait", inputs={"SECONDS": val(num(seconds))})


def workspace(*body, variables=(), extra_top=()):
    start = blk("macro_start", inputs={"DO": stmt(*body)} if body else None)
    return {
        "blocks": {"languageVersion": 0, "blocks": [start, *extra_top]},
        "variables": [{"name": v, "id": v} for v in variables],
    }


def macro(ws, target="Fake Game", mode="background"):
    return {"version": 1, "settings": {"input_mode": mode, "target_window": target}, "workspace": ws}


def make_ctx(frames=None, storage_root=None, checkpoint=None):
    fake = FakeInput()
    logs: list[tuple[str, str]] = []
    root = Path(storage_root) if storage_root else Path(tempfile.mkdtemp())
    ctx = Context(
        input=TrackingInput(fake),
        screen=FakeScreen(frames or [np.zeros((10, 10, 3), np.uint8)]),
        storage=Storage(root),
        checkpoint=checkpoint or (lambda block_id: None),
        log=lambda text, level="info": logs.append((text, level)),
        sleep_slice=0.001,
    )
    return ctx, fake, logs


def texts(logs, level="info"):
    return [t for t, lv in logs if lv == level]
