"""Check the public inputs and repository boundaries without launching RGB MoCap."""

import subprocess
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


class RepositoryTests(unittest.TestCase):
    def test_git_boundaries(self):
        # Probe hypothetical paths without creating weights or modifying the index.
        private = {
            "sources/synced.md", "memory/notes.md", "PROMPT.md", "tools/RGBMoCap/app.py",
            "soccer-clips/flowhmr/model-import/model_config.yaml", "soccer-clips/.env",
            "soccer-clips/flowhmr/stepover/flowhmr/project.json", "soccer-clips/model.ckpt",
            "soccer-clips/vggt_omega_1b_512.pt", "soccer-clips/smplh.tar.xz",
            "soccer-clips/sam3d/.work/estimates.npz", "soccer-clips/gvhmr/repeat.fbx",
            "soccer-clips/flowhmr/repeat.mp4", "soccer-clips/new-run/tracking.npz",
        }
        keep = {
            "soccer-clips/clips/05_stepover_front.mp4", "soccer-clips/review/20_touchline_sprint.mp4",
            "soccer-clips/flowhmr/Run Stepover.command", "soccer-clips/manifest.csv",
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
