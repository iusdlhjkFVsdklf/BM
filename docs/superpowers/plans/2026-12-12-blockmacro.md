# BlockMacro Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Windows macro tool where users drag Blockly blocks (loops, conditions, mouse, keyboard, OpenCV image matching) to automate one target window, in the background or foreground.

**Architecture:** A Flask server on 127.0.0.1 serves a Blockly page. The page sends the workspace JSON; a Python interpreter walks the block tree on one runner thread, checking a stop/pause flag before every block. A "target environment" (capture + input for one window) is injected, so everything except the thin Windows layer runs and is tested against a fake window on Linux.

**Tech Stack:** Python 3.11+, Flask, OpenCV (`opencv-python` on Windows / `opencv-python-headless` elsewhere), NumPy, mss, pydirectinput-rgx, pynput, ctypes (Win32), Blockly 13 (vendored from npm), pytest, Playwright (Node, pre-installed) for browser checks.

**Spec:** `docs/2026-12-12-blockmacro-design.md`

## Global Constraints

- Platform: Windows 10/11, Python 3.11+. Every module must still *import* on Linux; Windows-only calls live in `blockmacro/winapi.py` and fail with `NotSupportedError` off Windows.
- Server binds `127.0.0.1` only. No CDN or network loads: Blockly is served from `web/vendor/blockly/`.
- No block may execute arbitrary code.
- Macro file: `{"version": 1, "settings": {"input_mode": "background"|"foreground", "target_window": str}, "workspace": <Blockly JSON>}`. Default `input_mode` = `"background"`.
- Folders: `macros/*.json`, `templates/*.png`. Autosave name: `_autosave`. Names starting with `_` are hidden from lists.
- Safe names: `^[A-Za-z0-9 _-]{1,64}$`.
- Confidence range 0.50–0.99, default 0.85. Region `w = 0` means whole window.
- Stop/pause check slice: 0.05 s. Image polling interval: 0.1 s. Page status poll: ~150 ms. Capture countdown: 3 s.
- Hotkeys fixed: F8 = mouse position, F9 = run, F10 = stop. Fail-safe: real mouse at top-left screen corner (x <= 0 and y <= 0) stops the macro.
- All coordinates are target-window client coordinates.
- Commit after each task. Commit messages end with the session's attribution lines.

## Review Focus

1. Stop (button/F10) during a long wait, a `wait until image` or a `repeat forever` with no wait: the macro stops within 0.2 s and every held key/button is released. → Task 5.
2. An image block naming a template that was deleted or renamed: that block fails with "Template 'x' not found", no crash. → Task 7.
3. Empty block slots (repeat with no number, if with no condition, join with empty items): treated as 0 / false / "" with no crash. → Task 4.
4. A template larger than the window or region, or a region partly outside the window: "not found", never an OpenCV exception. → Task 2.
5. The target window is closed or minimized mid-run: the current block fails with a clear message, keys are released. → Task 5 (fake env raising `WindowGone`) and Task 9 (real `WindowScreen` checks).

---

## File Structure

```
blockmacro/                      project root (git repo)
  run.py                         entry: args, DPI, wiring, browser, hotkeys
  requirements.txt / requirements-dev.txt / pytest.ini / .gitignore / README.md
  blockmacro/
    __init__.py
    storage.py                   macros + templates on disk, name validation
    vision.py                    Screen protocol, FakeScreen, best_match/find_template, encode_png
    keys.py                      key names → virtual-key codes, combo parsing
    input_backends.py            InputBackend protocol, FakeInput, TrackingInput
    env.py                       TargetEnv, WindowNotFound, WindowGone, fake_env_factory
    winapi.py                    ctypes Win32 wrappers + pure helpers (lparam packing)
    target.py                    match_window, WindowScreen, BackgroundInput, ForegroundInput, make_env, list_window_titles
    interpreter.py               exceptions, Context, coercion, exec_stack/eval_input, run_workspace
    blocks/__init__.py           imports all block modules (registration)
    blocks/registry.py           STATEMENTS / VALUES dicts + decorators
    blocks/control.py            start, loops, if, waits, break, stop, log
    blocks/logic.py              logic/math/text/variable built-ins
    blocks/input_blocks.py       mouse + keyboard blocks
    blocks/image.py              image blocks
    runner.py                    Runner: thread, states, log, pause/stop
    server.py                    create_app(...) Flask routes
    hotkeys.py                   dispatch() + pynput listener
  web/
    index.html, style.css, blocks.js (block defs + toolbox), app.js (editor), tools.js (template tools)
    vendor/blockly/              blockly_compressed.js, blocks_compressed.js, msg/en.js
  macros/  templates/            created at runtime (gitignored except .gitkeep)
  tests/
    test_storage.py test_vision.py test_input.py test_interpreter.py test_runner.py
    test_input_blocks.py test_image_blocks.py test_server.py test_target.py test_hotkeys.py
    helpers.py                   workspace-building helpers for tests
    e2e/editor_check.mjs  e2e/tools_check.mjs
  docs/
```

---

### Task 1: Project scaffold and storage

**Files:**
- Create: `requirements.txt`, `requirements-dev.txt`, `pytest.ini`, `.gitignore`, `blockmacro/__init__.py`, `blockmacro/storage.py`, `macros/.gitkeep`, `templates/.gitkeep`
- Test: `tests/test_storage.py`

**Interfaces:**
- Produces (`blockmacro/storage.py`):
  - `class InvalidName(ValueError)`
  - `AUTOSAVE = "_autosave"`, `INPUT_MODES = ("background", "foreground")`
  - `def new_macro(workspace: dict, input_mode: str = "background", target_window: str = "") -> dict`
  - `def validate_macro(macro: dict) -> dict` — returns macro or raises `ValueError` (version must be 1, `workspace` a dict, `input_mode` in `INPUT_MODES`, `target_window` a str).
  - `class Storage(root: Path)` — creates `root/"macros"` and `root/"templates"`.
    - `list_macros() -> list[str]`, `load_macro(name) -> dict` (FileNotFoundError; ValueError on bad JSON/shape), `save_macro(name, macro: dict) -> None` (validates; atomic write via temp file + `os.replace`)
    - `list_templates() -> list[str]`, `template_path(name) -> Path`, `load_template(name) -> np.ndarray` (BGR; FileNotFoundError), `save_template(name, img: np.ndarray) -> None`

- [ ] **Step 1: Scaffold.** `git init` in `/home/user/blockmacro` (the design doc is already in `docs/`). `requirements.txt`:
  ```
  flask>=3.0
  numpy>=1.26
  opencv-python>=4.9; sys_platform == "win32"
  opencv-python-headless>=4.9; sys_platform != "win32"
  mss>=9.0
  pynput>=1.7
  pydirectinput-rgx>=2.1; sys_platform == "win32"
  ```
  `requirements-dev.txt`: `-r requirements.txt` and `pytest>=8`. `pytest.ini`: `testpaths = tests`. `.gitignore`: `.venv/`, `__pycache__/`, `macros/*.json`, `templates/*.png`, `web/vendor/` is **committed** (offline). Install: `python -m pip install -r requirements-dev.txt`.

