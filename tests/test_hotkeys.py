import numpy as np
import pytest

from blockmacro.env import fake_env_factory
from blockmacro.hotkeys import dispatch
from blockmacro.runner import Runner
from blockmacro.storage import AUTOSAVE, Storage
from tests.helpers import log, macro, txt, wait, workspace


@pytest.fixture
def setup(tmp_path):
    storage = Storage(tmp_path)
    factory, _ = fake_env_factory([np.zeros((5, 5, 3), np.uint8)])
    return Runner(storage, factory), storage


def logs(runner, level=None):
    return [e["text"] for e in runner.status()["log"] if level is None or e["level"] == level]


def reader(pos):
    return lambda title: pos


def test_f9_runs_autosave(setup):
    runner, storage = setup
    storage.save_macro(AUTOSAVE, macro(workspace(log(txt("from f9")))))
    dispatch("f9", runner, storage, reader(None))
    assert runner.wait_until_done(2)
    assert "from f9" in logs(runner)


def test_f9_ignored_while_running(setup):
    runner, storage = setup
    storage.save_macro(AUTOSAVE, macro(workspace(wait(10))))
    dispatch("f9", runner, storage, reader(None))
    dispatch("f9", runner, storage, reader(None))
    assert runner.state == "running"
    assert logs(runner, "error") == []
    runner.stop()
    runner.wait_until_done(1)


def test_f9_without_target_logs_error(setup):
    runner, storage = setup
    storage.save_macro(AUTOSAVE, macro(workspace(log(txt("x"))), target=""))
    dispatch("f9", runner, storage, reader(None))
    assert logs(runner, "error") == ["Pick a target window first"]


def test_f9_without_autosave_logs_error(setup):
    runner, storage = setup
    dispatch("f9", runner, storage, reader(None))
    assert len(logs(runner, "error")) == 1


def test_f10_stops(setup):
    runner, storage = setup
    storage.save_macro(AUTOSAVE, macro(workspace(wait(10))))
    dispatch("f9", runner, storage, reader(None))
    dispatch("f10", runner, storage, reader(None))
    assert runner.wait_until_done(0.5)
    assert runner.state == "stopped"


def test_f8_logs_position(setup):
    runner, storage = setup
    storage.save_macro(AUTOSAVE, macro(workspace()))
    dispatch("f8", runner, storage, reader((12, 34)))
    assert logs(runner) == ["Mouse at x=12, y=34 in 'Fake Game'"]


def test_f8_window_not_open(setup):
    runner, storage = setup
    storage.save_macro(AUTOSAVE, macro(workspace(), target="Notepad"))
    dispatch("f8", runner, storage, reader(None))
    assert logs(runner, "warning") == ["Window 'Notepad' is not open"]


def test_f8_no_target(setup):
    runner, storage = setup
    dispatch("f8", runner, storage, reader((1, 1)))
    assert logs(runner, "warning") == ["Pick a target window first"]


def test_other_keys_ignored(setup):
    runner, storage = setup
    dispatch("f7", runner, storage, reader((1, 1)))
    assert logs(runner) == []


def test_on_key_returns_immediately(setup):
    # pynput calls the handler inside Windows' keyboard hook: slow work there gets the hook removed
    import time
    from blockmacro.hotkeys import on_key
    runner, storage = setup
    storage.save_macro(AUTOSAVE, macro(workspace()))

    def slow_reader(title):
        time.sleep(0.5)
        return (1, 2)
    t0 = time.monotonic()
    thread = on_key("f8", runner, storage, slow_reader)
    assert time.monotonic() - t0 < 0.1
    thread.join(2)
    assert logs(runner) == ["Mouse at x=1, y=2 in 'Fake Game'"]
