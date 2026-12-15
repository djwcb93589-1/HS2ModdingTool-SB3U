"""Analytic examples of a planar joint connector, without private geometry."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modules/rigging/scripts"))
from skinning_surface import subdivision_surface_error


class SkinningSurfaceTests(unittest.TestCase):
    def setUp(self):
        self.p = np.array([[-1., 0, 0], [1., 0, 0], [-1., 1, 0]])
        self.w = np.array([[1., 0], [0, 1], [1, 0]])
        self.m = np.repeat(np.eye(4)[None], 2, axis=0)
        self.m[1, :3, :3] = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]

    def test_interpolating_weights_can_bend_an_original_flat_edge(self):
        before = [x.copy() for x in (self.p, self.w, self.m)]
        result = subdivision_surface_error(self.p, self.w, self.m, [[.5, .5, 0]])
        np.testing.assert_allclose(result['original_surface'], [[-.5, .5, 0]])
        np.testing.assert_allclose(result['subdivided_surface'], [[0, 0, 0]])
        self.assertAlmostEqual(result['distance'][0], np.sqrt(.5))
        for actual, expected in zip((self.p, self.w, self.m), before):
            np.testing.assert_array_equal(actual, expected)

    def test_original_corners_are_unchanged(self):
        result = subdivision_surface_error(self.p, self.w, self.m, np.eye(3))
        np.testing.assert_allclose(result['distance'], 0)

    def test_constant_influences_preserve_the_surface(self):
        w = np.tile([.3, .7], (3, 1))
        result = subdivision_surface_error(self.p, w, self.m, [[.2, .3, .5]])
        np.testing.assert_allclose(result['distance'], 0, atol=1e-14)

    def test_invalid_inputs_are_not_silently_normalized(self):
        for bary in ([[0, 0, 0]], [[-1, 1, 1]], [[float('nan'), 0, 1]]):
            with self.assertRaises(ValueError):
                subdivision_surface_error(self.p, self.w, self.m, bary)


if __name__ == '__main__':
    unittest.main()
