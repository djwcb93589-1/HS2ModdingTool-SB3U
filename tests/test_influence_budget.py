"""Synthetic fold regression and protected-weight invariants; no asset data."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modules/rigging/scripts"))
from influence_budget import compress_auxiliary_weights
from runtime_skinning import skin_positions


class InfluenceBudgetTests(unittest.TestCase):
    def test_largest_four_can_fold_a_triangle_by_dropping_a_primary_bone(self):
        points = np.array([[0., 0, 0], [1, 0, 0], [0, 1, 0]])
        dense = np.array([[.4, .25, .1, .14, .11],
                          [.39, .25, .13, .13, .1],
                          [.39, .25, .13, .13, .1]])
        transforms = np.repeat(np.eye(4)[None], 5, axis=0)
        transforms[2, 1, 3] = -20
        naive = dense.copy()
        naive[np.arange(3), np.argmin(naive, axis=1)] = 0
        naive /= naive.sum(1)[:, None]
        fixed = compress_auxiliary_weights(dense, [3, 4], [0., 1.])

        def signed_area(weights):
            p = skin_positions(points, weights, transforms)
            return np.cross(p[1] - p[0], p[2] - p[0])[2]

        self.assertLess(signed_area(naive), 0)
        self.assertGreater(signed_area(fixed), 0)
        np.testing.assert_allclose(skin_positions(points, fixed, transforms),
                                   skin_positions(points, dense, transforms))
        np.testing.assert_array_equal(fixed[:, :3], dense[:, :3])
        np.testing.assert_allclose(fixed.sum(1), 1)
        self.assertTrue(np.all(np.count_nonzero(fixed, axis=1) <= 4))

    def test_two_slots_preserve_mass_and_coordinate_moment(self):
        dense = np.array([[.2, .1, .15, .3, .25]])
        original = dense.copy()
        # Columns and coordinates deliberately not supplied in chain order.
        result = compress_auxiliary_weights(dense, [4, 2, 3], [3., 0., 1.])
        np.testing.assert_array_equal(dense, original)
        np.testing.assert_array_equal(result[:, :2], dense[:, :2])
        self.assertAlmostEqual(result[:, 2:].sum(), dense[:, 2:].sum())
        self.assertAlmostEqual(float(result[0, 2:] @ [0, 1, 3]),
                               float(dense[0, 2:] @ [0, 1, 3]))
        self.assertEqual(np.count_nonzero(result), 4)

    def test_within_budget_is_bitwise_unchanged(self):
        weights = np.array([[.4, .3, .2, .1, 0.]])
        np.testing.assert_array_equal(
            compress_auxiliary_weights(weights, [3, 4], [0., 1.]), weights)

    def test_no_hidden_primary_pruning(self):
        with self.assertRaises(ValueError):
            compress_auxiliary_weights([[.2, .2, .2, .399999, .000001]],
                                       [4], [0.])

    def test_invalid_inputs(self):
        good = [[.4, .3, .2, .1]]
        for ids, coords in [([1, 1], [0, 1]), ([8], [0]),
                            ([1.], [0]), ([1, 2], [0, 0]),
                            ([1], [float('nan')]), ([], [])]:
            with self.assertRaises(ValueError):
                compress_auxiliary_weights(good, ids, coords)
        for weights in ([[0, 0]], [[-.1, 1.1]], [[.2, .2]],
                        [[float('nan'), 1]], []):
            with self.assertRaises(ValueError):
                compress_auxiliary_weights(weights, [1], [0.])
        with self.assertRaises(ValueError):
            compress_auxiliary_weights(good, [1], [0.], max_influences=True)


if __name__ == '__main__':
    unittest.main()
