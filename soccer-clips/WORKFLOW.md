# How to analyze the 19 queued soccer clips

[Source events](events.csv) · [Take reviews](reviews.csv) · [Batch commands and output checks](ARCHITECTURE.md#reviewing-the-other-19-clips)

## Reading the results

`events.csv` records inclusive zero-based frame ranges and the corresponding first and last frame timestamps. Each source frame belongs to one phase. Limb names use the player's left and right. Direction in the picture is labeled separately. Visibility describes the evidence for the event. In particular, a visible leg swing can coincide with an unknown ball contact.

`reviews.csv` records the selected track, motion decision, usable frame ranges and limits. Acceptance covers the body action for animation review. It does not certify a measured field trajectory, a particular contact surface or a biomechanical result. A partial take has a narrower use. Only accepted takes get standalone rig exports. The initial arrays and the replay are retained for every fitted take.

Local videos in `outputs/` show the cropped source, a box-aligned skeleton (teal left, orange right) and an angled SMPL-H surface. Each complete 30 fps clip plays once at full speed, then again at quarter speed. The counter always shows the original frame. The CSV beside the video reports drift **before** display alignment as the distance between the projected mesh center and detection center divided by the detected height.

## Results of the first pass

All 19 selected players have a detection in every frame. The passes, cuts, volley, jump and throw are among the 13 takes accepted for body animation. Six takes have limited use.

| Clips | What to keep | Limitation |
| --- | --- | --- |
| 06, 07, 20 | Early stepover, reception and pass, or running cadence | Projection drifts as the player recedes or the camera pans. The red runner remains selected through the overlap in 20. |
| 17, 18 | Set, arm gestures and selected recovery frames | The knee drops late in 17 and floats above the modeled floor in 18. |
| 19 | Dive, roll and late return to standing | Ground placement drifts and the hand path is uncertain during the push up. |

The independent SAM pass covered 29 frames. In 13 the right ankle rises above the left on both the cushion and volley. In 15 both wrists are above the nose at frame 89. In 19 a separate GVHMR fit used the same 103 tracking boxes. At frame 61 the keeper is lying on his side. The pelvis-to-head vector is 79° from vertical in FlowHMR and 70° in GVHMR. The FlowHMR pose is closer to horizontal, but its projected center is still 1.38 box heights from the detected center.

## Second pass on the six partial clips

The [refinement decisions](refinements.csv) apply to separate animations in `outputs/refined/`. All six passed review for body motion. Use the [reproduction steps](ARCHITECTURE.md#revisiting-the-partial-takes) to rebuild them. The original six remain partial in the first-pass table.

The coral skeleton is the original camera projection. The teal and orange skeleton uses the refined motion. Both use the same source crop, with no independent image alignment. The error statistic is the 95th percentile of the projected center discrepancy as a percentage of the detected player's height. A smaller error indicates a closer match on screen. Depth and speed remain uncertain.

The camera solve reduced drift during the run away from the camera in 06 and through the pans in 07 and 20. In 20 the red player's right leg swings forward through frames 51–55. Adjacent source frames disambiguate reversed knee and ankle labels on 51, 54 and 55. The frame 53 knee points were too close together to use.

The keeper pass uses visible support intervals. The right knee in 17 slides during the block, with up to 2.6 cm of modeled clearance remaining near frame 106. In 18 the left knee settles over frames 64–75, then lifts as the foot comes under the keeper. In 19 the right hip lands and the left knee supports the recovery. The push-up at 72–81 has the largest remaining projection error and the far wrist is partly obscured at 86–90. Check the target character's contact frames after retargeting.

## Method

Use **FlowHMR for continuous player motion** and **the original video for ball events**. Start with the [rear stepover](clips/06_stepover_rear.mp4). Keep [05](clips/05_stepover_front.mp4) as the reference. The [analysis queue](analysis-queue.csv) gives the target, camera mode, first frame to inspect and a specific check for each clip.

## Run order on this Mac

| Order | IDs | Decision before continuing |
| --- | --- | --- |
| Fixed-camera pilot | 06, 12, 14 | Watch the rear-view foot crossing, right-to-left return and header landing. Resolve any leg swap, sliding plant or lost airborne phase before processing similar actions. |
| Other stable views | 04, 01, 11, 13, 16 | Review the cut, raised leg or turn against the footage. |
| Moving-camera pilot | 10, 07 | Check camera compensation using the stationary ball before the kick and field markings through the pan. |
| Other moving views | 02, 03, 08, 09, 15, 17, 18 | Check the player and background separately. Review the throw and keeper actions for wrist, knee and ground contact. |
| Manual review | 19, 20 | Confirm the keeper through frame 61 and the runner through the overlap respectively. Use static for 19 and moving for 20. Only reconstruct a continuous, verified track. |

The queue's `missing_model` column records the planning inventory. This Mac now has [VGGT-Omega](https://huggingface.co/facebook/VGGT-Omega) registered as `flow_vggt`. Nine runs use a static camera and ten use a moving camera. On clip 10, automatic sampling attempted all 82 frames and was stopped after eight minutes. An interval of five sampled 18 frames including the last. The body still uses all 82 frames. With this setting the maximum apparent shift of a patch on the stationary ball over frames 0–23 fell from about 14.4 pixels to 2.0 pixels after compensating for rotation. Fast pans such as 07 can still drift. Avoid absolute field travel and speed estimates.

## For each clip

1. **Verify the track.** Run RGB MoCap person discovery (`--find-only`). Match the selected ID to the [manifest](manifest.csv) cue at the start, action and end. Watch through every overlap. Repair or split a switched track before fitting. A pose somewhere in each frame is insufficient.
2. **Mark events on the source.** Record preparation, plant or takeoff, action and recovery as applicable. Use zero-based frames and seconds at 30 fps. The queue's `seek_frame` is a viewing aid. For a ball event, follow the ball separately and record the narrowest defensible frame interval, body part and visibility. Mark hidden events unknown. Resampling can repeat or omit exposures.
3. **Fit one take.** Use the verified person with `--find-person --person ID`, Fast SAM, SMPL-H, `--no-rife --no-correction` and a separate project per clip. Use `--camera static` or `--camera moving --camera-interval 5 --vggt-opt` as appropriate. Preserve the initial take. Review any contact corrections separately, especially during hops, dives and kneeling.
4. **Review at full and quarter speed.** Compare the footage with the pose overlay and an angled 3D view that preserves root travel. Check sides, joint flips, plant sliding, airborne phases and recovery. Use visible frames for relative joint angles and event timing. Avoid absolute field distances or ball speeds without calibration.
5. **Save the decision.** Keep a synced MP4, raw motion arrays and an event table with frame range, phase, limb, visibility and notes. Mark each take **accepted**, **partial** with usable ranges, or **retry** with the issue. Export animation to FBX/BVH only for approved motion and check timing in Blender. Retain [footage credits](README.md#footage-credits).

## When a second model adds value

On [05](gvhmr/README.md), FlowHMR's mesh stayed closer to the apparent plant than GVHMR's at frame 56. [Standalone SAM](sam3d/README.md) showed useful heel and toe detail, but its estimated left shin length varied from 37.2 to 42.9 cm. This single comparison supports a starting choice without establishing absolute accuracy.

- Use cropped MediaPipe for a quick visibility check if the tracked limb is hard to see. Inspect selected visible frames with standalone SAM for heel, toe or wrist detail. Neither tool establishes hidden ball contact.
- Try GVHMR on a **fixed view** if a verified FlowHMR track still gives implausible body motion. Compare the same event with the source. Keep the better-supported take or mark the event unresolved.

## How the camera choices were made

For non-panning shots, tracked peripheral features against frame zero every third frame and on the last frame. OpenCV optical flow and a robust partial affine fit estimated the largest shift of five image points at a 640-pixel long edge. The queue reports that screen-space estimate in pixels. The three pans have blank shifts because a shared first-frame background cannot be assumed.

The static group stayed within 1.55 px, similar to the stepover's 1.58 px. Even the two nominally steady shots 02 and 03 reached 13.44 and 6.18 px. These are screening measurements for this collection. They do not establish a universal threshold or a calibrated camera trajectory.
