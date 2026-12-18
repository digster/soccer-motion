# Soccer motion analysis

Twenty short, credited soccer clips with FlowHMR motion studies on Apple Silicon. Each input has a fixed crop, 30 fps timing and a target player. The front stepover also compares GVHMR, SAM 3D Body and MediaPipe.

[Browse the contact sheet](../soccer-clips/contact-sheet.jpg) · [Open the collection](../soccer-clips/README.md) · [Read the analysis plan](../soccer-clips/WORKFLOW.md)

Open [Animation feedback](../soccer-clips/feedback/index.html) from a local checkout to review 64 Soccer Sim movements alongside match and training footage. Try the [back-heel](../soccer-clips/feedback/index.html#heel), [pullback](../soccer-clips/feedback/index.html#pullback) or [slide tackle](../soccer-clips/feedback/index.html#slide). The [viewer guide](../soccer-clips/README.md#animation-feedback) explains the film pairings and how to check contact across frames.

The [event table](../soccer-clips/events.csv) and [initial reviews](../soccer-clips/reviews.csv) cover the 19 clips beyond the reference. [Six revised takes](../soccer-clips/refinements.csv) address camera drift and ground contact. [Batch commands](../soccer-clips/ARCHITECTURE.md#reviewing-the-other-19-clips) document how to produce local reviews and approved exports. Generated rigs, per-frame arrays and comparison videos stay on the machine.

The [3D compilation](../soccer-clips/README.md#3d-compilation) pairs these 20 studies with their source film and adds 13 first-pass previews. The local [builder](../soccer-clips/compilation.py) creates chapter markers for all 33 actions.

## Explore the stepover

Start with [clip 05](../soccer-clips/clips/05_stepover_front.mp4). Compare the [player track](../soccer-clips/flowhmr/stepover-tracking.mp4) and [pose preview](../soccer-clips/mediapipe/stepover-pose.mp4). The [floor clearance table](../soccer-clips/gvhmr/floor-clearance.csv) and [SAM landmarks](../soccer-clips/sam3d/stepover-landmarks.csv) use zero-based frame numbers. These estimates support visual review. The footage has no calibrated ground truth.

## Verify a clone

From the repository root, use Git, Make, uv, Python 3.10 or newer and FFmpeg with ffprobe. On a Mac with Homebrew and the Command Line Tools installed, `brew install uv ffmpeg` supplies the additional tools.

```sh
make test
```

This checks all 20 clips against the [manifest](../soccer-clips/manifest.csv), the [19-clip queue](../soccer-clips/analysis-queue.csv), both overlays, the data tables, launcher and Git exclusions. No accounts, GPU or model downloads are required for these checks.

## Reconstruct motion

Follow the [Mac setup and data flow](../soccer-clips/ARCHITECTURE.md). The [FlowHMR](../soccer-clips/flowhmr/README.md), [GVHMR](../soccer-clips/gvhmr/README.md) and [SAM](../soccer-clips/sam3d/README.md) guides describe the completed pilot. Use `make test-local` with its saved workspaces, meshes and exports present.

The original scripts are covered by the [MIT license](../LICENSE). Keep the [footage credits and individual terms](../soccer-clips/README.md#footage-credits) with clips and previews. The license for the scripts does not cover recordings, data, model weights or third-party software.
