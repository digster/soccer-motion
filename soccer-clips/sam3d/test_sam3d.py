"""Check the saved SAM trial without running the network or accessing any accounts."""
import csv
from fractions import Fraction
import json
import subprocess
import unittest

import numpy as np
from landmarks import HERE, coordinates


class SAMTrial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with np.load(HERE / ".work/estimates.npz", allow_pickle=False) as saved:
            cls.pose = {key: saved[key] for key in saved.files}

    def test_mesh_and_hands(self):
        v, f = self.pose["pred_vertices"], self.pose["faces"]
        self.assertEqual(v.shape, (74, 18439, 3))
        self.assertTrue(np.isfinite(v).all())
        self.assertEqual(f.shape, (36874, 3))
        self.assertTrue(0 <= f.min() and f.max() < v.shape[1])
        hands = self.pose["hand_pose_params"]
        self.assertEqual(hands.shape, (74, 108))
        self.assertTrue(np.isfinite(hands).all())

    def test_camera_and_csv(self):
        labels, points = coordinates(self.pose)
        # The hip midpoint is the origin of the last three columns.
        np.testing.assert_allclose(points[:, 9:11, -3:].mean(axis=1), 0, atol=1e-6)
        self.assertTrue(np.all((points[:, :, :2] >= 0) & (points[:, :, :2] < [1380, 970])))
        with (HERE / "stepover-landmarks.csv").open(newline="") as stream:
            reader = csv.reader(stream)
            self.assertEqual(len(next(reader)), 12)
            rows = list(reader)
        self.assertEqual(len(rows), 74 * 70)
        for i, (index, seconds, joint, name, *values) in enumerate(rows):
            frame, landmark = divmod(i, 70)
            self.assertEqual((int(index), int(joint), name), (frame, landmark, labels[landmark]))
            self.assertAlmostEqual(float(seconds), frame / 30, places=6)
        actual = np.array([r[4:] for r in rows], dtype=float).reshape(74, 70, 8)
        np.testing.assert_allclose(actual, points, rtol=0, atol=1e-6)

    def test_reject_invalid_inputs(self):
        for field, value in [
            ("pred_keypoints_2d", self.pose["pred_keypoints_2d"][:-1]),
            ("labels", self.pose["labels"][::-1]),
            ("pred_keypoints_2d", self.pose["pred_keypoints_2d"] + 10),
            ("pred_cam_t", np.full((74, 3), np.nan)),
        ]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                coordinates({**self.pose, field: value})

    def test_video(self):
        path = HERE / "stepover-sam3d.mp4"
        info = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
            "frame=best_effort_timestamp:stream=time_base,width,height,codec_name",
            "-of", "json", str(path),
        ]))
        stream, = info["streams"]
        self.assertEqual((stream["width"], stream["height"], stream["codec_name"]), (1920, 756, "h264"))
        seconds = Fraction(stream["time_base"])
        self.assertEqual([row["best_effort_timestamp"] * seconds for row in info["frames"]],
                         [Fraction(i, 30) for i in range(74 + 36*4)])
        subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(path), "-f", "null", "-"],
                       check=True)


if __name__ == "__main__":
    unittest.main()
