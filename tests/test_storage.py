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
