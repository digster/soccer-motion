# Soccer motion capture tools

The **front stepover** went through three different 3D reconstruction paths. They used the same 74 frames and player. [See the clip](clips/05_stepover_front.mp4) or [compare the motion models](gvhmr/README.md#what-to-inspect).

## From footage to motion

| Tool | What it did here |
| --- | --- |
| FFmpeg and ffprobe | Trimmed the footage, encoded the previews and checked every video's frame timing and format. |
| [Apple Vision](https://developer.apple.com/documentation/vision/detecting-human-body-poses-in-images) | Screened the collection for frames where it could find a human pose. |
| [YOLOv8x](https://huggingface.co/Ultralytics/YOLOv8) and [OSNet](https://github.com/KaiyangZhou/deep-person-reid) | YOLO found the player. OSNet helped group sightings of the same person during discovery. |
| [MediaPipe Pose Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker) | Estimated 33 landmarks, including toes and heels. The [trial](mediapipe/README.md) is useful for quick footwork checks. |
| [SAM 3D Body](https://github.com/facebookresearch/sam-3d-body) and [DINOv3](https://github.com/facebookresearch/dinov3) | DINOv3 extracts visual features. SAM estimates the person's 3D shape and pose from a single frame. |
| [Fast SAM 3D Body](https://github.com/yangtiming/Fast-SAM-3D-Body) | Sped up feature extraction inside FlowHMR. Body features were computed every frame and hand features on 20 frames with interpolation. |
| [FlowHMR](https://github.com/flowhmr/flowhmr) | Used the sequence of SAM body and hand features to estimate [motion across the whole shot](flowhmr/README.md). |
| [ViTPose](https://github.com/ViTAE-Transformer/ViTPose) and [HMR2](https://github.com/shubham-goel/4D-Humans) | ViTPose located 17 joints in each image. HMR2 extracted visual features of the player for GVHMR. |
| [GVHMR](https://github.com/zju3dv/GVHMR) | Combined those two inputs over time to estimate body motion and the player's [path through the scene](gvhmr/README.md). |

## The three body models

A body model turns pose and shape parameters into a skeleton and a surface mesh.

| Model | Where it appears |
| --- | --- |
| [MHR, Momentum Human Rig](https://github.com/facebookresearch/MHR) | Meta's body model for SAM 3D Body. The standalone test reads its mesh and 70 landmarks. |
| [SMPL-H](https://mano.is.tue.mpg.de/) | The body and hand model used for FlowHMR. We used the neutral version distributed for AMASS. |
| [SMPL-X](https://smpl-x.is.tue.mpg.de/) | The body, hand and face model used in standard GVHMR. Our GVHMR run estimated body motion without a separate finger or facial pass. |

## Running and checking the results

| Tool | What it did here |
| --- | --- |
| [RGB MoCap](https://github.com/toyxyz/toyxyz_RGBMocap/blob/macos_support/docs/MACOS.md) | Managed the Mac installation, model files, tracking, reconstruction and animation exports. |
| Python and uv | Ran the scripts and kept different model environments separate. |
| PyTorch and MPS | Ran neural networks on the Apple GPU. MPS is Apple's Metal Performance Shaders backend. Some operations ran on the CPU. |
| NumPy and SciPy | Stored joint coordinates, transformed rotations and smoothed the preview's camera framing. |
| OpenCV and Pillow | Read frames, drew the visual comparisons and added labels. |
| [Blender](https://www.blender.org/) | Reopened both FBX files and verified that exported joint motion matched the saved results. |

**Reading the files** — MP4 is for watching. FBX and BVH hold animated skeletons. CSV gives a table of coordinates, and NPZ stores arrays for analysis. A body model alone does not track the ball or prove when a foot made contact.
