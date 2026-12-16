"""Render the original SAM estimates and the saved FlowHMR result side by side."""
from functools import lru_cache
import logging
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "gvhmr"))
APP = HERE.parents[1] / "tools/RGBMoCap"
sys.path.insert(0, str(APP))
from mocap.runtime_registry import activate
activate(APP, "flow")

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter1d
import torch
from mocap.models import BY_KEY, ready
from preview import SIZE, paint_surface, source_view
from compare import load_take

LOG = logging.getLogger("sam-preview")
WORK = HERE / ".work"
REPLAY = range(38, 74)


def sam_colors(faces):
    """Mark shirt, sleeves, shorts and boots once in the MHR reference pose."""
    if not ready(BY_KEY["flow_mhr"]):
        raise RuntimeError("The local Momentum Human Rig has not been verified")
    rig = torch.jit.load(str(BY_KEY["flow_mhr"].path), map_location="cpu").eval()
    with torch.inference_mode():
        rest, _ = rig(torch.zeros(1, 45), torch.zeros(1, 204), torch.zeros(1, 72))
    x, y, _ = rest[0].numpy()[faces].mean(axis=1).T  # Reference dimensions in centimetres.
    x = abs(x)
    colors = np.tile([197., 210., 217.], (len(faces), 1))
    top = (y > 96) & (y < 150) & (x < 30)
    colors[top] = [161, 138, 255]
    colors[top & (x < 17) & (np.cos(x * .76) > 0)] = [68, 59, 150]
    colors[top & (x > 26)] = [231, 233, 252]
    colors[(y <= 96) & (y >= 63)] = [47, 58, 100]
    colors[(y >= 63) & (y <= 67)] = [159, 138, 247]
    colors[y < 40] = [229, 240, 241]
    colors[(y > 31) & (y < 35)] = [151, 129, 250]
    colors[y < 9] = [255, 150, 39]
    colors[y < 1.5] = [237, 242, 247]
    return colors


@lru_cache(maxsize=1)
def background():
    # Hip-relative coordinates have no common calibrated ground. Use a neutral
    # background and a faint centre reference instead of suggesting foot contact.
    y, x = np.ogrid[:SIZE, :SIZE]
    glow = np.exp(-((x - 405)**2 + (y - 365)**2)/310000)
    bg = (np.array([45, 28, 15]) + glow[..., None]*[49, 45, 34]).astype(np.uint8)
    for y0 in (175, 385, 595):
        cv2.line(bg, (24, y0), (816, y0), (81, 57, 38), 1, cv2.LINE_AA)
    return bg


def draw_body(surface, tri, colors, angle):
    # Project both meshes at one scale and rotate around each pose's hips.
    a = np.deg2rad(angle)
    toward = np.array([np.sin(a), 0., -np.cos(a)])
    right = np.array([-np.cos(a), 0., -np.sin(a)])
    view = np.stack([right, [0., -1., 0.], toward], axis=1)
    coords = surface @ view * 383.0 + np.array([SIZE/2, 385., 0.])
    if coords[:, :2].min() < 0 or coords[:, :2].max() >= SIZE:
        raise ValueError("The synthetic pose exceeds the preview canvas")
    return paint_surface(background(), surface, tri, colors, toward, coords)


@lru_cache(maxsize=1)
def fonts():
    folder = Path("/System/Library/Fonts/Supplemental")
    return ImageFont.truetype(str(folder/"Arial Bold.ttf"), 32), ImageFont.truetype(str(folder/"Arial.ttf"), 22)


FOOT_COLORS = {"Left": (89, 239, 235), "Right": (255, 174, 55)}


def foot_overlay(frame, landmarks, labels, bounds):
    """Project each ankle, heel and both toe tips before the display crop."""
    image = frame.copy()
    magnification = 640 / min(image.shape[0], (bounds[3] - bounds[1]) * 1.41)
    radius = max(2, round(5 / magnification))
    for side, rgb in FOOT_COLORS.items():
        for part in ("ankle", "heel", "big-toe-tip", "small-toe-tip"):
            index = labels.index(f"{side.lower()}-{part}")
            point = tuple(np.rint(landmarks[index]).astype(int))
            cv2.circle(image, point, radius + 1, (21, 14, 7), -1, cv2.LINE_AA)
            cv2.circle(image, point, radius, rgb[::-1], -1, cv2.LINE_AA)
    return image


