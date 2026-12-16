# GVHMR · Front stepover

[Source](../clips/05_stepover_front.mp4) · [FlowHMR results](../flowhmr/README.md) · [Local export paths](../README.md#front-stepover-on-this-mac)

Both standard pipelines reconstructed the same 74 frames at 30 fps locally on an Apple M4 Pro. The motion files contain an animated skeleton. The registered body models stay on this Mac. The ball and cone appear only in the source.

## What to inspect

Watch the player's left foot at **1.87 s** (frame 57 on screen). The source appears to show a planted foot. GVHMR lifts the foot noticeably more than FlowHMR. The [clearance table](floor-clearance.csv) gives 15.2 cm for GVHMR and 4.3 cm for FlowHMR at that instant. Each value measures the lowest mesh point relative to that take's minimum height over the whole clip. These are estimates with different body models. The video provides no calibrated ground truth.

The comparison shows the front view at normal speed, then replays zero-based frames 38–73 at quarter speed with both 3D viewpoints turned by 25°. The source follows the player for readability. Both 3D views track horizontal motion with equal display scale. The grid moves with the camera. A constant origin adjustment preserves vertical travel. The colours are visual aids. There is no generated in-between motion.

## Standard run

The [installed Mac port](https://github.com/toyxyz/toyxyz_RGBMocap/blob/macos_support/docs/models/GVHMR.md) verified GVHMR, HMR2 and ViTPose. RGB MoCap validated `models/smplx/SMPLX_NEUTRAL.npz` from the supplied [SMPL-X v1.1](https://smpl-x.is.tue.mpg.de/) ZIP. The archive is preserved in the shared import folder `../flowhmr/model-import/`. The network received one 1,024-value image feature and 17 keypoints per frame. Optional HTD, FootMR and HandFlow were off. The exported 52-bone rig includes finger channels, but this GVHMR run did not estimate individual finger motion.

The local run log `native-run.log` shows a successful `corrected_initial` run. The local report `stepover/gvhmr/correction_report.json` records zero accepted ground contacts and no root adjustment. Avoid assuming foot locking succeeded just because the correction stage finished.

To repeat the native run from this directory, close RGB MoCap first. The output paths below are separate from the delivered exports.

```sh
app="../../tools/RGBMoCap/RGBMoCapCLI.sh"
"$app" reconstruct "$PWD/../clips/05_stepover_front.mp4" --model gvhmr \
  --camera static --no-htd --no-footmr --no-handflow --correction --project "$PWD/stepover"
"$app" export "$PWD/stepover" --model gvhmr --result corrected_initial --format fbx --output "$PWD/repeat.fbx"
"$app" export "$PWD/stepover" --model gvhmr --result corrected_initial --format bvh --output "$PWD/repeat.bvh"
"$app" preview "$PWD/stepover" --model gvhmr --output "$PWD/repeat.mp4"
```

## Verification and comparison

Blender 5.1 reopened both standard FBX files. All 74 frames had 52 bones, and the maximum positional difference over the 22 main body joints was below 0.01 mm after coordinate conversion and constant origin alignment. This measures export fidelity. Check shoe positions and balance against the source before reusing the motion.

```sh
app="../../tools/RGBMoCap"
"$app/.setup/bootstrap-git/uv" run --offline --no-config --python "$app/runtime/bin/python3.10" \
  --cache-dir "$app/.setup/uv-cache" python -IB compare.py
uv run --no-project python test_results.py -v
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
  --disable-autoexec --python-exit-code 1 --python check_native.py -- gvhmr flowhmr
```

`test_results.py` checks frame counts, timestamps, decoding, rig metadata and numeric BVH channels. The portable `make test` suite checks the floor references. Further tests on a panning camera, a foot hidden behind another player and a longer clip with known landing frames would help evaluate accuracy beyond this steady shot.

## Earlier SMPL-H experiment

Before SMPL-X was available, [run_smplh.py](run_smplh.py) loaded the verified GVHMR network and used a neutral AMASS SMPL-H rest skeleton for its 22-joint contact and inverse kinematics calculations. It ignores the predicted SMPL-X shape coefficients and uses neutral hands. The local preview, 22-joint rig and motion arrays share the `stepover-smplh` filename stem with extensions `.mp4`, `.fbx` and `.npz`. The main comparison uses the standard SMPL-X run above. The [Blender check](check_fbx.py) is for this experiment only.

## Footage credit

[Finten im Fußball – Körpertäuschung und Übersteiger](https://hubbs.schule/mediathek/finten-im-fussball-koerpertaeuschung-und-uebersteiger) by Andreas Maier and P-Seminar 2024/25, Celtis-Gymnasium Schweinfurt. The footage was trimmed, muted, reframed, converted to 30 fps and shown alongside a reconstruction, with a slow replay in the comparison. Edited footage retains [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
