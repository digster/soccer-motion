"""Run the original SAM 3D Body estimator on each source frame on Apple Silicon."""
import contextlib
import io
import logging
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
APP = HERE.parents[1] / "tools/RGBMoCap"
WORK = HERE / ".work"
CLIP = HERE.parent / "clips/05_stepover_front.mp4"
TRACK = HERE.parent / "flowhmr/stepover/flowhmr/tracking.npz"
LOG = logging.getLogger("sam3d")
sys.path.insert(0, str(APP))

from tools.source_launch import configure, verify
configure(APP)
verify(APP)
from mocap.runtime_registry import activate
activate(APP, "flow")

import cv2
import numpy as np
import torch
from mocap import flow_backend, mps_compat
from mocap.models import BY_KEY, ready


def estimator():
    """Use the Mac device adapter and local DINOv3 source, without a motion network."""
    for key in ("flow_sam", "flow_sam_config", "flow_mhr"):
        if not ready(BY_KEY[key]):
            raise RuntimeError(f"RGB MoCap has no verified {key} asset")
    if not mps_compat.install():
        raise RuntimeError("Apple GPU unavailable")
    flow_backend.activate()
    from flowhmr.utils.runtime_sam_features import _maybe_convert_backbone_to_fp16
    from sam_3d_body import SAM3DBodyEstimator, load_sam_3d_body
    from sam_3d_body.metadata.mhr70 import mhr_names
    import sam_3d_body
    if "sam-3d-body" not in Path(sam_3d_body.__file__).parts:
        raise RuntimeError("Expected the original SAM 3D Body implementation")
    device = torch.device("cuda")  # RGB MoCap redirects CUDA device requests to MPS.
    model, cfg = load_sam_3d_body(checkpoint_path=str(BY_KEY["flow_sam"].path),
                                  mhr_path=str(BY_KEY["flow_mhr"].path), device=device)
    _maybe_convert_backbone_to_fp16(model, device)
    LOG.info("Original SAM 3D Body, backbone on %s", next(model.backbone.parameters()).device)
    return SAM3DBodyEstimator(sam_3d_body_model=model.eval(), model_cfg=cfg), mhr_names


def main():
    WORK.mkdir(mode=0o700, exist_ok=True)
    with np.load(TRACK, allow_pickle=False) as track:
        boxes, K = track["boxes"].copy(), track["K"].copy()
        if not track["observed"].all() or boxes.shape != (74, 4):
            raise ValueError("The complete single-player stepover track is required")
    cap = cv2.VideoCapture(str(CLIP))
    if not cap.isOpened() or cap.get(cv2.CAP_PROP_FPS) != 30:
        raise ValueError("Expected the 30 fps original video")
    engine, labels = estimator()
    faces = np.asarray(engine.faces, dtype=np.int32).reshape(-1, 3)
    fields = ("pred_keypoints_2d", "pred_keypoints_3d", "pred_vertices", "pred_cam_t",
              "focal_length", "mhr_model_params", "shape_params", "hand_pose_params")
    data = {field: [] for field in fields}
    start = time.monotonic()
    try:
        for frame, box in enumerate(boxes):
            ok, bgr = cap.read()
            if not ok or bgr.shape != (970, 1380, 3):
                raise ValueError(f"Missing or misaligned frame {frame}")
            # Use only this frame, its bounding box and the fixed-camera intrinsics.
            # Full mode applies both hand decoders without temporal interpolation.
            with contextlib.redirect_stdout(io.StringIO()):
                people = engine.process_one_image(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB),
                    bboxes=box[None], cam_int=torch.from_numpy(K.copy())[None],
                    inference_type="full")
            if len(people) != 1:
                raise RuntimeError(f"Expected one player on frame {frame}")
            for key in fields:
                value = np.asarray(people[0][key], dtype=np.float32)
                if not np.isfinite(value).all():
                    raise ValueError(f"Invalid {key} for frame {frame}")
                data[key].append(value.copy())
            if frame == 0:
                LOG.info("Per-frame shapes %s", {k: v[0].shape for k, v in data.items()})
            if frame == 0 or (frame+1) % 10 == 0 or frame+1 == len(boxes):
                LOG.info("Processed %d/%d frames in %.1f s", frame+1, len(boxes), time.monotonic()-start)
        if cap.read()[0]:
            raise ValueError("Video contains more frames than the track")
    finally:
        cap.release()
    arrays = {name: np.stack(items) for name, items in data.items()}
    if arrays["pred_keypoints_3d"].shape != (74, 70, 3) or len(labels) != 70:
        raise ValueError("Unexpected MHR landmark count")
    # Keep the detailed surface cache private and publish it only when complete.
    tmp = WORK / "estimates.tmp.npz"
    np.savez(tmp, **arrays, faces=faces, labels=np.array(labels), K=K, boxes=boxes, fps=30)
    tmp.replace(WORK / "estimates.npz")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    main()
