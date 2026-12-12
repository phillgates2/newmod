#!/usr/bin/env python3
"""Build the Overzealous menu art from the master background.

The mod ships one source image (tools/ui_assets/overzealous_bg.png) and derives
every UI texture from it, so the menus, the loading screen and the console
background all share one palette instead of drifting apart.

Generated into pak/ui/assets/:

    overzealous_bg.tga      menu background, cropped to the panel area
    overzealous_title.tga   "OVERZEALOUS GAMERS" wordmark, transparent
    overzealous_logo.tga    small wordmark for the credits bar
    menu_backdrop.tga       dark green gradient behind list menus
    oz_bar.tga              green-to-yellow rule used as a divider
    oz_gradient.tga         2x256 strip: green at the top, yellow at the base

TGA output is 24/32-bit uncompressed, which is what the two engines (ET and
ET: Legacy) both read for ui/assets. Sizes are powers of two where the engine
samples them as textures.

Usage:
    PYTHONPATH=.cache/py python3 tools/ui_assets/build_assets.py
    PYTHONPATH=.cache/py python3 tools/ui_assets/build_assets.py --check
"""
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFilter
except ImportError:  # pragma: no cover - handled in main()
    Image = None

ROOT = Path(__file__).resolve().parent.parent.parent
SRC = ROOT / "tools" / "ui_assets" / "overzealous_bg.png"
OUT = ROOT / "pak" / "ui" / "assets"

# ---- palette ---------------------------------------------------------------
# Sampled to match the master image: a luminous green with a yellow accent.
GREEN = (60, 220, 70)
GREEN_DEEP = (6, 52, 18)
GREEN_DARK = (3, 24, 10)
YELLOW = (240, 220, 40)
BLACK = (0, 0, 0)


def load():
    if Image is None:
        raise SystemExit("build_assets: Pillow is required "
                         "(pip install --target .cache/py Pillow)")
    if not SRC.exists():
        raise SystemExit("build_assets: missing %s" % SRC)
    return Image.open(SRC).convert("RGB")


def save(img, name):
    """Write an uncompressed TGA and return (path, size, sha256)."""
    out = OUT / name
    img.save(out, format="TGA")
    return out


def _fit(src, out_w, out_h):
    """Scale the master to the full width and extend its edges to fill.

    What went wrong before: the old version kept a thin band of game panels,
    deleted everything between 0.265 and 0.745 of the height, and repeated the
    bottom strip. That is where the flat green slab and the floating Discord
    bar came from - the background was a collage of two fragments, not the
    designer's picture.

    Cropping to the menu's aspect is the obvious fix, but the master is 3:2
    and the menu 4:3, so a centre crop throws away about 12% of the width and
    slices the ET: Legacy and World of Tanks logos in half. Instead the art is
    scaled to the full width and the leftover rows are filled by extending the
    master's own edge rows. The top of the master is the dark crown of the
    game panels and the bottom is the deep green behind the Discord strip, so
    the extension reads as part of the picture and nothing is cut off.
    """
    w, h = src.size
    scaled = src.resize((out_w, max(1, round(out_w * h / w))), Image.LANCZOS)
    if scaled.size[1] >= out_h:
        # taller than needed: trim equally from the top and bottom
        extra = scaled.size[1] - out_h
        top = extra // 2
        return scaled.crop((0, top, out_w, top + out_h))

    canvas = Image.new("RGB", (out_w, out_h))
    canvas.paste(scaled, (0, 0))
    pad = out_h - scaled.size[1]
    top_pad = pad // 2
    # The scaled art moves down by top_pad; fill above with row 0 and below
    # with the last row, each eased slightly darker so the seam is invisible.
    canvas = Image.new("RGB", (out_w, out_h))
    canvas.paste(scaled, (0, top_pad))
    px = scaled.load()
    out = canvas.load()
    for y in range(top_pad):
        k = 0.82 + 0.18 * (y / max(1, top_pad))   # darken toward the outer edge
        for x in range(out_w):
            r, g, b = px[x, 0]
            out[x, y] = (int(r * k), int(g * k), int(b * k))
    bottom_start = top_pad + scaled.size[1]
    for y in range(bottom_start, out_h):
        k = 0.94 - 0.12 * ((y - bottom_start) / max(1, out_h - bottom_start))
        for x in range(out_w):
            r, g, b = px[x, scaled.size[1] - 1]
            out[x, y] = (int(r * k), int(g * k), int(b * k))
    return canvas


# Width of the navigation scrim, as a fraction of the menu. main.menu puts its
# nine buttons in a 150px column starting at x=16 with a full-size window panel
# behind them, and at 4:3 that lands straight on the left third of the lockup.
# Shading the art here instead of drawing a panel in the menu keeps the
# designer's picture visible: a translucent rectangle in the UI would sit on
# top of the letters at full strength, with a hard edge over the game panels.
SCRIM_W = 0.285
SCRIM_FEATHER = 0.105
SCRIM_DARK = 0.93


