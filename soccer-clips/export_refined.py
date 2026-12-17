"""Export only reviewed refinements, leaving RGB MoCap and the first pass intact."""
import json
import logging
from pathlib import Path
import sys
import tempfile

import numpy as np

from batch import CLI, OUTPUTS, queue, rows, take


def export(row, person, folder):
    """Write the same world-space animation using the installed rig's two binds."""
    from mocap.fbx_writer import write
    from mocap.mixamo_rig import fk, write_bvh

    path = take(row, person)
    rig = json.loads((path / "initial_mixamo.json").read_text())
    stem = Path(row["path"]).stem
    with np.load(folder / f"{stem}.npz") as data:
        frames = data["frames"]
        if (str(data["sha256"]) != row["sha256"] or int(data["person"]) != person
                or frames.shape != (int(row["frames"]), 52, 4, 4) or not np.isfinite(frames).all()):
            raise ValueError(f"Unexpected refinement for {stem}")
    with np.load(path / rig["asset_file"]) as data:
        asset = {k: data[k] for k in ("rest", "ends", "parents", "fbx_rest", "fbx_rest_frames",
                                      "fbx_display_frames", "fbx_tip_local")}
    asset["names"] = rig["names"]
    # FBX takes world transforms directly. Convert the same rotations to
    # parent space for BVH and reconstruct all 52 positions before writing.
    parents = asset["parents"]
    rotation = frames[:, :, :3, :3]
    local = rotation.copy()
    local[:, 1:] = rotation[:, parents[1:]].swapaxes(-1, -2) @ rotation[:, 1:]
    root = frames[:, 0, :3, 3]
    positions, _ = fk(asset, root, local)
    if not np.allclose(positions, frames[:, :, :3, 3], atol=.00001, rtol=0):
        raise ValueError("Rig no longer matches refined transforms")
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        fbx = Path(temp) / f"{stem}.fbx"
        bvh = fbx.with_suffix(".bvh")
        write(fbx, rig["names"], parents, asset["fbx_rest"], asset["fbx_rest_frames"],
              asset["fbx_display_frames"], asset["fbx_tip_local"], frames, rig["fps"])
        write_bvh(bvh, asset, root, local, rig["fps"])
        for file in (fbx, bvh):
            file.replace(folder / file.name)
    logging.info("Exported %s (%d frames)", stem, len(frames))


def main():
    sys.path.insert(0, str(CLI.parent))
    entries = queue()
    partial = {(r["clip"], r["person"]) for r in rows("reviews.csv") if r["decision"] == "partial"}
    for r in rows("refinements.csv"):
        if r["decision"] == "accepted":
            if (r["clip"], r["person"]) not in partial:
                raise ValueError("No matching first-pass track")
            export(entries[r["clip"]], int(r["person"]), OUTPUTS / "refined")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
