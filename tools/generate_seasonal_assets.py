#!/usr/bin/env python3
"""Generate deterministic seasonal player, head, helmet, weapon, pack, flag, and HUD skins.

Run from any directory with:
    python3 tools/generate_seasonal_assets.py
Use --check to verify the generated media is current.
"""

from __future__ import annotations

import argparse
import math
import random
import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAK = ROOT / "pak"
SIZE = 256
SEASONS = (
    ("christmas", "c"),
    ("easter", "e"),
    ("halloween", "h"),
    ("newyear", "n"),
)
TEAMS = ("allied", "axis")
CLASSES = ("cvops", "engineer", "fieldops", "medic", "soldier")

# Palette order is deliberately stable: connected blocks form subdued camo,
# with the brighter seasonal colors reserved for small, readable accents.
PLAYER_PALETTES = {
    "christmas": {
        "allied": ((31, 64, 43), (54, 88, 53), (19, 41, 31), (126, 57, 48), (187, 157, 104)),
        "axis": ((35, 49, 43), (62, 78, 70), (23, 31, 29), (110, 54, 48), (151, 133, 100)),
    },
    "easter": {
        "allied": ((96, 121, 99), (150, 160, 128), (190, 168, 180), (211, 194, 154), (108, 145, 140)),
        "axis": ((79, 91, 82), (132, 138, 115), (157, 135, 151), (184, 171, 139), (83, 112, 114)),
    },
    "halloween": {
        "allied": ((69, 45, 34), (119, 68, 37), (34, 34, 32), (172, 98, 38), (91, 91, 70)),
        "axis": ((48, 41, 38), (94, 57, 36), (25, 26, 27), (145, 78, 31), (77, 75, 70)),
    },
    "newyear": {
        "allied": ((31, 55, 72), (53, 81, 89), (151, 129, 75), (177, 183, 177), (23, 37, 51)),
        "axis": ((29, 42, 58), (64, 76, 88), (136, 113, 62), (152, 162, 169), (20, 27, 39)),
    },
}

WEAPON_PALETTES = {
    "christmas": ((19, 37, 27), (38, 69, 42), (95, 47, 39), (160, 124, 59), (65, 68, 60)),
    "easter": ((50, 63, 58), (102, 120, 99), (151, 126, 144), (188, 166, 123), (75, 88, 82)),
    "halloween": ((31, 30, 29), (74, 48, 34), (145, 70, 27), (180, 116, 47), (83, 77, 76)),
    "newyear": ((17, 29, 43), (39, 59, 82), (133, 111, 57), (169, 177, 181), (62, 74, 88)),
}

# Surface names are the names stored in the shipped MD3s. The Thompson and
# MP40 are selected guns; WP_AMMO's pickup/world models share AmmoBox_WM.
WEAPON_SKINS = (
    ("models/weapons2/thompson", "seasonal_{season}.skin", "thompson_mx", "models/weapons2/seasonal/thompson_{season}.tga"),
    ("models/weapons2/mp40", "seasonal_{season}.skin", "mp40", "models/weapons2/seasonal/mp40_{season}.tga"),
    ("models/multiplayer/ammopack", "seasonal_{season}.skin", "AmmoBox_WM", "models/multiplayer/seasonal/ammobox_{season}.tga"),
)

MATERIAL_PATTERN = re.compile(r'^(\s*)(l_legs|u_body|u_rthand|u_lfthand)(\s*,\s*)"[^"]*"', re.IGNORECASE)
SKIN_ENTRY_PATTERN = re.compile(r'^\s*([^,]+?)\s*,\s*(?:"([^"]+)"|([^,\s]+))')
SKIN_REPLACE_PATTERN = re.compile(r'^(\s*([^,]+?)\s*,\s*)(?:"([^"]+)"|([^,\s]+))(.*)$')

HELMET_STYLE = {
    "christmas": {"tint": (45, 76, 51), "band": (117, 49, 43), "trim": (211, 205, 177), "accent": (187, 151, 66), "secondary": (37, 82, 56)},
    "easter": {"tint": (130, 145, 119), "band": (144, 119, 157), "trim": (221, 211, 178), "accent": (192, 151, 178), "secondary": (111, 158, 149), "ear_outline": (36, 35, 31), "ear_fur": (234, 224, 204), "ear_inner": (205, 143, 176)},
    "halloween": {"tint": (68, 47, 39), "band": (174, 84, 30), "trim": (202, 130, 53), "accent": (206, 111, 40), "secondary": (82, 58, 83)},
    "newyear": {"tint": (42, 60, 78), "band": (31, 46, 65), "trim": (193, 201, 206), "accent": (203, 164, 76), "secondary": (102, 126, 147), "sparkler_shadow": (39, 41, 43), "sparkler_rod": (170, 178, 181), "sparkler_wrap": (117, 85, 43), "spark": (247, 176, 63), "spark_core": (255, 240, 184)}
}
HEAD_STYLE = {
    "christmas": {"primary": (174, 68, 58), "secondary": (42, 94, 58), "highlight": (219, 205, 169)},
    "easter": {"primary": (193, 143, 174), "secondary": (111, 163, 145), "highlight": (220, 206, 156)},
    "halloween": {"primary": (204, 107, 39), "secondary": (91, 59, 82), "highlight": (218, 165, 86)},
    "newyear": {"primary": (197, 159, 73), "secondary": (170, 189, 202), "highlight": (229, 225, 204)},
}
TEAM_FABRIC = {"allied": (66, 77, 52), "axis": (64, 69, 70)}
CLASS_FABRIC = {
    "cvops": (41, 55, 47),
    "engineer": (114, 96, 61),
    "fieldops": (68, 87, 96),
    "medic": (113, 61, 52),
    "soldier": (89, 91, 71),
}


def stable_seed(*parts: str) -> int:
    text = "/".join(parts)
    value = 0x345678
    for index, char in enumerate(text):
        value = (value * 33 + ord(char) + index) & 0xFFFFFFFF
    return value


def clamp(value: int) -> int:
    return max(0, min(255, value))


