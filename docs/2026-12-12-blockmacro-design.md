# BlockMacro: Design

Date: 2026-12-12
Status: approved (target-window and background input added after first approval, at the user's request)

## 1. Intent

A macro program for **Windows** that automates repetitive work in **one target window**: a game, a desktop app or a website in a browser.
Macros are built from **drag-and-drop blocks**, Scratch-style: loops and if/else blocks nest other blocks, so you never write code.
The key feature is **OpenCV image recognition**: a macro reacts to what is in the window ("wait until the OK button appears, then click it") instead of clicking blindly.
Macros can run **in the background**: the target window does not need to be focused, so the user can keep using the PC while it runs.

## 2. Goals, non-goals, anti-goals

**Goals (v1)**
- Visual block editor in the browser with real drag-and-drop and nesting (Blockly).
- Loops, if/else, conditions, variables, waits.
- Each macro targets **one window**, picked from a list of open windows.
- **Two input modes**: Background (window does not need focus) and Foreground (real input, window brought to front; for games that ignore background input).
- Image blocks: find, wait for, and click on a template image, with adjustable match confidence; images are taken from the target window even when it is covered by other windows.
- Built-in tool to capture template images by dragging a box on a capture of the target window.
- Live highlighting of the running block; Run / Pause / Stop; F8 / F9 / F10 hotkeys.
- Save and load macros as files; autosave so work is never lost.
- Runs fully offline on the user's own PC.

**Non-goals (v1, may come later)**
- Minimized windows: Windows stops drawing them, so they cannot be seen or matched.
- Recording a macro by watching the user.
- Reading text on screen (OCR).
- Matching at different sizes/scales (template must be captured at the same window size it will be found at).
- More than one target window per macro.
- Scheduling macros to start at a set time.
- "Export as Python" button (planned extension on top of this design).
- Packaging as a single `.exe`.

**Anti-goals (would make it a failure even if it works)**
- A macro that cannot be stopped. Stopping must always work, even mid-wait or in an endless loop.
- Hiding from or bypassing game anti-cheat. The tool is for single-player, offline, or macro-tolerant games.
- Anything going online. The page and server stay on `127.0.0.1`; Blockly is bundled, not loaded from a CDN.
- Macro files that can run arbitrary code. There is no "run Python" block; a macro file can only do what the blocks do.

## 3. Constraints

- Target: Windows 10/11, Python 3.11+.
- Windows display scaling (125%, 150%) must not break coordinates: the app is per-monitor DPI aware.
- Background mode depends on the target program: many games read the hardware directly and ignore background input; some windows capture black in the background. Those use Foreground mode. The user accepted this.
- If the target program runs as administrator, Windows blocks input from normal programs; then BlockMacro must also be started as administrator (README).
- Development happens in a Linux container without a screen: logic must be testable with a fake window (fake capture + fake input). Real Windows behaviour is verified by the user with the README checklist.

## 4. Approaches considered

1. **Python interprets the block tree (chosen).** The page saves the workspace as Blockly JSON; Python walks the tree and runs one block at a time.
   Live highlight, clean Pause/Stop between blocks, only defined blocks can run, clear per-block errors. No standalone script output.
2. **Blocks generate a Python script that runs as a separate process.** Readable/exportable script and simple stop, but live highlight and pause are rough, errors are harder to tie back to a block, and it executes generated code.

Chosen by the user: **1**. Earlier the user also chose the **drag-and-drop browser editor** over a Tkinter block list and a text-file format.
Input: the user chose **two input modes** (Background, Foreground) over three (Background, Game, Normal).

## 5. How it works

### 5.1 Pieces

```
Browser page (Blockly)  <-- HTTP on 127.0.0.1 -->  Python app
  - block palette & canvas                        - Flask server (API + static files)
  - target window picker, input mode              - Runner: walks the block tree (1 background thread)
  - Run/Pause/Stop/Save/Load                      - Target: finds the window, captures it
  - log panel, template tools                     - Vision: OpenCV matching
  - polls /status every ~150 ms                   - Input: background / foreground backends
                                                  - Hotkeys: F8 / F9 / F10 (pynput)
```

- Start with `python run.py`: starts the server on `127.0.0.1` and opens the default browser.
- Live status uses simple polling, no websockets.
- The runner is the only worker thread (plus the hotkey listener). It checks the stop/pause flag before every block and inside waits (waits sleep in 50 ms slices), so Stop always reacts quickly.

### 5.2 Macro file format

A macro file (`macros/<name>.json`) holds:
- `version`: `1`.
- `settings`: `input_mode` (`"background"` or `"foreground"`, default `"background"`) and `target_window` (window title text).
- `workspace`: Blockly's own JSON serialization.

Only the stack under the **"when Run pressed"** start block runs. Loose blocks are faded and ignored. Disabled blocks are skipped.
Autosave: every change saves to `macros/_autosave.json`; it is reloaded on start.

### 5.3 Target window

- A dropdown above the canvas lists visible windows by title (refresh button). The chosen title is stored in the macro.
- At Run, the window is found by title: exact match first (case ignored), else the first window whose title contains the text. Not found → the macro does not start, and the log says so.
- **All coordinates are inside the window's client area** (top-left of the window's content = 0, 0): mouse blocks, image regions, match positions, the F8 readout. Moving the window does not break a macro.
- If the window closes or is minimized during a run, the current block fails with a clear message.

