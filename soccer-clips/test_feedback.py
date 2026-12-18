"""Offline integrity checks for the animation feedback page and its frame citations."""
import base64
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import unittest

HERE = Path(__file__).resolve().parent
PAGE = HERE / "feedback"


def assignment(file, name):
    js = (PAGE / file).read_text()
    return json.loads(js.split(f"window.{name}=", 1)[1].strip().removesuffix(";"))


class FeedbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = assignment("recording.js", "RECORDING")

    def test_recorded_examples(self):
        self.assertEqual(self.data["fps"], 60)
        self.assertEqual(self.data["sources"], "be6013385d530f34")
        self.assertEqual(len(self.data["movements"]), 64)
        self.assertEqual(len({a["id"] for a in self.data["movements"]}), 64)
        self.assertEqual(len(self.data["skeleton"]), 22)
        for move in self.data["movements"]:
            with self.subTest(animation=move["id"]):
                clip = self.data["clips"][move["clips"][0]]
                self.assertEqual(clip["movement"], move["id"])
                self.assertGreaterEqual(move["example"], 1)
                self.assertTrue(move["code"])
                n = clip["frames"]
                for mark in clip["marks"]:
                    self.assertIn(mark["frame"], range(n))
                    self.assertTrue(mark["text"])
                channels = 94 * len(clip["figures"]) + 3
                packed = gzip.decompress(base64.b64decode(clip["data"]))
                self.assertEqual(len(packed), n * channels * 2)
                self.assertTrue(any(l["movement"] == move["id"] for l in clip["lanes"]))
                for lane in clip["lanes"]:
                    self.assertEqual(len(base64.b64decode(lane["weights"])), n)
                    phases = base64.b64decode(lane["phase"])
                    self.assertEqual(len(phases), n)
                    self.assertLessEqual(max(phases), len(lane["phases"]))

    def test_offline_viewer(self):
        # Page startup uses classic scripts in dependency order so the local
        # file can run without fetching modules or JSON from another origin.
        page = (PAGE / "index.html").read_text()
        scripts = re.findall(r'<script defer src="([^"]+)"', page)
        self.assertEqual(scripts, ["recording.js", "notes.js", "player.js", "app.js"])
        for asset in [*scripts, "styles.css"]:
            self.assertTrue((PAGE / asset).is_file(), asset)
        joints = {joint["name"] for joint in self.data["skeleton"]}
        measured = {"pelvis", "head"} | {f"{part}.{side}" for side in ("l", "r")
                                         for part in ("hand", "shin", "foot", "toes")}
        self.assertTrue(measured <= joints)

    def test_original_footage_and_credits(self):
        with (HERE / "manifest.csv").open(newline="") as file:
            rows = list(csv.DictReader(file))
        with (PAGE / "footage.csv").open(newline="") as file:
            rows.extend(csv.DictReader(file))
        self.assertEqual(len(self.data["references"]), len(rows))
        for row in rows:
            ref = self.data["references"][Path(row["path"]).stem[:2]]
            for key in ("path", "action", "credit", "license", "source_url", "terms_url"):
                self.assertEqual(ref[key], row[key])
            self.assertEqual(ref["frames"], int(row["frames"]))
            self.assertEqual(ref["fps"], 30)
            self.assertEqual(len(ref["track"]), ref["frames"])
            self.assertTrue(all(0 <= x <= int(row["width"]) and 0 <= y <= int(row["height"])
                                and size > 0 for x, y, size in ref["track"]))

    def test_comparison_files(self):
        with (PAGE / "footage.csv").open(newline="") as file:
            rows = list(csv.DictReader(file))
        paths = [HERE / row["path"] for row in rows]
        self.assertCountEqual(paths, (PAGE / "footage").glob("*.mp4"))
        hashes = set()
        for row, path in zip(rows, paths):
            with self.subTest(clip=path.name):
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                self.assertEqual(digest, row["sha256"])
                self.assertNotIn(digest, hashes)
                hashes.add(digest)
                info = subprocess.check_output([
                    "ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)])
                stream, = json.loads(info)["streams"]
                self.assertEqual((stream["codec_name"], stream["avg_frame_rate"]), ("h264", "30/1"))
                for prop, field in (("width", "width"), ("height", "height"), ("nb_frames", "frames")):
                    self.assertEqual(int(stream[prop]), int(row[field]))
                self.assertTrue(row["credit"] and row["source_title"])
                self.assertGreaterEqual(float(row["source_start_s"]), 0)

    def test_frame_citations(self):
        notes = assignment("notes.js", "NOTES")
        self.assertEqual(set(notes), {m["id"] for m in self.data["movements"]})
        for move in self.data["movements"]:
            with self.subTest(animation=move["id"]):
                note = notes[move["id"]]
                clip = self.data["clips"][move["clips"][0]]
                lane = next(l for l in clip["lanes"] if l["movement"] == move["id"])
                self.assertIn(note["frame"], range(clip["frames"]))
                self.assertGreater(base64.b64decode(lane["weights"])[note["frame"]], 0)
                self.assertIn(note["camera"], {"side", "front", "reverse", "behind", "wide", "top"})
                self.assertIn(note["kind"], {"Direct", "Related", "Unpaired"})
                self.assertEqual(bool(note.get("focus")), note["kind"] == "Related")
                self.assertTrue(all(note[k] for k in ("title", "cue", "sim", "film", "change")))
                if note["kind"] == "Unpaired":
                    self.assertIsNone(note["clip"])
                    self.assertIsNone(note["sourceFrame"])
                    film_frames = 0
                else:
                    film_frames = self.data["references"][note["clip"]]["frames"]
                    self.assertIn(note["sourceFrame"], range(film_frames))
                for field in ("sim", "film", "change"):
                    count = film_frames if field == "film" else clip["frames"]
                    for first, last in re.findall(r"\bF(\d+)(?:–(\d+))?", note[field]):
                        self.assertLessEqual(int(first), int(last or first))
                        self.assertLess(int(last or first), count, note[field])

    def test_actions_match_reviewed_excerpts(self):
        # Pin the manually reviewed pairs. A shared pose alone (arms up for
        # a throw-in, for example) cannot establish a different action.
        notes = assignment("notes.js", "NOTES")
        for action, excerpt in {
            "sole-stop": "sole", "overhead-catch": "catch", "guard": "wall",
            "down-after-slide": "slide", "arm-up": "signal", "celebrate": "celebration",
            "fouled": "fall", "dive-high": "dive", "dive-mid": "dive",
            "roll": "sole roll", "pullback": "pullback", "sole-on-ball": "sole contact",
            "knock-on": "knock-on", "step-over": "stepover", "heel": "back-heel",
            "curl": "over the wall", "placed": "set-ball", "across": "across",
            "outside": "outside", "hands-to-ball": "chest", "shot": "instep",
            "slide": "slide tackle",
        }.items():
            with self.subTest(action=action):
                ref = self.data["references"][notes[action]["clip"]]
                self.assertIn(excerpt, ref["action"].lower())
        self.assertEqual([key for key, note in notes.items() if not note["clip"]], [])

    def test_refresh_scope(self):
        # Status describes the selected simulation, irrespective of the age
        # of the film. Step-over uses clip 05 and Shot uses the new clip 49.
        notes = assignment("notes.js", "NOTES")
        added = {"roll", "pullback", "sole-on-ball", "knock-on", "step-over",
                 "curl", "placed", "across", "outside", "heel"}
        unchanged = {"stand", "run", "backpedal", "side-step", "cut", "over-ball",
                     "ready", "hands-on-hips", "guard", "foot-to-ball", "plant-foot"}
        for key, note in notes.items():
            expected = "New" if key in added else None if key in unchanged else "Updated"
            self.assertEqual(note.get("status"), expected, key)
        for key in ("curl", "placed", "outside"):
            self.assertEqual(notes[key]["kind"], "Related")
            self.assertTrue(notes[key]["demo"]["url"].startswith("https://"))
        sole_moves = ("sole-stop", "roll", "sole-on-ball", "pullback", "step-over")
        self.assertEqual(len({notes[key]["clip"] for key in sole_moves}), len(sole_moves))

    def test_current_recording_outcomes(self):
        # These outcomes changed since the first set of feedback. A phase
        # called "met" occurs in both successful and unsuccessful saves.
        notes = assignment("notes.js", "NOTES")
        for key, text in (("shot", "strikes it (shot)"), ("heel", "strikes it (pass)"),
                          ("slide", "challenge wins it"), ("chest-catch", "holds it"),
                          ("overhead-catch", "holds it"), ("outside", "strikes it (pass)"),
                          ("across", "strikes it (pass)"), ("curl", "strikes it (shot)"),
                          ("placed", "strikes it (shot)")):
            with self.subTest(move=key):
                clip = next(c for c in self.data["clips"] if c["movement"] == key)
                self.assertTrue(any(text in mark["text"] and mark["frame"] == notes[key]["frame"]
                                    for mark in clip["marks"]))


if __name__ == "__main__":
    unittest.main()