def add_pixel(pixels: list[tuple[int, int, int]], x: int, y: int, color: tuple[int, int, int]) -> None:
    pixels[(y % SIZE) * SIZE + (x % SIZE)] = color


def draw_cross(pixels: list[tuple[int, int, int]], x: int, y: int, color: tuple[int, int, int], radius: int = 2) -> None:
    for offset in range(-radius, radius + 1):
        add_pixel(pixels, x + offset, y, color)
        add_pixel(pixels, x, y + offset, color)
        if abs(offset) <= radius - 1:
            add_pixel(pixels, x + offset, y + offset, color)
            add_pixel(pixels, x + offset, y - offset, color)


def add_seasonal_motifs(pixels: list[tuple[int, int, int]], rng: random.Random, season: str, weapon: bool,
                        egg_scale: float = 1.0) -> None:
    if season == "christmas":
        snow = (201, 208, 189) if weapon else (207, 211, 187)
        gold = (181, 137, 61)
        for _ in range(18 if weapon else 28):
            x, y = rng.randrange(8, SIZE - 8), rng.randrange(8, SIZE - 8)
            if rng.random() < 0.65:
                add_pixel(pixels, x, y, snow)
                add_pixel(pixels, x + 1, y, snow)
            else:
                draw_cross(pixels, x, y, gold, radius=1)
    elif season == "easter":
        egg_colors = ((198, 151, 177), (194, 174, 115), (122, 166, 157), (201, 193, 157))
        margin = int(12 * egg_scale)
        for _ in range(13 if weapon else 19):
            cx, cy = rng.randrange(margin, SIZE - margin), rng.randrange(margin, SIZE - margin)
            rx, ry = max(3, int(rng.randrange(3, 6) * egg_scale)), max(5, int(rng.randrange(5, 9) * egg_scale))
            color = rng.choice(egg_colors)
            for dy in range(-ry, ry + 1):
                for dx in range(-rx, rx + 1):
                    if (dx * dx) / (rx * rx) + (dy * dy) / (ry * ry) <= 1.0:
                        add_pixel(pixels, cx + dx, cy + dy, color)
            for dx in range(-rx + 1, rx):
                add_pixel(pixels, cx + dx, cy, (225, 213, 170))
    elif season == "halloween":
        ember = (190, 107, 39)
        purple = (86, 61, 76)
        for _ in range(18 if weapon else 25):
            x, y = rng.randrange(8, SIZE - 8), rng.randrange(8, SIZE - 8)
            color = ember if rng.random() < 0.7 else purple
            for step in range(-2, 3):
                add_pixel(pixels, x + step, y + step, color)
                if abs(step) < 2:
                    add_pixel(pixels, x + step, y - step, color)
    else:  # New Year: small metallic starbursts
        silver = (195, 201, 197)
        gold = (188, 151, 72)
        for _ in range(16 if weapon else 24):
            x, y = rng.randrange(8, SIZE - 8), rng.randrange(8, SIZE - 8)
            draw_cross(pixels, x, y, silver if rng.random() < 0.6 else gold, radius=2)


def make_texture_pixels(season: str, *, team: str | None = None, part: str = "weapon",
                        egg_scale: float = 1.0) -> list[tuple[int, int, int]]:
    weapon = team is None
    palette = WEAPON_PALETTES[season] if weapon else PLAYER_PALETTES[season][team]
    rng = random.Random(stable_seed(season, team or "weapon", part))

    # Irregular, wraparound Voronoi patches make a subdued camouflage texture
    # without the hard checkerboard edges of a digital pattern. The 32-pixel
    # site grid stays readable on small character and weapon surfaces.
    site_count = SIZE // 32
    sites: list[list[tuple[int, int, int]]] = []
    for sy in range(site_count):
        row = []
        for sx in range(site_count):
            cx = (sx * 32 + 16 + rng.randrange(-10, 11)) % SIZE
            cy = (sy * 32 + 16 + rng.randrange(-10, 11)) % SIZE
            row.append((cx, cy, rng.randrange(len(palette))))
        sites.append(row)

    pixels: list[tuple[int, int, int]] = []
    for y in range(SIZE):
        cell_y = y // 32
        for x in range(SIZE):
            cell_x = x // 32
            nearest_color = 0
            nearest_distance = SIZE * SIZE
            for oy in (-1, 0, 1):
                for ox in (-1, 0, 1):
                    sx, sy, color_index = sites[(cell_y + oy) % site_count][(cell_x + ox) % site_count]
                    dx = abs(x - sx)
                    dy = abs(y - sy)
                    dx = min(dx, SIZE - dx)
                    dy = min(dy, SIZE - dy)
                    distance = dx * dx + dy * dy
                    if distance < nearest_distance:
                        nearest_distance = distance
                        nearest_color = color_index
            red, green, blue = palette[nearest_color]
            noise = rng.randrange(-4, 5)
            if part == "legs":
                red, green, blue = int(red * 0.83), int(green * 0.83), int(blue * 0.83)
            pixels.append((clamp(red + noise), clamp(green + noise), clamp(blue + noise)))

    add_seasonal_motifs(pixels, rng, season, weapon, egg_scale)
    return pixels


def make_texture(season: str, *, team: str | None = None, part: str = "weapon",
                 egg_scale: float = 1.0) -> bytes:
    pixels = make_texture_pixels(season, team=team, part=part, egg_scale=egg_scale)

    # TGA type 2, 24-bit BGR, top-left origin. All dimensions are powers of two.
    header = bytearray(18)
    header[2] = 2
    struct.pack_into("<HH", header, 12, SIZE, SIZE)
    header[16] = 24
    header[17] = 0x20
    bgr = bytearray()
    for red, green, blue in pixels:
        bgr.extend((blue, green, red))
    return bytes(header + bgr)


