"""Seasonal-mode gameplay, renderer and media regressions."""
from __future__ import annotations

import re
import struct
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAK = ROOT / "pak"
SEASONS = {
    "christmas": "c",
    "easter": "e",
    "halloween": "h",
    "newyear": "n",
}
CLASSES = ("cvops", "engineer", "fieldops", "medic", "soldier")
TEAMS = ("allied", "axis")


def md3_surface_materials(path: Path) -> dict[str, set[str]]:
    data = path.read_bytes()
    if len(data) < 108 or data[:4] != b"IDP3" or struct.unpack_from("<i", data, 4)[0] != 15:
        raise AssertionError(f"{path} is not a complete MD3 model")
    surface_count, offset = struct.unpack_from("<i", data, 84)[0], struct.unpack_from("<i", data, 100)[0]
    surfaces: dict[str, set[str]] = {}
    for _ in range(surface_count):
        if offset + 108 > len(data):
            raise AssertionError(f"{path} has a truncated surface header")
        name = data[offset + 4:offset + 68].split(b"\0", 1)[0].decode("ascii")
        shader_count = struct.unpack_from("<i", data, offset + 76)[0]
        shader_offset = struct.unpack_from("<i", data, offset + 92)[0]
        size = struct.unpack_from("<i", data, offset + 104)[0]
        end = offset + size
        if size < 108 or end > len(data):
            raise AssertionError(f"{path} has an invalid surface size")
        materials = set()
        for index in range(shader_count):
            shader = offset + shader_offset + index * 68
            if shader + 68 > end:
                raise AssertionError(f"{path} has a truncated shader table")
            materials.add(data[shader:shader + 64].split(b"\0", 1)[0].decode("ascii"))
        surfaces[name] = materials
        offset = end
    return surfaces


def skin_entries(path: Path) -> dict[str, str]:
    entries = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r'^\s*([^,]+?),\s*(?:"([^"]+)"|([^,\s]+))', line)
        if match:
            entries[match.group(1).strip()] = match.group(2) or match.group(3)
    return entries


