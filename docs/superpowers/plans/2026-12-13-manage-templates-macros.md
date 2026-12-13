# Manage Templates and Macros Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Manage window in the editor to rename, re-capture and delete templates, and open, rename, duplicate and delete saved macros.

**Architecture:** File operations live in `Storage` (rename keeps macros working by rewriting `TEMPLATE` fields in every saved macro; deletes move files to `trash/`). Thin Flask endpoints expose them. A new `web/manage.js` draws the window in the existing modal and reuses the capture cropper from `tools.js`.

**Tech Stack:** Python 3.11+, Flask, OpenCV (image size), Blockly, Playwright for the browser check.

**Spec:** `docs/superpowers/specs/2026-12-13-manage-templates-macros-design.md`

## Global Constraints

- Names use the existing `check_name` rule. New macro names may not start with `_`; macros whose names start with `_` (the autosave) cannot be renamed, duplicated or deleted from here.
- Deleted files go to `trash/templates/` or `trash/macros/` as `<name> <YYYYMMDD-HHMMSS>.<ext>` (add ` 2`, ` 3`… if taken). Nothing is erased.
- `trash` is in the updater's `PROTECTED` set and in `.gitignore`.
- Renaming or duplicating onto an existing name is refused (409) — except a change of letter case of the same item (`ok` → `OK`), which must work on Windows.
- Allowed while a macro runs.

## Review Focus

1. A damaged macro file (bad JSON) during a template rename: skip it, rename still succeeds. → Task 1 test `test_rename_template_skips_damaged_macro`.
2. Case-only rename on a case-insensitive disk (Windows): must not be refused as "exists". → Task 1 test `test_rename_case_only` (passes on Linux; logic uses `os.path.samefile`).
3. The open workspace still uses the old template name after a rename: the page must update its own blocks, or autosave writes the old name back. → Task 3 browser check asserts the open block's field changed.
4. Deleting twice in the same second: trash names must not collide. → Task 1 test `test_trash_names_unique`.
5. Renaming a template that blocks nested deep inside loops/ifs use. → Task 1 test uses a nested workspace.

---

### Task 1: Storage operations

**Files:** Modify `blockmacro/storage.py`; Test `tests/test_storage.py`

**Interfaces — Produces (all on `Storage`):**
- `template_usage() -> dict[str, list[str]]` — template name → sorted visible macro names using it (damaged macros skipped).
- `rename_template(old: str, new: str) -> list[str]` — moves the PNG, rewrites `TEMPLATE` fields equal to `old` in every macro file including `_autosave`; returns visible macro names changed.
- `delete_template(name: str) -> Path` — moves to trash, returns trash path.
- `rename_macro(old: str, new: str) -> None`, `duplicate_macro(old: str, new: str) -> None`, `delete_macro(name: str) -> Path`.
- Errors: `FileNotFoundError` (missing), `FileExistsError` (target taken), `InvalidName` (bad name or `_` macro name).

- [ ] **Step 1: Failing tests** in `tests/test_storage.py`:
  - `test_rename_template_updates_macros`: macro "a" with a `controls_if` whose `DO0` holds `image_click` with `fields.TEMPLATE == "btn"`, `_autosave` also using "btn", macro "b" using "other" → `rename_template("btn","확인")` returns `["a"]`; PNG moved; both "a" and `_autosave` now say "확인"; "b" unchanged.
  - `test_rename_template_refuses_existing` (FileExistsError), `test_rename_template_missing` (FileNotFoundError), `test_rename_template_skips_damaged_macro` (bad JSON file in macros → still renames, file left as is).
  - `test_rename_case_only`: "ok" → "OK" works.
  - `test_delete_template_moves_to_trash`, `test_trash_names_unique` (delete, recreate, delete: two distinct trash files).
  - `test_template_usage`: `{"btn": ["a"], "other": ["b"]}` (no `_autosave` entry).
  - `test_rename_macro`, `test_duplicate_macro` (copy equal, both listed), `test_delete_macro_moves_to_trash`, `test_macro_ops_refuse_underscore` (`rename_macro("_autosave","x")`, `rename_macro("a","_x")`, `duplicate_macro("a","_x")`, `delete_macro("_autosave")` → InvalidName), `test_rename_macro_refuses_existing`.
- [ ] **Step 2:** `.venv/bin/python -m pytest tests/test_storage.py -q` → new tests FAIL (AttributeError).
- [ ] **Step 3: Implement.** Reference rewrite walks the JSON recursively: any dict whose `"fields"` dict has `TEMPLATE == old` gets `new`. Write macros with the existing atomic save (bypass `check_name` for `_autosave` by writing the path directly with the same temp-file + `os.replace`). Exists check: `dst.exists() and not (src.exists() and os.path.samefile(src, dst))`.
- [ ] **Step 4:** tests PASS.
- [ ] **Step 5: Commit** `Storage: rename/delete templates and macros, trash folder`.

