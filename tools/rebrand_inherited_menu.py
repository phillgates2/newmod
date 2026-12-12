#!/usr/bin/env python3
"""Bring one inherited No Quarter menu into the Overzealous rebrand.

``ui/menus.txt`` loads menus that are not shipped in this repository - they
come from the retail media pk3 at runtime. A few of those still draw No
Quarter titles. This script copies one of them out of the upstream source
(No Quarter 0.71, the revision this mod's menus derive from) and applies the
same substitutions the hand-edited menus got.

It deliberately does *not* sweep the whole upstream tree. Auditing the two
menu sets found that:

  * most inherited menus are already hand-rebranded here and are listed in
    SKIP, so regenerating them would undo real work;
  * the No Quarter option pages are unreachable, because ``options_oz`` folds
    all six of them onto a single page - shipping them would be dead weight;
  * the only inherited file that still carries branding and is reachable is
    ``wm_ftquickmessageAlt.menu``, whose fireteam quick-message header read
    "NO QUARTER".

Usage::

    python3 tools/rebrand_inherited_menu.py --source /path/to/nq/etmain/ui \
        --menu wm_ftquickmessageAlt

The source is a checkout of <https://github.com/core-c/WET-NoQuarter> at the
revision recorded in PROVENANCE.md. Nothing is fetched automatically, so the
transformation stays reviewable and the result is regenerated rather than
hand-patched.
"""
from __future__ import annotations

import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "pak" / "ui"

# Window titles and headers, longest first so "NO QUARTER HUD" wins over the
# bare string. The ^? escape is the inherited colour code for the title bar.
TITLES = [
    ("^?NO QUARTER CONTROLS^7", "^2OVERZEALOUS^7 GAMERS"),
    ("^?NO QUARTER DISPLAY^7", "^2OVERZEALOUS^7 GAMERS"),
    ("^?NO QUARTER SOUND^7", "^2OVERZEALOUS^7 GAMERS"),
    ("^?NO QUARTER TWEAKS^7", "^2OVERZEALOUS^7 GAMERS"),
    ("^?NO QUARTER HUD^7", "^2OVERZEALOUS^7 GAMERS"),
    ("^?NO QUARTER^7", "^2OVERZEALOUS^7 GAMERS"),
    ("NO QUARTER", "OVERZEALOUS GAMERS"),
    ("No Quarter", "Overzealous Gamers"),
]

# The inherited logo texture. The cvar and uiScript names that contain "nq"
# are API, not branding, and must not be touched.
SUBS = [
    ("ui/assets/logo_nq_dark", "ui/assets/overzealous_logo"),
    ("ui/assets/logo_nq", "ui/assets/overzealous_logo"),
    # The ShitStorm wordmark was still referenced by the inherited menus long
    # after the rest of the rebrand; it is the same class of asset as logo_nq.
    ("ui/assets/logo_ss_dark", "ui/assets/overzealous_logo"),
    ("ui/assets/logo_ss", "ui/assets/overzealous_logo"),
]


def convert(text: str) -> str:
    for old, new in TITLES:
        text = text.replace(old, new)
    for old, new in SUBS:
        text = text.replace(old, new)
    return text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", required=True, type=pathlib.Path,
                    help="path to the upstream etmain/ui directory")
    ap.add_argument("--menu", required=True,
                    help="menu stem to convert, e.g. wm_ftquickmessageAlt")
    ap.add_argument("--dry-run", action="store_true",
                    help="show the diff without writing")
    args = ap.parse_args(argv)

    src = args.source / f"{args.menu}.menu"
    if not src.is_file():
        ap.error(f"no such file: {src}")

    text = src.read_text(errors="replace")
    new = convert(text)
    if new == text:
        print(f"{args.menu}: nothing to rebrand")
        return 0

    if args.dry_run:
        for old, _ in TITLES:
            if old in text:
                print(f"{args.menu}: {old!r} -> rebranded")
        return 0

    dest = OUT / src.name
    dest.write_text(new)
    print(f"wrote {dest.relative_to(ROOT)} ({len(new)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
