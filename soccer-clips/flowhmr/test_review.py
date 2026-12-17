"""Numerical checks using RGB MoCap's local NumPy and OpenCV environment."""
from pathlib import Path
from fractions import Fraction
import csv
import json
import subprocess
import sys
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from render_review import panels, SIDE
from batch import OUTPUTS, project, queue, rows, take


class ReviewTests(unittest.TestCase):
    def test_camera_class_comes_from_flow_stage(self):
        for key, row in queue().items():
            fixed = row["camera"] == "static"
            expected = "explicit_static_opencv" if fixed else "vggt_opencv_raw"
            path = take(row, 1)
            with np.load(project(row) / "flowhmr/flow_camera.npz") as scene, \
                    np.load(path / "flow_camera.npz") as actor:
                self.assertEqual(str(scene["camera_world"]), expected)
                np.testing.assert_array_equal(actor["camera_RT_yup"], scene["camera_RT_yup"])
                self.assertTrue(np.isfinite(actor["K"]).all())
                if not fixed:
                    count = int(row["frames"])
                    samples = sorted(set(range(0, count, 5)) | {count - 1})
                    np.testing.assert_array_equal(scene["camera_sample_indices"], samples)
            with self.assertRaises(ValueError):
                take(dict(row, camera="moving" if fixed else "static"), 1)

    def test_review_outputs(self):
        entries = queue()
        for decision in rows("reviews.csv"):
            key = decision["clip"]
            row = entries[key]
            n = int(row["frames"])
            stem = OUTPUTS / Path(row["path"]).stem
            with self.subTest(clip=key):
                path = take(row, int(decision["person"]))
                with np.load(path / "initial_joints.npz", allow_pickle=False) as data:
                    self.assertEqual(data["joints"].shape, (n, 22, 3))
                    self.assertTrue(np.isfinite(data["joints"]).all())
                    self.assertTrue(np.isfinite(data["rotations"]).all())
                with stem.with_suffix(".csv").open(newline="") as stream:
                    frame_rows = list(csv.DictReader(stream))
                self.assertEqual([int(r["frame"]) for r in frame_rows], list(range(n)))
                self.assertTrue(all(float(r["observed"]) == 1 for r in frame_rows))
                self.assertTrue(np.isfinite([[float(v) for v in r.values()] for r in frame_rows]).all())
                # ffprobe decodes every frame here. Check the complete 1x + 4x
                # timeline including the transition from the last frame to zero.
                video = stem.with_suffix(".mp4")
                info = json.loads(subprocess.check_output([
                    "ffprobe", "-v", "error", "-show_entries",
                    "frame=best_effort_timestamp:stream=time_base,codec_name:format_tags=artist,comment",
                    "-of", "json", str(video)]))
                stream, = info["streams"]
                self.assertEqual(stream["codec_name"], "h264")
                tags = info["format"]["tags"]
                self.assertEqual(tags["artist"], row["credit"])
                self.assertIn(row["source_url"], tags["comment"])
                unit = Fraction(stream["time_base"])
                self.assertEqual([f["best_effort_timestamp"] * unit for f in info["frames"]],
                                 [Fraction(i, 30) for i in range(n * 5)])
                for suffix in (".fbx", ".bvh"):
                    self.assertEqual(stem.with_suffix(suffix).is_file(), decision["decision"] == "accepted")
                if decision["decision"] == "accepted":
                    motion = stem.with_suffix(".bvh").read_text().split("MOTION\n")[1]
                    count, step, *frames = motion.splitlines()
                    self.assertEqual(int(count.split()[-1]), n)
                    self.assertAlmostEqual(float(step.split()[-1]), 1/30, places=8)
                    values = np.array([line.split() for line in frames], float)
                    self.assertEqual(values.shape, (n, 159))
                    self.assertTrue(np.isfinite(values).all())

    def test_portrait_crop_keeps_head_and_boot(self):
        # In clip 08 the actor can be taller than the image is wide. A square
        # crop clamped to image width cuts off the boot during the pass.
        image = np.zeros((1920, 1080, 3), np.uint8)
        image[80:120, 500:600] = (255, 0, 0)
        image[1540:1580, 500:600] = (0, 255, 0)
        overlay = np.full((22, 2), 540.0)
        tile = panels(image, (300, 80, 800, 1580), overlay, image)[:, :SIDE]
        self.assertGreater(tile[:, :, 0].max(), 200)
        self.assertGreater(tile[:, :, 1].max(), 200)


if __name__ == "__main__":
    unittest.main()
