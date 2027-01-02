"""Versioned practice problems. Only numeric results cross the execution boundary."""
from dataclasses import dataclass

from app.core.exceptions import ResourceNotFound
from app.models.interview import Difficulty


@dataclass(frozen=True)
class Problem:
    title: str
    difficulty: Difficulty
    description: str
    examples: list[tuple[list[int], int]]
    checks: list[tuple[list[int], int]]
    hints: list[str]
    discussion: str

    @property
    def prompt(self):
        return f"{self.title}. {self.description} Implement solve(nums) and explain time and auxiliary space complexity."


PROBLEMS = {
    "unique-v1": Problem(
        "First unique number", Difficulty.BEGINNER,
        "Return the index of the first integer that occurs exactly once, or -1 if none exists. The array may be empty.",
        [([4, 4, 7, 9], 2), ([2, 2], -1)],
        [([], -1), ([0], 0), ([-3, 2, -3], 1), ([5, 1, 1, 2], 0), ([2, 1, 2, 1], -1)],
        ["Count how often each value appears.", "Scan indices in order after building a frequency map."],
        "How would you update the first unique value as new numbers arrive in a stream?",
    ),
    "peak-v1": Problem(
        "Best contiguous sum", Difficulty.INTERMEDIATE,
        "Return the maximum sum of any nonempty contiguous subarray of a nonempty integer array. Values may be negative.",
        [([-2, 3, -1, 4, -6], 6), ([-5, -2], -2)],
        [([0], 0), ([-8], -8), ([1, 2, 3], 6), ([8, -9, 7], 8), ([2, -1, 3, -2, 5], 7)],
        ["Track the best sum ending at the current position.", "Either extend the previous segment or start fresh at the current value."],
        "How would you also return the start and end indices, breaking ties by shortest length?",
    ),
    "water-v1": Problem(
        "Trapped rainwater", Difficulty.ADVANCED,
        "Each nonnegative integer is the height of a unit-width bar. Return the total units of water trapped after rain. Empty arrays trap zero.",
        [([3, 0, 2, 0, 4], 7), ([1, 2, 3], 0)],
        [([], 0), ([4], 0), ([2, 2, 2], 0), ([4, 2, 0, 3, 2, 5], 9), ([0, 2, 0, 2, 0], 2)],
        ["At one index, what limits the water level on either side?", "Move the lower boundary inward while tracking both running maxima."],
        "Explain why advancing the lower boundary is safe and compare this with a prefix maximum approach.",
    ),
}


def problem_for(key: str) -> Problem:
    if key not in PROBLEMS:
        raise ResourceNotFound("Unknown coding problem")
    return PROBLEMS[key]
