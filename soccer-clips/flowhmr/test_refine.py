"""Local regression tests for the separate camera and contact pass."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from fractions import Fraction

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from batch import OUTPUTS, queue, rows, take
from contacts import CONTACTS
from refine import OUT


class RefinementTests(unittest.TestCase):
    def test_export_decisions_and_reported_errors(self):
        for r in rows("refinements.csv"):
            stem = OUT / Path(queue()[r["clip"]]["path"]).stem
            for suffix in (".fbx", ".bvh"):
                self.assertEqual(stem.with_suffix(suffix).is_file(), r["decision"] == "accepted")
            data = np.genfromtxt(stem.with_suffix(".csv"), delimiter=",", names=True)
            for column, field in (("initial_error_box_heights", "initial_p95_pct"),
                                  ("center_error_box_heights", "refined_p95_pct")):
                self.assertAlmostEqual(np.percentile(data[column], 95) * 100, float(r[field]), delta=.05)

    def test_projection_drift(self):
        for key in ("06", "07", "17", "18", "19", "20"):
            with self.subTest(clip=key):
                name = Path(queue()[key]["path"]).stem + ".csv"
                data = np.genfromtxt(OUT / name, delimiter=",", names=True)
                old = np.genfromtxt(OUTPUTS / name, delimiter=",", names=True)
                np.testing.assert_allclose(data["initial_error_box_heights"],
                                           old["center_error_box_heights"], atol=.00001)
                self.assertLess(np.percentile(data["center_error_box_heights"], 95), .15)
                self.assertLess(np.percentile(data["center_error_box_heights"], 95),
                                np.percentile(old["center_error_box_heights"], 95))
                self.assertLess(np.median(data["joint_error"]), np.median(data["initial_joint_error"]))

    def test_knee_contact(self):
        for key, joint, start, end in (("17", 5, 100, 126), ("18", 4, 64, 75), ("19", 4, 72, 82)):
            with self.subTest(clip=key):
                path = OUT / (Path(queue()[key]["path"]).stem + ".npz")
                with np.load(path) as data:
                    # The pivot must remain above the turf during support
                    # and lift during recovery, including the brief seat in 18.
                    y = data["frames"][:, joint, 1, 3]
                    self.assertTrue(np.all((y[start:end+1] > .04) & (y[start:end+1] < .125)), y)
                    self.assertGreater(y[end+7], .16)

    def test_contact_surfaces(self):
        for key, windows in CONTACTS.items():
            path = OUT / (Path(queue()[key]["path"]).stem + ".csv")
            data = np.genfromtxt(path, names=True, delimiter=",")
            self.assertGreaterEqual(data["lowest_m"].min(), -1e-6)
            for joint, lo, hi, _ in windows:
                with self.subTest(clip=key, joint=joint, start=lo):
                    gap = data[f"gap_{joint}_m"][lo:hi+1]
                    self.assertLess(float(np.median(gap)), .015)
                    self.assertLess(float(gap.max()), .03)

    def test_sprint_crossing(self):
        # After the green runner passes, the red player's right foot swings
        # forward for the next landing. A side reversal collapses the stride.
        from placement import project
        row = queue()["20"]
        with np.load(OUT / (Path(row["path"]).stem + ".npz")) as d:
            ankles = d["frames"][:, 7:9, :3, 3]
            xy = project(ankles, d["camera"], float(d["height"]), d["K"])
        with np.load(take(row, 1) / "tracking.npz") as d:
            box = d["boxes"]
        span = (xy[:, 0, 0] - xy[:, 1, 0]) / (box[:, 3] - box[:, 1])
        self.assertTrue((span[51:56] > .4).all(), span[51:56])
        self.assertLess(np.max(np.abs(np.diff(span[49:57], n=2))), .32)

    def test_rigid_segments_and_timing(self):
        for r in rows("reviews.csv"):
            if r["decision"] != "partial":
                continue
            key = r["clip"]
            row = queue()[key]
            n = int(row["frames"])
            stem = OUT / Path(row["path"]).stem
            with self.subTest(clip=key):
                path = take(row, int(r["person"]))
                rig = json.loads((path / "initial_mixamo.json").read_text())
                with np.load(stem.with_suffix(".npz")) as data:
                    frames = data["frames"]
                    self.assertEqual(str(data["sha256"]), row["sha256"])
                    self.assertEqual(int(data["person"]), int(r["person"]))
                self.assertEqual(frames.shape, (n, 52, 4, 4))
                rotation = frames[:, :, :3, :3]
                np.testing.assert_allclose(np.linalg.det(rotation), 1, atol=.00001)
                with np.load(path / rig["asset_file"]) as asset:
                    rest, parents = asset["rest"], asset["parents"][1:]
                pos = frames[:, :, :3, 3]
                offsets = np.einsum("tnij,nj->tni", rotation[:, parents], rest[1:] - rest[parents])
                np.testing.assert_allclose(pos[:, 1:] - pos[:, parents], offsets, atol=.00001)

                info = json.loads(subprocess.check_output([
                    "ffprobe", "-v", "error", "-show_entries",
                    "frame=best_effort_timestamp:stream=time_base:format_tags=artist,comment",
                    "-of", "json", str(stem.with_suffix(".mp4"))]))
                tags = info["format"]["tags"]
                self.assertEqual(tags["artist"], row["credit"])
                self.assertIn(row["source_url"], tags["comment"])
                unit = Fraction(info["streams"][0]["time_base"])
                self.assertEqual([f["best_effort_timestamp"] * unit for f in info["frames"]],
                                 [Fraction(i, 30) for i in range(n * 5)])


if __name__ == "__main__":
    unittest.main()
