"""Open the exported FBX in a clean Blender session and check every joint."""
from pathlib import Path
import bpy
import numpy as np

here = Path(__file__).resolve().parent
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 30
bpy.ops.import_scene.fbx(filepath=str(here / "stepover-smplh.fbx"), ignore_leaf_bones=True,
                         automatic_bone_orientation=False)
armature, = [o for o in scene.objects if o.type == "ARMATURE"]
motion = np.load(here / "stepover-smplh.npz", allow_pickle=False)
names = motion["joint_names"].tolist()
assert set(names) == set(armature.pose.bones.keys())
assert tuple(armature.animation_data.action.frame_range) == (1, 74)
actual = []
for frame in range(1, 75):
    scene.frame_set(frame)
    actual.append([tuple(armature.matrix_world @ armature.pose.bones[key].head) for key in names])
# FBX is Y-up. Blender imports into a Z-up world with -Y pointing forward.
expected = motion["joints_m"][:, :, [0, 2, 1]].copy()
expected[..., 1] *= -1
diff = np.linalg.norm(np.asarray(actual) - expected, axis=-1)
print("First hip", actual[0][0], "expected", expected[0, 0])
print("Last hip", actual[-1][0], "expected", expected[-1, 0])
print("Round trip max joint difference (m)", diff.max())
assert np.isfinite(diff).all() and diff.max() < 0.001
