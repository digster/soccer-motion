# Front stepover · MediaPipe trial

[Watch the pose preview](stepover-pose.mp4) · [Download the landmarks](stepover-landmarks.csv) · [Compare the source clip](../clips/05_stepover_front.mp4)

This local test of [Google's Pose Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker) returned 33 landmarks in each of 74 frames. The left panel overlays the main joints on a fixed crop of the source. The right panel rotates the estimated 3D positions by 50° around the hips. Mint marks the player's left side and orange the right. The white ring marks visibility below 0.5.

For the stepover, inspect frames 45–63, especially the crossing near 1.6 seconds. The ball sometimes hides the shoe. A projected toe on the ball cannot establish a touch. The estimates do not recover the player's path across the field, ball position, body surface or joint rotations.

## Reading the CSV

The 2,442 rows are ordered by zero-based frame and landmark ID. Divide the frame index by 30 for time in seconds. The video counter starts at 1. The table uses Google's [landmark names](https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/tasks/python/vision/pose_landmarker.py).

- `image_x_px` and `image_y_px` refer to the original 1380 × 970 clip, measured from the top left. They include the inference crop offset.
- `hip_x_m`, `hip_y_m` and `hip_z_m` are the model's estimated 3D coordinates in metres relative to the midpoint of the hips. These estimates have no scene calibration.
- `presence` and `visibility` are model scores. Visibility does not measure positional accuracy.

## Trial settings and limitations

MediaPipe 1.4.0 ran locally in video mode for one player, using the [Heavy float16 model, version 1](https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/1/pose_landmarker_heavy.task) in a separate uv environment. Each test used the original frames with timestamps rounded to milliseconds. Both the full image and a player crop yielded poses in all frames.

The saved trial uses the RGB MoCap tracking boxes from the local `../flowhmr/stepover/flowhmr/tracking.npz`. Each square window is centered on the actor, sized to 1.6 times the longer box edge, capped at 970 pixels and shifted inside the frame. Across both ankles, heels and foot tips, the crop reduced visibility scores below 0.5 from 14 to 1 out of 444. The remaining low score belongs to the left heel at frame 32. No missing poses were filled. Run `uv run --no-project python test_clips.py -v` from the parent directory to check the CSV and preview timing.

## Options for mesh reconstruction

[FlowHMR](https://github.com/flowhmr/flowhmr/blob/main/docs/inference.md) consumes learned features from the body and both hand decoders. The installed extractor concatenates them into 3,072 values per frame. MediaPipe coordinates cannot replace these features. Fast SAM uses the same weights. [Meta requires access for both published SAM 3D Body variants](https://github.com/facebookresearch/sam-3d-body/blob/main/INSTALL.md).

The [GVHMR workflow](https://github.com/toyxyz/toyxyz_RGBMocap/blob/macos_support/docs/models/GVHMR.md) uses HMR2, ViTPose, GVHMR and [SMPL-X v1.1 Neutral](https://smpl-x.is.tue.mpg.de/) for body reconstruction. Both [GVHMR](../gvhmr/README.md) and [FlowHMR](../flowhmr/README.md) subsequently ran on this clip. [Compare their outputs](../gvhmr/README.md#what-to-inspect).

## Credit

Source footage by Andreas Maier and P-Seminar 2024/25, Celtis-Gymnasium Schweinfurt, [Finten im Fußball – Körpertäuschung und Übersteiger](https://hubbs.schule/mediathek/finten-im-fussball-koerpertaeuschung-und-uebersteiger). The excerpt was trimmed, cropped, muted and converted to 30 fps. This preview adds a tighter crop, tracking annotations and a second view of the estimated skeleton. The edited footage retains [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
