"""Local checks on the standard exports and the synchronized stepover replay."""
from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parent.parent


class StepoverResults(unittest.TestCase):
    def test_native_projects_and_bvh(self):
        for tool, filename in (("gvhmr", "stepover-gvhmr"), ("flowhmr", "stepover")):
            with self.subTest(tool=tool):
                location = ROOT / tool
                project = location / "stepover" / tool
                state = json.loads((project / "project.json").read_text())
                self.assertEqual(state["pipeline"]["model"], tool)
                self.assertEqual((state["frames"], state["fps"]), (74, 30))
                kind = state["pipeline"]["result"]
                rig = json.loads((project / f"{kind}_mixamo.json").read_text())
                self.assertEqual(len(set(rig["names"])), 52)
                self.assertEqual((location / f"{filename}.fbx").read_bytes()[:18], b"Kaydara FBX Binary")
                # BVH stores one six-channel root and three channels per child.
                motion = (location / f"{filename}.bvh").read_text().split("MOTION\n")[1]
                count, step, *frames = motion.splitlines()
                self.assertEqual(count.split()[-1], "74")
                self.assertAlmostEqual(float(step.split()[-1]), 1/30, places=8)
                self.assertEqual(len(frames), 74)
                for frame in frames:
                    values = [float(x) for x in frame.split()]
                    self.assertEqual(len(values), 3 + 3 * len(rig["names"]))
                    self.assertTrue(all(math.isfinite(x) for x in values))
                self.assertGreater(len(set(frames)), 70)

    def test_video_timestamps_and_decode(self):
        for path, n in (("gvhmr/stepover-gvhmr.mp4", 74), ("flowhmr/stepover-3d.mp4", 74),
                        ("gvhmr/stepover-smplh.mp4", 74), ("stepover-comparison.mp4", 74+36*4)):
            with self.subTest(video=path):
                source = ROOT / path
                result = json.loads(subprocess.check_output([
                    "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                    "frame=best_effort_timestamp:stream=time_base,pix_fmt,codec_name",
                    "-of", "json", str(source),
                ]))
                stream, = result["streams"]
                self.assertEqual((stream["codec_name"], stream["pix_fmt"]), ("h264", "yuv420p"))
                unit = Fraction(stream["time_base"])
                self.assertEqual([frame["best_effort_timestamp"] * unit for frame in result["frames"]],
                                 [Fraction(i, 30) for i in range(n)])
                subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(source),
                                "-f", "null", "-"], check=True)


if __name__ == "__main__":
    unittest.main()
