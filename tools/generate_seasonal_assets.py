#!/usr/bin/env python3
"""Generate deterministic seasonal player, weapon, and ammo-pack skins.

Run from any directory with:
    python3 tools/generate_seasonal_assets.py
Use --check to verify the generated media is current.
"""

from __future__ import annotations

import argparse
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


def add_seasonal_motifs(pixels: list[tuple[int, int, int]], rng: random.Random, season: str, weapon: bool) -> None:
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
        for _ in range(13 if weapon else 19):
            cx, cy = rng.randrange(12, SIZE - 12), rng.randrange(12, SIZE - 12)
            rx, ry = rng.randrange(3, 6), rng.randrange(5, 9)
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


def make_texture(season: str, *, team: str | None = None, part: str = "weapon") -> bytes:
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

    add_seasonal_motifs(pixels, rng, season, weapon)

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
        print(f"Generated {len(assets)} seasonal player, weapon, and ammo-pack files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
