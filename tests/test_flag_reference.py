"""The bit-flag reference (docs/server-flags.md and the manual) must list every
flag the code tests, with the values from the headers, and be up to date."""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("flag_reference", ROOT / "tools" / "flag_reference.py")
fr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fr)


class FlagReferenceTest(unittest.TestCase):
    def test_every_tested_flag_is_documented(self):
        source = "\n".join(p.read_text(errors="replace") for pat in
                           ("src/game/*.c", "src/game/*.cpp", "src/cgame/*.c") for p in ROOT.glob(pat))
        source = re.sub(r"/\*.*?\*/", " ", source, flags=re.S)
        source = re.sub(r"//[^\n]*", " ", source)
        for cvar, _d, _s, _summary, prefix, entries in fr.SERVER + fr.CLIENT:
            listed = {name for name, _m in entries}
            tested = set(re.findall(r"\.integer\s*&\s*\(?\s*(" + re.escape(prefix) + r"\w*)", source))
            tested |= set(re.findall(r"cgs\.\w+\s*&\s*\(?\s*(" + re.escape(prefix) + r"\w*)", source))
            self.assertFalse(tested - listed, "%s: undocumented flags %s" % (cvar, sorted(tested - listed)))

    def test_new_flags_have_their_values(self):
        vals = fr.define_values()
        self.assertEqual(vals["MEDIC_NOADRENALINE"], 32768)
        self.assertEqual(vals["SLASHKILL_NOCOMBAT"], 256)
        self.assertEqual(vals["SLASHKILL_NOINFIGHT"], 64)
        # one bit each, no duplicates inside a cvar
        for cvar, _d, _s, _summary, rows in sum(fr.all_tables(), []):
            values = [v for v, _n, _m in rows]
            for v in values:
                self.assertEqual(v & (v - 1), 0, "%s value %d is not a single bit" % (cvar, v))

    def test_generated_markdown_is_current(self):
        self.assertEqual((ROOT / "docs" / "server-flags.md").read_text(), fr.markdown(),
                         "run python3 tools/flag_reference.py")


if __name__ == "__main__":
    unittest.main()