- [ ] **Step 2: Write failing tests** in `tests/test_storage.py`:
  ```python
  def test_macro_round_trip(tmp_path):
      s = Storage(tmp_path); m = new_macro({"blocks": {}}, "foreground", "Notepad")
      s.save_macro("farm 1", m)
      assert s.load_macro("farm 1") == m and s.list_macros() == ["farm 1"]

  def test_autosave_hidden_from_list(tmp_path):
      s = Storage(tmp_path); s.save_macro(AUTOSAVE, new_macro({}))
      assert s.list_macros() == []

  @pytest.mark.parametrize("bad", ["", "../x", "a/b", "a\\b", "x" * 65, "a.json"])
  def test_unsafe_names_rejected(tmp_path, bad):
      with pytest.raises(InvalidName): Storage(tmp_path).save_macro(bad, new_macro({}))

  def test_corrupt_macro_raises_value_error(tmp_path):
      s = Storage(tmp_path); (tmp_path / "macros" / "_autosave.json").write_text("{not json")
      with pytest.raises(ValueError): s.load_macro(AUTOSAVE)

  def test_bad_input_mode_rejected(tmp_path):
      with pytest.raises(ValueError): Storage(tmp_path).save_macro("a", new_macro({}, "turbo"))

  def test_template_round_trip(tmp_path):
      s = Storage(tmp_path); img = np.full((10, 20, 3), 7, np.uint8)
      s.save_template("ok_button", img)
      assert s.list_templates() == ["ok_button"]
      assert (s.load_template("ok_button") == img).all()

  def test_missing_template(tmp_path):
      with pytest.raises(FileNotFoundError): Storage(tmp_path).load_template("nope")
  ```
- [ ] **Step 3:** Run `python -m pytest tests/test_storage.py -v` → FAIL (module missing).
- [ ] **Step 4:** Implement `blockmacro/storage.py` per Interfaces. Lists are sorted; templates use `cv2.imwrite`/`cv2.imread` (`imread` returning `None` → FileNotFoundError).
- [ ] **Step 5:** Run tests → PASS.
- [ ] **Step 6: Commit** `git add -A && git commit -m "Scaffold project and macro/template storage"`

---

### Task 2: Vision (template matching)

**Files:**
- Create: `blockmacro/vision.py`
- Test: `tests/test_vision.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Match: x: int; y: int; score: float; left: int; top: int; width: int; height: int` — `x, y` = centre, window coordinates.
  - `class Screen(Protocol): def grab(self) -> np.ndarray` — BGR uint8 image of the target window's client area.
  - `class FakeScreen(frames: list[np.ndarray])` — `grab()` returns the next frame; the last one repeats. Attribute `grabs: int`.
  - `Region = tuple[int, int, int, int] | None` (x, y, w, h; `w == 0` → None)
  - `def best_match(image, template, use_color=False, region: Region=None) -> Match | None` — best location whatever the score; `None` only when the template does not fit the (clipped) search area.
  - `def find_template(image, template, confidence=0.85, use_color=False, region: Region=None) -> Match | None` — `best_match` filtered by `score >= confidence`.
  - `def is_black(image) -> bool` — `image.max() < 8`.
  - `def encode_png(image) -> bytes`

- [ ] **Step 1: Write failing tests:**
  ```python
  def scene_with_patch():  # 200x300 noise scene, distinctive 20x30 patch at left=50, top=40
      rng = np.random.default_rng(1); img = rng.integers(0, 255, (200, 300, 3), np.uint8)
      patch = rng.integers(0, 255, (20, 30, 3), np.uint8); img[40:60, 50:80] = patch
      return img, patch

  def test_finds_patch_centre():
      img, patch = scene_with_patch(); m = find_template(img, patch)
      assert (m.left, m.top, m.x, m.y) == (50, 40, 65, 50) and m.score > 0.99

  def test_below_confidence_returns_none():
      img, _ = scene_with_patch(); other = np.random.default_rng(9).integers(0, 255, (20, 30, 3), np.uint8)
      assert find_template(img, other, confidence=0.85) is None
      assert best_match(img, other) is not None

  def test_region_offsets_coordinates():
      img, patch = scene_with_patch(); m = find_template(img, patch, region=(30, 30, 100, 60))
      assert (m.left, m.top) == (50, 40)

  def test_region_excluding_patch_not_found():
      img, patch = scene_with_patch(); assert find_template(img, patch, region=(150, 100, 100, 80)) is None

  def test_template_bigger_than_area_is_none():          # Review Focus 4
      img, _ = scene_with_patch()
      assert find_template(img, np.zeros((300, 400, 3), np.uint8)) is None
      assert find_template(img, np.zeros((20, 30, 3), np.uint8), region=(290, 190, 50, 50)) is None

  def test_color_mode_tells_red_from_green():
      img = np.zeros((100, 100, 3), np.uint8); img[10:30, 10:30] = (0, 0, 255); img[60:80, 60:80] = (0, 255, 0)
      green = np.zeros((24, 24, 3), np.uint8); green[2:22, 2:22] = (0, 255, 0)
      m = find_template(img, green, use_color=True, confidence=0.9); assert (m.x, m.y) == (70, 70)

  def test_fake_screen_advances_then_repeats():
      a, b = np.zeros((2, 2, 3), np.uint8), np.ones((2, 2, 3), np.uint8); s = FakeScreen([a, b])
      assert s.grab() is a and s.grab() is b and s.grab() is b
  ```
- [ ] **Step 2:** Run `python -m pytest tests/test_vision.py -v` → FAIL.
- [ ] **Step 3:** Implement. Clip the region to the image bounds before slicing; return `None` if the template is larger in either dimension than the slice. Grayscale via `cv2.cvtColor(..., COLOR_BGR2GRAY)` unless `use_color`. Use `cv2.matchTemplate(..., cv2.TM_CCOEFF_NORMED)` + `cv2.minMaxLoc`; treat NaN scores (flat templates) as 0.
- [ ] **Step 4:** Run tests → PASS.
- [ ] **Step 5: Commit** `"Add OpenCV template matching and fake screen"`

---

### Task 3: Keys, input interface, fake and tracking input

**Files:**
- Create: `blockmacro/keys.py`, `blockmacro/input_backends.py`, `blockmacro/env.py`
- Test: `tests/test_input.py`

**Interfaces:**
- Produces (`keys.py`):
  - `VK_CODES: dict[str, int]` — `a`–`z`, `0`–`9`, `f1`–`f12`, `enter`, `space`, `tab`, `esc`, `backspace`, `delete`, `insert`, `home`, `end`, `pageup`, `pagedown`, `up`, `down`, `left`, `right`, `shift`, `ctrl`, `alt`, `win`.
  - `def check_key(name: str) -> str` — strip + lowercase; `ValueError(f"Unknown key '{name}'")` if not in `VK_CODES`.
  - `def parse_combo(text: str) -> list[str]` — `"Ctrl + C"` → `["ctrl", "c"]`; each part checked; empty → ValueError.
