"""Animation-script weapon-token regression guard, Overzealous / Arena.ai.

The game module (qagame) parses ``animations/scripts/human_base.script`` at
startup and resolves every weapon name through ``BG_IndexForString`` against the
table that ``BG_InitWeaponStrings`` builds from ``bg_itemlist`` pickup names.
Any token that is not a registered weapon (or a ``set weapons`` define group)
is fatal: ``Com_Error(ERR_DROP, "BG_IndexForString: unknown token ...")`` and
the server crashes before admitting players.

This test mirrors that resolution WITHOUT building the native modules:
 * the registered weapon set is taken from the same source ``BG_InitWeaponStrings``
   reads (``src/game/bg_misc.c`` ``bg_itemlist`` pickup names);
 * every ``animations/scripts/*.script`` under ``pak/`` is parsed the same way
   the engine parses it -- ``set weapons <group> = a AND b AND ...`` defines are
   collected as global groups, and each ``weapons`` condition token is allowed
   only if it is a registered weapon pickup name or a previously-defined group.

It would have caught the StenMkII / Firebolt crash reported against
``overzealous-all.pk3`` (those tokens were referenced in the script but never
registered as weapons).
"""
import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEAPON_TABLE = ROOT / "src" / "game" / "bg_misc.c"
SCRIPTS_DIR = ROOT / "pak" / "animations" / "scripts"


def registered_weapon_names():
    """Return the lowercase set of weapon pickup names, as BG_InitWeaponStrings
    derives them from bg_itemlist (the pickup_name of each IT_WEAPON entry)."""
    text = WEAPON_TABLE.read_text(encoding="utf-8", errors="replace").replace("\r", "")
    names = set()
    # Each weapon item ends with an IT_WEAPON line; its pickup_name is the last
    # quoted string inside the struct block.
    for m in re.finditer(r"\{(.*?)IT_WEAPON,", text, re.S):
        quoted = re.findall(r'"([^"]*)"', m.group(1))
        if quoted:
            names.add(quoted[-1].lower())
    return names


def collect_defines(scripts):
    """Map lowercased define-group name -> list of raw token strings."""
    defines = {}
    for path in scripts:
        for line in path.read_text(encoding="utf-8", errors="replace").split("\n"):
            m = re.match(r"\s*set weapons\s+(\S+)\s*=", line)
            if m:
                defines[m.group(1).lower()] = True
    return defines


def strip_comment(line):
    # C-style // comment; the engine's tokenizer also stops at comments.
    return line.split("//", 1)[0]


def weapon_tokens_of(line, defines, valid):
    """Yield unregistered, non-group weapon tokens referenced on a line."""
    # Both ``weapons`` and ``enemy_weapon`` conditions resolve against the same
    # weapon table (an unregistered ``enemy_weapon firebolt`` crashed too).
    m = re.search(r"\b(?:enemy_weapon|weapons)\s+([^,{]+)", line)
    if not m:
        return
    part = m.group(1).split(",", 1)[0]
    for tok in re.split(r"\s+AND\s+", part, flags=re.I):
        tok = tok.strip()
        if not tok:
            continue
        low = tok.lower()
        if low in defines or low in ("none", "firing"):
            # Bare define-group reference, or engine-handled non-weapon token.
            continue
        if low not in valid:
            yield tok


class AnimScriptWeaponTokens(unittest.TestCase):
    def setUp(self):
        self.valid = registered_weapon_names()
        self.scripts = sorted(SCRIPTS_DIR.rglob("*.script"))
        self.assertGreater(len(self.scripts), 0, "no animation scripts found")
        self.defines = collect_defines(self.scripts)

    def test_weapon_table_nonempty(self):
        # Sanity: the engine must have registered the base ET weapons.
        for required in ("sten", "mp40", "luger", "knife", "panzerfaust"):
            self.assertIn(required, self.valid, f"{required} missing from weapon table")

    def test_every_weapon_token_resolves(self):
        unknown = []
        for path in self.scripts:
            for raw_line in path.read_text(encoding="utf-8", errors="replace").split("\n"):
                line = strip_comment(raw_line)
                if re.match(r"\s*set weapons", line):
                    m = re.match(r"\s*set weapons\s+\S+\s*=\s*(.+?)\s*$", line)
                    if not m:
                        continue
                    for tok in re.split(r"\s+AND\s+", m.group(1), flags=re.I):
                        tok = tok.strip()
                        if tok and tok.lower() not in self.valid:
                            unknown.append((str(path), "define", tok))
                else:
                    for tok in weapon_tokens_of(line, self.defines, self.valid):
                        unknown.append((str(path), "condition", tok))
        if unknown:
            msg = "unregistered weapon token(s) in animation scripts:\n" + "\n".join(
                f"  {kind} {tok!r} in {p}" for p, kind, tok in unknown
            )
            self.fail(msg)


if __name__ == "__main__":
    unittest.main()
