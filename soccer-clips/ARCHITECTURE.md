# From soccer clips to motion

## Repository boundary

The [collection](README.md) and [analysis queue](analysis-queue.csv) live in `soccer-clips/`. The root [ignore rules](../.gitignore) opt in only this directory, repository configuration, the Makefile, the license and the GitHub overview. The same checkout can coexist with other local projects. Keep new source and tests under `soccer-clips/`. Check `git status --short` when adding top-level files.

- Git holds the 20 MP4 inputs, contact sheet, two annotated reference videos, CSV results, documentation and scripts. These are ordinary Git files. The manifest's SHA-256 hashes cover the exact input bytes.
- `tools/RGBMoCap/` is an independent installation. Its checkout, Python runtimes, registered models and receipts stay local. Provider downloads go in `soccer-clips/flowhmr/model-import/`.
- Generated projects, array caches, logs, FBX/BVH rigs and 3D previews stay local. Store new batch workspaces under `soccer-clips/runs/` and renders under `soccer-clips/outputs/`. Back these up separately if needed.

## Mac reconstruction setup

The portable checks require no RGB MoCap installation. For a **new Apple Silicon checkout** with no existing installation, follow the [macOS prerequisites](https://github.com/toyxyz/toyxyz_RGBMocap/blob/95ae468e908861236e6a5bd6a15869b252429833/docs/MACOS.md) and install the tested revision from the repository root.

```sh
git clone --branch macos_support https://github.com/toyxyz/toyxyz_RGBMocap.git tools/RGBMoCap
git -C tools/RGBMoCap checkout --detach 95ae468e908861236e6a5bd6a15869b252429833
(cd tools/RGBMoCap && ./install.sh)
tools/RGBMoCap/RGBMoCapCLI.sh models list --workflow flowhmr
```

Use RGB MoCap's Model Manager to prepare the FlowHMR checkpoint and configuration, tracking models and [registered body files](flowhmr/README.md). For moving cameras, import `vggt_omega_1b_512.pt` as `flow_vggt`. Check the CLI's `missing_models` list on a dry run before starting inference. The dry run can succeed even when a file is missing.

## Pilot data flow

1. The [manifest](manifest.csv) maps paths to the target, crop, timing, credit and digest. `clips/` and `review/` separate routine shots and tracking challenges. The queue adds camera mode, review order and a frame to inspect. [WORKFLOW.md](WORKFLOW.md) explains how to select the player and mark events.
2. The [FlowHMR launcher](flowhmr/run_stepover.py) operates only on clip 05. RGB MoCap validates imports, tracks the player and fits SMPL-H using Fast SAM features. Its fixed camera bypasses VGGT. The saved track and intrinsics feed the standalone SAM trial. The original MediaPipe trial used the player boxes for cropping.
3. [GVHMR](gvhmr/README.md) fits SMPL-X in its own workspace. [compare.py](gvhmr/compare.py) reads each model's selected take, reconstructs the surfaces and records per-frame clearance relative to each take's minimum. The separate SMPL-H adapter is experimental.
4. [estimate.py](sam3d/estimate.py) runs SAM independently on each image and saves MHR data under `sam3d/.work/`. [landmarks.py](sam3d/landmarks.py) checks reprojection and writes the CSV. [compare_sam.py](sam3d/compare_sam.py) uses the FlowHMR surface only for the comparison display. Its hip-centered view removes travel.

## Verification

Run [make test](../Makefile) from the root of a Git checkout. It uses uv and the Python standard library plus Git, FFmpeg and ffprobe. The launcher tests use temporary files and a simulated CLI. The tests read the recorded Apple Vision counts and CSV results without repeating inference.

`make test-local` also checks the two native projects, rigs, previews including the experimental SMPL-H video, and the SAM mesh cache. It uses RGB MoCap's private Python for NumPy. For FBX joint verification, use the separate [Blender check](gvhmr/README.md#verification-and-comparison). A matching export verifies the transfer of motion between tools, not anatomical accuracy.