def caption(index, slow):
    title, note = fonts()
    band = Image.new("RGB", (1920, 116), "#0a121e")
    text = ImageDraw.Draw(band)
    rows = [("Front stepover", "SAM feet" if slow else "Source video", "#f4f8ff"),
            ("SAM 3D Body", "MHR   /   Independent frames", "#b8a3ff"),
            ("FlowHMR", "SMPL-H   /   Full sequence", "#52e3c3")]
    for i, (label, info, color) in enumerate(rows):
        x = 640*i
        if i:
            text.line((x, 18, x, 93), fill="#29384a", width=2)
        text.text((x+28, 14), label, font=title, fill=color)
        text.text((x+29, 61), info, font=note, fill="#b6c8dc")
    if slow:
        for x, (side, rgb) in zip((149, 241), FOOT_COLORS.items()):
            text.ellipse((x, 69, x+12, 81), fill=rgb)
            text.text((x+21, 61), side, font=note, fill="#f4f8ff")
    text.text((610, 24), "0.25x  REPLAY" if slow else "1x  SPEED",
              font=note, fill="#ffd589" if slow else "#c7d4e2", anchor="rt")
    text.text((610, 65), f"{index+1:02d} / 74     {index/30:.2f} s", font=note, fill="#b6c8dc", anchor="rt")
    text.text((1890, 24), "Angled view" if slow else "Front view", font=note, fill="#c7d4e2", anchor="rt")
    text.rectangle((0, 111, round((index+1)*1920/74), 115), fill="#55ddc4")
    return np.asarray(band)[:, :, ::-1]


def main():
    with np.load(WORK / "estimates.npz", allow_pickle=False) as data:
        tri = data["faces"]
        xy, labels = data["pred_keypoints_2d"], data["labels"].tolist()
        # Camera space has right/down/forward axes. Rotate into the same
        # Y-up, facing -Z frame as the standard FlowHMR reconstruction.
        hips = data["pred_keypoints_3d"][:, 9:11].mean(1)
        sam = (data["pred_vertices"] - hips[:, None, :]) * np.array([-1., -1., 1.])
        boxes = gaussian_filter1d(data["boxes"], 2., axis=0, mode="nearest")
    flow, flow_tri, root, flow_colors, _ = load_take("flowhmr")
    flow -= root[:, None, :]
    colors = sam_colors(tri)
    cap = cv2.VideoCapture(str(HERE.parent / "clips/05_stepover_front.mp4"))
    tmp = WORK / "preview.mp4"
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", "1920x756", "-r", "30", "-i", "pipe:0", "-an", "-c:v", "libx264",
           "-crf", "15", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           "-metadata", "title=Front stepover | SAM 3D Body and FlowHMR",
           "-metadata", "artist=Source by Andreas Maier and P-Seminar 2024/25, Celtis-Gymnasium Schweinfurt",
           "-metadata", "comment=Edited footage, pose comparison and slow replay. CC BY-SA 4.0 https://creativecommons.org/licenses/by-sa/4.0/ https://hubbs.schule/mediathek/finten-im-fussball-koerpertaeuschung-und-uebersteiger", str(tmp)]
    replay = []
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        for i in range(74):
            ok, image = cap.read()
            if not ok:
                raise RuntimeError("Incomplete source video")
            for angle in ([0, 25] if i in REPLAY else [0]):
                view = foot_overlay(image, xy[i], labels, boxes[i]) if angle else image
                source = source_view(view, boxes[i])
                panels = [source, draw_body(sam[i], tri, colors, angle),
                          draw_body(flow[i], flow_tri, flow_colors, angle)]
                row = cv2.resize(np.hstack(panels), (1920, 640), interpolation=cv2.INTER_AREA)
                row[:, [639, 640, 1279, 1280]] = (30, 18, 10)
                packed = np.vstack([row, caption(i, angle != 0)]).tobytes()
                if angle:
                    replay.append(packed)
                else:
                    encoder.stdin.write(packed)
        for frame in replay:
            for _ in range(4):
                encoder.stdin.write(frame)
        encoder.stdin.close()
        if encoder.wait() or cap.read()[0]:
            raise RuntimeError("Unexpected input or FFmpeg failure")
    cap.release()
    tmp.replace(HERE / "stepover-sam3d.mp4")
    LOG.info("Saved 74 source frames and a quarter-speed replay")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