def make_flag_texture(season: str, team: str) -> bytes:
    """Seasonal landmine marker flag: camo cloth, framed edge, team emblem."""
    pixels = make_texture_pixels(season, team=team, part=f"mineflag_{team}")
    style = HELMET_STYLE[season]
    frame = style["trim"]
    for inset in range(3):
        draw_line(pixels, SIZE, SIZE, inset, inset, SIZE - 1 - inset, inset, frame, alpha=225)
        draw_line(pixels, SIZE, SIZE, inset, SIZE - 1 - inset, SIZE - 1 - inset, SIZE - 1 - inset, frame, alpha=225)
        draw_line(pixels, SIZE, SIZE, inset, inset, inset, SIZE - 1 - inset, frame, alpha=225)
        draw_line(pixels, SIZE, SIZE, SIZE - 1 - inset, inset, SIZE - 1 - inset, SIZE - 1 - inset, frame, alpha=225)

    emblem = (236, 231, 214)
    shadow = (32, 34, 33)
    if team == "allied":
        draw_star(pixels, SIZE, SIZE, 128, 126, 46, emblem)
        draw_star(pixels, SIZE, SIZE, 128, 126, 30, style["band"])
        draw_star(pixels, SIZE, SIZE, 128, 126, 16, emblem)
    else:
        # Balkenkreuz-style cross: light bars with a dark inner core.
        draw_rect(pixels, SIZE, SIZE, 116, 52, 140, 204, emblem, alpha=245)
        draw_rect(pixels, SIZE, SIZE, 52, 116, 204, 140, emblem, alpha=245)
        draw_rect(pixels, SIZE, SIZE, 122, 64, 134, 192, shadow, alpha=245)
        draw_rect(pixels, SIZE, SIZE, 64, 122, 192, 134, shadow, alpha=245)
    return encode_tga(SIZE, SIZE, pixels)


def make_helmet_icon_texture(season: str, team: str) -> bytes:
    """Seasonal recolor of the 32x32 HUD helmet icon with a ribbon and motif."""
    base_path = PAK / f"gfx/hud/noquarter/helmet_{team}.tga"
    width, height, pixels, alpha = read_tga_layers(base_path)
    if (width, height) != (32, 32) or alpha is None:
        raise ValueError(f"unexpected HUD helmet icon source: {base_path}")
    style = HELMET_STYLE[season]

    tinted = []
    for index, (red, green, blue) in enumerate(pixels):
        color = (red, green, blue)
        if alpha[index] > 0:
            color = mix_color(color, style["tint"], 46)
            color = mix_color(color, style["secondary"], 14)
        tinted.append(color)
    pixels = tinted

    # A solid seasonal ribbon crosses the icon's lower edge with a highlight
    # and dark seam, matching the helmet-band language of the player skins.
    ribbon_rows = range(height - 9, height - 4)
    for y in ribbon_rows:
        for x in range(width):
            pixels[y * width + x] = style["band"]
            alpha[y * width + x] = 240
    for x in range(width):
        pixels[(height - 10) * width + x] = style["trim"]
        alpha[(height - 10) * width + x] = 240
        pixels[(height - 3) * width + x] = (21, 24, 23)
        alpha[(height - 3) * width + x] = 240

    if season == "christmas":
        snow = (201, 208, 189)
        gold = (181, 137, 61)
        for x, y in ((8, 7), (23, 10), (15, 5)):
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                pixels[(y + dy) * width + (x + dx)] = snow
            pixels[(y + 3) * width + x] = gold
    elif season == "easter":
        # A painted egg in the top corner marks Easter at a glance.
        egg = (198, 151, 177)
        for dy in range(-5, 6):
            for dx in range(-3, 4):
                if (dx * dx) / 9 + (dy * dy) / 25 <= 1.0:
                    pixels[(7 + dy) * width + (24 + dx)] = egg
        for dx in range(-2, 3):
            pixels[7 * width + 24 + dx] = (225, 213, 170)
    elif season == "halloween":
        ember = (190, 107, 39)
        purple = (86, 61, 76)
        for step in range(-4, 5):
            pixels[(7 + step) * width + 24 + step] = ember
            pixels[(7 + step) * width + 24 - step] = purple
    else:
        draw_star(pixels, width, height, 24, 7, 5, (203, 164, 76))
        draw_star(pixels, width, height, 8, 9, 3, (195, 201, 197))
    return encode_tga(width, height, pixels, alpha)


def read_tga_layers(path: Path) -> tuple[int, int, list[tuple[int, int, int]], list[int] | None]:
    """Read a raw or RLE 24/32-bit TGA, retaining any source alpha channel."""
    data = path.read_bytes()
    if len(data) < 18 or data[1] != 0 or data[2] not in (2, 10) or data[16] not in (24, 32):
        raise ValueError(f"unsupported TGA source: {path}")
    width, height = struct.unpack_from("<HH", data, 12)
    bytes_per_pixel = data[16] // 8
    start = 18 + data[0]
    count = width * height
    if width <= 0 or height <= 0:
        raise ValueError(f"invalid TGA dimensions in {path}")
    top_origin = bool(data[17] & 0x20)
    right_origin = bool(data[17] & 0x10)
    pixels: list[tuple[int, int, int]] = [(0, 0, 0)] * count
    alpha = [255] * count if bytes_per_pixel == 4 else None

    def store(file_index: int, blue: int, green: int, red: int, extra: int) -> None:
        file_y, file_x = divmod(file_index, width)
        y = file_y if top_origin else height - 1 - file_y
        x = width - 1 - file_x if right_origin else file_x
        index = y * width + x
        pixels[index] = (red, green, blue)
        if alpha is not None:
            alpha[index] = extra

    if data[2] == 2:
        if len(data) < start + count * bytes_per_pixel:
            raise ValueError(f"truncated TGA source: {path}")
        for file_index in range(count):
            offset = start + file_index * bytes_per_pixel
            extra = data[offset + 3] if bytes_per_pixel == 4 else 255
            store(file_index, data[offset], data[offset + 1], data[offset + 2], extra)
        return width, height, pixels, alpha

    # Type 10: RLE-compressed true color. The HUD helmet icons ship this way.
    pos = start
    file_index = 0
    while file_index < count:
        if pos >= len(data):
            raise ValueError(f"truncated RLE TGA source: {path}")
        packet = data[pos]
        pos += 1
        run_length = (packet & 0x7F) + 1
        if packet & 0x80:
            if pos + bytes_per_pixel > len(data):
                raise ValueError(f"truncated RLE TGA source: {path}")
            blue, green, red = data[pos], data[pos + 1], data[pos + 2]
            extra = data[pos + 3] if bytes_per_pixel == 4 else 255
            pos += bytes_per_pixel
            for _ in range(run_length):
                if file_index >= count:
                    raise ValueError(f"overlong RLE TGA source: {path}")
                store(file_index, blue, green, red, extra)
                file_index += 1
        else:
            for _ in range(run_length):
                if pos + bytes_per_pixel > len(data) or file_index >= count:
                    raise ValueError(f"truncated RLE TGA source: {path}")
                blue, green, red = data[pos], data[pos + 1], data[pos + 2]
                extra = data[pos + 3] if bytes_per_pixel == 4 else 255
                pos += bytes_per_pixel
                store(file_index, blue, green, red, extra)
                file_index += 1
    return width, height, pixels, alpha


