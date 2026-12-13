"""Start BlockMacro: python run.py  (add --fake to try it without a real window)."""
from __future__ import annotations

import argparse
import sys
import threading
import webbrowser
from pathlib import Path

from blockmacro.runner import Runner
from blockmacro.server import create_app
from blockmacro.storage import Storage
from blockmacro.updater import OfflineUpdater, Updater, restart_program
from blockmacro.winapi import enable_dpi_awareness

ROOT = Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser(description="BlockMacro: block-based macros with image recognition")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="don't open the browser")
    parser.add_argument("--fake", action="store_true", help="use a fake window (for trying it out and tests)")
    args = parser.parse_args()

    enable_dpi_awareness()
    storage = Storage(ROOT)

    if args.fake:
        from blockmacro.env import fake_env_factory, fake_scene

        env_factory, _ = fake_env_factory([fake_scene()])
        list_windows = lambda: ["Fake Game"]  # noqa: E731
        mouse_reader = lambda title: (100, 100) if title == "Fake Game" else None  # noqa: E731
    else:
        from blockmacro.target import list_window_titles, make_env, mouse_in_window

        env_factory, list_windows, mouse_reader = make_env, list_window_titles, mouse_in_window

    keep_awake = None
    if not args.fake:
        from blockmacro.winapi import keep_awake
    runner = Runner(storage, env_factory, keep_awake=keep_awake)
    updater = OfflineUpdater(ROOT) if args.fake else Updater(ROOT)

    def restart() -> None:
        runner.stop()
        runner.wait_until_done(3)
        restart_program(sys.argv)

    app = create_app(runner, storage, env_factory, list_windows, ROOT / "web",
                     updater=updater, restart=restart)

    if not args.fake:
        from blockmacro.hotkeys import start_listener

        start_listener(runner, storage, mouse_reader)

    url = f"http://127.0.0.1:{args.port}/"
    print(f"BlockMacro {updater.current_version()} is running at {url}  (F9 run, F10 stop, F8 mouse position; Ctrl+C here to quit)")
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    app.run(host="127.0.0.1", port=args.port, threaded=True)


if __name__ == "__main__":
    main()
