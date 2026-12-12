"""The target environment: input + capture for one window."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np

from .input_backends import FakeInput, InputBackend
from .vision import FakeScreen, Screen


class WindowNotFound(Exception):
    """The target window is not open."""


class WindowGone(Exception):
    """The target window was closed or minimized during a run (message is user-facing)."""


@dataclass
class TargetEnv:
    input: InputBackend
    screen: Screen


EnvFactory = Callable[[dict], TargetEnv]


def fake_env_factory(frames: list[np.ndarray]) -> tuple[EnvFactory, list[FakeInput]]:
    inputs: list[FakeInput] = []

    def factory(settings: dict) -> TargetEnv:
        fake = FakeInput()
        inputs.append(fake)
        return TargetEnv(fake, FakeScreen(frames))

    return factory, inputs


# Fake mode scene (used by `run.py --fake` and the browser checks).
FAKE_RED_BOX = (100, 100, 120, 80)  # x, y, w, h


def fake_scene() -> np.ndarray:
    import cv2

    img = np.full((720, 1280, 3), (60, 45, 35), np.uint8)
    x, y, w, h = FAKE_RED_BOX
    cv2.rectangle(img, (x, y), (x + w - 1, y + h - 1), (40, 40, 220), -1)
    cv2.putText(img, "OK", (x + 30, y + 55), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (255, 255, 255), 3)
    cv2.circle(img, (640, 360), 70, (60, 200, 60), -1)
    cv2.rectangle(img, (900, 500), (1150, 600), (200, 160, 40), -1)
    cv2.putText(img, "FAKE GAME", (40, 680), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (230, 230, 230), 2)
    return img
