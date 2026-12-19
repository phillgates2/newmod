"""Tripmine media-reference regressions, NewMod, 2026-12-11."""
import struct
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAK = ROOT / "pak"


def md3_shader_names(path):
    data = path.read_bytes()
    if len(data) < 108 or data[:4] != b"IDP3":
        raise AssertionError(f"{path} is not a complete MD3 model")
    version = struct.unpack_from("<i", data, 4)[0]
    if version != 15:
        raise AssertionError(f"{path} has unsupported MD3 version {version}")

    num_surfaces = struct.unpack_from("<i", data, 84)[0]
    surface_offset = struct.unpack_from("<i", data, 100)[0]
    if num_surfaces <= 0 or surface_offset < 108:
        raise AssertionError(f"{path} has an invalid surface table")

    shaders = set()
    for _ in range(num_surfaces):
        if surface_offset + 108 > len(data):
            raise AssertionError(f"{path} has a truncated surface header")
        num_shaders = struct.unpack_from("<i", data, surface_offset + 76)[0]
        shader_offset = struct.unpack_from("<i", data, surface_offset + 92)[0]
        surface_size = struct.unpack_from("<i", data, surface_offset + 104)[0]
        surface_end = surface_offset + surface_size
        if surface_size < 108 or surface_end > len(data):
            raise AssertionError(f"{path} has an invalid surface size")

        for index in range(num_shaders):
            shader = surface_offset + shader_offset + index * 68
            if shader + 68 > surface_end:
                raise AssertionError(f"{path} has a truncated shader table")
            name = data[shader:shader + 64].split(b"\0", 1)[0]
            shaders.add(name.decode("ascii"))
        surface_offset = surface_end
    return shaders


class TripmineMediaTests(unittest.TestCase):
    def test_weapon_definition_references_bundled_tripmine_media(self):
        definition = (PAK / "weapons/tripmine.weap").read_text()
        for path in (
            "models/multiplayer/tripmine/tripmine.md3",
            "models/multiplayer/tripmine/v_tripmine.md3",
            "icons/iconw_tripmine_1_select.tga",
            "sound/weapons/tripmine/tripmine_set.wav",
        ):
            with self.subTest(path=path):
                self.assertIn(path, definition)
                self.assertTrue((PAK / path).is_file(), path)
        self.assertNotIn("alliedMissileModel", definition)
        self.assertNotIn("axisMissileModel", definition)

    def test_md3_material_dependencies_are_resolvable(self):
        tripmine = md3_shader_names(PAK / "models/multiplayer/tripmine/tripmine.md3")
        viewmodel = md3_shader_names(PAK / "models/multiplayer/tripmine/v_tripmine.md3")
        material = "models/weapons2/tripmine/etpub_tripmine.jpg"
        base_game_hand = "models/weapons2/arms/arm_axis.jpg"

        self.assertEqual(tripmine, {material})
        self.assertEqual(viewmodel, {material, base_game_hand})
        self.assertTrue((PAK / material).is_file())
        # The hand texture is deliberately supplied by the installed base game.

    def test_selected_icon_and_set_sound_are_readable_game_media(self):
        icon = PAK / "icons/iconw_tripmine_1_select.tga"
        header = icon.read_bytes()[:18]
        self.assertEqual(len(header), 18)
        self.assertEqual(header[2], 2)  # uncompressed true-color TGA
        self.assertEqual(struct.unpack_from("<HH", header, 12), (128, 128))
        self.assertEqual(header[16], 32)

        sound = PAK / "sound/weapons/tripmine/tripmine_set.wav"
        with wave.open(str(sound), "rb") as audio:
            self.assertGreater(audio.getnchannels(), 0)
            self.assertGreater(audio.getframerate(), 0)
            self.assertGreater(audio.getnframes(), 0)

    def test_server_snapshot_and_cgame_draw_tripmine_model_and_armed_beam(self):
        server = (ROOT / "src/game/g_main.c").read_text()
        cgame = (ROOT / "src/cgame/cg_ents.c").read_text()
        weapon = (ROOT / "src/game/g_weapon.c").read_text()
        self.assertIn("G_LandmineSnapshotCallback( entityNum, clientNum )", server)
        self.assertIn("bomb->s.weapon\t\t\t\t= WP_TRIPMINE", weapon)
        self.assertIn("ent->s.modelindex2 = 1", weapon)
        self.assertIn(
            "cent->currentState.weapon == WP_TRIPMINE && cent->currentState.eType == ET_MISSILE",
            cgame,
        )
        self.assertIn("if ( s1->modelindex2 )", cgame)
        self.assertIn("CG_TripmineLaser( cent );", cgame)
        self.assertIn("VectorCopy( s1->origin2, beam.oldorigin );", cgame)

    def test_newmod_beam_and_source_attribution_are_preserved(self):
        shader = (PAK / "scripts/newmod_tripmine.shader").read_text()
        self.assertIn("map $whiteimage", shader)
        self.assertIn("rgbGen vertex", shader)
        self.assertNotIn("railcorethin_mono.tga", shader)

        credits = (PAK / "ui/credits_no_quarter.menu").read_text()
        self.assertIn("Velocity from ^8ETPub^7 forums for the tripmine model", credits)
        provenance = (ROOT / "pak/MEDIA-PROVENANCE.md").read_text()
        self.assertIn("4a89d1b7488679b08ccdf7fa815874c613151ea8", provenance)
        self.assertIn("permission confirmation", provenance)


if __name__ == "__main__":
    unittest.main()
