"""Start, loops, if, waits, break/continue, stop, log."""
from __future__ import annotations

import random

from ..interpreter import (BreakLoop, ContinueLoop, StopMacro, eval_input, exec_stack, field,
                           statement_input, to_bool, to_number, to_text)
from .registry import statement


def _loop_body(ctx, block) -> bool:
    """Run the DO stack once. Returns False when the loop should end (break)."""
    ctx.checkpoint("")
    try:
        exec_stack(ctx, statement_input(block, "DO"))
    except BreakLoop:
        return False
    except ContinueLoop:
        pass
    return True


@statement("controls_repeat_ext")
def repeat_times(ctx, block):
    times = int(to_number(eval_input(ctx, block, "TIMES", 0)))
    for _ in range(max(0, times)):
        if not _loop_body(ctx, block):
            break


@statement("macro_forever")
def forever(ctx, block):
    while _loop_body(ctx, block):
        pass


@statement("controls_whileUntil")
def while_until(ctx, block):
    until = field(block, "MODE", "WHILE") == "UNTIL"
    while True:
        cond = to_bool(eval_input(ctx, block, "BOOL", False))
        if cond == until:
            break
        if not _loop_body(ctx, block):
            break


@statement("controls_if")
def if_block(ctx, block):
    extra = block.get("extraState") or {}
    count = int(extra.get("elseIfCount", 0))
    for i in range(count + 1):
        if to_bool(eval_input(ctx, block, f"IF{i}", False)):
            exec_stack(ctx, statement_input(block, f"DO{i}"))
            return
    if extra.get("hasElse") or statement_input(block, "ELSE") is not None:
        exec_stack(ctx, statement_input(block, "ELSE"))


@statement("controls_flow_statements")
def flow(ctx, block):
    if field(block, "FLOW", "BREAK") == "CONTINUE":
        raise ContinueLoop()
    raise BreakLoop()


@statement("macro_wait")
def wait(ctx, block):
    ctx.sleep(to_number(eval_input(ctx, block, "SECONDS", 0)))


@statement("macro_wait_random")
def wait_random(ctx, block):
    lo = to_number(eval_input(ctx, block, "MIN", 0))
    hi = to_number(eval_input(ctx, block, "MAX", 0))
    if lo > hi:
        lo, hi = hi, lo
    ctx.sleep(random.uniform(lo, hi))


@statement("macro_stop")
def stop(ctx, block):
    raise StopMacro()


@statement("macro_log")
def log(ctx, block):
    ctx.log(to_text(eval_input(ctx, block, "TEXT", "")), "info")
