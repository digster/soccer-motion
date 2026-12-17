"""Build the local 1080p, 30 Hz motion reel from selected FlowHMR surfaces."""
import argparse
import hashlib
import json
import logging
from pathlib import Path
import subprocess
import tempfile

from batch import BASE, CLI, OUTPUTS, execute, project, queue, rows, run, take

LOG = logging.getLogger("compilation")
# Person IDs were checked against the source. The last player disappears into
# the tackle. Only use the first continuous take, never splice in another ID.
PREVIEW = {"21": 3, "22": 1, "23": 1, "24": 3, "25": 1, "26": 1, "27": 1,
           "28": 1, "29": 2, "30": 1, "31": 2, "32": 3, "33": 1}
SIDE = 840
SIZE = (1920, 1080)


def studies():
    entries = queue()
    approved = {r["clip"]: r for r in rows("reviews.csv")}
    refined = {r["clip"] for r in rows("refinements.csv") if r["decision"] == "accepted"}
    shots = {}
    for row in rows("manifest.csv") + rows("feedback/footage.csv"):
        key = Path(row["path"]).stem[:2]
        if key == "05":
            stage, person = "Reference", 1
        elif key in PREVIEW:
            stage, person = "Preview", PREVIEW[key]
            row["camera"] = "static" if key in {"21", "29", "30", "31", "32"} else "moving"
        elif key in approved:
            row = entries[key]
            if key not in refined and approved[key]["decision"] != "accepted":
                raise ValueError(f"Unreviewed original {key}")
            stage = "Refined" if key in refined else "Original"
            person = int(approved[key]["person"])
        else:
            continue  # Supplemental feedback footage has no associated 3D study.
        shots[key] = dict(row, stage=stage, person=person)
    return shots


def chapters(shots, lengths):
    # Boundary times use frame counts, not rounded duration strings.
    start = 0
    for key, row in shots.items():
        count = lengths[key]
        if not 0 < count <= int(row["frames"]):
            raise ValueError(f"Frame range outside clip {key}")
        end = start + count
        yield start, end, f"{key}  {row['action']}  ·  {row['stage']}"
        start = end