def _scrim(img):
    """Shade the left edge of the art for the navigation column.

    main.menu's buttons occupy roughly the left quarter of a 4:3 menu. The art
    is not rearranged for it - the gradient runs from near-black under the
    column to clear past the middle of the second game panel, so the lockup's
    left edge still reads and the feather cannot fall on a hard border.
    """
    w, h = img.size
    hard = int(w * SCRIM_W)
    fade = int(w * SCRIM_FEATHER)
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    for x in range(hard + fade):
        if x < hard:
            a = 255 * SCRIM_DARK
        else:
            t = (x - hard) / max(1, fade)
            a = 255 * SCRIM_DARK * (1 - t) ** 2
        d.line([(x, 0), (x, h)], fill=int(a))
    # a deep green rather than pure black, so the shade belongs to the picture
    shade = Image.new("RGB", (w, h), (3, 18, 8))
    return Image.composite(shade, img, mask)


def crop_background(src):
    """4:3 menu background: the master's composition, shaded for the menu."""
    return _scrim(_fit(src, 1024, 768))


def _key_letters(img, keep):
    """Mask a crop down to its lettering and trim to the glyph bounding box."""
    px = img.load()
    w, h = img.size
    mask = Image.new("L", (w, h), 0)
    mp = mask.load()
    for y in range(h):
        for x in range(w):
            if keep(*px[x, y]):
                mp[x, y] = 255
    mask = mask.filter(ImageFilter.GaussianBlur(0.6))
    out = img.convert("RGBA")
    out.putalpha(mask)
    bbox = out.getbbox()
    return out.crop(bbox) if bbox else out


def _silver(r, g, b):
    """The silver plate lettering: bright and close to neutral."""
    lum = (r * 299 + g * 587 + b * 114) // 1000
    sat = max(r, g, b) - min(r, g, b)
    return lum > 140 and sat < 70


def _yellow(r, g, b):
    """The GAMERS lettering.

    Sampled from the master: the letters are a saturated (252, 205, 2). The
    ring's yellow sweeps are thinner and often tinted toward green, so a high
    red floor keeps them out of the mask - a looser rule caught their tips and
    left little arcs hanging under the word.
    """
    return r > 215 and 165 < g < 248 and b < 80


# Bounding boxes of the two wordmark lines in the master, as fractions of its
# width and height. Measured from the pixel data rather than eyeballed: an
# earlier guess at the top edge (0.355) started in the gamepad icon, so the
# crop carried its outline into the lockup and the letters got squashed into
# the bottom of the box.
SILVER_BOX = (0.1022, 0.4229, 0.8984, 0.5455)
YELLOW_BOX = (0.1829, 0.5545, 0.8327, 0.6860)


def _drop_specks(img, min_px=120):
    """Clear disconnected blobs smaller than min_px.

    Keying the master also catches slivers of the green ring and the outline
    of the line above; left in, they read as dirt hanging off the lettering.
    """
    w, h = img.size
    alpha = img.split()[3]
    px = alpha.load()
    keep = bytearray(w * h)
    seen = bytearray(w * h)
    for sy in range(h):
        for sx in range(w):
            i = sy * w + sx
            if seen[i] or px[sx, sy] < 24:
                continue
            # flood fill this blob and remember whether it is big enough
            stack = [i]
            seen[i] = 1
            blob = []
            while stack:
                j = stack.pop()
                blob.append(j)
                y, x = divmod(j, w)
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        k = ny * w + nx
                        if not seen[k] and px[nx, ny] >= 24:
                            seen[k] = 1
                            stack.append(k)
            if len(blob) >= min_px:
                for j in blob:
                    keep[j] = 1
    mask = Image.frombytes("L", (w, h), bytes(255 if k else 0 for k in keep))
    out = img.copy()
    out.putalpha(Image.composite(alpha, Image.new("L", (w, h), 0), mask))
    return out


def _dense_band(img, frac=0.20):
    """Trim to the longest run of rows carrying real lettering.

    Keying leaves faint specks from whatever sits just outside the box, which
    would otherwise stretch the crop and shrink the letters when the texture is
    fitted to a rect.
    """
    alpha = img.split()[3]
    w, h = alpha.size
    px = alpha.load()
    rows = [sum(px[x, y] for x in range(w)) for y in range(h)]
    peak = max(rows) or 1
    thresh = peak * frac

    best = (0, 0)
    run_start = None
    for y, v in enumerate(rows):
        if v >= thresh:
            if run_start is None:
                run_start = y
        elif run_start is not None:
            if y - run_start > best[1] - best[0]:
                best = (run_start, y)
            run_start = None
    if run_start is not None and h - run_start > best[1] - best[0]:
        best = (run_start, h)
    return img.crop((0, best[0], w, best[1]))


def _word(src, box, key, width):
    """Crop one wordmark line, key it to transparency and trim it."""
    w, h = src.size
    x0, y0, x1, y1 = box
    crop = src.crop((int(w * x0), int(h * y0), int(w * x1), int(h * y1)))
    crop = crop.resize((width, int(width * crop.size[1] / crop.size[0])), Image.LANCZOS)
    word = _drop_specks(_dense_band(_key_letters(crop, key)))
    bbox = word.getbbox()
    return word.crop(bbox) if bbox else word


