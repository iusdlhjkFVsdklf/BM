"""Macros (JSON) and templates (PNG) on disk."""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path

import cv2
import numpy as np

AUTOSAVE = "_autosave"
INPUT_MODES = ("background", "foreground")
# Letters and numbers in any language (Korean included), spaces, "-" and "_".
NAME_EXTRA = " _-"
WINDOWS_RESERVED = re.compile(r"^(con|prn|aux|nul|com[0-9]|lpt[0-9])$", re.IGNORECASE)


class InvalidName(ValueError):
    pass


def check_name(name: str) -> str:
    ok = (
        isinstance(name, str)
        and 1 <= len(name) <= 64
        and all(ch.isalnum() or ch in NAME_EXTRA for ch in name)
        and name == name.strip()
        and not WINDOWS_RESERVED.match(name)
    )
    if not ok:
        raise InvalidName(
            f"Invalid name '{name}': use 1-64 letters, numbers, spaces, '-' or '_' "
            "(no space at the start or end)"
        )
    return name


def new_macro(workspace: dict, input_mode: str = "background", target_window: str = "") -> dict:
    return {
        "version": 1,
        "settings": {"input_mode": input_mode, "target_window": target_window},
        "workspace": workspace,
    }


def validate_macro(macro: dict) -> dict:
    if not isinstance(macro, dict):
        raise ValueError("Macro must be a JSON object")
    if macro.get("version") != 1:
        raise ValueError("Unsupported macro version")
    if not isinstance(macro.get("workspace"), dict):
        raise ValueError("Macro has no workspace")
    settings = macro.get("settings")
    if not isinstance(settings, dict):
        raise ValueError("Macro has no settings")
    if settings.get("input_mode") not in INPUT_MODES:
        raise ValueError(f"input_mode must be one of {', '.join(INPUT_MODES)}")
    if not isinstance(settings.get("target_window"), str):
        raise ValueError("target_window must be text")
    return macro


class Storage:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.macros_dir = self.root / "macros"
        self.templates_dir = self.root / "templates"
        self.macros_dir.mkdir(parents=True, exist_ok=True)
        self.templates_dir.mkdir(parents=True, exist_ok=True)

    # macros
    def _macro_path(self, name: str) -> Path:
        return self.macros_dir / f"{check_name(name)}.json"

    def list_macros(self) -> list[str]:
        return sorted(p.stem for p in self.macros_dir.glob("*.json") if not p.stem.startswith("_"))

    def load_macro(self, name: str) -> dict:
        path = self._macro_path(name)
        if not path.exists():
            raise FileNotFoundError(f"Macro '{name}' not found")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError(f"Macro '{name}' is damaged: {exc}") from exc
        return validate_macro(data)

    def save_macro(self, name: str, macro: dict) -> None:
        path = self._macro_path(name)
        validate_macro(macro)
        fd, tmp = tempfile.mkstemp(dir=self.macros_dir, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(macro, f, indent=1)
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise

    # templates
    def list_templates(self) -> list[str]:
        return sorted(p.stem for p in self.templates_dir.glob("*.png"))

    def template_path(self, name: str) -> Path:
        return self.templates_dir / f"{check_name(name)}.png"

    def load_template(self, name: str) -> np.ndarray:
        path = self.template_path(name)
        img = None
        if path.exists():
            # imdecode + fromfile: cv2.imread can't open non-ASCII paths on Windows
            data = np.fromfile(str(path), np.uint8)
            if data.size:
                try:
                    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
                except cv2.error:
                    img = None
        if img is None:
            raise FileNotFoundError(f"Template '{name}' not found")
        return img

    def save_template(self, name: str, img: np.ndarray) -> None:
        path = self.template_path(name)
        ok, buf = cv2.imencode(".png", img)
        if not ok:
            raise ValueError("Could not encode template image")
        path.write_bytes(buf.tobytes())
