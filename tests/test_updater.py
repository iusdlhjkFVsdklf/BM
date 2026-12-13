import io
import zipfile

import pytest

from blockmacro.updater import UpdateError, Updater, is_newer, parse_version

REPO = "owner/BM"


def make_zip(files: dict, top="BM-main/") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(top + name if top is not None else name, data)
    return buf.getvalue()


NEW = {
    "VERSION": "1.1.0\n",
    "run.py": "print('new')\n",
    "blockmacro/__init__.py": "",
    "blockmacro/b.py": "B = 2\n",
    "web/y.js": "y\n",
    "macros/.gitkeep": "",
    "templates/.gitkeep": "",
}


@pytest.fixture
def root(tmp_path):
    (tmp_path / "VERSION").write_text("1.0.0\n")
    (tmp_path / "run.py").write_text("print('old')\n")
    (tmp_path / "blockmacro").mkdir()
    (tmp_path / "blockmacro" / "__init__.py").write_text("")
    (tmp_path / "blockmacro" / "a.py").write_text("A = 1\n")
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "x.js").write_text("x\n")
    (tmp_path / "macros").mkdir()
    (tmp_path / "macros" / "my macro.json").write_text("{}")
    (tmp_path / "templates").mkdir()
    (tmp_path / "templates" / "확인.png").write_bytes(b"png")
    return tmp_path


def fetcher(responses: dict):
    calls = []

    def fetch(url):
        calls.append(url)
        if url not in responses:
            raise OSError("no network")
        return responses[url]
    fetch.calls = calls
    return fetch


VERSION_URL = "https://raw.githubusercontent.com/owner/BM/main/VERSION"
ZIP_URL = "https://codeload.github.com/owner/BM/zip/refs/heads/main"


def test_parse_and_compare():
    assert parse_version("1.2.10") == (1, 2, 10)
    assert is_newer("1.2.10", "1.2.9")
    assert not is_newer("1.2.0", "1.2.0")
    assert not is_newer("1.0.0", "1.1.0")
    with pytest.raises(UpdateError):
        parse_version("<html>")


def test_check_reports_update(root):
    u = Updater(root, REPO, fetch=fetcher({VERSION_URL: b"1.1.0\n"}))
    assert u.check() == {"current": "1.0.0", "latest": "1.1.0", "available": True}


def test_check_up_to_date(root):
    u = Updater(root, REPO, fetch=fetcher({VERSION_URL: b"1.0.0"}))
    assert u.check()["available"] is False


def test_check_offline_is_clear_error(root):
    u = Updater(root, REPO, fetch=fetcher({}))
    with pytest.raises(UpdateError, match="Could not reach GitHub"):
        u.check()


def test_apply_replaces_program_and_keeps_user_files(root):
    u = Updater(root, REPO, fetch=fetcher({ZIP_URL: make_zip(NEW)}))
    assert u.apply() == "1.1.0"
    assert (root / "VERSION").read_text().strip() == "1.1.0"
    assert (root / "run.py").read_text() == "print('new')\n"
    assert (root / "blockmacro" / "b.py").exists()
    assert not (root / "blockmacro" / "a.py").exists()      # removed in the new version
    assert not (root / "web" / "x.js").exists()
    assert (root / "macros" / "my macro.json").read_text() == "{}"   # user files kept
    assert (root / "templates" / "확인.png").read_bytes() == b"png"
    backups = list((root / "backup").iterdir())
    assert len(backups) == 1 and backups[0].name.startswith("1.0.0")
    assert (backups[0] / "blockmacro" / "a.py").exists()
    assert not (backups[0] / "macros").exists()


@pytest.mark.parametrize("files", [
    {"README.md": "x"},                                   # not a BlockMacro download
    {**NEW, "VERSION": "not a version"},
])
def test_apply_rejects_wrong_content(root, files):
    u = Updater(root, REPO, fetch=fetcher({ZIP_URL: make_zip(files)}))
    with pytest.raises(UpdateError):
        u.apply()
    assert (root / "blockmacro" / "a.py").exists()
    assert (root / "VERSION").read_text().strip() == "1.0.0"


def test_apply_rejects_corrupt_zip(root):
    u = Updater(root, REPO, fetch=fetcher({ZIP_URL: b"<html>not a zip</html>"}))
    with pytest.raises(UpdateError):
        u.apply()
    assert (root / "blockmacro" / "a.py").exists()


def test_apply_rejects_path_traversal(root):
    evil = make_zip({**NEW, "../../evil.txt": "x"})
    u = Updater(root, REPO, fetch=fetcher({ZIP_URL: evil}))
    with pytest.raises(UpdateError):
        u.apply()
    assert not (root.parent / "evil.txt").exists()
    assert (root / "blockmacro" / "a.py").exists()


def test_failed_copy_restores_old_version(root, monkeypatch):
    import shutil
    real = shutil.copytree
    state = {"failed": False}

    def flaky(src, dst, *a, **k):
        # fail once, while copying the NEW web folder into place
        if not state["failed"] and str(dst).endswith("web") and "blockmacro-update-" in str(src):
            state["failed"] = True
            raise OSError("disk full")
        return real(src, dst, *a, **k)
    monkeypatch.setattr(shutil, "copytree", flaky)
    u = Updater(root, REPO, fetch=fetcher({ZIP_URL: make_zip(NEW)}))
    with pytest.raises(UpdateError, match="restored"):
        u.apply()
    monkeypatch.setattr(shutil, "copytree", real)
    assert (root / "blockmacro" / "a.py").exists()
    assert (root / "web" / "x.js").exists()
    assert (root / "VERSION").read_text().strip() == "1.0.0"
    assert (root / "run.py").read_text() == "print('old')\n"
    assert (root / "macros" / "my macro.json").exists()


def test_offline_updater_never_updates(tmp_path):
    from blockmacro.updater import OfflineUpdater
    (tmp_path / "VERSION").write_text("1.2.3\n")
    up = OfflineUpdater(tmp_path)
    assert up.check() == {"current": "1.2.3", "latest": "1.2.3", "available": False}
    with pytest.raises(UpdateError):
        up.apply()


def test_unchanged_files_are_not_rewritten(root):
    import os
    (root / "start.bat").write_bytes(b"same\r\n")
    os.utime(root / "start.bat", (1000, 1000))
    files = dict(NEW, **{"start.bat": "same\r\n"})
    up = Updater(root, repo="owner/BM", fetch=fetcher({ZIP_URL: make_zip(files)}))
    up.apply()
    assert (root / "start.bat").stat().st_mtime == 1000
    assert (root / "VERSION").read_text() == "1.1.0\n"


def test_trash_is_protected():
    from blockmacro.updater import PROTECTED
    assert "trash" in PROTECTED
