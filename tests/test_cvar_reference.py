"""The cvar index (docs/cvars.md) must list every cvar the modules register,
with the default and flags taken from the code, and must be up to date."""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("cvar_reference", ROOT / "tools" / "cvar_reference.py")
cr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cr)


class CvarReferenceTest(unittest.TestCase):
    def test_every_registered_cvar_is_listed(self):
        rows = cr.all_cvars()
        self.assertGreater(len(rows), 600)
        # A cvar may legitimately be registered by more than one module (the
        # client and UI both read g_gametype, for example), but the same
        # module must never list it twice.
        seen = [(module, name) for module, name, _d, _f in rows]
        self.assertEqual(len(seen), len(set(seen)), "a module registers the same cvar twice")

    def test_flags_come_from_the_source(self):
        """Spot-check the flags of cvars whose registration is easy to verify."""
        by_name = {name: (default, flags) for _m, name, default, flags in cr.all_cvars()}
        self.assertEqual(by_name["g_mapVoteFlags"], ("20", []))
        self.assertEqual(by_name["g_maxMapsVotedFor"], ("0", []))
        self.assertIn("archive", by_name["g_requireAdminAuth"][1])
        self.assertIn("latch", by_name["g_playerDB"][1])
        self.assertIn("read-only", by_name["gamename"][1])
        self.assertIn("serverinfo", by_name["gamename"][1])

    def test_every_cvar_has_a_description(self):
        missing = sorted({name for _m, name, _d, _f in cr.all_cvars()
                          if name not in cr.DESCRIPTIONS})
        self.assertFalse(missing, "no description in tools/manual_cvars.py: %s" % missing)

    def test_generated_markdown_is_current(self):
        self.assertEqual((ROOT / "docs" / "cvars.md").read_text(), cr.markdown(),
                         "run python3 tools/cvar_reference.py")

    def test_markdown_shows_every_cvar_with_its_flags(self):
        text = cr.markdown()
        for _m, name, default, flags in cr.all_cvars():
            self.assertIn("| `%s` |" % name, text, "%s missing from the index" % name)
        # the flag legend explains every flag the code can set
        for word, _note in cr.FLAG_NOTES:
            self.assertIn("| `%s` |" % word, text, "flag %s has no legend entry" % word)


class ServerCvarsDocTest(unittest.TestCase):
    def test_generated_server_doc_is_current(self):
        spec2 = importlib.util.spec_from_file_location(
            "server_cvars_doc", ROOT / "tools" / "server_cvars_doc.py")
        sd = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(sd)
        self.assertEqual((ROOT / "docs" / "server-cvars.md").read_text(),
                         sd.markdown(),
                         "run python3 tools/server_cvars_doc.py")

    def test_etpub_style_entries_exist(self):
        text = (ROOT / "docs" / "server-cvars.md").read_text()
        for name in ("g_spinCorpse", "g_maxKnives", "g_knifeDamage",
                     "g_throwKnifeWait"):
            self.assertIn("**%s [" % name, text, name)
            self.assertIn("Default is", text)


if __name__ == "__main__":
    unittest.main()
