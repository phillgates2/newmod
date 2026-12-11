"""The first-boot settings guide must list every registered cvar.

overzealous-server.cfg is written once, on first start, from a C literal in
g_main.c.  The hand-written section at the top explains the settings that
matter most; everything else comes from src/game/g_defaults_cfg.h, which
tools/gen_defaults_cfg.py generates out of gameCvarTable[].

The generated part covers *every* cvar the module registers, split into
sections: ordinary settings as "//set name value", and the rest (read-only,
transient, engine, startup-only, match state) as "// name" under a heading
that says a set command will not take.

These tests pin the properties that make such a generated file safe to ship:
it stays in sync with the table, it never contains a live (uncommented) line,
and read-only entries are shown without a value so they cannot be mistaken for
something to paste.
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


def all_rows(fn):
    for key, rows in fn.items():
        for row in rows:
            yield key, row


class DefaultsCfgTest(unittest.TestCase):
    def test_generated_header_is_current(self):
        path = ROOT / "src" / "game" / "g_defaults_cfg.h"
        self.assertTrue(path.exists(), "run python3 tools/gen_defaults_cfg.py")
        self.assertEqual(path.read_text(), gd.render(gd.build()),
                         "src/game/g_defaults_cfg.h is stale relative to "
                         "gameCvarTable[]; run python3 tools/gen_defaults_cfg.py")

    def test_every_registered_cvar_appears(self):
        """Nothing is silently dropped except the four identity/omit rows."""
        curated = gd.curated_from_source() | set(gd.CURATED)
        listed = {row[0] for _k, row in all_rows(gd.build())}
        omitted = {name for name, _d, _f in gd.read_table()
                   if gd.KIND.get(name) == "omit"}
        missing = [name for name, _d, _f in gd.read_table()
                   if name not in listed and name not in curated
                   and name not in omitted]
        self.assertFalse(missing, "registered cvars absent from the guide: %s" % missing)

    def test_read_only_cvars_are_listed_without_a_value(self):
        """CVAR_ROM entries must appear, and must not look settable."""
        fn = gd.build()
        readonly = {row[0] for row in fn["readonly"]}
        self.assertTrue(readonly, "no read-only section generated")
        for name, _value, style, flags in fn["readonly"]:
            self.assertIn("CVAR_ROM", flags, "%s is not read-only" % name)
            self.assertEqual(style, "show", "%s should not offer a value" % name)
            # the emitted line is "// name", never "//set name"
            self.assertNotIn("//set", gd.emit_line(name, "", style))

    def test_no_cvar_is_listed_twice(self):
        names = [row[0] for _k, row in all_rows(gd.build())]
        self.assertEqual(len(names), len(set(names)), "duplicate entry")

    def test_curated_names_are_not_repeated(self):
        """The hand-written lines carry recommended values, not the default."""
        curated = gd.curated_from_source()
        listed = {row[0] for _k, row in all_rows(gd.build())}
        self.assertFalse(curated & listed,
                         "listed both by hand and generated: %s" % (curated & listed))

    def test_prose_does_not_register_a_cvar(self):
        """The heading says '//set name value'; that must not curate 'name'."""
        self.assertNotIn("name", gd.curated_from_source())

    def test_every_emitted_line_is_a_comment(self):
        for key, (name, _value, style, _flags) in all_rows(gd.build()):
            text = gd.emit_line(name, "1", style)
            self.assertTrue(text.startswith("//"), "%s emitted a live line: %s" % (name, text))
            self.assertNotIn("\n", text)

    def test_server_motd_is_marked_startup_not_settable_in_place(self):
        """server_motd0 is listed for reference but must not be pasted.

        The default is colour-coded text that the server rewrites from the
        connected client, so it is shown under the startup heading without a
        settable line.
        """
        fn = gd.build()
        startup = {row[0]: row for row in fn["startup"]}
        self.assertIn("server_motd0", startup)
        name, value, style, _flags = startup["server_motd0"]
        self.assertEqual(style, "show")
        self.assertEqual(value, "^2Overzealous Gamers")
        # and it must not be offered as a "set" line anywhere
        for _k, (n, _v, st, _f) in all_rows(fn):
            if n == "server_motd0":
                self.assertNotEqual(st, "set")

    def test_engine_variables_are_sectioned_not_omitted(self):
        fn = gd.build()
        engine = {row[0] for row in fn["engine"]}
        for name in ("URL", "dedicated", "developer", "z_serverflags"):
            self.assertIn(name, engine)

    def test_values_match_the_table(self):
        """Spot-check: the emitted default is the table's default."""
        resolved = gd.resolve_identifiers()
        by_name = {r[0]: resolved.get(r[1], r[1]) for r in gd.read_table()}
        lines = {row[0]: gd.emit_line(row[0], row[1], row[2])
                 for _k, row in all_rows(gd.build())}
        for name, expect in (("g_gametype", "2"), ("g_medics", "65"),
                             ("g_weaponsOff2", "4096")):
            self.assertEqual(by_name[name], expect, "table default changed for %s" % name)
        for name, expect in (("g_ReportFile", "reports.log"),
                             ("match_minplayers", "4"),
                             ("g_XPDecayRate", "0.0"),
                             ("skill_soldier", "20 50 90 140 200 270 350 440 540")):
            self.assertEqual(by_name[name], expect, "table default changed for %s" % name)
            self.assertIn("//set %s %s" % (name, expect), lines[name])


if __name__ == "__main__":
    unittest.main()
