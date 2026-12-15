"""Synthetic rest-chain diagnostics, independent of any private asset."""
import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modules/rigging/scripts"))
from chain_geometry import compare_polylines, polyline_metrics


class ChainGeometryTests(unittest.TestCase):
    def test_nonlinear_map_bends_a_diagonal_straight_chain(self):
        source = np.array([[0., 0, 0], [.5, 0, .5], [1., 0, 1.]])
        target = source.copy()
        target[:, 2] **= 2
        report = compare_polylines(source, target, absolute_tolerance=1e-10)
        self.assertTrue(report['newly_bent_straight_chain'])
        self.assertGreater(report['target']['max_chord_deviation'], .1)
        np.testing.assert_array_equal(source[:, 2], [0, .5, 1])

    def test_existing_curve_is_not_labelled_newly_bent(self):
        source = np.array([[0., 0, 0], [.2, .4, .7], [0., 0, 2.]])
        report = compare_polylines(source, source * [1.2, 1.5, 1.1], absolute_tolerance=1e-8)
        self.assertFalse(report['newly_bent_straight_chain'])
        self.assertTrue(report['source_has_curvature_or_backtracking'])

    def test_similarity_preserves_normalized_curve_and_turns(self):
        source = np.array([[0., 0, 0], [.2, .4, .7], [0., 0, 2.]])
        rotation = np.array([[0., -1, 0], [1, 0, 0], [0, 0, 1]])
        report = compare_polylines(source, source @ rotation.T * 2.5 + [3, 4, 5], absolute_tolerance=0, relative_tolerance=1e-8)
        self.assertAlmostEqual(report['source']['relative_chord_deviation'], report['target']['relative_chord_deviation'])
        np.testing.assert_allclose(report['source']['turn_degrees'], report['target']['turn_degrees'])
        np.testing.assert_allclose(report['segment_scale_ratios'], 2.5)

    def test_backtracking_is_not_straight(self):
        report = polyline_metrics([[0, 0, 0], [2, 0, 0], [1, 0, 0], [3, 0, 0]], absolute_tolerance=0)
        self.assertEqual(report['max_chord_deviation'], 0)
        self.assertTrue(report['backtracking'])
        self.assertFalse(report['straight'])

    def test_bad_inputs_fail(self):
        for points in ([[0, 0, 0]], [[0, 0, 0], [0, 0, 0]], [[0, 0, 0], [1, float('inf'), 0]]):
            with self.assertRaises(ValueError):
                polyline_metrics(points, absolute_tolerance=0)
        with self.assertRaises(ValueError):
            polyline_metrics([[0, 0, 0], [1, 0, 0]], absolute_tolerance=-1)
        with self.assertRaises(ValueError):
            compare_polylines([[0, 0, 0], [1, 0, 0]], [[0, 0, 0]], absolute_tolerance=0)


if __name__ == '__main__':
    unittest.main()
