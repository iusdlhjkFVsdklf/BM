import time

import numpy as np
import pytest

from blockmacro.blocks.registry import STATEMENTS
from blockmacro.env import TargetEnv, WindowGone, WindowNotFound, fake_env_factory
from blockmacro.input_backends import FakeInput
from blockmacro.interpreter import MacroError
from blockmacro.runner import Runner, RunnerBusy
from blockmacro.storage import Storage
from tests.helpers import blk, forever, log, macro, num, txt, val, var_change, var_set, wait, workspace

FRAME = np.zeros((10, 10, 3), np.uint8)


def make_runner(tmp_path, factory=None):
    inputs = []
    if factory is None:
        factory, inputs = fake_env_factory([FRAME])
    return Runner(Storage(tmp_path), factory), inputs


def hold(key):
    return blk("key_hold_test", fields={"KEY": key})


@pytest.fixture(autouse=True)
def _hold_block():
    STATEMENTS["key_hold_test"] = lambda ctx, b: ctx.input.key_down(b["fields"]["KEY"])
    STATEMENTS["grab_test"] = lambda ctx, b: ctx.screen.grab()
    yield
    STATEMENTS.pop("key_hold_test", None)
    STATEMENTS.pop("grab_test", None)


def texts(r):
    return [e["text"] for e in r.status()["log"]]


def test_runs_to_finish_and_idle(tmp_path):
    r, _ = make_runner(tmp_path)
    r.start(macro(workspace(log(txt("hello")))))
    assert r.wait_until_done(2)
    assert r.state == "idle"
    assert texts(r) == ["Running in 'Fake Game' (background mode)", "hello", "Macro finished"]


def test_run_blocking(tmp_path):
    r, _ = make_runner(tmp_path)
    r.run_blocking(macro(workspace(log(txt("x")))))
    assert r.state == "idle" and "x" in texts(r)


def test_stop_during_long_wait_is_fast(tmp_path):
    r, _ = make_runner(tmp_path)
    r.start(macro(workspace(wait(10))))
    time.sleep(0.1)
    t0 = time.monotonic()
    r.stop()
    assert r.wait_until_done(0.2)
    assert time.monotonic() - t0 < 0.2
    assert r.state == "stopped"
    assert texts(r)[-1] == "Macro stopped"


def test_stop_forever_loop_without_wait(tmp_path):
    r, _ = make_runner(tmp_path)
    r.start(macro(workspace(forever(var_set("i", num(1))), variables=["i"])))
    time.sleep(0.05)
    r.stop()
    assert r.wait_until_done(0.2)
    assert r.state == "stopped"


def test_stop_empty_forever_loop(tmp_path):
    r, _ = make_runner(tmp_path)
    r.start(macro(workspace(blk("macro_forever"))))
    time.sleep(0.05)
    r.stop()
    assert r.wait_until_done(0.2)


def test_stop_releases_held_keys(tmp_path):
    r, inputs = make_runner(tmp_path)
    r.start(macro(workspace(hold("shift"), wait(10))))
    time.sleep(0.1)
    r.stop()
    r.wait_until_done(1)
    assert ("key_up", "shift") in inputs[0].calls


def test_pause_and_resume(tmp_path):
    r, _ = make_runner(tmp_path)
    r.start(macro(workspace(forever(var_change("i", 1)), variables=["i"])))
    time.sleep(0.05)
    r.pause()
    time.sleep(0.1)
    assert r.state == "paused"
    a = r.context.variables["i"]
    time.sleep(0.1)
    assert r.context.variables["i"] == a
    r.resume()
    time.sleep(0.1)
    assert r.context.variables["i"] > a
    r.stop()
    assert r.wait_until_done(0.5)


def test_stop_while_paused(tmp_path):
    r, _ = make_runner(tmp_path)
    r.start(macro(workspace(forever(var_change("i", 1)), variables=["i"])))
    time.sleep(0.05)
    r.pause()
    time.sleep(0.05)
    r.stop()
    assert r.wait_until_done(0.2)
    assert r.state == "stopped"


