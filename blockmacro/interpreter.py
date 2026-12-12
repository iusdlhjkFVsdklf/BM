"""Walks a Blockly workspace (JSON) and runs it block by block."""
from __future__ import annotations

import time
from dataclasses import dataclass, field as dc_field
from typing import Any, Callable


class StopRequested(Exception):
    """Stop button, F10 or fail-safe."""


class StopMacro(Exception):
    """A block asked the macro to stop."""


class BreakLoop(Exception):
    pass


class ContinueLoop(Exception):
    pass


class MacroError(Exception):
    def __init__(self, block_id: str, message: str):
        super().__init__(message)
        self.block_id = block_id
        self.message = message


_PASS_THROUGH = (StopRequested, StopMacro, BreakLoop, ContinueLoop, MacroError)


@dataclass
class Context:
    input: Any  # TrackingInput
    screen: Any  # Screen
    storage: Any  # Storage
    checkpoint: Callable[[str], None]
    log: Callable[..., None]
    sleep_slice: float = 0.05
    variables: dict[str, Any] = dc_field(default_factory=dict)
    last_match: Any = None
    warned: set[str] = dc_field(default_factory=set)

    def sleep(self, seconds: float) -> None:
        end = time.monotonic() + max(0.0, float(seconds))
        while True:
            self.checkpoint("")
            remaining = end - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(self.sleep_slice, remaining))


# ---- coercion -------------------------------------------------------------

def to_number(v: Any) -> float:
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).strip())
    except ValueError:
        raise ValueError(f"Expected a number, got '{v}'") from None


def to_bool(v: Any) -> bool:
    if isinstance(v, str):
        return v.strip().lower() not in ("", "false", "0")
    return bool(v)


def to_text(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    return str(v)


# ---- block access ---------------------------------------------------------

def field(block: dict, name: str, default: Any = None) -> Any:
    return block.get("fields", {}).get(name, default)


def statement_input(block: dict, name: str) -> dict | None:
    inp = block.get("inputs", {}).get(name)
    return inp.get("block") if inp else None


def _is_disabled(block: dict) -> bool:
    return block.get("enabled") is False or bool(block.get("disabledReasons"))


def _wrap(block_id: str, exc: Exception) -> MacroError:
    return MacroError(block_id, str(exc) or exc.__class__.__name__)


def eval_input(ctx: Context, block: dict, name: str, default: Any) -> Any:
    from .blocks.registry import VALUES

    inp = block.get("inputs", {}).get(name)
    target = (inp.get("block") or inp.get("shadow")) if inp else None
    if target is None:
        return default
    fn = VALUES.get(target["type"])
    if fn is None:
        raise MacroError(target.get("id", ""), f"Unknown block type: {target['type']}")
    try:
        return fn(ctx, target)
    except _PASS_THROUGH:
        raise
    except Exception as exc:
        raise _wrap(target.get("id", ""), exc) from exc


def exec_stack(ctx: Context, block: dict | None) -> None:
    from .blocks.registry import STATEMENTS

    while block is not None:
        if not _is_disabled(block):
            block_id = block.get("id", "")
            ctx.checkpoint(block_id)
            fn = STATEMENTS.get(block["type"])
            if fn is None:
                raise MacroError(block_id, f"Unknown block type: {block['type']}")
            try:
                fn(ctx, block)
            except _PASS_THROUGH:
                raise
            except Exception as exc:
                raise _wrap(block_id, exc) from exc
        nxt = block.get("next")
        block = nxt.get("block") if nxt else None


def find_start(workspace: dict) -> dict | None:
    for b in workspace.get("blocks", {}).get("blocks", []):
        if b.get("type") == "macro_start" and not _is_disabled(b):
            return b
    return None


def run_workspace(ctx: Context, workspace: dict) -> None:
    from . import blocks  # noqa: F401  (registers block types)

    start = find_start(workspace)
    if start is None:
        raise MacroError("", "Add a 'when Run pressed' block")
    for var in workspace.get("variables", []):
        ctx.variables[var["id"]] = 0
    exec_stack(ctx, statement_input(start, "DO"))
