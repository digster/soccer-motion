# GVHMR · Front stepover

## SMPL-H experiment

Before SMPL-X was available, [run_smplh.py](run_smplh.py) loaded the verified GVHMR network and used a neutral AMASS SMPL-H rest skeleton for its 22-joint contact and inverse kinematics calculations. It ignores the predicted SMPL-X shape coefficients and uses neutral hands. The local preview, 22-joint rig and motion arrays share the `stepover-smplh` filename stem with extensions `.mp4`, `.fbx` and `.npz`. The [Blender check](check_fbx.py) is for this experiment only.

## Footage credit

[Finten im Fußball – Körpertäuschung und Übersteiger](https://hubbs.schule/mediathek/finten-im-fussball-koerpertaeuschung-und-uebersteiger) by Andreas Maier and P-Seminar 2024/25, Celtis-Gymnasium Schweinfurt. The footage was trimmed, muted, reframed, converted to 30 fps and shown alongside a reconstruction, with a slow replay in the comparison. Edited footage retains [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
