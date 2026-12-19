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

    def test_easter_helmets_get_bunny_ears_and_newyear_helmets_get_sparklers(self):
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
                        self.assertGreater(sum(pixel[:3] == ear_inner and pixel[3] > 0 for pixel in bunny_crop), 150)

                    newyear = PAK / (
                        f"models/players/temperate/seasonal/{team}/"
                        f"{player_class}_n_{texture_label}.tga"
                    )
                    spark_crop = tga_region(newyear, (90, 26, 166, 51))
                    with self.subTest(team=team, player_class=player_class, season="newyear", accessory=label):
                        self.assertGreater(sum(pixel[:3] == spark_core and pixel[3] > 0 for pixel in spark_crop), 50)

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

    def test_selected_weapon_and_ammo_pack_skin_surfaces_match_models(self):
        cases = (
            (
                "models/weapons2/thompson/thompson_3rd.md3",
                "models/weapons2/thompson/seasonal_{season}.skin",
                "thompson_mx",
            ),
            (
                "models/weapons2/mp40/mp40_3rd.md3",
                "models/weapons2/mp40/seasonal_{season}.skin",
                "mp40",
            ),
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
        self.assertIn("10% higher jumps", handler)
        self.assertIn("5% faster movement", handler)
        self.assertIn("10% lighter gravity", handler)
        self.assertIn("10% more ammunition from pickups", handler)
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
        self.assertIn("NM_SEASON_CHRISTMAS ? 1.10f", pmove)
        self.assertIn("G_nm_season_ammo_quantity", items)
        self.assertIn('Info_ValueForKey( info, "g_nmSeason" )', cgame)
        self.assertIn("case CS_SERVERINFO:", cgame)
        self.assertIn("CG_ParseServerinfo();", cgame)
        self.assertIn("else cgs.nmSeason = NM_SEASON_OFF", cgame)
        self.assertIn("character->seasonSkins[cgs.nmSeason]", players)
        self.assertIn(": character->skin;", players)
        self.assertIn(": character->undressedCorpseSkin;", players)
        self.assertIn("seasonSkins[cgs.nmSeason]", weapons)


if __name__ == "__main__":
    unittest.main()
