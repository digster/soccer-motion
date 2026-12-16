"""Render a synchronized view of the real clip and the posed SMPL-H surface."""
import logging
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter1d

ROOT = Path(__file__).resolve().parent
APP = ROOT.parents[1] / "tools/RGBMoCap"
SIZE = 840
SCALE = 391.0
LOG = logging.getLogger("preview")


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def palette(template, faces, weights):
    """Assign consistent kit colours in the rest pose so markings follow the body."""
    x, y, z = template[faces].mean(1).T
    x = np.abs(x)
    part = weights[faces].mean(1).argmax(1)
    rgb = np.tile([191., 206., 216.], (len(faces), 1))
    torso = ((y > -0.19) & (y < 0.286) & (x < 0.316)) & (part != 15)
    rgb[torso] = [25, 197, 172]
    rgb[torso & (x < 0.169) & (np.cos(x * 76) > 0)] = [20, 67, 88]
    rgb[torso & (x >= 0.267)] = [222, 251, 245]
    rgb[(y > -0.54) & (y <= -0.19)] = [42, 69, 98]
    rgb[(y > -0.54) & (y <= -0.505)] = [32, 193, 168]
    rgb[y < -0.758] = [233, 242, 240]
    rgb[(y < -0.81) & (y > -0.85)] = [20, 189, 165]
    rgb[(y < -1.071) | np.isin(part, [10, 11])] = [255, 150, 39]
    rgb[y < -1.148] = [221, 235, 249]
    return rgb


def source_view(image, bounds):
    # The actual inference used the uncropped clip. This view follows the player
    # only for legibility and keeps the ball and surrounding grass in the frame.
    x1, y1, x2, y2 = bounds
    h = min(image.shape[0], round(1.41 * (y2 - y1)))
    x = int(np.clip(round((x1 + x2 - h) / 2), 0, image.shape[1] - h))
    y = int(np.clip(round((y1 + y2 - h) / 2 + 0.037 * h), 0, image.shape[0] - h))
    return cv2.resize(image[y:y+h, x:x+h], (SIZE, SIZE), interpolation=cv2.INTER_CUBIC)


def render(vertices, faces, hips, rgb, scale=SCALE, azimuth=-21):
    # An orthographic, slightly elevated three-quarter view follows horizontal
    # travel while keeping a fixed height, metric scale and stationary floor.
    yaw, tilt = np.deg2rad([azimuth, 11])
    toward = np.array([np.sin(yaw)*np.cos(tilt), np.sin(tilt), -np.cos(yaw)*np.cos(tilt)])
    right = np.array([-np.cos(yaw), 0, -np.sin(yaw)])
    down = -np.cross(toward, right)
    view = np.stack([right, down, toward], axis=1)
    center = hips * [1., 0., 1.]

    def project(points):
        return ((points - center) @ view) * scale + np.array([SIZE/2, 748., 0.])

    # Colour and light in RGB, convert to BGR once per raster pass for OpenCV.
    yy, xx = np.ogrid[:SIZE, :SIZE]
    glow = np.exp(-((xx - SIZE*.47)**2 + (yy - SIZE*.43)**2) / 310000)
    bg = np.array([19, 30, 46]) + glow[..., None] * [27, 41, 48]
    bg = np.ascontiguousarray(bg[:, :, ::-1].astype(np.uint8))
    grid = np.zeros((SIZE, SIZE), np.uint8)
    for t in np.arange(-14, 10.01, 0.5):
        corners = project(np.array([[t, 0, -16], [t, 0, 12], [-18, 0, t], [18, 0, t]]))
        a, b, c, d = np.rint(corners[:, :2]).astype(np.int32)
        cv2.line(grid, a, b, 255, 1, cv2.LINE_AA)
        cv2.line(grid, c, d, 255, 1, cv2.LINE_AA)
    bg = np.clip(bg + ((grid * np.clip((yy - 245)/440, 0, 1)) / 15)[:, :, None], 0, 255).astype(np.uint8)

    # Project the moving body onto the floor and soften the shadow. Foot height
    # is taken from the unadjusted result; no foot planting is applied.
    flat = vertices.copy()
    flat[:, 0] -= 0.57 * flat[:, 1]
    flat[:, 2] += 0.70 * flat[:, 1]
    flat[:, 1] = 0
    shadow = np.zeros_like(grid)
    cv2.fillConvexPoly(shadow, cv2.convexHull(np.rint(project(flat)[:, :2]).astype(np.int32)), 105)
    shadow = cv2.GaussianBlur(shadow, (0, 0), 19)
    bg = (bg * (1 - shadow[:, :, None]/255)).astype(np.uint8)
    return paint_surface(bg, vertices, faces, rgb, toward, project(vertices))


