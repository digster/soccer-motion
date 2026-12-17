"""Create a source, fitted skeleton and 3D review from an unmodified initial take."""
import argparse
import csv
import json
import logging
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter1d

from batch import BASE, OUTPUTS, queue, take
from gvhmr.preview import APP, palette, render

LOG = logging.getLogger("review")
SIDE = 512
LEFT = (193, 240, 60)  # BGR
RIGHT = (57, 172, 255)
EDGES = [((0, 3, 6, 9, 12, 15), (250, 250, 250)),
         ((0, 1, 4, 7, 10), LEFT), ((0, 2, 5, 8, 11), RIGHT),
         ((9, 13, 16, 18, 20), LEFT), ((9, 14, 17, 19, 21), RIGHT)]


def load_motion(path, n):
    """Reject trimmed, non-finite or inconsistent source/world arrays before rendering."""
    mesh = json.loads((path / "initial_mesh.json").read_text())
    vertices = np.load(path / mesh["frames_file"], allow_pickle=False)
    with np.load(mesh["asset"], allow_pickle=False) as asset:
        faces = asset["faces"].astype(np.int32).reshape(-1, 3)
    with np.load(path / "initial_joints.npz", allow_pickle=False) as pose:
        joints = pose["joints"]
        if float(pose["fps"]) != 30 or not np.isfinite(pose["rotations"]).all():
            raise ValueError("Invalid pose or frame rate")
    with np.load(path / "tracking.npz", allow_pickle=False) as tracking:
        boxes, observed = tracking["boxes"], tracking["observed"]
    with np.load(path / "flow_camera.npz", allow_pickle=False) as camera:
        matrices = camera["camera_RT_yup"]
    world = json.loads((path / "flow_world.json").read_text())
    if (joints.shape != (n, 22, 3) or vertices.shape != (n, 6890, 3)
            or boxes.shape != (n, 4) or observed.shape != (n,) or matrices.shape != (n, 4, 4)
            or not all(np.isfinite(a).all() for a in (vertices, joints, boxes, matrices))
            or (boxes[:, 2:] <= boxes[:, :2]).any()):
        raise ValueError(f"Inconsistent take in {path}")
    with np.load(APP / "models/body_models/smplh/neutral/model.npz", allow_pickle=False) as body:
        colors = palette(body["v_template"], faces, body["weights"])
        parts = body["weights"].argmax(1)

    # Use the saved WV orientation and common camera height. Monocular VGGT
    # translation has no metric scale in this scene. Do not add it to the body.
    camera = matrices[:, :3, :3] @ np.asarray(world["scene_basis"]).T
    projection = np.asarray(world["intrinsics"]) @ camera

    def pixels(points):
        xyz = (points - [0, world["camera_height"], 0]) @ projection.transpose(0, 2, 1)
        if not np.isfinite(xyz).all() or xyz[:, :, 2].min() <= 0:
            raise ValueError("Invalid projection or points behind camera")
        return xyz[:, :, :2] / xyz[:, :, 2:]

    # Display the pose with one uniform scale and translation per frame. Log
    # the original projected drift separately so alignment cannot hide it.
    surface = pixels(vertices)
    extent = surface.max(1) - surface.min(1)
    center = surface.min(1) + extent / 2
    target = (boxes[:, :2] + boxes[:, 2:]) / 2
    height = boxes[:, 3] - boxes[:, 1]
    scale = height / extent[:, 1]
    drift = np.linalg.norm(center - target, axis=1) / height
    overlay = (pixels(joints) - center[:, None]) * scale[:, None, None] + target[:, None]

    # Shift the sequence origin once. Horizontal movement relative to the
    # stationary grid and the predicted vertical displacement are preserved.
    origin = np.array([joints[0, 0, 0], vertices[:, :, 1].min(), joints[0, 0, 2]])
    vertices -= origin
    joints -= origin
    metrics = {"observed": observed.astype(int), "center_error_box_heights": drift,
               "overlay_scale": scale, "lowest_m": vertices[:, :, 1].min(1),
               "pelvis_height_m": joints[:, 0, 1]}
    for side, h, k, a, toe in (("left", 1, 4, 7, 10), ("right", 2, 5, 8, 11)):
        foot = vertices[:, np.isin(parts, [a, toe]), 1]
        metrics[f"{side}_foot_min_m"] = foot.min(1)
        upper, lower = joints[:, k] - joints[:, h], joints[:, a] - joints[:, k]
        cosine = (upper * lower).sum(1) / (np.linalg.norm(upper, axis=1) * np.linalg.norm(lower, axis=1))
        metrics[f"{side}_knee_flex_deg"] = np.degrees(np.arccos(cosine.clip(-1, 1)))
        steps = np.diff(joints[:, toe, [0, 2]], axis=0)
        metrics[f"{side}_toe_xz_step_m"] = np.r_[0, np.linalg.norm(steps, axis=1)]
    if not all(np.isfinite(v).all() for v in metrics.values()):
        raise ValueError("Invalid motion metrics")
    return vertices, faces, colors, joints, boxes, overlay, metrics


