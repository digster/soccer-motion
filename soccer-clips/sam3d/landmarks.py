"""Validate and export the 70 SAM landmarks without smoothing or pose interpolation."""
from pathlib import Path
import csv
import logging
import numpy as np

HERE = Path(__file__).resolve().parent
LOG = logging.getLogger("landmarks")


def coordinates(pose):
    """Express the 3D points in the camera and hip frames, both in metres."""
    xyz = pose["pred_keypoints_3d"]
    xy = pose["pred_keypoints_2d"]
    cam = pose["pred_cam_t"]
    labels = pose["labels"].tolist()
    if xyz.shape != (74, 70, 3) or xy.shape != (74, 70, 2) or cam.shape != (74, 3):
        raise ValueError("Expected 74 frames of MHR70 points and camera translations")
    if len(set(labels)) != 70 or labels[9:11] != ["left-hip", "right-hip"]:
        raise ValueError("Missing or unexpected MHR70 landmark ordering")
    camera = xyz + cam[:, None, :]
    centered = xyz - xyz[:, 9:11].mean(axis=1, keepdims=True)
    if not np.isfinite(camera).all() or camera[:, :, 2].min() <= 0:
        raise ValueError("Invalid camera-space point")

    # This checks the coordinate conversion, not anatomical accuracy. The 2D and
    # 3D estimates came from the same model, so they are not independent evidence.
    projected = camera @ pose["K"].T
    pixels = projected[..., :2] / projected[..., 2:]
    error = np.linalg.norm(pixels - xy, axis=-1).max()
    if not np.isfinite(error) or error > .1:
        raise ValueError(f"Projection disagreement of {error} pixels")
    LOG.info("Max projection difference across %d points was %.6f pixels", xy.shape[0]*xy.shape[1], error)
    return labels, np.concatenate((xy, camera, centered), axis=-1)


def export():
    with np.load(HERE / ".work/estimates.npz", allow_pickle=False) as data:
        labels, points = coordinates(data)
        fps = int(data["fps"])
    temp = HERE / ".work/landmarks.csv"
    with temp.open("w", newline="") as stream:
        rows = csv.writer(stream)
        rows.writerow(["frame", "seconds", "landmark_id", "landmark", "image_x_px", "image_y_px",
                       "camera_x_m", "camera_y_m", "camera_z_m", "hip_x_m", "hip_y_m", "hip_z_m"])
        for frame, items in enumerate(points):
            for index, values in enumerate(items):
                rows.writerow([frame, f"{frame/fps:.6f}", index, labels[index],
                               *(f"{value:.7f}" for value in values)])
    temp.replace(HERE / "stepover-landmarks.csv")
    LOG.info("Exported %d rows at %d fps", len(points)*len(labels), fps)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    export()
