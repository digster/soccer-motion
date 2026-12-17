"""Run one reviewed stage at a time on the local RGB MoCap installation."""
import argparse
import csv
import hashlib
import json
import logging
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
CLI = BASE.parent / "tools/RGBMoCap/RGBMoCapCLI.sh"
RUNS = BASE / "runs"
OUTPUTS = BASE / "outputs"
LOG = logging.getLogger("batch")


def rows(name):
    with (BASE / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def queue():
    manifest = {r["path"]: r for r in rows("manifest.csv")}
    return {Path(r["path"]).stem[:2]: {**manifest[r["path"]], **r}
            for r in rows("analysis-queue.csv")}


def project(row):
    return RUNS / Path(row["path"]).stem


def take(row, person):
    """Resolve a single uncut take. Never silently pick one half of a split track."""
    folder = project(row) / "flowhmr"
    discovery = json.loads(project(row).with_suffix(".discovery.json").read_text())
    actor, = [p for p in discovery["people"] if p["id"] == person]
    path, = (folder / actor["preview"] / "takes").glob("*/initial_joints.npz")
    state = json.loads((path.parent / "project.json").read_text())
    # FlowHMR keeps the generic project camera field at "static" even when
    # VGGT ran. Check the actual camera stage and its weights against the queue.
    camera = json.loads((folder / "flow_camera_receipt.json").read_text())["identity"]
    moving = row["camera"] == "moving"
    if (state["source_sha256"] != row["sha256"] or state["person_id"] != person
            or state["person_frames"] != [0, int(row["frames"])] or state["fps"] != 30
            or camera["camera_interval"] != state["flow_options"]["camera_interval"]
            or (camera["camera_interval"] >= 0) != moving
            or ("flow_vggt" in camera["models"]) != moving
            or state["pipeline"]["result"] != "initial"):
        raise ValueError(f"Unexpected take for {row['path']}")
    return path.parent


def fit_options(row, actor):
    """A reviewer must supply the person ID, even when discovery checked a default."""
    n = int(row["frames"])
    if (actor["first"], actor["last"]) != (0, n):
        raise ValueError(f"Track does not span all {n} frames. Inspect the endpoints.")
    if actor["observations"] < n:
        LOG.warning("%s has %s unobserved frames", row["path"], n - actor["observations"])
    options = ["--find-person", "--person", str(actor["id"]), "--fast-sam"]
    if row["camera"] == "moving":
        options += ["--camera-interval", "5", "--vggt-opt"]
    return options


def early_receipt(saved, actual):
    """Recognize only a camera saved before the initial mesh and joints landed."""
    return (actual.keys() - saved.keys() == {"initial_joints.npz", "initial_mesh.json"}
            and all(actual.get(name) == stamp for name, stamp in saved.items()))


def refresh_camera(root, path):
    # On macos_support 95ae468 a shared Flow scene can publish the camera
    # before the rig. The CLI's prepare-preview skips Flow group cameras.
    # Ask its CPU scene builder to reissue receipts without rerunning inference.
    sys.path.insert(0, str(CLI.parent))
    from mocap.scene_camera import camera_sources, prepare_cameras
    from mocap.scene_export import context

    saved = json.loads((path / "scene_camera.json").read_text())["sources"]
    if early_receipt(saved, camera_sources(path)):
        LOG.info("Refreshing initial preview camera for %s", root.parent.name)
        prepare_cameras(root)
    context(root, path)


def execute(row, stage, args):
    """Keep stdout receipts separate from potentially large inference progress logs."""
    stem = project(row)
    receipt = stem.with_suffix(f".{stage}.json")
    if receipt.exists() and json.loads(receipt.read_text()).get("ok"):
        LOG.info("Keeping %s", receipt.name)
        return
    LOG.info("%s %s", stage, stem.name)
    with stem.with_suffix(f".{stage}.log").open("a") as log:
        result = subprocess.run([CLI, *args, "--json"], stdout=subprocess.PIPE,
                                stderr=log, text=True)
    response = json.loads(result.stdout)
    if result.returncode or not response.get("ok"):
        raise RuntimeError(response.get("error", f"See {stage} log for {stem.name}"))
    receipt.write_text(result.stdout)
    if stage == "discovery":
        for p in response["people"]:
            LOG.info("Person %d | %d observations in [%d, %d)", p["id"],
                     p["observations"], p["first"], p["last"])


def run(row, stage, person=None):
    source, workspace = BASE / row["path"], project(row)
    if hashlib.sha256(source.read_bytes()).hexdigest() != row["sha256"]:
        raise ValueError(f"Source changed for {source}")
    RUNS.mkdir(exist_ok=True)
    if stage == "export":
        # A valid project alone does not constitute motion approval.
        review, = [r for r in rows("reviews.csv") if r["clip"] == workspace.name[:2]]
        if review["decision"] != "accepted" or int(review["person"]) != person:
            raise ValueError("Export requires the reviewed person and an accepted take")
        path = take(row, person)
        refresh_camera(workspace / "flowhmr", path)
        OUTPUTS.mkdir(exist_ok=True)
        for fmt in ("fbx", "bvh"):
            output = OUTPUTS / f"{workspace.name}.{fmt}"
            execute(row, fmt, ["export", path, "--model", "flowhmr", "--result", "initial",
                               "--format", fmt, "--output", output])
            if not output.stat().st_size:
                raise ValueError(f"Empty {fmt} export")
        return
    args = ["reconstruct", source, "--model", "flowhmr", "--project", workspace,
            "--camera", row["camera"], "--no-rife", "--no-correction"]
    if stage == "discovery":
        args += ["--find-only"]
    else:
        data = json.loads(workspace.with_suffix(".discovery.json").read_text())
        actor, = [p for p in data["people"] if p["id"] == person]
        args += fit_options(row, actor)
        if list((workspace / "flowhmr").glob("people/*/*/takes/*/initial_joints.npz")):
            LOG.info("Checking existing take for %s", workspace.name)
            take(row, person)
            return
    execute(row, stage, args)
    if stage == "fit":
        take(row, person)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["discovery", "fit", "export"])
    parser.add_argument("clips", nargs="+", help="IDs for discovery, ID:person for fit/export")
    args = parser.parse_args()
    entries = queue()
    failed = False
    for spec in args.clips:
        key, _, actor = spec.partition(":")
        if key not in entries or (args.stage != "discovery" and not actor.isdigit()):
            parser.error(f"Invalid clip or missing person ID in {spec}")
        try:
            run(entries[key], args.stage, int(actor) if actor else None)
        except (ValueError, OSError, RuntimeError, KeyError) as exc:
            LOG.error("%s %s", spec, exc)
            failed = True
    return int(failed)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s  %(message)s")
    raise SystemExit(main())
