"""Offline launcher tests. No third-party weights or camera access required."""

import io
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run_stepover as app


class LauncherTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.here = Path(tmp.name) / "flowhmr"
        self.folder = self.here / "model-import"
        self.folder.mkdir(parents=True)
        (self.here.parent / "clips").mkdir()
        (self.here.parent / "clips/05_stepover_front.mp4").touch()
        self.enter_patch(patch.object(app, "HERE", self.here))
        self.cli = self.enter_patch(patch.object(app, "run", return_value={"models": []}))

    def enter_patch(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def archive(self, name, link=False):
        with tarfile.open(self.folder / "smplh.tar.xz", "w:xz") as bundle:
            member = tarfile.TarInfo(name)
            if link:
                member.type = tarfile.SYMTYPE
                member.linkname = "../../other"
            else:
                member.size = 4
            bundle.addfile(member, io.BytesIO(b"test"))

    def test_missing_files_stop_before_reconstruction(self):
        with self.assertRaises(FileNotFoundError) as caught:
            app.main()
        for name in ("model.ckpt", "model_config.yaml", "mhr_model.pt", "smplh.tar.xz"):
            self.assertIn(name, str(caught.exception))
        self.cli.assert_called_once_with("models", "list", "--workflow", "flowhmr")

    def test_import_nested_files_and_remove_temporary_copy(self):
        for name in ("model.ckpt", "model_config.yaml", "assets/mhr_model.pt"):
            path = self.folder / name
            path.parent.mkdir(exist_ok=True)
            path.touch()
        self.archive("./smplh/neutral/model.npz")

        def check(*args):
            if args[:2] == ("models", "list"):
                return {"models": []}
            if args[2] == "smplh":
                self.assertEqual(args[3].read_bytes(), b"test")

        self.cli.side_effect = check
        app.prepare(self.folder)
        self.assertEqual([c.args[2] for c in self.cli.call_args_list[1:]], list(app.FILES))
        self.assertFalse(self.cli.call_args.args[3].exists())
        self.assertTrue((self.folder / "smplh.tar.xz").is_file())

    def test_reject_links_and_wrong_models(self):
        for name, link in (("neutral/model.npz", True), ("male/model.npz", False),
                           ("../neutral/model.npz", False)):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.archive(name, link)
                app.import_neutral(self.folder / "smplh.tar.xz")
        self.cli.assert_not_called()

    def test_ready_models_use_static_camera_and_protect_exports(self):
        def simulate(action, *args):
            if action == "models":
                return {"models": [{"key": k, "ready": True} for k in app.FILES]}
            if action == "reconstruct":
                self.assertEqual(args[0].name, "05_stepover_front.mp4")
                self.assertEqual(args[args.index("--camera") + 1], "static")
                self.assertEqual(args[args.index("--model") + 1], "flowhmr")
            else:
                args[args.index("--output") + 1].write_bytes(b"output")

        self.cli.side_effect = simulate
        app.main()
        self.assertEqual([c.args[0] for c in self.cli.call_args_list],
                         ["models", "reconstruct", "export", "preview"])
        self.cli.reset_mock()
        with self.assertLogs(app.LOG, "WARNING"):
            app.main()
        self.assertEqual([c.args[0] for c in self.cli.call_args_list], ["models", "reconstruct"])


if __name__ == "__main__":
    unittest.main()
