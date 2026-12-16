"""Run the installed GVHMR network on the stepover features with neutral SMPL-H.

Run with RGB MoCap's shared Python via uv. No app project metadata, model
registrations or upstream source files are changed by this experiment.
"""
from pathlib import Path
import logging
import sys

HERE = Path(__file__).resolve().parent
APP = HERE.parents[1] / "tools/RGBMoCap"
PROJECT = HERE / "stepover/gvhmr"
LOG = logging.getLogger("gvhmr")
sys.path.insert(0, str(APP))

# Activate the pinned runtime before importing any third-party packages.
from tools.source_launch import configure, verify
configure(APP)
verify(APP)
from mocap.runtime_registry import activate
activate(APP, "shared")

import numpy as np
import torch
from mocap import engines, mps_compat
from mocap.models import BY_KEY, ready
from mocap.mixamo_rig import BODY_NAMES, BODY_PARENTS
from mocap.bone_overlay import reference_frame
from mocap.fbx_writer import write as write_fbx

mps_compat.install()
engines.activate("GVHMR")
from hydra import compose, initialize_config_module
import hmr4d.network.gvhmr.relative_transformer  # Register GVHMR's Hydra model.
from hmr4d.model.gvhmr.gvhmr_pl_demo import DemoPL
from hmr4d.model.gvhmr.utils.endecoder import EnDecoder, stats_compose
from hmr4d.utils.geo.hmr_cam import get_bbx_xys_from_xyxy
from pytorch3d.transforms import axis_angle_to_matrix


class NeutralBody(torch.nn.Module):
    """Provide the 22 body joints used by GVHMR's contacts and inverse kinematics."""

    def __init__(self):
        super().__init__()
        with np.load(BY_KEY["smplh"].path, allow_pickle=False) as model:
            parents = model["kintree_table"][0, :22].astype(np.int32)
            template = model["J_regressor"][:22] @ model["v_template"]
        if tuple(parents) != BODY_PARENTS or template.shape != (22, 3):
            raise ValueError("Incompatible body hierarchy")
        self.register_buffer("rest", torch.tensor(template, dtype=torch.float32), persistent=False)

    def get_skeleton(self, betas):
        # SMPL-X shape coefficients are not interchangeable with this AMASS
        # shape basis. Use the supplied mean body at a fixed scale for all frames.
        return self.rest.expand(*betas.shape[:-1], 22, 3)


class StepoverDecoder(EnDecoder):
    """Use GVHMR's own decoder, FK and postprocessing with the neutral body."""

    def __init__(self, stats_name, noise_pose_k):
        torch.nn.Module.__init__(self)
        stats = getattr(stats_compose, stats_name)
        for key in ("mean", "std"):
            self.register_buffer(key, torch.tensor(stats[key], dtype=torch.float32), persistent=False)
        self.noise_pose_k = noise_pose_k
        self.smplx_model = NeutralBody()  # Attribute expected by the inherited FK method.
        self.parents = list(BODY_PARENTS)
        self.register_buffer("parents_tensor", torch.tensor(self.parents), persistent=False)


def inputs():
    with np.load(PROJECT / "tracking.npz", allow_pickle=False) as track:
        boxes = torch.from_numpy(track["boxes"])
        camera = torch.from_numpy(track["K"])
        if len(boxes) != 74 or not track["observed"].all():
            raise ValueError("Expected a complete, 74-frame stepover track")
    n = len(boxes)
    points, features = (torch.load(PROJECT / name, map_location="cpu", weights_only=True)
                        for name in ("gvhmr_keypoints.pt", "features.pt"))
    if points.shape != (n, 17, 3) or features.shape != (n, 1024):
        raise ValueError("The feature cache and video do not agree")
    if not all(torch.isfinite(t).all() for t in (boxes, camera, points, features)):
        raise ValueError("Non-finite input detected")
    # Identical crop and constant-camera conventions to mocap.engines.gvhmr.
    return dict(length=torch.tensor(n), bbx_xys=get_bbx_xys_from_xyxy(boxes, base_enlarge=1.2),
                kp2d=points, K_fullimg=camera.expand(n, 3, 3),
                cam_angvel=torch.tensor([1., 0., 0., 0., 1., 0.]).expand(n, 6), f_imgseq=features)


