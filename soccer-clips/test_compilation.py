"""Verify edit decisions without requiring local meshes or a GPU."""
import json
import subprocess
import unittest
from pathlib import Path

from batch import OUTPUTS
from compilation import CUTS, chapters, studies

REEL = OUTPUTS / "soccer-motion.mp4"


class CompilationTests(unittest.TestCase):
    def test_order_and_provenance(self):
        shots = studies()
        self.assertEqual(list(shots), [f"{n:02}" for n in range(1, 34)])
        self.assertEqual({key for key, row in shots.items() if row["stage"] == "Refined"},
                         {"06", "07", "17", "18", "19", "20"})
        self.assertEqual(sum(row["stage"] == "Preview" for row in shots.values()), 13)
        self.assertEqual(sum(int(shots[f"{i:02}"]["frames"]) for i in range(1, 21)), 1997)
        for key, row in shots.items():
            self.assertTrue(Path(row["path"]).stem.startswith(key + "_"))
            self.assertEqual(int(row["fps"]), 30)
            self.assertTrue(row["credit"] and row["source_url"] and row["terms_url"])

    def test_chapters_use_actual_take_lengths(self):
        shots = studies()
        lengths = {key: CUTS.get(key, int(row["frames"])) for key, row in shots.items()}
        parts = list(chapters(shots, lengths))
        self.assertEqual((lengths["28"], lengths["33"]), (66, 53))
        self.assertEqual(parts[20][0], 1997)
        self.assertEqual(sum(lengths.values()), 3067)
        self.assertEqual(parts[0][0], 0)
        self.assertEqual(parts[-1][1], sum(lengths.values()))
        for (a, b, title), (c, _, _) in zip(parts, parts[1:]):
            self.assertLess(a, b)
            self.assertEqual(b, c)
            self.assertTrue(title)
        for bad in (0, 121):
            with self.assertRaises(ValueError):
                list(chapters(shots, {**lengths, "33": bad}))

    @unittest.skipUnless(REEL.is_file(), "Local compilation has not been rendered")
    def test_local_chapter_stream_and_credits(self):
        """Read the final muxer output, including credits with punctuation and accents."""
        info = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_chapters", "-show_streams", "-show_format",
            "-of", "json", REEL]))
        stream, = [s for s in info["streams"] if s["codec_type"] == "video"]
        self.assertEqual((stream["width"], stream["height"]), (1920, 1080))
        self.assertEqual((stream["avg_frame_rate"], stream["nb_frames"]), ("30/1", "3067"))
        shots = studies()
        self.assertEqual(len(info["chapters"]), len(shots))
        frame = 0
        for chapter, (key, row) in zip(info["chapters"], shots.items()):
            with self.subTest(clip=key):
                self.assertIn(row["action"], chapter["tags"]["title"])
                self.assertAlmostEqual(float(chapter["start_time"]), frame/30, places=3)
                frame += CUTS.get(key, int(row["frames"]))
                self.assertAlmostEqual(float(chapter["end_time"]), frame/30, places=3)
                for prop in ("source_url", "credit", "terms_url"):
                    self.assertIn(row[prop], info["format"]["tags"]["comment"])