- Produces (`input_backends.py`):
  - `BUTTONS = ("left", "right", "middle")`
  - `class InputBackend(Protocol)`: `move(x, y)`, `click(button="left", clicks=1)`, `button_down(button)`, `button_up(button)`, `key_down(key)`, `key_up(key)`, `press(key)`, `hotkey(keys: list[str])`, `type_text(text)`, `scroll(clicks: int)`, `position() -> tuple[int, int]`, `real_cursor_on_screen() -> tuple[int, int]` (for the fail-safe).
  - `class FakeInput` — records `calls: list[tuple]` e.g. `("move", 10, 20)`, `("click", "left", 1)`, `("key_down", "a")`; `position()` returns last move (start `(0, 0)`); `real_cursor: tuple[int,int] = (500, 500)` returned by `real_cursor_on_screen()`.
  - `class TrackingInput(inner: InputBackend)` — same methods, forwards to `inner`; tracks `held_keys: set[str]`, `held_buttons: set[str]`; `release_all()` sends `key_up`/`button_up` for every held one; `failsafe_triggered() -> bool` = real cursor x <= 0 and y <= 0.
- Produces (`env.py`):
  - `class WindowNotFound(Exception)`, `class WindowGone(Exception)` (closed or minimized; message is user-facing)
  - `@dataclass class TargetEnv: input: InputBackend; screen: Screen`
  - `EnvFactory = Callable[[dict], TargetEnv]` (argument: macro `settings`)
  - `def fake_env_factory(frames: list[np.ndarray]) -> tuple[EnvFactory, list[FakeInput]]` — each call builds a fresh `FakeInput` + `FakeScreen(frames)` and appends the FakeInput to the returned list so tests can inspect it.

- [ ] **Step 1: Write failing tests:**
  ```python
  def test_parse_combo(): assert parse_combo(" Ctrl + C ") == ["ctrl", "c"]
  def test_unknown_key():
      with pytest.raises(ValueError, match="Unknown key 'banana'"): check_key("banana")
  def test_tracking_releases_held():
      f = FakeInput(); t = TrackingInput(f)
      t.key_down("shift"); t.button_down("left"); t.key_down("a"); t.key_up("a")
      f.calls.clear(); t.release_all()
      assert sorted(f.calls) == [("button_up", "left"), ("key_up", "shift")]
      assert not t.held_keys and not t.held_buttons
  def test_failsafe():
      f = FakeInput(); t = TrackingInput(f); assert not t.failsafe_triggered()
      f.real_cursor = (0, 0); assert t.failsafe_triggered()
  def test_fake_env_factory_records_inputs():
      factory, inputs = fake_env_factory([np.zeros((5, 5, 3), np.uint8)])
      env = factory({"input_mode": "background", "target_window": "x"}); env.input.move(1, 2)
      assert inputs[0].calls == [("move", 1, 2)] and env.screen.grab().shape == (5, 5, 3)
  ```
- [ ] **Step 2:** Run `python -m pytest tests/test_input.py -v` → FAIL.
- [ ] **Step 3:** Implement the three modules per Interfaces. `TrackingInput.click` does not change held state; `hotkey` does not either (the backend presses and releases).
- [ ] **Step 4:** Run tests → PASS.
- [ ] **Step 5: Commit** `"Add key names, input interface, fake and tracking input"`

---

### Task 4: Interpreter, control and logic blocks

**Files:**
- Create: `blockmacro/interpreter.py`, `blockmacro/blocks/__init__.py`, `blockmacro/blocks/registry.py`, `blockmacro/blocks/control.py`, `blockmacro/blocks/logic.py`, `tests/helpers.py`
- Test: `tests/test_interpreter.py`

**Interfaces:**
- Consumes: `TrackingInput` (Task 3), `Screen` (Task 2), `Storage` (Task 1).
- Produces (`interpreter.py`):
  - Exceptions: `StopRequested`, `StopMacro`, `BreakLoop`, `ContinueLoop`, `class MacroError(Exception)` with attributes `block_id: str`, `message: str`.
  - `@dataclass class Context`: `input: TrackingInput`, `screen: Screen`, `storage: Storage`, `checkpoint: Callable[[str], None]` (called with block id; raises `StopRequested`), `log: Callable[[str, str], None]` (text, level), `sleep_slice: float = 0.05`, `variables: dict[str, Any]` (key = Blockly variable id), `last_match: Match | None = None`, `warned: set[str]` (one-time hints).
  - `Context.sleep(seconds: float) -> None` — sleeps in `sleep_slice` steps, calling `checkpoint("")` between steps.
  - `def find_start(workspace: dict) -> dict | None` — first top-level block of type `macro_start` that is not disabled.
  - `def run_workspace(ctx, workspace) -> None` — initialises every variable in `workspace["variables"]` to `0`, runs the start block's `DO` stack; no start block → `MacroError("", "Add a 'when Run pressed' block")`.
  - `def exec_stack(ctx, block: dict | None) -> None` — for each block in the `next` chain: skip if disabled (`"enabled": false` or non-empty `"disabledReasons"`), `ctx.checkpoint(block["id"])`, run its `STATEMENTS[type]`. Any exception other than `StopRequested/StopMacro/BreakLoop/ContinueLoop/MacroError` becomes `MacroError(block["id"], str(exc))`. Unknown type → `MacroError(id, "Unknown block type: <type>")`.
  - `def eval_input(ctx, block, name: str, default: Any) -> Any` — the input's `block`, else its `shadow`, else `default`; evaluated with `VALUES[type]` (same error wrapping, but no checkpoint).
  - `def statement_input(block, name) -> dict | None`, `def field(block, name, default=None)`.
  - Coercion: `to_number(v) -> float` (bool → 0/1, `""`/None → 0, numeric text → float, other text → `ValueError(f"Expected a number, got '{v}'")`), `to_bool(v) -> bool`, `to_text(v) -> str` (whole floats print without `.0`).
