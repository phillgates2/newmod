#!/usr/bin/env python3
"""Generate src/game/g_defaults_cfg.h from gameCvarTable[] in g_main.c.

The first-boot config guide (overzealous-server.cfg) already explains a handful
of settings by hand.  This tool extracts *every* cvar the game module registers
together with its compiled-in default, so the guide can list them all and the
list cannot drift away from the code.

What is emitted, per cvar:

    /*:name */ "//set NAME VALUE\n"

as a C string literal, already escaped, ready to be concatenated into the
first-start file.  Anything that must not be blindly re-set is left out; see
``wanted()`` for the exact rules.  The output is sorted by name so a diff only
shows real changes.

Usage:
    python3 tools/gen_defaults_cfg.py            # rewrite the header
    python3 tools/gen_defaults_cfg.py --check    # exit 1 when stale

The generated header is committed, so building does not need Python; this
script is the thing you re-run after touching gameCvarTable[].
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src/game/g_main.c"
OUT = ROOT / "src/game/g_defaults_cfg.h"

# Defaults that are C identifiers rather than string literals.  Resolved from
# the headers so the output shows what the engine really uses.
IDENTIFIERS = {
    "GAMEVERSION": "251",
    "OVERZEALOUS_VERSION": None,   # read from the header below
    "MATCH_MINPLAYERS": None,
    "WOF2_DEFAULT": None,
}

# Names an owner must never blindly re-apply, with the reason shown in the file.
# Each of these is skipped and replaced by a pointer to where it does belong.
SKIP = {
    # server-owned, read-only or internally derived state
    "gamename": "engine identity, set by the module",
    "gamedate": "build date, set by the module",
    "mod_version": "build identity, set by the module",
    "mod_url": "build identity, set by the module",
    "sv_cheats": "engine server setting, not a mod setting",
    "g_reset": "internal state",
    "g_restarted": "internal state",
    "g_swapteams": "internal state",
    "g_needpass": "derived from sv_privatePassword",
    "g_balancedteams": "internal state",
    "g_axiswins": "match score, kept by the server",
    "g_alliedwins": "match score, kept by the server",
    "g_oldCampaign": "campaign state",
    "g_currentCampaign": "campaign state",
    "g_currentCampaignMap": "campaign state",
    "voteFlags": "internal state",
    "g_gamestate": "internal state",
    "g_ownerGUID": "explained at the top of this file; belongs in the startup config",
    # written by the module when a client connects, so a value here would be
    # overwritten and is meaningless in a server config
    "server_motd0": "colour-code default is displayed in-game; set your own in the startup config",
    # public server identity, usually set per server rather than mod-wide
    "sv_hostname": "public server identity; set it in your startup config",
}

# Names already explained, with commentary, in the hand-written part of
# overzealous-server.cfg.  Listing them again below with only the compiled
# default would contradict the curated lines (g_gametype 6 is the recommended
# value, the compiled default is 2), so they are emitted once, up top.
CURATED = frozenset({
    "g_ownerGUID", "g_requireAdminAuth", "g_playerDB", "g_playerDBAutoInit",
    "g_playerDBStoreIP", "g_gametype", "g_maxMapsVotedFor", "g_excludedMaps",
    "g_medics", "g_slashKill", "g_slashKillCombatTime", "g_tripmines",
    "g_weaponsOff", "g_weaponsOff2", "g_countryflags",
})

# Engine-level variables the module registers or mirrors.  They are not mod
# settings: some are read before the module loads, and one (z_serverflags) is
# how g_serverInfo signals the engine, so writing it by hand is meaningless.
ENGINE_SKIP = {
    "URL": "engine: public server identity",
    "dedicated": "engine: set on the command line, never in a config",
    "developer": "engine: developer mode, set it in your startup config",
    "server_autoconfig": "engine: handled by the server binary",
    "z_serverflags": "engine: server-side flag mirror, written by the module",
    "pmove_fixed": "engine: physics timestep, set it in your startup config",
    "pmove_msec": "engine: physics timestep, set it in your startup config",
    "server_motd1": "colour-coded in-game text; set it in your startup config",
    "server_motd2": "colour-coded in-game text; set it in your startup config",
    "server_motd3": "colour-coded in-game text; set it in your startup config",
    "server_motd4": "colour-coded in-game text; set it in your startup config",
    "server_motd5": "colour-coded in-game text; set it in your startup config",
}


def read_table():
    """Return [(name, default, flags)] for every row of gameCvarTable[]."""
    src = SRC.read_text(errors="replace")
    start = src.index("cvarTable_t\t\tgameCvarTable[] =")
    i = src.index("{", start)
    depth = 0
    j = i
    while True:
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                break
        j += 1
    table = src[i:j + 1]
    # comments would otherwise contribute braces and commas
    table = re.sub(r"/\*.*?\*/", "", table, flags=re.S)
    table = re.sub(r"//[^\n]*", "", table)

    rows = []
    for m in re.finditer(
            r'\{\s*[^,{}]*,\s*"([^"]*)"\s*,\s*'
            r'(?:"((?:[^"\\]|\\.)*)"|([A-Za-z_][A-Za-z0-9_]*))\s*,\s*'
            r'([^,{}]*(?:\([^)]*\))?[^,{}]*)', table):
        name = m.group(1)
        default = m.group(2) if m.group(2) is not None else m.group(3)
        flags = m.group(4).strip()
        rows.append((name, default, flags))
    return rows


def resolve_identifiers():
    headers = "\n".join(p.read_text(errors="replace")
                        for p in (ROOT / "src/game").glob("*.h"))
    values = {}
    m = re.search(r'#define\s+OVERZEALOUS_VERSION\s+"([^"]*)"', headers)
    values["OVERZEALOUS_VERSION"] = m.group(1) if m else "0"
    for name in ("MATCH_MINPLAYERS", "WOF2_DEFAULT"):
        m = re.search(r'#define\s+%s\s+"([^"]*)"' % name, headers)
        if not m:
            raise SystemExit("gen_defaults_cfg: %s not found in headers" % name)
        values[name] = m.group(1)
    return values


def wanted(name, default, flags):
    """True when this row belongs in the first-boot settings guide."""
    if name in SKIP:
        return False
    if "CVAR_ROM" in flags:          # read-only: cannot be set
        return False
    if "CVAR_TEMP" in flags:         # transient state, gone at map change
        return False
    if name in ENGINE_SKIP:
        return False
    if name in CURATED:              # already listed above, with commentary
        return False
    return True


def unescape_c_value(text):
    """Turn the table's C string literal contents into a plain value."""
    out = []
    i = 0
    while i < len(text):
        c = text[i]
        if c == "\\" and i + 1 < len(text):
            n = text[i + 1]
            out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}.get(n, n))
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def curated_from_source():
    """Names the hand-written part of the guide already sets.

    Read straight out of the C literal so the curated list and the generator
    cannot drift apart: add a ``//set name`` line up top and it drops out of
    the generated tail automatically.
    """
    src = SRC.read_text(errors="replace")
    start = src.index("static const char *serverGuide =")
    end = src.index("static const char *pubGuide")
    return set(re.findall(r"//set ([A-Za-z_][A-Za-z0-9_]*)", src[start:end]))


