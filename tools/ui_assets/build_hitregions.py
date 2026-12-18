#!/usr/bin/env python3
"""Generate NewMod-original hit-region art for the debriefing panel.

The five 64x64 TGA textures are rendered from a small, hand-drawn geometric
silhouette. The base image is white with transparency; the four matching masks
let cgame tint head, arms, body, or legs red according to hit percentages.
No upstream game artwork is used.

Usage:
    PYTHONPATH=.cache/py python3 tools/ui_assets/build_hitregions.py
    PYTHONPATH=.cache/py python3 tools/ui_assets/build_hitregions.py --check
"""
import sys
from pathlib import Path

try:
    from PIL import Image, ImageChops, ImageDraw
except ImportError:  # pragma: no cover - reported by main()
    Image = None
    ImageChops = None
    ImageDraw = None

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "pak" / "gfx" / "misc"
SIZE = 64
SCALE = 8

# Neutral, front-facing figure built from distinct regions. Coordinates are in
# the final 64x64 texture; drawing at 8x and reducing gives clean edges without
# depending on any third-party sprite.
HEAD = [
    ("ellipse", (27.0, 1.5, 37.0, 13.5)),
]

ARMS = [
    ("poly", [
        (24.8, 14.2), (21.8, 14.8), (19.0, 17.0), (16.8, 20.4),
        (13.1, 28.5), (11.6, 31.4), (12.4, 34.7), (14.8, 36.2),
        (17.0, 34.8), (18.3, 31.9), (22.4, 24.5), (26.2, 21.8),
    ]),
    ("ellipse", (11.6, 32.0, 17.5, 37.2)),
]
# Mirror the left arm around the centre line to keep the two sides consistent.
ARMS += [
    (kind, [(64.0 - x, y) for x, y in shape] if kind == "poly"
     else (64.0 - shape[2], shape[1], 64.0 - shape[0], shape[3]))
    for kind, shape in ARMS
]

BODY = [
    ("poly", [
        (29.0, 11.2), (35.0, 11.2), (35.3, 14.6), (39.1, 15.5),
        (42.0, 18.3), (41.0, 24.7), (38.2, 26.0), (37.4, 35.5),
        (35.2, 40.0), (28.8, 40.0), (26.6, 35.5), (25.8, 26.0),
        (23.0, 24.7), (22.0, 18.3), (24.9, 15.5), (28.7, 14.6),
    ]),
]

LEGS = [
    ("poly", [
        (26.0, 37.2), (32.0, 38.2), (31.6, 43.0), (30.1, 48.5),
        (28.7, 54.6), (27.3, 59.8), (29.0, 62.0), (28.7, 63.5),
        (18.5, 63.5), (18.4, 62.0), (21.7, 59.1), (23.1, 53.5),
        (24.6, 47.3), (25.3, 42.2),
    ]),
]
LEGS += [
    (kind, [(64.0 - x, y) for x, y in shape] if kind == "poly"
     else (64.0 - shape[2], shape[1], 64.0 - shape[0], shape[3]))
    for kind, shape in LEGS
]

REGIONS = {
    "hitregions.tga": HEAD + ARMS + BODY + LEGS,
    "hitregion_head.tga": HEAD,
    "hitregion_arms.tga": ARMS,
    "hitregion_body.tga": BODY,
    "hitregion_legs.tga": LEGS,
}


def _draw_mask(shapes):
    """Rasterize vector-like primitives into a 64px antialiased alpha mask."""
    high = Image.new("L", (SIZE * SCALE, SIZE * SCALE), 0)
    draw = ImageDraw.Draw(high)
    for kind, points in shapes:
        if kind == "poly":
            coords = [(round(x * SCALE), round(y * SCALE)) for x, y in points]
            draw.polygon(coords, fill=255)
        else:
            box = tuple(round(value * SCALE) for value in points)
            draw.ellipse(box, fill=255)
    resampling = getattr(Image, "Resampling", Image).LANCZOS
    return high.resize((SIZE, SIZE), resampling)


def _texture(mask):
    image = Image.new("RGBA", (SIZE, SIZE), (255, 255, 255, 0))
    image.putalpha(mask)
    return image


def build():
    """Return generated texture images keyed by their runtime filenames."""
    masks = {name: _draw_mask(shapes) for name, shapes in REGIONS.items()
             if name != "hitregions.tga"}
    base = ImageChops.lighter(
        ImageChops.lighter(masks["hitregion_head.tga"], masks["hitregion_arms.tga"]),
        ImageChops.lighter(masks["hitregion_body.tga"], masks["hitregion_legs.tga"]),
    )
    textures = {"hitregions.tga": _texture(base)}
    textures.update({name: _texture(mask) for name, mask in masks.items()})
    return textures


def main(argv):
    if Image is None:
        print("build_hitregions: Pillow is required "
              "(pip install --target .cache/py Pillow)", file=sys.stderr)
        return 1

    check = "--check" in argv
    OUT.mkdir(parents=True, exist_ok=True)
    stale = []
    for name, image in build().items():
        path = OUT / name
        if check:
            if not path.exists():
                stale.append("%s (missing)" % name)
                continue
            try:
                actual = Image.open(path).convert("RGBA")
            except OSError:
                stale.append("%s (unreadable)" % name)
                continue
            if actual.size != image.size or actual.tobytes() != image.tobytes():
                stale.append(name)
            continue
        image.save(path, format="TGA")
        print("wrote %s  %dx%d" % (path.relative_to(ROOT), SIZE, SIZE))

    if check:
        if stale:
            print("hit-region art is stale; re-run build_hitregions.py: %s"
                  % ", ".join(stale), file=sys.stderr)
            return 1
        print("hit-region art is up to date (%d textures)" % len(REGIONS))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
