"""Versioned practice problems. Only numeric results cross the execution boundary."""
from collections.abc import Callable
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
    reference: Callable[[list[int]], int] | None = None

    @property
    def constraints(self):
        minimum = int(self.difficulty == Difficulty.INTERMEDIATE)
        low = 0 if self.difficulty == Difficulty.ADVANCED else -10000
        return [f"{minimum} \u2264 nums.length \u2264 128", f"{low} \u2264 nums[i] \u2264 10000"]

    @property
    def hidden_count(self):
        return len(self.checks) + 7 + 28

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
        evaluate = self.reference or solve
        rows.extend((row, evaluate(row)) for row in edges)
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


def _increasing(a):
    lengths = []
    for i, x in enumerate(a):
        lengths.append(1 + max((lengths[j] for j in range(i) if a[j] < x), default=0))
    return max(lengths, default=0)


def _rectangle(a):
    best = 0
    for i, height in enumerate(a):
        for j in range(i, len(a)):
            height = min(height, a[j])
            best = max(best, height * (j-i+1))
    return best


def _merge_cost(a):
    # Repeatedly merge the two smallest weights.
    weights = sorted(a)
    total = 0
    while len(weights) > 1:
        cost = weights.pop(0) + weights.pop(0)
        total += cost
        weights.append(cost)
        weights.sort()
    return total


def _extra(title, level, description, examples, hints, optimization, reference):
    rows = {
        Difficulty.BEGINNER: [[], [0], [-1,0,1], [9,9], [4,3,2,1]],
        Difficulty.INTERMEDIATE: [[0], [-1], [1,1], [-2,0,2], [3,-1,3,-1]],
        Difficulty.ADVANCED: [[], [0], [5], [4,4], [2,1,2]],
    }[level]
    return Problem(title, level, description, examples, [(a, reference(a)) for a in rows],
                   hints, optimization, reference)


PROBLEMS.update({
    "distinct-v1": _extra(
        "Distinct readings", Difficulty.BEGINNER,
        "Return the number of different integers in nums. An empty array has zero distinct values.",
        [([3,1,3,2], 3), ([-2,-2], 1)],
        ["Repeated values count once.", "Store values in a set."],
        "Use a set for expected O(n) time and O(k) space.", lambda a: len(set(a))),
    "balance-v1": _extra(
        "Balance point", Difficulty.BEGINNER,
        "Return the first zero-based index where the sums strictly to its left and right match. An empty side sums to zero. Return -1 if none exists.",
        [([1,2,9,3], 2), ([1,2], -1)],
        ["Find the total first.", "Subtract the current value and left sum to find the right sum."],
        "Maintain a running left sum for O(n) time and O(1) extra space.",
        lambda a: next((i for i in range(len(a)) if sum(a[:i]) == sum(a[i+1:])), -1)),
    "gain-v1": _extra(
        "Largest later gain", Difficulty.BEGINNER,
        "Return the largest positive increase from an earlier reading to a later one. Return zero if no increase exists.",
        [([8,2,5,1,3], 3), ([4,2,1], 0)],
        ["Choose the earlier reading first.", "Keep the smallest reading seen so far."],
        "Track the minimum and best gain in O(n) time and O(1) space.",
        lambda a: max([0] + [y-x for i,x in enumerate(a) for y in a[i+1:]])),
    "zero-v1": _extra(
        "Zero-sum windows", Difficulty.INTERMEDIATE,
        "Count nonempty contiguous subarrays whose sum equals zero. Overlapping windows count separately.",
        [([1,-1,0], 3), ([0,0], 3)],
        ["Equal prefix sums enclose a zero sum.", "Count earlier occurrences of each prefix, starting with zero."],
        "Use prefix frequencies for expected O(n) time and O(n) space.",
        lambda a: sum(sum(a[i:j]) == 0 for i in range(len(a)) for j in range(i+1,len(a)+1))),
    "window-v1": _extra(
        "Longest distinct window", Difficulty.INTERMEDIATE,
        "Return the maximum length of a contiguous subarray containing no repeated integer.",
        [([1,2,1,3], 3), ([4,4,4], 1)],
        ["Grow a window from the right.", "Move its left edge past the previous occurrence of each duplicate."],
        "Track last positions in a sliding window for expected O(n) time and O(n) space.",
        lambda a: max(j-i for i in range(len(a)) for j in range(i+1,len(a)+1) if len(set(a[i:j])) == j-i)),
    "pair-v1": _extra(
        "Opposite pairs", Difficulty.INTERMEDIATE,
        "Count pairs of indices i < j where nums[i] + nums[j] equals zero. Count different indices separately.",
        [([2,2,-2,0,0], 3), ([1,2,3], 0)],
        ["Each value needs its opposite.", "Count earlier opposites before recording the current value."],
        "Use a frequency map for expected O(n) time and O(n) space.",
        lambda a: sum(a[:i].count(-x) for i,x in enumerate(a))),
    "lis-v1": _extra(
        "Increasing subsequence", Difficulty.ADVANCED,
        "Return the length of the longest strictly increasing subsequence. You may skip elements without reordering them. Return zero for an empty input.",
        [([5,1,3,2,4], 3), ([2,2], 1)],
        ["Track the smallest tail for each length.", "Binary search for the first tail at least as large as each value."],
        "Binary search the tails array for O(n log n) time and O(n) space.", _increasing),
    "area-v1": _extra(
        "Largest skyline rectangle", Difficulty.ADVANCED,
        "Each value is the height of a unit-width bar. Return the largest rectangle area under contiguous bars, or zero for no bars.",
        [([2,1,5,6,2,3], 10), ([2,2], 4)],
        ["Find how far each height extends.", "Use a stack of increasing heights and flush it at the end."],
        "Use a monotonic stack for O(n) time and O(n) space.", _rectangle),
    "merge-v1": _extra(
        "Minimum merge cost", Difficulty.ADVANCED,
        "Merge any two files at a cost equal to their combined size, replacing them with their sum. Return the minimum total cost to leave one file. Zero or one file costs zero.",
        [([4,3,2,6], 29), ([5,1], 6)],
        ["Early merges contribute repeatedly.", "Select the two smallest remaining files each time."],
        "Use a min heap for O(n log n) time and O(n) space.", _merge_cost),
})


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
