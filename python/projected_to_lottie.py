"""
Convert projected_frames.json from the Blender script into a Lottie JSON file.

Supports:
- Flat solid colors (legacy hex or new {"type": "solid", "color": [r,g,b]})
- Linear and radial gradients from Blender node trees
  ({"type": "linear"|"radial", "colors": [{"position":..., "color":[r,g,b]}, ...]})

This prototype writes one vector shape layer per mesh polygon.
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


def hex_to_rgb(value):
    """Legacy helper – accepts '#RRGGBB' or 'RRGGBB'."""
    value = value.lstrip("#")
    return [int(value[i:i+2], 16) / 255.0 for i in (0, 2, 4)]


def normalize_color_data(color):
    """
    Normalize whatever the Blender exporter wrote into a consistent structure.

    Returns one of:
      {"type": "solid", "color": [r, g, b]}
      {"type": "linear"|"radial", "colors": [{"position": float, "color": [r,g,b]}, ...]}
    """
    if color is None:
        return {"type": "solid", "color": [0.67, 0.70, 0.72]}

    # Legacy hex string
    if isinstance(color, str):
        return {"type": "solid", "color": hex_to_rgb(color)}

    if isinstance(color, dict):
        t = color.get("type", "solid")
        if t == "solid":
            c = color.get("color", [0.67, 0.70, 0.72])
            return {"type": "solid", "color": list(c[:3])}
        if t in ("linear", "radial"):
            stops = color.get("colors", [])
            # Ensure sorted and well-formed
            cleaned = []
            for s in stops:
                pos = float(s.get("position", 0.0))
                col = s.get("color", [0.5, 0.5, 0.5])
                cleaned.append({
                    "position": max(0.0, min(1.0, pos)),
                    "color": [float(col[0]), float(col[1]), float(col[2])]
                })
            cleaned.sort(key=lambda x: x["position"])
            if not cleaned:
                cleaned = [{"position": 0.0, "color": [0.5, 0.5, 0.5]},
                           {"position": 1.0, "color": [0.5, 0.5, 0.5]}]
            return {"type": t, "colors": cleaned}

    # Unexpected – treat as solid gray
    return {"type": "solid", "color": [0.67, 0.70, 0.72]}


def build_gradient_colors_array(stops):
    """
    Build the flat Lottie gradient color array:
    [pos0, r0, g0, b0,  pos1, r1, g1, b1,  ...]
    All values in 0–1 range.
    """
    arr = []
    for s in stops:
        arr.extend([
            s["position"],
            s["color"][0],
            s["color"][1],
            s["color"][2],
        ])
    return arr


def compute_gradient_points(points, grad_type="linear"):
    """
    Approximate start/end points for a gradient from a list of 2-D polygon points.
    This is a pragmatic prototype approximation (not a full 3-D → 2-D gradient projection).

    Linear  → left → right of the bounding box (horizontally centered vertically)
    Radial  → center → farthest point on the bbox
    """
    if not points:
        return [0, 0], [100, 0]

    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    cx = (min_x + max_x) * 0.5
    cy = (min_y + max_y) * 0.5

    if grad_type == "radial":
        # Start at center, end at the farther horizontal/vertical extent
        radius = max(max_x - min_x, max_y - min_y) * 0.5
        return [cx, cy], [cx + radius, cy]
    else:
        # Linear: left → right, vertically centered
        return [min_x, cy], [max_x, cy]


def make_fill(color_data, points_for_gradient=None):
    """
    Create either a solid fill ("fl") or a gradient fill ("gf").
    """
    color_data = normalize_color_data(color_data)

    if color_data["type"] in ("linear", "radial"):
        stops = color_data["colors"]
        g_colors = build_gradient_colors_array(stops)
        t = 1 if color_data["type"] == "linear" else 2   # 1=linear, 2=radial

        start, end = compute_gradient_points(
            points_for_gradient or [], color_data["type"]
        )

        return {
            "ty": "gf",
            "o": {"a": 0, "k": 100},
            "r": 1,
            "bm": 0,
            "g": {
                "p": len(stops),
                "k": {"a": 0, "k": g_colors}
            },
            "s": {"a": 0, "k": start},
            "e": {"a": 0, "k": end},
            "t": t,
            # Radial highlight extras (harmless for linear)
            "h": {"a": 0, "k": 0},
            "a": {"a": 0, "k": 0},
            "nm": "Gradient Fill"
        }
    else:
        # Solid
        rgb = color_data["color"]
        return {
            "ty": "fl",
            "c": {"a": 0, "k": rgb},
            "o": {"a": 0, "k": 100},
            "r": 1,
            "bm": 0,
            "nm": "Fill"
        }


def make_layer(name, samples, frames, color_data, index, width, height):
    # Pick a representative set of points for gradient start/end approximation
    # (first available sample).
    first_points = None
    for f in frames:
        s = samples.get(str(f))
        if s and "points" in s:
            first_points = s["points"]
            break

    shape = {
        "ty": "sh",
        "ix": 1,
        "ks": keyframe_property(samples, frames),
        "nm": name + "_path"
    }

    fill = make_fill(color_data, points_for_gradient=first_points)

    group = {
        "ty": "gr",
        "it": [
            shape,
            fill,
            {
                "ty": "tr",
                "p": {"a": 0, "k": [0, 0]},
                "a": {"a": 0, "k": [0, 0]},
                "s": {"a": 0, "k": [100, 100]},
                "r": {"a": 0, "k": 0},
                "o": {"a": 0, "k": 100},
                "sk": {"a": 0, "k": 0},
                "sa": {"a": 0, "k": 0}
            }
        ],
        "nm": name,
        "np": 3,
        "cix": 2,
        "bm": 0
    }

    opacity = keyframe_property(samples, frames, visible_values=True)

    return {
        "ddd": 0,
        "ind": index,
        "ty": 4,
        "nm": name,
        "sr": 1,
        "ks": {
            "o": opacity,
            "r": {"a": 0, "k": 0},
            "p": {"a": 0, "k": [0, 0, 0]},
            "a": {"a": 0, "k": [0, 0, 0]},
            "s": {"a": 0, "k": [100, 100, 100]}
        },
        "ao": 0,
        "shapes": [group],
        "ip": 0,
        "op": len(frames),
        "st": 0,
        "bm": 0
    }


def convert(src, dst):
    data = json.loads(Path(src).read_text(encoding="utf-8"))
    frames = list(range(data["frame_start"], data["frame_end"] + 1))
    layers = []

    # Painter’s algorithm approximation using average initial depth
    face_items = []
    for key, samples in data["faces"].items():
        first = samples.get(str(frames[0]))
        if first is None:
            first = next(iter(samples.values()), {})
        # color can now be a dict (gradient or solid) or legacy hex
        color = first.get("color", "#AAB2B8")
        face_items.append((first.get("depth", 0), key, samples, color))

    face_items.sort(key=lambda item: item[0], reverse=True)

    for idx, (_, key, samples, color) in enumerate(face_items, start=1):
        layer = make_layer(key, samples, frames, color, idx, data["width"], data["height"])
        layers.append(layer)

    lottie = {
        "v": "5.7.4",
        "fr": data["fps"],
        "ip": 0,
        "op": len(frames),
        "w": data["width"],
        "h": data["height"],
        "nm": "Printer loading - 3D projected vector prototype",
        "ddd": 0,
        "assets": [],
        "layers": layers,
        "markers": []
    }
    Path(dst).write_text(json.dumps(lottie, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {dst} ({len(layers)} polygon layers, {len(frames)} frames)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python projected_to_lottie.py projected_frames.json output.json")
    convert(sys.argv[1], sys.argv[2])