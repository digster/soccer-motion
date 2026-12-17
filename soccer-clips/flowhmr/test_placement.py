"""Test the camera fit separately from rendering and keeper inverse kinematics."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from batch import queue, take
from placement import BODY, inputs, pan, place, project


class PlacementTests(unittest.TestCase):
    def test_camera_and_unseen_ankles(self):
        for key in ("06", "07", "17", "18", "19", "20"):
            with self.subTest(clip=key):
                row = queue()[key]
                path = take(row, 1)
                obs, boxes, K, original, h = inputs(row, path)
                with np.load(path / "initial_joints.npz") as data:
                    joints = data["joints"]
                camera, stats = pan(row, boxes, K, original)
                if key in ("07", "20"):
                    old, new = np.percentile(stats[1:, :2], 95, axis=0)
                    self.assertLess(new, min(1.5, old * .5))
                    self.assertTrue((stats[1:, 2] >= 10).all())
                else:
                    np.testing.assert_array_equal(camera, original)
                # Deliberately remove ankle evidence. A fit that just aligns
                # shoulders and hips may still fail at the player's boots.
                train = obs.copy()
                train[:, -2:, 2] = 0
                delta, fitted, height = place(joints, train, K, camera, h)
                np.testing.assert_array_equal(delta[:, 1], 0)
                np.testing.assert_allclose(np.linalg.det(fitted), 1, atol=1e-5)

                def ankle_error(points, rot, y):
                    xy = project(points[:, BODY[-2:]], rot, y, K)
                    difference = np.linalg.norm(xy - obs[:, -2:, :2], axis=-1)
                    return np.median((difference / (boxes[:, 3]-boxes[:, 1])[:, None])
                                     [obs[:, -2:, 2] > .7])

                self.assertLess(ankle_error(joints + delta[:, None], fitted, height),
                                ankle_error(joints, original, h))

    def test_degenerate_input(self):
        with self.assertRaises(ValueError):
            place(np.zeros((8, 22, 3)), np.zeros((8, 12, 3)), np.eye(3),
                  np.repeat(np.eye(3)[None], 8, axis=0), 1)
        with self.assertRaises(ValueError):
            project(np.zeros((1, 1, 3)), np.eye(3)[None], 1, np.eye(3))


if __name__ == "__main__":
    unittest.main()