def make_wordmark(src):
    """Build the "OVERZEALOUS / GAMERS" lockup from the two words.

    The words are silver-on-dark and yellow-on-green, so they are cropped and
    keyed separately against their own colour rule and then stacked. Cutting
    the pair as one shape drags the ring and the crest in with them.
    """
    over = _word(src, SILVER_BOX, _silver, 1100)
    gam = _word(src, YELLOW_BOX, _yellow, 900)

    # centre the words on each other, keeping the master's proportions
    cw = max(over.size[0], gam.size[0]) + 24
    ch = over.size[1] + gam.size[1] + 18
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    canvas.alpha_composite(over, ((cw - over.size[0]) // 2, 6))
    canvas.alpha_composite(gam, ((cw - gam.size[0]) // 2, 6 + over.size[1] + 6))
    bbox = canvas.getbbox()
    return canvas.crop(bbox) if bbox else canvas


def make_logo(src):
    """Single-line lockup for the credits bar.

    The bar draws this at 246x27, so the texture is built at twice that size
    and the lettering is fitted inside it. The old version squashed the
    *two-line* lockup into a 64px strip and cut a band out of the middle,
    which sliced the tops off the letters.
    """
    over = _word(src, SILVER_BOX, _silver, 1400)

    TW, TH = 492, 54
    scale = min(TW / over.size[0], TH / over.size[1])
    size = (max(1, round(over.size[0] * scale)), max(1, round(over.size[1] * scale)))
    over = over.resize(size, Image.LANCZOS)

    canvas = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
    canvas.alpha_composite(over, ((TW - size[0]) // 2, (TH - size[1]) // 2))
    return canvas


def make_backdrop():
    """Dark green vertical gradient for the list menus."""
    img = Image.new("RGB", (256, 256))
    d = ImageDraw.Draw(img)
    for y in range(256):
        t = y / 255.0
        # deep green at the top, near-black at the base
        r = int(GREEN_DEEP[0] * (1 - t) + GREEN_DARK[0] * t)
        g = int(GREEN_DEEP[1] * (1 - t) + GREEN_DARK[1] * t)
        b = int(GREEN_DEEP[2] * (1 - t) + GREEN_DARK[2] * t)
        d.line([(0, y), (255, y)], fill=(r, g, b))
    return img


def make_bar():
    """A 64x8 rule: green on the left fading to yellow on the right."""
    img = Image.new("RGB", (64, 8))
    d = ImageDraw.Draw(img)
    for x in range(64):
        t = x / 63.0
        col = (int(GREEN[0] * (1 - t) + YELLOW[0] * t),
               int(GREEN[1] * (1 - t) + YELLOW[1] * t),
               int(GREEN[2] * (1 - t) + YELLOW[2] * t))
        d.line([(x, 0), (x, 7)], fill=col)
    return img


def make_gradient():
    """2x256 vertical strip, green at the top to yellow at the bottom."""
    img = Image.new("RGB", (2, 256))
    d = ImageDraw.Draw(img)
    for y in range(256):
        t = y / 255.0
        col = (int(GREEN[0] * (1 - t) + YELLOW[0] * t),
               int(GREEN[1] * (1 - t) + YELLOW[1] * t),
               int(GREEN[2] * (1 - t) + YELLOW[2] * t))
        d.line([(0, y), (1, y)], fill=col)
    return img


def build():
    src = load()
    OUT.mkdir(parents=True, exist_ok=True)
    wordmark = make_wordmark(src)
    return [
        ("overzealous_bg.tga", crop_background(src)),
        ("overzealous_title.tga", wordmark),
        ("overzealous_logo.tga", make_logo(src)),
        ("menu_backdrop.tga", make_backdrop()),
        ("oz_bar.tga", make_bar()),
        ("oz_gradient.tga", make_gradient()),
    ]


def _signature(img):
    """Cheap content fingerprint: size plus a subsampled hash of the pixels."""
    import hashlib
    small = img.convert("RGB").resize((32, 32))
    return "%dx%d:%s" % (img.size[0], img.size[1],
                         hashlib.sha256(small.tobytes()).hexdigest()[:16])


def main(argv):
    if Image is None:
        print("build_assets: Pillow is required", file=sys.stderr)
        return 1

    check = "--check" in argv
    built = build()
    stale = []
    for name, img in built:
        path = OUT / name
        if check:
            if not path.exists():
                stale.append("%s (missing)" % name)
                continue
            if _signature(Image.open(path)) != _signature(img):
                stale.append(name)
            continue
        save(img, name)
        print("wrote %s  %dx%d" % (path.relative_to(ROOT), img.size[0], img.size[1]))

    if check:
        if stale:
            print("ui assets are stale, re-run build_assets.py: %s" % ", ".join(stale),
                  file=sys.stderr)
            return 1
        print("ui assets are up to date (%d textures)" % len(built))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
