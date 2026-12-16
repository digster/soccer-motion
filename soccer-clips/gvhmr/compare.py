"""Show both standard RGB MoCap results synchronized to the original clip."""
from pathlib import Path
import csv
import json
import logging
import subprocess
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter1d

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from preview import APP, palette, render, source_view
sys.path.insert(0, str(APP))
from mocap.mesh_data import reference_vertices

LOG = logging.getLogger("comparison")
COLUMNS = 640
REPLAY = range(38, 74)


def load_take(tool):
    project = ROOT.parent / tool / "stepover" / tool
    settings = json.loads((project / "project.json").read_text())
    kind = settings["pipeline"]["result"]
    mesh = json.loads((project / f"{kind}_mesh.json").read_text())
    with np.load(project / f"{kind}_joints.npz", allow_pickle=False) as data:
        hips = data["joints"][:, 0].copy()
    arrays = np.load(project / mesh["frames_file"], allow_pickle=False)
    with np.load(mesh["asset"], allow_pickle=False) as asset:
        faces = asset["faces"].astype(np.int32).reshape(-1, 3)
        if tool == "gvhmr":
            # RGB MoCap packs the full SMPL-X blend shapes and skinning matrices.
            # Its CPU reference implementation reproduces the viewer surface.
            count = int(asset["vertex_count"])
            packed = asset["packed"]
            vertices = np.stack([reference_vertices(packed, f, count) for f in arrays])
            rest = packed[:count*3].reshape(count, 3).copy()
            weights = packed[-count*55:].reshape(count, 55)
            rest[:, 1] += .135  # Align the jersey markings only.
        else:
            # FlowHMR stores a fully evaluated SMPL-H surface per frame.
            vertices = arrays.copy()
            with np.load(APP / "models/body_models/smplh/neutral/model.npz", allow_pickle=False) as body:
                rest, weights = body["v_template"], body["weights"]
    if len(vertices) != 74 or not np.isfinite(vertices).all() or hips.shape != (74, 3):
        raise ValueError(f"Incomplete take for {tool}")
    colors = palette(rest, faces, weights)
    if tool == "gvhmr":
        # Tint the same shirt pattern for easy model identification.
        shirt = (colors[:, 1] > colors[:, 0]*2) & (colors[:, 0] < 40)
        colors[shirt] = np.where((colors[shirt, 1] > 100)[:, None],
                                 [96, 160, 255], [33, 62, 128])
    # Align each floor once over the full sequence. Relative heights, timing
    # and body proportions remain those predicted by the two pipelines.
    origin = np.array([hips[0, 0], vertices[:, :, 1].min(), hips[0, 2]])
    vertices -= origin
    hips -= origin
    height = vertices[:, :, 1].min(1)
    LOG.info("%s %s | lowest surface at frame 56: %.4f m", tool, kind, height[56])
    return vertices, faces, hips, colors, height


def banner(i, slow, fonts):
    title, body = fonts
    result = Image.new("RGB", (1920, 112), "#0b131f")
    draw = ImageDraw.Draw(result)
    labels = [("Front stepover", "Source video", "#f9fafb"),
              ("GVHMR", "SMPL-X", "#8eb8ff"), ("FlowHMR", "SMPL-H", "#51dcc2")]
    for col, (label, subtitle, tint) in enumerate(labels):
        if col:
            subtitle += "   /   " + ("Angled view" if slow else "Front view")
        x = col*COLUMNS
        if col:
            draw.line((x, 20, x, 86), "#263548", 2)
        draw.text((x+28, 15), label, font=title, fill=tint)
        draw.text((x+29, 60), subtitle, font=body, fill="#b6c6d8")
    draw.text((612, 35), "0.25x  REPLAY" if slow else "1x  ORIGINAL SPEED",
              font=body, fill="#fbd691" if slow else "#b6c6d8", anchor="rt")
    draw.text((1892, 35), f"Frame {i+1:02d} / 74     {i/30:.2f} s", font=body, fill="#d9e4ec", anchor="rt")
    draw.rectangle((0, 107, round((i+1)*1920/74), 111), fill="#4fd4bc")
    return np.asarray(result)[:, :, ::-1]


def main():
    takes = [load_take(tool) for tool in ("gvhmr", "flowhmr")]
    with np.load(ROOT / "stepover/gvhmr/tracking.npz", allow_pickle=False) as tracking:
        boxes = gaussian_filter1d(tracking["boxes"], 2., axis=0, mode="nearest")
    with (ROOT / "floor-clearance.csv").open("w", newline="") as csvfile:
        out = csv.writer(csvfile)
        out.writerow(["source_frame_zero_based", "seconds", "gvhmr_lowest_vertex_m",
                      "flowhmr_lowest_vertex_m"])
        for i in range(74):
            out.writerow([i, f"{i/30:.6f}", *(f"{take[-1][i]:.6f}" for take in takes)])
    fonts = [ImageFont.truetype(f"/System/Library/Fonts/Supplemental/{filename}.ttf", size)
             for filename, size in (("Arial Bold", 33), ("Arial", 23))]
    cap = cv2.VideoCapture(str(ROOT.parent / "clips/05_stepover_front.mp4"))
    work = ROOT / ".work"
    work.mkdir(exist_ok=True)
    tmp = work / "comparison.mp4"
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", "1920x752", "-r", "30", "-i", "pipe:0", "-an", "-c:v", "libx264",
           "-crf", "15", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           "-metadata", "title=Front stepover | GVHMR and FlowHMR",
           "-metadata", "artist=Source by Andreas Maier and P-Seminar 2024/25, Celtis-Gymnasium Schweinfurt",
           "-metadata", "comment=Edited footage, pose comparison and slow replay. CC BY-SA 4.0 https://creativecommons.org/licenses/by-sa/4.0/ https://hubbs.schule/mediathek/finten-im-fussball-koerpertaeuschung-und-uebersteiger", str(tmp)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        replay = []
        for i in range(74):
            ok, frame = cap.read()
            if not ok:
                raise RuntimeError("Source ended early")
            source = source_view(frame, boxes[i])
            # Start from the front. Turn both synthetic cameras for the replay
            # to show the moving foot in depth as the legs overlap in the source.
            for angle in ([0, 25] if i in REPLAY else [0]):
                panels = [source]
                for vertices, faces, hips, colors, _ in takes:
                    panels.append(render(vertices[i], faces, hips[i], colors, scale=357, azimuth=angle))
                row = cv2.resize(np.hstack(panels), (1920, 640), interpolation=cv2.INTER_AREA)
                row[:, [639, 640, 1279, 1280]] = (31, 19, 11)
                packed = np.vstack([row, banner(i, angle != 0, fonts)]).tobytes()
                if angle:
                    replay.append(packed)
                else:
                    encoder.stdin.write(packed)
        # Repeat decoded frames, with no generated intermediate positions.
        for frame in replay:
            for _ in range(4):
                encoder.stdin.write(frame)
        encoder.stdin.close()
        if encoder.wait() or cap.read()[0]:
            raise RuntimeError("Failed to encode the synchronized comparison")
    cap.release()
    tmp.replace(ROOT.parent / "stepover-comparison.mp4")
    LOG.info("Encoded 74 frames plus 36 replay frames at quarter speed")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
    main()
