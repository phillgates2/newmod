"""The first-boot settings guide must list every settable cvar with its default.

overzealous-server.cfg is written once, on first start, from a C literal in
g_main.c.  The hand-written section at the top explains the settings that
matter most; everything else comes from src/game/g_defaults_cfg.h, which
tools/gen_defaults_cfg.py generates out of gameCvarTable[].

These tests pin the properties that make such a generated file safe to ship:
it stays in sync with the table, it never contains a live (uncommented) line,
and it never re-applies a value the server writes itself - server_motd0 is the
cautionary case, since its compiled default is colour-code text.
"""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("gen_defaults_cfg",
                                              ROOT / "tools" / "gen_defaults_cfg.py")
gd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gd)


class DefaultsCfgTest(unittest.TestCase):
    def test_generated_header_is_current(self):
        path = ROOT / "src" / "game" / "g_defaults_cfg.h"
        self.assertTrue(path.exists(), "run python3 tools/gen_defaults_cfg.py")
        self.assertEqual(path.read_text(), gd.render(gd.build()),
                         "src/game/g_defaults_cfg.h is stale relative to "
                         "gameCvarTable[]; run python3 tools/gen_defaults_cfg.py")

    def test_every_writable_cvar_is_covered(self):
        """Each settable cvar appears once: curated up top or in the tail."""
        curated = gd.curated_from_source() | set(gd.CURATED)
        generated = {name for name, _lit in gd.build()}
        missing = []
        for name, default, flags in gd.read_table():
            if "CVAR_ROM" in flags or "CVAR_TEMP" in flags:
                continue
            if name in gd.SKIP or name in gd.ENGINE_SKIP:
                continue
            if name not in generated and name not in curated:
                missing.append(name)
        self.assertFalse(missing, "settable cvars absent from the guide: %s" % missing)

    def test_no_cvar_is_listed_twice(self):
        rows = gd.build()
        names = [name for name, _lit in rows]
        self.assertEqual(len(names), len(set(names)), "duplicate entry in the tail")

    def test_curated_names_are_not_repeated_in_the_tail(self):
        """The hand-written lines carry recommended values, not the default."""
        curated = gd.curated_from_source()
        generated = {name for name, _lit in gd.build()}
        self.assertFalse(curated & generated,
                         "listed both by hand and generated: %s" % (curated & generated))

    def test_every_emitted_line_is_a_comment(self):
        for name, literal in gd.build():
            # literal looks like: /*:name ... */ "//set name value\n"
            m = re.search(r'"(//set [^"\\]*)\\n"$', literal)
            self.assertTrue(m, "%s emitted a non-commented line: %s" % (name, literal))
            self.assertTrue(m.group(1).startswith("//set"), name)

    def test_server_written_values_are_excluded(self):
        """server_motd0 is refreshed from the server on every client connect.

        Its compiled default is "^dNo Quarter" - colour-code text - which would
        render as a mangled message of the day if an owner uncommented it.
        """
        names = {name for name, _lit in gd.build()}
        self.assertNotIn("server_motd0", names)
        self.assertNotIn("server_motd1", names)

    def test_engine_variables_are_excluded(self):
        names = {name for name, _lit in gd.build()}
        for engine in ("URL", "dedicated", "developer", "z_serverflags"):
            self.assertNotIn(engine, names)

    def test_values_match_the_table(self):
        """Spot-check: the emitted default is the table's default."""
        # resolve macro defaults (WOF2_DEFAULT -> "4096") the way the
        # generator does, so this compares values and not C identifiers
        resolved = gd.resolve_identifiers()
        by_name = {r[0]: resolved.get(r[1], r[1]) for r in gd.read_table()}
        lit = dict(gd.build())
        # curated names carry a recommended value up top, so only the tail is
        # checked here; the table itself is checked for all of them.
        for name, expect in (("g_gametype", "2"), ("g_medics", "65"),
                             ("g_weaponsOff2", "4096")):
            self.assertEqual(by_name[name], expect, "table default changed for %s" % name)
        for name, expect in (("g_ReportFile", "reports.log"),
                             ("match_minplayers", "4"),
                             ("g_XPDecayRate", "0.0"),
                             ("skill_soldier", "20 50 90 140 200 270 350 440 540")):
            self.assertEqual(by_name[name], expect, "table default changed for %s" % name)
            self.assertIn("//set %s %s" % (name, expect), lit[name])


if __name__ == "__main__":
    unittest.main()
