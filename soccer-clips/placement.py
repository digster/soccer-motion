"""Re-estimate pan rotations and smooth horizontal travel from image evidence."""
import json
import logging

import cv2
import numpy as np
from scipy import sparse
from scipy.spatial.transform import Rotation

from batch import BASE, RUNS

WORK = RUNS / "refinement"
# COCO 5..16 ordered as shoulder, elbow, wrist, hip, knee and ankle pairs.
BODY = [16, 17, 18, 19, 20, 21, 1, 2, 4, 5, 7, 8]


def project(points, camera, height, K):
    """Apply a pinhole camera without any image-plane alignment."""
    xyz = (points - [0, height, 0]) @ camera.transpose(0, 2, 1) @ K.T
    if not np.isfinite(xyz).all() or xyz[..., 2].min() <= .05:
        raise ValueError("Invalid projection")
    return xyz[..., :2] / xyz[..., 2:]


def rotation_fit(start, end, inv):
    """Robust Wahba fit on calibrated rays, rejecting moving foreground features."""
    a, b = (np.column_stack((p, np.ones(len(p)))) @ inv.T for p in (start, end))
    a /= np.linalg.norm(a, axis=1, keepdims=True)
    b /= np.linalg.norm(b, axis=1, keepdims=True)
    keep = np.ones(len(a), bool)
    for _ in range(5):
        u, _, vt = np.linalg.svd(b[keep].T @ a[keep])
        matrix = u @ np.diag([1, 1, np.sign(np.linalg.det(u @ vt))]) @ vt
        distance = np.linalg.norm(a @ matrix.T - b, axis=1)
        keep = distance <= max(inv[0, 0], 2.5 * np.median(distance))
    return matrix


def pan_step(old, new, box, expected, K):
    # Exclude the runner. Seed LK with VGGT to handle big shifts, but allow
    # zero movement on duplicated exposures. Reject inconsistent reverse tracks.
    mask = np.full_like(old, 255)
    l, t, r, b = box.astype(int)
    cv2.rectangle(mask, (l-30, t-30), (r+30, b+30), 0, -1)
    points = cv2.goodFeaturesToTrack(old, 650, .008, 12, mask=mask)
    if points is None:
        raise ValueError("No usable background texture")
    inv = np.linalg.inv(K)
    seed = cv2.perspectiveTransform(points, K @ expected @ inv)
    args = dict(winSize=(25, 25), maxLevel=3, flags=cv2.OPTFLOW_USE_INITIAL_FLOW)
    newpts, ok, _ = cv2.calcOpticalFlowPyrLK(old, new, points, seed, **args)
    back, seen, _ = cv2.calcOpticalFlowPyrLK(new, old, newpts, points.copy(), **args)
    good = ((ok & seen).ravel() == 1) & (np.linalg.norm(back-points, axis=2).ravel() < 1)
    first, last = points[good, 0], newpts[good, 0]
    if len(first) < 40:
        raise ValueError(f"Only {len(first)} consistent background tracks")
    # Every fourth observation is reserved for measuring background slip.
    test = np.arange(len(first)) % 4 == 0
    # Near the crossing, corners on the second runner can dominate the fit.
    # Seed consensus on the training partition only, near the coarse camera
    # motion, then measure parallax on the entire unfiltered validation set.
    predicted = cv2.perspectiveTransform(first[:, None], K @ expected @ inv)[:, 0]
    train = ~test & (np.linalg.norm(predicted-last, axis=1) < 28)
    if train.sum() < 20:
        raise ValueError("Insufficient static background for camera refinement")
    fitted = rotation_fit(first[train], last[train], inv)

    def error(matrix):
        pred = cv2.perspectiveTransform(first[test, None], K @ matrix @ inv)
        return np.median(np.linalg.norm(pred[:, 0] - last[test], axis=1))

    before, after = error(expected), error(fitted)
    return fitted, (before, after, test.sum())


def inputs(row, path):
    key = path_key(row)
    with np.load(WORK / f"{key}-observations.npz") as src, np.load(path / "tracking.npz") as tr:
        xy, boxes = src["points"], tr["boxes"]
        if (str(src["sha256"]) != row["sha256"] or not np.array_equal(src["boxes"], boxes)
                or xy.shape != (len(boxes), 17, 3) or not np.isfinite(xy).all()):
            raise ValueError("Observations do not match this take")
    world = json.loads((path / "flow_world.json").read_text())
    with np.load(path / "flow_camera.npz") as data:
        initial = data["camera_RT_yup"][:, :3, :3] @ np.array(world["scene_basis"]).T
    return xy[:, 5:], boxes, np.array(world["intrinsics"]), initial, world["camera_height"]