- Produces (`blocks/registry.py`): `STATEMENTS: dict[str, Callable[[Context, dict], None]]`, `VALUES: dict[str, Callable[[Context, dict], Any]]`, decorators `@statement("type")`, `@value("type")`. `blocks/__init__.py` imports `control, logic, input_blocks, image` (the last two are added in Tasks 6–7; until then import only what exists).
- Block types and Blockly field/input names (shared with `web/blocks.js`):

  | type | inputs / fields |
  |---|---|
  | `macro_start` | statement `DO` |
  | `controls_repeat_ext` | value `TIMES`, statement `DO` |
  | `macro_forever` | statement `DO` |
  | `controls_whileUntil` | field `MODE` (`WHILE`/`UNTIL`), value `BOOL`, statement `DO` |
  | `controls_if` | `extraState: {elseIfCount, hasElse}`; `IF0..IFn`, `DO0..DOn`, `ELSE` |
  | `controls_flow_statements` | field `FLOW` (`BREAK`/`CONTINUE`) |
  | `macro_wait` | value `SECONDS` |
  | `macro_wait_random` | values `MIN`, `MAX` |
  | `macro_stop` | — |
  | `macro_log` | value `TEXT` |
  | `logic_compare` | field `OP` (`EQ NEQ LT LTE GT GTE`), values `A`, `B` |
  | `logic_operation` | field `OP` (`AND`/`OR`), values `A`, `B` |
  | `logic_negate` | value `BOOL` |
  | `logic_boolean` | field `BOOL` (`TRUE`/`FALSE`) |
  | `math_number` | field `NUM` |
  | `math_arithmetic` | field `OP` (`ADD MINUS MULTIPLY DIVIDE POWER`), values `A`, `B` |
  | `math_random_int` | values `FROM`, `TO` (inclusive) |
  | `text` | field `TEXT` |
  | `text_join` | `extraState: {itemCount}`, values `ADD0..ADDn` |
  | `variables_get` | field `VAR: {id}` |
  | `variables_set` | field `VAR: {id}`, value `VALUE` |
  | `math_change` | field `VAR: {id}`, value `DELTA` |

  Empty-input defaults: numbers 0, booleans false, text "". `logic_compare EQ/NEQ` compares numbers when both sides coerce to numbers, else text. Division by zero → `MacroError` on that block ("Division by zero"). Loops catch `BreakLoop`/`ContinueLoop`. `macro_log` calls `ctx.log(to_text(v), "info")`.

- [ ] **Step 1: Write `tests/helpers.py`** with small builders that emit Blockly JSON: `blk(type, id=None, fields=None, inputs=None, next=None, extra=None) -> dict` (auto ids `b1, b2…`), `stack(*blocks) -> dict` (chains via `next`), `stmt(block) -> {"block": block}`, `val(block) -> {"block": block}`, `num(n)`, `txt(s)`, `workspace(start_body, variables=()) -> dict`, and `make_ctx(frames=None, storage_root=None) -> tuple[Context, FakeInput, list[tuple[str,str]]]` using a no-op checkpoint and a log list.
- [ ] **Step 2: Write failing tests** in `tests/test_interpreter.py`:
  - `test_repeat_runs_body_n_times` — repeat 3 × log "hi" → log has 3 entries.
  - `test_nested_if_else_inside_repeat` — repeat 4 with var `i` changed by 1 and `if i > 2 → log "big" else log "small"` → `["small","small","big","big"]`.
  - `test_else_if_chain` — `extraState {"elseIfCount": 1, "hasElse": True}` picks branch `DO1`.
  - `test_while_until` — until `i >= 5` increments `i` → `ctx.variables[id] == 5`.
  - `test_break_and_continue` — forever loop breaks at `i == 3`; continue skips logging even numbers.
  - `test_empty_slots_use_defaults` (Review Focus 3) — repeat with no `TIMES` runs 0 times; `if` with no condition skips; `text_join` with `itemCount 2` and no items logs `""`.
  - `test_number_text_coercion` — `math_arithmetic ADD` of text "5" and number 2 → logs "7".
  - `test_bad_number_reports_block` — repeat with `TIMES` = text "abc" → `MacroError` whose `block_id` is the repeat block's id and message contains "Expected a number".
  - `test_division_by_zero_reports_block`.
  - `test_unknown_block_type`.
  - `test_disabled_blocks_skipped` — a log block with `"enabled": False` in the stack does not log.
  - `test_no_start_block` — `MacroError` with message "Add a 'when Run pressed' block".
  - `test_stop_block_raises_stopmacro`.
  - `test_checkpoint_called_with_each_block_id` — checkpoint records ids in order.
- [ ] **Step 3:** Run `python -m pytest tests/test_interpreter.py -v` → FAIL.
- [ ] **Step 4:** Implement `interpreter.py`, `registry.py`, `control.py`, `logic.py` per the table. `macro_wait` uses `ctx.sleep`; `macro_wait_random` sleeps `random.uniform(min, max)` (swap if min > max).
- [ ] **Step 5:** Run tests → PASS.
- [ ] **Step 6: Commit** `"Add block interpreter with control and logic blocks"`

---

### Task 5: Runner (thread, states, stop, pause, log)

**Files:**
- Create: `blockmacro/runner.py`
- Test: `tests/test_runner.py`

**Interfaces:**
- Consumes: `run_workspace`, `Context`, exceptions (Task 4); `EnvFactory`, `WindowNotFound`, `WindowGone` (Task 3); `TrackingInput`; `Storage`.
- Produces:
  - `class RunnerBusy(Exception)`
  - `class Runner(storage: Storage, env_factory: EnvFactory, slice_seconds: float = 0.05)`
    - `state: str` — `"idle" | "running" | "paused" | "stopped" | "error"`
    - `start(macro: dict) -> None` — raises `RunnerBusy` if running/paused. Validates before starting the thread: `target_window` empty → `MacroError("", "Pick a target window first")`; `find_start` None → the Task 4 message; `env_factory` raising `WindowNotFound` → `MacroError("", f"Window '{title}' is not open")`. Then runs on a daemon thread.
    - `run_blocking(macro: dict) -> None` — same work in the caller thread (tests, F9 not used).
    - `stop()`, `pause()`, `resume()`, `wait_until_done(timeout: float) -> bool`
    - `status(since: int = 0) -> dict` — `{"state", "block_id", "error_block_id", "error", "log": [{"seq", "level", "text"}], "last_seq"}`; log entries with `seq > since`; log capped at the last 500 entries.
    - `log(text: str, level: str = "info") -> None` (thread-safe)
    - `last_settings: dict | None` — settings of the last run (used by F8).
  - Checkpoint behaviour: sets `block_id` (when id non-empty); raises `StopRequested` if stop flag set; if `TrackingInput.failsafe_triggered()` → log "Fail-safe: mouse in top-left corner" and raise `StopRequested`; while paused, waits in `slice_seconds` steps (still honouring stop).
  - End of run (always, in `finally`): `input.release_all()`. Normal end → state `"idle"`, log "Macro finished". `StopRequested`/`StopMacro` → `"stopped"`, log "Macro stopped". `MacroError` → `"error"`, `error_block_id`, `error` = message, log level `"error"`. `WindowGone` → `"error"` with its message and the current block id. Any other exception → `"error"` with its text.