def read_tga(path: Path) -> tuple[int, int, list[tuple[int, int, int]]]:
    width, height, pixels, _alpha = read_tga_layers(path)
    return width, height, pixels


def encode_tga(width: int, height: int, pixels: list[tuple[int, int, int]],
               alpha: list[int] | None = None) -> bytes:
    """Write an uncompressed top-left TGA, preserving alpha when supplied."""
    if len(pixels) != width * height or (alpha is not None and len(alpha) != len(pixels)):
        raise ValueError("TGA pixel count does not match its dimensions")
    header = bytearray(18)
    header[2] = 2
    struct.pack_into("<HH", header, 12, width, height)
    header[16] = 32 if alpha is not None else 24
    header[17] = 0x28 if alpha is not None else 0x20
    bgr = bytearray()
    for index, (red, green, blue) in enumerate(pixels):
        bgr.extend((blue, green, red))
        if alpha is not None:
            bgr.append(alpha[index])
    return bytes(header + bgr)


def mix_color(source: tuple[int, int, int], target: tuple[int, int, int], amount: int) -> tuple[int, int, int]:
    return tuple((source[channel] * (255 - amount) + target[channel] * amount + 127) // 255
                 for channel in range(3))


def paint_pixel(pixels: list[tuple[int, int, int]], width: int, height: int,
                x: int, y: int, color: tuple[int, int, int], alpha: int = 255) -> None:
    if 0 <= x < width and 0 <= y < height:
        index = y * width + x
        pixels[index] = mix_color(pixels[index], color, alpha)


def draw_line(pixels: list[tuple[int, int, int]], width: int, height: int,
              x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int],
              thickness: int = 1, alpha: int = 255) -> None:
    dx, dy = abs(x1 - x0), abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    error = dx - dy
    radius = max(0, thickness // 2)
    while True:
        for oy in range(-radius, radius + 1):
            for ox in range(-radius, radius + 1):
                paint_pixel(pixels, width, height, x0 + ox, y0 + oy, color, alpha)
        if x0 == x1 and y0 == y1:
            break
        doubled = 2 * error
        if doubled > -dy:
            error -= dy
            x0 += sx
        if doubled < dx:
            error += dx
            y0 += sy


def draw_rect(pixels: list[tuple[int, int, int]], width: int, height: int,
              x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int],
              alpha: int = 255) -> None:
    for y in range(max(0, min(y0, y1)), min(height, max(y0, y1) + 1)):
        for x in range(max(0, min(x0, x1)), min(width, max(x0, x1) + 1)):
            paint_pixel(pixels, width, height, x, y, color, alpha)


def draw_ellipse(pixels: list[tuple[int, int, int]], width: int, height: int,
                 cx: int, cy: int, rx: int, ry: int, color: tuple[int, int, int],
                 *, fill: bool = True, alpha: int = 255) -> None:
    if rx <= 0 or ry <= 0:
        return
    for y in range(max(0, cy - ry), min(height, cy + ry + 1)):
        for x in range(max(0, cx - rx), min(width, cx + rx + 1)):
            distance = ((x - cx) * (x - cx)) / (rx * rx) + ((y - cy) * (y - cy)) / (ry * ry)
            if distance <= 1.0 and (fill or distance >= 0.65):
                paint_pixel(pixels, width, height, x, y, color, alpha)


