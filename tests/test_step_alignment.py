"""CPU regressions for the modified Needleman-Wunsch recurrence."""

import itertools
import sys
import unittest
from functools import lru_cache
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

# These tests inject cosine matrices; an embedding model is not needed.
with patch.dict(sys.modules, {"simcse": SimpleNamespace(SimCSE=None)}):
    from verification_based_response.aligner import StepAlignment


class StepAlignmentTest(unittest.TestCase):
    def setUp(self):
        self.aligner = StepAlignment(
            model="vanilla", similarity_threshold=0.8, gap_utility=0.5
        )

    def check_alignment(self, matrix):
        """Compare the DP score with an independent traceback and recurrence."""
        m, n = matrix.shape
        x = [f"x{i}" for i in range(m)]
        y = [f"y{j}" for j in range(n)]
        ax, ay, score = self.aligner._find_optimal_alignment(x, y, matrix)
        self.assertEqual([v for v in ax if v != "_"], x)
        self.assertEqual([v for v in ay if v != "_"], y)
        # Rescore the entire returned path rather than just its final cell.
        path_score = 0.0
        i = j = 0
        for a, b in zip(ax, ay):
            if a == "_" or b == "_":
                path_score -= self.aligner.gap_utility
            else:
                sim = matrix[i, j]
                path_score += (
                    sim if sim >= self.aligner.similarity_threshold else sim - 1
                )
            i += a != "_"
            j += b != "_"
        self.assertAlmostEqual(score, path_score)

        # Recursive reference from the published exact-match/near-match
        # recurrence. Exact matches keep the diagonal (the paper's rule).
        @lru_cache(None)
        def reference(i, j):
            if i == 0 or j == 0:
                return -(i + j) * self.aligner.gap_utility
            sim = matrix[i - 1, j - 1]
            if sim >= self.aligner.similarity_threshold:
                return reference(i - 1, j - 1) + sim
            return max(
                reference(i - 1, j - 1) + sim - 1,
                reference(i - 1, j) - self.aligner.gap_utility,
                reference(i, j - 1) - self.aligner.gap_utility,
            )

        self.assertAlmostEqual(score, reference(m, n))

    def test_consecutive_exact_matches_accumulate(self):
        self.check_alignment(np.array([[1.0, 0.0], [0.0, 1.0]]))

    def test_exact_match_does_not_erase_gap_cost(self):
        self.check_alignment(np.array([[0.0, 1.0]]))

    def test_later_near_match_should_use_accumulated_prefix(self):
        self.check_alignment(
            np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 0.5]])
        )

    def test_small_similarity_matrices(self):
        for m, n in [(1, 1), (1, 2), (2, 1), (2, 2), (2, 3), (3, 2)]:
            for values in itertools.product((0.0, 0.5, 0.9), repeat=m * n):
                with self.subTest(shape=(m, n), values=values):
                    self.check_alignment(np.array(values).reshape(m, n))


if __name__ == "__main__":
    unittest.main()