### Task 2: Endpoints + updater protection

**Files:** Modify `blockmacro/server.py`, `blockmacro/updater.py`, `.gitignore`; Test `tests/test_server.py`, `tests/test_updater.py`

**Interfaces — Produces:**
- `GET /api/library` → `{"templates": [{"name", "width", "height", "used_by": [..]}], "macros": [..]}` (size 0×0 for an unreadable PNG).
- `POST /api/templates/<name>/rename` `{"new_name"}` → `{"ok": true, "updated": [..]}`
- `DELETE /api/templates/<name>` → `{"ok": true}`
- `POST /api/macros/<name>/rename` `{"new_name"}`, `POST /api/macros/<name>/duplicate` `{"new_name"}`, `DELETE /api/macros/<name>` → `{"ok": true}`
- Status codes: InvalidName 400, FileNotFoundError 404, FileExistsError 409.

- [ ] **Step 1: Failing tests:** `test_library_lists_sizes_and_usage`, `test_template_rename_endpoint` (200 + updated, then 409 renaming onto an existing name, 404 missing, 400 bad name), `test_template_delete_endpoint`, `test_macro_rename_duplicate_delete_endpoints`, `test_delete_needs_local_origin` (DELETE with `Origin: http://evil.example` → 403); `test_updater` asserts `"trash" in PROTECTED`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3: Implement** the endpoints; add `"trash"` to `PROTECTED`, `trash/` to `.gitignore`.
- [ ] **Step 4:** PASS. **Step 5: Commit** `API for managing templates and macros`.

### Task 3: Manage window

**Files:** Create `web/manage.js`; Modify `web/index.html` (script tag), `web/tools.js`, `web/app.js`, `web/style.css`; Test `tests/e2e/manage_check.cjs`

**Interfaces:**
- `tools.js` exposes `bm.openModal(html)`, `bm.closeModal()`, `bm.esc(s)`, `bm.recapture(name)` (capture now, cropper with the name filled in; no "replace?" question for that name). Adds a **Manage** button (`#manage-btn`) to `#tools-slot`; shorten the other two labels to **Capture** / **Test** if the bar no longer fits on one row at 1400 px (titles keep the full wording).
- `app.js` exposes `bm.refreshMacroList()`, `bm.loadNamed(name)`, `bm.renameTemplateRefs(old, new)` (sets every open block's `TEMPLATE` field equal to `old` to `new`, then autosaves). `saveAs` asks "Replace the macro '<name>'?" when the name is in the list.
- `manage.js`: `bm.openManage(tab = "templates")`. Tabs **Templates** / **Macros**. Template card: `<img src="/api/templates/<name>.png?t=…">`, name, `W × H`, "used by N macros", buttons Rename / Re-capture / Delete. Macro row: name, Open / Rename / Duplicate / Delete. Rename/Duplicate use `prompt()` (default: current name, or "<name> copy" for duplicate), Delete uses `confirm()` naming the macros that still use the template. After each change: refresh the window, `bm.refreshTemplates()` / `bm.refreshMacroList()`, a log line ("Renamed template 'a' to 'b' (2 macros updated)").

- [ ] **Step 1: Failing browser check** `tests/e2e/manage_check.cjs` (fake mode, port 8797, restores `_autosave.json` and removes its own files + trash entries afterwards): capture template "e2e 상자" (as in tools_check); put an `image_click` block using it in the workspace; open Manage → card shown with "120 × 80"; Rename to "e2e 상자2" (dialog accepts value) → file renamed, the open block's field reads "e2e 상자2"; Delete → gone from grid and `templates/`, a file in `trash/templates/`. Macros tab: Save as "e2e 매크로" → Duplicate "e2e 매크로 copy" → Rename it "e2e 둘" → Delete both → `macros/` has neither. No console errors.
- [ ] **Step 2:** `node tests/e2e/manage_check.cjs` → FAIL (`#manage-btn` missing).
- [ ] **Step 3: Implement.**
- [ ] **Step 4:** manage_check, editor_check, tools_check all print `OK`; screenshot the Manage window at 1400 px and look at it.
- [ ] **Step 5: Commit** `Manage window for templates and macros`.

### Task 4: Docs and final check

**Files:** Modify `README.md` (a "Managing templates and macros" section; `trash/`; checklist item), `docs/superpowers/specs/...` unchanged.

- [ ] **Step 1:** README section + Windows checklist line ("rename a template used by a saved macro; open that macro: it still runs").
- [ ] **Step 2:** full `pytest -q` and all three browser checks pass.
- [ ] **Step 3: Commit** `README: managing templates and macros`.
