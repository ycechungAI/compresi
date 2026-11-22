"""Music classifier protocol (spec §7.5)."""

from collections.abc import Sequence
from typing import Protocol

import numpy as np


class MusicClassifier(Protocol):
    """Scores 16 kHz mono windows, returning one label→probability dict per window."""

    name: str

    def score(self, windows: Sequence[np.ndarray]) -> list[dict[str, float]]: ...
