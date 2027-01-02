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
    optimization: str

    @property
    def prompt(self):
        return f"{self.title}. {self.description} Implement solve for the selected language."


PROBLEMS = {
    "unique-v1": Problem(
        "First unique number", Difficulty.BEGINNER,
        "Return the index of the first integer that occurs exactly once, or -1 if none exists. The array may be empty.",
        [([4, 4, 7, 9], 2), ([2, 2], -1)],
        [([], -1), ([0], 0), ([-3, 2, -3], 1), ([5, 1, 1, 2], 0), ([2, 1, 2, 1], -1)],
        ["Count how often each value appears.", "Scan indices in order after building a frequency map."],
        "Count frequencies then scan in order for expected O(n) time and O(k) space for k distinct values.",
    ),
    "peak-v1": Problem(
        "Best contiguous sum", Difficulty.INTERMEDIATE,
        "Return the maximum sum of any nonempty contiguous subarray of a nonempty integer array. Values may be negative.",
        [([-2, 3, -1, 4, -6], 6), ([-5, -2], -2)],
        [([0], 0), ([-8], -8), ([1, 2, 3], 6), ([8, -9, 7], 8), ([2, -1, 3, -2, 5], 7)],
        ["Track the best sum ending at the current position.", "Either extend the previous segment or start fresh at the current value."],
        "Track current and best sums in one pass for O(n) time and O(1) auxiliary space.",
    ),
    "water-v1": Problem(
        "Trapped rainwater", Difficulty.ADVANCED,
        "Each nonnegative integer is the height of a unit-width bar. Return the total units of water trapped after rain. Empty arrays trap zero.",
        [([3, 0, 2, 0, 4], 7), ([1, 2, 3], 0)],
        [([], 0), ([4], 0), ([2, 2, 2], 0), ([4, 2, 0, 3, 2, 5], 9), ([0, 2, 0, 2, 0], 2)],
        ["At one index, what limits the water level on either side?", "Move the lower boundary inward while tracking both running maxima."],
        "Use two pointers with running left and right maxima for O(n) time and O(1) auxiliary space.",
    ),
}


def problem_for(key: str) -> Problem:
    if key not in PROBLEMS:
        raise ResourceNotFound("Unknown coding problem")
    return PROBLEMS[key]


def coding_key(text: str) -> str | None:
    for key, problem in PROBLEMS.items():
        legacy = f"{problem.title}. {problem.description} Implement solve(nums) and explain time and auxiliary space complexity."
        if text in (problem.prompt, legacy):
            return key
    return None