def path_key(row):
    return (BASE / row["path"]).stem[:2]


def pan(row, boxes, K, initial):
    # Fixed shots and the two slow keeper cameras retain their original rotations.
    if path_key(row) not in ("07", "20"):
        return initial.copy(), np.zeros((len(boxes), 3))
    camera = initial.copy()
    stats = np.zeros((len(boxes), 3))
    cap = cv2.VideoCapture(str(BASE / row["path"]))
    try:
        for i in range(len(boxes)):
            valid, frame = cap.read()
            if not valid:
                raise ValueError("Missing source frame")
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            if i:
                delta, stats[i] = pan_step(prev, gray, boxes[i-1], initial[i] @ initial[i-1].T, K)
                camera[i] = delta @ camera[i-1]
            prev = gray
    finally:
        cap.release()
    logging.info("%s held-out pan errors (median, p95, max px) %s", path_key(row),
                 np.percentile(stats[1:, :2], [50, 95, 100], axis=0).round(2))
    return camera, stats


def place(joints, obs, K, pan_camera, initial_height):
    """Solve horizontal root travel and one horizon for the entire shot.

    A pixel ray gives two linear equations in world space. Residuals are
    measured perpendicular to the optical axis in estimated metres. This
    avoids giving the near end of a run away from the lens undue influence.
    Two global angles account for a tilted ground plane. Never rescale bones.
    """
    size = len(joints)
    rays = (obs[..., :2] - K[:2, 2]) / K.diagonal()[:2]
    planes = np.broadcast_to(np.eye(3)[:2], (*rays.shape, 3)).copy()
    planes[..., 2] = -rays
    conf = np.clip((obs[..., 2] - .4) / .45, 0., 1.)
    # Weight central joints above wrists/ankles, which can switch during overlap.
    confidence = conf * np.repeat([1., .55, .3, 1., .65, .45], 2)
    if np.sum(confidence > .5) < size * 3:
        raise ValueError("Insufficient reliable 2D poses")

    # Penalize changes to the original stride velocity and acceleration,
    # allowing slow displacement errors to build up or decay across the shot.
    eye = sparse.eye(size)
    prior = sparse.vstack([eye / 2, (eye.tocsr()[1:] - eye.tocsr()[:-1]) / .06,
                           sparse.diags([1, -2, 1], [0, 1, 2], (size-2, size)) / .009])
    penalty = sparse.block_diag([sparse.kron(prior, sparse.eye(2)),
                                 sparse.diags([1/.65, 1/.15, 1/.10])]).tocsr()
    state = np.zeros(2*size + 3)
    for iteration in range(12):
        offset = np.zeros((size, 3))
        offset[:, [0, 2]] = state[:-3].reshape(size, 2)
        height = initial_height + state[-3]
        pitch, roll = state[-2:]
        tilt = Rotation.from_euler("xz", (pitch, roll)).as_matrix()
        camera = pan_camera @ tilt
        points = joints[:, BODY] + offset[:, None] - [0, height, 0]
        normals = planes @ camera[:, None]
        errors = (normals * points[..., None, :]).sum(-1)
        # Huber weights protect against individual bad detections. A wide
        # first iteration lets a take start several metres out of place.
        norms = np.linalg.norm(errors, axis=2)
        weight = confidence / .065 * np.sqrt(np.minimum(1, (.115 if iteration else 5.) /
                                                         np.maximum(norms, 1e-8)))
        A = normals * weight[..., None, None]
        blocks = A[..., [0, 2]].reshape(size, -1, 2)
        local = sparse.bsr_matrix((blocks, np.arange(size), np.arange(size+1)),
                                  shape=(size * blocks.shape[1], 2*size))
        global_cols = [-A[..., 1]]
        for axis in np.eye(2):
            perturbed = Rotation.from_euler("xz", state[-2:] + axis * 1e-6).as_matrix()
            dr = pan_camera @ ((perturbed - tilt) / 1e-6)
            global_cols.append(((planes @ dr[:, None]) * points[..., None, :]).sum(-1)
                               * weight[..., None])
        design = sparse.hstack([local, np.column_stack([x.ravel() for x in global_cols])])
        system = sparse.vstack([design, penalty]).tocsr()
        residual = np.r_[(errors * weight[..., None]).ravel(), penalty @ state]
        delta = sparse.linalg.spsolve(system.T @ system, system.T @ residual)
        if not np.isfinite(delta).all():
            raise ValueError("Singular placement solution")
        if np.max(np.abs(delta)) < 1e-5:
            break
        state -= delta
    if not .05 < height < 5 or np.linalg.norm(state[-2:]) > .45:
        raise ValueError(f"Implausible camera fit {height}, {pitch}, {roll}")
    return offset, camera, height
