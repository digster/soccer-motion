"""Articulated corrections for contacts visible in the source excerpts."""
import logging

import numpy as np
import torch

from placement import BODY

# Inclusive zero-based frames. Target joint centre heights approximate the
# thickness of the knee, glove, elbow and hip above the supporting surface.
# A sliding knee or a rolling hip is free to move along the turf.
CONTACTS = {
    "17": [(5, 100, 126, .083), (21, 110, 128, .074),
           (7, 98, 112, .092), (7, 120, 132, .092)],
    "18": [(4, 64, 75, .083), (21, 68, 89, .074), (2, 71, 83, .138),
           (8, 64, 86, .095), (7, 79, 92, .095), (10, 93, 97, .04), (8, 90, 99, .095)],
    "19": [(5, 40, 45, .083), (2, 49, 66, .138), (19, 53, 73, .064),
           (4, 72, 83, .083), (20, 75, 79, .074), (21, 75, 79, .074),
           (11, 72, 78, .044)],
    "20": [(7, 0, 3, .10), (8, 7, 9, .10), (7, 14, 16, .10),
           (8, 21, 24, .10), (7, 29, 31, .10), (8, 37, 40, .10),
           (7, 45, 48, .10), (8, 55, 57, .10), (7, 63, 66, .10), (8, 72, 72, .10)],
}


def body_weights(weights):
    # All fingers inherit their wrist's rigid correction. Preserve the
    # captured finger motion instead of inferring an unseen grip on the ball.
    w = weights[:, :22].copy()
    w[:, 20] += weights[:, 22:37].sum(1)
    w[:, 21] += weights[:, 37:].sum(1)
    return w / w.sum(1, keepdims=True)


def transforms(original, updated):
    """Rigid change at each joint, acting on an already posed SMPL-H vertex."""
    rotation = updated[..., :3, :3] @ original[..., :3, :3].swapaxes(-1, -2)
    shift = updated[..., :3, 3] - (rotation @ original[..., :3, 3:4])[..., 0]
    return np.concatenate((rotation, shift[..., None]), axis=-1)


def skin(vertices, weights, changes):
    """Blend the joint deltas, keeping the original per-frame body shape."""
    result = np.empty_like(vertices)
    for i, (frame, motion) in enumerate(zip(vertices, changes)):
        affine = (weights @ motion.reshape(22, 12)).reshape(-1, 3, 4)
        result[i] = np.einsum("vij,vj->vi", affine[..., :3], frame) + affine[..., 3]
    return result


