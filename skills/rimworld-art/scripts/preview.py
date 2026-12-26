"""Build a standalone, local-only fitting review from explicit PNG layers."""
import argparse
import base64
import hashlib
import json
import math
from pathlib import Path
import struct


def require(ok, message):
    if not ok:
        raise ValueError(message)


def label(value):
    require(isinstance(value, str) and value.strip(), "Expected a non-empty label")
    return value


def bundle(manifest, allowed=()):
    doc = json.loads(manifest.read_text(encoding="utf-8-sig"))
    roots = [manifest.parent.resolve(), *(path.resolve() for path in allowed)]
    assets = {}
    known = {}
    dimensions = {}

    def asset(name):
        path = (roots[0] / label(name)).resolve(strict=True)
        require(any(path.is_relative_to(root) for root in roots), f"Outside allowed roots: {name}")
        if path not in known:
            require(path.is_file() and path.suffix.lower() == ".png", "Expected PNG file")
            raw = path.read_bytes()
            require(len(raw) >= 33 and raw.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR")
                    and raw.endswith(b"\0\0\0\0IEND\xaeB\x60\x82"), f"Invalid PNG: {name}")
            key = hashlib.sha256(raw).hexdigest()
            dimensions[key] = struct.unpack_from('>II', raw, 16)
            known[path] = key
            assets[key] = base64.b64encode(raw).decode("ascii")
        return known[path]

    size = doc["size"]
    require(isinstance(size, list) and len(size) == 2 and
            all(type(n) is int and n > 0 for n in size), "Invalid canvas size")
    directions = doc["directions"]
    require(isinstance(directions, list) and directions and
            len({label(d) for d in directions}) == len(directions), "Invalid directions")
    variants = []
    for variant in doc["variants"]:
        name = label(variant["name"])
        require(all(v["name"] != name for v in variants), f"Duplicate variant: {name}")
        require(set(variant["views"]) == set(directions), f"Incomplete directions: {name}")
        views = {}
        for direction in directions:
            layers = []
            for layer in variant["views"][direction]:
                matrix = layer["matrix"]
                require(isinstance(matrix, list) and len(matrix) == 6 and
                        all(type(x) in (int, float) and math.isfinite(x) for x in matrix)
                        and matrix[0]*matrix[3] != matrix[1]*matrix[2], "Invalid placement matrix")
                group = layer.get("group", "common")
                require(group in ("common", "new", "old", "gray"), "Unknown layer group")
                key = asset(layer["png"])
                require(layer.get("sha256", key) == key, f"Stale PNG: {layer['png']}")
                layers.append(dict(name=label(layer["name"]), group=group, matrix=matrix, key=key))
            require(layers, f"Empty view: {name} / {direction}")
            views[direction] = layers
        orbit = [asset(path) for path in variant.get("orbit", [])]
        if orbit:
            sizes = {dimensions[k] for k in orbit}
            require(len(orbit) >= 2 and len(sizes) == 1, "Orbit needs multiple same-sized frames")
        variants.append(dict(name=name, evidence=label(variant["evidence"]), views=views, orbit=orbit))
    require(variants, "No variants")
    return dict(size=size, directions=directions, variants=variants, assets=assets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--allow-root", type=Path, action="append", default=[],
                        help="Additional permitted local PNG directory (repeatable)")
    parser.add_argument("--out", type=Path, required=True, help="New private HTML file")
    args = parser.parse_args()
    try:
        require(args.out.suffix.lower() == ".html", "Expected .html destination")
        data = bundle(args.manifest, args.allow_root)
        template = Path(__file__).with_name("preview.html").read_text(encoding="utf-8")
        payload = json.dumps(data, ensure_ascii=True).replace("<", "\\u003c")
        with args.out.open("x", encoding="utf-8") as output:
            output.write(template.replace("/* BUNDLE */", payload))
        print(f"{len(data['variants'])} variants, {len(data['assets'])} PNGs. Private offline review only.")
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError, OSError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