- [ ] **Step 1: Write failing tests** (use `fake_env_factory`, `tests/helpers.py` builders, `tmp_path` storage):
  - `test_runs_to_finish_and_idle`.
  - `test_stop_during_long_wait_is_fast` (Review Focus 1) — wait 10 s; `start`; `time.sleep(0.1)`; `stop()`; `wait_until_done(0.2)` is True; state `"stopped"`.
  - `test_stop_forever_loop_without_wait` (Review Focus 1) — forever loop of `variables_set`; stop within 0.2 s.
  - `test_stop_releases_held_keys` — hold `shift` down then wait 10 s; stop → the FakeInput's last calls include `("key_up", "shift")`.
  - `test_pause_and_resume` — forever loop with `math_change i by 1`, pause, read `i` twice 0.1 s apart → equal; resume → grows.
  - `test_error_sets_block_and_releases` — hold `ctrl`, then a bad block → state `"error"`, `error_block_id` = that block, `("key_up","ctrl")` sent.
  - `test_window_gone_mid_run` (Review Focus 5) — env whose `screen.grab` raises `WindowGone("Target window was closed")`; the test registers a throwaway statement type that calls `ctx.screen.grab()` (image blocks come in Task 7); state `"error"`, message passed through, held keys released.
  - `test_busy` — `start` while running → `RunnerBusy`.
  - `test_missing_target_window` / `test_window_not_open` — env factory raising `WindowNotFound` → `MacroError` message "Window 'Notepad' is not open"; state stays `"idle"`.
  - `test_failsafe_stops` — set `inputs[0].real_cursor = (0, 0)` mid-run → `"stopped"`.
  - `test_status_since` — only newer log entries returned.
- [ ] **Step 2:** Run `python -m pytest tests/test_runner.py -v` → FAIL.
- [ ] **Step 3:** Implement with one `threading.Lock` for state/log and two `threading.Event`s (stop, resume). `Context.checkpoint` and `Context.sleep` both use the runner's checkpoint, so waits stop within one slice.
- [ ] **Step 4:** Run tests → PASS, three times in a row to check the timing tests are stable: `for i in 1 2 3; do python -m pytest tests/test_runner.py -q || break; done`.
- [ ] **Step 5: Commit** `"Add runner with stop, pause, fail-safe and live status"`

---

### Task 6: Mouse and keyboard blocks

**Files:**
- Create: `blockmacro/blocks/input_blocks.py`; modify `blockmacro/blocks/__init__.py`
- Test: `tests/test_input_blocks.py`

**Interfaces:**
- Consumes: `Context.input` (TrackingInput), `eval_input`, `field`, `to_number`, `to_text`, `check_key`, `parse_combo`.
- Produces block types:

  | type | kind | fields / inputs | calls |
  |---|---|---|---|
  | `mouse_move` | stmt | values `X`, `Y` | `move(x, y)` |
  | `mouse_click` | stmt | fields `BUTTON` (`left/right/middle`), `COUNT` (`1`/`2`) | `click(button, count)` |
  | `mouse_click_at` | stmt | fields `BUTTON`, `COUNT`; values `X`, `Y` | `move` then `click` |
  | `mouse_button` | stmt | fields `BUTTON`, `ACTION` (`down`/`up`) | `button_down`/`button_up` |
  | `mouse_drag` | stmt | values `X1 Y1 X2 Y2` | `move(x1,y1)`, `button_down("left")`, `ctx.sleep(0.05)`, `move(x2,y2)`, `button_up("left")` |
  | `mouse_scroll` | stmt | value `CLICKS` | `scroll(int)` |
  | `mouse_x` / `mouse_y` | value | — | `position()[0/1]` |
  | `key_press` | stmt | field `KEY` | `press(check_key)` |
  | `key_hold` | stmt | fields `KEY`, `ACTION` (`down`/`up`) | `key_down`/`key_up` |
  | `key_combo` | stmt | field `COMBO` | `hotkey(parse_combo)` |
  | `key_type` | stmt | value `TEXT` | `type_text(to_text)` |

  Coordinates are rounded to `int`.

- [ ] **Step 1: Write failing tests:** one test per row asserting the FakeInput `calls` (e.g. `mouse_click_at` with X=10.4, Y=20.6, `right`, `2` → `[("move", 10, 21), ("click", "right", 2)]`); `test_unknown_key_errors_on_block` (KEY `"banana"` → `MacroError` with the block id and "Unknown key 'banana'"); `test_mouse_x_after_move` logs `"15"`.
- [ ] **Step 2:** Run `python -m pytest tests/test_input_blocks.py -v` → FAIL.
- [ ] **Step 3:** Implement per table; register in `blocks/__init__.py`.
- [ ] **Step 4:** Run tests → PASS.
- [ ] **Step 5: Commit** `"Add mouse and keyboard blocks"`

---

### Task 7: Image blocks

**Files:**
- Create: `blockmacro/blocks/image.py`; modify `blockmacro/blocks/__init__.py`
- Test: `tests/test_image_blocks.py`

**Interfaces:**
- Consumes: `find_template`, `is_black`, `Match` (Task 2); `Storage.load_template` (Task 1); `Context.screen`, `Context.last_match`, `Context.sleep`, `Context.warned`.
- Produces:
  - Shared fields on every image block: `TEMPLATE` (name), `CONFIDENCE` (number, clamped to 0.50–0.99), `COLOR` (`TRUE`/`FALSE`), `RX`, `RY`, `RW`, `RH` (numbers; `RW == 0` → whole window).
  - `def image_options(block) -> ImageOptions` (`template: str, confidence: float, use_color: bool, region: Region`).
  - `def look(ctx, block) -> Match | None` — loads the template (missing → `MacroError(id, f"Template '{name}' not found")`; empty name → `"Pick a template"`), grabs once, if `is_black(frame)` and `"black"` not in `ctx.warned` → log warning "The window capture is black. This window may not support background capture; try Foreground mode." once; runs `find_template`; on a match sets `ctx.last_match`.
  - `def look_until(ctx, block, seconds: float) -> Match | None` — repeats `look` every 0.1 s via `ctx.sleep(0.1)` until found or time is up (always at least one look).

  | type | kind | extra fields / inputs | behaviour |
  |---|---|---|---|
  | `image_found` | value | — | `look(...) is not None` |
  | `image_appears` | value | value `SECONDS` | `look_until(...) is not None` |
  | `image_wait` | stmt | value `TIMEOUT`; field `ON_TIMEOUT` (`continue`/`stop`) | on timeout: log warning or raise `MacroError(id, f"'{name}' did not appear within {t} s")` |
  | `image_click` | stmt | fields `BUTTON`, `OFFSET_X`, `OFFSET_Y`, `ON_MISSING` (`skip`/`stop`) | found → `move(x+ox, y+oy)`, `click(button, 1)`; missing → log warning or `MacroError(id, f"'{name}' not found")` |
  | `match_x` / `match_y` | value | — | from `ctx.last_match`; none yet → `MacroError(id, "No image has been matched yet")` |