def panels(frame, box, pose, mesh, original=None):
    """Follow the actor for readability. Preserve aspect ratio on portrait clips."""
    h, w = frame.shape[:2]
    l, t, r, b = box
    span = min(h, int(max(b - t, r - l) * 1.42))
    x = int(np.clip((l + r - span) / 2, 0, w - span)) if span <= w else (w - span) // 2
    y = int(np.clip((t + b - span) / 2, 0, h - span))
    # Add side bars when the player exceeds the available width. The pose
    # uses the same virtual origin as the padded source.
    crop = frame[y:y+span, max(x, 0):x+span]
    if x < 0:
        crop = cv2.copyMakeBorder(crop, 0, 0, -x, span + x - w,
                                  cv2.BORDER_CONSTANT, value=(37, 25, 13))
    source = cv2.resize(crop, (SIDE, SIDE), interpolation=cv2.INTER_CUBIC)
    fitted = cv2.convertScaleAbs(source, alpha=.66)
    if original is not None:
        # Two unaligned projections share one source crop. The old skeleton
        # can legitimately exit the image when the initial trajectory drifts.
        raw = np.rint((original - [x, y]) * SIDE / span).astype(np.int32)
        for chain, _ in EDGES:
            cv2.polylines(source, [raw[list(chain)]], False, (38, 24, 10), 5, cv2.LINE_AA)
            cv2.polylines(source, [raw[list(chain)]], False, (89, 121, 255), 3, cv2.LINE_AA)
    points = np.rint((pose - [x, y]) * SIDE / span).astype(np.int32)
    for chain, color in EDGES:
        path = points[list(chain)]
        cv2.polylines(fitted, [path], False, (39, 27, 13), 7, cv2.LINE_AA)
        cv2.polylines(fitted, [path], False, color, 4, cv2.LINE_AA)
        for pt in path[1:]:
            cv2.circle(fitted, pt, 5, (39, 27, 13), -1, cv2.LINE_AA)
            cv2.circle(fitted, pt, 3, color, -1, cv2.LINE_AA)
    return np.hstack([source, fitted, cv2.resize(mesh, (SIDE, SIDE), interpolation=cv2.INTER_AREA)])


