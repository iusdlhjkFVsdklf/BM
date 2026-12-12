import pytest

from blockmacro.interpreter import MacroError, StopMacro, run_workspace, to_number, to_text
from tests.helpers import (blk, compare, forever, log, make_ctx, num, repeat, stmt, texts, txt, val,
                           var_change, var_get, var_set, workspace)


def run(ws, **kw):
    ctx, fake, logs = make_ctx(**kw)
    run_workspace(ctx, ws)
    return ctx, logs


def test_repeat_runs_body_n_times():
    _, logs = run(workspace(repeat(num(3), log(txt("hi")))))
    assert texts(logs) == ["hi", "hi", "hi"]


def test_nested_if_else_inside_repeat():
    if_blk = blk("controls_if", extra={"hasElse": True}, inputs={
        "IF0": val(compare("GT", var_get("i"), num(2))),
        "DO0": stmt(log(txt("big"))),
        "ELSE": stmt(log(txt("small"))),
    })
    ws = workspace(repeat(num(4), var_change("i", 1), if_blk), variables=["i"])
    _, logs = run(ws)
    assert texts(logs) == ["small", "small", "big", "big"]


def test_else_if_chain():
    if_blk = blk("controls_if", extra={"elseIfCount": 1, "hasElse": True}, inputs={
        "IF0": val(blk("logic_boolean", fields={"BOOL": "FALSE"})),
        "DO0": stmt(log(txt("zero"))),
        "IF1": val(blk("logic_boolean", fields={"BOOL": "TRUE"})),
        "DO1": stmt(log(txt("one"))),
        "ELSE": stmt(log(txt("else"))),
    })
    _, logs = run(workspace(if_blk))
    assert texts(logs) == ["one"]


def test_while_until():
    loop = blk("controls_whileUntil", fields={"MODE": "UNTIL"}, inputs={
        "BOOL": val(compare("GTE", var_get("i"), num(5))),
        "DO": stmt(var_change("i", 1)),
    })
    ctx, _ = run(workspace(loop, variables=["i"]))
    assert ctx.variables["i"] == 5


def test_while_mode():
    loop = blk("controls_whileUntil", fields={"MODE": "WHILE"}, inputs={
        "BOOL": val(compare("LT", var_get("i"), num(3))),
        "DO": stmt(var_change("i", 1)),
    })
    ctx, _ = run(workspace(loop, variables=["i"]))
    assert ctx.variables["i"] == 3


def test_break_and_continue():
    brk = blk("controls_if", inputs={
        "IF0": val(compare("EQ", var_get("i"), num(3))),
        "DO0": stmt(blk("controls_flow_statements", fields={"FLOW": "BREAK"})),
    })
    ctx, _ = run(workspace(forever(var_change("i", 1), brk), variables=["i"]))
    assert ctx.variables["i"] == 3

    skip_two = blk("controls_if", inputs={
        "IF0": val(compare("EQ", var_get("i"), num(2))),
        "DO0": stmt(blk("controls_flow_statements", fields={"FLOW": "CONTINUE"})),
    })
    _, logs = run(workspace(repeat(num(3), var_change("i", 1), skip_two, log(var_get("i"))), variables=["i"]))
    assert texts(logs) == ["1", "3"]


def test_empty_slots_use_defaults():
    no_times = repeat(None, log(txt("never")))
    no_cond = blk("controls_if", inputs={"DO0": stmt(log(txt("never")))})
    join = blk("text_join", extra={"itemCount": 2})
    _, logs = run(workspace(no_times, no_cond, log(join), blk("macro_log")))
    assert texts(logs) == ["", ""]


def test_number_text_coercion():
    add = blk("math_arithmetic", fields={"OP": "ADD"}, inputs={"A": val(txt("5")), "B": val(num(2))})
    _, logs = run(workspace(log(add)))
    assert texts(logs) == ["7"]


def test_text_join_and_compare_text():
    join = blk("text_join", extra={"itemCount": 2}, inputs={"ADD0": val(txt("a")), "ADD1": val(num(1))})
    eq = compare("EQ", txt("abc"), txt("abc"))
    _, logs = run(workspace(log(join), log(eq), log(compare("EQ", txt("2"), num(2.0)))))
    assert texts(logs) == ["a1", "true", "true"]


def test_random_int_in_range():
    r = blk("math_random_int", inputs={"FROM": val(num(3)), "TO": val(num(3))})
    _, logs = run(workspace(log(r)))
    assert texts(logs) == ["3"]


def test_logic_ops():
    a = blk("logic_operation", fields={"OP": "AND"}, inputs={
        "A": val(blk("logic_boolean", fields={"BOOL": "TRUE"})),
        "B": val(blk("logic_negate", inputs={"BOOL": val(blk("logic_boolean", fields={"BOOL": "FALSE"}))})),
    })
    o = blk("logic_operation", fields={"OP": "OR"}, inputs={})
    _, logs = run(workspace(log(a), log(o)))
    assert texts(logs) == ["true", "false"]


def test_bad_number_reports_block():
    rep = repeat(txt("abc"), log(txt("x")))
    with pytest.raises(MacroError) as e:
        run(workspace(rep))
    assert e.value.block_id == rep["id"]
    assert "Expected a number" in e.value.message


def test_division_by_zero_reports_block():
    div = blk("math_arithmetic", fields={"OP": "DIVIDE"}, inputs={"A": val(num(1)), "B": val(num(0))})
    lg = log(div)
    with pytest.raises(MacroError) as e:
        run(workspace(lg))
    assert e.value.block_id == div["id"]
    assert "Division by zero" in e.value.message


def test_unknown_block_type():
    b = blk("mystery")
    with pytest.raises(MacroError, match="Unknown block type: mystery"):
        run(workspace(b))


def test_disabled_blocks_skipped():
    off = log(txt("off"))
    off["enabled"] = False
    off2 = log(txt("off2"))
    off2["disabledReasons"] = ["MANUALLY_DISABLED"]
    _, logs = run(workspace(off, off2, log(txt("on"))))
    assert texts(logs) == ["on"]


def test_loose_blocks_ignored():
    ws = workspace(log(txt("on")), extra_top=[log(txt("loose"))])
    _, logs = run(ws)
    assert texts(logs) == ["on"]


def test_no_start_block():
    ctx, _, _ = make_ctx()
    with pytest.raises(MacroError, match="Add a 'when Run pressed' block"):
        run_workspace(ctx, {"blocks": {"blocks": [log(txt("x"))]}})


def test_stop_block_raises_stopmacro():
    with pytest.raises(StopMacro):
        run(workspace(blk("macro_stop"), log(txt("after"))))


def test_checkpoint_called_with_each_block_id():
    seen = []
    a, b = log(txt("a")), log(txt("b"))
    run(workspace(a, b), checkpoint=seen.append)
    assert [s for s in seen if s] == [a["id"], b["id"]]


def test_wait_uses_checkpoint_slices():
    seen = []
    run(workspace(blk("macro_wait", inputs={"SECONDS": val(num(0.01))})), checkpoint=seen.append)
    assert seen.count("") >= 2


def test_coercion_helpers():
    assert to_number("4.5") == 4.5 and to_number("") == 0 and to_number(True) == 1
    assert to_text(3.0) == "3" and to_text(2.5) == "2.5" and to_text(True) == "true"