def paint_surface(bg, vertices, faces, rgb, toward, coords):
    """Shade a projected mesh, independent of camera placement and floor assumptions."""
    canvas = cv2.resize(bg, (2*SIZE, 2*SIZE), interpolation=cv2.INTER_LINEAR)
    tri = vertices[faces]
    normals = unit(np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0]))
    facing = normals @ toward
    key = np.maximum(0, normals @ unit(np.array([.55, .84, -.62])))
    fill = np.maximum(0, normals @ unit(np.array([-.94, .34, -.28])))
    light = .34 + .65*key + .26*fill
    rim = (1-np.clip(facing, 0, 1))**3
    shade = np.clip(rgb*light[:, None] + rim[:, None]*[21, 53, 62], 0, 255)
    colors = shade[:, ::-1].round().astype(np.uint8).tolist()
    triangles = np.rint(2 * coords[:, :2]).astype(np.int32)[faces]
    depth = coords[:, 2][faces].mean(1)
    for face in np.flatnonzero(facing > 0)[np.argsort(depth[facing > 0])]:
        cv2.fillConvexPoly(canvas, triangles[face], colors[face])
    return cv2.resize(canvas, (SIZE, SIZE), interpolation=cv2.INTER_AREA)


def footer(frame, count):
    bar = Image.new("RGB", (SIZE*2, 120), "#0c151f")
    pen = ImageDraw.Draw(bar)
    fonts = "/System/Library/Fonts/Supplemental/Arial"
    title = ImageFont.truetype(fonts + " Bold.ttf", 31)
    body = ImageFont.truetype(fonts + ".ttf", 22)
    for left, label, note in [(34, "Front stepover", "Source video  /  Player crop"),
                              (SIZE+34, "GVHMR", "Neutral SMPL-H  /  22 body joints")]:
        pen.text((left, 20), label, font=title, fill="#f5fbff")
        pen.text((left, 65), note, font=body, fill="#aabfce")
    pen.text((2*SIZE-36, 21), f"{frame/30:.2f} s", font=title, fill="#54e3c7", anchor="rt")
    pen.text((2*SIZE-36, 69), f"Frame {frame+1:02d} of {count}", font=body, fill="#aabfce", anchor="rt")
    pen.rectangle((0, 115, round(2*SIZE*(frame+1)/count), 119), fill="#46d6bc")
    return np.asarray(bar)[:, :, ::-1]


def main():
    with np.load(ROOT/".work/surface.npz", allow_pickle=False) as surface:
        vertices, faces = surface["v"], surface["f"]
    with np.load(ROOT/"stepover-smplh.npz", allow_pickle=False) as motion:
        joints = motion["joints_m"]
    with np.load(ROOT/"stepover/gvhmr/tracking.npz", allow_pickle=False) as tracking:
        boxes = gaussian_filter1d(tracking["boxes"], 2.0, axis=0, mode="nearest")
    with np.load(APP/"models/body_models/smplh/neutral/model.npz", allow_pickle=False) as model:
        rgb = palette(model["v_template"], faces, model["weights"])
    n = len(boxes)
    if len(vertices) != n or len(joints) != n or n != 74:
        raise ValueError("Motion, surface and source lengths must agree")
    cap = cv2.VideoCapture(str(ROOT.parent/"clips/05_stepover_front.mp4"))
    output = ROOT/"stepover-smplh.mp4"
    stage = ROOT/".work/preview.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", "1680x960", "-r", "30", "-i", "pipe:0", "-an", "-c:v", "libx264",
           "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           "-metadata", "title=Front stepover | GVHMR and neutral SMPL-H",
           "-metadata", "artist=Source video by Andreas Maier and P-Seminar 2024/25, Celtis-Gymnasium Schweinfurt",
           "-metadata", "comment=Source excerpt trimmed, cropped, muted and shown beside a motion estimate. CC BY-SA 4.0 https://creativecommons.org/licenses/by-sa/4.0/ https://hubbs.schule/mediathek/finten-im-fussball-koerpertaeuschung-und-uebersteiger", str(stage)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        for index in range(n):
            ok, image = cap.read()
            if not ok:
                raise ValueError("Truncated source video")
            frame = np.hstack([source_view(image, boxes[index]),
                               render(vertices[index], faces, joints[index, 0], rgb)])
            encoder.stdin.write(np.vstack([frame, footer(index, n)]).tobytes())
        encoder.stdin.close()
        if encoder.wait() or cap.read()[0]:
            raise RuntimeError("Incomplete video encode")
    cap.release()
    stage.replace(output)
    LOG.info("Encoded %d frames to %s", n, output)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
    main()
