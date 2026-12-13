# Manage templates and saved macros — short design

Approved by the user on 2026-12-13 ("sounds right, go ahead").

## Intent
Today templates and macros can only be created (Capture template, Save as) and opened (Load).
The user wants to rename, change and delete them from the editor.

## What the user sees
A **Manage** button in the top bar opens a window with two tabs.

**Templates** — a grid: picture, name, size, "used by N macros".
- **Rename**: every saved macro (and the open workspace) that uses the old name is updated, so nothing breaks.
- **Re-capture**: capture the target window again, drag a new box, keep the same name; blocks keep working.
- **Delete**: asks first and lists the saved macros that still use it.

**Macros** — a list of saved macros: **Open**, **Rename**, **Duplicate**, **Delete** (asks first).

Deleted files go to a `trash/` folder (`trash/templates`, `trash/macros`, name + time stamp), not erased.
Capturing under a name that already exists now asks "replace it?" instead of overwriting silently.

## Rules
- Names follow the existing rule (letters in any language, numbers, space, - and _).
  New macro names may not start with "_" (those are hidden, like the autosave).
- Rename/duplicate to a name that exists is refused with a clear message.
- `trash/` is never touched by the updater (added to its protected list) and is git-ignored.
- Allowed while a macro runs; a macro that then needs a deleted template stops with the usual "not found".

## Approaches
1. **Manage window in the editor (picked).** One modal, reuses the existing modal, capture cropper and
   prompt/confirm dialogs. Simple, matches the existing UI.
2. Separate management page: more room, but a second page to keep in sync with the editor's open workspace.
3. Manage in Windows Explorer (open the folders): no work, but renaming breaks macros and nothing asks first.

## Builder's calls
- API: `GET /api/library`, `POST /api/templates/<n>/rename`, `DELETE /api/templates/<n>`,
  `POST /api/macros/<n>/rename`, `POST /api/macros/<n>/duplicate`, `DELETE /api/macros/<n>`,
  and a `replace` flag on `POST /api/templates` (409 + `exists` when the name is taken).
- Top-bar space: button labels may be shortened so the bar stays on one row at 1400 px.