def solve(key, frames, asset, vertices, template, weights, camera, height, K, obs):
    """Fit small rotations and root adjustments in the visible action window.

    Optimize all contact intervals together, with a temporal penalty on changes
    to the original motion. Every trial pose uses forward kinematics with the
    saved rig offsets. No free joint translation is possible except at the root.
    """
    constraints = CONTACTS[key]
    first = max(0, min(x[1] for x in constraints) - 14)
    last = min(len(frames), max(x[2] for x in constraints) + 16)
    span = slice(first, last)
    n = last-first
    parents = asset["parents"]
    original = frames[span, :22].astype(float)
    mat = original[..., :3, :3]
    local = mat.copy()
    local[:, 1:] = mat[:, parents[1:22]].swapaxes(-1, -2) @ mat[:, 1:]
    rest = asset["rest"][:22]
    offsets = rest - rest[parents[:22].clip(0)]

    def tensor(value):
        return torch.as_tensor(value, dtype=torch.float64)

    # Independent image observations constrain lateral placement and depth.
    # Use normalized rays so the same tolerances work across different crops.
    if key == "20":
        # The right leg swings toward screen left from 50 to 55. Inspecting
        # both adjacent strides showed three reversed COCO pairs. Change
        # only the independent knee/ankle targets for this local solve.
        obs = obs.copy()
        for i in (51, 54, 55):
            if obs[i, 10, 0] < obs[i, 11, 0]:
                obs[i, 8:] = obs[i, [9, 8, 11, 10]]
        obs[53, 8:10, 2] = 0  # Both detected knees occupy the same leg.
    rays = tensor((obs[span, :, :2] - K[:2, 2]) / K.diagonal()[:2])
    conf = tensor(np.clip((obs[span, :, 2] - .45) / .4, 0., 1.))
    projection = tensor(camera[span]).transpose(1, 2)
    origin = tensor([0., float(height), 0.])
    base = tensor(original[..., :3, 3])
    before = tensor(mat).transpose(-1, -2)
    local, offsets = tensor(local), tensor(offsets)
    # Evaluate the floor on a spatial sample during optimization. Check the
    # complete surface afterwards, including the heel, fingers and forearm.
    _, ids = np.unique(np.rint(template / .04), axis=0, return_index=True)
    patches = []
    # An anatomical joint is inside the body. Find the actual surrounding
    # surface on this actor rather than assuming a fixed knee or glove radius.
    for joint, lo, hi, _ in constraints:
        region = slice(lo, hi+1)
        radius = {2: .23, 7: .18, 8: .18, 20: .109, 21: .109}.get(joint, .15)
        distance = np.linalg.norm(vertices[region] - frames[region, joint, :3, 3][:, None], axis=2)
        patch = np.flatnonzero((weights[:, joint] > .09) & (np.median(distance, axis=0) < radius))
        if not len(patch):
            raise ValueError("Empty support patch")
        patches.append(patch)
    ids = np.unique(np.concatenate([ids, *patches, np.flatnonzero(weights[:, 20:].sum(1) > .5)]))
    patches = [np.searchsorted(ids, patch) for patch in patches]
    blend = tensor(weights[ids].copy())
    surface = tensor(vertices[span][:, ids])

    # Use unconstrained local axis-angle adjustments except at hinge joints.
    # Both knees bend about X and both elbows about Y in this rig.
    scales = np.full((22, 3), .16)
    scales[[3, 6, 9, 12, 13, 14, 15]] = .065
    scales[[1, 2, 16, 17]] = .26
    scales[[4, 5]] = [.32, 0., 0.]
    scales[[18, 19]] = [0., .25, 0.]
    scales[[7, 8, 20, 21]] = .27
    scales = tensor(scales)
    edge = np.minimum(np.arange(n) if first else n, np.arange(n)[::-1] if last < len(frames) else n)
    edge = np.broadcast_to(edge, (n,))
    envelope = tensor(np.sin(np.clip(edge / 9., 0, 1) * np.pi / 2) ** 2)
    active = tensor(np.clip((edge-4)/8, 0, 1))
    state = torch.zeros((n, 69), dtype=torch.float64, requires_grad=True)

    def pose():
        delta = state * envelope[:, None]
        angles = delta[:, 3:].reshape(n, 22, 3) * scales
        x, y, z = angles.unbind(-1)
        zero = torch.zeros_like(x)
        skew = torch.stack((zero, -z, y, z, zero, -x, -y, x, zero), -1).view(n, 22, 3, 3)
        theta = (angles.square().sum(-1) + 1e-14).sqrt()[..., None, None]
        rotation = (torch.eye(3, dtype=state.dtype) + (theta.sin()/theta)*skew
                    + ((1-theta.cos())/theta.square())*(skew @ skew))
        adjusted = local @ rotation
        points = [base[:, 0] + delta[:, :3] * tensor([.075, .09, .075])]
        rotations = [adjusted[:, 0]]
        for i in range(1, 22):
            parent = parents[i]
            points.append(points[parent] + rotations[parent] @ offsets[i])
            rotations.append(rotations[parent] @ adjusted[:, i])
        return torch.stack(points, 1), torch.stack(rotations, 1), adjusted

    def loss():
        points, orientations, adjusted = pose()
        xyz = (points[:, BODY] - origin) @ projection
        residual = (xyz[..., :2] - rays * xyz[..., 2:]) / .043
        image = 2 * (torch.sqrt(1 + residual.square()) - 1).sum(-1)
        cost = (active[:, None] * conf.square() * image).sum()
        # Smooth the correction rather than the athlete's original impulses.
        cost = cost + state.square().sum() * .42
        cost = cost + 3 * state.diff(dim=0).square().sum() + 24 * state.diff(n=2, dim=0).square().sum()
        if key == "20":
            # Preserve the rapid swing while suppressing the one-frame
            # collapse at 51. Penalize actual ankle acceleration here since
            # smoothing only the correction would preserve that outlier.
            ankles = points[:, 7:9]
            cost = cost + (ankles.diff(n=2, dim=0) / .09).square().sum()
            cost = cost + (conf[:, 8:].square() * image[:, 8:]).sum() * 2
        # Keep the knee within a flexion range, even during the folded pose.
        knees = adjusted[:, 4:6]
        bend = torch.atan2(knees[..., 2, 1], knees[..., 1, 1])
        cost = cost + ((bend - bend.clamp(.015, 2.77)) / .015).square().sum()
        vertical = (orientations @ before)[:, :, 1]
        shift = points[:, :, 1] - (vertical * base).sum(-1)
        y = ((blend @ vertical) * surface).sum(-1) + shift @ blend.T
        cost = cost + (active * (y.amin(1).clamp(max=0.) / .003).square()).sum()
        for (joint, lo, hi, target), patch in zip(constraints, patches):
            region = slice(lo-first, hi-first+1)
            segment = points[region, joint]
            cost = cost + ((segment[:, 1] - target) / .03).square().sum()
            cost = cost + ((y[region][:, patch].amin(1) - .003) / .003).square().sum()
            if joint in (4, 5):
                # A sharply bent mesh can collapse around the joint. Keep
                # the knee pivot above the ground even in that configuration.
                cost = cost + ((segment[:, 1] - .044).clamp(max=0.) / .0012).square().sum()
            # Stabilize planted hands, the extended heel and the push-up knee.
            # In 17 the knee is visibly sliding, so leave its travel free.
            if key == "20":
                cost = cost + (segment.diff(dim=0) / .038).square().sum()
            elif joint in (8, 20, 21) or (key == "19" and joint == 4):
                cost = cost + (segment.diff(dim=0) / .006).square().sum()
                cost = cost + ((segment - segment.mean(0)) / .026).square().sum()
        return cost

    optimizer = torch.optim.LBFGS([state], max_iter=320, line_search_fn="strong_wolfe")

    def closure():
        optimizer.zero_grad()
        value = loss()
        value.backward()
        return value

    start = optimizer.step(closure)
    with torch.no_grad():
        end = loss()
        if not 0 <= end < start:
            raise ValueError("Contact refinement failed to improve the objective")
        logging.info("%s contact loss %.1f -> %.1f", key, start.item(), end.item())
        points, orientation, _ = pose()
        result = frames.copy()
        result[span, :22, :3, :3] = orientation.numpy()
        result[span, :22, :3, 3] = points.numpy()

    # Preserve every finger transform relative to its respective wrist.
    changes = transforms(original, result[span, :22])
    for wrist, fingers in ((20, slice(22, 37)), (21, slice(37, 52))):
        result[span, fingers, :3] = changes[:, wrist, None] @ frames[span, fingers]
    corrected = vertices.copy()
    corrected[span] = skin(vertices[span], weights, changes)
    return result, corrected