def assert_valid_tga(test: unittest.TestCase, path: Path, dimensions: tuple[int, int] = (256, 256)) -> None:
    data = path.read_bytes()
    width, height = dimensions
    test.assertGreaterEqual(len(data), 18, str(path))
    test.assertEqual(data[2], 2, str(path))  # uncompressed true-color TGA
    test.assertEqual(struct.unpack_from("<HH", data, 12), dimensions, str(path))
    test.assertIn(data[16], (24, 32), str(path))
    test.assertEqual(len(data), 18 + width * height * (data[16] // 8), str(path))


def tga_region(path: Path, bounds: tuple[int, int, int, int]) -> list[tuple[int, int, int, int]]:
    """Return a top-left-oriented RGBA crop without requiring an image library."""
    data = path.read_bytes()
    width, height = struct.unpack_from("<HH", data, 12)
    bytes_per_pixel = data[16] // 8
    left, top, right, bottom = bounds
    pixels = []
    for y in range(top, bottom):
        file_y = y if data[17] & 0x20 else height - 1 - y
        for x in range(left, right):
            file_x = width - 1 - x if data[17] & 0x10 else x
            offset = 18 + data[0] + (file_y * width + file_x) * bytes_per_pixel
            pixels.append((data[offset + 2], data[offset + 1], data[offset],
                           data[offset + 3] if bytes_per_pixel == 4 else 255))
    return pixels


class SeasonalModeTests(unittest.TestCase):
    def test_generated_seasonal_media_is_current(self):
        subprocess.run(
            [sys.executable, str(ROOT / "tools/generate_seasonal_assets.py"), "--check"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )

    def test_all_allied_and_axis_player_classes_have_complete_season_skins(self):
        required_materials = {"l_legs", "u_body", "u_rthand", "u_lfthand"}
        for team in TEAMS:
            for player_class in CLASSES:
                base = PAK / f"models/players/temperate/{team}/{player_class}/body_{player_class}.skin"
                for season, suffix in SEASONS.items():
                    with self.subTest(team=team, player_class=player_class, season=season):
                        variant = base.with_name(f"body_{player_class}_{suffix}.skin")
                        self.assertTrue(variant.is_file(), variant)
                        entries = skin_entries(variant)
                        self.assertTrue(required_materials.issubset(entries), variant)
                        body = f"models/players/temperate/seasonal/{team}/{season}_body.tga"
                        legs = f"models/players/temperate/seasonal/{team}/{season}_legs.tga"
                        if player_class == "cvops" and season == "halloween":
                            # Halloween covert ops swap their uniform for
                            # near-black phantom cloth (eyes and pants only).
                            body = f"models/players/temperate/seasonal/{team}/halloween_cvops_body.tga"
                        self.assertEqual(entries["u_body"], body)
                        self.assertEqual(entries["u_rthand"], body)
                        self.assertEqual(entries["u_lfthand"], body)
                        self.assertEqual(entries["l_legs"], legs)
                        self.assertTrue((PAK / body).is_file(), body)
                        self.assertTrue((PAK / legs).is_file(), legs)

                    corpse = PAK / f"models/players/temperate/common/naked_{team}_{player_class}_{suffix}.skin"
                    with self.subTest(team=team, player_class=player_class, season=season, corpse=True):
                        corpse_entries = skin_entries(corpse)
                        self.assertTrue(required_materials.issubset(corpse_entries), corpse)
                        self.assertEqual(corpse_entries["u_body"], body)
                        self.assertEqual(corpse_entries["l_legs"], legs)
                        self.assertLess(len(corpse.relative_to(PAK).as_posix()) + 1, 64)

    def test_seasonal_textures_are_valid_and_distinct_by_team_and_season(self):
        hashes = set()
        for team in TEAMS:
            for season in SEASONS:
                for part in ("body", "legs"):
                    path = PAK / f"models/players/temperate/seasonal/{team}/{season}_{part}.tga"
                    assert_valid_tga(self, path)
                    hashes.add(path.read_bytes())
        self.assertEqual(len(hashes), len(TEAMS) * len(SEASONS) * 2)

    def test_all_teams_and_classes_have_seasonal_heads_and_helmet_variants(self):
        head_textures = set()
        helmet_textures = set()
        helmet2_textures = set()
        for team in TEAMS:
            for player_class in CLASSES:
                body_skin = PAK / f"models/players/temperate/{team}/{player_class}/body_{player_class}.skin"
                body_entries = skin_entries(body_skin)
                character_file = PAK / f"characters/temperate/{team}/{player_class}.char"
                character_values = {}
                for line in character_file.read_text(encoding="utf-8").splitlines():
                    match = re.match(r'\s*([A-Za-z][A-Za-z0-9_]*)\s+"([^"]+)"', line)
                    if match:
                        character_values[match.group(1).lower()] = match.group(2)
                base_head_skin = PAK / character_values["hudheadskin"]
                base_head_texture = PAK / skin_entries(base_head_skin)["head"]

                for season, suffix in SEASONS.items():
                    with self.subTest(team=team, player_class=player_class, season=season, media="head"):
                        head_skin = base_head_skin.with_name(f"{base_head_skin.stem}_{suffix}.skin")
                        self.assertTrue(head_skin.is_file(), head_skin)
                        head_entries = skin_entries(head_skin)
                        self.assertIn("head", head_entries)
                        head_texture = PAK / head_entries["head"]
                        self.assertTrue(head_texture.is_file(), head_texture)
                        self.assertNotEqual(head_texture.read_bytes(), base_head_texture.read_bytes())
                        assert_valid_tga(self, head_texture)
                        head_textures.add(head_texture.read_bytes())

                    for attachment, label, texture_label in (
                        ("md3_hat", "hat", "helmet"),
                        ("md3_hat2", "hat2", "helmet2"),
                    ):
                        with self.subTest(team=team, player_class=player_class, season=season, media=label):
                            model_name = body_entries[attachment]
                            model = Path(model_name)
                            base_accessory_skin = PAK / model.with_name(f"{model.stem}_{player_class}.skin")
                            base_accessory_entries = skin_entries(base_accessory_skin)
                            surface = next(
                                key for key in base_accessory_entries
                                if key.lower() in ("helmet", "helmetarmor")
                            )
                            self.assertIn(surface, md3_surface_materials(PAK / model_name))
                            seasonal_skin = PAK / (
                                f"models/players/temperate/seasonal/{team}/"
                                f"{player_class}_{suffix}_{label}.skin"
                            )
                            self.assertTrue(seasonal_skin.is_file(), seasonal_skin)
                            seasonal_entries = skin_entries(seasonal_skin)
                            self.assertIn(surface, seasonal_entries)
                            texture = seasonal_entries[surface]
                            self.assertTrue(texture.endswith(f"{player_class}_{suffix}_{texture_label}.tga"), texture)
                            texture_path = PAK / texture
                            self.assertTrue(texture_path.is_file(), texture_path)
                            assert_valid_tga(self, texture_path, (256, 128))
                            if label == "hat2":
                                tga_data = texture_path.read_bytes()
                                self.assertEqual(tga_data[16], 32)
                                self.assertEqual(tga_data[17] & 0x0F, 8)
                                alpha = tga_data[21::4]
                                self.assertEqual(min(alpha), 0)
                                self.assertGreater(max(alpha), 0)
                            if label == "hat":
                                helmet_textures.add(texture_path.read_bytes())
                            else:
                                helmet2_textures.add(texture_path.read_bytes())

        combinations = len(TEAMS) * len(CLASSES) * len(SEASONS)
        self.assertEqual(len(head_textures), combinations)
        self.assertEqual(len(helmet_textures), combinations)
        self.assertEqual(len(helmet2_textures), combinations)

    def test_easter_helmets_drop_painted_ears_and_newyear_helmets_get_sparklers(self):
        """Easter ears ride above the crown as the easter_ears accessory
        mesh, so the helmet dome stays clean of painted inner ears; New
        Year helmets keep their painted sparklers."""
        ear_inner = (205, 143, 176)
        spark_core = (255, 240, 184)
        for team in TEAMS:
            for player_class in CLASSES:
                for label, texture_label in (("hat", "helmet"), ("hat2", "helmet2")):
                    easter = PAK / (
                        f"models/players/temperate/seasonal/{team}/"
                        f"{player_class}_e_{texture_label}.tga"
                    )
                    bunny_crop = tga_region(easter, (100, 2, 156, 55))
                    with self.subTest(team=team, player_class=player_class, season="easter", accessory=label):
                        self.assertEqual(
                            sum(pixel[:3] == ear_inner and pixel[3] > 0 for pixel in bunny_crop), 0,
                            "the easter dome must not double the easter_ears mesh with paint")

                    newyear = PAK / (
                        f"models/players/temperate/seasonal/{team}/"
                        f"{player_class}_n_{texture_label}.tga"
                    )
                    spark_crop = tga_region(newyear, (90, 26, 166, 51))
                    with self.subTest(team=team, player_class=player_class, season="newyear", accessory=label):
                        self.assertGreater(sum(pixel[:3] == spark_core and pixel[3] > 0 for pixel in spark_crop), 50)

    def test_easter_bunny_ears_model_and_wiring(self):
        """Easter adds a tall, splayed bunny-ears mesh above the helmet on
        players and on the HUD portrait, with cream-and-pink fur."""
        ears_md3 = PAK / "models/players/temperate/seasonal/easter_ears.md3"
        surfaces = md3_surface_materials(ears_md3)
        self.assertEqual(set(surfaces), {"helmet"})
        self.assertEqual(surfaces["helmet"], {"models/players/temperate/seasonal/easter_ears.tga"})
        data = ears_md3.read_bytes()
        self.assertEqual(struct.unpack_from("<i", data, 4)[0], 15)  # shipped md3 version
        self.assertEqual(struct.unpack_from("<i", data, 76)[0], 1)  # single frame
        frame = struct.unpack_from("<10f", data, 108)
        self.assertGreater(frame[4], 5.5, "the ears must splay wide of the crown")
        self.assertGreater(frame[5], 18.0, "the tips must rise a helmet-height above the crown")

        skin = PAK / "models/players/temperate/seasonal/easter_ears.skin"
        self.assertEqual(skin_entries(skin)["helmet"], "models/players/temperate/seasonal/easter_ears.tga")
        texture = PAK / "models/players/temperate/seasonal/easter_ears.tga"
        assert_valid_tga(self, texture, (64, 64))
        self.assertEqual(tga_region(texture, (16, 32, 17, 33))[0][:3], (205, 143, 176))

        main = (ROOT / "src/cgame/cg_main.c").read_text()
        players = (ROOT / "src/cgame/cg_players.c").read_text()
        draw = (ROOT / "src/cgame/cg_draw.c").read_text()
        local = (ROOT / "src/cgame/cg_local.h").read_text()
        self.assertIn('"models/players/temperate/seasonal/ears_axis_%s.md3"', main)
        self.assertIn('"models/players/temperate/seasonal/ears_allied_%s.md3"', main)
        self.assertIn('"models/players/temperate/seasonal/easter_ears.skin"', main)
        self.assertIn("easterEarsModels[2][NUM_PLAYER_CLASSES]", local)
        self.assertIn("NM_SEASON_EASTER && ( i == ACC_HAT || i == ACC_MOUTH2 )", players)
        self.assertIn("cgs.media.easterEarsModels[ci->team == TEAM_ALLIES ? 1 : 0][ci->cls]", players)
        self.assertIn("cgs.media.easterEarsModels[cgs.clientinfo[cg.snap->ps.clientNum].team == TEAM_ALLIES ? 1 : 0][cls]", draw)

        for team in ("allies", "axis"):
            icon = PAK / f"gfx/hud/noquarter/helmet_{team}_easter.tga"
            pixels = tga_region(icon, (0, 0, 32, 32))
            with self.subTest(team=team):
                self.assertGreater(sum(pixel[:3] == (205, 143, 176) for pixel in pixels), 8,
                                   "the Easter HUD icon must draw the bunny ears")

    def test_every_halloween_head_has_a_visible_face_mask(self):
        for team in TEAMS:
            for player_class in CLASSES:
                character_file = PAK / f"characters/temperate/{team}/{player_class}.char"
                character_values = {}
                for line in character_file.read_text(encoding="utf-8").splitlines():
                    match = re.match(r'\s*([A-Za-z][A-Za-z0-9_]*)\s+"([^"]+)"', line)
                    if match:
                        character_values[match.group(1).lower()] = match.group(2)
                base_skin = PAK / character_values["hudheadskin"]
                base_texture = PAK / skin_entries(base_skin)["head"]
                halloween_skin = base_skin.with_name(f"{base_skin.stem}_h.skin")
                halloween_texture = PAK / skin_entries(halloween_skin)["head"]
                original_face = tga_region(base_texture, (141, 80, 228, 164))
                masked_face = tga_region(halloween_texture, (141, 80, 228, 164))
                changed_pixels = sum(
                    1 for original, masked in zip(original_face, masked_face)
                    if sum(abs(original[channel] - masked[channel]) for channel in range(3)) > 60
                )
                with self.subTest(team=team, player_class=player_class):
                    self.assertGreater(changed_pixels, 1500)

    def test_halloween_masks_are_class_specific(self):
        """Five classes wear five different Halloween masks per team: soldier
        skull, medic ghost, engineer pumpkin, field ops clown, covert ops
        phantom."""
        face_bounds = (141, 80, 228, 164)
        for team in TEAMS:
            faces = {}
            for player_class in CLASSES:
                path = PAK / f"models/players/hud/seasonal/{team}/{player_class}_h.tga"
                faces[player_class] = tuple(tga_region(path, face_bounds))
            for first in CLASSES:
                for second in CLASSES:
                    if first < second:
                        with self.subTest(team=team, first=first, second=second):
                            self.assertNotEqual(faces[first], faces[second])

    def test_halloween_cvops_phantom_renders_eyes_and_pants(self):
        """Covert ops render as a phantom: near-black uniform, the face sunk
        into shadow with only the eye glow, and the seasonal pants kept."""
        for team in TEAMS:
            with self.subTest(team=team, media="body"):
                body = PAK / f"models/players/temperate/seasonal/{team}/halloween_cvops_body.tga"
                assert_valid_tga(self, body)
                brightest = max(max(pixel[:3]) for pixel in tga_region(body, (0, 0, 256, 256)))
                self.assertLess(brightest, 40, "phantom cloth must read as black")
            with self.subTest(team=team, media="legs"):
                legs = skin_entries(PAK / f"models/players/temperate/{team}/cvops/body_cvops_h.skin")["l_legs"]
                self.assertEqual(legs, f"models/players/temperate/seasonal/{team}/halloween_legs.tga")
            with self.subTest(team=team, media="head"):
                head = skin_entries(PAK / f"models/players/hud/{team}_cvops_h.skin")["head"]
                face = tga_region(PAK / head, (141, 80, 228, 164))
                dark = sum(1 for pixel in face if max(pixel[:3]) < 45)
                glow = sum(1 for pixel in face
                           if pixel[0] > 180 and 80 < pixel[1] < 180 and pixel[2] < 160)
                self.assertGreater(dark, 6000, "the face must sink into shadow")
                self.assertGreater(glow, 60, "both eyes must keep their amber glow")
        self.assertNotEqual(
            (PAK / "models/players/temperate/seasonal/allied/halloween_cvops_body.tga").read_bytes(),
            (PAK / "models/players/temperate/seasonal/axis/halloween_cvops_body.tga").read_bytes(),
        )
        players = (ROOT / "src/cgame/cg_players.c").read_text()
        self.assertIn("NM_SEASON_HALLOWEEN && ci->cls == PC_COVERTOPS", players)
        self.assertIn("i != ACC_WEAPON && i != ACC_WEAPON2", players)

    def test_each_class_has_its_own_head_and_helmet_shape(self):
        """Every player class gets its own santa hat and bunny ears: a
        separate mesh per class, the same helmet surface and skin, and a
        silhouette that differs from the other classes."""
        classes = ("soldier", "medic", "engineer", "fieldops", "cvops")
        for stem, teams in (("ears", ("axis", "allied")),):
            for team in teams:
                blobs = {}
                for player_class in classes:
                    name = f"{stem}_{team}_{player_class}" if team else f"{stem}_{player_class}"
                    md3 = PAK / f"models/players/temperate/seasonal/{name}.md3"
                    self.assertTrue(md3.exists(), md3)
                    self.assertEqual(set(md3_surface_materials(md3)), {"helmet"})
                    self.assertEqual(struct.unpack_from("<i", md3.read_bytes(), 76)[0], 1)  # single frame
                    blobs[player_class] = md3.read_bytes()
                self.assertEqual(len(set(blobs.values())), len(classes),
                                 f"{stem} {team}: every class needs a distinct mesh")
                if team in (None, "axis"):
                    self.assertEqual(blobs["soldier"], (PAK / f"models/players/temperate/seasonal/{'easter_ears' if stem == 'ears' else stem}.md3").read_bytes(),
                                     f"{stem}: the soldier mesh is the original shape")

    def test_christmas_pack_headgear_and_axis_head(self):
        """Christmas uses the X-Mas pack: one helmet mesh for allied classes, tinted per
        class, and one pack head mesh for axis. Every class on a team wears the same mesh."""
        base = PAK / "models/players/xmas"
        helmet = base / "allied/helmet.md3"
        self.assertEqual(set(md3_surface_materials(helmet)), {"helmet", "ball", "inside"})
        self.assertEqual(struct.unpack_from("<i", helmet.read_bytes(), 76)[0], 1)  # single frame
        for player_class in ("soldier", "medic", "engineer", "fieldops", "cvops"):
            skin = base / f"allied/helmet_{player_class}.skin"
            entries = skin_entries(skin)
            self.assertEqual(set(entries), {"helmet", "ball", "inside"})
            for surface, path in entries.items():
                self.assertEqual(path, f"models/players/xmas/allied/helmet_{player_class}")
            tga = (base / f"allied/helmet_{player_class}.tga").read_bytes()
            self.assertEqual(struct.unpack_from("<HH", tga, 12), (128, 128))  # width, height

        head = base / "axis/head.md3"
        self.assertEqual(set(md3_surface_materials(head)), {"head", "tuno", "hana", "mimi"})
        axis_skin = skin_entries(base / "axis/axis.skin")
        self.assertEqual(set(axis_skin), {"head", "tuno", "hana", "mimi"})
        for path in axis_skin.values():
            self.assertTrue((PAK / (path + ".tga")).exists(), path)

        main = (ROOT / "src/cgame/cg_main.c").read_text()
        players = (ROOT / "src/cgame/cg_players.c").read_text()
        draw = (ROOT / "src/cgame/cg_draw.c").read_text()
        ents = (ROOT / "src/cgame/cg_ents.c").read_text()
        local = (ROOT / "src/cgame/cg_local.h").read_text()
        self.assertIn('"models/players/xmas/allied/helmet.md3"', main)
        self.assertIn('"models/players/xmas/allied/helmet_%s.skin"', main)
        self.assertIn('"models/players/xmas/axis/head.md3"', main)
        self.assertIn('"models/players/xmas/axis/axis.skin"', main)
        self.assertIn("xmasHatSkins[2][NUM_PLAYER_CLASSES]", local)
        self.assertIn("xmasAxisHeadModel", local)
        self.assertIn("ci->team == TEAM_ALLIES && cgs.media.xmasHatModels[1][ci->cls]", players)
        self.assertIn("cgs.media.xmasAxisHeadModel", players)
        self.assertIn("cgs.media.xmasAxisHeadModel", draw)
        self.assertIn("cgs.media.xmasHatModels[1][cls]", draw)
        self.assertIn("cgs.media.xmasHatModels[1][PC_SOLDIER]", ents)

        # Every referenced path must fit the engine's MAX_QPATH (63 characters plus terminator).
        for rel in ("models/players/xmas/allied/helmet.md3", "models/players/xmas/axis/head.md3"):
            self.assertLessEqual(len(rel), 63)

        icon = PAK / "gfx/hud/noquarter/helmet_axis_christmas.tga"
        red = sum(1 for pixel in tga_region(icon, (0, 0, 32, 32))
                  if pixel[0] > 150 and pixel[1] < 90 and pixel[2] < 90)
        self.assertGreater(red, 120, "the Christmas HUD icon must draw the red hat")

    def test_renderer_selects_seasonal_hud_heads_and_helmets(self):
        character = (ROOT / "src/game/bg_public.h").read_text()
        registration = (ROOT / "src/cgame/cg_character.c").read_text()
        players = (ROOT / "src/cgame/cg_players.c").read_text()
        self.assertIn("seasonHudheadSkins[NM_SEASON_COUNT]", character)
        self.assertIn("seasonAccSkins[NM_SEASON_COUNT][ACC_MAX]", character)
        self.assertIn('seasonTeam = strstr( characterDef.mesh, "/axis/" )', registration)
        self.assertIn("seasonHudheadSkins[season] = trap_R_RegisterSkin", registration)
        self.assertIn("seasonAccSkins[season][cg_headAccessories[i].index] = trap_R_RegisterSkin", registration)
        self.assertIn("headCharacter->seasonHudheadSkins[cgs.nmSeason]", players)
        self.assertIn("character->seasonAccSkins[cgs.nmSeason][i]", players)

        # The HUD face portrait mirrors the same seasonal picks, the
        # santa-hat swap, the bunny ears and the Halloween phantom gate.
        draw = (ROOT / "src/cgame/cg_draw.c").read_text()
        self.assertIn("headcharacter->seasonHudheadSkins[cgs.nmSeason]", draw)
        self.assertIn("character->seasonAccSkins[cgs.nmSeason][hatIndex]", draw)
        self.assertIn("cgs.nmSeason == NM_SEASON_CHRISTMAS && team == TEAM_ALLIES && cgs.media.xmasHatModels[1][cls]", draw)
        self.assertIn("cgs.media.easterEarsModels[cgs.clientinfo[cg.snap->ps.clientNum].team == TEAM_ALLIES ? 1 : 0][cls]", draw)
        self.assertIn("NM_SEASON_HALLOWEEN && cgs.clientinfo[cg.snap->ps.clientNum].cls == PC_COVERTOPS", draw)

    def test_christmas_mine_markers_are_the_sackmines_pack(self):
        """Christmas mines draw the Sackmines (Santa sack) marker: the pack's landmine surface
        with team sack textures; the skins reference textures that exist."""
        base = PAK / "models/multiplayer/xmas/mine_marker"
        for model in ("allied_marker.md3", "axis_marker.md3"):
            self.assertEqual(set(md3_surface_materials(base / model)), {"landmine"})
        for skin_name, texture in (("allied.skin", "sack_allied.jpg"), ("axis.skin", "sack_axis.jpg")):
            entries = skin_entries(base / skin_name)
            self.assertEqual(set(entries), {"landmine"})
            self.assertTrue((base / texture).exists(), texture)
            self.assertEqual(entries["landmine"], f"models/multiplayer/xmas/mine_marker/{texture}")
        self.assertFalse((PAK / "scripts/xmas_mine_markers.shader").exists())

        ents = (ROOT / "src/cgame/cg_ents.c").read_text()
        main = (ROOT / "src/cgame/cg_main.c").read_text()
        self.assertIn("cgs.nmSeason == NM_SEASON_CHRISTMAS && cgs.media.xmasMineMarkerModels[s1->otherEntityNum2 ? 1 : 0]", ents)
        self.assertIn('"models/multiplayer/xmas/mine_marker/allied_marker.md3"', main)
        self.assertIn('"models/multiplayer/xmas/mine_marker/axis.skin"', main)
        for rel in ("models/multiplayer/xmas/mine_marker/allied_marker.md3",
                    "models/multiplayer/xmas/mine_marker/axis.skin"):
            self.assertLessEqual(len(rel), 63)

    def test_christmas_pack_pickups_and_santa_shell_are_season_gated(self):
        """Santa Shell, the X-Mas medpack and ammo pack are Christmas-only: each model's skin
        covers every surface, each texture exists, and cgame gates them on the Christmas season."""
        cases = (
            ("mortar/mortar_shell.md3", "mortar/mortar_shell.skin", {"Sphere02", "Regroup04"}),
            ("medpack/medpack_pickup.md3", "medpack/medpack.skin", {"MediKit_WM", "ribbon"}),
            ("ammopack/ammopack_pickup.md3", "ammopack/ammopack.skin", {"ammo"}),
        )
        base = PAK / "models/multiplayer/xmas"
        for model, skin, surfaces in cases:
            self.assertEqual(set(md3_surface_materials(base / model)), surfaces, model)
            entries = skin_entries(base / skin)
            self.assertEqual(set(entries), surfaces, skin)
            for texture in entries.values():
                self.assertTrue((PAK / texture).exists(), texture)

        main = (ROOT / "src/cgame/cg_main.c").read_text()
        ents = (ROOT / "src/cgame/cg_ents.c").read_text()
        for model in ("mortar/mortar_shell.md3", "medpack/medpack_pickup.md3", "ammopack/ammopack_pickup.md3"):
            self.assertIn(f'"models/multiplayer/xmas/{model}"', main)
        self.assertIn("cgs.nmSeason == NM_SEASON_CHRISTMAS && cgs.media.xmasMortarShellModel", ents)
        self.assertIn("cgs.nmSeason == NM_SEASON_CHRISTMAS && cgs.media.xmasMedpackModel", ents)
        self.assertIn("cgs.nmSeason == NM_SEASON_CHRISTMAS && cgs.media.xmasAmmopackModel", ents)

    def test_christmas_wand_blade_and_snowball_are_cosmetic_and_season_gated(self):
        """The fairy-wand blade (first-person knife part) and the snowball grenade projectile
        are Christmas-only cosmetic swaps; their skins cover the meshes and the textures exist."""
        base = PAK / "models/multiplayer/xmas"
        for model, skin, surfaces in (
            ("wand/v_knife_barrel_wand.md3", "wand/wand.skin", {"v_knife_barrel"}),
            ("snowball/snowball.md3", "snowball/snowball.skin", {"snowball"}),
        ):
            self.assertEqual(set(md3_surface_materials(base / model)), surfaces, model)
            entries = skin_entries(base / skin)
            self.assertEqual(set(entries), surfaces, skin)
            for texture in entries.values():
                self.assertTrue((PAK / texture).exists(), texture)

        main = (ROOT / "src/cgame/cg_main.c").read_text()
        ents = (ROOT / "src/cgame/cg_ents.c").read_text()
        weapons = (ROOT / "src/cgame/cg_weapons.c").read_text()
        self.assertIn('"models/multiplayer/xmas/wand/v_knife_barrel_wand.md3"', main)
        self.assertIn('"models/multiplayer/xmas/snowball/snowball.md3"', main)
        self.assertIn("cgs.nmSeason == NM_SEASON_CHRISTMAS && cgs.media.xmasSnowballModel", ents)
        self.assertIn("cgs.nmSeason == NM_SEASON_CHRISTMAS && cgs.media.xmasWandBladeModel", weapons)

    def test_halloween_axis_helmet_textures_come_from_the_halloween_pack(self):
        """Halloween axis helmets for engineer, fieldops, medic and soldier use the Halloween pack
        textures (same 256x128 layout as before); the Halloween skins still point at them."""
        seasonal = PAK / "models/players/temperate/seasonal/axis"
        for cls in ("engineer", "fieldops", "medic", "soldier"):
            texture = seasonal / f"{cls}_h_helmet.tga"
            assert_valid_tga(self, texture, (256, 128))
            skin = seasonal / f"{cls}_h_hat.skin"
            self.assertIn(f"models/players/temperate/seasonal/axis/{cls}_h_helmet.tga", skin.read_text(encoding="utf-8"))

    def test_selected_weapon_and_ammo_pack_skin_surfaces_match_models(self):
        cases = (
            (
                "models/multiplayer/ammopack/ammopack.md3",
                "models/multiplayer/ammopack/seasonal_{season}.skin",
                "AmmoBox_WM",
            ),
            (
                "models/multiplayer/ammopack/ammopack_pickup.md3",
                "models/multiplayer/ammopack/seasonal_{season}.skin",
                "AmmoBox_WM",
            ),
        )
        for model, skin_template, surface in cases:
            materials = md3_surface_materials(PAK / model)
            self.assertIn(surface, materials, model)
            for season in SEASONS:
                skin = PAK / skin_template.format(season=season)
                with self.subTest(model=model, season=season):
                    entries = skin_entries(skin)
                    self.assertIn(surface, entries)
                    self.assertTrue((PAK / entries[surface]).is_file(), entries[surface])
                    assert_valid_tga(self, PAK / entries[surface])

    def test_gameplay_command_console_and_client_sync_are_wired(self):
        shrubbot = (ROOT / "src/game/g_shrubbot.c").read_text()
        console = (ROOT / "src/game/g_svcmds.c").read_text()
        handler = (ROOT / "src/game/g_newmod.c").read_text()
        active = (ROOT / "src/game/g_active.c").read_text()
        server = (ROOT / "src/game/g_main.c").read_text()
        commands = (ROOT / "src/game/g_cmds.c").read_text()
        pmove = (ROOT / "src/game/bg_pmove.c").read_text()
        items = (ROOT / "src/game/g_items.c").read_text()
        combat = (ROOT / "src/game/g_combat.c").read_text()
        cgame = (ROOT / "src/cgame/cg_servercmds.c").read_text()
        players = (ROOT / "src/cgame/cg_players.c").read_text()
        weapons = (ROOT / "src/cgame/cg_weapons.c").read_text()

        self.assertIn('"season",', shrubbot)
        self.assertIn('!Q_stricmp(cmd, "!season")', console)
        self.assertIn("trap_Argc()", handler)
        self.assertIn("trap_Argv(1, action, sizeof(action))", handler)
        self.assertIn("G_nm_season_from_name", handler)
        for name in SEASONS:
            self.assertIn(f'"{name}"', handler)
        self.assertIn("35% higher jumps with cushioned landings", handler)
        self.assertIn("20% faster movement and 30% higher jumps", handler)
        self.assertIn("35% lighter gravity with ghost landings", handler)
        self.assertIn("25% more ammunition and 25% harder hits", handler)
        self.assertIn('&g_nmSeason, "g_nmSeason", "off", CVAR_SERVERINFO', server)
        self.assertIn("cv->vmCvar == &g_nmSeason", server)
        self.assertIn("level.nmSeason = season;", server)
        self.assertIn("if (oldSeason != season) G_nm_season_kill_players();", server)
        self.assertIn("if (changed) G_nm_season_kill_players();", handler)
        self.assertIn("G_nm_season_kill_player(player);", handler)
        self.assertIn("void G_nm_season_kill_player", commands)
        self.assertIn("Cmd_Kill_f_internal(ent, qtrue);", commands)
        self.assertIn("if (!seasonReset) {", commands)
        self.assertIn("!seasonReset && g_fear.integer", commands)
        self.assertIn("PERS_NM_SEASON", active)
        self.assertIn("NM_SEASON_CHRISTMAS ? 1.35f", pmove)
        self.assertIn("NM_SEASON_EASTER ? 1.30f", pmove)
        self.assertIn("client->ps.gravity *= 0.65f", active)
        self.assertIn("client->ps.speed *= 1.20f", active)
        self.assertIn("level.nmSeason != NM_SEASON_CHRISTMAS && level.nmSeason != NM_SEASON_HALLOWEEN", active)
        self.assertIn("quantity += quantity / 4", items)
        self.assertIn("level.nmSeason == NM_SEASON_NEWYEAR && damage > 0", combat)
        self.assertIn('Info_ValueForKey( info, "g_nmSeason" )', cgame)
        self.assertIn("case CS_SERVERINFO:", cgame)
        self.assertIn("CG_ParseServerinfo();", cgame)
        self.assertIn("else cgs.nmSeason = NM_SEASON_OFF", cgame)
        self.assertIn("character->seasonSkins[cgs.nmSeason]", players)
        self.assertIn(": character->skin;", players)
        self.assertIn(": character->undressedCorpseSkin;", players)
        self.assertIn("seasonSkins[cgs.nmSeason]", weapons)

    @staticmethod
    def _egg_pixel_count(path: Path) -> int:
        """Count pixels painted with the generator's Easter egg palette."""
        egg_colors = {(198, 151, 177), (194, 174, 115), (122, 166, 157), (201, 193, 157)}
        data = path.read_bytes()
        width, height = struct.unpack_from("<HH", data, 12)
        bytes_per_pixel = data[16] // 8
        count = 0
        for index in range(width * height):
            offset = 18 + data[0] + index * bytes_per_pixel
            blue, green, red = data[offset], data[offset + 1], data[offset + 2]
            if (red, green, blue) in egg_colors:
                count += 1
        return count

    def test_health_packs_and_supply_boxes_follow_the_season(self):
        """The pack family (health, ammo, cabinets) all carries season art."""
        weapons = (ROOT / "src/cgame/cg_weapons.c").read_text()
        ents = (ROOT / "src/cgame/cg_ents.c").read_text()
        local = (ROOT / "src/cgame/cg_local.h").read_text()
        shaders = (ROOT / "pak/scripts/meyer.shader").read_text()

        self.assertIn('{ WP_MEDKIT, "models/multiplayer/medpack/seasonal_%s.skin" }', weapons)
        self.assertIn("seasonBoxShaders[NM_SEASON_COUNT][2]", local)
        self.assertIn("cg_weapons[item->giTag].seasonBoxShaders[cgs.nmSeason][seasonBox]", ents)
        self.assertIn("cabinetInfo[type].seasonShaders[cgs.nmSeason]", ents)
        self.assertIn("seasonShaders[NM_SEASON_COUNT]", ents)
        # item_health_large renders through cg_items but must still pick up the
        # medpack seasonal skin when its model matches the medpack pickup.
        self.assertIn("ent.hModel == cg_weapons[WP_MEDKIT].weaponModel[W_PU_MODEL].model[0]", ents)

        textures = set()
        for season in SEASONS:
            with self.subTest(season=season, media="medpack skin"):
                skin = PAK / f"models/multiplayer/medpack/seasonal_{season}.skin"
                self.assertTrue(skin.is_file(), skin)
                # The base-game medpack models are resolved from the runtime
                # pk3, so the skin lists the known pickup/view/world surfaces.
                skin_text = skin.read_text(encoding="utf-8")
                self.assertIn("MediKit_WM", skin_text)
                self.assertIn("medikit_wm", skin_text)
                self.assertIn("medikit_vm", skin_text)
                entries = skin_entries(skin)
                texture = PAK / entries["medikit_wm"]
                self.assertTrue(texture.is_file(), texture)
                self.assertEqual(entries["medikit_vm"], entries["medikit_wm"])
                assert_valid_tga(self, texture)
                textures.add(texture.read_bytes())

            for part in ("medpack", "cabinet_health", "cabinet_ammo", "ammobox_2", "ammobox_3"):
                with self.subTest(season=season, media=part):
                    texture = PAK / f"models/multiplayer/seasonal/{part}_{season}.tga"
                    assert_valid_tga(self, texture)
                    textures.add(texture.read_bytes())

            for shader in (
                f"models/multiplayer/seasonal/ammobox_2_{season}",
                f"models/multiplayer/seasonal/ammobox_3_{season}",
                f"models/multiplayer/seasonal/cabinet_ammo_{season}",
                f"models/multiplayer/seasonal/cabinet_health_{season}",
            ):
                with self.subTest(season=season, media=shader):
                    self.assertIn(shader, shaders)

        self.assertEqual(len(textures), len(SEASONS) * 5)

    def test_mine_marker_flags_follow_the_season(self):
        """Each season reskins only the flag surface of the mine marker."""
        weapons = (ROOT / "src/cgame/cg_weapons.c").read_text()
        ents = (ROOT / "src/cgame/cg_ents.c").read_text()
        local = (ROOT / "src/cgame/cg_local.h").read_text()

        self.assertIn("mineFlagSeasonSkins[NM_SEASON_COUNT][2]", local)
        self.assertIn("mineFlagSeasonSkins[season][team] = skin", weapons)
        self.assertIn("mine_marker/seasonal_%s_%s.skin", weapons)
        self.assertIn("cgs.media.mineFlagSeasonSkins[cgs.nmSeason][s1->otherEntityNum2 ? 1 : 0]", ents)

        materials = md3_surface_materials(PAK / "models/multiplayer/mine_marker/allied_marker.md3")
        self.assertIn("Plane01", materials)
        materials = md3_surface_materials(PAK / "models/multiplayer/mine_marker/axis_marker.md3")
        self.assertIn("Plane01", materials)

        textures = set()
        for season in SEASONS:
            for team in TEAMS:
                with self.subTest(season=season, team=team):
                    skin = PAK / f"models/multiplayer/mine_marker/seasonal_{season}_{team}.skin"
                    self.assertTrue(skin.is_file(), skin)
                    entries = skin_entries(skin)
                    self.assertIn("Plane01", entries)
                    texture = PAK / entries["Plane01"]
                    self.assertTrue(texture.is_file(), texture)
                    assert_valid_tga(self, texture)
                    textures.add(texture.read_bytes())
        self.assertEqual(len(textures), len(SEASONS) * len(TEAMS))

    def test_helmet_pickup_and_hud_icon_follow_the_season(self):
        """The ground helmet and the HUD helmet icon are seasonal too."""
        ents = (ROOT / "src/cgame/cg_ents.c").read_text()
        main = (ROOT / "src/cgame/cg_main.c").read_text()
        draw = (ROOT / "src/cgame/cg_draw.c").read_text()
        local = (ROOT / "src/cgame/cg_local.h").read_text()
        shaders = (ROOT / "pak/scripts/meyer.shader").read_text()

        self.assertIn("character->seasonAccSkins[cgs.nmSeason][ACC_HAT]", ents)
        self.assertIn("item->giTag == PW_HELMET && cgs.nmSeason", ents)
        self.assertIn("hudHelmetSeason[NM_SEASON_COUNT][2]", local)
        self.assertIn("cgs.media.hudHelmetSeason[season][team] = trap_R_RegisterShaderNoMip", main)
        self.assertIn("cgs.media.hudHelmetSeason[cgs.nmSeason][helmetIndex]", draw)

        for team in ("axis", "allies"):
            for season in SEASONS:
                with self.subTest(team=team, season=season):
                    icon = PAK / f"gfx/hud/noquarter/helmet_{team}_{season}.tga"
                    assert_valid_tga(self, icon, (32, 32))
                    self.assertNotEqual(
                        icon.read_bytes(),
                        (PAK / f"gfx/hud/noquarter/helmet_{team}.tga").read_bytes(),
                    )
                    self.assertIn(f"gfx/hud/noquarter/helmet_{team}_{season}", shaders)

    def test_easter_packs_and_flags_carry_egg_motifs(self):
        """Easter turns the pack family and the mine flags into decorated eggs."""
        cases = {
            "models/multiplayer/seasonal/medpack_easter.tga": 1500,
            "models/multiplayer/seasonal/cabinet_health_easter.tga": 1500,
            "models/multiplayer/seasonal/cabinet_ammo_easter.tga": 1500,
            "models/multiplayer/seasonal/ammobox_2_easter.tga": 1500,
            "models/multiplayer/seasonal/ammobox_3_easter.tga": 1500,
            "models/multiplayer/seasonal/ammobox_easter.tga": 300,
            "models/multiplayer/seasonal/mineflag_allied_easter.tga": 400,
            "models/multiplayer/seasonal/mineflag_axis_easter.tga": 400,
        }
        for relative, minimum in cases.items():
            with self.subTest(media=relative):
                count = self._egg_pixel_count(PAK / relative)
                self.assertGreater(count, minimum, f"{relative} has only {count} egg pixels")

    def test_seasonal_shader_wiring_is_registered_on_map_load(self):
        """Seasonal media registers at init and again on a season change."""
        main = (ROOT / "src/cgame/cg_main.c").read_text()
        servercmds = (ROOT / "src/cgame/cg_servercmds.c").read_text()
        ents = (ROOT / "src/cgame/cg_ents.c").read_text()
        self.assertIn("CG_RegisterSeasonalWeaponSkins();", main)
        self.assertIn("CG_SetupCabinets();", main)
        self.assertIn("CG_RegisterSeasonalWeaponSkins();", servercmds)
        self.assertIn('va( "models/multiplayer/seasonal/cabinet_%s_%s"', ents)


if __name__ == "__main__":
    unittest.main()


class QpathLengthTests(unittest.TestCase):
    """Engine paths are limited to MAX_QPATH (64 bytes including the terminator).
    Longer model names fail to register silently, so allied ears went missing."""

    def test_seasonal_model_paths_fit_qpath(self):
        root = PAK / "models"
        for md3 in (root / "players" / "temperate" / "seasonal").glob("*.md3"):
            rel = md3.relative_to(PAK).as_posix()
            self.assertLessEqual(len(rel), 63, f"{rel} exceeds MAX_QPATH")

