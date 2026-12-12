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