def export_fbx(target, joints, world, rest):
    # Rotate the rest axes into each bone direction. FBX PreRotation preserves
    # this reference frame while the animation stores every predicted rotation.
    parents = np.array(BODY_PARENTS)
    ends = np.zeros_like(rest)
    ends[[10, 11]] = [0, 0, 0.065]
    ends[15] = [0, 0.135, 0]
    ends[20] = [0.155, 0, 0]
    ends[21] = [-0.155, 0, 0]
    axes = []
    for joint in range(22):
        children = np.flatnonzero(parents == joint)
        delta = rest[children].mean(0) - rest[joint] if len(children) else ends[joint]
        axes.append(reference_frame(delta))
    basis = np.asarray(axes)
    frames = np.tile(np.eye(4), (len(joints), 22, 1, 1))
    frames[:, :, :3, :3] = world
    frames[:, :, :3, 3] = joints
    tip = np.einsum("nji,nj->ni", basis, ends)
    write_fbx(target, BODY_NAMES, parents, rest, basis, basis, tip, frames, 30,
              rig_name="Stepover", expected_bones=22)


@torch.inference_mode()
def main():
    for key in ("yolo", "hmr2", "vitpose", "gvhmr", "smplh"):
        if not ready(BY_KEY[key]):
            raise RuntimeError(f"Import the verified {key} asset with RGB MoCap first")
    if not mps_compat.ACTIVE:
        raise RuntimeError("This run uses the Apple Silicon MPS runtime")
    data = inputs()
    with initialize_config_module(version_base="1.3", config_module="hmr4d.configs"):
        cfg = compose(config_name="demo")
    cfg.pipeline.args.endecoder_opt._target_ = "__main__.StepoverDecoder"
    model = DemoPL(cfg.pipeline)
    weights = torch.load(BY_KEY["gvhmr"].path, map_location="cpu", weights_only=True)["state_dict"]
    model.load_state_dict(weights, strict=True)
    model.eval().to("mps")
    LOG.info("Loaded all %d GVHMR state entries. Running 74 frames on %s", len(weights),
             next(model.parameters()).device)
    pred = model.predict(data, static_cam=True)
    body = pred["smpl_params_global"]
    decoder = model.pipeline.endecoder
    _, _, transforms = decoder.fk_v2(**{k: v[None] for k, v in body.items()}, get_intermediate=True)
    transforms = transforms[0].cpu().numpy()
    joints = transforms[:, :, :3, 3].copy()
    world = transforms[:, :, :3, :3]
    rest = decoder.smplx_model.rest.cpu().numpy().astype(float)
    local = torch.cat([body["global_orient"], body["body_pose"]], dim=1).reshape(-1, 22, 3)
    rotations = axis_angle_to_matrix(local).cpu().numpy()
    if not np.isfinite(transforms).all() or not np.isfinite(rotations).all():
        raise ValueError("Non-finite pose in GVHMR output")
    # Preserve root travel. Place the first hip above the origin and the lowest
    # foot vertex on the floor with one constant offset, not per-frame snapping.
    from smplx.lbs import lbs
    with np.load(BY_KEY["smplh"].path, allow_pickle=False) as model_data:
        def array(name):
            return torch.tensor(model_data[name], dtype=torch.float32)
        all_pose = torch.cat((local.cpu().reshape(74, 66), torch.zeros(74, 90)), dim=1)
        parents = torch.tensor(model_data["kintree_table"][0].astype(np.int32), dtype=torch.long)
        vertices, check = lbs(torch.zeros(74, 16), all_pose, array("v_template"),
                              array("shapedirs"), array("posedirs").reshape(-1, 459).T,
                              array("J_regressor"), parents, array("weights"))
        faces = model_data["f"].astype(np.int32)
    shift = body["transl"].cpu().numpy()[:, None, :]
    vertices = vertices.numpy() + shift
    error = np.max(np.abs(check[:, :22].numpy() + shift - joints))
    LOG.info("Max joint discrepancy between independent FK and skinning %.7f m", error)
    if error > 0.0001:
        raise RuntimeError("Body-model and GVHMR joint transforms disagree")
    offset = np.array([joints[0, 0, 0], vertices[..., 1].min(), joints[0, 0, 2]])
    joints -= offset
    vertices -= offset
    work = HERE / ".work"
    work.mkdir(exist_ok=True, mode=0o700)
    # The licensed mesh remains local and outside the motion-only exports.
    np.savez(work / "surface.npz", v=vertices, f=faces)
    np.savez_compressed(HERE / "stepover-smplh.npz", fps=30, joint_names=BODY_NAMES,
                        parents=BODY_PARENTS, joints_m=joints, local_rotvec=local.cpu().numpy(),
                        world_rotmat=world, camera_intrinsics=data["K_fullimg"][0].numpy(),
                        camera_rotvec=pred["smpl_params_incam"]["global_orient"].cpu().numpy(),
                        camera_trans_m=pred["smpl_params_incam"]["transl"].cpu().numpy())
    LOG.info("Hip travel %s m", (joints[-1, 0] - joints[0, 0]).round(3))
    export_fbx(HERE / "stepover-smplh.fbx", joints, world, rest)
    LOG.info("Saved motion-only FBX and NPZ to %s", HERE)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
    main()
