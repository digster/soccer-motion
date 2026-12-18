# Soccer clips for FlowHMR

Start with [05 · Front stepover](clips/05_stepover_front.mp4). It has one player, a steady view and a clear change of direction. For a goalkeeper example, try [17 · Low block](clips/17_keeper_low_block.mp4).

[Animation feedback](feedback/index.html) · [Browse all 20 actions](contact-sheet.jpg) · [Open the clip manifest](manifest.csv) · [Tools and models](TOOLS.md) · [Mac setup and architecture](ARCHITECTURE.md)

Run `make test` from the repository root to check a clone with Git, uv, Python 3.10+, FFmpeg and ffprobe. The two annotated previews and measured tables are included. Model files, workspaces and 3D renders stay local.

The other 19 clips have [104 source action intervals](events.csv) across 1,923 frames. Use the [13 approved initial takes](reviews.csv) and [six revised takes](refinements.csv) for body animation. The [analysis workflow](WORKFLOW.md) explains the decisions and remaining uncertainties. The [queue](analysis-queue.csv) records the original camera and tracking plan. The [batch commands](ARCHITECTURE.md#reviewing-the-other-19-clips) cover local workspaces, synced comparisons and approved exports.

| Folder | Clips | Time | Use |
| --- | ---: | ---: | --- |
| [clips](clips/) | 01–18 | 60.70 s | Main batch for automatic processing |
| [review](review/) | 19–20 | 5.87 s | Check the selected player and inspect the result |

Each MP4 contains one uninterrupted shot, silent H.264 video, square pixels and a constant 30 fps. Each excerpt keeps a fixed image window throughout the shot, so the player's movement across the field remains visible. Some cameras pan. The contact sheet uses tighter framing for readability. Source-rate conversion drops or repeats frames as needed, with no generated in-between poses or intentional speed changes.

## 3D compilation

Open `outputs/soccer-motion.mp4` on the capture machine. The silent 1080p reel runs for 1 minute 42 seconds at 30 fps. Select an MP4 chapter to jump to an action. The left panel follows the player in the source film. The right panel shows the estimated body on a fixed grid. Use the film for the ball and other players.

- Chapters 01–20 include the front stepover, 13 accepted initial takes and all six revised takes.
- Chapters 21–33 show first-pass reconstructions from the [new footage](feedback/footage.csv). Treat these as previews. In 26 the tackler is partly hidden for three frames. Chapters 28 and 33 end early to avoid following the wrong player. The final slide comes from a slow-motion replay.

The [reel builder](compilation.py) embeds source credits and chapter names. The video stays local with the other renders. See [rebuilding the compilation](ARCHITECTURE.md#rebuilding-the-compilation) for the commands.

## Animation feedback

Open [feedback/index.html](feedback/index.html) from the checkout in a current desktop browser. It plays a saved Soccer Sim example for each of 64 animations. The viewer uses local MP4s and runs without a server, models, or a simulator installation. **Original review** opens the corresponding example if the original checkout is at `~/lab/soccer-sim` and this project is at `~/lab/experiments/soccer-motion`.

**New** selects the 10 movements added since the 54-animation review. **Updated** selects the 43 earlier examples whose recordings changed. **All** also includes the 11 unchanged examples. The labels follow the simulation. For example, the new [Step-over](feedback/index.html#step-over) uses the original front stepover video, clip 05.

| Try | What to check |
| --- | --- |
| [Sole on the ball](feedback/index.html#sole-stop) · clip 34 | Compare the stop at F42 and film F22 with the [moving contact](feedback/index.html#sole-on-ball) in clip 52. |
| [Roll under the sole](feedback/index.html#roll) · clip 50 | Watch the sideways rotation under the boot. Compare the direction with the [pullback](feedback/index.html#pullback) in clip 51. |
| [Back-heel](feedback/index.html#heel) · clip 44 | Check the change of direction at F71 against the heel driving the ball behind the support leg at film F33. |
| [Shot](feedback/index.html#shot) · clip 49 | Click F115 and step through F117. The left toe drops from 57 to 5 cm before the shot at F120. |
| [Slide](feedback/index.html#slide) · clip 33 | Compare the lead foot on the win at F57 with film F43. The replay is in slow motion. |
| [Cut](feedback/index.html#cut) · clip 01 | Step through F45–48. Compare the rapid side changes with one continuous plant in the footage. |
| [Planted foot](feedback/index.html#plant-foot) · clip 07 | Open **Animation layers, measurements and source**, pin F46 and select F51. The right ankle shifts 37 cm horizontally as the layer fades. |
| [Keeper down](feedback/index.html#keeper-down) · clip 19 | Compare the hand and knee support during recovery. The far wrist is partly hidden. |

The reviews use 45 distinct clips. **Direct** shows 41 examples of the action. **Partial** shows 23 comparisons where the badge identifies the specific part to judge. For instance, the chest catch starts with the ball already in the gloves. The [curled shot](feedback/index.html#curl) shows the sweep and lift over a wall. A separate technique video covers the bend. External demonstrations need a connection.

[Additional footage](feedback/footage.csv) lists 32 silent excerpts, including a slow-motion slide replay (33). Clips 21–38 and 44–52 are credited to their DVIDS sources. Clips 39–43 are excerpts of [Real Madrid’s goalkeeper training](https://commons.wikimedia.org/wiki/File:Train_like_a_Real_Madrid_goalkeeper!_-_Courtois,_Lunin_%26_Altube.webm), [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). These clips are trimmed, muted and transcoded for inspection at 30 fps. **Footage and credit** links the original and the applicable terms for each selection.

Click a frame number to jump to the start of an observation. **Space** plays or pauses, **← / →** step one 60 fps tick, **Shift** steps ten, and **C** returns to the cue. Each 30 fps film frame spans two ticks. The aligned cue preserves both recordings’ original timing. A held frame marks the end or beginning of a shorter recording. Drag the simulated player to orbit. Use **Full frame** to see the original camera motion. **Copy feedback** includes the example, current frames, evidence and proposed change.

Heights and distances are computed from simulated joint centers. A boot surface can reach the pitch at a different time. The real footage supports visual checks of weight transfer, timing and contact. Camera motion, occlusion and repeated frames limit precision. The film notes on Sole on the ball, Thigh trap, Chest trap, Chip, Glancing header and Chest catch also link to online technique videos. Frame numbers refer only to the local clips.

## Front stepover on this Mac

The [standalone SAM test](sam3d/README.md) estimated 70 landmarks in every frame. The local replay `sam3d/stepover-sam3d.mp4` marks both feet on the source video. [Point coordinates](sam3d/stepover-landmarks.csv)

GVHMR and FlowHMR ran locally with a fixed camera on all 74 frames. The local `stepover-comparison.mp4` includes a quarter-speed replay from a second rendering angle. At 1.87 seconds the player's left foot appears planted. FlowHMR keeps it [closer to the estimated floor](gvhmr/floor-clearance.csv) in this example.

| Run | Local preview | Local motion |
| --- | --- | --- |
| [GVHMR with SMPL-X](gvhmr/README.md) | `gvhmr/stepover-gvhmr.mp4` | `gvhmr/stepover-gvhmr.fbx` and `.bvh` |
| [FlowHMR with SMPL-H](flowhmr/README.md) | `flowhmr/stepover-3d.mp4` | `flowhmr/stepover.fbx` and `.bvh` |

For a separate estimate available now, [watch the MediaPipe preview](mediapipe/stepover-pose.mp4) or [inspect its landmarks and limitations](mediapipe/README.md). It covers the same 74 frames without changing the FlowHMR project.

## Using a separate upstream FlowHMR checkout

With a separate [FlowHMR checkout](https://github.com/flowhmr/flowhmr/blob/main/docs/inference.md) and its V2M environment activated, start at this collection's repository root. Replace the example path with your upstream checkout.

```sh
clips="$PWD/soccer-clips/clips"
cd /path/to/FlowHMR && uv run --no-project --python "$CONDA_PREFIX/bin/python" python run_v2m_demo_generation.py "$clips"
```

Keep camera estimation enabled for this mixed batch. For a separate run on a fixed view such as [12 · Two-foot return](clips/12_two_foot_return.mp4), the CLI also accepts `--static_camera`. The manifest distinguishes fixed views from steady shots with minor drift, handheld shots and pans. These labels are visual estimates.

The [FlowHMR web demo](https://github.com/flowhmr/flowhmr/blob/main/docs/web_demo.md) supports person selection. In clips with teammates, follow the player described in the manifest's `target` column.

- **[19 · Dive and recover](review/19_keeper_dive_recovery.mp4)** — Select the blue goalkeeper. A runner passes behind the net as the keeper goes horizontal. Inspect the landing near 2.03 seconds.
- **[20 · Touchline sprint](review/20_touchline_sprint.mp4)** — Follow the red shirt and white socks through the overlap with a neon-green shirt. Check for an identity switch during the pan.

## Selection and checks

The set covers cone work, feints, stepovers, passing, striking, aerial control, a header, a throw-in, off-ball running and goalkeeping. Some athletes appear in multiple clips. Clips 11–14 come from a football-tennis drill. The ball can leave the picture after contact.

An independent Apple Vision body-pose check found at least one pose in all 1,821 main frames and 175 of 176 review frames. The missing detection was zero-based frame 61 of clip 19. RGB MoCap tracked the blue keeper through that frame and the red runner through the overlap in 20. The tracked boxes were checked against the source independently of the original pose counts.

Each CSV row gives a relative path, player cue, action, camera type, technical details, pose count, credit, license, source window, crop and SHA-256 digest. Preview frame numbers start at zero. Times are seconds, and the nominal source end is exclusive. Source times for the football-tennis clips refer to the Commons file. The output dimensions and top-left offsets define the crop in source pixels.

Run `uv run --no-project python test_clips.py -v` here with FFmpeg and ffprobe on the path to check inventory, digests, frame timing, crop bounds and full decoding. The checks use the Python standard library and do not repeat pose estimation.

## Footage credits

All excerpts were trimmed, muted and re-encoded. The framing was cropped where useful. Preview stills are cropped further. Keep the credits and license links with the clips and their previews.

| Clips | Source and creator | Terms |
| --- | --- | --- |
| 01, 04–06 | [Finten im Fußball – Körpertäuschung und Übersteiger](https://hubbs.schule/mediathek/finten-im-fussball-koerpertaeuschung-und-uebersteiger), Andreas Maier and P-Seminar 2024/25, Celtis-Gymnasium Schweinfurt | These edited clips and corresponding stills retain [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). |
| 02, 03, 08 | [All-Star Soccer Tour](https://www.dvidshub.net/video/1014555/b-roll-us-and-uk-soldiers-participate-armed-forces-entertainment-all-star-soccer-tour), Staff Sgt. Olivia Lauer, U.S. Army V Corps | DVIDS public domain label |
| 07, 16 | [Fußball – Flachpass mit der Innenseite](https://hubbs.schule/mediathek/fussball-flachpass-mit-der-innenseite), P-Seminar Lehrvideos für den Sportunterricht, Rhön-Gymnasium Bad Neustadt an der Saale | HubbS links to [CC BY 3.0 DE](https://creativecommons.org/licenses/by/3.0/de/). The end card names [CC BY 3.0 Unported](https://creativecommons.org/licenses/by/3.0/). The soundtrack is omitted. |
| 09 | [All-Marine Men’s Championship Soccer Team](https://www.dvidshub.net/video/1000781/2026-armed-forces-all-marine-mens-championship-soccer-team-b-roll), Cpl. Joshua Munsen, Marine Corps Base Quantico | DVIDS public domain label |
| 10, 15, 17, 18, 20 | [Soccer during KATUSA Friendship week](https://www.dvidshub.net/video/1011116/soccer-during-katusa-friendship-week-broll), Min Hoh Choi, 2nd Infantry Division/ROK-U.S. Combined Division | DVIDS public domain label |
| 11–14 | [Football Tennis](https://commons.wikimedia.org/wiki/File:Football_Tennis.webm), PK17 Football (PredatorKnuckles17) UK HD | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) |
| 19 | [TLW2026 Soccer Tournament](https://www.dvidshub.net/video/1032101/tlw2026-soccer-tournament), Pfc. Jose Nunez, 25th Infantry Division | DVIDS public domain label |

[DVIDS usage guidance](https://www.dvidshub.net/about/copyright) covers privacy, publicity, trademarks and third-party rights. The appearance of U.S. Department of Defense visual information does not imply or constitute DoD endorsement.