- [ ] **Step 1: Write failing tests** (save the Task 2 patch as template `"btn"` in tmp storage; FakeScreen frames):
  - `test_if_image_found_clicks_it` — `if image_found(btn) → image_click(btn)` → calls `[("move", 65, 50), ("click", "left", 1)]`.
  - `test_image_appears_on_third_frame` — frames `[blank, blank, scene]`, `image_appears` with 5 s → true; `screen.grabs == 3`.
  - `test_image_wait_timeout_stop` — blank frames, TIMEOUT 0.3, `stop` → `MacroError` "did not appear within".
  - `test_image_click_missing_skip_logs_warning`.
  - `test_missing_template_errors_on_block` (Review Focus 2) — template `"deleted"` → `MacroError` with that block id and "Template 'deleted' not found".
  - `test_region_and_offset` — region `(30, 30, 100, 60)`, offset `(5, -5)` → move `(70, 45)`.
  - `test_match_x_before_any_match_errors`.
  - `test_black_capture_warns_once` — all-zero frames, two `image_found` → exactly one warning containing "Foreground mode".
- [ ] **Step 2:** Run `python -m pytest tests/test_image_blocks.py -v` → FAIL.
- [ ] **Step 3:** Implement per Interfaces; register in `blocks/__init__.py`.
- [ ] **Step 4:** Run all tests `python -m pytest -q` → PASS.
- [ ] **Step 5: Commit** `"Add image recognition blocks"`

---

### Task 8: Server API

**Files:**
- Create: `blockmacro/server.py`, `web/index.html` (placeholder `<h1>BlockMacro</h1>` until Task 11)
- Test: `tests/test_server.py`

**Interfaces:**
- Consumes: `Runner`, `RunnerBusy`, `MacroError` (Tasks 4–5), `Storage`, `InvalidName`, `validate_macro`, `EnvFactory`, `WindowNotFound`, `WindowGone`, `best_match`, `encode_png`.
- Produces: `def create_app(runner: Runner, storage: Storage, env_factory: EnvFactory, list_windows: Callable[[], list[str]], web_dir: Path, sleep: Callable[[float], None] = time.sleep) -> Flask`

  | method & path | body | response |
  |---|---|---|
  | `GET /` and static files | | from `web_dir` |
  | `GET /api/status?since=N` | | `runner.status(N)` |
  | `POST /api/run` | macro | `{"ok": true}`; 409 `{"error"}` busy; 400 `{"error"}` on `MacroError`/invalid macro |
  | `POST /api/stop` `/api/pause` `/api/resume` | | `{"ok": true}` |
  | `GET /api/macros` | | `{"names": [...]}` |
  | `GET /api/macros/<name>` | | macro; 404 missing; 422 `{"error"}` corrupt |
  | `PUT /api/macros/<name>` | macro | `{"ok": true}`; 400 bad name/shape |
  | `GET /api/windows` | | `{"titles": [...]}` |
  | `GET /api/templates` | | `{"names": [...]}` |
  | `GET /api/templates/<name>.png` | | PNG; 404 |
  | `POST /api/capture` | `{"settings": {...}, "delay": 3}` | sleeps `delay` (0–10), grabs the target window, keeps it as "last capture"; `{"width", "height"}`; 404 window not open; 409 window gone |
  | `GET /api/capture.png` | | last capture PNG; 404 if none |
  | `POST /api/templates` | `{"name", "x", "y", "w", "h"}` | crops last capture, saves; 400 bad name / box outside / w or h < 4; 404 no capture |
  | `POST /api/templates/<name>/test` | `{"settings", "confidence", "use_color"}` | grabs (stored as last capture), `best_match`; `{"found": score >= confidence, "score", "left", "top", "width", "height"}` (`found: false`, score 0 if it cannot fit) |

- [ ] **Step 1: Write failing tests** using `app.test_client()`, `fake_env_factory`, `sleep=lambda s: None`, `list_windows=lambda: ["Fake Game"]`:
  - run → poll status until `"idle"` → log contains the logged text.
  - run twice quickly with a 10 s wait → second is 409; then stop.
  - run without start block → 400 with the message.
  - macro PUT/GET round trip; `PUT /api/macros/..%2Fx` → 400; corrupt `_autosave.json` → 422 (the page then starts empty, Task 11).
  - capture → crop → template listed → test returns `found: true` with left/top 50/40 on the Task 2 scene.
  - crop box outside capture → 400.
  - `GET /api/windows` → `{"titles": ["Fake Game"]}`.
  - capture when env factory raises `WindowNotFound` → 404 with message.
- [ ] **Step 2:** Run `python -m pytest tests/test_server.py -v` → FAIL.
- [ ] **Step 3:** Implement `create_app`. Route names via `<name>` are validated by Storage (`InvalidName` → 400).
- [ ] **Step 4:** Run tests → PASS.
- [ ] **Step 5: Commit** `"Add HTTP API for runner, macros, windows and templates"`

---

### Task 9: Windows layer (window finding, capture, background and foreground input)

**Files:**
- Create: `blockmacro/winapi.py`, `blockmacro/target.py`
- Test: `tests/test_target.py`