def build():
    resolved = resolve_identifiers()
    curated = curated_from_source() | set(CURATED)
    rows = read_table()
    lines = []
    seen = set()
    for name, default, flags in rows:
        if name in curated:
            continue
        if not wanted(name, default, flags):
            continue
        if name in seen:
            # One registration per name is what the module relies on; a second
            # one would arm the cvar and change its default behind our back.
            raise SystemExit("gen_defaults_cfg: %s registered twice" % name)
        seen.add(name)
        if default in IDENTIFIERS:
            value = resolved.get(default, IDENTIFIERS.get(default) or "")
            if not value:
                raise SystemExit("gen_defaults_cfg: cannot resolve %s" % default)
        else:
            value = unescape_c_value(default)
        # A value containing a double quote cannot be quoted safely; none do,
        # but flag it loudly rather than emit a broken line.
        if '"' in value or "\n" in value:
            print("gen_defaults_cfg: skipping %s (unquotable value)" % name,
                  file=sys.stderr)
            continue
        setting = "//set %s %s" % (name, value) if value else "//set %s" % name
        escaped = setting.replace("\\", "\\\\").replace('"', '\\"')
        lines.append((name, '/*:%-32s*/ "%s\\n"' % (name, escaped)))
    lines.sort()
    return lines


HEADER = '''/* Generated by tools/gen_defaults_cfg.py from gameCvarTable[] in
 * src/game/g_main.c - do not edit by hand.  Re-run:
 *
 *     python3 tools/gen_defaults_cfg.py
 *
 * Every entry is a commented "set" line carrying the compiled-in default, so
 * overzealous-server.cfg can list all %(count)d settings a server owner may
 * change.  Read-only, internal and per-server identity cvars are deliberately
 * left out; see SKIP in the generator.
 */
#ifndef G_DEFAULTS_CFG_H
#define G_DEFAULTS_CFG_H

#define G_DEFAULTS_CFG_ROWS \\
'''


def render(fn):
    body = ""
    for i, (name, literal) in enumerate(fn):
        body += literal
        if i != len(fn) - 1:
            body += " \\\n"
    body += "\n"
    return HEADER % {"count": len(fn)} + body + "\n#endif\n"


def main(argv):
    fn = build()
    text = render(fn)
    if "--check" in argv:
        if not OUT.exists() or OUT.read_text() != text:
            print("src/game/g_defaults_cfg.h is stale; run "
                  "python3 tools/gen_defaults_cfg.py", file=sys.stderr)
            return 1
        print("src/game/g_defaults_cfg.h is up to date (%d settings)" % len(fn))
        return 0
    OUT.write_text(text)
    print("wrote %s (%d settings)" % (OUT.relative_to(ROOT), len(fn)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
