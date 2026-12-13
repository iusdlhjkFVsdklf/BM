"""HTTP API used by the editor page. Binds to 127.0.0.1 only (see run.py)."""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable

from urllib.parse import urlsplit

from flask import Flask, Response, jsonify, request, send_from_directory

from .env import EnvFactory, WindowGone, WindowNotFound
from .interpreter import MacroError
from .runner import Runner, RunnerBusy
from .storage import INPUT_MODES, InvalidName, Storage
from .updater import UpdateError
from .vision import best_match, encode_png


LOCAL_HOSTS = ("127.0.0.1", "localhost")


def _host_name(netloc: str) -> str:
    return (urlsplit("//" + netloc).hostname or "").lower()


def _err(message: str, code: int):
    return jsonify({"error": message}), code


def create_app(
    runner: Runner,
    storage: Storage,
    env_factory: EnvFactory,
    list_windows: Callable[[], list[str]],
    web_dir: Path,
    sleep: Callable[[float], None] = time.sleep,
    updater=None,
    restart: Callable[[], None] | None = None,
    restart_delay: float = 1.0,
) -> Flask:
    app = Flask(__name__, static_folder=None)
    update_lock = threading.Lock()
    updating = {"busy": False}
    web_dir = Path(web_dir)
    last_capture: dict = {"image": None}
    capture_lock = threading.Lock()

    @app.before_request
    def local_only():
        # Block other websites (DNS rebinding, cross-site requests) from driving the app.
        if _host_name(request.host) not in LOCAL_HOSTS:
            return _err("Forbidden host", 403)
        origin = request.headers.get("Origin")
        if origin and request.method != "GET" and _host_name(urlsplit(origin).netloc) not in LOCAL_HOSTS:
            return _err("Forbidden origin", 403)
        return None

    # ---- page ----------------------------------------------------------------
    @app.get("/")
    def index():
        return send_from_directory(web_dir, "index.html")

    @app.get("/<path:path>")
    def static_file(path):
        return send_from_directory(web_dir, path)

    # ---- runner --------------------------------------------------------------
    @app.get("/api/status")
    def status():
        try:
            since = int(request.args.get("since", 0))
        except ValueError:
            since = 0
        return jsonify(runner.status(since))

    @app.post("/api/run")
    def run():
        macro = request.get_json(silent=True)
        if updating["busy"]:
            return _err("An update is being installed", 409)
        try:
            runner.start(macro)
        except RunnerBusy as exc:
            return _err(str(exc), 409)
        except MacroError as exc:
            return _err(exc.message, 400)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            return _err(f"Invalid macro: {exc}", 400)
        return jsonify({"ok": True})

    @app.post("/api/stop")
    def stop():
        runner.stop()
        return jsonify({"ok": True})

    @app.post("/api/pause")
    def pause():
        runner.pause()
        return jsonify({"ok": True})

    @app.post("/api/resume")
    def resume():
        runner.resume()
        return jsonify({"ok": True})

    # ---- macros --------------------------------------------------------------
    @app.get("/api/macros")
    def macros():
        return jsonify({"names": storage.list_macros()})

    @app.get("/api/macros/<name>")
    def get_macro(name):
        try:
            return jsonify(storage.load_macro(name))
        except InvalidName as exc:
            return _err(str(exc), 400)
        except FileNotFoundError as exc:
            return _err(str(exc), 404)
        except ValueError as exc:
            return _err(str(exc), 422)

    @app.put("/api/macros/<name>")
    def put_macro(name):
        try:
            storage.save_macro(name, request.get_json(silent=True))
        except (ValueError, TypeError, AttributeError) as exc:  # InvalidName is a ValueError
            return _err(str(exc), 400)
        return jsonify({"ok": True})

    # ---- windows -------------------------------------------------------------
    @app.get("/api/windows")
    def windows():
        try:
            titles = list_windows()
        except Exception as exc:
            return _err(f"Could not list windows: {exc}", 500)
        return jsonify({"titles": titles})

    # ---- capture + templates ---------------------------------------------------
    def grab_target(settings):
        """Returns (image, None) or (None, error response)."""
        if not isinstance(settings, dict):
            return None, _err("Missing settings", 400)
        title = str(settings.get("target_window", "")).strip()
        if not title:
            return None, _err("Pick a target window first", 400)
        mode = settings.get("input_mode", "background")
        if mode not in INPUT_MODES:
            return None, _err(f"Unknown input mode '{mode}'", 400)
        try:
            env = env_factory({"input_mode": mode, "target_window": title})
            image = env.screen.grab()
        except WindowNotFound:
            return None, _err(f"Window '{title}' is not open", 404)
        except WindowGone as exc:
            return None, _err(str(exc), 409)
        with capture_lock:
            last_capture["image"] = image
        return image, None

    @app.post("/api/capture")
    def capture():
        body = request.get_json(silent=True) or {}
        try:
            delay = min(10.0, max(0.0, float(body.get("delay", 0))))
        except (TypeError, ValueError):
            delay = 0.0
        if delay:
            sleep(delay)
        image, error = grab_target(body.get("settings"))
        if error:
            return error
        h, w = image.shape[:2]
        return jsonify({"width": int(w), "height": int(h)})

    @app.get("/api/capture.png")
    def capture_png():
        with capture_lock:
            image = last_capture["image"]
        if image is None:
            return _err("No capture yet", 404)
        return Response(encode_png(image), mimetype="image/png", headers={"Cache-Control": "no-store"})

    @app.get("/api/templates")
    def templates():
        return jsonify({"names": storage.list_templates()})

    @app.get("/api/templates/<name>.png")
    def template_png(name):
        try:
            image = storage.load_template(name)
        except InvalidName as exc:
            return _err(str(exc), 400)
        except FileNotFoundError as exc:
            return _err(str(exc), 404)
        return Response(encode_png(image), mimetype="image/png", headers={"Cache-Control": "no-store"})

    @app.post("/api/templates")
    def save_template():
        body = request.get_json(silent=True) or {}
        with capture_lock:
            image = last_capture["image"]
        if image is None:
            return _err("Capture the window first", 404)
        try:
            x, y, w, h = (int(body[k]) for k in ("x", "y", "w", "h"))
        except (KeyError, TypeError, ValueError):
            return _err("Box needs x, y, w and h", 400)
        ih, iw = image.shape[:2]
        if w < 4 or h < 4:
            return _err("Box is too small (at least 4 x 4 pixels)", 400)
        if x < 0 or y < 0 or x + w > iw or y + h > ih:
            return _err("Box is outside the capture", 400)
        try:
            storage.save_template(str(body.get("name", "")), image[y : y + h, x : x + w].copy())
        except ValueError as exc:
            return _err(str(exc), 400)
        return jsonify({"ok": True})

    @app.post("/api/templates/<name>/test")
    def test_template(name):
        body = request.get_json(silent=True) or {}
        try:
            template = storage.load_template(name)
        except InvalidName as exc:
            return _err(str(exc), 400)
        except FileNotFoundError as exc:
            return _err(str(exc), 404)
        image, error = grab_target(body.get("settings"))
        if error:
            return error
        try:
            confidence = min(0.99, max(0.50, float(body.get("confidence", 0.85))))
        except (TypeError, ValueError):
            confidence = 0.85
        m = best_match(image, template, bool(body.get("use_color", False)))
        if m is None:
            return jsonify({"found": False, "score": 0, "left": 0, "top": 0, "width": 0, "height": 0})
        return jsonify({
            "found": m.score >= confidence, "score": round(m.score, 4),
            "left": m.left, "top": m.top, "width": m.width, "height": m.height,
        })

    # ---- managing templates and macros ---------------------------------------
    def manage(action):
        try:
            result = action()
        except InvalidName as exc:
            return _err(str(exc), 400)
        except FileNotFoundError as exc:
            return _err(str(exc), 404)
        except FileExistsError as exc:
            return _err(str(exc), 409)
        except OSError as exc:  # e.g. file in use on Windows
            return _err(f"Could not change the file: {exc}", 500)
        return jsonify(dict({"ok": True}, **(result or {})))

    def new_name():
        name = (request.get_json(silent=True) or {}).get("new_name")
        if not isinstance(name, str):
            raise InvalidName("new_name is missing")
        return name

    @app.get("/api/library")
    def library():
        usage = storage.template_usage()
        templates = []
        for name in storage.list_templates():
            try:
                h, w = storage.load_template(name).shape[:2]
            except (FileNotFoundError, ValueError):
                h = w = 0
            templates.append({"name": name, "width": int(w), "height": int(h), "used_by": usage.get(name, [])})
        return jsonify({"templates": templates, "macros": storage.list_macros()})

    @app.post("/api/templates/<name>/rename")
    def rename_template(name):
        return manage(lambda: {"updated": storage.rename_template(name, new_name())})

    @app.delete("/api/templates/<name>")
    def delete_template(name):
        return manage(lambda: storage.delete_template(name) and None)

    @app.post("/api/macros/<name>/rename")
    def rename_macro(name):
        return manage(lambda: storage.rename_macro(name, new_name()))

    @app.post("/api/macros/<name>/duplicate")
    def duplicate_macro(name):
        return manage(lambda: storage.duplicate_macro(name, new_name()))

    @app.delete("/api/macros/<name>")
    def delete_macro(name):
        return manage(lambda: storage.delete_macro(name) and None)

    # ---- updates -------------------------------------------------------------
    @app.get("/api/version")
    def version():
        return jsonify({"version": updater.current_version() if updater else "dev"})

    @app.get("/api/update/check")
    def update_check():
        if updater is None:
            return _err("Updates are turned off", 503)
        try:
            return jsonify(updater.check())
        except UpdateError as exc:
            return _err(str(exc), 502)

    @app.post("/api/update/apply")
    def update_apply():
        if updater is None:
            return _err("Updates are turned off", 503)
        if not update_lock.acquire(blocking=False):
            return _err("An update is already being installed", 409)
        try:
            updating["busy"] = True  # blocks new runs from here on
            if runner.state in ("running", "paused"):
                updating["busy"] = False
                return _err("Stop the macro before updating", 409)
            try:
                new_version = updater.apply()
            except UpdateError as exc:
                updating["busy"] = False
                return _err(str(exc), 502)
        finally:
            update_lock.release()
        if restart is not None:
            timer = threading.Timer(restart_delay, restart)
            timer.daemon = True
            timer.start()
        return jsonify({"ok": True, "version": new_version})

    return app
