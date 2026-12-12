"""Key names shared by blocks and backends, with Windows virtual-key codes."""
from __future__ import annotations

VK_CODES: dict[str, int] = {
    **{chr(c).lower(): c for c in range(ord("A"), ord("Z") + 1)},
    **{str(d): 0x30 + d for d in range(10)},
    **{f"f{n}": 0x6F + n for n in range(1, 13)},
    "enter": 0x0D, "space": 0x20, "tab": 0x09, "esc": 0x1B, "backspace": 0x08,
    "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "shift": 0x10, "ctrl": 0x11, "alt": 0x12, "win": 0x5B,
}


def check_key(name: str) -> str:
    key = str(name).strip().lower()
    if key not in VK_CODES:
        raise ValueError(f"Unknown key '{str(name).strip()}'")
    return key


def parse_combo(text: str) -> list[str]:
    parts = [p.strip() for p in str(text).split("+")]
    if not parts or any(not p for p in parts):
        raise ValueError(f"Invalid key combo '{text}' (use e.g. ctrl+c)")
    return [check_key(p) for p in parts]