def draw_star(pixels: list[tuple[int, int, int]], width: int, height: int,
              cx: int, cy: int, radius: int, color: tuple[int, int, int]) -> None:
    points = []
    for index in range(10):
        angle = -math.pi / 2 + index * math.pi / 5
        distance = radius if index % 2 == 0 else max(1, radius // 2)
        points.append((cx + round(math.cos(angle) * distance),
                       cy + round(math.sin(angle) * distance)))
    for index, start in enumerate(points):
        end = points[(index + 1) % len(points)]
        draw_line(pixels, width, height, start[0], start[1], end[0], end[1], color)


def draw_class_emblem(pixels: list[tuple[int, int, int]], width: int, height: int,
                      player_class: str, cx: int, cy: int,
                      color: tuple[int, int, int], shadow: tuple[int, int, int],
                      scale: int = 1) -> None:
    """Team-neutral class symbols scale to fit either a badge or a helmet band."""
    draw_ellipse(pixels, width, height, cx, cy, 8 * scale, 7 * scale, shadow, alpha=220)
    if player_class == "cvops":
        draw_ellipse(pixels, width, height, cx, cy, 5 * scale, 2 * scale, color, fill=False, alpha=245)
        draw_ellipse(pixels, width, height, cx, cy, scale, scale, color)
    elif player_class == "engineer":
        for dx, dy in ((-5, 0), (5, 0), (0, -5), (0, 5)):
            dx *= scale
            dy *= scale
            draw_line(pixels, width, height, cx + dx, cy + dy, cx - dx // 2, cy - dy // 2, color, thickness=2 * scale)
        draw_rect(pixels, width, height, cx - scale, cy - scale, cx + scale, cy + scale, color)
    elif player_class == "fieldops":
        draw_line(pixels, width, height, cx, cy + 4 * scale, cx, cy - 3 * scale, color, thickness=2 * scale)
        for radius in (3 * scale, 5 * scale):
            draw_line(pixels, width, height, cx + scale, cy - radius, cx + radius, cy, color)
            draw_line(pixels, width, height, cx + radius, cy, cx + scale, cy + radius, color)
    elif player_class == "medic":
        draw_rect(pixels, width, height, cx - scale, cy - 5 * scale, cx + scale, cy + 5 * scale, color)
        draw_rect(pixels, width, height, cx - 5 * scale, cy - scale, cx + 5 * scale, cy + scale, color)
    else:
        draw_star(pixels, width, height, cx, cy, 6 * scale, color)


def draw_bunny_ears(pixels: list[tuple[int, int, int]], width: int, height: int,
                    style: dict[str, tuple[int, int, int]]) -> None:
    """Paint a pair of padded, pink-lined bunny ears onto the helmet crown."""
    for cx in (112, 144):
        draw_ellipse(pixels, width, height, cx, 28, 9, 25, style["ear_outline"])
        draw_ellipse(pixels, width, height, cx, 28, 7, 23, style["ear_fur"])
        draw_ellipse(pixels, width, height, cx, 28, 4, 17, style["ear_inner"])
    draw_line(pixels, width, height, 105, 51, 151, 51, style["accent"], thickness=4)
    draw_ellipse(pixels, width, height, 128, 50, 5, 4, style["trim"])


def draw_sparkler(pixels: list[tuple[int, int, int]], width: int, height: int,
                  start: tuple[int, int], tip: tuple[int, int],
                  style: dict[str, tuple[int, int, int]]) -> None:
    """Draw a striped metal sparkler stick and its bright starburst tip."""
    x0, y0 = start
    x1, y1 = tip
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if not length:
        return
    draw_line(pixels, width, height, x0, y0, x1, y1, style["sparkler_shadow"], thickness=4)
    draw_line(pixels, width, height, x0, y0, x1, y1, style["sparkler_rod"], thickness=2)
    perpendicular = (-dy / length, dx / length)
    for fraction in (0.22, 0.48, 0.74):
        cx = round(x0 + dx * fraction)
        cy = round(y0 + dy * fraction)
        ox, oy = round(perpendicular[0] * 3), round(perpendicular[1] * 3)
        draw_line(pixels, width, height, cx - ox, cy - oy, cx + ox, cy + oy,
                  style["sparkler_wrap"], thickness=2)

    for index in range(8):
        angle = index * math.pi / 4
        inner = 2
        outer = 9 if index % 2 == 0 else 6
        sx = x1 + round(math.cos(angle) * inner)
        sy = y1 + round(math.sin(angle) * inner)
        ex = x1 + round(math.cos(angle) * outer)
        ey = y1 + round(math.sin(angle) * outer)
        ray_color = style["spark_core"] if index % 2 == 0 else style["spark"]
        draw_line(pixels, width, height, sx, sy, ex, ey, ray_color, thickness=2 if index % 2 == 0 else 1)
    draw_ellipse(pixels, width, height, x1, y1, 3, 3, style["spark_core"])
    for dx, dy in ((-11, -5), (10, -8), (7, 10), (-8, 9)):
        draw_ellipse(pixels, width, height, x1 + dx, y1 + dy, 1, 1, style["spark"])


def make_cap_texture(season: str, team: str, player_class: str) -> tuple[int, int, list[tuple[int, int, int]]]:
    width, height = 256, 128
    rng = random.Random(stable_seed("cap", season, team, player_class))
    base = mix_color(TEAM_FABRIC[team], CLASS_FABRIC[player_class], 38)
    base = mix_color(base, HELMET_STYLE[season]["tint"], 34)
    pixels = []
    for y in range(height):
        for x in range(width):
            shade = 226 + (y * 22 // height) + rng.randrange(-7, 8)
            pixels.append(tuple(clamp(channel * shade // 255) for channel in base))
    # Sewn crown panels and a visor seam give the CVOPS cloth cap its own base
    # instead of borrowing the steel helmet texture (whose UVs do not match).
    seam = mix_color(base, (15, 18, 17), 95)
    highlight = mix_color(base, (210, 205, 184), 45)
    for x in (38, 82, 128, 174, 218):
        draw_line(pixels, width, height, 128, 8, x, 89, seam, alpha=180)
    draw_line(pixels, width, height, 10, 91, 246, 91, highlight, thickness=2, alpha=190)
    draw_line(pixels, width, height, 8, 96, 248, 96, seam, thickness=2, alpha=210)
    return width, height, pixels


def make_helmet_texture(season: str, team: str, player_class: str,
                        base_path: Path | None) -> bytes:
    if base_path is not None and base_path.is_file():
        width, height, pixels, alpha = read_tga_layers(base_path)
    else:
        width, height, pixels = make_cap_texture(season, team, player_class)
        alpha = None
    if (width, height) != (256, 128):
        raise ValueError(f"unexpected helmet texture dimensions in {base_path}: {width}x{height}")

    style = HELMET_STYLE[season]
    class_tint = CLASS_FABRIC[player_class]
    tinted = []
    for red, green, blue in pixels:
        color = (red, green, blue)
        # The Allied helmet source has medic crosses on its shared map. Repaint
        # those red pixels for non-medics so the class-specific emblem is true.
        if team == "allied" and player_class != "medic" and red > 40 and red > green * 1.28 and red > blue * 1.20:
            color = mix_color(color, class_tint, 225)
        color = mix_color(color, style["tint"], 30)
        color = mix_color(color, class_tint, 18)
        tinted.append(color)
    pixels = tinted
    shadow = (28, 31, 30) if team == "axis" else (25, 34, 27)
    if team == "allied" and player_class != "medic":
        # Allied source art has two circular medic-cross patches. Clone nearby
        # shell pixels over them for other classes, then add their own insignia.
        for cx, source_shift in ((8, 50), (204, -60)):
            for y in range(max(0, 63 - 29), min(height, 63 + 30)):
                for x in range(max(0, cx - 29), min(width, cx + 30)):
                    if ((x - cx) * (x - cx)) / (29 * 29) + ((y - 63) * (y - 63)) / (29 * 29) <= 1.0:
                        source_x = max(0, min(width - 1, x + source_shift))
                        pixels[y * width + x] = pixels[y * width + source_x]
            draw_class_emblem(pixels, width, height, player_class, cx, 63, style["accent"], shadow, scale=2)

    # Seasonal woven band, with a dark lower seam and a narrow highlight.
    draw_rect(pixels, width, height, 0, 101, width - 1, 113, style["band"])
    draw_line(pixels, width, height, 0, 100, width - 1, 100, style["trim"], thickness=2, alpha=210)
    draw_line(pixels, width, height, 0, 114, width - 1, 114, (21, 24, 23), thickness=2, alpha=230)
    for x in range(4, width, 16):
        stitch = style["trim"] if (x // 16) % 2 else style["secondary"]
        draw_line(pixels, width, height, x, 105, x + 5, 109, stitch, alpha=210)

    draw_class_emblem(pixels, width, height, player_class, 36, 107, style["accent"], shadow)
    draw_class_emblem(pixels, width, height, player_class, 128, 107, style["trim"], shadow)
    draw_class_emblem(pixels, width, height, player_class, 220, 107, style["accent"], shadow)

    offset = CLASSES.index(player_class) * 7 + (0 if team == "allied" else 11)
    if season == "christmas":
        for x in (68 + offset, 188 - offset):
            draw_line(pixels, width, height, x - 4, 58, x + 4, 66, style["trim"], thickness=2)
            draw_line(pixels, width, height, x - 4, 66, x + 4, 58, style["trim"], thickness=2)
            draw_line(pixels, width, height, x, 55, x, 69, style["secondary"])
    elif season == "easter":
        draw_bunny_ears(pixels, width, height, style)
        for x in (72 + offset, 184 - offset):
            draw_ellipse(pixels, width, height, x, 63, 5, 8, style["accent"])
            draw_line(pixels, width, height, x - 4, 63, x + 4, 63, style["trim"], thickness=2)
            draw_line(pixels, width, height, x - 3, 59, x + 3, 59, style["secondary"])
    elif season == "halloween":
        for x in (74 + offset, 182 - offset):
            draw_ellipse(pixels, width, height, x, 63, 7, 6, style["accent"])
            draw_rect(pixels, width, height, x - 4, 62, x - 2, 64, shadow)
            draw_rect(pixels, width, height, x + 2, 62, x + 4, 64, shadow)
            draw_line(pixels, width, height, x - 3, 68, x + 3, 68, shadow, thickness=2)
    else:
        draw_sparkler(pixels, width, height, (70, 80), (101, 37), style)
        draw_sparkler(pixels, width, height, (186, 80), (155, 37), style)

    return encode_tga(width, height, pixels, alpha)


def draw_halloween_mask(pixels: list[tuple[int, int, int]], source_pixels: list[tuple[int, int, int]],
                        width: int, height: int, style: dict[str, tuple[int, int, int]]) -> None:
    """Paint a skull-like eye-and-mouth mask while leaving both eyes visible."""
    center_x, center_y = 184, 121
    mask = (34, 27, 38)
    mouth = (17, 15, 20)
    draw_ellipse(pixels, width, height, center_x, center_y, 43, 39, mask, alpha=242)
    draw_ellipse(pixels, width, height, center_x, center_y, 43, 39,
                 style["primary"], fill=False, alpha=245)

    # Restore oval eye openings from the original face map, then rim each one
    # in the seasonal orange and purple so this reads as a wearable mask.
    for eye_x in (162, 206):
        for y in range(96, 107):
            for x in range(eye_x - 10, eye_x + 11):
                if ((x - eye_x) * (x - eye_x)) / 100 + ((y - 101) * (y - 101)) / 25 <= 1.0:
                    pixels[y * width + x] = source_pixels[y * width + x]
        draw_ellipse(pixels, width, height, eye_x, 101, 12, 7,
                     style["highlight"], fill=False, alpha=245)
        draw_ellipse(pixels, width, height, eye_x, 101, 9, 4,
                     style["secondary"], fill=False, alpha=240)

    # A notched nose and barred grin turn the eye mask into a clear Halloween
    # skull costume rather than ordinary goggles or face paint.
    draw_line(pixels, width, height, 178, 117, 184, 126, mouth, thickness=3)
    draw_line(pixels, width, height, 190, 117, 184, 126, mouth, thickness=3)
    draw_ellipse(pixels, width, height, center_x, 145, 21, 9, mouth)
    draw_ellipse(pixels, width, height, center_x, 145, 22, 10,
                 style["primary"], fill=False, alpha=240)
    draw_line(pixels, width, height, center_x - 17, 145, center_x + 17, 145,
              style["highlight"], thickness=2)
    for tooth_x in range(center_x - 15, center_x + 16, 6):
        draw_line(pixels, width, height, tooth_x, 141, tooth_x, 150,
                  style["highlight"], thickness=1)
    draw_line(pixels, width, height, 145, 119, 155, 127, style["secondary"], thickness=2)
    draw_line(pixels, width, height, 223, 119, 213, 127, style["secondary"], thickness=2)


def make_head_texture(season: str, team: str, player_class: str, base_path: Path) -> bytes:
    width, height, pixels = read_tga(base_path)
    source_pixels = pixels.copy()
    if (width, height) != (256, 256):
        raise ValueError(f"unexpected HUD head texture dimensions in {base_path}: {width}x{height}")
    style = HEAD_STYLE[season]
    center = 132 if team == "allied" else 137
    primary, secondary, highlight = style["primary"], style["secondary"], style["highlight"]

    # Class-specific face paint sits on cheeks/temples, clear of the eyes and
    # mouth. Each team keeps its original face texture and identity underneath.
    if player_class == "cvops":
        draw_line(pixels, width, height, center - 20, 105, center + 6, 109, secondary, thickness=4, alpha=170)
        draw_line(pixels, width, height, center - 20, 103, center + 6, 107, highlight, thickness=1, alpha=160)
    elif player_class == "engineer":
        for offset in (0, 6, 12):
            draw_line(pixels, width, height, center - 39 + offset, 130, center - 30 + offset, 145, primary, thickness=2, alpha=195)
    elif player_class == "fieldops":
        for offset in (0, 5, 10):
            draw_line(pixels, width, height, center + 22 + offset, 124, center + 27 + offset, 129, primary, thickness=2, alpha=190)
            draw_line(pixels, width, height, center + 27 + offset, 129, center + 22 + offset, 134, primary, thickness=2, alpha=190)
    elif player_class == "medic":
        draw_rect(pixels, width, height, center - 2, 77, center + 2, 89, primary, alpha=190)
        draw_rect(pixels, width, height, center - 8, 81, center + 8, 85, primary, alpha=190)
        draw_line(pixels, width, height, center - 7, 91, center + 7, 91, highlight, alpha=160)
    else:  # soldier: paired diagonal cheek stripes
        for cheek in (center - 31, center + 23):
            draw_line(pixels, width, height, cheek, 133, cheek + 13, 146, primary, thickness=3, alpha=190)
            draw_line(pixels, width, height, cheek + 4, 131, cheek + 17, 144, secondary, thickness=2, alpha=190)

    # A small seasonal mark makes the face paint read as a holiday variant,
    # rather than only a different class stripe.
    temple = center + (31 if team == "allied" else -31)
    if season == "christmas":
        draw_line(pixels, width, height, temple - 5, 91, temple + 5, 91, secondary, thickness=2)
        draw_line(pixels, width, height, temple - 2, 86, temple + 4, 95, secondary, thickness=2)
        draw_ellipse(pixels, width, height, temple + 5, 89, 2, 2, primary)
        draw_ellipse(pixels, width, height, temple + 7, 93, 2, 2, primary)
    elif season == "easter":
        draw_ellipse(pixels, width, height, temple, 137, 5, 8, primary, alpha=185)
        draw_line(pixels, width, height, temple - 4, 137, temple + 4, 137, highlight, thickness=2)
        draw_line(pixels, width, height, temple - 3, 133, temple + 3, 133, secondary, alpha=220)
    elif season == "halloween":
        draw_halloween_mask(pixels, source_pixels, width, height, style)
    else:
        draw_star(pixels, width, height, temple, 99, 6, primary)
        draw_line(pixels, width, height, temple - 8, 99, temple + 8, 99, highlight, alpha=170)

    return encode_tga(width, height, pixels)


def skin_entries(path: Path) -> dict[str, str]:
    entries = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = SKIN_ENTRY_PATTERN.match(line)
        if match:
            value = match.group(2) or match.group(3)
            entries[match.group(1).strip().lower()] = value
    return entries


def replace_skin_surface(base_path: Path, output_path: Path, surface: str,
                         texture: str, assets: dict[Path, bytes]) -> None:
    lines = []
    found = 0
    for line in base_path.read_text(encoding="utf-8").splitlines(keepends=True):
        match = SKIN_REPLACE_PATTERN.match(line)
        if match and match.group(2).strip().lower() == surface.lower():
            found += 1
            line = f'{match.group(1)}"{texture}"{match.group(5)}' + line[match.end():]
        lines.append(line)
    if found != 1:
        raise ValueError(f"{base_path} must define exactly one {surface!r} material, found {found}")
    output_rel = output_path.relative_to(ROOT) if output_path.is_absolute() else output_path
    assets[output_rel] = "".join(lines).encode("utf-8")


def seasonal_skin_path(base_path: Path, suffix: str) -> Path:
    return base_path.with_name(f"{base_path.stem}_{suffix}.skin")


def replace_skin_materials(base_path: Path, output_path: Path, team: str, season: str, assets: dict[Path, bytes]) -> None:
    text = base_path.read_text(encoding="utf-8")
    found: set[str] = set()
    body_texture = f"models/players/temperate/seasonal/{team}/{season}_body.tga"
    legs_texture = f"models/players/temperate/seasonal/{team}/{season}_legs.tga"
    lines = []
    for line in text.splitlines(keepends=True):
        match = MATERIAL_PATTERN.match(line)
        if match:
            material = match.group(2).lower()
            found.add(material)
            texture = legs_texture if material == "l_legs" else body_texture
            line = f'{match.group(1)}{match.group(2)}{match.group(3)}"{texture}"' + line[match.end():]
        lines.append(line)
    required = {"l_legs", "u_body", "u_rthand", "u_lfthand"}
    if found != required:
        raise ValueError(f"{base_path} has unexpected seasonal material set: {sorted(found)}")
    generated = "".join(lines).rstrip("\r\n") + "\n"
    assets[output_path.relative_to(ROOT)] = generated.encode("utf-8")


def character_values(path: Path) -> dict[str, str]:
    entries = {}
    pattern = re.compile(r'^\s*([A-Za-z][A-Za-z0-9_]*)\s+"([^"]+)"')
    for line in path.read_text(encoding="utf-8").splitlines():
        match = pattern.match(line)
        if match:
            entries[match.group(1).lower()] = match.group(2)
    return entries


def skin_texture_source(path: Path, surface: str) -> Path | None:
    texture_name = skin_entries(path).get(surface.lower())
    if not texture_name:
        return None
    source = PAK / texture_name
    candidates = [source] if source.suffix else [source.with_suffix(ext) for ext in (".tga", ".jpg", ".jpeg", ".png")]
    for candidate in candidates:
        if candidate.is_file():
            if candidate.suffix.lower() != ".tga":
                raise ValueError(f"seasonal headgear source must be TGA, got {candidate}")
            return candidate
    return None


def add_seasonal_heads_and_helmets(assets: dict[Path, bytes]) -> None:
    """Create class/team-specific face paint and hat maps for all four modes."""
    for team in TEAMS:
        for player_class in CLASSES:
            body_skin = PAK / f"models/players/temperate/{team}/{player_class}/body_{player_class}.skin"
            body_entries = skin_entries(body_skin)
            accessories = []
            for accessory_key, label in (("md3_hat", "hat"), ("md3_hat2", "hat2")):
                model_name = body_entries.get(accessory_key)
                if not model_name:
                    continue
                model = Path(model_name)
                accessory_skin = PAK / model.with_name(f"{model.stem}_{player_class}.skin")
                surfaces = skin_entries(accessory_skin)
                surface_key = next((name for name in ("helmet", "helmetarmor") if name in surfaces), None)
                if not surface_key:
                    raise ValueError(f"{accessory_skin} has no supported helmet material")
                surface = "helmetArmor" if surface_key == "helmetarmor" else "helmet"
                source = skin_texture_source(accessory_skin, surface)
                accessories.append((label, accessory_skin, surface, source))

            char_file = PAK / f"characters/temperate/{team}/{player_class}.char"
            char = character_values(char_file)
            base_head_skin = PAK / char["hudheadskin"]
            head_texture = PAK / skin_entries(base_head_skin)["head"]

            for season, suffix in SEASONS:
                for label, accessory_skin, surface, source in accessories:
                    texture_label = "helmet" if label == "hat" else "helmet2"
                    texture_rel = Path("pak/models/players/temperate/seasonal") / team / f"{player_class}_{suffix}_{texture_label}.tga"
                    texture_virtual = texture_rel.relative_to(Path("pak")).as_posix()
                    assets[texture_rel] = make_helmet_texture(season, team, player_class, source)
                    seasonal_skin = Path("pak/models/players/temperate/seasonal") / team / f"{player_class}_{suffix}_{label}.skin"
                    replace_skin_surface(accessory_skin, seasonal_skin, surface, texture_virtual, assets)

                head_texture_rel = Path("pak/models/players/hud/seasonal") / team / f"{player_class}_{suffix}.tga"
                head_texture_virtual = head_texture_rel.relative_to(Path("pak")).as_posix()
                assets[head_texture_rel] = make_head_texture(season, team, player_class, head_texture)
                replace_skin_surface(
                    base_head_skin,
                    seasonal_skin_path(base_head_skin, suffix),
                    "head",
                    head_texture_virtual,
                    assets,
                )


def generated_files() -> dict[Path, bytes]:
    assets: dict[Path, bytes] = {}

    # Create shared material textures for all five player classes on both teams.
    for season, _suffix in SEASONS:
        for team in TEAMS:
            for part in ("body", "legs"):
                rel = Path(f"pak/models/players/temperate/seasonal/{team}/{season}_{part}.tga")
                assets[rel] = make_texture(season, team=team, part=part)

        for team in TEAMS:
            for player_class in CLASSES:
                base = PAK / f"models/players/temperate/{team}/{player_class}/body_{player_class}.skin"
                output = base.with_name(f"body_{player_class}_{dict(SEASONS)[season]}.skin")
                replace_skin_materials(base, output, team, season, assets)

                corpse = PAK / f"models/players/temperate/common/naked_{team}_{player_class}.skin"
                corpse_output = corpse.with_name(f"naked_{team}_{player_class}_{dict(SEASONS)[season]}.skin")
                replace_skin_materials(corpse, corpse_output, team, season, assets)

        for directory, skin_template, surface, texture_template in WEAPON_SKINS:
            skin_rel = Path("pak") / directory / skin_template.format(season=season)
            texture_virtual = Path(texture_template.format(season=season))
            texture_rel = Path("pak") / texture_virtual
            assets[texture_rel] = make_texture(season, part=texture_rel.stem)
            skin_text = f'{surface},\t"{texture_virtual.as_posix()}"\n'
            assets[skin_rel] = skin_text.encode("utf-8")

        # Health and ammo packs, supply-cabinet boxes: the pack family gets
        # larger Easter eggs so the season reads on small ground items.
        for part in ("medpack", "cabinet_health", "cabinet_ammo", "ammobox_2", "ammobox_3"):
            assets[Path(f"pak/models/multiplayer/seasonal/{part}_{season}.tga")] = make_texture(
                season, part=part, egg_scale=2.0
            )

        # The health pack skins cover the pickup, third-person and first-person
        # medpack surfaces (base-game models are not shipped for inspection).
        medpack_texture = f"models/multiplayer/seasonal/medpack_{season}.tga"
        medpack_skin = "".join(
            f'{surface},\t"{medpack_texture}"\n'
            for surface in ("MediKit_WM", "medikit_wm", "medikit_vm")
        )
        assets[Path(f"pak/models/multiplayer/medpack/seasonal_{season}.skin")] = medpack_skin.encode("utf-8")

        # Landmine marker flags: only the flag surface (Plane01) is replaced,
        # so the pole keeps the marker model's own metal shader.
        for team in TEAMS:
            flag_texture = f"models/multiplayer/seasonal/mineflag_{team}_{season}.tga"
            assets[Path("pak") / flag_texture] = make_flag_texture(season, team)
            flag_skin = f'Plane01,\t"{flag_texture}"\n'
            assets[Path(f"pak/models/multiplayer/mine_marker/seasonal_{season}_{team}.skin")] = flag_skin.encode("utf-8")

        # HUD helmet icons for the equipment row.
        for team in ("axis", "allies"):
            assets[Path(f"pak/gfx/hud/noquarter/helmet_{team}_{season}.tga")] = make_helmet_icon_texture(season, team)

    add_seasonal_heads_and_helmets(assets)
    return assets


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if generated seasonal assets are stale or missing")
    args = parser.parse_args()

    assets = generated_files()
    stale = []
    for rel, content in assets.items():
        destination = ROOT / rel
        if args.check:
            if not destination.is_file() or destination.read_bytes() != content:
                stale.append(rel.as_posix())
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)

    if stale:
        print("Seasonal assets are missing or stale; run tools/generate_seasonal_assets.py:")
        for path in stale:
            print(f"  {path}")
        return 1
    if args.check:
        print(f"Seasonal assets are current ({len(assets)} generated files).")
    else:
        print(f"Generated {len(assets)} seasonal player, head, helmet, weapon, pack, flag, and HUD files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
