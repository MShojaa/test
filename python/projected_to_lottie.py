"""
Convert projected_frames.json from the Blender script into a Lottie JSON file.

This prototype writes one vector shape layer per mesh polygon. It is intentionally
simple: it uses flat material colors and face visibility, not Blender lighting,
textures, shadows, or a full hidden-surface/occlusion solver.

Usage:
  python projected_to_lottie.py projected_frames.json printer_loading.json
"""
import json
import sys
from pathlib import Path

def path_value(points):
    # Lottie Bezier path: vertices plus zero tangents => straight polygon edges.
    return {
        "i": [[0, 0] for _ in points],
        "o": [[0, 0] for _ in points],
        "v": points,
        "c": True
    }

def keyframe_property(samples, frame_numbers, visible_values=False):
    keys = []
    for idx, frame in enumerate(frame_numbers):
        sample = samples.get(str(frame))
        if sample is None:
            continue
        if visible_values:
            val = 100 if sample["visible"] else 0
        else:
            val = path_value(sample["points"])
        # Hold visibility between samples; paths interpolate linearly.
        k = {"t": frame - frame_numbers[0], "s": [val], "h": 1 if visible_values else 0}
        if idx + 1 < len(frame_numbers):
            nxt = samples.get(str(frame_numbers[idx + 1]))
            if nxt is not None:
                if visible_values:
                    next_val = 100 if nxt["visible"] else 0
                else:
                    next_val = path_value(nxt["points"])
                k["e"] = [next_val]
                k["o"] = {"x": 0.333, "y": 0.333}
                k["i"] = {"x": 0.667, "y": 0.667}
        keys.append(k)
    if not keys:
        return {"a": 0, "k": 0 if visible_values else path_value([[0, 0], [0, 0], [0, 0]])}
    return {"a": 1, "k": keys}

def make_layer(name, samples, frames, color, index, width, height):
    # Lottie opacity is a transform property; path itself is a shape property.
    shape = {
        "ty": "sh",
        "ix": 1,
        "ks": keyframe_property(samples, frames),
        "nm": name + "_path"
    }
    fill = {
        "ty": "fl", "c": {"a": 0, "k": hex_to_rgb(color)},
        "o": {"a": 0, "k": 100}, "r": 1, "bm": 0, "nm": name + "_fill"
    }
    group = {
        "ty": "gr", "it": [shape, fill,
            {"ty": "tr", "p": {"a": 0, "k": [0, 0]},
             "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]},
             "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100},
             "sk": {"a": 0, "k": 0}, "sa": {"a": 0, "k": 0}}],
        "nm": name, "np": 3, "cix": 2, "bm": 0
    }
    opacity = keyframe_property(samples, frames, visible_values=True)
    return {
        "ddd": 0, "ind": index, "ty": 4, "nm": name,
        "sr": 1, "ks": {
            "o": opacity, "r": {"a": 0, "k": 0},
            "p": {"a": 0, "k": [0, 0, 0]},
            "a": {"a": 0, "k": [0, 0, 0]},
            "s": {"a": 0, "k": [100, 100, 100]}
        },
        "ao": 0, "shapes": [group],
        "ip": 0, "op": len(frames), "st": 0, "bm": 0
    }

def hex_to_rgb(value):
    value = value.lstrip("#")
    return [int(value[i:i+2], 16) / 255 for i in (0, 2, 4)]

def convert(src, dst):
    data = json.loads(Path(src).read_text(encoding="utf-8"))
    frames = list(range(data["frame_start"], data["frame_end"] + 1))
    layers = []
    # Lottie draws earlier layers behind later layers. The current prototype
    # uses average initial depth as a painter-order approximation.
    face_items = []
    for key, samples in data["faces"].items():
        first = samples.get(str(frames[0]))
        if first is None:
            first = next(iter(samples.values()))
        face_items.append((first.get("depth", 0), key, samples, first.get("color", "#AAB2B8")))
    face_items.sort(key=lambda item: item[0], reverse=True)

    for idx, (_, key, samples, color) in enumerate(face_items, start=1):
        layer = make_layer(key, samples, frames, color, idx, data["width"], data["height"])
        layers.append(layer)

    lottie = {
        "v": "5.7.4", "fr": data["fps"],
        "ip": 0, "op": len(frames), "w": data["width"], "h": data["height"],
        "nm": "Printer loading - 3D projected vector prototype",
        "ddd": 0, "assets": [], "layers": layers,
        "markers": []
    }
    Path(dst).write_text(json.dumps(lottie, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {dst} ({len(layers)} polygon layers, {len(frames)} frames)")

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python projected_to_lottie.py projected_frames.json output.json")
    convert(sys.argv[1], sys.argv[2])
