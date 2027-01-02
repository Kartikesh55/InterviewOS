"""Versioned practice problems. Only numeric results cross the execution boundary."""
from dataclasses import dataclass
from random import Random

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
    def constraints(self):
        minimum = int(self.difficulty == Difficulty.INTERMEDIATE)
        low = 0 if self.difficulty == Difficulty.ADVANCED else -10000
        return [f"{minimum} \u2264 nums.length \u2264 128", f"{low} \u2264 nums[i] \u2264 10000"]

    def hidden(self, question_id):
        rng = Random(str(question_id))
        rows = list(self.checks)
        if self.difficulty == Difficulty.BEGINNER:
            edges = [[10000,-10000,10000], [0]*128, [2]*127+[1], list(range(128)),
                     [3,3,1,1,4,5], [1,2,3]*42, [-10000]]
            def solve(a):
                return next((i for i,x in enumerate(a) if a.count(x)==1), -1)
        elif self.difficulty == Difficulty.INTERMEDIATE:
            edges = [[-10000], [10000]*128, [-10000]*128, [0]*128,
                     [1,-1]*64, [4,-8,5,6,-20], [10000,-1,10000]]
            def solve(a):
                best = current = a[0]
                for x in a[1:]:
                    current = max(x, current + x)
                    best = max(best, current)
                return best
        else:
            edges = [[0,0], [10000]+[0]*126+[10000], [1]*128, list(range(128)),
                     list(range(127,-1,-1)), [5,0,5,0,5], [2,1,0,1,2]]
            def solve(a):
                return sum(min(max(a[:i+1]), max(a[i:])) - h for i,h in enumerate(a))
        for i in range(28):
            limit = (3, 100, 10000, 10)[i % 4]
            low = 0 if self.difficulty == Difficulty.ADVANCED else -limit
            row = [rng.randint(low, limit) for _ in range(rng.randint(6,48))]
            if self.difficulty == Difficulty.BEGINNER and i % 2:
                row *= 2
                row.insert(rng.randrange(len(row)+1), -10000)
            edges.append(row)
        rows.extend((row, solve(row)) for row in edges)
        rng.shuffle(rows)
        return rows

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
