"""Blockly built-ins: logic, math, text, variables."""
from __future__ import annotations

import random

from ..interpreter import eval_input, field, to_bool, to_number, to_text
from .registry import statement, value


def _numeric(v) -> float | None:
    try:
        return to_number(v)
    except ValueError:
        return None


@value("logic_compare")
def compare(ctx, block):
    op = field(block, "OP", "EQ")
    a = eval_input(ctx, block, "A", 0)
    b = eval_input(ctx, block, "B", 0)
    na, nb = _numeric(a), _numeric(b)
    if na is not None and nb is not None:
        a, b = na, nb
    else:
        a, b = to_text(a), to_text(b)
    return {
        "EQ": a == b, "NEQ": a != b, "LT": a < b, "LTE": a <= b, "GT": a > b, "GTE": a >= b,
    }[op]


@value("logic_operation")
def operation(ctx, block):
    a = to_bool(eval_input(ctx, block, "A", False))
    if field(block, "OP", "AND") == "AND":
        return a and to_bool(eval_input(ctx, block, "B", False))
    return a or to_bool(eval_input(ctx, block, "B", False))


@value("logic_negate")
def negate(ctx, block):
    return not to_bool(eval_input(ctx, block, "BOOL", False))


@value("logic_boolean")
def boolean(ctx, block):
    return field(block, "BOOL", "TRUE") == "TRUE"


@value("math_number")
def number(ctx, block):
    return to_number(field(block, "NUM", 0))


@value("math_arithmetic")
def arithmetic(ctx, block):
    op = field(block, "OP", "ADD")
    a = to_number(eval_input(ctx, block, "A", 0))
    b = to_number(eval_input(ctx, block, "B", 0))
    if op == "ADD":
        return a + b
    if op == "MINUS":
        return a - b
    if op == "MULTIPLY":
        return a * b
    if op == "DIVIDE":
        if b == 0:
            raise ValueError("Division by zero")
        return a / b
    if op == "POWER":
        return float(a ** b)
    raise ValueError(f"Unknown math operation {op}")


@value("math_random_int")
def random_int(ctx, block):
    lo = int(to_number(eval_input(ctx, block, "FROM", 0)))
    hi = int(to_number(eval_input(ctx, block, "TO", 0)))
    if lo > hi:
        lo, hi = hi, lo
    return float(random.randint(lo, hi))


@value("text")
def text(ctx, block):
    return to_text(field(block, "TEXT", ""))


@value("text_join")
def join(ctx, block):
    count = int((block.get("extraState") or {}).get("itemCount", 0))
    return "".join(to_text(eval_input(ctx, block, f"ADD{i}", "")) for i in range(count))


def _var_id(block) -> str:
    var = field(block, "VAR", {})
    return var.get("id") if isinstance(var, dict) else str(var)


@value("variables_get")
def var_get(ctx, block):
    return ctx.variables.get(_var_id(block), 0)


@statement("variables_set")
def var_set(ctx, block):
    ctx.variables[_var_id(block)] = eval_input(ctx, block, "VALUE", 0)


@statement("math_change")
def var_change(ctx, block):
    vid = _var_id(block)
    ctx.variables[vid] = to_number(ctx.variables.get(vid, 0)) + to_number(eval_input(ctx, block, "DELTA", 0))
