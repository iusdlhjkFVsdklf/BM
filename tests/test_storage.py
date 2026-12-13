import numpy as np
import pytest

from blockmacro.storage import AUTOSAVE, InvalidName, Storage, new_macro


def test_macro_round_trip(tmp_path):
    s = Storage(tmp_path)
    m = new_macro({"blocks": {}}, "foreground", "Notepad")
    s.save_macro("farm 1", m)
    assert s.load_macro("farm 1") == m
    assert s.list_macros() == ["farm 1"]


def test_new_macro_defaults():
    m = new_macro({})
    assert m == {"version": 1, "settings": {"input_mode": "background", "target_window": ""}, "workspace": {}}


def test_autosave_hidden_from_list(tmp_path):
    s = Storage(tmp_path)
    s.save_macro(AUTOSAVE, new_macro({}))
    assert s.list_macros() == []
    assert s.load_macro(AUTOSAVE)["version"] == 1


@pytest.mark.parametrize("bad", ["", "../x", "a/b", "a\\b", "x" * 65, "a.json"])
def test_unsafe_names_rejected(tmp_path, bad):
    with pytest.raises(InvalidName):
        Storage(tmp_path).save_macro(bad, new_macro({}))


def test_corrupt_macro_raises_value_error(tmp_path):
    s = Storage(tmp_path)
    (tmp_path / "macros" / "_autosave.json").write_text("{not json")
    with pytest.raises(ValueError):
        s.load_macro(AUTOSAVE)


def test_bad_input_mode_rejected(tmp_path):
    with pytest.raises(ValueError):
        Storage(tmp_path).save_macro("a", new_macro({}, "turbo"))


def test_missing_macro(tmp_path):
    with pytest.raises(FileNotFoundError):
        Storage(tmp_path).load_macro("nope")


def test_template_round_trip(tmp_path):
    s = Storage(tmp_path)
    img = np.full((10, 20, 3), 7, np.uint8)
    s.save_template("ok_button", img)
    assert s.list_templates() == ["ok_button"]
    assert (s.load_template("ok_button") == img).all()


def test_missing_template(tmp_path):
    with pytest.raises(FileNotFoundError):
        Storage(tmp_path).load_template("nope")


def test_bad_template_name(tmp_path):
    with pytest.raises(InvalidName):
        Storage(tmp_path).load_template("../etc")


def test_load_template_does_not_use_imread(tmp_path, monkeypatch):
    # cv2.imread can't open non-ASCII paths on Windows (C:\Users\Müller\...)
    import cv2
    s = Storage(tmp_path / "Müller")
    img = np.full((6, 6, 3), 9, np.uint8)
    s.save_template("t", img)
    monkeypatch.setattr(cv2, "imread", lambda *a, **k: None)
    assert (s.load_template("t") == img).all()


def test_empty_or_corrupt_template_is_not_found(tmp_path):
    s = Storage(tmp_path)
    (s.templates_dir / "empty.png").write_bytes(b"")
    (s.templates_dir / "junk.png").write_bytes(b"not a png")
    for name in ("empty", "junk"):
        with pytest.raises(FileNotFoundError):
            s.load_template(name)


@pytest.mark.parametrize("name", ["확인 버튼", "체력_바-2", "ok_button", "ボタン", "Müller"])
def test_unicode_names_allowed(tmp_path, name):
    s = Storage(tmp_path)
    img = np.full((6, 6, 3), 9, np.uint8)
    s.save_template(name, img)
    assert name in s.list_templates()
    assert (s.load_template(name) == img).all()
    s.save_macro(name, new_macro({}))
    assert name in s.list_macros()


@pytest.mark.parametrize("bad", [" 앞공백", "뒤공백 ", "a:b", 'a"b', "a*b", "a?b", "a<b", "a|b",
                                 "con", "NUL", "com1", "Lpt9", "탭\there"])
def test_windows_unsafe_names_rejected(tmp_path, bad):
    with pytest.raises(InvalidName):
        Storage(tmp_path).save_template(bad, np.zeros((4, 4, 3), np.uint8))


# ---- managing templates and macros -------------------------------------------------
IMG = np.full((8, 10, 3), 200, np.uint8)


def ws_using(name):
    """A workspace with the template used inside an if, inside a loop (nested)."""
    click = {"type": "image_click", "fields": {"TEMPLATE": name, "BUTTON": "left"}}
    iff = {"type": "controls_if", "inputs": {"IF0": {"block": {"type": "image_found", "fields": {"TEMPLATE": name}}},
                                              "DO0": {"block": click}}}
    loop = {"type": "macro_forever", "inputs": {"DO": {"block": iff}}}
    return {"blocks": {"languageVersion": 0, "blocks": [{"type": "macro_start", "inputs": {"DO": {"block": loop}}}]}}