**Interfaces:**
- Produces (`winapi.py`) — every function raises `NotSupportedError(RuntimeError)` when `sys.platform != "win32"`, except the pure helpers:
  - Pure: `make_lparam(x: int, y: int) -> int` = `((y & 0xFFFF) << 16) | (x & 0xFFFF)`; `key_lparam(scan: int, up: bool) -> int` = `1 | (scan << 16)` plus bits 30 and 31 when `up`; `wheel_wparam(clicks: int) -> int` = `((clicks * 120) & 0xFFFF) << 16`.
  - Win32: `enable_dpi_awareness() -> None` (no-op off Windows; `SetProcessDpiAwarenessContext(-4)`, fall back to `SetProcessDpiAwareness(2)`), `list_windows() -> list[tuple[int, str]]` (visible, non-empty title, not this app's own console), `window_exists(hwnd)`, `is_minimized(hwnd)`, `client_size(hwnd) -> (w, h)`, `client_to_screen(hwnd, x, y) -> (sx, sy)`, `screen_to_client(hwnd, sx, sy)`, `cursor_pos() -> (sx, sy)`, `bring_to_front(hwnd)`, `is_foreground(hwnd) -> bool`, `capture_window(hwnd) -> np.ndarray` (BGR, client area, `PrintWindow(hwnd, hdc, PW_CLIENTONLY | PW_RENDERFULLCONTENT)` = flags `1 | 2`), `child_at(hwnd, x, y) -> (child_hwnd, cx, cy)` (deepest child under client point via `ChildWindowFromPointEx(..., CWP_SKIPINVISIBLE | CWP_SKIPTRANSPARENT)` repeated, coordinates mapped with `MapWindowPoints`), `post(hwnd, msg, wparam, lparam)`, `scan_code(vk) -> int` (`MapVirtualKeyW(vk, 0)`), `send_unicode_text(text)` (SendInput `KEYEVENTF_UNICODE` down+up per UTF-16 unit).
- Produces (`target.py`):
  - `def match_window(windows: list[tuple[int, str]], query: str) -> int | None` — exact title match (case-insensitive) first, else first title containing `query` (case-insensitive); empty query → None.
  - `def list_window_titles() -> list[str]` — sorted unique titles.
  - `class WindowScreen(hwnd: int, mode: str)` — `grab()`: `not window_exists` → `WindowGone("The target window was closed")`; `is_minimized` → `WindowGone("The target window is minimized; restore it to continue")`; mode `"background"` → `capture_window`; `"foreground"` → `mss` grab of the client rect in screen coords.
  - `class BackgroundInput(hwnd)` — keeps its own `pos`; `move` posts `WM_MOUSEMOVE` to `child_at`; click/down/up post `WM_{L,R,M}BUTTONDOWN/UP` (+ `MK_*` wparam), double click adds `WM_*BUTTONDBLCLK`; key down/up post `WM_KEYDOWN/WM_KEYUP` with `VK_CODES` + `key_lparam`; `press` = down + up; `hotkey` = downs in order, ups reversed; `type_text` posts `WM_CHAR` per character; `scroll` posts `WM_MOUSEWHEEL` with `wheel_wparam` and **screen** coords in lparam; `real_cursor_on_screen` = `cursor_pos()`. Each call checks `window_exists` first (`WindowGone`).
  - `class ForegroundInput(hwnd)` — before each action, if not `is_foreground(hwnd)`: `bring_to_front`. `move` converts with `client_to_screen` and calls `pydirectinput.moveTo`; buttons/keys via `pydirectinput` (`mouseDown/mouseUp/click/keyDown/keyUp/press/hotkey/scroll`); `type_text` → `send_unicode_text`; `position()` → `screen_to_client(cursor_pos())`. `pydirectinput.FAILSAFE = False` and `PAUSE = 0` (our own fail-safe applies).
  - `def make_env(settings: dict) -> TargetEnv` — `match_window(list_windows(), target_window)`; none → `WindowNotFound(target_window)`; `foreground` → `bring_to_front` once; returns `TargetEnv(BackgroundInput(hwnd) or ForegroundInput(hwnd), WindowScreen(hwnd, mode))`. The Runner wraps `env.input` in `TrackingInput` (as it does for fake envs).
  - `def mouse_in_window(title: str) -> tuple[int, int] | None` — real cursor in that window's client coords (F8); None if window not open.

- [ ] **Step 1: Write failing tests** (pure, run everywhere):
  ```python
  def test_match_window_prefers_exact():
      wins = [(1, "Notepad++ - a.txt"), (2, "notepad"), (3, "Untitled - Notepad")]
      assert match_window(wins, "Notepad") == 2 and match_window(wins, "untitled") == 3
      assert match_window(wins, "") is None and match_window(wins, "Chrome") is None
  def test_make_lparam(): assert make_lparam(10, 20) == (20 << 16) | 10 and make_lparam(-1, 0) == 0xFFFF
  def test_key_lparam():
      assert key_lparam(0x1E, False) == 1 | (0x1E << 16)
      assert key_lparam(0x1E, True) == 1 | (0x1E << 16) | (1 << 30) | (1 << 31)
  def test_wheel_wparam(): assert wheel_wparam(-1) == ((-120) & 0xFFFF) << 16
  @pytest.mark.skipif(sys.platform == "win32", reason="non-Windows behaviour")
  def test_win32_calls_raise_off_windows():
      with pytest.raises(NotSupportedError): list_windows()
  ```
  Windows-only test (`@pytest.mark.skipif(sys.platform != "win32", ...)`): start `notepad.exe`, wait for it, `make_env({"input_mode": "background", "target_window": "Notepad"})`, `type_text("hello")`, then `capture_window` returns a non-black image of the client size; close Notepad without saving.
- [ ] **Step 2:** Run `python -m pytest tests/test_target.py -v` → FAIL.
- [ ] **Step 3:** Implement with `ctypes` (`user32`, `gdi32`) only, no pywin32. Declare `argtypes`/`restype` for every Win32 function used (64-bit handles). `capture_window`: `GetClientRect` → `CreateCompatibleDC`/`CreateCompatibleBitmap` → `PrintWindow` → `GetDIBits` (32-bit top-down) → drop alpha.
- [ ] **Step 4:** Run tests → PASS here (Windows tests skipped). `python -c "import blockmacro.target"` succeeds on Linux.
- [ ] **Step 5: Commit** `"Add Windows layer: window matching, capture, background and foreground input"`

---

### Task 10: Hotkeys and the run.py entry point

**Files:**
- Create: `blockmacro/hotkeys.py`, `run.py`
- Test: `tests/test_hotkeys.py`

**Interfaces:**
- Consumes: `Runner`, `Storage`, `AUTOSAVE`, `make_env`, `list_window_titles`, `mouse_in_window`, `enable_dpi_awareness`, `create_app`, `fake_env_factory`.
- Produces:
  - `def dispatch(key: str, runner: Runner, storage: Storage, mouse_reader: Callable[[str], tuple[int,int] | None]) -> None`:
    - `"f8"`: title from the autosave's settings; position via `mouse_reader(title)`; log `f"Mouse at x={x}, y={y} in '{title}'"`, or `"Pick a target window first"` / `"Window '{title}' is not open"`.
    - `"f9"`: ignored unless state is `idle`, `stopped` or `error`; loads the autosave and `runner.start`; any error is logged (level `error`), never raised.
    - `"f10"`: `runner.stop()`.
  - `def start_listener(runner, storage, mouse_reader) -> object` — `pynput.keyboard.Listener` mapping `Key.f8/f9/f10` to `dispatch`; returns the listener.
  - `run.py` CLI: `--port` (default `8765`), `--no-browser`, `--fake`. Steps: `enable_dpi_awareness()`; `Storage(project root)`; if `--fake`: `fake_env_factory` with a generated 720×1280 scene (a few colored rectangles and text drawn with OpenCV), `list_windows = lambda: ["Fake Game"]`, `mouse_reader = lambda t: (100, 100)`, no listener; else real `make_env`, `list_window_titles`, `mouse_in_window`, `start_listener`. `create_app(...)`; open browser unless `--no-browser`; `app.run(host="127.0.0.1", port=port, threaded=True)`.

- [ ] **Step 1: Write failing tests:** `test_f9_runs_autosave`, `test_f9_ignored_while_running` (no `RunnerBusy` raised, no error logged, the first run continues), `test_f9_without_target_logs_error`, `test_f10_stops`, `test_f8_logs_position` (`mouse_reader` returns `(12, 34)` → log "Mouse at x=12, y=34 in 'Fake Game'"), `test_f8_window_not_open`.
- [ ] **Step 2:** Run `python -m pytest tests/test_hotkeys.py -v` → FAIL.
- [ ] **Step 3:** Implement `hotkeys.py` and `run.py`.
- [ ] **Step 4:** Run tests → PASS. Smoke: `python run.py --fake --no-browser --port 8799 &` then `curl -s 127.0.0.1:8799/api/windows` → `{"titles":["Fake Game"]}`; stop the server by its PID.
- [ ] **Step 5: Commit** `"Add hotkeys and app entry point with fake mode"`

---

### Task 11: Block editor page

**Files:**
- Create: `web/vendor/blockly/{blockly_compressed.js,blocks_compressed.js,msg/en.js}`, `web/blocks.js`, `web/app.js`, `web/style.css`; replace `web/index.html`
- Test: `tests/e2e/editor_check.mjs`

**Interfaces:**
- Consumes: the API table (Task 8); block types, field and input names (Tasks 4, 6, 7 tables, exactly).
- Produces (globals used by `tools.js` in Task 12): `window.bm = { workspace, settings: {input_mode, target_window}, currentMacro() -> macro, refreshTemplates() -> Promise<void>, log(text, level) }`.

- [ ] **Step 1: Vendor Blockly.** `npm pack blockly@13` in the scratchpad, extract, copy `blockly_compressed.js`, `blocks_compressed.js`, `msg/en.js` into `web/vendor/blockly/`. Check `ls web/vendor/blockly` shows the three files.
- [ ] **Step 2: `web/blocks.js`.** Define every custom block in JSON form with the exact type/field/input names from Tasks 4, 6, 7. `macro_start` has no previous connection (hat). Number fields for `CONFIDENCE` (min 0.5, max 0.99, precision 0.01, default 0.85), `RX RY RW RH`, `OFFSET_X/Y` (defaults 0). `TEMPLATE` is a dropdown whose options come from `bm.templateNames` (empty → `[["(no templates)", ""]]`). Value inputs get number/text shadows with sensible defaults (wait 1, repeat 10, timeout 10). Toolbox categories: Control, Logic, Math, Text, Variables (`custom: "VARIABLE"`), Mouse, Keyboard, Image, with the start block first in Control.
- [ ] **Step 3: `web/index.html` + `style.css`.** Top bar: target-window dropdown + refresh button, input-mode select (Background / Foreground), Run, Pause/Resume, Stop, Save As, Load (dropdown), state badge. Left/main: Blockly div. Bottom: log panel (errors red, warnings amber). A slot for Task 12 buttons ("Capture template", "Test template").
- [ ] **Step 4: `web/app.js`.** Order on load matters: fetch `/api/templates` **before** loading any workspace (dropdown values not in the option list are dropped by Blockly). Then `GET /api/macros/_autosave` (404 or 422 → empty workspace with just a start block, and a log warning for 422). `workspace.addChangeListener(Blockly.Events.disableOrphans)`. Autosave: debounce 500 ms, `PUT /api/macros/_autosave` with `currentMacro()`; settings changes also autosave. Run → `POST /api/run` (show error text in log). Poll `/api/status?since=` every 150 ms: append log, update badge, `workspace.highlightBlock(block_id)` while running; on `error` colour the `error_block_id` block red (`setColour("#d32f2f")`, original colour restored on next Run) and select it.
- [ ] **Step 5: Write `tests/e2e/editor_check.mjs`** (Node + pre-installed Playwright): start `python run.py --fake --no-browser --port 8799` as a child process, wait for `/api/status`; open the page; assert no console errors; assert toolbox category names include all eight; pick "Fake Game" target; build a workspace via `Blockly.serialization.workspaces.load` with start → repeat 2 → log "hello"; click Run; wait for two "hello" lines in the log panel; Save As "e2e"; reload page; Load "e2e"; assert the workspace has 3 blocks; kill server.
- [ ] **Step 6:** Run `node tests/e2e/editor_check.mjs` → prints `OK`. Take one screenshot (deviceScaleFactor 2) to `docs/screenshot-editor.png` for the user.
- [ ] **Step 7: Commit** `"Add Blockly editor page"`

---

### Task 12: Template tools on the page

**Files:**
- Create: `web/tools.js`; modify `web/index.html`, `web/style.css`
- Test: `tests/e2e/tools_check.mjs`

**Interfaces:**
- Consumes: `window.bm` (Task 11); `POST /api/capture`, `GET /api/capture.png`, `POST /api/templates`, `POST /api/templates/<name>/test` (Task 8).

- [ ] **Step 1: Capture template.** Button → modal shows a 3-2-1 countdown while `POST /api/capture {settings: bm.settings, delay: 3}` runs → shows `/api/capture.png?t=<now>` in a scrollable box at 100% scale (pixel coordinates must equal window coordinates) → mouse drag draws a rectangle → name field (validated against the safe-name rule client-side too) → Save → `POST /api/templates` → `bm.refreshTemplates()` (re-renders dropdowns without dropping selected values) → close.
- [ ] **Step 2: Test template.** Button → modal with template select, confidence slider (0.50–0.99, default 0.85), color checkbox → `POST /api/templates/<name>/test` → shows the capture with the match box drawn (green if found, orange if below confidence) and "score 0.93 (found)".
- [ ] **Step 3: Write `tests/e2e/tools_check.mjs`** (fake mode): capture with delay overridden to 0 via a `?fast=1` query flag read by `tools.js`; drag a box over a known rectangle in the fake scene; save as "red_box"; the Image block dropdown lists "red_box"; Test shows "found".
- [ ] **Step 4:** Run `node tests/e2e/tools_check.mjs` → `OK`; rerun `node tests/e2e/editor_check.mjs` → `OK`.
- [ ] **Step 5: Commit** `"Add template capture and test tools"`

---

### Task 13: README, Windows checklist, final verification

**Files:**
- Create: `README.md`

- [ ] **Step 1: README** sections: What it is; Install (Python 3.11+ from python.org, `py -m pip install -r requirements.txt`); Start (`py run.py`); First macro walkthrough (pick window → capture template → build "repeat forever: if image found → click on image; wait 1 s" → Run); Input modes (Background vs Foreground, when to switch, minimized windows not supported, combos unreliable in Background, black capture hint); Hotkeys F8/F9/F10 and fail-safe corner; Run as administrator note; Anti-cheat note; Files (`macros/`, `templates/`).
- [ ] **Step 2: Windows checklist** in README (tick boxes): Notepad background typing while another window is in front; browser page button click in Background; a covered window found by image block; moved window still works; Foreground mode in a game; 125% and 150% scaling clicks land on target; minimized window → clear error; closing window mid-run → clear error; F8/F9/F10; Stop during "wait until image"; mouse to top-left corner stops; `py -m pytest` passes on Windows (runs the Notepad test).
- [ ] **Step 3: Full verification:** `python -m pytest -q` (all pass; Windows-only skipped), `node tests/e2e/editor_check.mjs`, `node tests/e2e/tools_check.mjs`.
- [ ] **Step 4: Commit** `"Add README and Windows test checklist"`
