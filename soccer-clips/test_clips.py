"""Check the delivered soccer files locally with ffprobe and FFmpeg."""

import csv
import hashlib
import json
import logging
import math
import subprocess
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG = logging.getLogger(__name__)


class ClipTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (ROOT / "manifest.csv").open(encoding="utf-8", newline="") as stream:
            cls.rows = list(csv.DictReader(stream))

    def test_inventory(self):
        # Every file handed to the batch runner must have one matching credit.
        paths = [row["path"] for row in self.rows]
        self.assertEqual(len(paths), 20)
        self.assertEqual(len({Path(path).stem for path in paths}), len(paths))
        self.assertEqual(len({row["sha256"] for row in self.rows}), len(paths))
        for folder, count in (("clips", 18), ("review", 2)):
            files = [p.relative_to(ROOT).as_posix() for p in (ROOT / folder).glob("*.mp4")]
            self.assertEqual(len(files), count)
            self.assertCountEqual(files, [p for p in paths if p.startswith(folder + "/")])

    def test_stepover_pose_trial(self):
        """The trial's points refer to source pixels, even though the preview is cropped."""
        trial = ROOT / "mediapipe"
        source, = (row for row in self.rows if row["path"] == "clips/05_stepover_front.mp4")
        count, fps = int(source["frames"]), int(source["fps"])
        with (trial / "stepover-landmarks.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), count * 33)
        labels = [row["landmark"] for row in rows[:33]]
        self.assertEqual(len(set(labels)), 33)
        self.assertEqual(labels[27:], [
            "left_ankle", "right_ankle", "left_heel", "right_heel",
            "left_foot_index", "right_foot_index",
        ])
        for index, row in enumerate(rows):
            frame, joint = divmod(index, 33)
            self.assertEqual((int(row["frame"]), int(row["landmark_id"])), (frame, joint))
            self.assertEqual(row["landmark"], labels[joint])
            self.assertAlmostEqual(float(row["seconds"]), frame / fps, places=6)
            for axis, dimension in (("x", "width"), ("y", "height")):
                self.assertTrue(0 <= float(row[f"image_{axis}_px"]) < int(source[dimension]))
            for axis in "xyz":
                self.assertTrue(math.isfinite(float(row[f"hip_{axis}_m"])))
            for score in ("visibility", "presence"):
                self.assertTrue(0 <= float(row[score]) <= 1)

    def test_stepover_previews(self):
        """Both included overlays must follow the 74 source timestamps exactly."""
        for video in ("mediapipe/stepover-pose.mp4", "flowhmr/stepover-tracking.mp4"):
            with self.subTest(video=video):
                info = json.loads(subprocess.check_output([
                    "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                    "frame=best_effort_timestamp:stream=time_base", "-of", "json", str(ROOT / video),
                ]))
                time_base = Fraction(info["streams"][0]["time_base"])
                self.assertEqual(
                    [frame["best_effort_timestamp"] * time_base for frame in info["frames"]],
                    [Fraction(index, 30) for index in range(74)],
                )

    def test_clearance_references_each_source_frame_once(self):
        with (ROOT / "gvhmr/floor-clearance.csv").open(newline="") as handle:
            rows = list(csv.reader(handle))[1:]
        self.assertEqual(len(rows), 74)
        for i, (frame, seconds, gv, flow) in enumerate(rows):
            self.assertEqual(int(frame), i)
            self.assertAlmostEqual(float(seconds), i/30, places=6)
            for value in (gv, flow):
                self.assertTrue(math.isfinite(float(value)) and float(value) >= 0)
        # One constant floor per take retains airborne frames.
        for column in (2, 3):
            values = [float(row[column]) for row in rows]
            self.assertEqual(min(values), 0)
            self.assertGreater(max(values), 0)

    def test_video_and_metadata(self):
        for row in self.rows:
            with self.subTest(clip=row["path"]):
                path = ROOT / row["path"]
                self.assertTrue(row["credit"] and row["license"] and row["target"])
                self.assertTrue(row["source_url"].startswith("https://"))
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), row["sha256"])
                info = json.loads(subprocess.check_output([
                    "ffprobe", "-v", "error", "-show_streams", "-show_frames",
                    "-show_entries", "frame=best_effort_timestamp", "-of", "json", str(path),
                ]))
                stream, = info["streams"]
                self.assertEqual(stream["codec_name"], "h264")
                self.assertEqual(stream["pix_fmt"], "yuv420p")
                self.assertEqual(stream["sample_aspect_ratio"], "1:1")
                for size, offset in (("width", "crop_left"), ("height", "crop_top")):
                    self.assertEqual(stream[size], int(row[size]))
                    self.assertGreaterEqual(int(row[offset]), 0)
                    self.assertLessEqual(stream[size] + int(row[offset]), int(row["source_" + size]))

                # An average frame rate can hide gaps. Check every decoded timestamp.
                n = int(row["frames"])
                self.assertEqual(len(info["frames"]), n)
                self.assertEqual(int(row["fps"]), 30)
                self.assertAlmostEqual(n / 30, float(row["duration_s"]), places=3)
                self.assertIn(int(row["preview_frame"]), range(n))
                self.assertAlmostEqual(
                    float(row["source_end_s"]) - float(row["source_start_s"]), n / 30, places=3
                )
                time_base = Fraction(stream["time_base"])
                for index, frame in enumerate(info["frames"]):
                    self.assertEqual(frame["best_effort_timestamp"] * time_base, Fraction(index, 30))
                subprocess.run([
                    "ffmpeg", "-v", "error", "-xerror", "-i", str(path), "-f", "null", "-"
                ], check=True)
                LOG.debug("Decoded %s frames from %s", n, path.name)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    unittest.main()
