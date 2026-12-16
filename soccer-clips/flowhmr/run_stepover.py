"""Resume the fixed-camera front stepover with the local RGB MoCap installation."""

import json
import logging
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLI = HERE.parents[1] / "tools/RGBMoCap/RGBMoCapCLI.sh"
LOG = logging.getLogger("stepover")
FILES = {
    "flow_sam": ("model.ckpt",),
    "flow_sam_config": ("model_config.yaml",),
    "flow_mhr": ("mhr_model.pt", "assets/mhr_model.pt"),
    "smplh": ("smplh/neutral/model.npz", "neutral/model.npz", "model.npz"),
}


def run(*args):
    """Keep progress on stderr while reading the CLI's structured response."""
    result = subprocess.run([CLI, *args, "--json"], stdout=subprocess.PIPE, text=True)
    if not result.stdout.strip():
        raise RuntimeError(f"RGB MoCap exited with status {result.returncode}.")
    data = json.loads(result.stdout)
    if result.returncode or not data.get("ok"):
        raise RuntimeError(data.get("error") or "RGB MoCap could not finish the operation.")
    return data


def import_neutral(archive):
    # Copy just the regular neutral file, never paths or links from the archive.
    # RGB MoCap then verifies the SHA-256 and the AMASS 16-shape body layout.
    with tarfile.open(archive, "r|xz") as bundle:
        for item in bundle:
            if item.name.removeprefix("./") not in FILES["smplh"][:2]:
                continue
            if not item.isfile() or not 0 < item.size <= 256 * 1024**2:
                raise ValueError("Expected a regular neutral/model.npz in smplh.tar.xz.")
            with tempfile.TemporaryDirectory(dir=archive.parent) as tmp:
                target = Path(tmp) / "model.npz"
                with bundle.extractfile(item) as source, target.open("wb") as output:
                    shutil.copyfileobj(source, output)
                run("models", "import", "smplh", target)
            return
    raise ValueError("No neutral/model.npz found in the Extended SMPL+H archive.")


def prepare(folder):
    folder.mkdir(mode=0o700, exist_ok=True)
    models = run("models", "list", "--workflow", "flowhmr")["models"]
    ready = {m["key"] for m in models if m["ready"]}
    missing = []
    for key, names in FILES.items():
        if key in ready:
            continue
        source = next((folder / name for name in names if (folder / name).is_file()), None)
        if source:
            LOG.info("Verifying and importing %s", source.name)
            run("models", "import", key, source)
        elif key == "smplh" and (folder / "smplh.tar.xz").is_file():
            LOG.info("Importing the neutral AMASS model")
            import_neutral(folder / "smplh.tar.xz")
        else:
            missing.append("smplh.tar.xz" if key == "smplh" else names[0])
    if missing:
        raise FileNotFoundError(
            f"Place {', '.join(missing)} in {folder} and run again. "
            f"Provider links are in {folder.parent / 'README.md'}."
        )


def main():
    clip = HERE.parent / "clips/05_stepover_front.mp4"
    project = HERE / "stepover"
    if not clip.is_file():
        raise FileNotFoundError(clip)
    prepare(HERE / "model-import")
    LOG.info("Reconstructing the front stepover in %s", project)
    run("reconstruct", clip, "--model", "flowhmr", "--camera", "static", "--project", project)

    # Keep earlier deliverables intact if the user reopens the launcher.
    for action, filename in (("export", "stepover.fbx"), ("preview", "stepover-3d.mp4")):
        output = HERE / filename
        if output.exists():
            LOG.warning("Keeping existing %s. Move it aside to regenerate.", output)
            continue
        options = ["--format", "fbx"] if action == "export" else []
        run(action, project, "--model", "flowhmr", *options, "--output", output)
        if not output.is_file() or not output.stat().st_size:
            raise RuntimeError(f"Missing or empty output at {output}")
        LOG.info("Created %s", output)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
    try:
        main()
    except (OSError, RuntimeError, ValueError, tarfile.TarError) as exc:
        LOG.error("%s", exc)
        raise SystemExit(1)
