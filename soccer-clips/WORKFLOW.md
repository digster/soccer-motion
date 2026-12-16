# How to analyze the remaining 19 soccer clips

Use **FlowHMR for continuous player motion** and **the original video for ball events**. Start with the [rear stepover](clips/06_stepover_rear.mp4). Keep [05](clips/05_stepover_front.mp4) as the reference. The [analysis queue](analysis-queue.csv) gives the target, camera mode, first frame to inspect and a specific check for each clip.

## Run order on this Mac

| Order | IDs | Decision before continuing |
| --- | --- | --- |
| Fixed-camera pilot | 06, 12, 14 | Watch the rear-view foot crossing, right-to-left return and header landing. Resolve any leg swap, sliding plant or lost airborne phase before processing similar actions. |
| Other stable views | 04, 01, 11, 13, 16 | Review the cut, raised leg or turn against the footage. |
| Moving-camera pilot | 10, 07 | Check camera compensation using the stationary ball before the kick and field markings through the pan. |
| Other moving views | 02, 03, 08, 09, 15, 17, 18 | Check the player and background separately. Review the throw and keeper actions for wrist, knee and ground contact. |
| Manual review | 19, 20 | Confirm the keeper through frame 61 and the runner through the overlap respectively. Use static for 19 and moving for 20. Only reconstruct a continuous, verified track. |

**Readiness on December 16, 2026.** RGB MoCap dry runs found all player discovery dependencies. Nine static runs have their models. The ten moving runs need [Meta's VGGT-Omega](https://huggingface.co/facebook/VGGT-Omega) file `vggt_omega_1b_512.pt` imported as `flow_vggt`. The provider requires account access and acceptance of its terms. Until then, review player tracks and mark visible events on these clips. Keep field travel and speed unreported. These checks did not run new reconstructions.

## For each clip

1. **Verify the track.** Run RGB MoCap person discovery (`--find-only`). Match the selected ID to the [manifest](manifest.csv) cue at the start, action and end. Watch through every overlap. Repair or split a switched track before fitting. A pose somewhere in each frame is insufficient.
2. **Mark events on the source.** Record preparation, plant or takeoff, action and recovery as applicable. Use zero-based frames and seconds at 30 fps. The queue's `seek_frame` is a viewing aid. For a ball event, follow the ball separately and record the narrowest defensible frame interval, body part and visibility. Mark hidden events unknown. Resampling can repeat or omit exposures.
3. **Fit one take.** Use the verified person with `--find-person --person ID`, Fast SAM, SMPL-H, `--no-rife --no-correction` and a separate project per clip. Use `--camera static` or `--camera moving --camera-interval 0 --vggt-opt` as queued. Preserve the initial take. Review any contact corrections separately, especially during hops, dives and kneeling.
4. **Review at full and quarter speed.** Compare the footage with the pose overlay and an angled 3D view that preserves root travel. Check sides, joint flips, plant sliding, airborne phases and recovery. Use visible frames for relative joint angles and event timing. Avoid absolute field distances or ball speeds without calibration.
5. **Save the decision.** Keep a synced MP4, raw motion arrays and an event table with frame range, phase, limb, visibility and notes. Mark each take **accepted**, **partial** with usable ranges, or **retry** with the issue. Export animation to FBX/BVH only for approved motion and check timing in Blender. Retain [footage credits](README.md#footage-credits).

## When a second model adds value

On [05](gvhmr/README.md), FlowHMR's mesh stayed closer to the apparent plant than GVHMR's at frame 56. [Standalone SAM](sam3d/README.md) showed useful heel and toe detail, but its estimated left shin length varied from 37.2 to 42.9 cm. This single comparison supports a starting choice without establishing absolute accuracy.

- Use cropped MediaPipe for a quick visibility check if the tracked limb is hard to see. Inspect selected visible frames with standalone SAM for heel, toe or wrist detail. Neither tool establishes hidden ball contact.
- Try GVHMR on a **fixed view** if a verified FlowHMR track still gives implausible body motion. Compare the same event with the source. Keep the better-supported take or mark the event unresolved.

## How the camera choices were made

For non-panning shots, tracked peripheral features against frame zero every third frame and on the last frame. OpenCV optical flow and a robust partial affine fit estimated the largest shift of five image points at a 640-pixel long edge. The queue reports that screen-space estimate in pixels. The three pans have blank shifts because a shared first-frame background cannot be assumed.

The static group stayed within 1.55 px, similar to the stepover's 1.58 px. Even the two nominally steady shots 02 and 03 reached 13.44 and 6.18 px. These are screening measurements for this collection. They do not establish a universal threshold or a calibrated camera trajectory.
