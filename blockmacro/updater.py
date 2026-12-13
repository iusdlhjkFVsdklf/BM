"""Updates BlockMacro from its GitHub repository, keeping the user's macros and templates."""
from __future__ import annotations

import io
import shutil
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from typing import Callable

GITHUB_REPO = "iusdlhjkFVsdklf/BM"
BRANCH = "main"
# Never touched by an update: the user's own files and local tooling.
PROTECTED = {"macros", "templates", "backup", "trash", ".venv", ".git", ".superpowers", "__pycache__"}
REQUIRED = ("run.py", "VERSION", "blockmacro/__init__.py")


class UpdateError(Exception):
    pass


def parse_version(text: str) -> tuple[int, ...]:
    try:
        parts = tuple(int(p) for p in text.strip().split("."))
    except ValueError:
        raise UpdateError(f"Not a version number: '{text.strip()[:40]}'") from None
    if not parts:
        raise UpdateError("Empty version number")
    return parts


def is_newer(remote: str, local: str) -> bool:
    return parse_version(remote) > parse_version(local)


def http_fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "BlockMacro-updater", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


class Updater:
    def __init__(self, root: Path, repo: str = GITHUB_REPO, branch: str = BRANCH,
                 fetch: Callable[[str], bytes] = http_fetch):
        self.root = Path(root)
        self.repo = repo
        self.branch = branch
        self.fetch = fetch

    @property
    def version_url(self) -> str:
        return f"https://raw.githubusercontent.com/{self.repo}/{self.branch}/VERSION"

    @property
    def zip_url(self) -> str:
        return f"https://codeload.github.com/{self.repo}/zip/refs/heads/{self.branch}"

    def current_version(self) -> str:
        try:
            return (self.root / "VERSION").read_text(encoding="utf-8").strip()
        except OSError:
            return "0.0.0"

    def _get(self, url: str) -> bytes:
        try:
            return self.fetch(url)
        except Exception as exc:
            raise UpdateError(f"Could not reach GitHub: {exc}") from None

    def check(self) -> dict:
        current = self.current_version()
        latest = self._get(self.version_url).decode("utf-8", "replace").strip()
        parse_version(latest)
        return {"current": current, "latest": latest, "available": is_newer(latest, current)}

    # ---- apply ---------------------------------------------------------------------

    def apply(self) -> str:
        data = self._get(self.zip_url)
        try:
            archive = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise UpdateError("The download is not a valid zip file") from None
        with archive, tempfile.TemporaryDirectory(prefix="blockmacro-update-") as tmp:
            new_root = self._extract(archive, Path(tmp))
            new_version = (new_root / "VERSION").read_text(encoding="utf-8").strip()
            parse_version(new_version)
            self._replace(new_root)
        return new_version

    def _extract(self, archive: zipfile.ZipFile, tmp: Path) -> Path:
        names = [n for n in archive.namelist() if n and not n.endswith("/")]
        if not names:
            raise UpdateError("The download is empty")
        for name in archive.namelist():
            p = PurePosixPath(name)
            if p.is_absolute() or ".." in p.parts or ":" in name or "\\" in name:
                raise UpdateError(f"Unsafe path in download: {name}")
        tops = {PurePosixPath(n).parts[0] for n in names}
        prefix = tops.pop() + "/" if len(tops) == 1 and all("/" in n for n in names) else ""
        out = tmp / "new"
        for info in archive.infolist():
            if info.is_dir() or not info.filename.startswith(prefix):
                continue
            rel = info.filename[len(prefix):]
            if not rel:
                continue
            dest = out.joinpath(*PurePosixPath(rel).parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, open(dest, "wb") as dst:
                shutil.copyfileobj(src, dst)
        missing = [r for r in REQUIRED if not (out / r).is_file()]
        if missing:
            raise UpdateError("This download is not BlockMacro (missing " + ", ".join(missing) + ")")
        return out

    def _replace(self, new_root: Path) -> None:
        items = sorted(p.name for p in new_root.iterdir()
                       if p.name not in PROTECTED and not _same_file(p, self.root / p.name))
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup = self.root / "backup" / f"{self.current_version()}-{stamp}"
        backup.mkdir(parents=True, exist_ok=False)
        existed = []
        for name in items:  # back up what will be replaced
            src = self.root / name
            if src.exists():
                existed.append(name)
                _copy(src, backup / name)
        try:
            for name in items:
                _remove(self.root / name)
                _copy(new_root / name, self.root / name)
        except Exception as exc:
            for name in items:  # put the old version back
                _remove(self.root / name)
                if name in existed:
                    _copy(backup / name, self.root / name)
            raise UpdateError(f"Update failed ({exc}); the previous version was restored") from None


def _same_file(a: Path, b: Path) -> bool:
    # Unchanged files are left alone (start.bat in particular is running during an update).
    return a.is_file() and b.is_file() and a.read_bytes() == b.read_bytes()


def _copy(src: Path, dst: Path) -> None:
    if src.is_dir():
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
    else:
        shutil.copy2(src, dst)


def _remove(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


class OfflineUpdater:
    """Used with --fake: never touches the network, always reports up to date."""

    def __init__(self, root: Path):
        self._real = Updater(root, fetch=lambda url: b"")

    def current_version(self) -> str:
        return self._real.current_version()

    def check(self) -> dict:
        v = self.current_version()
        return {"current": v, "latest": v, "available": False}

    def apply(self) -> str:
        raise UpdateError("Updates are turned off in --fake mode")


RESTART_EXIT_CODE = 3


def restart_program(argv: list[str]) -> None:
    """Restart after an update. start.bat reruns the program on exit code 3
    (and reinstalls packages first); started any other way, we re-launch ourselves."""
    import os
    import subprocess
    import sys

    if os.environ.get("BM_LAUNCHER") == "1":
        os._exit(RESTART_EXIT_CODE)
    args = [a for a in argv if a != "--no-browser"] + ["--no-browser"]
    subprocess.Popen([sys.executable] + args)
    os._exit(0)
