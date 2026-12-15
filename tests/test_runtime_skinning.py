"""Synthetic hierarchies and analytic displacement checks; no asset inputs."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modules/rigging/scripts"))
from runtime_skinning import (compare_bindposes, local_from_world,
                              shear_measure, skin_positions)


class RuntimeSkinningTests(unittest.TestCase):
    def test_nonuniform_ancestor_must_not_be_collapsed_into_trs(self):
        parent = np.diag([2., 1., .5, 1.])
        child = np.eye(4)
        c = np.sqrt(.5)
        child[:2, :2] = [[c, -c], [c, c]]
        child[:3, 3] = [1, 2, 3]
        # Child appears first, proving that input order is not a traversal.
        world = np.array([parent @ child, parent])
        before = world.copy()
        local = local_from_world(world, [1, -1])
        np.testing.assert_allclose(local, [child, parent])
        self.assertAlmostEqual(shear_measure(world)[0], .6)
        np.testing.assert_allclose(shear_measure(local), 0, atol=1e-14)
        np.testing.assert_array_equal(world, before)

    def test_forests_reflections_and_invalid_hierarchies(self):
        world = np.array([np.eye(4), np.diag([-1., 2., 3., 1.])])
        np.testing.assert_allclose(local_from_world(world, [-1, -1]), world)
        np.testing.assert_allclose(shear_measure(world), 0)
        for parents in ([1, 0], [0, -1], [-2, -1], [-1, 2], [-1., 0.]):
            with self.assertRaises(ValueError):
                local_from_world(world, parents)
        world[0, 0, 0] = 0
        with self.assertRaises(ValueError):
            local_from_world(world, [-1, 0])

    def test_bind_error_is_measured_after_weight_and_world_scale(self):
        world = np.array([np.eye(4), np.diag([3., 1., 1., 1.])])
        ref = np.repeat(np.eye(4)[None], 2, axis=0)
        test = ref.copy()
        test[1, 0, 3] = .2
        result = compare_bindposes([[0., 0, 0], [1, 2, 3]],
                                  [[1., 0], [.75, .25]], world, ref, test,
                                  units_to_mm=10, max_influences=2)
        np.testing.assert_allclose(result['delta_mm'], [[0, 0, 0], [1.5, 0, 0]])
        self.assertAlmostEqual(result['max_mm'], 1.5)
        self.assertEqual(result['worst_vertex'], 1)
        self.assertAlmostEqual(result['max_matrix_element_delta'], .2)

    def test_bind_rest_and_shared_rigid_motion(self):
        bind_world = np.repeat(np.eye(4)[None], 2, axis=0)
        bind_world[1, :3, 3] = [2, -1, 3]
        bind = np.linalg.inv(bind_world)
        p = np.array([[1., 2, 3], [-2., 1, 4]])
        weights = np.array([[.2, .8], [1., 0]])
        np.testing.assert_allclose(skin_positions(p, weights, bind_world @ bind), p)
        motion = np.eye(4)
        motion[:2, :2] = [[0, -1], [1, 0]]
        motion[:3, 3] = [4, 5, 6]
        result = skin_positions(p, weights, motion @ bind_world @ bind)
        np.testing.assert_allclose(result, [[2, 6, 9], [3, 3, 10]])

    def test_bad_weights_and_projective_matrices_are_rejected(self):
        matrices = np.repeat(np.eye(4)[None], 2, axis=0)
        for weights in ([[0., 0]], [[-.1, 1.1]], [[float('nan'), 1]]):
            with self.assertRaises(ValueError):
                skin_positions([[0, 0, 0]], weights, matrices)
        with self.assertRaises(ValueError):
            skin_positions([[0, 0, 0]], [[.5, .5]], matrices, max_influences=1)
        matrices[0, 3, 0] = .2
        with self.assertRaises(ValueError):
            skin_positions([[0, 0, 0]], [[.5, .5]], matrices)


if __name__ == '__main__':
    unittest.main()