def prepare(shots, stage):
    """Keep the additional preview jobs separate from the reviewed export queue."""
    for key in PREVIEW:
        row = shots[key]
        if stage == "discovery" or key != "33":
            run(row, stage, row["person"])
            continue
        # The slide track covers the approach and contact only. It cannot
        # pass the full-length take check or qualify for a batch export.
        src = BASE / row["path"]
        if hashlib.sha256(src.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("Slide footage changed")
        execute(row, "preview", ["reconstruct", src, "--model", "flowhmr", "--project",
                                 project(row), "--camera", "moving", "--no-rife",
                                 "--no-correction", "--find-person", "--person",
                                 str(row["person"]), "--fast-sam", "--camera-interval", "5",
                                 "--vggt-opt"])


def motion(key, row):
    """Recover the reviewed surface, including the six saved contact passes."""
    import numpy as np
    from gvhmr.preview import palette
    if key == "05":
        folder = BASE / "flowhmr/stepover/flowhmr"
    elif key == "33":
        receipt = json.loads(project(row).with_suffix(".preview.json").read_text())
        folder = next(path for path in map(Path, receipt["takes"])
                      if json.loads((path / "project.json").read_text())["person_frames"][0] == 0)
    else:
        folder = take(row, row["person"])
    state = json.loads((folder / "project.json").read_text())
    if state["source_sha256"] != row["sha256"] or state["fps"] != 30:
        raise ValueError(f"Stale motion for {key}")
    if key == "33" and state["person_id"] != row["person"]:
        raise ValueError("Slide preview must start on the selected player")
    mesh = json.loads((folder / "initial_mesh.json").read_text())
    vertices = np.load(folder / mesh["frames_file"])
    with np.load(folder / "initial_joints.npz") as pose:
        hips = pose["joints"][:, 0]
    with np.load(CLI.parent / "models/body_models/smplh/neutral/model.npz") as body:
        faces = body["f"].astype(np.int32)
        colors = palette(body["v_template"], faces, body["weights"])
        weights = body["weights"]
    if row["stage"] == "Refined":
        from contacts import body_weights, skin, transforms
        # Apply the saved joint deltas to the same posed mesh used for review.
        # This preserves fingers, shape and floor corrections without refitting.
        rig = json.loads((folder / "initial_mixamo.json").read_text())
        original = np.load(folder / rig["frames_file"])
        with np.load(OUTPUTS / "refined" / (Path(row["path"]).stem + ".npz")) as saved:
            if str(saved["sha256"]) != row["sha256"] or int(saved["person"]) != row["person"]:
                raise ValueError(f"Stale corrected take for {key}")
            updated = saved["frames"][:, :22]
        change = transforms(original[:, :22].astype(float), updated)
        vertices = skin(vertices, body_weights(weights), change)
        hips = updated[:, 0, :3, 3]
    if len(vertices) != len(hips) or (key != "33" and len(hips) != int(row["frames"])):
        raise ValueError(f"Truncated motion for {key}")
    if not np.isfinite(vertices).all() or not np.isfinite(hips).all():
        raise ValueError(f"Invalid motion for {key}")
    # One world origin per take, so jumps, changes of support and landings
    # retain their height. Never pin an airborne foot to the ground.
    origin = np.array([hips[0, 0], vertices[:, :, 1].min(), hips[0, 2]])
    return vertices - origin, hips - origin, faces, colors


# Exclusive endpoints. The blue challenger disappears behind red in 28.
# In 33 the two players overlap on the turf before a gap in the yellow track.
CUTS = {"28": 66, "33": 53}


def source_window(image, bounds):
    """Use the viewer's crop with enough padding for the player and ball."""
    import cv2
    x, y, size = bounds
    h, w = image.shape[:2]
    side = min(h, w, round(size * 1.37))
    left = max(0, min(w - side, x - side // 2))
    top = max(0, min(h - side, y - side // 2))
    return cv2.resize(image[top:top + side, left:left + side], (SIDE, SIDE),
                      interpolation=cv2.INTER_AREA if side > SIDE else cv2.INTER_CUBIC)


def layout(key, row, total):
    """Paint static typography once per chapter, leaving two unlabelled viewports."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    card = Image.new("RGB", SIZE, "#0d1415")
    pen = ImageDraw.Draw(card)
    lime, blue, paper, grey = "#bffa75", "#83cffe", "#f4f8f6", "#acbbbd"

    def label(x, y, text, size, color=paper, bold=False, end=False, width=None):
        path = "/System/Library/Fonts/Supplemental/Arial" + (" Bold" if bold else "") + ".ttf"
        font = ImageFont.truetype(path, size)
        while width and font.getlength(text) > width:
            size -= 1
            font = ImageFont.truetype(path, size)
        pen.text((x, y), text, font=font, fill=color, anchor="rm" if end else "lm")

    for x in (77, 98, 119):
        pen.polygon([(x, 76), (x+18, 38), (x+31, 38), (x+13, 76)], fill=lime)
    label(170, 58, "Motion Lab", 35, bold=True)
    pen.line((393, 36, 393, 78), fill="#47605c", width=2)
    label(430, 58, row["action"], 45, bold=True, width=910)
    label(1688, 58, "SOCCER   /   3D STUDIES", 22, grey, True, True)
    label(1844, 58, f"{key}  /  {total}", 30, lime, True, True)
    # The short credit remains visible throughout. The MP4 comment contains
    # complete creator lists, canonical URLs, licences and editing details.
    credit = row["credit"]
    if len(credit) > 85:
        credit = "2D Audiovisual Squadron, via DVIDS"
    pen.ellipse((76, 981, 89, 994), fill=blue)
    label(104, 988, "Real footage", 30, bold=True)
    label(76, 1032, credit, 22, grey, width=840)
    pen.ellipse((1004, 981, 1017, 994), fill=lime)
    label(1032, 988, "3D reconstruction", 30, bold=True)
    label(1844, 989, row["stage"].upper(), 23, lime, True, True)
    note = "FlowHMR    /    Body motion    /    30 fps"
    if key in CUTS:
        note += "    /    Cut before occlusion"
    label(1004, 1032, note, 22, grey)
    for i in range(total):
        x = 76 + round(1768 * i / total)
        right = 76 + round(1768 * (i+1) / total)
        pen.rectangle((x, 1065, right-5, 1069), fill=lime if i < int(key) - 1 else "#334442")
    return np.ascontiguousarray(np.asarray(card)[:, :, ::-1])


def camera(key, vertices, hips):
    """Choose one metric scale from the entire path, including outstretched limbs."""
    import numpy as np
    yaw = {"05": -21, "17": -27, "19": -25, "21": -35, "26": -21, "33": -22}.get(key, 27)
    rad, tilt = np.deg2rad([yaw, 11])
    relative = vertices - (hips * [1, 0, 1])[:, None, :]
    across = relative @ [-np.cos(rad), 0, -np.sin(rad)]
    down = relative @ [-np.sin(rad) * np.sin(tilt), -np.cos(tilt), np.cos(rad) * np.sin(tilt)]
    # Match the preview renderer's floor origin at (420, 748).
    scale = min(375, 384 / np.abs(across).max(), 702 / -down.min(), 78 / max(.01, down.max()))
    return yaw, scale


def segment(key, row, track, destination, total):
    """Write one independent stream, preserving each input frame exactly once."""
    import cv2
    import numpy as np
    from gvhmr.preview import render
    cv2.setNumThreads(1)
    src = BASE / row["path"]
    if hashlib.sha256(src.read_bytes()).hexdigest() != row["sha256"]:
        raise ValueError(f"Changed source {key}")
    vertices, hips, faces, colors = motion(key, row)
    count = CUTS.get(key, len(hips))
    if count > len(hips) or len(track) != int(row["frames"]):
        raise ValueError(f"Insufficient motion or framing for {key}")
    yaw, scale = camera(key, vertices[:count], hips[:count])
    frame = layout(key, row, total)
    cap = cv2.VideoCapture(str(src))
    cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", "1920x1080", "-r", "30", "-i", "pipe:0", "-an", "-c:v", "libx264",
           "-threads", "3", "-crf", "16", "-preset", "fast", "-pix_fmt", "yuv420p",
           "-video_track_timescale", "30000", "-y", str(destination)]
    try:
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
            for i in range(count):
                ok, image = cap.read()
                if not ok:
                    raise ValueError(f"Movie {key} ended before frame {i}")
                frame[110:950, 76:916] = source_window(image, track[i])
                frame[110:950, 1004:1844] = render(vertices[i], faces, hips[i], colors,
                                                     scale=scale, azimuth=yaw)
                progress = (int(key)-1 + (i+1)/count) / total
                end = min(76 + round(1768*progress), 76 + round(1768*int(key)/total) - 4)
                start = 76 + round(1768*(int(key)-1)/total)
                frame[1065:1070, start:end] = (117, 250, 191)
                encoder.stdin.write(memoryview(np.ascontiguousarray(frame)))
        if encoder.returncode:
            raise RuntimeError(f"Encoder failed on {key}")
    finally:
        cap.release()
    return count


def assemble(shots, lengths, work, output):
    """Concatenate using exact frame boundaries and attach portable credits."""
    def escape(value):
        return "".join(("\\" if c in "\\;#=\n" else "") + c for c in value)

    lines = ["Cropped, silent 30 fps excerpts alongside estimated 3D body motion."]
    for key, row in shots.items():
        lines.append(f"{key}  {row['source_title']} | {row['credit']} | {row['source_url']} | "
                     f"{row['license']} | {row['terms_url']}")
    meta = [";FFMETADATA1", "title=Motion Lab | Soccer in 3D", "comment=" + escape("\n".join(lines))]
    for start, end, title in chapters(shots, lengths):
        meta.extend(["[CHAPTER]", "TIMEBASE=1/30", f"START={start}", f"END={end}",
                     f"title={escape(title)}"])
    (work / "metadata").write_text("\n".join(meta) + "\n")
    # Explicit durations prevent accumulated rounding across MP4 edit lists.
    (work / "parts").write_text("".join(
        f"file {key}.mp4\nduration {lengths[key]/30:.9f}\n" for key in shots))
    movie = work / "reel.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "concat", "-i", work / "parts",
                    "-f", "ffmetadata", "-i", work / "metadata", "-map", "0:v:0",
                    "-map_metadata", "1", "-map_chapters", "1", "-c:v", "copy",
                    "-movflags", "+faststart", movie], check=True)
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-show_chapters", "-show_format",
        "-of", "json", movie]))
    video, = [s for s in info["streams"] if s["codec_type"] == "video"]
    if (int(video["nb_frames"]) != sum(lengths.values()) or video["avg_frame_rate"] != "30/1"
            or (video["width"], video["height"]) != SIZE or len(info["chapters"]) != len(shots)):
        raise ValueError("Incomplete reel")
    for saved, (start, end, title) in zip(info["chapters"], chapters(shots, lengths)):
        if (abs(float(saved["start_time"])*30 - start) > .05
                or abs(float(saved["end_time"])*30 - end) > .05 or saved["tags"]["title"] != title):
            raise ValueError(f"Chapter mismatch in {title}")
    if not all(row["source_url"] in info["format"]["tags"]["comment"] for row in shots.values()):
        raise ValueError("Incomplete credits")
    movie.replace(output)


def main():
    from concurrent.futures import ProcessPoolExecutor, as_completed

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--prepare", choices=("discovery", "fit"),
                        help="Run one RGB MoCap stage for the 13 new previews, then exit")
    args = parser.parse_args()
    shots = studies()
    if args.prepare:
        prepare(shots, args.prepare)
        return
    raw = (BASE / "feedback/recording.js").read_text().split("window.RECORDING=", 1)[1]
    refs = json.loads(raw.strip().rstrip(";"))["references"]
    OUTPUTS.mkdir(exist_ok=True)
    output = OUTPUTS / "soccer-motion.mp4"
    with tempfile.TemporaryDirectory(dir=OUTPUTS) as tmp:
        work = Path(tmp)
        lengths = {}
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            jobs = {pool.submit(segment, key, row, refs[key]["track"], work / f"{key}.mp4",
                                len(shots)): key for key, row in shots.items()}
            for job in as_completed(jobs):
                key = jobs[job]
                lengths[key] = job.result()
                LOG.info("%s  %s  (%s frames)", key, shots[key]["action"], lengths[key])
        assemble(shots, lengths, work, output)
        LOG.info("Saved %s with %d frames", output, sum(lengths.values()))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
