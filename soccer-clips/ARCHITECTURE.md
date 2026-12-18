# From soccer clips to motion

## Repository boundary

The [collection](README.md) and [analysis queue](analysis-queue.csv) live in `soccer-clips/`. The root [ignore rules](../.gitignore) opt in only this directory, repository configuration, the Makefile, the license and the GitHub overview. The same checkout can coexist with other local projects. Keep new source and tests under `soccer-clips/`. Check `git status --short` when adding top-level files.

- Git holds the original 20 MP4 inputs, 32 additional feedback excerpts, contact sheet, two annotated reference videos, CSV results, documentation and scripts. These are ordinary Git files. The two manifests include SHA-256 hashes of the exact input bytes.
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

## Reviewing the other 19 clips

[batch.py](batch.py) joins the manifest and queue by source path. It verifies the input hash before starting each stage. The local `runs/<stem>/flowhmr/` folder contains a people scene. The discovery receipt next to it points to the person's preview directory, which contains the actual take under `takes/`. Each fit uses a reviewed person ID and preserves the initial result. Split or shortened takes need separate review. RGB MoCap takes an installation lock, so run CLI jobs sequentially with the desktop app closed.

Use the installed runtime from the repository root. The example starts with one clip. Examine the discovered boxes on the footage and select an ID from this run. Person IDs are local to a discovery result.

```sh
app=tools/RGBMoCap
motion_python() {
    "$app/.setup/bootstrap-git/uv" run --offline --no-config --python "$app/runtime/bin/python3.10" \
        --cache-dir "$app/.setup/uv-cache" python -B "$@"
}
motion_python soccer-clips/batch.py discovery 12
# After confirming the near player, use that ID here.
motion_python soccer-clips/batch.py fit 12:1
motion_python soccer-clips/render_review.py 12:1
# Export only after reviewing the new take and recording approval.
motion_python soccer-clips/batch.py export 12:1
```

Each command accepts several IDs. Successful CLI stages keep their receipts and files on rerun. Rendering replaces only the matching derived MP4 and CSV after successful encoding. The export step checks [reviews.csv](reviews.csv) and the selected initial take. At the pinned Mac revision a people-scene camera receipt may precede the two final preview files. When those are the only additions, the batch helper calls RGB MoCap's CPU scene builder and rechecks the export context. It leaves the saved motion untouched.

[render_review.py](render_review.py) reads the body joints, SMPL-H surface, player boxes, camera rotations and shared world placement. It projects each pose with the stored camera and records the image-center error before applying a uniform scale and translation for the middle panel. Only that panel uses box alignment. The right panel uses the [existing surface renderer](gvhmr/preview.py) with an angled, horizontally following camera and a stationary ground grid. Both the metrics and the mesh use a single sequence minimum as the vertical reference. Foot heights use the vertices weighted most strongly to each ankle and toe. The knee angle is flexion from a straight leg. Toe steps are horizontal differences between consecutive modeled positions. These are uncalibrated estimates.

## Verification

Run [make test](../Makefile) from the root of a Git checkout. It uses uv and the Python standard library plus Git, FFmpeg and ffprobe. The launcher tests use temporary files and a simulated CLI. The tests read the recorded Apple Vision counts and CSV results without repeating inference.

`make test-local` also checks the two native projects, rigs, previews including the experimental SMPL-H video, and the SAM mesh cache. It uses RGB MoCap's private Python for NumPy. For FBX joint verification, use the separate [Blender check](gvhmr/README.md#verification-and-comparison). A matching export verifies the transfer of motion between tools, not anatomical accuracy.

`make test-batch` additionally requires all local queue results. It checks camera matrices and sampling, timestamp continuity, credits, per-frame metrics and export decisions. [check_batch_rigs.py](check_batch_rigs.py) loads both formats in headless Blender and checks all 52 bone names, timing and the first 22 body joints over every frame after a single origin translation.

## Revisiting the partial takes

Run `motion_python soccer-clips/observe.py` in the Mac environment described above to estimate independent ViTPose landmarks using the selected player boxes. The observations stay in `runs/refinement/`. [placement.py](placement.py) checks their source hash and track before using them. For the two fast pans, a coarse VGGT prediction seeds bidirectional optical flow outside the actor. A robust rotation fit uses three quarters of the tracked features and reports residuals on the rest. The other four shots keep their original inter-frame camera motion.

A sparse least-squares fit estimates the camera height, two horizon angles shared across each shot and a smooth horizontal correction to player travel. It penalizes rapid changes to the original trajectory and downweights uncertain or outlying landmarks. It leaves body rotations and height unchanged. Run `motion_python soccer-clips/flowhmr/test_placement.py -v` for the background test and a second fit that withholds both ankles. This evaluates image alignment without assuming a calibrated pitch.

Run `motion_python soccer-clips/refine.py 06 07 17 18 19 20` after observation. All derived files go to `outputs/refined/`. [contacts.py](contacts.py) records the reviewed keeper support intervals and solves for changes to local rotations and the pelvis with forward kinematics. Elbows and knees allow changes about their hinge axes. The solver uses the original bone lengths, penalizes sudden changes and checks nearby surface vertices against the floor. The SMPL-H weights blend rigid changes on the original posed surface. Fingers inherit wrist corrections. A final vertical adjustment clears remaining penetrations without pinning airborne frames.

Each NPZ stores the 52 world transforms per frame, camera rotations, height, intrinsics, source hash and person. Each CSV compares projected centers and joints relative to the detected height. The pan columns use pixels on held-out features, with zero features when the pan pass is inactive. The `gap_N_m` columns report the lowest nearby surface for rig joint N. The two source panels show the actual projections, without fitting the skeleton to the box. Run `motion_python soccer-clips/flowhmr/test_refine.py -v` to check drift, contacts, bone offsets and replay timing.

