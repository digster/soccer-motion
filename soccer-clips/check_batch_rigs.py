"""In headless Blender, reimport each approved animation and check every body frame."""
from pathlib import Path
import json
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch import OUTPUTS, queue, rows, take


def verify(path, rig, expected):
    # Reset only the disposable scene of this background process between files.
    if not bpy.app.background:
        raise RuntimeError("Run this check in a new background Blender process")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 30
    if path.suffix == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(path), ignore_leaf_bones=True,
                                 automatic_bone_orientation=False)
    else:
        bpy.ops.import_anim.bvh(filepath=str(path), axis_forward="-Z", axis_up="Y",
                                frame_start=1, use_fps_scale=True)
    armature, = [o for o in scene.objects if o.type == "ARMATURE"]
    names = [name.rsplit(":", 1)[-1] for name in rig["names"]]
    assert len(names) == 52 and set(names) == set(armature.pose.bones.keys()), path
    frames = rig["frames"]
    assert rig["fps"] == 30 and expected.shape == (frames, 22, 3)
    assert np.allclose(armature.animation_data.action.frame_range, (1, frames), atol=.001), path
    positions = []
    for frame in range(1, frames + 1):
        scene.frame_set(frame)
        positions.append([tuple(armature.matrix_world @ armature.pose.bones[name].head)
                          for name in names[:22]])
    # Retain root travel. Only one constant origin offset may differ between
    # file conventions. The finger bind poses are outside the 22 body joints.
    delta = np.asarray(positions) - expected
    error = np.linalg.norm(delta - delta[0, 0], axis=-1).max()
    print(f"CHECK {path.name}  {frames} frames  52 bones  max body error {error*1000:.5f} mm")
    assert np.isfinite(delta).all() and error < .001, (path, error)


entries = queue()
requested = set(sys.argv[sys.argv.index("--") + 1:]) if "--" in sys.argv else set()
refined = "--refined" in requested
requested.discard("--refined")
folder = OUTPUTS / "refined" if refined else OUTPUTS
checked = set()
for review in rows("refinements.csv" if refined else "reviews.csv"):
    key = review["clip"]
    if review["decision"] != "accepted" or (requested and key not in requested):
        continue
    row = entries[key]
    project = take(row, int(review["person"]))
    rig = json.loads((project / "initial_mixamo.json").read_text())
    stem = Path(row["path"]).stem
    if refined:
        with np.load(folder / f"{stem}.npz") as data:
            expected = data["frames"][:, :22, :3, 3]
    else:
        expected = np.load(project / rig["joints_file"], allow_pickle=False)
    expected = expected[:, :, [0, 2, 1]]
    expected[:, :, 1] *= -1  # Y up to Blender Z up.
    assert rig["frames"] == int(row["frames"])
    for suffix in (".fbx", ".bvh"):
        verify(folder / (stem + suffix), rig, expected)
    checked.add(key)
assert checked and (not requested or checked == requested)
