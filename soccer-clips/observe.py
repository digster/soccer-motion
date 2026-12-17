"""Obtain independent COCO joint observations on the six selected tracks."""
import logging
import sys

from batch import CLI, RUNS, queue, rows, take


def main():
    # Load the installed Mac compatibility layer before importing the model.
    # RGB MoCap changes the working directory on activation, so use absolute paths.
    app = CLI.parent
    sys.path.insert(0, str(app))
    from tools.source_launch import configure, verify
    configure(app)
    verify(app)
    from mocap import engines, mps_compat
    from mocap.gvhmr_preprocess import configure_precision
    from mocap.inference_data import streamed_features
    import numpy as np
    import torch

    if not mps_compat.install():
        raise RuntimeError("Apple GPU unavailable")
    engines.activate("GVHMR")
    configure_precision()
    from hmr4d.utils.geo.hmr_cam import get_bbx_xys_from_xyxy
    from hmr4d.utils.preproc.vitpose import VitPoseExtractor

    model = VitPoseExtractor(tqdm_leave=False)
    entries = queue()
    output = RUNS / "refinement"
    output.mkdir(exist_ok=True)
    for r in rows("reviews.csv"):
        if r["decision"] != "partial":
            continue
        key = r["clip"]
        path = take(entries[key], int(r["person"]))
        logging.info("Estimating 2D joints for %s", key)
        with np.load(path / "tracking.npz") as data:
            boxes = data["boxes"]
        crops = get_bbx_xys_from_xyxy(torch.from_numpy(boxes), base_enlarge=1.2)
        points = streamed_features(path, crops, model.extract, batch=8).numpy()
        if points.shape != (len(boxes), 17, 3) or not np.isfinite(points).all():
            raise ValueError(f"Incomplete joint observations for {key}")
        np.savez(output / f"{key}-observations.npz", points=points, boxes=boxes,
                 sha256=entries[key]["sha256"])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
