"""Animation-script structural token guard, Overzealous / Arena.ai, 2026-12-04.

``BG_AnimParseAnimScript`` resolves every state, movement type and event name
in ``animations/scripts/*.script`` through ``BG_IndexForString`` with
``allowFail == qfalse``. An unknown name is an ERR_DROP during level load:

    BG_IndexForString: unknown token 'anim_mt_revive':
        (animations/scripts/human_base.script, line 102)

The packaged script came from No Quarter beta 1.0.2 media, which used names
(``anim_mt_revive``, ``defending``, ``pain_head`` ...) that the game code's
tables never defined. This test reads the string tables straight from
``src/game/bg_animation.c`` and checks the script against them without needing
a native build. ``tests/anim_script_parser.c`` (run by test_regressions.py)
does the same through the real compiled parser.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BG_ANIMATION = ROOT / "src" / "game" / "bg_animation.c"
SCRIPTS_DIR = ROOT / "pak" / "animations" / "scripts"


def string_table(name):
    """Return the uppercase string set of an animStringItem_t table."""
    text = BG_ANIMATION.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"animStringItem_t\s+" + re.escape(name) + r"\s*\[\]\s*=\s*\{(.*?)\};", text, re.S)
    if not m:
        raise AssertionError(f"{name} not found in {BG_ANIMATION}")
    body = re.sub(r"//[^\n]*", "", m.group(1))
    return {s.upper() for s in re.findall(r'\{\s*"([^"]*)"', body)}


def strip_comments(text):
    """Remove /* */ and // comments the way COM_ParseExt skips them, keeping
    newlines so reported line numbers stay accurate."""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def tokens(text):
    """Yield (token, line) using the brace/whitespace split the parser uses."""
    for lineno, line in enumerate(text.split("\n"), 1):
        for tok in re.findall(r"[{}]|[^\s{}]+", line):
            yield tok, lineno


def structural_names(path):
    """Yield (kind, name, line) for the names the parser looks up by table:
    STATE types, movetypes (ANIMATIONS / CANNED_ANIMATIONS) and events."""
    text = strip_comments(path.read_text(encoding="latin-1").replace("\r", ""))
    modes = string_table("animParseModesStr")
    mode = None
    depth = 0
    expect_state = False
    for tok, line in tokens(text):
        up = tok.upper()
        if depth == 0 and up in modes:
            mode = up
            continue
        if tok == "{":
            depth += 1
            continue
        if tok == "}":
            depth -= 1
            continue
        if mode in ("ANIMATIONS", "CANNED_ANIMATIONS"):
            if expect_state:
                yield "state", tok, line
                expect_state = False
            elif depth == 0 and up == "STATE":
                expect_state = True
            elif depth == 1:
                yield "movetype", tok, line
                # the movetype line has no other tokens before '{'
        elif mode == "EVENTS" and depth == 0:
            yield "event", tok, line


def condition_values(path, condition):
    """Yield (value, line) for every ``<condition> a AND b`` in the script."""
    text = strip_comments(path.read_text(encoding="latin-1").replace("\r", ""))
    pattern = re.compile(r"(?:^|,)\s*" + re.escape(condition) + r"\s+([^,{\n]+)", re.I)
    for lineno, line in enumerate(text.split("\n"), 1):
        if re.match(r"\s*set\s", line, re.I):
            continue
        for m in pattern.finditer(line):
            for value in re.split(r"\s+AND\s+", m.group(1).strip(), flags=re.I):
                if value:
                    yield value, lineno


class AnimScriptStructuralTokens(unittest.TestCase):
    def setUp(self):
        self.scripts = sorted(SCRIPTS_DIR.rglob("*.script"))
        self.assertGreater(len(self.scripts), 0, "no animation scripts found")
        self.tables = {
            "state": string_table("animStateStr"),
            "movetype": string_table("animMoveTypesStr"),
            "event": string_table("animEventTypesStr"),
        }

    def test_tables_parsed(self):
        self.assertIn("RESUSCITATION", self.tables["movetype"])
        self.assertIn("COMBAT", self.tables["state"])
        self.assertIn("FIREWEAPON", self.tables["event"])

    def test_states_movetypes_and_events_resolve(self):
        unknown = []
        for path in self.scripts:
            for kind, name, line in structural_names(path):
                if name.upper() not in self.tables[kind]:
                    unknown.append(f"  {kind} {name!r} at {path.relative_to(ROOT)}:{line}")
        if unknown:
            self.fail("animation script names unknown to bg_animation.c (fatal ERR_DROP):\n" + "\n".join(unknown))

    def test_movetype_condition_values_resolve(self):
        unknown = []
        for path in self.scripts:
            text = path.read_text(encoding="latin-1")
            groups = {m.lower() for m in re.findall(r"^\s*set\s+movetype\s+(\S+)", text, re.M | re.I)}
            for value, line in condition_values(path, "movetype"):
                if value.upper() not in self.tables["movetype"] and value.lower() not in groups:
                    unknown.append(f"  movetype {value!r} at {path.relative_to(ROOT)}:{line}")
        if unknown:
            self.fail("unknown movetype condition value(s):\n" + "\n".join(unknown))


if __name__ == "__main__":
    unittest.main()
