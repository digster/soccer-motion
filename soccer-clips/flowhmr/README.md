# Front stepover on Apple Silicon

[Watch the 2D player track](stepover-tracking.mp4) · [Original clip](../clips/05_stepover_front.mp4) · [Mac setup](../ARCHITECTURE.md#mac-reconstruction-setup)

The completed pilot produced local files `stepover-3d.mp4`, `stepover.fbx` and `stepover.bvh`. [Compare the results with GVHMR](../gvhmr/README.md#what-to-inspect).

FlowHMR processed all 74 frames at 30 fps with a fixed camera, SAM 3D Body DINOv3 and neutral AMASS SMPL-H. The installed Mac workflow used Fast SAM for body features on every frame and sampled hand features on 20 frames with interpolation. It integrated 20 steps using the full sequence. The selected result is `initial`.

## Rebuild or repeat the run

The pilot Mac has all required static-camera files. On a fresh installation, use your own accounts to review the terms and obtain access. Create a local `model-import/` folder here and put the files inside, keeping their original names. The launcher needs no credentials. Check the variant carefully. The ViT-H release uses the same filenames and has different model and configuration hashes.

| Provider | Files |
| --- | --- |
| [Meta SAM 3D Body on Hugging Face](https://huggingface.co/facebook/sam-3d-body-dinov3) | Download [model.ckpt](https://huggingface.co/facebook/sam-3d-body-dinov3/blob/11aaa346c7204874a1cbafe3d39a979080b2c55a/model.ckpt), [model_config.yaml](https://huggingface.co/facebook/sam-3d-body-dinov3/blob/11aaa346c7204874a1cbafe3d39a979080b2c55a/model_config.yaml) and [mhr_model.pt](https://huggingface.co/facebook/sam-3d-body-dinov3/blob/11aaa346c7204874a1cbafe3d39a979080b2c55a/assets/mhr_model.pt) from the linked revision. Use the **Download** button on each file page. |
| [MANO](https://mano.is.tue.mpg.de/) · **Already installed** | For a fresh install, choose **Extended SMPL+H** used in AMASS. Leave [smplh.tar.xz](https://download.is.tue.mpg.de/download.php?domain=mano&resume=1&sfile=smplh.tar.xz) intact. If already extracted, you can supply `smplh/neutral/model.npz` instead. |

Double-click [Run Stepover.command](Run%20Stepover.command) in Finder. The launcher checks for files already imported, validates new files with RGB MoCap and runs the fixed-camera project. If a download is rejected, check its version and make sure it finished. Close RGB MoCap before running the command so the CLI can acquire its project lock.

On success, look here for `stepover.fbx` and `stepover-3d.mp4`. The launcher keeps existing exports. Move them aside before regenerating. Original downloads remain in the import folder.

## What was verified on this Mac

- Installed the [experimental RGB MoCap macOS port](https://github.com/toyxyz/toyxyz_RGBMocap/blob/macos_support/docs/MACOS.md) at revision `95ae468e908861236e6a5bd6a15869b252429833` under `tools/RGBMoCap/`. All six runtime checks passed. The installer uses private uv-managed Python environments. The installed app includes the [FlowHMR workflow](https://github.com/toyxyz/toyxyz_RGBMocap/blob/macos_support/docs/models/FLOWHMR.md).
- The model manager verified the FlowHMR checkpoint, configuration, metadata, YOLOv8x and OSNet. The detector came from [Ultralytics](https://huggingface.co/Ultralytics/YOLOv8/blob/main/yolov8x.pt) after the default download reached its quota.
- A separate PyTorch 2.7.1 test loaded all 304 motion-network state entries and ran one synthetic 74-frame forward pass on the M4 Pro GPU. The result contained only finite values. This checks the network in isolation. It does not measure pose quality on the clip.
- Person discovery found one player. Preparation saved the boxes in `stepover/flowhmr/tracking.npz` and camera matrices in `stepover/flowhmr/flow_camera.npz`. The pilot logs stay with the local workspace. Blender reopened the exported FBX and verified all 74 frames against the saved body joints.
- The launcher writes the FBX and MP4. The separate BVH was created with `../../tools/RGBMoCap/RGBMoCapCLI.sh export "$PWD/stepover" --model flowhmr --format bvh --output "$PWD/stepover.bvh"` from this folder.

For a read-only check, run these commands from this folder.

```sh
../../tools/RGBMoCap/RGBMoCapCLI.sh reconstruct "$PWD/../clips/05_stepover_front.mp4" \
  --model flowhmr --camera static --project "$PWD/stepover" --dry-run --json
uv run --no-project python test_stepover.py -v
```

## Footage credit

[Finten im Fußball – Körpertäuschung und Übersteiger](https://hubbs.schule/mediathek/finten-im-fussball-koerpertaeuschung-und-uebersteiger) by Andreas Maier and P-Seminar 2024/25, Celtis-Gymnasium Schweinfurt. Clip 05 was trimmed, cropped, muted and converted to 30 fps. The tracking preview adds player boxes and a label. Both retain [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
