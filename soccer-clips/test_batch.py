"""Offline safeguards for a queue of multi-person FlowHMR projects."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import batch


class BatchTests(unittest.TestCase):
    def test_refinements_are_separate_reviews_of_the_partial_tracks(self):
        initial = [(r["clip"], r["person"]) for r in batch.rows("reviews.csv")
                   if r["decision"] == "partial"]
        revised = batch.rows("refinements.csv")
        self.assertCountEqual(initial, [(r["clip"], r["person"]) for r in revised])
        for r in revised:
            self.assertIn(r["decision"], {"accepted", "partial", "retry"})
            self.assertTrue(r["assessment"].strip())
            self.assertTrue(0 <= float(r["refined_p95_pct"]) < float(r["initial_p95_pct"]))

    def test_source_intervals_partition_the_queued_frames(self):
        entries = batch.queue()
        events = batch.rows("events.csv")
        self.assertEqual({r["clip"] for r in events}, set(entries))
        for key, row in entries.items():
            start = 0
            for event in (e for e in events if e["clip"] == key):
                with self.subTest(clip=key, phase=event["phase"]):
                    lo, hi = int(event["first_frame"]), int(event["last_frame"])
                    self.assertEqual(lo, start)
                    self.assertGreaterEqual(hi, lo)
                    self.assertAlmostEqual(float(event["first_s"]), lo / 30, places=6)
                    self.assertAlmostEqual(float(event["last_s"]), hi / 30, places=6)
                    self.assertIn(event["visibility"], ("visible", "partial", "unknown"))
                    self.assertTrue(event["limb"] and event["notes"] and event["phase"])
                    start = hi + 1
            self.assertEqual(start, int(row["frames"]), key)

    def test_decisions_match_the_queue(self):
        entries = batch.queue()
        reviews = batch.rows("reviews.csv")
        self.assertCountEqual([r["clip"] for r in reviews], entries.keys())
        for r in reviews:
            n = int(entries[r["clip"]]["frames"])
            self.assertIn(r["decision"], {"accepted", "partial", "retry"})
            self.assertGreater(int(r["person"]), 0)
            self.assertTrue(r["assessment"].strip())
            if r["decision"] == "retry":
                self.assertFalse(r["usable_frames"])
                continue
            if r["decision"] == "accepted":
                self.assertEqual(r["usable_frames"], f"0-{n-1}")
            for interval in r["usable_frames"].split("|"):
                lo, hi = map(int, interval.split("-"))
                self.assertTrue(0 <= lo <= hi < n)

    def test_camera_options_and_incomplete_person(self):
        actor = dict(id=4, first=0, last=90, observations=90)
        row = dict(frames="90", camera="moving")
        self.assertEqual(batch.fit_options(row, actor), [
            "--find-person", "--person", "4", "--fast-sam", "--camera-interval", "5", "--vggt-opt"])
        self.assertNotIn("--vggt-opt", batch.fit_options(dict(row, camera="static"), actor))
        for change in ({"first": 1}, {"last": 89}):
            with self.assertRaises(ValueError):
                batch.fit_options(row, {**actor, **change})

    def test_camera_refresh_only_for_early_scene_receipts(self):
        sources = {"input.mp4": [500, 123], "tracking.npz": [123, 456]}
        complete = {**sources, "initial_joints.npz": [12, 55], "initial_mesh.json": [11, 56]}
        self.assertTrue(batch.early_receipt(sources, complete))
        self.assertFalse(batch.early_receipt(complete, complete))
        self.assertFalse(batch.early_receipt(sources, {**complete, "input.mp4": [501, 124]}))
        self.assertFalse(batch.early_receipt(sources, {**complete, "other": [1, 2]}))

    def test_unapproved_export_does_not_invoke_cli(self):
        row = batch.queue()["06"]
        review = dict(clip="06", person="1", decision="partial")
        with tempfile.TemporaryDirectory() as temp, patch.object(batch, "RUNS", Path(temp)), \
                patch.object(batch, "rows", return_value=[review]), patch.object(batch, "execute") as call:
            with self.assertRaises(ValueError):
                batch.run(row, "export", 1)
            review["decision"] = "accepted"
            with self.assertRaises(ValueError):
                batch.run(row, "export", 2)
            call.assert_not_called()
