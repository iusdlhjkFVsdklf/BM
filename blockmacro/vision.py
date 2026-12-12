"""Screen capture protocol and OpenCV template matching."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Protocol

import cv2
import numpy as np

Region = tuple[int, int, int, int] | None


@dataclass(frozen=True)
class Match:
    x: int  # centre, window coordinates
    y: int
    score: float
    left: int
    top: int
    width: int
    height: int


class Screen(Protocol):
    def grab(self) -> np.ndarray:
        """BGR uint8 image of the target window's client area."""


class FakeScreen:
    """Returns the given frames one by one; the last frame repeats."""

    def __init__(self, frames: list[np.ndarray]):
        if not frames:
            raise ValueError("FakeScreen needs at least one frame")
        self.frames = list(frames)
        self.grabs = 0

    def grab(self) -> np.ndarray:
        frame = self.frames[min(self.grabs, len(self.frames) - 1)]
        self.grabs += 1
        return frame


def _clip_region(shape: tuple[int, ...], region: Region) -> tuple[int, int, int, int]:
    h, w = shape[:2]
    if region is None or int(region[2]) <= 0:
        return 0, 0, w, h
    x, y, rw, rh = (int(v) for v in region)
    if rh <= 0:
        rh = h
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(w, x + rw), min(h, y + rh)
    return x0, y0, max(0, x1 - x0), max(0, y1 - y0)


def best_match(
    image: np.ndarray, template: np.ndarray, use_color: bool = False, region: Region = None
) -> Match | None:
    """Best location whatever the score; None if the template cannot fit."""
    x0, y0, w, h = _clip_region(image.shape, region)
    th, tw = template.shape[:2]
    if tw > w or th > h or tw == 0 or th == 0:
        return None
    area = image[y0 : y0 + h, x0 : x0 + w]
    if is_plain(template):
        return _plain_match(area, template, x0, y0)
    if not use_color:
        area = cv2.cvtColor(area, cv2.COLOR_BGR2GRAY)
        template = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
    result = cv2.matchTemplate(area, template, cv2.TM_CCOEFF_NORMED)
    result = np.nan_to_num(result, nan=0.0, posinf=0.0, neginf=0.0)
    _, score, _, (lx, ly) = cv2.minMaxLoc(result)
    if math.isnan(score) or math.isinf(score):
        score = 0.0
    left, top = x0 + lx, y0 + ly
    return Match(left + tw // 2, top + th // 2, float(score), left, top, tw, th)


PLAIN_STD = 3.0


def is_plain(template: np.ndarray) -> bool:
    """A single-colour template: correlation matching can't tell it apart from any flat area."""
    return float(cv2.cvtColor(template, cv2.COLOR_BGR2GRAY).std()) < PLAIN_STD


def _plain_match(area: np.ndarray, template: np.ndarray, x0: int, y0: int) -> Match:
    """Match a single-colour template by colour distance (score 1.0 = same colour)."""
    th, tw = template.shape[:2]
    sq = cv2.matchTemplate(area.astype(np.float32), template.astype(np.float32), cv2.TM_SQDIFF)
    min_val, _, (lx, ly), _ = cv2.minMaxLoc(sq)
    rms = math.sqrt(max(0.0, min_val) / (th * tw * template.shape[2]))
    score = max(0.0, 1.0 - rms / 64.0)  # ~64 levels of difference → score 0
    left, top = x0 + lx, y0 + ly
    return Match(left + tw // 2, top + th // 2, float(score), left, top, tw, th)


def find_template(
    image: np.ndarray,
    template: np.ndarray,
    confidence: float = 0.85,
    use_color: bool = False,
    region: Region = None,
) -> Match | None:
    m = best_match(image, template, use_color, region)
    if m is None or m.score < confidence:
        return None
    return m


def is_black(image: np.ndarray) -> bool:
    return image.size == 0 or int(image.max()) < 8


def encode_png(image: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", image)
    if not ok:
        raise ValueError("Could not encode image")
    return buf.tobytes()
