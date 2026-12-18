"""Build the standalone page's recording and framing data from read-only inputs."""
import argparse
import base64
import gzip
import json
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import gaussian_filter1d

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from batch import BASE, queue, rows, take

# One specific example per review. The numbers are one-based, as in the source URL.
EXAMPLES = {
    "scoop": 3, "keeper-shuffle": 2, "foot-trap": 2, "dive-low": 3,
    "overhead-catch": 2, "pullback": 2, "outside": 3, "heel": 3,
    "across": 2, "slide-leg": 2,
}
RECORDING = "be6013385d530f34"
REVISION = "c95329ff1e24ecd04bef696e58cb2e07197efb42"


def snapshot(root):
    # Treat the assignment as data. Never execute a build or a script in soccer-sim.
    path = root / "docs/animations/moves.js"
    source = json.loads(path.read_text().split("window.MOVES = ", 1)[1].strip().rstrip(";"))
    if source["sources"] != RECORDING or source["fps"] != 60:
        raise ValueError("Recording changed. Recheck every cue before updating the pinned version.")
    result = {k: source[k] for k in ("sources", "fps", "skeleton", "mesh", "matches", "families")}
    result.update(revision=REVISION, clips=[], movements=[])
    for move in source["movements"]:
        example = EXAMPLES.get(move["id"], 1)
        clip = source["clips"][move["clips"][example - 1]]
        assert clip["movement"] == move["id"]
        # Keep only the reviewed player and ball for solo actions. Retain all
        # participants in challenges, where the other player supplies context.
        if move["family"] != "challenges":
            packed = gzip.decompress(base64.b64decode(clip["data"]))
            planes = np.frombuffer(packed, np.uint8).reshape(2, -1, clip["frames"])
            actor = 6 + len(source["skeleton"]) * 4
            channels = np.concatenate((planes[:, :actor], planes[:, -3:]), axis=1)
            data = base64.b64encode(gzip.compress(channels.tobytes(), mtime=0)).decode("ascii")
            clip = dict(clip, figures=clip["figures"][:1], data=data)
        result["movements"].append(dict(move, example=example, clips=[len(result["clips"])]))
        result["clips"].append(clip)
    return result


def comparison_clips():
    """Follow the reviewed player even when the detector loses them in a crowd."""
    refs = {}
    for row in rows("feedback/footage.csv"):
        key = Path(row["path"]).stem[:2]
        count = int(row["frames"])
        # Editors mark the centre and span on a common 640 px wide preview.
        # Interpolate in source time before converting back to video pixels.
        marks = np.array(json.loads(row["framing"]))
        if (marks[0, 0] != 0 or marks[-1, 0] != count - 1 or
                np.any(np.diff(marks[:, 0]) <= 0) or key in refs):
            raise ValueError(f"Invalid framing or duplicate clip {key}")
        coords = np.stack([np.interp(np.arange(count), marks[:, 0], values)
                           for values in marks[:, 1:].T], axis=1)
        track = np.rint(coords * int(row["width"]) / 640).astype(int).tolist()
        refs[key] = {k: row[k] for k in ("path", "action", "target", "source_url", "credit",
                                         "license", "terms_url", "source_title", "source_start_s")}
        refs[key].update(track=track, frames=count, fps=int(row["fps"]))
    return refs


def references():
    # Sample only framing metadata. The viewer plays the existing videos directly.
    entries = queue()
    refs = {}
    for row in rows("manifest.csv"):
        key = Path(row["path"]).stem[:2]
        folder = BASE / "flowhmr/stepover/flowhmr" if key == "05" else take(entries[key], 1)
        with np.load(folder / "tracking.npz") as data:
            boxes = gaussian_filter1d(data["boxes"], 2, axis=0, mode="nearest")
        assert len(boxes) == int(row["frames"])
        center = (boxes[:, :2] + boxes[:, 2:]) * .5
        # Keep space around the feet and the ball. Filter the zoom separately
        # so a dive or folded leg does not cause a sudden change of scale.
        size = gaussian_filter1d((boxes[:, 2:] - boxes[:, :2]).max(axis=1), 5)
        track = np.column_stack((center, size)).round().astype(int).tolist()
        refs[key] = {k: row[k] for k in ("path", "action", "target", "source_url", "credit",
                                         "license", "terms_url", "source_title")}
        refs[key].update(track=track, frames=len(boxes), fps=int(row["fps"]))
    extra = comparison_clips()
    if refs.keys() & extra.keys():
        raise ValueError("Comparison ID collides with a motion study")
    return refs | extra


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("simulator", type=Path, help="Read-only soccer-sim checkout")
    args = parser.parse_args()
    recording = snapshot(args.simulator)
    recording["references"] = references()
    data = json.dumps(recording, separators=(",", ":"), ensure_ascii=False)
    (HERE / "recording.js").write_text(
        "// Generated by build.py. Soccer Sim recording © 2026 digster, MIT. See ../../LICENSE.\n"
        f"window.RECORDING={data};\n")


if __name__ == "__main__":
    main()
