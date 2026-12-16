# Standalone SAM 3D Body · front stepover

[Inspect 5,180 landmark rows](stepover-landmarks.csv) · [Tools guide](../TOOLS.md) · Local comparison video `stepover-sam3d.mp4`

The original [SAM 3D Body DINOv3 estimator](https://github.com/facebookresearch/sam-3d-body) processed all 74 frames of [clip 05](../clips/05_stepover_front.mp4) in 170.1 seconds on the M4 Pro, excluding model loading and rendering. Each frame produced one MHR mesh with 18,439 vertices and 70 landmarks. The Mac runtime ran the neural backbone on MPS.

## What to look for

The left panel shows the video. Purple shows SAM run independently on each frame. Green shows the [existing FlowHMR take](../flowhmr/README.md). The two meshes are centered at the hips at the same scale. This view compares pose and shape. It hides translation and cannot measure ground contact.

The quarter-speed replay starts after the original 2.47 seconds and turns both synthetic views by 25 degrees. On the source, turquoise dots identify the player's left ankle, heel and toe tips. Orange dots show the right foot. At source time 1.87 seconds, the ball overlaps the right shoe. Nearby toe predictions can appear on the ball. Neither reconstruction tracked the ball.

**Use SAM for inspecting poses and FlowHMR for continuous animation.** Across the clip, SAM's estimated left knee-to-ankle distance ranged from 37.2 to 42.9 cm. FlowHMR kept that segment near 39.8 cm with one fitted body. This tests consistency across frames. The two systems use different skeleton definitions, and no measured leg length was available to assess absolute accuracy.

## How this test differs from the previous one

The previous FlowHMR run used accelerated SAM features, with hand features sampled on 20 frames. This test ran the original SAM body and hand decoders on **every** source frame, without pose interpolation. It reused the saved player boxes and camera intrinsics. The motion model only supplied its pre-existing take for the comparison video. It contributed no pose estimates to the standalone SAM result.

The CSV uses zero-based frame indices and landmark IDs. For the original 1380 × 970 video, image coordinates are pixels from the top left. Camera and hip coordinates are estimated metres with right, down and forward as positive axes. Hip coordinates subtract the midpoint of the hips. Reprojecting the 3D points matched the same model's 2D coordinates within 0.001 pixel. This verifies coordinate handling, not anatomical accuracy.

## Repeat locally

From this directory, use the private Python shipped with the installed RGB MoCap environment. The inference step requires MPS and the registered DINOv3 and MHR files. The export, comparison and tests can reuse the existing local cache.

```sh
app="../../tools/RGBMoCap"
run_sam_trial() {
  "$app/.setup/bootstrap-git/uv" run --offline --no-config --python "$app/runtime/bin/python3.10" \
    --cache-dir "$app/.setup/uv-cache" python -B "$@"
}
run_sam_trial estimate.py
run_sam_trial landmarks.py
run_sam_trial compare_sam.py
run_sam_trial test_sam3d.py -v
```

The tests check missing frames, invalid coordinates, landmark ordering, video timing and mesh connectivity. To assess generalization, try a clip with overlapping players and one with a disappearing foot. Compare projected points to manually marked visible heels and toes, keeping occluded frames separate.

## Credit

Original footage by Andreas Maier and P-Seminar 2024/25, Celtis-Gymnasium Schweinfurt, [Finten im Fußball – Körpertäuschung und Übersteiger](https://hubbs.schule/mediathek/finten-im-fussball-koerpertaeuschung-und-uebersteiger). Trimmed, cropped, muted and resampled to 30 fps, with pose visualizations and a slow replay. Edited footage retains [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
