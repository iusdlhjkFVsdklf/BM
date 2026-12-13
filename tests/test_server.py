import time

import numpy as np
import pytest

from blockmacro.env import WindowNotFound, fake_env_factory
from blockmacro.runner import Runner
from blockmacro.server import create_app
from blockmacro.storage import Storage
from tests.helpers import log, macro, scene_with_patch, txt, wait, workspace

SCENE, PATCH = scene_with_patch()
SETTINGS = {"input_mode": "background", "target_window": "Fake Game"}


@pytest.fixture
def setup(tmp_path):
    storage = Storage(tmp_path)
    factory, _ = fake_env_factory([SCENE])
    runner = Runner(storage, factory)
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<h1>hi</h1>")
    app = create_app(runner, storage, factory, lambda: ["Fake Game"], web, sleep=lambda s: None)
    return app.test_client(), runner, storage


def wait_state(client, state, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        st = client.get("/api/status").get_json()
        if st["state"] == state:
            return st
        time.sleep(0.02)
    raise AssertionError(f"state never became {state}")


def test_index_served(setup):
    client, _, _ = setup
    assert b"hi" in client.get("/").data


def test_run_and_status(setup):
    client, _, _ = setup
    r = client.post("/api/run", json=macro(workspace(log(txt("hello")))))
    assert r.status_code == 200 and r.get_json() == {"ok": True}
    st = wait_state(client, "idle")
    assert "hello" in [e["text"] for e in st["log"]]


def test_status_since(setup):
    client, runner, _ = setup
    runner.log("a")
    seq = client.get("/api/status").get_json()["last_seq"]
    runner.log("b")
    assert [e["text"] for e in client.get(f"/api/status?since={seq}").get_json()["log"]] == ["b"]


def test_run_busy_then_stop(setup):
    client, _, _ = setup
    assert client.post("/api/run", json=macro(workspace(wait(10)))).status_code == 200
    r = client.post("/api/run", json=macro(workspace(wait(10))))
    assert r.status_code == 409 and "already running" in r.get_json()["error"]
    assert client.post("/api/pause").status_code == 200
    assert client.post("/api/resume").status_code == 200
    assert client.post("/api/stop").status_code == 200
    wait_state(client, "stopped")


def test_run_without_start_block(setup):
    client, _, _ = setup
    r = client.post("/api/run", json=macro({"blocks": {"blocks": []}}))
    assert r.status_code == 400 and "when Run pressed" in r.get_json()["error"]


def test_run_invalid_macro(setup):
    client, _, _ = setup
    r = client.post("/api/run", json={"version": 7})
    assert r.status_code == 400


def test_macro_round_trip(setup):
    client, _, _ = setup
    m = macro(workspace(log(txt("x"))))
    assert client.put("/api/macros/my macro", json=m).status_code == 200
    assert client.get("/api/macros").get_json() == {"names": ["my macro"]}
    assert client.get("/api/macros/my macro").get_json() == m


def test_macro_bad_name_and_missing(setup):
    client, _, storage = setup
    assert client.put("/api/macros/..%2Fx", json=macro(workspace())).status_code in (400, 404, 405)
    assert not (storage.root / "x.json").exists()
    assert client.put("/api/macros/a.b", json=macro(workspace())).status_code == 400
    assert client.get("/api/macros/nope").status_code == 404
    assert client.put("/api/macros/ok", json={"bad": 1}).status_code == 400


def test_corrupt_autosave_422(setup, tmp_path):
    client, _, storage = setup
    (storage.macros_dir / "_autosave.json").write_text("{broken")
    r = client.get("/api/macros/_autosave")
    assert r.status_code == 422 and "error" in r.get_json()


def test_static_traversal_refused(setup):
    client, _, _ = setup
    assert client.get("/..%2F..%2Fetc%2Fpasswd").status_code == 404


def test_windows(setup):
    client, _, _ = setup
    assert client.get("/api/windows").get_json() == {"titles": ["Fake Game"]}


def test_capture_crop_and_test_template(setup):
    client, _, storage = setup
    r = client.post("/api/capture", json={"settings": SETTINGS, "delay": 3})
    assert r.get_json() == {"width": 300, "height": 200}
    png = client.get("/api/capture.png")
    assert png.status_code == 200 and png.data.startswith(b"\x89PNG")
    r = client.post("/api/templates", json={"name": "btn", "x": 50, "y": 40, "w": 30, "h": 20})
    assert r.status_code == 200
    assert client.get("/api/templates").get_json() == {"names": ["btn"]}
    assert client.get("/api/templates/btn.png").data.startswith(b"\x89PNG")
    r = client.post("/api/templates/btn/test", json={"settings": SETTINGS, "confidence": 0.85, "use_color": False})
    res = r.get_json()
    assert res["found"] is True and (res["left"], res["top"], res["width"], res["height"]) == (50, 40, 30, 20)
    assert res["score"] > 0.99


def test_test_template_too_big_not_found(setup):
    client, _, storage = setup
    storage.save_template("huge", np.zeros((500, 500, 3), np.uint8))
    res = client.post("/api/templates/huge/test", json={"settings": SETTINGS, "confidence": 0.85}).get_json()
    assert res["found"] is False and res["score"] == 0


def test_crop_errors(setup):
    client, _, _ = setup
    assert client.post("/api/templates", json={"name": "a", "x": 0, "y": 0, "w": 10, "h": 10}).status_code == 404
    client.post("/api/capture", json={"settings": SETTINGS, "delay": 0})
    assert client.post("/api/templates", json={"name": "a", "x": 290, "y": 0, "w": 30, "h": 10}).status_code == 400
    assert client.post("/api/templates", json={"name": "a", "x": 0, "y": 0, "w": 3, "h": 10}).status_code == 400
    assert client.post("/api/templates", json={"name": "a/b", "x": 0, "y": 0, "w": 10, "h": 10}).status_code == 400


def test_missing_template_png_and_test(setup):
    client, _, _ = setup
    assert client.get("/api/templates/nope.png").status_code == 404
    assert client.post("/api/templates/nope/test", json={"settings": SETTINGS}).status_code == 404


def test_capture_window_not_open(tmp_path):
    storage = Storage(tmp_path)

    def factory(settings):
        raise WindowNotFound(settings["target_window"])
    app = create_app(Runner(storage, factory), storage, factory, lambda: [], tmp_path, sleep=lambda s: None)
    r = app.test_client().post("/api/capture", json={"settings": {"input_mode": "background", "target_window": "Notepad"}})
    assert r.status_code == 404 and "Notepad" in r.get_json()["error"]


def test_capture_without_target(setup):
    client, _, _ = setup
    r = client.post("/api/capture", json={"settings": {"input_mode": "background", "target_window": ""}})
    assert r.status_code == 400 and "Pick a target window" in r.get_json()["error"]


def test_foreign_host_rejected(setup):
    client, _, _ = setup
    assert client.get("/api/status", headers={"Host": "evil.example:8765"}).status_code == 403
    assert client.post("/api/run", json={}, headers={"Host": "evil.example"}).status_code == 403


def test_foreign_origin_rejected(setup):
    client, _, _ = setup
    r = client.post("/api/stop", headers={"Origin": "http://evil.example"})
    assert r.status_code == 403
    assert client.post("/api/stop", headers={"Origin": "http://127.0.0.1:8765"}).status_code == 200
    assert client.get("/api/status", headers={"Host": "127.0.0.1:8765"}).status_code == 200


def test_korean_template_name(setup):
    client, _, _ = setup
    client.post("/api/capture", json={"settings": SETTINGS})
    assert client.post("/api/templates", json={"name": "확인 버튼", "x": 50, "y": 40, "w": 30, "h": 20}).status_code == 200
    assert client.get("/api/templates").get_json() == {"names": ["확인 버튼"]}
    from urllib.parse import quote
    res = client.post(f"/api/templates/{quote('확인 버튼')}/test", json={"settings": SETTINGS}).get_json()
    assert res["found"] is True and (res["left"], res["top"]) == (50, 40)


class FakeUpdater:
    def __init__(self, fail=False):
        self.fail = fail
        self.applied = False

    def current_version(self):
        return "1.0.0"

    def check(self):
        from blockmacro.updater import UpdateError
        if self.fail:
            raise UpdateError("Could not reach GitHub: offline")
        return {"current": "1.0.0", "latest": "1.1.0", "available": True}

    def apply(self):
        self.applied = True
        return "1.1.0"


def make_update_app(tmp_path, updater, restarts):
    storage = Storage(tmp_path)
    factory, _ = fake_env_factory([SCENE])
    runner = Runner(storage, factory)
    app = create_app(runner, storage, factory, lambda: ["Fake Game"], tmp_path, sleep=lambda s: None,
                     updater=updater, restart=lambda: restarts.append(1), restart_delay=0.01)
    return app.test_client(), runner


def test_version_and_check(tmp_path):
    client, _ = make_update_app(tmp_path, FakeUpdater(), [])
    assert client.get("/api/version").get_json() == {"version": "1.0.0"}
    assert client.get("/api/update/check").get_json() == {"current": "1.0.0", "latest": "1.1.0", "available": True}


def test_check_offline_502(tmp_path):
    client, _ = make_update_app(tmp_path, FakeUpdater(fail=True), [])
    r = client.get("/api/update/check")
    assert r.status_code == 502 and "Could not reach GitHub" in r.get_json()["error"]


def test_apply_then_restart(tmp_path):
    restarts = []
    up = FakeUpdater()
    client, _ = make_update_app(tmp_path, up, restarts)
    r = client.post("/api/update/apply")
    assert r.get_json() == {"ok": True, "version": "1.1.0"}
    deadline = time.monotonic() + 2
    while not restarts and time.monotonic() < deadline:
        time.sleep(0.01)
    assert up.applied and restarts == [1]


def test_apply_refused_while_running(tmp_path):
    restarts = []
    up = FakeUpdater()
    client, runner = make_update_app(tmp_path, up, restarts)
    client.post("/api/run", json=macro(workspace(wait(10))))
    r = client.post("/api/update/apply")
    assert r.status_code == 409 and not up.applied
    runner.stop()
    runner.wait_until_done(1)


# ---- managing templates and macros ---------------------------------------------
def library_setup(setup):
    from blockmacro.storage import new_macro
    client, _, storage = setup
    storage.save_template("btn", np.full((8, 10, 3), 50, np.uint8))
    storage.save_template("other", np.full((4, 6, 3), 50, np.uint8))
    ws = {"blocks": {"blocks": [{"type": "image_click", "fields": {"TEMPLATE": "btn"}}]}}
    storage.save_macro("a", new_macro(ws))
    storage.save_macro("b", new_macro({}))
    return client, storage


def test_library_lists_sizes_and_usage(setup):
    client, _ = library_setup(setup)
    data = client.get("/api/library").get_json()
    assert data["templates"] == [
        {"name": "btn", "width": 10, "height": 8, "used_by": ["a"]},
        {"name": "other", "width": 6, "height": 4, "used_by": []},
    ]
    assert data["macros"] == ["a", "b"]


def test_template_rename_endpoint(setup):
    client, storage = library_setup(setup)
    r = client.post("/api/templates/btn/rename", json={"new_name": "확인"})
    assert r.status_code == 200 and r.get_json() == {"ok": True, "updated": ["a"], "failed": []}
    assert storage.list_templates() == ["other", "확인"]
    assert client.post("/api/templates/확인/rename", json={"new_name": "other"}).status_code == 409
    assert client.post("/api/templates/nope/rename", json={"new_name": "x"}).status_code == 404
    assert client.post("/api/templates/other/rename", json={"new_name": "a:b"}).status_code == 400
    assert client.post("/api/templates/other/rename", json={}).status_code == 400


def test_template_delete_endpoint(setup):
    client, storage = library_setup(setup)
    assert client.delete("/api/templates/btn").get_json() == {"ok": True}
    assert storage.list_templates() == ["other"]
    assert client.delete("/api/templates/btn").status_code == 404


def test_macro_rename_duplicate_delete_endpoints(setup):
    client, storage = library_setup(setup)
    assert client.post("/api/macros/a/duplicate", json={"new_name": "a copy"}).get_json() == {"ok": True}
    assert client.post("/api/macros/a copy/rename", json={"new_name": "농사"}).get_json() == {"ok": True}
    assert storage.list_macros() == ["a", "b", "농사"]
    assert client.post("/api/macros/a/rename", json={"new_name": "b"}).status_code == 409
    assert client.post("/api/macros/a/rename", json={"new_name": "_x"}).status_code == 400
    assert client.delete("/api/macros/_autosave").status_code == 400
    assert client.delete("/api/macros/농사").get_json() == {"ok": True}
    assert client.delete("/api/macros/농사").status_code == 404
    assert storage.list_macros() == ["a", "b"]


def test_delete_needs_local_origin(setup):
    client, storage = library_setup(setup)
    r = client.delete("/api/templates/btn", headers={"Origin": "http://evil.example"})
    assert r.status_code == 403 and storage.list_templates() == ["btn", "other"]
