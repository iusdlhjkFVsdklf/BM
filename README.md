# BlockMacro

Build Windows macros out of drag-and-drop blocks, with loops, conditions and **image recognition** (OpenCV).
A macro controls **one window** (a game, an app, or a website in a browser) and can run **in the background** while you use your PC.

![Editor](docs/screenshot-editor.png)

## Install

1. Install **Python 3.11 or newer** from [python.org](https://www.python.org/downloads/). On the installer's first screen, tick **"Add python.exe to PATH"**, then click **Install Now**.
2. Double-click **`start.bat`**. It finds Python, installs the required packages the first time, and starts BlockMacro.

If `start.bat` says Python was not found, Python is not installed yet (or was installed without "Add python.exe to PATH": run the installer again and choose *Modify*, or reinstall with the box ticked).

## Start

Double-click **`start.bat`**, or in a terminal in this folder run `py run.py` (or `python run.py`).

Your browser opens the editor at `http://127.0.0.1:8765/`. Everything stays on your PC; nothing goes online.
Close the black console window (or press Ctrl+C in it) to quit.

To try the editor without a real window, run `py run.py --fake`: it shows a pretend window called "Fake Game".

## Your first macro

1. Open the window you want to automate. In the editor, pick it in the **Window** list (press ↻ if it is not there).
2. Click **Capture** (capture a template). A picture of the window appears right away (in Background mode it can stay behind other windows). Drag a box around the button you want to find, give it a name such as `확인 버튼` or `ok_button`, and save. Names can use Korean or any other letters, numbers, spaces, `-` and `_`.
3. Click **Test** to check that it is found (green box, "found").
4. Build this from the block palette on the left:

   ```
   when Run pressed
     repeat forever
       if  image [ok_button] is on screen?
         click on image [ok_button]
       wait 1 seconds
   ```

5. Click **Run** (or press **F9**). The block that is running is highlighted. Press **Stop** (or **F10**) to stop it.

Use **Save as…** and **Load…** to keep several macros. Your current work is saved automatically.

## Blocks

| Category | Blocks |
|---|---|
| Control | when Run pressed, repeat N times, repeat forever, repeat while/until, if / else if / else, break / continue, wait, wait random, stop macro, log |
| Logic, Math, Text, Variables | compare, and/or/not, numbers, + − × ÷, random number, text, join, set / change / get variable |
| Mouse | move to x y, click, click at x y, button down/up, drag, scroll, mouse x / y |
| Keyboard | press key, hold / release key, press combo (`ctrl+c`), type text |
| Image | image is on screen?, image appears within N seconds?, wait until image appears, click on image, last match x / y |

- **All positions are inside the target window**: 0, 0 is the top-left corner of the window's content. Moving the window does not break a macro.
- Press **F8** to write the mouse position (in window coordinates) into the log, for filling in mouse blocks.
- Image blocks have a **confidence** (0.50–0.99, default 0.85: lower finds more, but can find the wrong thing), a **match colors** option (tells a red button from a green one), and an optional **search area** (w = 0 means the whole window).
- Key names: `a`–`z`, `0`–`9`, `f1`–`f12`, `enter`, `space`, `tab`, `esc`, `backspace`, `delete`, `insert`, `home`, `end`, `pageup`, `pagedown`, `up`, `down`, `left`, `right`, `shift`, `ctrl`, `alt`, `win`.

## Input modes

| | **Background** (default) | **Foreground** |
|---|---|---|
| Window needs focus | no, it can be behind other windows | yes, it is brought to the front |
| Your mouse and keyboard | untouched, keep working | used by the macro |
| Works with | most apps, Notepad, browsers, some games | most games |

- **If clicks or keys do nothing in Background mode**, the program reads the hardware directly (common in games). Switch to **Foreground**.
- **If the log says the capture is black**, the window cannot be captured in the background. Switch to **Foreground**.
- In Background mode, typing goes to the control you last clicked (or the middle of the window). Click the text box first if typing lands in the wrong place. Combos like `ctrl+c` are unreliable in Background mode.
- **Display scaling above 100%:** some older programs are not "DPI aware". In Background mode their clicks can land off-target (too far up-left). If that happens, use Foreground mode, or right-click the program's .exe → Properties → Compatibility → Change high DPI settings → tick "Override high DPI scaling behavior" (Application).
- **Minimized windows can't be seen.** Windows stops drawing them. The window can be behind others, but not minimized.

## Another virtual desktop, screen off, locked PC

- **Screen off / sleep:** while a macro runs, BlockMacro keeps the screen on and the PC awake (like a video player). Normal power settings come back when the macro stops.
- **Locked PC (Win+L):** Windows blocks input and capture for every program while locked. Macros can't run then.
- **Another virtual desktop (Win+Ctrl+arrows):** the target window can be on any desktop; it shows in the window list and macros start with F9 from any desktop.
  - **Background mode** keeps clicking and typing into it.
  - Some programs (many games, browsers) **stop drawing** while their desktop isn't showing. Then image blocks see a black or frozen picture and find nothing. If the log says "The window capture is black", that is what happened: keep that window on the desktop you're looking at (a second monitor works well).
  - **Foreground mode** needs the window in front of you, so it brings you back to that window's desktop.
- **Minimized windows** are never drawn by Windows: the macro stops with "minimized".

## Stopping and safety

- **F10** or the **Stop** button stops at once, even during a wait. Every held key and mouse button is released.
- If a block fails (template missing, window closed, unknown key…), the macro stops, that block turns **red** and the reason is in the log.

## Managing templates and macros

Click **Manage** in the top bar.

- **Templates** tab: every template with its picture, size and how many saved macros use it.
  - **Rename**: saved macros that use it (and the blocks you have open) switch to the new name, so nothing breaks.
  - **Re-capture**: take a fresh picture of the target window and drag a new box; the name stays, so every block keeps working.
  - **Delete**: asks first and names the saved macros that still use it.
- **Saved macros** tab: **Open**, **Rename**, **Duplicate**, **Delete**.
- Deleting never erases: files are moved to the `trash` folder (with the date and time in the name). To get one back, move it from `trash/templates` to `templates` (or `trash/macros` to `macros`) and remove the date from its name.
- **Save as** asks before replacing a saved macro with the same name.

## Updating

BlockMacro updates itself from its GitHub repository (github.com/iusdlhjkFVsdklf/BM).

- The version is shown next to the name in the top bar (for example `v1.0.0 ↻`). It checks for a new version each time the page opens. Click it to check again.
- When there is a new version, it changes to **→ update to v1.1.0**. Click it and confirm. BlockMacro downloads the new version, restarts, and the page reloads by itself.
- Your `macros` and `templates` folders are never touched. The old version is copied to `backup/<version>-<date>/` first, and if anything goes wrong while files are replaced, the old version is put back.
- Stop a running macro before updating: the update waits for that.
- Restarting by itself works when BlockMacro was started with `start.bat`, which also installs any new packages the update needs.

**Publishing a new version (for the maintainer):** raise the number in `VERSION` (e.g. `1.0.0` → `1.0.1`) and push to the `main` branch. Every BlockMacro copy then offers the update.

## Good to know

- If the target program runs **as administrator**, Windows blocks input from normal programs: start BlockMacro as administrator too (right-click `start.bat` → Run as administrator).
- Online games with **anti-cheat** may ban any macro tool. BlockMacro does not try to hide from anti-cheat; use it with single-player, offline or macro-friendly games.
- Templates must be captured at the same window size and zoom they will be found at.
- Files: macros are in `macros/`, template images in `templates/`, deleted ones in `trash/`.

## Windows test checklist

Run through this once on your PC. The program was built and tested on Linux with a fake window, so this is where the real Windows behaviour is checked.

- [ ] `py -m pip install -r requirements-dev.txt` then `py -m pytest` passes (this includes a Notepad test that only runs on Windows).
- [ ] **Notepad, Background:** open Notepad, put another window in front of it, run `type text "hello"`. "hello" appears in Notepad and your mouse/keyboard were not used.
- [ ] **Covered window:** capture a template from a window that another window partly covers; `image is on screen?` is true.
- [ ] **Browser, Background:** a website button is found by `click on image` and the click works.
- [ ] **Moved window:** move the target window, run again: clicks still land on the same spot inside it.
- [ ] **Game, Foreground:** in a game, `press key` / `click on image` work in Foreground mode.
- [ ] **Display scaling:** at 125% and 150% (Settings → Display → Scale), clicks land exactly on the matched image.
- [ ] **Older program at 150%:** with an old (non-DPI-aware) program, e.g. Paint from Windows 7 era or an older game, check that a Background `click on image` lands on the match. If it doesn't, tell me: this is the one known risk that could not be tested on Linux.
- [ ] **Minimized window:** minimize the target during a run (with or without image blocks): the macro stops with "minimized" in the log.
- [ ] **Closed window:** in Foreground mode, hold a key (`key w down` + `wait 30`), close the target: the macro stops with "closed" in the log and **w is not stuck** (type in another app to check).
- [ ] **Hotkeys:** F8 shows the mouse position, F9 runs, F10 stops (while the game/app has focus).
- [ ] **Stop during wait:** run `wait until image appears` (timeout 60) and press F10: it stops at once.
- [ ] **Virtual desktop:** put the target on desktop 2, switch to desktop 1, press F9: the macro starts (no "window not found") and Background clicks/keys still arrive. Note whether image blocks still find images there.
- [ ] **Screen stays on:** with a short "turn off screen after" setting, run a long macro: the screen stays on; after Stop, it turns off as usual.
- [ ] **Manage:** rename a template used by a saved macro, then open that macro: it still runs. Delete it: the file is in `trash\templates`.
- [ ] **Update:** after a newer `VERSION` is pushed to GitHub, the top bar offers the update; installing it restarts BlockMacro in the same console window, the page reloads, and your macros and templates are still there.

## For developers

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
python run.py --fake --no-browser
node tests/e2e/editor_check.cjs
node tests/e2e/tools_check.cjs
node tests/e2e/manage_check.cjs
```

The browser checks need Node and Playwright. Design: [`docs/2026-12-12-blockmacro-design.md`](docs/2026-12-12-blockmacro-design.md).
Blockly (Apache 2.0) is bundled in `web/vendor/blockly/`.