def footer(row, i, slow, fonts, refined=False):
    title, label = fonts
    banner = Image.new("RGB", (3 * SIDE, 100), "#0d1925")
    pen = ImageDraw.Draw(banner)
    for x, heading, caption in [
            (24, row["action"], "Initial projection" if refined else "Source  /  Player crop"),
            (536, "Refined" if refined else "FlowHMR", "Projected pose" if refined else "Box-aligned pose"),
            (1048, "SMPL-H", "Refined  /  3D" if refined else "Angled view  /  Initial take")]:
        pen.text((x, 13), heading, font=title, fill="#f4fafc")
        pen.text((x, 55), caption, font=label, fill="#b7c8d5")
    pen.text((812, 55), "Left", font=label, fill=LEFT[::-1])
    pen.text((882, 55), "Right", font=label, fill=RIGHT[::-1])
    pen.text((1509, 16), "0.25×  REPLAY" if slow else "1×  LIVE SPEED",
             font=label, fill="#ffd08a" if slow else "#55e0c6", anchor="rt")
    pen.text((1509, 55), f"F{i:03}   {i/30:.2f} s", font=label, fill="#f4fafc", anchor="rt")
    pen.rectangle((0, 96, round(3 * SIDE * (i+1) / int(row["frames"])), 99), fill="#52ddbd")
    return np.asarray(banner)[:, :, ::-1]


def review(row, person):
    path = take(row, person)
    encode(row, *load_motion(path, int(row["frames"])))


def encode(row, vertices, faces, colors, joints, boxes, overlay, metrics,
           output=OUTPUTS, original=None):
    """Encode one full-rate pass and one repeated-frame replay, keeping credits."""
    n = int(row["frames"])
    stem = Path(row["path"]).stem
    LOG.info("Reviewing %s", stem)
    refined = original is not None
    boxes = gaussian_filter1d(boxes, 1.6, axis=0, mode="nearest")
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as folder:
        work = Path(folder)
        with (work / "metrics.csv").open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["frame", "seconds", *metrics])
            for i, values in enumerate(zip(*metrics.values())):
                writer.writerow([i, f"{i/30:.6f}", *np.round(values, 6)])
        fonts = [ImageFont.truetype(f"/System/Library/Fonts/Supplemental/Arial{name}.ttf", size)
                 for name, size in ((" Bold", 27), ("", 20))]
        info = " ".join(row[k] for k in ("license", "terms_url", "source_url"))
        cmd = ["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
               "-s", "1536x612", "-r", "30", "-i", "pipe:0", "-an", "-c:v", "libx264",
               "-crf", "16", "-preset", "fast", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
               "-metadata", "title=" + row["action"] + " | FlowHMR",
               "-metadata", "artist=" + row["credit"],
               "-metadata", "comment=Cropped source, fitted pose and quarter-speed replay. " + info,
               str(work / "review.mp4")]
        # Cache the panels on disk once so the replay repeats the very same
        # frames four times without resampling poses or holding two videos in RAM.
        cap = cv2.VideoCapture(str(BASE / row["path"]))
        scale = min(342., 650 / max(1.8, vertices[:, :, 1].max()))
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
            for i in range(n):
                ok, frame = cap.read()
                if not ok:
                    raise ValueError("Source ended early")
                mesh = render(vertices[i], faces, joints[i, 0], colors, scale=scale, azimuth=27)
                strip = panels(frame, boxes[i], overlay[i], mesh, original[i] if refined else None)
                strip.tofile(work / str(i))
                encoder.stdin.write(np.vstack([strip, footer(row, i, False, fonts, refined)]).tobytes())
            if cap.read()[0]:
                raise ValueError("Unexpected extra frames")
            cap.release()
            for i in range(n):
                raw = (work / str(i)).read_bytes() + footer(row, i, True, fonts, refined).tobytes()
                for _ in range(4):
                    encoder.stdin.write(raw)
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("Review encode failed")
        (work / "review.mp4").replace(output / f"{stem}.mp4")
        (work / "metrics.csv").replace(output / f"{stem}.csv")
    LOG.info("%d frames plus replay | median projection drift %.3f box heights",
             n, np.median(metrics["center_error_box_heights"]))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clips", nargs="+", help="Clip ID:person pairs")
    entries = queue()
    for spec in parser.parse_args().clips:
        key, actor = spec.split(":")
        review(entries[key], int(actor))
