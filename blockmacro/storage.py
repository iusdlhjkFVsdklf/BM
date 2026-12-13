"""Macros (JSON) and templates (PNG) on disk."""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import time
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
        _write_json(path, macro)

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

    # managing (rename / duplicate / delete); deleted files go to trash/
    def _user_macro_path(self, name: str) -> Path:
        """Path of a macro the user may manage: '_' names (the autosave) are off limits."""
        if isinstance(name, str) and name.startswith("_"):
            raise InvalidName(f"Invalid name '{name}': macro names can't start with '_'")
        return self._macro_path(name)

    def _to_trash(self, path: Path, kind: str) -> Path:
        folder = self.root / "trash" / kind
        folder.mkdir(parents=True, exist_ok=True)
        base = f"{path.stem} {time.strftime('%Y%m%d-%H%M%S')}"
        dest = folder / f"{base}{path.suffix}"
        n = 2
        while dest.exists():
            dest = folder / f"{base} {n}{path.suffix}"
            n += 1
        shutil.move(str(path), str(dest))
        return dest

    def template_usage(self) -> dict[str, list[str]]:
        usage: dict[str, list[str]] = {}
        for name in self.list_macros():
            try:
                data = json.loads(self._macro_path(name).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for ref in set(_template_refs(data)):
                usage.setdefault(ref, []).append(name)
        return {k: sorted(v) for k, v in usage.items()}

    def rename_template(self, old: str, new: str) -> dict[str, list[str]]:
        """Rename the PNG and the references in every macro file.
        Returns {"updated": [...], "failed": [...]}: visible macro names changed, and those that could
        not be written (e.g. locked on Windows); one failure does not stop the rest."""
        src, dst = self.template_path(old), self.template_path(new)
        if not src.exists():
            raise FileNotFoundError(f"Template '{old}' not found")
        if old == new:
            return {"updated": [], "failed": []}
        if _taken(src, dst):
            raise FileExistsError(f"A template named '{new}' already exists")
        os.replace(src, dst)
        updated, failed = [], []
        for path in sorted(self.macros_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue  # damaged macro: leave it alone
            if not _rename_refs(data, old, new):
                continue
            try:
                _write_json(path, data)
            except OSError:
                failed.append(path.stem)
                continue
            updated.append(path.stem)
        visible = lambda names: [n for n in names if not n.startswith("_")]  # noqa: E731
        return {"updated": visible(updated), "failed": visible(failed)}

    def delete_template(self, name: str) -> Path:
        path = self.template_path(name)
        if not path.exists():
            raise FileNotFoundError(f"Template '{name}' not found")
        return self._to_trash(path, "templates")

    def rename_macro(self, old: str, new: str) -> None:
        src, dst = self._user_macro_path(old), self._user_macro_path(new)
        if not src.exists():
            raise FileNotFoundError(f"Macro '{old}' not found")
        if old == new:
            return
        if _taken(src, dst):
            raise FileExistsError(f"A macro named '{new}' already exists")
        os.replace(src, dst)

    def duplicate_macro(self, old: str, new: str) -> None:
        src, dst = self._user_macro_path(old), self._user_macro_path(new)
        if not src.exists():
            raise FileNotFoundError(f"Macro '{old}' not found")
        if dst.exists():
            raise FileExistsError(f"A macro named '{new}' already exists")
        shutil.copyfile(src, dst)

    def delete_macro(self, name: str) -> Path:
        path = self._user_macro_path(name)
        if not path.exists():
            raise FileNotFoundError(f"Macro '{name}' not found")
        return self._to_trash(path, "macros")


def _write_json(path: Path, data) -> None:
    """Write atomically: a crash never leaves a half-written macro."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def _taken(src: Path, dst: Path) -> bool:
    """dst is another file. A case-only rename (ok -> OK) is the same file on Windows."""
    return dst.exists() and not (src.exists() and os.path.samefile(src, dst))


def _template_refs(node) -> list[str]:
    out = []
    if isinstance(node, dict):
        fields = node.get("fields")
        if isinstance(fields, dict) and isinstance(fields.get("TEMPLATE"), str):
            out.append(fields["TEMPLATE"])
        for v in node.values():
            out += _template_refs(v)
    elif isinstance(node, list):
        for v in node:
            out += _template_refs(v)
    return out


def _rename_refs(node, old: str, new: str) -> bool:
    changed = False
    if isinstance(node, dict):
        fields = node.get("fields")
        if isinstance(fields, dict) and fields.get("TEMPLATE") == old:
            fields["TEMPLATE"] = new
            changed = True
        for v in node.values():
            changed = _rename_refs(v, old, new) or changed
    elif isinstance(node, list):
        for v in node:
            changed = _rename_refs(v, old, new) or changed
    return changed
