"""Synthetic physical-scale checks, including inconsistent UV density."""
import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'modules/packaging/scripts'))
from cloth_uv_scale import estimate_tiling


class ClothScaleTests(unittest.TestCase):
    def setUp(self):
        self.xyz = np.array([[[0., 0, 0], [2, 0, 0], [0, 3, 0]]])
        self.uv = np.array([[[0., 0], [1, 0], [0, 1]]])

    def test_requested_physical_cell_width(self):
        result = estimate_tiling(self.xyz, self.uv, .01, [4, 6])
        np.testing.assert_allclose(result['world_units_per_uv'], [2, 3])
        np.testing.assert_allclose(result['tiling'], [50, 50])

    def test_coordinate_units_cancel_and_rotation_preserves_scale(self):
        rotated = self.xyz[:, :, [2, 0, 1]] * 100
        expected = estimate_tiling(self.xyz, self.uv, .01)['tiling']
        np.testing.assert_allclose(estimate_tiling(rotated, self.uv, 1)['tiling'], expected)

    def test_small_stretched_triangle_does_not_dominate(self):
        xyz = np.concatenate([self.xyz, self.xyz * .01, np.zeros_like(self.xyz)])
        uv = np.concatenate([self.uv, self.uv * .0001, self.uv])
        result = estimate_tiling(xyz, uv, .1)
        np.testing.assert_allclose(result['world_units_per_uv'], [2, 3])
        self.assertEqual(result['triangles_skipped'], 1)

    def test_invalid_mapping_is_reported(self):
        with self.assertRaises(ValueError):
            estimate_tiling(self.xyz, np.zeros_like(self.uv), .1)
        with self.assertRaises(ValueError):
            estimate_tiling(self.xyz, self.uv, 0)


if __name__ == '__main__':
    unittest.main()
