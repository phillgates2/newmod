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

# Why a row is listed in a particular section, or left out entirely.  The
# guide covers every registered cvar: writable ones under "settings", and the
# rest under headings that say plainly whether a value can be set at all.
#
#   ""              writable: an ordinary setting, shown as "//set name value"
#   "readonly"      CVAR_ROM: the module owns it, a set command has no effect
#   "temp"          CVAR_TEMP: transient, dropped at the next map change
#   "engine"        read by the engine before the module loads, or written by it
#   "startup"       meaningfully set only before the first map (identity/MOTD)
#   "owned"         written by the server from client or match state
#   "omit"          not a config value at all
KIND = {
    # --- read-only: registered with CVAR_ROM
    # (handled automatically from the flags, listed here only for clarity)

    # --- engine-level: the module registers or mirrors these
    "URL": "engine",
    "dedicated": "engine",
    "developer": "engine",
    "server_autoconfig": "engine",
    "z_serverflags": "engine",
    "pmove_fixed": "engine",
    "pmove_msec": "engine",
    "sv_cheats": "engine",
    "gamename": "omit",
    "gamedate": "omit",
    "mod_version": "omit",
    "mod_url": "omit",

    # --- identity and text: only meaningful in the startup config, because the
    #     module rewrites them from the connected client / match state
    "server_motd0": "startup",
    "server_motd1": "startup",
    "server_motd2": "startup",
    "startup": "engine",
    "server_motd3": "startup",
    "server_motd4": "startup",
    "server_motd5": "startup",
    "sv_hostname": "startup",
    "g_ownerGUID": "startup",

    # --- server writes these itself from match or client state
    "g_reset": "owned",
    "g_restarted": "owned",
    "g_swapteams": "owned",
    "g_needpass": "owned",
    "g_balancedteams": "owned",
    "g_axiswins": "owned",
    "g_alliedwins": "owned",
    "g_oldCampaign": "owned",
    "g_currentCampaign": "owned",
    "g_currentCampaignMap": "owned",
    "voteFlags": "owned",
    "g_gamestate": "owned",
}

# Names already explained, with commentary, in the hand-written part of the
# guide.  They are not repeated in the generated tail: two //set lines for one
# cvar, carrying different numbers, is a trap for whoever edits the file.
CURATED = frozenset()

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


def kind_of(name, flags):
    """Section this row belongs to; "" means an ordinary writable setting."""
    if name in KIND:
        return KIND[name]
    if "CVAR_ROM" in flags:          # read-only: a set command has no effect
        return "readonly"
    if "CVAR_TEMP" in flags:         # transient: gone at the next map change
        return "temp"
    return ""


SECTION_TITLES = {
    "": None,                        # written by the caller, keeps the cvar
    "readonly": "Read-only (set by the module; listed for completeness)",
    "temp": "Transient state (reset every map, not saved)",
    "engine": "Engine variables (set these in the startup config, not here)",
    "startup": "Identity and text (set these in the startup config)",
    "owned": "Match state (written by the server while it runs)",
}


def build():
    """Return {section: [(name, value, style, flags)]} for the whole table.

    ``style`` is "set" for a value that can actually be assigned, or "show"
    for a read-only variable, which is commented without a value so it cannot
    be mistaken for something an owner may paste.
    """
    resolved = resolve_identifiers()
    curated = curated_from_source() | set(CURATED)
    out = {key: [] for key in SECTION_TITLES}
    seen = set()
    for name, default, flags in read_table():
        if name in curated:              # already explained by hand, up top
            continue
        kind = kind_of(name, flags)
        if kind == "omit":
            continue
        if name in seen:
            raise SystemExit("gen_defaults_cfg: %s registered twice" % name)
        seen.add(name)
        if default in IDENTIFIERS:
            value = resolved.get(default)
            if value is None:
                raise SystemExit("gen_defaults_cfg: cannot resolve %s" % default)
        else:
            value = unescape_c_value(default)
        if '"' in value or "\n" in value:
            raise SystemExit("gen_defaults_cfg: %s has an unquotable value" % name)
        style = "set" if kind == "" else "show"
        out[kind].append((name, value, style, flags))
    for rows in out.values():
        rows.sort()
    return out


def emit_line(name, value, style):
    """One commented line, as a C string literal, already escaped."""
    if style == "set":
        text = "//set %s %s" % (name, value) if value else "//set %s" % name
    else:
        text = "// %s" % name
    return text.replace("\\", "\\\\").replace('"', '\\"') + "\\n"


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
    # Only count a line that also carries a value. Prose in the heading
    # ("//set name value") describes the format and must not register "name"
    # as a curated cvar, so bare placeholder words are ignored.
    PLACEHOLDERS = {"name", "value", "cvar", "setting", "number"}
    names = set()
    for m in re.finditer(r'//set ([A-Za-z_][A-Za-z0-9_]*) ([^\\"\n]+)', src[start:end]):
        cvar = m.group(1)
        if cvar in PLACEHOLDERS:
            continue
        names.add(cvar)
    return names


HEADER = """/* Generated by tools/gen_defaults_cfg.py from gameCvarTable[] in
 * src/game/g_main.c - do not edit by hand.  Re-run:
 *
 *     python3 tools/gen_defaults_cfg.py
 *
 * The first-boot guide lists every registered cvar. Writable settings appear
 * as "//set name value" with the compiled-in default; read-only and internal
 * ones appear as "// name" under a heading that says a set command will not
 * take. %(count)d entries in total.
 */
#ifndef G_DEFAULTS_CFG_H
#define G_DEFAULTS_CFG_H

"""


def render(fn):
    """Render the sectioned rows as C string-literal concatenation."""
    chunks = []
    total = 0
    # the caller writes its own heading for the writable settings
    order = ["", "readonly", "temp", "startup", "engine", "owned"]
    for key in order:
        rows = fn.get(key) or []
        if not rows:
            continue
        total += len(rows)
        title = SECTION_TITLES.get(key)
        if title:
            chunks.append('"// ---- %s ----\\n"' % title)
        for name, value, style, _flags in rows:
            chunks.append('/*:%-32s*/ "%s"' % (name, emit_line(name, value, style)))
    body = " \\\n".join(chunks)
    return (HEADER % {"count": total} + "#define G_DEFAULTS_CFG_ROWS \\\n"
            + body + "\n\n#endif\n")


def total_of(fn):
    return sum(len(rows) for rows in fn.values())


def main(argv):
    fn = build()
    text = render(fn)
    if "--check" in argv:
        if not OUT.exists() or OUT.read_text() != text:
            print("src/game/g_defaults_cfg.h is stale; run "
                  "python3 tools/gen_defaults_cfg.py", file=sys.stderr)
            return 1
        print("src/game/g_defaults_cfg.h is up to date (%d cvars)" % total_of(fn))
        return 0
    OUT.write_text(text)
    print("wrote %s (%d cvars)" % (OUT.relative_to(ROOT), total_of(fn)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