def all_template_refs(node):
    out = []
    if isinstance(node, dict):
        if isinstance(node.get("fields"), dict) and "TEMPLATE" in node["fields"]:
            out.append(node["fields"]["TEMPLATE"])
        for v in node.values():
            out += all_template_refs(v)
    elif isinstance(node, list):
        for v in node:
            out += all_template_refs(v)
    return out


@pytest.fixture
def lib(tmp_path):
    s = Storage(tmp_path)
    s.save_template("btn", IMG)
    s.save_template("other", IMG)
    s.save_macro("a", new_macro(ws_using("btn")))
    s.save_macro("b", new_macro(ws_using("other")))
    s.save_macro(AUTOSAVE, new_macro(ws_using("btn")))
    return s


def test_rename_template_updates_macros(lib):
    assert lib.rename_template("btn", "확인") == {"updated": ["a"], "failed": []}
    assert lib.list_templates() == ["other", "확인"]
    assert set(all_template_refs(lib.load_macro("a"))) == {"확인"}
    assert set(all_template_refs(lib.load_macro(AUTOSAVE))) == {"확인"}
    assert set(all_template_refs(lib.load_macro("b"))) == {"other"}


def test_rename_template_refuses_existing(lib):
    with pytest.raises(FileExistsError):
        lib.rename_template("btn", "other")
    assert lib.list_templates() == ["btn", "other"]


def test_rename_template_missing(lib):
    with pytest.raises(FileNotFoundError):
        lib.rename_template("nope", "x")


def test_rename_template_bad_name(lib):
    with pytest.raises(InvalidName):
        lib.rename_template("btn", "a/b")


def test_rename_template_skips_damaged_macro(lib):
    bad = lib.macros_dir / "broken.json"
    bad.write_text("{not json", encoding="utf-8")
    assert lib.rename_template("btn", "new") == {"updated": ["a"], "failed": []}
    assert bad.read_text(encoding="utf-8") == "{not json"


def test_rename_template_keeps_going_when_a_macro_is_locked(lib, monkeypatch):
    import blockmacro.storage as st
    lib.save_macro("c", new_macro(ws_using("btn")))
    real = st._write_json

    def locked(path, data):
        if path.stem == "a":
            raise PermissionError("in use by another process")
        real(path, data)
    monkeypatch.setattr(st, "_write_json", locked)
    assert lib.rename_template("btn", "new") == {"updated": ["c"], "failed": ["a"]}
    assert set(all_template_refs(lib.load_macro("c"))) == {"new"}
    assert set(all_template_refs(lib.load_macro(AUTOSAVE))) == {"new"}


def test_rename_case_only(lib):
    lib.rename_template("btn", "BTN")
    assert "BTN" in lib.list_templates() and "btn" not in lib.list_templates()


def test_delete_template_moves_to_trash(lib):
    path = lib.delete_template("btn")
    assert lib.list_templates() == ["other"]
    assert path.exists() and path.parent == lib.root / "trash" / "templates"
    assert path.name.startswith("btn ") and path.suffix == ".png"


def test_trash_names_unique(lib):
    first = lib.delete_template("btn")
    lib.save_template("btn", IMG)
    second = lib.delete_template("btn")
    assert first != second and first.exists() and second.exists()


def test_delete_missing_template(lib):
    with pytest.raises(FileNotFoundError):
        lib.delete_template("nope")


def test_template_usage(lib):
    assert lib.template_usage() == {"btn": ["a"], "other": ["b"]}


def test_rename_macro(lib):
    lib.rename_macro("a", "농사 1")
    assert lib.list_macros() == ["b", "농사 1"]
    assert set(all_template_refs(lib.load_macro("농사 1"))) == {"btn"}


def test_rename_macro_refuses_existing(lib):
    with pytest.raises(FileExistsError):
        lib.rename_macro("a", "b")


def test_duplicate_macro(lib):
    lib.duplicate_macro("a", "a copy")
    assert lib.list_macros() == ["a", "a copy", "b"]
    assert lib.load_macro("a copy") == lib.load_macro("a")
    with pytest.raises(FileExistsError):
        lib.duplicate_macro("a", "b")


def test_delete_macro_moves_to_trash(lib):
    path = lib.delete_macro("a")
    assert lib.list_macros() == ["b"]
    assert path.exists() and path.parent == lib.root / "trash" / "macros" and path.suffix == ".json"
    with pytest.raises(FileNotFoundError):
        lib.delete_macro("a")


@pytest.mark.parametrize("op", [
    lambda s: s.rename_macro(AUTOSAVE, "x"),
    lambda s: s.rename_macro("a", "_x"),
    lambda s: s.duplicate_macro("a", "_x"),
    lambda s: s.duplicate_macro(AUTOSAVE, "x"),
    lambda s: s.delete_macro(AUTOSAVE),
])
def test_macro_ops_refuse_underscore(lib, op):
    with pytest.raises(InvalidName):
        op(lib)
