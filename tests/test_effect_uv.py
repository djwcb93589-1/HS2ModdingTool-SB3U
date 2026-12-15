"""Synthetic chart reconstruction and full-region fold diagnostics."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'modules/packaging/scripts'))
from effect_uv import conformal_chart, measure_distortion


class EffectUVTests(unittest.TestCase):
    def setUp(self):
        self.p = np.array([[0., 0, 0], [2, 0, 0], [2, 1, 0], [0, 1, 0]])
        self.t = np.array([[0, 1, 2], [0, 2, 3]])
        self.u = self.p[:, :2].copy()

    def test_recovers_plane_with_exact_pins_and_no_input_mutation(self):
        saved = self.p.copy()
        uv = conformal_chart(self.p, self.t, [0, 2], self.u[[0, 2]])
        np.testing.assert_allclose(uv, self.u, atol=1e-12)
        np.testing.assert_array_equal(self.p, saved)
        np.testing.assert_allclose(measure_distortion(self.p, self.t, uv)['stretch_ratio'], 1)

    def test_preserves_mirrored_chart_and_scale_independence(self):
        mirrored = self.u * [1, -1]
        for scale in [.001, 1000]:
            uv = conformal_chart(self.p[:, [2, 0, 1]] * scale, self.t, [0, 2], mirrored[[0, 2]], orientation=-1)
            np.testing.assert_allclose(uv, mirrored, atol=1e-10)
            self.assertEqual(measure_distortion(self.p, self.t, uv, reference_uv=mirrored)['summary']['folded_faces'], 0)

    def test_full_region_detects_side_fold_and_shear(self):
        broken = self.u.copy()
        broken[3] = [3, 0]
        audit = measure_distortion(self.p, self.t, broken, reference_uv=self.u)
        np.testing.assert_array_equal(audit['folded'], [False, True])
        shear = self.u @ np.array([[1., .6], [0, 1]])
        self.assertGreater(measure_distortion(self.p, self.t, shear)['stretch_ratio'].min(), 1.5)

    def test_collapsed_uv_is_reported(self):
        audit = measure_distortion(self.p, self.t, np.zeros_like(self.u))
        self.assertEqual(audit['summary']['uv_degenerate_faces'], 2)
        self.assertTrue(np.isnan(audit['stretch_ratio']).all())

    def test_rejects_bad_topology_pins_and_nonfinite_input(self):
        cases = [(self.p, self.t, [0, 0], self.u[[0, 2]]),
                 (self.p, self.t.astype(float), [0, 2], self.u[[0, 2]]),
                 (self.p, np.array([[0, 1, 2], [0, 3, 2]]), [0, 2], self.u[[0, 2]]),
                 (self.p * np.nan, self.t, [0, 2], self.u[[0, 2]]),
                 (self.p, np.array([[0, 0, 2], [0, 2, 3]]), [0, 2], self.u[[0, 2]])]
        for args in cases:
            with self.subTest(args=args), self.assertRaises(ValueError):
                conformal_chart(*args)
        points = np.concatenate([self.p, self.p + [5, 0, 0]])
        with self.assertRaises(ValueError):
            conformal_chart(points, np.concatenate([self.t, self.t + 4]), [0, 2], self.u[[0, 2]])


if __name__ == '__main__':
    unittest.main()
