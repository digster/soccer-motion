"""Compare native FBX animation to RGB MoCap's committed source joints in Blender."""
from pathlib import Path
import json
import sys

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parent.parent


def check(tool):
    if tool not in {"gvhmr", "flowhmr"}:
        raise ValueError("Specify gvhmr or flowhmr")
    project = ROOT / tool / "stepover" / tool
    result = json.loads((project / "project.json").read_text())["pipeline"]["result"]
    rig = json.loads((project / f"{result}_mixamo.json").read_text())
    path = ROOT / tool / ("stepover-gvhmr.fbx" if tool == "gvhmr" else "stepover.fbx")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 30
    bpy.ops.import_scene.fbx(filepath=str(path), ignore_leaf_bones=True, automatic_bone_orientation=False)
    armature, = [o for o in scene.objects if o.type == "ARMATURE"]
    names = [name.rsplit(":", 1)[-1] for name in rig["names"]]
    assert len(names) == 52 and set(names) == set(armature.pose.bones.keys())
    assert rig["frames"] == 74 and rig["fps"] == 30
    assert tuple(armature.animation_data.action.frame_range) == (1, 74)
    rows = []
    for frame in range(1, 75):
        scene.frame_set(frame)
        rows.append([tuple(armature.matrix_world @ armature.pose.bones[key].head) for key in names])
    # Reference the first 22 body joints. The remaining channels include finger
    # bind-pose conventions that can differ between the BVH and FBX exporters.
    source = np.load(project / rig["joints_file"], allow_pickle=False)
    expected = source[:, :, [0, 2, 1]].copy()
    expected[..., 1] *= -1  # Blender uses a Z-up world.
    actual = np.asarray(rows)[:, :22]
    delta = actual - expected
    print(tool, result, "first root offset", delta[0, 0], "last root offset", delta[-1, 0])
    error = np.linalg.norm(delta - delta[0, 0], axis=-1)
    print("Maximum body joint error after constant origin adjustment (m)", error.max())
    print("Maximum root trajectory error (m)", error[:, 0].max())
    assert np.isfinite(rows).all() and error.max() < 0.001


for key in sys.argv[sys.argv.index("--") + 1:]:
    check(key)
