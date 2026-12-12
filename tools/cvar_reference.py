#!/usr/bin/env python3
"""Complete cvar index for Overzealous: every registered cvar, its default and
its engine flags, read straight from the source.

The values are never written by hand: they come from the module cvar tables
(``gameCvarTable[]`` in src/game/g_main.c, ``cvarTable[]`` in
src/cgame/cg_main.c and src/ui/ui_main.c) plus the few cvars the game module
registers directly with ``trap_Cvar_Register``. The one-line meanings live in
tools/manual_cvars.py, the same file tools/make_manual.py uses, so the Markdown
index and the PDF manual cannot disagree.

    python3 tools/cvar_reference.py            # writes docs/cvars.md
    python3 tools/cvar_reference.py --check    # exit 1 if the file is stale
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from manual_cvars import DESCRIPTIONS  # noqa: E402

OUTPUT = ROOT / "docs" / "cvars.md"

# CVAR_* name -> the words operators use. Unknown names fall back to the
# underscore-stripped lower-case form, so a new flag still shows up.
FLAG_WORDS = {
    "CVAR_ARCHIVE": "archive",
    "CVAR_USERINFO": "userinfo",
    "CVAR_SERVERINFO": "serverinfo",
    "CVAR_SYSTEMINFO": "systeminfo",
    "CVAR_INIT": "init",
    "CVAR_LATCH": "latch",
    "CVAR_ROM": "read-only",
    "CVAR_USER_CREATED": "user",
    "CVAR_TEMP": "temp",
    "CVAR_CHEAT": "cheat",
    "CVAR_NORESTART": "norestart",
    "CVAR_WOLFINFO": "wolfinfo",
    "CVAR_UNSAFE": "unsafe",
    "CVAR_SERVERINFO_NOUPDATE": "serverinfo-noupdate",
}

# What each flag means for an admin, in the order shown in docs/cvars.md.
FLAG_NOTES = [
    ("archive", "written to the player's config; the value survives a restart"),
    ("serverinfo", "advertised to clients in serverinfo"),
    ("serverinfo-noupdate", "in serverinfo, but an engine-side refresh cannot change it"),
    ("userinfo", "sent in the client's userinfo"),
    ("systeminfo", "sent in systeminfo; a changed value forces a restart"),
    ("latch", "a changed value takes effect only after the next map"),
    ("read-only", "the engine refuses /set; only the code changes it"),
    ("norestart", "not reset by /cvar_restart"),
    ("init", "set once at start-up"),
    ("temp", "removed when the server stops"),
    ("cheat", "needs sv_cheats 1"),
    ("unsafe", "blocked on pure servers"),
    ("wolfinfo", "sent as part of the wolfinfo string"),
    ("user", "created by a player, not registered up front"),
]

# registered cvar name -> the C variable the code tests as a bit field
ALIAS_C_NAMES = {
    "omnibot_flags": "g_OmniBotFlags",
    "g_skills": "jp_keepAwards",
}

GROUPS = [
    # (heading, predicate) - first match wins, like make_manual.py
    ("Map voting and campaigns",
     lambda n: n.startswith("g_mapVote") or n in (
         "g_maxMapsVotedFor", "g_minMapAge", "g_excludedMaps", "nextmap",
         "nextcampaign", "g_campaignFile", "g_currentCampaign",
         "g_currentCampaignMap", "g_oldCampaign", "campaign_maps",
         "g_currentRound")),
    ("Voting", lambda n: n.startswith("vote_") or n in ("g_voting", "voteFlags")),
    ("Admin, bans and chat",
     lambda n: n.startswith(("g_censor", "g_shrubbot", "g_ban")) or n in (
         "g_tyranny", "g_banIPs", "g_filterBan", "g_autoTempBan",
         "g_autoTempBanTime", "g_complaintlimit", "g_ipcomplaintlimit",
         "g_disableComplaints", "g_password", "sv_privatepassword",
         "refereePassword", "g_privateMessages", "g_voiceChatsAllowed",
         "g_customChat", "g_shortcuts", "ip_max_clients", "g_inactivity",
         "g_spectatorInactivity", "g_needpass")),
    ("Security and the player database",
     lambda n: n in ("g_requireAdminAuth", "g_playerDB", "g_playerDBStoreIP",
                     "g_playerDBAutoInit", "g_ownerGUID", "g_ozObserve")),
    ("XP and skills",
     lambda n: n.startswith(("g_XP", "skill_")) or n in (
         "g_maxXP", "g_resetXPMapCount", "g_constructiblexpsharing")),
    ("Match and teams",
     lambda n: n.startswith(("match_", "team_", "g_lms_")) or n in (
         "g_warmup", "g_doWarmup", "g_warmupLatch", "g_intermissionTime",
         "g_intermissionReadyPercent", "timelimit", "g_nextTimeLimit",
         "g_userTimeLimit", "g_teamForceBalance", "g_noTeamSwitching",
         "g_autoFireteams", "g_balancedteams", "g_swapteams",
         "g_altStopwatchMode", "g_minGameClients")),
    ("Logging, reports and messages",
     lambda n: n.startswith(("g_log", "server_motd")) or n in (
         "g_ReportFile", "g_viewreport_level", "g_announcer", "g_msgs",
         "g_msgpos", "g_multikillTime")),
    ("Bots and Lua",
     lambda n: n.startswith(("omnibot_", "lua_")) or n in (
         "g_botDifficulty", "g_allowBotSwap")),
    ("Debugging",
     lambda n: n.startswith(("g_debug", "ui_", "cg_")) or n in (
         "developer", "g_scriptDebug", "g_scriptDebugLevel", "nq_test")),
]


def clean(text):
    """Drop Q3 colour codes and unescape C string escapes."""
    text = re.sub(r"\^[0-9a-zA-Z]", "", text)
    return (text.replace("\\n", " ").replace("\\t", " ").replace('\\"', '"')
                .replace("\\\\", "\\"))


def flag_words(raw):
    raw = raw.strip()
    if raw in ("", "0"):
        return []
    words = []
    for token in re.split(r"\s*\|\s*", raw):
        token = token.strip()
        if not token or token == "0":
            continue
        words.append(FLAG_WORDS.get(token, token.replace("CVAR_", "").lower()))
    return words


ROW = re.compile(
    r'\s*\{\s*(?:&\s*\w+|NULL)\s*,\s*"([^"]+)"\s*,\s*'
    r'("((?:[^"\\]|\\.)*)"|[A-Za-z_]\w*)\s*,\s*([^,}]*)\s*(?:,[^}]*)?\}')


def block(source, marker):
    """The brace-balanced body of ``marker`` (e.g. ``gameCvarTable[] =``)."""
    start = source.index(marker)
    open_at = source.index("{", start)
    depth = 0
    for i in range(open_at, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[open_at:i + 1]
    raise ValueError("%s: unbalanced braces" % marker)


def table_cvars(path, marker):
    """[(name, default, [flags])] for one module cvar table, in file order."""
    source = (ROOT / path).read_text(errors="replace")
    body = block(source, marker)
    seen, out = set(), []
    for line in body.splitlines():
        if line.strip().startswith("//"):
            continue
        match = ROW.match(line)
        if not match:
            continue
        name = match.group(1)
        if name in seen:
            continue
        seen.add(name)
        default = match.group(3) if match.group(3) is not None else match.group(2)
        out.append((name, clean(default), flag_words(match.group(4))))
    return out


DIRECT = re.compile(r'trap_Cvar_Register\(\s*(?:NULL|&\s*\w+)\s*,\s*"([^"]+)"\s*,\s*"((?:[^"\\]|\\.)*)"\s*,\s*([^)]*)\)')


def direct_cvars(path, skip=()):
    """Cvars registered with trap_Cvar_Register outside the table."""
    source = (ROOT / path).read_text(errors="replace")
    out = []
    for name, default, raw in DIRECT.findall(source):
        if name in skip:
            continue
        out.append((name, clean(default), flag_words(raw)))
    return out


def all_cvars():
    """(module, name, default, flags) for every registered cvar."""
    rows = []
    for path, marker in (("src/game/g_main.c", "gameCvarTable[] ="),
                         ("src/cgame/cg_main.c", "cvarTable[] ="),
                         ("src/ui/ui_main.c", "cvarTable[] =")):
        for name, default, flags in table_cvars(path, marker):
            rows.append((module_of(path), name, default, flags))
    known = {name for _, name, _, _ in rows}
    for name, default, flags in direct_cvars("src/game/g_main.c", skip=known):
        rows.append(("server", name, default, flags))
    return rows


def module_of(path):
    if path.endswith("cg_main.c"):
        return "client"
    if path.endswith("ui_main.c"):
        return "UI"
    return "server"


def group_of(name):
    for heading, predicate in GROUPS:
        if predicate(name):
            return heading
    return "Gameplay and other"


def escape_cell(text):
    return text.replace("|", "\\|")


def meaning_of(name):
    """The one-line meaning, noting the C variable name for aliased cvars."""
    text = DESCRIPTIONS.get(name, "")
    c_name = ALIAS_C_NAMES.get(name)
    if c_name:
        text = (text + " (the code tests it as %s)" % c_name).strip()
    return text


def markdown():
    rows = all_cvars()
    counts = {}
    flagged = 0
    for module, name, default, flags in rows:
        counts[module] = counts.get(module, 0) + 1
        if flags:
            flagged += 1

    out = [
        "# Cvar index",
        "",
        "Generated by `tools/cvar_reference.py` from the module cvar tables and",
        "the direct `trap_Cvar_Register` calls; do not edit by hand. Descriptions",
        "come from `tools/manual_cvars.py`, the same file the PDF manual uses.",
        "",
        ("**%d cvars**: %d registered by the game module, %d by the client "
         "module, %d by the UI module. %d of them carry engine flags." % (
             len(rows), counts.get("server", 0), counts.get("client", 0),
             counts.get("UI", 0), flagged)),
        "",
        "## What the flags mean",
        "",
        "`Flags` lists the `CVAR_*` bits the cvar is registered with. A dash",
        "means no flags: the value is plain, is not saved to any config and is",
        "not advertised to clients. A cvar can be registered by more than one",
        "module (the client and the UI both read `g_gametype`, for example), so",
        "the same name appears once per module with that module's own flags.",
        "",
        "| Flag | Meaning |",
        "|---|---|",
    ]
    for word, note in FLAG_NOTES:
        out.append("| `%s` | %s |" % (word, note))
    out += [
        "",
        "## Server cvars (`g_` and engine settings)",
        "",
        "Set these in the server config or on the console. The default is the",
        "value the module registers when the cvar is not set anywhere.",
        "",
    ]

    headings = [heading for heading, _ in GROUPS] + ["Gameplay and other"]
    grouped = {heading: [] for heading in headings}
    for module, name, default, flags in rows:
        if module != "server":
            continue
        grouped[group_of(name)].append((name, default, flags))

    # 658 cvars in one file needs a way in that is not the scrollbar. The
    # index lists every section with its size, so a reader can tell at a
    # glance which block holds the setting they are after.
    out += ["| Section | Cvars |", "| --- | ---: |"]
    for heading in headings:
        if grouped[heading]:
            out.append("| [%s](#%s) | %d |"
                       % (heading, heading.lower().replace(" ", "-").replace("_", "-")
                          .replace("`", "").replace("(", "").replace(")", "")
                          .replace(",", "").replace(".", ""),
                          len(grouped[heading])))
    out += ["| [Client cvars](#client-cvars-cg_) | %d |"
            % len([1 for m, *_ in rows if m == "client"]),
            "| [UI cvars](#ui-cvars-ui_) | %d |"
            % len([1 for m, *_ in rows if m == "UI"]),
            "| [Bit-flag cvars](#bit-flag-cvars) | — |",
            "| [Cvars without a one-line description](#cvars-without-a-one-line-description) | — |",
            ""]

    for heading in headings:
        items = grouped[heading]
        if not items:
            continue
        out += ["### %s" % heading, "",
                "| Cvar | Default | Flags | Meaning |", "|---|---|---|---|"]
        for name, default, flags in sorted(items, key=lambda r: r[0].lower()):
            out.append("| `%s` | %s | %s | %s |" % (
                name, escape_cell(default) or "(empty)",
                escape_cell(", ".join(flags)) or "—",
                escape_cell(meaning_of(name))))
        out.append("")

    for module, heading, blurb in (
            ("client", "Client cvars (`cg_`)",
             "Registered by the client module. Players set these in their own "
             "config; the server cannot force them."),
            ("UI", "UI cvars (`ui_`)",
             "Registered by the UI module. These back the in-game menus and "
             "are saved with the player's config.")):
        items = [(n, d, f) for m, n, d, f in rows if m == module]
        out += ["## %s" % heading, "", blurb, "",
                "| Cvar | Default | Flags | Meaning |", "|---|---|---|---|"]
        for name, default, flags in sorted(items, key=lambda r: r[0].lower()):
            out.append("| `%s` | %s | %s | %s |" % (
                name, escape_cell(default) or "(empty)",
                escape_cell(", ".join(flags)) or "—",
                escape_cell(meaning_of(name))))
        out.append("")

    undocumented = sorted(name for _, name, _, _ in rows if name not in DESCRIPTIONS)
    out += [
        "## Bit-flag cvars",
        "",
        "Some of the cvars above are bit fields: add the numbers of the options",
        "you want and set the total. `g_mapVoteFlags`, `g_medics`, `g_weaponsOff`,",
        "`g_weaponsOff2`, `g_weapons`, `nq_War` and the rest are documented bit by",
        "bit in [server-flags.md](server-flags.md).",
        "",
        "## Cvars without a one-line description",
        "",
        ("%d of the %d cvars have no entry in `tools/manual_cvars.py` yet. Their "
         "defaults and flags above are still exact; only the meaning is missing."
         % (len(undocumented), len(rows))),
        "",
    ]
    for name in undocumented:
        out.append("- `%s`" % name)
    out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    text = markdown()
    if "--check" in sys.argv:
        current = OUTPUT.read_text() if OUTPUT.exists() else ""
        if current != text:
            print("docs/cvars.md is out of date; run python3 tools/cvar_reference.py")
            sys.exit(1)
        print("docs/cvars.md is up to date")
    else:
        OUTPUT.write_text(text)
        print("wrote %s (%d cvars)" % (OUTPUT.relative_to(ROOT), len(all_cvars())))
