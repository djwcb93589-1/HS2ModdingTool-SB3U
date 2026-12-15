"""Synthetic geometry checks for source-shape restoration."""
import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modules/fitting/scripts"))
from rigid_regions import align_region, align_region_at_anchor, replace_region


class RigidRegionsTests(unittest.TestCase):
    def setUp(self):
        self.points = np.array([[0., 0., 0.], [1, 0, 0], [0, 2, 0], [0, 0, 3]])

    def test_recovers_rotation_scale_and_translation(self):
        rotation = np.array([[0., -1, 0], [1, 0, 0], [0, 0, 1]])
        target = 1.7 * self.points @ rotation.T + [4, -2, 8]
        aligned, report = align_region(self.points, target, allow_uniform_scale=True)
        np.testing.assert_allclose(aligned, target, atol=1e-12)
        self.assertAlmostEqual(report['scale'], 1.7)
        self.assertAlmostEqual(np.linalg.det(report['rotation']), 1)

    def test_reflection_is_not_silently_accepted(self):
        _, report = align_region(self.points, self.points * [-1, 1, 1])
        self.assertGreater(report['rms'], .1)
        self.assertAlmostEqual(np.linalg.det(report['rotation']), 1)

    def test_frozen_values_keep_their_bytes(self):
        current = self.points.astype(np.float32)
        result = replace_region(current, np.array([1, 3]), [[7, 8, 9], [4, 5, 6]])
        self.assertEqual(current[[0, 2]].tobytes(), result[[0, 2]].tobytes())
        self.assertEqual(current.tobytes(), self.points.astype(np.float32).tobytes())

    def test_degenerate_landmarks_fail(self):
        points = np.array([[0., 0, 0], [1, 0, 0], [2, 0, 0]])
        with self.assertRaises(ValueError):
            align_region(points, points)

    def test_fixed_attachment_with_noisy_landmarks(self):
        target = self.points + [3., -2, 1]
        target[1] += [.4, .2, -.1]
        source_before = self.points.copy()
        target_before = target.copy()
        aligned, report = align_region_at_anchor(
            self.points, target, source_anchor=self.points[0], target_anchor=target[0])
        np.testing.assert_allclose(aligned[0], target[0], atol=1e-12)
        # A complete hard part keeps pairwise lengths, even when the fit has residuals.
        np.testing.assert_allclose(np.linalg.norm(aligned[:, None] - aligned[None, :], axis=-1),
                                   np.linalg.norm(self.points[:, None] - self.points[None, :], axis=-1), atol=1e-12)
        self.assertGreater(report['rms'], 0)
        np.testing.assert_array_equal(self.points, source_before)
        np.testing.assert_array_equal(target, target_before)

    def test_anchor_outside_sample_recovers_similarity(self):
        source_anchor = np.array([-2., 3, .5])
        rotation = np.array([[0., -1, 0], [1, 0, 0], [0, 0, 1]])
        target = 1.8 * self.points @ rotation.T + [4, 5, -6]
        target_anchor = 1.8 * rotation @ source_anchor + [4, 5, -6]
        aligned, report = align_region_at_anchor(
            self.points, target, source_anchor=source_anchor, target_anchor=target_anchor,
            weights=[1., 2, 3, 4], allow_uniform_scale=True)
        np.testing.assert_allclose(aligned, target, atol=1e-12)
        self.assertAlmostEqual(report['scale'], 1.8)
        self.assertLess(report['anchor_error'], 1e-12)

    def test_invalid_anchor_and_underdetermined_fit_rejected(self):
        with self.assertRaises(ValueError):
            align_region_at_anchor(self.points, self.points, source_anchor=[0, float('nan'), 0], target_anchor=[0, 0, 0])
        with self.assertRaises(ValueError):
            align_region_at_anchor(self.points, self.points, source_anchor=[0, 0, 0], target_anchor=[0, 0, 0], weights=[1, 0, 0, 0])


if __name__ == '__main__':
    unittest.main()
