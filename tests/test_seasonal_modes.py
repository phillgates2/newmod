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
        match = re.match(r'\s*([^,]+),\s*"([^"]+)"', line)
        if match:
            entries[match.group(1).strip()] = match.group(2)
    return entries


def assert_valid_tga(test: unittest.TestCase, path: Path) -> None:
    data = path.read_bytes()
    test.assertGreaterEqual(len(data), 18, str(path))
    test.assertEqual(data[2], 2, str(path))  # uncompressed true-color TGA
    test.assertEqual(struct.unpack_from("<HH", data, 12), (256, 256), str(path))
    test.assertEqual(data[16], 24, str(path))
    test.assertEqual(len(data), 18 + 256 * 256 * 3, str(path))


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
        self.assertIn("PERS_NM_SEASON", active)
        self.assertIn("NM_SEASON_CHRISTMAS ? 1.10f", pmove)
        self.assertIn("G_nm_season_ammo_quantity", items)
        self.assertIn('Info_ValueForKey( info, "g_nmSeason" )', cgame)
        self.assertIn("else cgs.nmSeason = NM_SEASON_OFF", cgame)
        self.assertIn("character->seasonSkins[cgs.nmSeason]", players)
        self.assertIn(": character->skin;", players)
        self.assertIn(": character->undressedCorpseSkin;", players)
        self.assertIn("seasonSkins[cgs.nmSeason]", weapons)


if __name__ == "__main__":
    unittest.main()
