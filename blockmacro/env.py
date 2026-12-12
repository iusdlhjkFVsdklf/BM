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