For 20 the contact pass also corrects three reversed observations of the two lower legs using the visible stride. It regularizes ankle acceleration and uses short support windows. The solver does not edit the observation cache. The joint error column still compares against the original detector outputs.

After inspecting the replay and recording a decision in [refinements.csv](refinements.csv), run `motion_python soccer-clips/export_refined.py`. The exporter checks the initial track, source digest and 52 joint positions. It gives the installed FBX writer world transforms and the BVH writer parent-relative rotations from the same array. Both files go beside the new replay. Run `make test-refined` for the initial suite, the camera and contact checks, and a second Blender pass comparing the revised exports against the fitted arrays. This local suite needs the installed ViTPose weights for observation generation and the existing RGB MoCap rig assets for export.

## Rebuilding the compilation

[compilation.py](compilation.py) selects the reference project for 05 and the reviewed people in [reviews.csv](reviews.csv) for the other original studies. For the six accepted corrections it applies the saved joint transforms in `outputs/refined/*.npz` to the original posed surface with [contacts.py](contacts.py). The source crop follows the same framing track as the feedback page. One scale and ground origin per take preserve changes in height.

The extra chapters use [feedback/footage.csv](feedback/footage.csv) and the person IDs in `PREVIEW`. On a new installation, use the `motion_python` function from the batch section above. Run discovery first and compare each selected track with the target description before fitting. Existing receipts are reused. On this machine only the last command is needed to rebuild the movie.

```sh
motion_python soccer-clips/compilation.py --prepare discovery
motion_python soccer-clips/compilation.py --prepare fit
motion_python soccer-clips/compilation.py --workers 4
```

These previews have no export approvals. The tackle in 26 interpolates three missing observations at F43–45. The editor cuts 28 after F65 and 33 after F52. The slide uses a separate `33_slide_leg.preview.json` receipt because its selected player is tracked through only 78 of 120 frames. The full clips remain available for feedback.

The renderer uses the Mac Arial fonts, FFmpeg with libx264, and the local RGB MoCap runtime. Each worker renders one chapter at a time into a temporary directory. The join uses frame counts at 30 Hz and writes creator, source and licence information into the MP4 comment. The builder checks the stream, chapter boundaries and credits before replacing `outputs/soccer-motion.mp4`. The portable tests cover shot selection, cuts and chapter timing.

## Simulator feedback recording

The current snapshot uses Soccer Sim revision `c95329f` and recorder hash `be6013385d530f34`. The source of truth is the committed `docs/animations/moves.js` in the separate checkout. Read it in place. The feedback page stores one reviewed example per movement. `EXAMPLES` in the builder overrides the default first example using the same one-based numbering as the original review links.

[feedback/build.py](feedback/build.py) reads the external review's data assignment as JSON. It pins the recorder hash to keep frame references stable. Rebuild the checked-in snapshot with `motion_python soccer-clips/feedback/build.py ~/lab/soccer-sim` on the original machine, with the tracking outputs present. The script writes only `feedback/recording.js`. One example per movement retains the recorded player, ball, trace and rig. Challenges retain other players too. Smoothed tracking boxes from the studies guide the video crop. For additional comparisons, [feedback/footage.csv](feedback/footage.csv) identifies each source, approximate time offset, credit, checksum and framing keyframes. Each mark stores the zero-based frame, centre X, centre Y and player span in pixels on a 640-wide preview. The builder interpolates these values into source pixels so a crossing player cannot redirect the crop. Playback loads the local MP4s without RGB MoCap or a simulator checkout. The WebGL renderer and recorder decoder in [player.js](feedback/player.js) are adapted from the MIT-licensed Soccer Sim review at revision `af021ae`.

[notes.js](feedback/notes.js) is hand-authored and keyed by the simulator's movement IDs. Each entry names an event and a zero-based simulation frame. Both match types specify a clip ID and a film frame. A partial match also declares the visible part in `focus`. Check the pose at the cue, since a named phase can start before physical contact. For example, `#dive-low` in this page reviews `#dive-low-3` in the original. The notes retain their own frame numbers when the player changes speed. Refreshing the recording requires checking the selected example, event, measurements and all cited frames again.

The library filters read the optional `status` field in each note. Compare movement IDs and the selected clips with the preceding snapshot before rebuilding. Compare decompressed pose and ball channels, lane weights, phases and match events. Indices and generator line numbers can move even when a performance stays identical. Use `New` for an added movement, `Updated` for a changed example and omit the field for an unchanged performance. The film number and direct or partial classification are independent of this comparison. The 54-movement baseline is in the snapshot at `0cd7644`.

[app.js](feedback/app.js) uses one 60 Hz timeline. The film starts at the simulation cue minus twice the film cue. Both sides clamp outside their recorded intervals. Paused seeks land inside the requested video frame. During playback the native decoder runs at the chosen speed, with drift correction. The smoothed crop affects only the view. Joint measurements use the renderer’s world positions before camera projection. Pinning retains those positions, so horizontal distance is the change in X and Z between two samples. It excludes intermediate path length. The table rounds to the nearest centimeter.

Run `make test` to validate the snapshot, frame references, events, layer data and clip credits. For the browser regression, serve `soccer-clips/` on localhost with MP4 byte-range support, open `/feedback/index.html` with Playwright CLI, then run `playwright-cli run-code --filename=soccer-clips/feedback/check-browser.js` from the repository root in the same session. [check-browser.js](feedback/check-browser.js) exercises both mobile and desktop layouts, seeks every citation, checks all paired videos and verifies the Shot and Planted foot measurements. The served page links to the pinned animation code. Direct file access instead links to the original local review through a relative path.
