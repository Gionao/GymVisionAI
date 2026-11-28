"""Conservative temporal association using body geometry only."""
from dataclasses import dataclass
from math import hypot
from typing import Literal
from uuid import uuid4


@dataclass(frozen=True)
class Box:
    left: float
    top: float
    right: float
    bottom: float

    @property
    def center(self):
        return (self.left + self.right) / 2, (self.top + self.bottom) / 2

    @property
    def diagonal(self):
        return hypot(self.right - self.left, self.bottom - self.top)


def consistent(previous: Box, current: Box) -> bool:
    reference = max(previous.diagonal, current.diagonal)
    center_shift = hypot(*(a - b for a, b in zip(previous.center, current.center)))
    return (reference > 0 and min(previous.diagonal, current.diagonal) >= 0.45 * reference
            and center_shift <= max(0.025, 0.50 * reference))


@dataclass(frozen=True)
class TrackDecision:
    track_id: str | None
    state: Literal["waiting", "tracking", "lost", "suspended"]
    event: str
    accepted: bool


class AthleteTracker:
    def __init__(self, max_gap_us: int = 500_000):
        if max_gap_us <= 0:
            raise ValueError("Maximum tracking gap must be positive")
        self.max_gap_us = max_gap_us
        self.reset()

    def reset(self):
        self._id = None
        self._box = None
        self._last_seen = None
        self._last_input = None
        self._state = "waiting"

    def update(self, timestamp_us: int, candidate_count: int, box: Box | None,
               disagreement: bool = False) -> TrackDecision:
        if self._last_input is not None and timestamp_us < self._last_input:
            raise ValueError("Tracking timestamps must be ordered")
        self._last_input = timestamp_us
        if self._state == "suspended":
            return TrackDecision(self._id, self._state, "awaiting_manual_reset", False)
        if candidate_count > 1 or disagreement:
            return self._suspend("multiple_candidates" if candidate_count > 1 else "model_disagreement")
        if box is None:
            self._state = "waiting" if self._id is None else "lost"
            return TrackDecision(self._id, self._state, "no_reliable_skeleton", False)
        if self._id is None:
            self._id = str(uuid4())
            event = "acquired"
        elif timestamp_us - self._last_seen > self.max_gap_us:
            return self._suspend("continuity_gap")
        elif not consistent(self._box, box):
            return self._suspend("possible_subject_change")
        else:
            event = "recovered" if self._state == "lost" else "continued"
        self._box, self._last_seen, self._state = box, timestamp_us, "tracking"
        return TrackDecision(self._id, self._state, event, True)

    def _suspend(self, event):
        self._state = "suspended"
        return TrackDecision(self._id, self._state, event, False)
