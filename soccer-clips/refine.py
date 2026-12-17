"""Build separate, unaligned projection reviews of the six partial takes."""
import argparse
import hashlib
import json
import logging
from pathlib import Path
import tempfile

import numpy as np
import torch
from scipy.ndimage import gaussian_filter1d

from batch import BASE, CLI, OUTPUTS, queue, rows, take
from contacts import CONTACTS, body_weights, solve
from placement import BODY, inputs, pan, place, project
from render_review import encode, palette

OUT = OUTPUTS / "refined"


def clear_floor(frames, vertices):
    """Lift the entire body only where the final surface penetrates the floor.

    Taper each lift over adjacent frames. Leave positive clearances alone so
    that running flight phases and the keeper's push-off are never snapped down.
    """
    low = vertices[:, :, 1].min(axis=1)
    lift = np.maximum(0., -low)
    lift = np.maximum(lift, gaussian_filter1d(lift, 1.15, mode="nearest"))
    frames[:, :, 1, 3] += lift[:, None]
    vertices[:, :, 1] += lift[:, None]


def contact_metrics(key, joints, surface, weights):
    """Report surface gaps across the full timeline, including release frames."""
    metrics = {}
    for joint, _, _, _ in CONTACTS.get(key, []):
        radius = .245 if joint in (2, 8, 20, 21) else .155
        ids = weights[:, joint] > .09
        patch = surface[:, ids]
        distance = np.linalg.norm(patch - joints[:, joint, None], axis=2)
        gap = np.where(distance < radius, patch[:, :, 1], np.inf).min(1)
        metrics[f"gap_{joint}_m"] = gap
    return metrics


def fit(key, row, person):
    path = take(row, person)
    if hashlib.sha256((BASE / row["path"]).read_bytes()).hexdigest() != row["sha256"]:
        raise ValueError("Source has changed")
    rig = json.loads((path / "initial_mixamo.json").read_text())
    original = np.load(path / rig["frames_file"])
    initial = np.load(path / rig["raw_file"])
    with np.load(path / rig["asset_file"]) as data:
        asset = {name: data[name] for name in ("rest", "parents")}
    with np.load(CLI.parent / "models/body_models/smplh/neutral/model.npz") as model:
        template, faces = model["v_template"], model["f"].astype(np.int32)
        colors = palette(template, faces, model["weights"])
        weights = body_weights(model["weights"])

    obs, boxes, K, first, h = inputs(row, path)
    rotation, stats = pan(row, boxes, K, first)
    raw = original[:, :22, :3, 3]
    delta, camera, height = place(raw, obs, K, rotation, h)
    frames = original.astype(float)
    frames[:, :, :3, 3] += delta[:, None]
    surface = initial + delta[:, None]
    if key in CONTACTS:
        frames, surface = solve(key, frames, asset, surface, template, weights, camera, height, K, obs)
    clear_floor(frames, surface)
    joints = frames[:, :22, :3, 3]
    overlay = project(joints, camera, height, K)
    previous = project(raw, first, h, K)
    target = (boxes[:, :2] + boxes[:, 2:]) / 2
    scale = boxes[:, 3] - boxes[:, 1]

    def drift(vertices, matrices, y):
        points = project(vertices, matrices, y, K)
        center = (points.min(1) + points.max(1)) / 2
        return np.linalg.norm(center-target, axis=1) / scale

    def error(pose):
        return np.median(np.linalg.norm(pose[:, BODY] - obs[:, :, :2], axis=-1), axis=1) / scale

    metrics = dict(initial_error_box_heights=drift(initial, first, h),
                   center_error_box_heights=drift(surface, camera, height),
                   initial_joint_error=error(previous), joint_error=error(overlay),
                   lowest_m=surface[:, :, 1].min(1), initial_pan_px=stats[:, 0],
                   refined_pan_px=stats[:, 1], test_features=stats[:, 2])
    metrics.update(contact_metrics(key, joints, surface, weights))
    if not np.isfinite(frames).all() or not all(np.isfinite(x).all() for x in metrics.values()):
        raise ValueError("Invalid result")
    OUT.mkdir(exist_ok=True)
    stem = Path(row["path"]).stem
    # Stage each complete set of derived files outside the initial results.
    with tempfile.TemporaryDirectory(dir=OUT) as folder:
        work = Path(folder)
        np.savez(work / f"{stem}.npz", frames=frames, camera=camera, height=height, K=K,
                 sha256=row["sha256"], person=person)
        encode(row, surface, faces, colors, joints, boxes, overlay, metrics, work, previous)
        for file in work.iterdir():
            file.replace(OUT / file.name)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    torch.set_num_threads(1)
    available = {r["clip"]: int(r["person"]) for r in rows("reviews.csv") if r["decision"] == "partial"}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clips", nargs="+", choices=available)
    entries = queue()
    for clip in parser.parse_args().clips:
        fit(clip, entries[clip], available[clip])