def test_error_sets_block_and_releases(tmp_path):
    r, inputs = make_runner(tmp_path)
    bad = blk("macro_wait", inputs={"SECONDS": val(txt("abc"))})
    r.start(macro(workspace(hold("ctrl"), bad)))
    r.wait_until_done(1)
    st = r.status()
    assert st["state"] == "error"
    assert st["error_block_id"] == bad["id"]
    assert "Expected a number" in st["error"]
    assert st["log"][-1]["level"] == "error"
    assert ("key_up", "ctrl") in inputs[0].calls


class GoneScreen:
    def grab(self):
        raise WindowGone("Target window was closed")


def test_window_gone_mid_run(tmp_path):
    fake = FakeInput()
    r, _ = make_runner(tmp_path, lambda s: TargetEnv(fake, GoneScreen()))
    g = blk("grab_test")
    r.start(macro(workspace(hold("alt"), g)))
    r.wait_until_done(1)
    st = r.status()
    assert st["state"] == "error"
    assert st["error"] == "Target window was closed"
    assert st["error_block_id"] == g["id"]
    assert ("key_up", "alt") in fake.calls


def test_busy(tmp_path):
    r, _ = make_runner(tmp_path)
    r.start(macro(workspace(wait(10))))
    with pytest.raises(RunnerBusy):
        r.start(macro(workspace(wait(10))))
    r.stop()
    r.wait_until_done(1)


def test_missing_target_window(tmp_path):
    r, _ = make_runner(tmp_path)
    with pytest.raises(MacroError, match="Pick a target window first"):
        r.start(macro(workspace(log(txt("x"))), target="  "))
    assert r.state == "idle"


def test_window_not_open(tmp_path):
    def factory(settings):
        raise WindowNotFound(settings["target_window"])
    r, _ = make_runner(tmp_path, factory)
    with pytest.raises(MacroError, match="Window 'Notepad' is not open"):
        r.start(macro(workspace(log(txt("x"))), target="Notepad"))
    assert r.state == "idle"


def test_no_start_block(tmp_path):
    r, _ = make_runner(tmp_path)
    with pytest.raises(MacroError, match="when Run pressed"):
        r.start(macro({"blocks": {"blocks": []}}))


def test_status_since(tmp_path):
    r, _ = make_runner(tmp_path)
    r.log("one")
    seq = r.status()["last_seq"]
    r.log("two")
    assert [e["text"] for e in r.status(since=seq)["log"]] == ["two"]


def test_log_capped(tmp_path):
    r, _ = make_runner(tmp_path)
    for i in range(600):
        r.log(str(i))
    st = r.status()
    assert len(st["log"]) == 500 and st["log"][-1]["text"] == "599"


def test_last_settings_and_rerun(tmp_path):
    r, _ = make_runner(tmp_path)
    r.run_blocking(macro(workspace(log(txt("a"))), mode="foreground"))
    assert r.last_settings["input_mode"] == "foreground"
    r.start(macro(workspace(log(txt("b")))))
    assert r.wait_until_done(1) and r.state == "idle"


def test_keeps_pc_awake_while_running(tmp_path):
    calls = []
    factory, _ = fake_env_factory([FRAME])
    r = Runner(Storage(tmp_path), factory, keep_awake=calls.append)
    r.start(macro(workspace(wait(0.05))))
    assert r.wait_until_done(2)
    assert calls == [True, False]


def test_awake_released_after_error(tmp_path):
    calls = []
    factory, _ = fake_env_factory([FRAME])
    r = Runner(Storage(tmp_path), factory, keep_awake=calls.append)
    r.start(macro(workspace(blk("key_press", fields={"KEY": "banana"}))))
    assert r.wait_until_done(2) and r.state == "error"
    assert calls == [True, False]