### 5.4 Block catalogue (v1)

**Start**: when Run pressed.

**Control**: repeat N times / repeat forever / repeat while / repeat until; if, else-if, else; wait N seconds; wait random between A and B seconds; break / continue loop; stop macro.

**Logic, math, text, variables**: Blockly built-ins (compare, and/or/not, true/false, numbers, arithmetic, random integer, text, join; set / change / get variable).

**Mouse** (window coordinates)
- move mouse to x, y
- click [left/right/middle] [single/double] (at the current mouse position)
- click [button] at x, y
- mouse [button] down / up
- drag from x1, y1 to x2, y2
- scroll N clicks
- mouse x / mouse y (values; in Background mode this is the macro's own mouse position, since the real mouse is not moved)

**Keyboard**
- press key [key]
- hold key [key] down / release key [key]
- press combo [ctrl+c style text] (unreliable in Background mode; documented)
- type text [text]

**Image** (search inside the target window)
- [template] is on screen? (true/false)
- [template] appears within N seconds? (true/false)
- wait until [template] appears (timeout N s; on timeout: continue / stop macro)
- click on [template] (button, offset x/y; if not found: skip / stop macro)
- last match x / last match y (values: centre of the last successful match)
- Every image block has: confidence 0.50-0.99 (default 0.85), "match colors" checkbox (default off), optional region x, y, w, h (w = 0 means whole window).

**Output**: log [text].

### 5.5 Image recognition

- Capture the target window's client area:
  - Background mode: `PrintWindow` with full-content flag, so covered windows still capture. An all-black capture logs a one-time hint to try Foreground mode.
  - Foreground mode: capture the window's area of the screen (`mss`), which works for more games.
- Grayscale by default, color when "match colors" is on; `cv2.matchTemplate(..., TM_CCOEFF_NORMED)`; best score wins; found when score >= confidence.
- Template larger than the search area → not found (never an OpenCV error).
- Templates are PNG files in `templates/`. Template dropdowns list that folder.

### 5.6 Input modes

- **Background (default)**: messages are posted straight to the window (or the child control under the click point): mouse move/down/up/wheel, key down/up, and characters for typed text. The real mouse and keyboard are not touched.
- **Foreground**: the window is brought to the front at Run (and again before an input action if it lost focus). Real low-level input via `SendInput` with scan codes (`pydirectinput-rgx`), which most games accept; text is typed as Unicode characters. Window coordinates are converted to screen coordinates.
- Both sit behind one interface (`move`, `click`, `button_down`, `button_up`, `key_down`, `key_up`, `press`, `hotkey`, `type_text`, `scroll`, `position`), plus a fake backend for tests.

### 5.7 Tools on the page

- **Capture template**: button → capture of the target window appears on the page immediately (no countdown, changed at the user's request) → drag a box → type a name → saved as `templates/<name>.png`.
- **Test template**: pick a template → searched in the target window now → shows the score and draws the match box.
- **F8**: writes the real mouse position, in target-window coordinates, into the log.

### 5.8 Running, stopping, errors

- States: idle, running, paused, stopped, error.
- **F9** = run the macro currently in the editor (from autosave), when idle. **F10** = Stop, always. Pause / Resume via button.
- (The top-left-corner fail-safe was removed at the user's request on 2026-12-13; F10 and Stop remain.)
- On stop or error the runner **releases every key and mouse button it is holding**.
- A failing block stops the macro, turns red and its reason goes to the log. The running block is highlighted live.
- Hotkeys are fixed in v1. Mouse moves jump straight to the target (no smooth movement).

### 5.9 Testing

- Runner, blocks, vision, storage and server are tested in the container with a fake window (fake capture frames + fake input).
- Pure helpers of the Windows layer (window matching, message parameter packing, key codes) are unit tested; Windows-only calls are tested on Windows only (skipped elsewhere).
- Browser checks (Playwright) against the app in fake mode.
- Final check on the user's Windows PC from the README checklist: Notepad and a browser in Background mode, a game in Foreground mode, a covered window, a moved window, scaling at 125%/150%, F8/F9/F10.

## 6. Left to the builder

- Exact block wording, colors, palette order, page layout and styling.
- Port number, library versions, internal API shape between page and server.
