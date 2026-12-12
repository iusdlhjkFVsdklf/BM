import numpy as np
import pytest

from blockmacro.env import TargetEnv, fake_env_factory
from blockmacro.input_backends import FakeInput, TrackingInput
from blockmacro.keys import VK_CODES, check_key, parse_combo


def test_parse_combo():
    assert parse_combo(" Ctrl + C ") == ["ctrl", "c"]


def test_parse_combo_empty():
    with pytest.raises(ValueError):
        parse_combo(" + ")


def test_unknown_key():
    with pytest.raises(ValueError, match="Unknown key 'banana'"):
        check_key("banana")


def test_key_names():
    assert check_key(" Enter ") == "enter"
    assert VK_CODES["a"] == 0x41 and VK_CODES["f12"] == 0x7B and VK_CODES["0"] == 0x30


def test_fake_input_records_and_tracks_position():
    f = FakeInput()
    f.move(3, 4)
    f.click("left", 2)
    assert f.calls == [("move", 3, 4), ("click", "left", 2)]
    assert f.position() == (3, 4)


def test_tracking_releases_held():
    f = FakeInput()
    t = TrackingInput(f)
    t.key_down("shift")
    t.button_down("left")
    t.key_down("a")
    t.key_up("a")
    f.calls.clear()
    t.release_all()
    assert sorted(f.calls) == [("button_up", "left"), ("key_up", "shift")]
    assert not t.held_keys and not t.held_buttons


def test_failsafe():
    f = FakeInput()
    t = TrackingInput(f)
    assert not t.failsafe_triggered()
    f.real_cursor = (0, 0)
    assert t.failsafe_triggered()


def test_fake_env_factory_records_inputs():
    factory, inputs = fake_env_factory([np.zeros((5, 5, 3), np.uint8)])
    env = factory({"input_mode": "background", "target_window": "x"})
    assert isinstance(env, TargetEnv)
    env.input.move(1, 2)
    assert inputs[0].calls == [("move", 1, 2)]
    assert env.screen.grab().shape == (5, 5, 3)
