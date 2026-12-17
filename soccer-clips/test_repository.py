"""Check the public inputs and repository boundaries without launching RGB MoCap."""

import csv
import math
import subprocess
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


class RepositoryTests(unittest.TestCase):
    def test_queue_covers_remaining_sources_once(self):
        with (HERE / "manifest.csv").open(encoding="utf-8", newline="") as stream:
            sources = {row["path"]: row for row in csv.DictReader(stream)}
        del sources["clips/05_stepover_front.mp4"]
        with (HERE / "analysis-queue.csv").open(encoding="utf-8", newline="") as stream:
            queue = list(csv.DictReader(stream))

        self.assertCountEqual([row["path"] for row in queue], sources.keys())
        for position, row in enumerate(queue, start=1):
            with self.subTest(clip=row["path"]):
                source = sources[row["path"]]
                self.assertEqual(int(row["order"]), position)
                self.assertEqual(row["target"], source["target"])
                self.assertIn(int(row["seek_frame"]), range(int(source["frames"])))
                self.assertEqual(row["batch"] == "manual", row["path"].startswith("review/"))
                self.assertIn(row["camera"], ("static", "moving"))
                self.assertTrue(row["review_focus"].strip())

    def test_sam_table_without_mesh_cache(self):
        # The local SAM tests also compare these rows against the private mesh cache.
        # A fresh checkout can still verify ordering, timing and finite coordinates.
        with (HERE / "sam3d/stepover-landmarks.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 74 * 70)
        labels = [row["landmark"] for row in rows[:70]]
        self.assertEqual(len(set(labels)), 70)
        for index, row in enumerate(rows):
            frame, joint = divmod(index, 70)
            self.assertEqual((int(row["frame"]), int(row["landmark_id"])), (frame, joint))
            self.assertEqual(row["landmark"], labels[joint])
            self.assertAlmostEqual(float(row["seconds"]), frame / 30, places=6)
            for key in ("image_x_px", "image_y_px", "camera_x_m", "camera_y_m", "camera_z_m",
                        "hip_x_m", "hip_y_m", "hip_z_m"):
                self.assertTrue(math.isfinite(float(row[key])), (index, key))

    def test_git_boundaries(self):
        # Probe hypothetical paths without creating weights or modifying the index.
        private = {
            "sources/synced.md", "memory/notes.md", "PROMPT.md", "tools/RGBMoCap/app.py",
            "soccer-clips/flowhmr/model-import/model_config.yaml", "soccer-clips/.env",
            "soccer-clips/flowhmr/stepover/flowhmr/project.json", "soccer-clips/model.ckpt",
            "soccer-clips/vggt_omega_1b_512.pt", "soccer-clips/smplh.tar.xz",
            "soccer-clips/sam3d/.work/estimates.npz", "soccer-clips/gvhmr/repeat.fbx",
            "soccer-clips/flowhmr/repeat.mp4", "soccer-clips/new-run/tracking.npz",
            "soccer-clips/runs/19_keeper_dive_recovery/flowhmr/people.json",
            "soccer-clips/outputs/10_set_ball_strike.csv", "soccer-clips/outputs/sam-samples.csv",
        }
        keep = {
            "soccer-clips/clips/05_stepover_front.mp4", "soccer-clips/review/20_touchline_sprint.mp4",
            "soccer-clips/flowhmr/Run Stepover.command", "soccer-clips/manifest.csv",
            "soccer-clips/reviews.csv", "soccer-clips/events.csv", "soccer-clips/batch.py",
            "soccer-clips/sam3d/estimate.py", "soccer-clips/flowhmr/stepover-tracking.mp4",
        }
        result = subprocess.run(
            ["git", "check-ignore", "--no-index", "--stdin"], cwd=ROOT,
            input="\n".join(sorted(private | keep)) + "\n", text=True, capture_output=True,
        )
        self.assertIn(result.returncode, (0, 1), result.stderr)
        self.assertEqual(set(result.stdout.splitlines()), private)


if __name__ == "__main__":
    unittest.main()
