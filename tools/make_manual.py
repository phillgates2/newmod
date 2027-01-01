#!/usr/bin/env python3
"""Build the Overzealous manual (PDF) from the repository.

Usage:  python3 tools/make_manual.py [output.pdf]
Needs:  reportlab (pip install reportlab) and the DejaVu TTF fonts.

Part I is docs/manual/operator-guide.md, followed by its archive
docs/manual/release-history.md. Part II reproduces the repository
documents. Part III is extracted from the source code each time the script
runs, so the tables follow the code: shrubbot commands, admin flags, votes,
client/console commands, Lua API, weapons and cvars.
"""
import datetime
import os
import re
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, LongTable, NextPageTemplate,
                                PageBreak, PageTemplate, Paragraph, Preformatted,
                                Spacer, Table, TableStyle, KeepTogether, CondPageBreak)
from reportlab.platypus.tableofcontents import TableOfContents

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from manual_cvars import DESCRIPTIONS as CVAR_DESC  # noqa: E402
import flag_reference  # noqa: E402

# ---------------------------------------------------------------- fonts/styles
FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu",
             "/usr/share/fonts/TTF", "/Library/Fonts", "C:/Windows/Fonts"]


def _font(name):
    for d in FONT_DIRS:
        p = Path(d) / name
        if p.exists():
            return str(p)
    raise SystemExit("make_manual: font %s not found (install DejaVu fonts)" % name)


pdfmetrics.registerFont(TTFont("DV", _font("DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DV-B", _font("DejaVuSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont("DVM", _font("DejaVuSansMono.ttf")))
pdfmetrics.registerFont(TTFont("DVM-B", _font("DejaVuSansMono-Bold.ttf")))
pdfmetrics.registerFontFamily("DV", normal="DV", bold="DV-B", italic="DV", boldItalic="DV-B")
pdfmetrics.registerFontFamily("DVM", normal="DVM", bold="DVM-B", italic="DVM", boldItalic="DVM-B")

# Palette: the Overzealous Gamers wordmark colours - green and yellow on a
# near-black ground. The mark itself is silver lettering over yellow "GAMERS",
# so headings keep a deep readable green while rules and accents carry the
# bright green -> yellow gradient the menus use. Values match GREEN, YELLOW,
# GREEN_DEEP and GREEN_DARK in tools/ui_assets/build_assets.py, so the manual
# and the in-game menus cannot drift apart.
ACCENT = colors.HexColor("#0b5c1c")      # part / section headings (deep green)
ACCENT2 = colors.HexColor("#2f8f38")     # level-2 headings (mid green)
ACCENT3 = colors.HexColor("#8a7a12")     # level-3 headings (dark yellow)
GREY = colors.HexColor("#555555")
LIGHT = colors.HexColor("#effcf0")       # zebra rows (green tint)
LIGHT2 = colors.HexColor("#e4fae5")      # alternating block tint (greener)
HEADBG = colors.HexColor("#063412")      # table header: the art's dark green
CODEBG = colors.HexColor("#f4faf5")
VERBATIM_BG = colors.HexColor("#fbfdfb")
CODEBORDER = colors.HexColor("#c2e0c6")
CODEFG = colors.HexColor("#1f3323")
RULE = colors.HexColor("#cfe4d2")
NOTE_BG = colors.HexColor("#fdfbe5")     # callout fills
NOTE_BAR = colors.HexColor("#c9b31a")
TIP_BG = colors.HexColor("#e8fbe9")
TIP_BAR = colors.HexColor("#2f8f38")
WARN_BG = colors.HexColor("#fdeceb")
WARN_BAR = colors.HexColor("#b3261e")
INFO_BG = colors.HexColor("#effcf0")
INFO_BAR = colors.HexColor("#3cdc46")
# The brand pair, used for masthead keylines and the page-number pill.
BRAND_GREEN = colors.HexColor("#3cdc46")
BRAND_YELLOW = colors.HexColor("#f0dc28")

S = {
    "body": ParagraphStyle("body", fontName="DV", fontSize=10.2, leading=14.0, spaceAfter=5.0,
                           textColor=colors.HexColor("#1d1d1f")),
    "h0": ParagraphStyle("h0", fontName="DV-B", fontSize=23, leading=28, textColor=ACCENT,
                         spaceAfter=12, spaceBefore=2),
    "h1": ParagraphStyle("h1", fontName="DV-B", fontSize=17, leading=22,
                         textColor=ACCENT, spaceBefore=10, spaceAfter=8),
    "h2": ParagraphStyle("h2", fontName="DV-B", fontSize=13, leading=17,
                         spaceBefore=11, spaceAfter=5, textColor=ACCENT2),
    "h3": ParagraphStyle("h3", fontName="DV-B", fontSize=11.2, leading=15,
                         spaceBefore=8, spaceAfter=3.5, textColor=ACCENT3),
    "code": ParagraphStyle("code", fontName="DVM", fontSize=8.6, leading=11.6, backColor=CODEBG,
                           borderPadding=(4, 5, 4, 5), spaceBefore=4, spaceAfter=8,
                           leftIndent=5, rightIndent=5, textColor=CODEFG,
                           borderColor=CODEBORDER, borderWidth=0.4),
    "pre": ParagraphStyle("pre", fontName="DVM", fontSize=8.5, leading=11.2, textColor=CODEFG),
    "cell": ParagraphStyle("cell", fontName="DV", fontSize=8.6, leading=11.0),
    "cellm": ParagraphStyle("cellm", fontName="DVM", fontSize=8.5, leading=11.6,
                            textColor=colors.HexColor("#1f3323")),
    # A header must fit its longest word: "Imported" is wider than the narrow
    # column the markdown gives it, and the default wrap then splits it as
    # "Impor / ted". wordWrap=None with a tighter tracking keeps whole words
    # together; the column minimum below gives it room.
    "cellh": ParagraphStyle("cellh", fontName="DV-B", fontSize=9.0, leading=12.0,
                            textColor=colors.white),
    "callout": ParagraphStyle("callout", fontName="DV", fontSize=9.9, leading=14.2,
                              leftIndent=7, rightIndent=7, spaceBefore=4, spaceAfter=4),
    "callout_h": ParagraphStyle("callout_h", fontName="DV-B", fontSize=9.9, leading=14.2,
                                leftIndent=7, rightIndent=7, spaceBefore=4, spaceAfter=1),
    "small": ParagraphStyle("small", fontName="DV", fontSize=8.8, leading=12.0, textColor=GREY),
    "toc0": ParagraphStyle("toc0", fontName="DV-B", fontSize=10.5, leading=15, leftIndent=0,
                           spaceBefore=7, textColor=ACCENT),
    "toc1": ParagraphStyle("toc1", fontName="DV-B", fontSize=10.2, leading=14.5, leftIndent=14,
                           textColor=colors.HexColor("#1f3323")),
    "toc2": ParagraphStyle("toc2", fontName="DV", fontSize=9.2, leading=13, leftIndent=28,
                           textColor=GREY),
    "title": ParagraphStyle("title", fontName="DV-B", fontSize=34, leading=40,
                            textColor=ACCENT, alignment=TA_CENTER),
    "subtitle": ParagraphStyle("subtitle", fontName="DV", fontSize=13, leading=18,
                               alignment=TA_CENTER, textColor=GREY),
    "center": ParagraphStyle("center", fontName="DV", fontSize=9.5, leading=13,
                             alignment=TA_CENTER),
}

PAGE_W, PAGE_H = A4
MARGIN = 18 * mm
TEXT_W = PAGE_W - 2 * MARGIN


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8", errors="replace")


def strip_colors(s):
    return re.sub(r"\^[0-9a-zA-Z]", "", s)


def c_unescape(s):
    return s.replace('\\"', '"').replace("\\n", " ").replace("\\\\", "\\")


# ---------------------------------------------------------------- inline markup
def inline(text, dark_bg=False):
    """Markdown inline markup -> reportlab paragraph markup.

    `dark_bg` is set for cells on the dark table header. The code colour is a
    dark red chosen to read on white; on the dark green header a colour tag
    wins over the paragraph's own white, so the same markup renders nearly
    black on near-black. On a dark background the span keeps the header's
    colour and only changes the typeface.
    """
    parts = re.split(r"(`[^`]+`)", text)
    out = []
    for p in parts:
        if p.startswith("`") and p.endswith("`") and len(p) > 1:
            if dark_bg:
                out.append('<font name="DVM" size="-0.6">%s</font>' % escape(p[1:-1]))
            else:
                out.append('<font name="DVM" size="-0.6" color="#5a1515">%s</font>'
                           % escape(p[1:-1]))
            continue
        p = escape(p)
        p = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", p)          # links -> text
        p = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", p)
        p = re.sub(r"(?<![\w*])\*(?!\s)([^*]+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", p)
        p = p.replace("\\|", "|")
        out.append(p)
    return "".join(out)


def P(text, style="body"):
    return Paragraph(text, S[style])


def table(rows, widths, header=True, mono_cols=(), font_scale=None, zebra=True):
    """rows: list of lists of str (raw text, inline markdown allowed)."""
    data = []
    for r, row in enumerate(rows):
        cells = []
        for c, val in enumerate(row):
            if header and r == 0:
                cells.append(Paragraph(inline(val, dark_bg=True), S["cellh"]))
            else:
                st = S["cellm"] if c in mono_cols else S["cell"]
                cells.append(Paragraph(inline(val) if c not in mono_cols else escape(val), st))
        data.append(cells)
    total = sum(widths)
    widths = [w * TEXT_W / total for w in widths]
    if header and data:
        # keep each column wide enough for the longest single word in its
        # header, so a header never breaks mid-word. Steal the space from the
        # widest column, which has room to spare.
        for c, val in enumerate(rows[0]):
            need = pdfmetrics.stringWidth(str(val), "DV-B", 8.0) + 10
            if widths[c] < need:
                short = need - widths[c]
                donor = max(range(len(widths)), key=lambda i: widths[i])
                if donor != c and widths[donor] - short > 30:
                    widths[donor] -= short
                    widths[c] += short
    # Body cells too: a value such as a date or a path must not break in the
    # middle of a token ("2026-12-0 / 7"). Widen the column to its longest
    # unbroken token, taking the space from the widest column.
    first_body = 1 if header else 0
    for c in range(len(widths)):
        font, size = ("DVM", 8.5) if c in mono_cols else ("DV", 8.9)
        tokens = [t for r in rows[first_body:] for t in re.sub(r"[`*]", "", str(r[c])).split()]
        if not tokens:
            continue
        need = max(pdfmetrics.stringWidth(t, font, size) for t in tokens) + 10
        if widths[c] < need:
            short = need - widths[c]
            donor = max(range(len(widths)), key=lambda i: widths[i])
            if donor != c and widths[donor] - short > 30:
                widths[donor] -= short
                widths[c] += short
    t = LongTable(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        # horizontal rules only: a full grid on a dense reference table reads
        # as visual noise, but zebra tinting keeps the eye on one row.
        ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#d5ecda")),
        ("BOX", (0, 0), (-1, -1), 0.5, CODEBORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 1.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.8),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), HEADBG),
                  ("LINEBELOW", (0, 0), (-1, 0), 0.8, ACCENT)]
    if zebra:
        # tint alternate *data* rows, offset so row 1 right under the header
        # stays white and the header never looks like it bleeds into the table
        first = 1 if header else 0
        for n, i in enumerate(range(first, len(data))):
            if n % 2 == 1:
                style.append(("BACKGROUND", (0, i), (-1, i), LIGHT))
    # a tinted first column makes "which cvar / which flag" obvious at a glance
    if header and len(widths) > 1:
        style.append(("BACKGROUND", (0, 1), (0, -1), LIGHT2))
    t.setStyle(TableStyle(style))
    return t


# ---------------------------------------------------------------- callouts
CALLOUT_KINDS = (
    # (regex on the bold lead-in, heading, fill, bar)
    (r"^(note|notes|important|attention)\b", "NOTE", NOTE_BG, NOTE_BAR),
    (r"^(tip|tips|hint|shortcut)\b", "TIP", TIP_BG, TIP_BAR),
    (r"^(warning|caution|danger|beware)\b", "WARNING", WARN_BG, WARN_BAR),
    (r"^(info|background|context)\b", "INFO", INFO_BG, INFO_BAR),
)


def callout(title, body):
    """A tinted box with a coloured spine, so notes do not read as body text."""
    kind, fill, bar = "NOTE", NOTE_BG, NOTE_BAR
    if title:
        for pattern, name, f, b in CALLOUT_KINDS:
            if re.match(pattern, title.strip(), re.I):
                kind, fill, bar = name, f, b
                break
    inner = []
    if title:
        inner.append(Paragraph("<b>%s</b>" % escape(title.strip()), S["callout_h"]))
    inner.append(Paragraph(inline(body), S["callout"]))
    t = Table([[inner]], colWidths=[TEXT_W])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), fill),
        ("LINEBEFORE", (0, 0), (0, -1), 3.2, bar),
        ("BOX", (0, 0), (-1, -1), 0.3, colors.Color(0, 0, 0, 0)),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    return KeepTogether([t, Spacer(1, 6)])


# ---------------------------------------------------------------- markdown
class Heading(Paragraph):
    def __init__(self, text, level, key):
        style = {0: "h0", 1: "h1", 2: "h2"}.get(level, "h3")
        super().__init__(text, S[style])
        self.toc_level = level
        self.key = key
        self.plain = re.sub(r"<[^>]+>", "", text)


_hcount = [0]


def H(text, level):
    _hcount[0] += 1
    key = "h%d" % _hcount[0]
    return Heading('<a name="%s"/>%s' % (key, text), level, key)


def column_width(rows, c):
    """Proportional width for one markdown-table column.

    Measured in characters, but not just the longest line: a column's fair
    share depends on how much text it actually carries. Taking the maximum
    row length gives a "Default" column holding "off" the same weight as a
    column holding a paragraph, so the short column sprawls and the long one
    wraps to a ribbon. The mean length, with the longest cell as a floor,
    keeps a column of short values narrow and gives the prose columns the
    space they need.
    """
    cells = [len(r[c]) for r in rows]
    longest, mean = max(cells), sum(cells) / len(cells)
    # Weight mostly by the mean, but never squeeze below what the longest
    # single value needs to stay on one or two lines.
    return min(max(mean * 1.35, longest * 0.55, 9), 70)


def md_to_flow(md, base_level=1, skip_first_h1=False, title=None):
    """Convert the markdown subset used in this repository to flowables.

    '#' maps to base_level, '##' to base_level+1, and so on."""
    lines = md.replace("\t", "    ").splitlines()
    flow = []
    if title:
        flow.append(H(escape(title), base_level))
    i = 0
    para = []
    seen_h1 = False

    def flush_para():
        if para:
            flow.append(P(inline(" ".join(s.strip() for s in para))))
            para.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        # fenced code
        if stripped.startswith("```"):
            flush_para()
            indent = len(line) - len(line.lstrip())
            i += 1
            code = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i][indent:] if lines[i][:indent].strip() == "" else lines[i])
                i += 1
            i += 1
            flow.append(Preformatted("\n".join(code) or " ", S["code"], maxLineLength=104,
                                     newLineChars=""))
            flow.append(Spacer(1, 4))
            continue
        # heading
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            flush_para()
            depth = len(m.group(1))
            if depth == 1 and skip_first_h1 and not seen_h1:
                seen_h1 = True
                i += 1
                continue
            lvl = base_level + depth - 1
            if title:
                lvl = max(base_level + 1, lvl)
            # Flow: a heading must not sit at the foot of a page with no text
            # under it. Headings no longer use keepWithNext, because that
            # would keep a whole long table on one page and leave the page
            # before it nearly empty. Instead, start the heading on a fresh
            # page when little space remains.
            flow.append(CondPageBreak((60 if lvl <= 2 else 40) * mm))
            flow.append(H(inline(m.group(2).strip()), lvl))
            i += 1
            continue
        # table
        if stripped.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            flush_para()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                raw = lines[i].strip()
                if re.match(r"^\|[\s:|-]+\|$", raw):
                    i += 1
                    continue
                cells = re.split(r"(?<!\\)\|", raw.strip("|"))
                rows.append([c.strip().replace("\\|", "|") for c in cells])
                i += 1
            ncol = max(len(r) for r in rows)
            rows = [r + [""] * (ncol - len(r)) for r in rows]
            widths = [column_width(rows, c) for c in range(ncol)]
            flow.append(table(rows, widths))
            flow.append(Spacer(1, 5))
            continue
        # blockquote -> coloured callout ("> **Note** text" or "> Note: text")
        if stripped.startswith(">"):
            flush_para()
            quoted = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quoted.append(lines[i].strip().lstrip(">").strip())
                i += 1
            body = " ".join(q for q in quoted if q)
            # Only treat a lead-in as the box title when it really is one: a
            # bold run from the source, or a known callout keyword. A plain
            # blockquote of prose gets no invented title (a hyphen inside a
            # word like "pre-security" must not split it).
            bold = re.match(r"^\*\*([^*]{2,40})\*\*\s*[.:\u2014-]?\s*(.*)$", body)
            keyword = re.match(r"^(note|notes|tip|tips|hint|warning|caution|danger|"
                               r"important|attention|info|background|context)\s*[:.\u2014-]\s*(.+)$",
                               body, re.I)
            if bold:
                flow.append(callout(bold.group(1), bold.group(2) or bold.group(1)))
            elif keyword:
                flow.append(callout(keyword.group(1), keyword.group(2)))
            else:
                flow.append(callout(None, body))
            continue

        # list item
        m = re.match(r"^(\s*)([*+-]|\d+[.)])\s+(.*)$", line)
        if m:
            flush_para()
            indent = len(m.group(1))
            bullet = m.group(2)
            text = [m.group(3)]
            i += 1
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    break
                if re.match(r"^\s*([*+-]|\d+[.)])\s+", nxt) or nxt.strip().startswith("```") \
                        or nxt.strip().startswith("|") or re.match(r"^#{1,6}\s", nxt):
                    break
                text.append(nxt.strip())
                i += 1
            sym = "•" if bullet in "*+-" else bullet
            style = ParagraphStyle("li", parent=S["body"], leftIndent=12 + indent * 4,
                                   bulletIndent=2 + indent * 4, spaceAfter=2)
            flow.append(Paragraph(inline(" ".join(text)), style, bulletText=sym))
            continue
        if not stripped:
            flush_para()
            i += 1
            continue
        if re.match(r"^(-{3,}|\*{3,})$", stripped):
            flush_para()
            i += 1
            continue
        para.append(line)
        i += 1
    flush_para()
    return flow


def code_block(text, style="code"):
    """Monospace block in a tinted panel with a coloured spine."""
    body = Paragraph(escape(text).replace("\n", "<br/>").replace(" ", "&nbsp;"),
                     S[style])
    t = Table([[body]], colWidths=[TEXT_W])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CODEBG),
        ("LINEBEFORE", (0, 0), (0, -1), 2.4, ACCENT3),
        ("BOX", (0, 0), (-1, -1), 0.3, CODEBORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


def text_doc(rel, title, level=1):
    """Plain-text documents are reproduced verbatim in a monospaced font."""
    flow = [H(escape(title), level), P("Source file: <font name='DVM'>%s</font>" % escape(rel), "small")]
    txt = read(rel).replace("\t", "    ")
    chunks = txt.split("\n\n")
    # A table row cannot split across pages, so cut very long verbatim blocks
    # into pieces that comfortably fit one frame.
    lines = []
    for ch in (c for c in chunks if c.strip()):
        block = ch.rstrip("\n").split("\n")
        for start in range(0, len(block), 26):
            lines.append("\n".join(block[start:start + 26]))
    for ch in lines:
        pre = Preformatted(ch, S["pre"], maxLineLength=100, newLineChars="")
        panel = Table([[pre]], colWidths=[TEXT_W])
        panel.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), VERBATIM_BG),
            ("LINEBEFORE", (0, 0), (0, -1), 1.6, RULE),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        flow.append(panel)
        flow.append(Spacer(1, 4))
    return flow


# ---------------------------------------------------------------- extraction
def c_block(text, start_marker, end="\n};"):
    i = text.index(start_marker)
    j = text.index(end, i)
    return text[i:j]


def get_shrubbot():
    blk = c_block(read("src/game/g_shrubbot.c"), "g_shrubbot_cmds[] =")
    rx = re.compile(r'\{\s*"([^"]+)"\s*,\s*(\w+)\s*,\s*\'(.)\'\s*,\s*([^,]+),\s*'
                    r'"((?:[^"\\]|\\.)*)"\s*,\s*"((?:[^"\\]|\\.)*)"')
    out = []
    for name, fn, flag, cf, help_, syn in rx.findall(blk):
        out.append(dict(name=name, fn=fn, flag=flag, kind=cf.strip(),
                        help=strip_colors(c_unescape(help_)), syntax=strip_colors(c_unescape(syn))))
    return out


# The first upstream entries have mismatched usage strings in the help table.
SYNTAX_FIX = {"time": "", "kick": "[name|slot#] (reason)", "setlevel": "[name|slot#] [level]"}


def get_flags():
    h = read("src/game/g_shrubbot.h")
    rows = []
    for name, ch, comment in re.findall(r"#define\s+(SBF_\w+)\s+'(.)'\s*(?://\s*(.*))?", h):
        rows.append((ch, name, (comment or "").strip()))
    return rows


FLAG_TEXT = {
    "1": "Cannot be vote-kicked or vote-muted, ignores the team-damage ratio and cannot be complained against.",
    "2": "Not censored and not flood-protected.",
    "3": "Can run commands silently from the console (/!command).",
    "4": "Sees Axis and Allied team chat while spectating.",
    "5": "Can switch teams at any time, regardless of balance.",
    "6": "Need not give a reason for kick/ban.",
    "7": "Can call votes at any time, regardless of vote limits.",
    "8": "Need not give a ban duration (can permanently ban).",
    "9": "Can run commands from team and fireteam chat.",
    "0": "Inactivity rules do not apply.",
    "!": "Immutable: shrubbot commands cannot be used on this player.",
    "@": "Incognito: not shown as an admin in !listteams.",
    "?": "Cannot call votes.",
    "|": "Deny: kick.", "}": "Deny: mute.", "~": "Deny: warn.", "{": "Deny: unban.",
    "$": "Deny: view userinfo (GUID/IP).", "&": "Deny: setlevel.", "^": "Deny: put/putteam.",
}

CVAR_FLAG_NAMES = {
    "CVAR_ARCHIVE": "archive", "CVAR_USERINFO": "userinfo", "CVAR_SERVERINFO": "serverinfo",
    "CVAR_SYSTEMINFO": "systeminfo", "CVAR_INIT": "init", "CVAR_LATCH": "latch",
    "CVAR_ROM": "read-only", "CVAR_USER_CREATED": "user", "CVAR_TEMP": "temp",
    "CVAR_CHEAT": "cheat", "CVAR_NORESTART": "norestart", "CVAR_WOLFINFO": "wolfinfo",
    "CVAR_UNSAFE": "unsafe", "CVAR_SERVERINFO_NOUPDATE": "serverinfo-noupdate",
}


def nice_flags(f):
    f = f.strip()
    if f in ("0", ""):
        return ""
    names = []
    for tok in re.split(r"\s*\|\s*", f):
        tok = tok.strip()
        names.append(CVAR_FLAG_NAMES.get(tok, tok.replace("CVAR_", "").lower()))
    return ", ".join(n for n in names if n and n != "0")


def get_cvars(path, marker):
    blk = c_block(read(path), marker)
    out = []
    seen = set()
    for line in blk.splitlines():
        if line.strip().startswith("//"):
            continue
        m = re.match(r'\s*\{\s*(?:&\s*\w+|NULL)\s*,\s*"([^"]+)"\s*,\s*("((?:[^"\\]|\\.)*)"|[\w.]+)\s*,\s*([^,}]*)', line)
        if not m:
            continue
        name = m.group(1)
        if name in seen:
            continue
        seen.add(name)
        default = m.group(3) if m.group(3) is not None else m.group(2)
        comment = re.search(r"//\s*(.*)$", line)
        out.append(dict(name=name, default=strip_colors(c_unescape(default)),
                        flags=nice_flags(m.group(4)), comment=comment.group(1).strip() if comment else ""))
    return out


def extra_server_cvars(known):
    """Server cvars registered with trap_Cvar_Register outside gameCvarTable (for example g_serverInfo)."""
    out = []
    seen = set(known)
    for m in re.finditer(r'trap_Cvar_Register\(\s*&\s*\w+\s*,\s*"([^"]+)"\s*,\s*"((?:[^"\\]|\\.)*)"\s*,\s*([^)]*?)\s*\)',
                         read("src/game/g_main.c")):
        name = m.group(1)
        if name in seen:
            continue
        seen.add(name)
        out.append(dict(name=name, default=strip_colors(c_unescape(m.group(2))),
                        flags=nice_flags(m.group(3)), comment=""))
    return out


CVAR_GROUPS = [
    ("Overzealous security and database", lambda n: n in ("g_requireAdminAuth", "g_playerDB",
        "g_playerDBStoreIP", "g_playerDBAutoInit", "g_ownerGUID", "g_ozObserve")),
    ("Voting", lambda n: n.startswith("vote_") or n in ("g_voting", "voteFlags")),
    ("Map voting and campaigns", lambda n: n.startswith("g_mapVote") or n in ("g_maxMapsVotedFor",
        "g_minMapAge", "g_excludedMaps", "nextmap", "nextcampaign", "g_campaignFile",
        "g_currentCampaign", "g_currentCampaignMap", "g_oldCampaign", "campaign_maps", "g_currentRound")),
    ("Match and teams", lambda n: n.startswith(("match_", "team_", "g_lms_")) or n in (
        "g_warmup", "g_doWarmup", "g_warmupLatch", "g_intermissionTime", "g_intermissionReadyPercent",
        "timelimit", "g_nextTimeLimit", "g_userTimeLimit", "g_teamForceBalance", "g_noTeamSwitching",
        "g_autoFireteams", "g_balancedteams", "g_swapteams", "g_altStopwatchMode", "g_minGameClients")),
    ("XP and skills", lambda n: n.startswith(("g_XP", "skill_")) or n in ("g_maxXP", "g_resetXPMapCount",
        "g_constructiblexpsharing")),
    ("Logging, reports and messages", lambda n: n.startswith(("g_log", "server_motd")) or n in (
        "g_ReportFile", "g_viewreport_level", "g_announcer", "g_msgs", "g_msgpos", "g_multikillTime")),
    ("Bots and Lua", lambda n: n.startswith(("omnibot_", "lua_")) or n in ("g_botDifficulty", "g_allowBotSwap")),
    ("Admin, bans and chat", lambda n: n.startswith("g_censor") or n in ("g_shrubbot", "g_tyranny",
        "g_banIPs", "g_filterBan", "g_autoTempBan", "g_autoTempBanTime", "g_complaintlimit",
        "g_ipcomplaintlimit", "g_disableComplaints", "g_password", "sv_privatepassword", "refereePassword",
        "g_privateMessages", "g_voiceChatsAllowed", "g_customChat", "g_shortcuts", "ip_max_clients",
        "g_inactivity", "g_spectatorInactivity", "g_needpass")),
    ("Debugging", lambda n: n.startswith("g_debug") or n in ("developer", "g_scriptDebug",
        "g_scriptDebugLevel", "nq_test")),
]


def group_cvars(cvars):
    groups = {g: [] for g, _ in CVAR_GROUPS}
    groups["Gameplay and other"] = []
    for cv in cvars:
        for g, pred in CVAR_GROUPS:
            if pred(cv["name"]):
                groups[g].append(cv)
                break
        else:
            groups["Gameplay and other"].append(cv)
    return groups


def get_votes():
    blk = c_block(read("src/game/g_vote.c"), "aVoteInfo[] =")
    rx = re.compile(r'\{\s*0x\w+\s*,\s*"([^"]+)"\s*,\s*\w+\s*,\s*"([^"]*)"\s*,\s*"((?:[^"\\]|\\.)*)"')
    out = []
    for name, title, desc in rx.findall(blk):
        d = strip_colors(c_unescape(desc)).strip()
        args, _, rest = d.partition("  ")
        if not args.startswith("<") and not args.startswith("("):
            rest, args = d, ""
        out.append((name, args.strip(), rest.strip() or title))
    return out


def get_osp():
    blk = c_block(read("src/game/g_cmds_ext.c"), "aCommandInfo[] =")
    rx = re.compile(r'\{\s*"([^"]+)"\s*,\s*\w+\s*,\s*\w+\s*,\s*\w+\s*,\s*"((?:[^"\\]|\\.)*)"')
    return [(n, strip_colors(c_unescape(d)).lstrip(":").strip()) for n, d in rx.findall(blk)]


def bg_hash(s):
    h, k = 0, 119
    for ch in s:
        c = ord(ch)
        if "A" <= ch <= "Z":
            c += 32
        h += c * k
        k += 1
    return 0 if h == -1 else h


def get_client_cmds():
    src = read("src/game/g_cmds.c")
    start = src.index("void ClientCommand( int clientNum )")
    end = src.index("\n}\n", start)
    body = src[start:end]
    names = set(re.findall(r'Q_stricmp\s*\(\s*cmd\s*,\s*"([^"]+)"\s*\)', body))
    defs = dict((k, int(v)) for k, v in re.findall(r"#define\s+(\w+_HASH)\s+(\d+)", read("src/game/bg_public.h")))
    for case in set(re.findall(r"case\s+(\w+_HASH)", body)):
        if case not in defs:
            continue
        base = case[:-5].lower()
        for cand in (base, base.replace("_", ""), base.replace("_r", "_r")):
            if bg_hash(cand) == defs[case]:
                names.add(cand)
                break
    names.update(re.findall(r'G_OZ_ClientCommand|"(oz\w+)"', ""))
    return sorted(names, key=str.lower)


def get_lua():
    blk = c_block(read("src/game/g_lua.c"), "etlib[] = {", "};")
    groups, cur = [], None
    for line in blk.splitlines():
        s = line.strip()
        if s.startswith("//"):
            c = s.lstrip("/ ").strip()
            if c and not c.startswith("{") and not re.match(r"^(IlDuca|core|jaquboss|\w+ -)", c):
                cur = [c, []]
                groups.append(cur)
            continue
        m = re.match(r'\{\s*"(\w+)"', s)
        if m:
            if cur is None:
                cur = ["General", []]
                groups.append(cur)
            cur[1].append(m.group(1))
    callbacks = sorted(set(re.findall(r'"(et_[A-Za-z]+)"', read("src/game/g_lua.c"))))
    return [g for g in groups if g[1]], callbacks


def get_console_cmds():
    s = read("src/game/g_svcmds.c")
    cc = s[s.index("qboolean ConsoleCommand( void )"):]
    names = set(re.findall(r'Q_stricmp\s*\(\s*cmd\s*,\s*"([^"]+)"', cc))
    return sorted(names, key=str.lower)


def get_cgame_cmds():
    blk = c_block(read("src/cgame/cg_consolecmds.c"), "commands[] =")
    out, debug = [], False
    for line in blk.splitlines():
        s = line.strip()
        if s.startswith("#ifdef _DEBUG"):
            debug = True
        elif s.startswith("#endif"):
            debug = False
        m = re.match(r'\{\s*"([^"]+)"', s)
        if m and not debug:
            out.append(m.group(1))
    return sorted(set(out), key=str.lower)


def get_weapons():
    rows = []
    for p in sorted((ROOT / "pak/weapons").glob("*.weap"), key=lambda x: x.name.lower()):
        t = p.read_text(errors="replace").replace("\r\n", "\n")
        t = re.sub(r"/\*.*?\*/", "", t, flags=re.S)
        t = re.sub(r"//[^\n]*", "", t)
        both = re.search(r"\bboth\s*\{(.*?)\n\s*\}", t, re.S)
        if not both:
            rows.append([p.name, "", "", "", "", "client-side definition only (models, sounds); "
                         "stats are set in game code"])
            continue
        b = both.group(1)

        def val(key):
            m = re.search(r"^\s*%s\s+(\"[^\"]*\"|\S+)" % key, b, re.M | re.I)
            return m.group(1).strip('"') if m else ""
        feats = [k for k in ("headshotWeapon", "bulletReflection", "DistanceFalloff", "firstPersonWeapon")
                 if re.search(r"^\s*%s\s*$" % k, b, re.M | re.I)]
        rows.append([p.name, val("name"), val("statname"), val("damage"), val("spread"),
                     ", ".join(f.replace("Weapon", "").replace("bullet", "") for f in feats)])
    return rows


def get_wp_enum():
    t = read("src/game/bg_misc.c")
    blk = t[t.index("char *WP_names[WP_NUM_WEAPONS]"):]
    blk = blk[:blk.index("};")]
    return re.findall(r'"(WP_\w+)"', blk)


def get_weapon_switches():
    """[(define, cvar, value, [WP_* ids])] from BG_WeaponOffBit() in bg_misc.c, so the
    table follows the code. Bits that are not a weapon ID (throwing knives) get []."""
    t = read("src/game/bg_misc.c")
    blk = t[t.index("int BG_WeaponOffBit("):]
    blk = blk[:blk.index("\n}\n")]
    vals = flag_reference.define_values()
    ids, pending = {}, []
    for tok in re.finditer(r"case\s+(WP_\w+)\s*:|bit\s*=\s*(WOF2?_\w+)", blk):
        if tok.group(1):
            pending.append(tok.group(1))
        else:
            ids.setdefault(tok.group(2), []).extend(pending)
            pending = []
    out = []
    for name, v in vals.items():
        m = re.match(r"WOF(2?)_(\w+)$", name)
        if not m or m.group(2) in ("ALL", "DEFAULT"):
            continue
        out.append((name, "g_weaponsOff2" if m.group(1) else "g_weaponsOff", v, ids.get(name, [])))
    out.sort(key=lambda r: (r[1], r[2]))
    return out


def get_make_targets():
    mk = read("Makefile").splitlines()
    out = []
    for i, line in enumerate(mk):
        m = re.match(r"^([a-z][a-z0-9_-]*):", line)
        if m and m.group(1) in ("all", "clean", "test", "test-matrix", "pk3", "pk3-all", "server-dist", "all-dist"):
            j = i - 1
            com = []
            while j >= 0 and mk[j].startswith("#"):
                com.insert(0, mk[j].lstrip("# ").strip())
                j -= 1
            out.append((m.group(1), " ".join(com)))
    return out


def git_info():
    try:
        h = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
            text=True,
        ).strip()
        dirty = subprocess.check_output(
            ["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no"],
            text=True,
        ).strip()
        if dirty:
            h += " (working tree modified)"
    except Exception:
        h = "unknown"
    return h


def version():
    m = re.search(r'#define\s+OVERZEALOUS_VERSION\s+"([^"]+)"', read_all_headers())
    return m.group(1) if m else "0.3.0-dev"


def read_all_headers():
    out = []
    for p in (ROOT / "src/game").glob("*.h"):
        out.append(p.read_text(errors="replace"))
    return "\n".join(out)


# ---------------------------------------------------------------- document
class ManualDoc(BaseDocTemplate):
    def __init__(self, filename, **kw):
        super().__init__(filename, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
                         topMargin=MARGIN + 4, bottomMargin=MARGIN, **kw)
        frame = Frame(MARGIN, MARGIN, TEXT_W, PAGE_H - 2 * MARGIN - 4, id="f")
        self.addPageTemplates([PageTemplate("cover", [frame], onPage=self._cover),
                               PageTemplate("body", [frame], onPageEnd=self._page)])
        self.section = ""

    def beforeDocument(self):
        self.section = "Contents"

    @staticmethod
    def _gradient_band(c, y, height, steps=120):
        """Draw a horizontal green->yellow bar, matching the menu rules.

        reportlab has no gradient primitive, so the band is a run of thin
        rectangles interpolated between the two brand colours.
        """
        start = (0x3c / 255.0, 0xdc / 255.0, 0x46 / 255.0)
        end = (0xf0 / 255.0, 0xdc / 255.0, 0x28 / 255.0)
        w = PAGE_W / steps
        for i in range(steps):
            t = i / (steps - 1.0)
            c.setFillColorRGB(*(start[k] * (1 - t) + end[k] * t for k in range(3)))
            c.rect(i * w, y, w + 0.6, height, stroke=0, fill=1)

    def _cover(self, c, doc):
        c.saveState()
        # Top masthead: the art's near-black green with a green->yellow
        # keyline beneath it, echoing the rules that frame the main menu.
        c.setFillColor(colors.HexColor("#03180a"))
        c.rect(0, PAGE_H - 34 * mm, PAGE_W, 34 * mm, stroke=0, fill=1)
        self._gradient_band(c, PAGE_H - 37 * mm, 3 * mm)
        # bottom band, same treatment in miniature
        c.setFillColor(colors.HexColor("#03180a"))
        c.rect(0, 0, PAGE_W, 14 * mm, stroke=0, fill=1)
        self._gradient_band(c, 14 * mm, 1.4 * mm)
        # a muted rule under the title block
        c.setStrokeColor(RULE)
        c.setLineWidth(0.8)
        c.line(MARGIN + 18 * mm, PAGE_H - 96 * mm, PAGE_W - MARGIN - 18 * mm, PAGE_H - 96 * mm)
        c.restoreState()

    def _page(self, c, doc):
        c.saveState()
        # running head: title in deep green, current section in mid green
        c.setFont("DV-B", 7.5)
        c.setFillColor(ACCENT)
        c.drawString(MARGIN, PAGE_H - MARGIN + 6, "OVERZEALOUS")
        # measure the wordmark rather than guessing an offset: the bold face
        # at 7.5pt is wider than the old 22mm guess, which overlapped it.
        mark_w = c.stringWidth("OVERZEALOUS", "DV-B", 7.5)
        c.setFont("DV", 7.5)
        c.setFillColor(GREY)
        c.drawString(MARGIN + mark_w + 3, PAGE_H - MARGIN + 6, "manual")
        c.setFillColor(ACCENT2)
        c.drawRightString(PAGE_W - MARGIN, PAGE_H - MARGIN + 6, self.section[:88])
        c.setStrokeColor(RULE)
        c.setLineWidth(0.5)
        c.line(MARGIN, PAGE_H - MARGIN + 3, PAGE_W - MARGIN, PAGE_H - MARGIN + 3)
        # footer: page number inside a small accent pill
        label = "%d" % doc.page
        c.setFont("DV-B", 7.6)
        w = c.stringWidth(label, "DV-B", 7.6) + 7
        c.setFillColor(HEADBG)
        c.roundRect(PAGE_W / 2 - w / 2, MARGIN - 21, w, 10, 3, stroke=0, fill=1)
        c.setFillColor(BRAND_YELLOW)
        c.drawCentredString(PAGE_W / 2, MARGIN - 18, label)
        c.restoreState()

    def afterFlowable(self, f):
        if isinstance(f, Heading):
            lvl = f.toc_level
            if lvl <= 2:
                self.notify("TOCEntry", (lvl, f.plain, self.page, f.key))
            self.canv.bookmarkPage(f.key)
            self.canv.addOutlineEntry(f.plain[:120], f.key, level=min(lvl, 3), closed=lvl >= 1)
            if lvl <= 1:
                self.section = f.plain


def part(title, intro=None):
    """A divider page: coloured rule, big title, and the part's purpose."""
    rule = Table([[""]], colWidths=[TEXT_W], rowHeights=[3])
    rule.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), ACCENT),
                              ("LEFTPADDING", (0, 0), (-1, -1), 0),
                              ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                              ("TOPPADDING", (0, 0), (-1, -1), 0),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    flow = [NextPageTemplate("body"), PageBreak(), Spacer(1, 62 * mm), rule, Spacer(1, 7),
            H(escape(title), 0)]
    if intro:
        flow.append(Spacer(1, 4))
        flow.append(P(intro))
    # a thin teal keyline closes the block
    tail = Table([[""]], colWidths=[TEXT_W * 0.22], rowHeights=[1.6])
    tail.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), ACCENT2),
                              ("LEFTPADDING", (0, 0), (-1, -1), 0),
                              ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                              ("TOPPADDING", (0, 0), (-1, -1), 0),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    flow += [Spacer(1, 8), tail, PageBreak()]
    return flow


def build(out):
    shrub = get_shrubbot()
    flags = get_flags()
    gcv = get_cvars("src/game/g_main.c", "gameCvarTable[] =")
    gcv += extra_server_cvars({c["name"] for c in gcv})
    ccv = get_cvars("src/cgame/cg_main.c", "cvarTable[] =")
    votes = get_votes()
    osp = get_osp()
    ccmds = get_client_cmds()
    lua_groups, lua_cb = get_lua()
    svcmds = get_console_cmds()
    cgcmds = get_cgame_cmds()
    weapons = get_weapons()
    wp = get_wp_enum()
    switches = get_weapon_switches()
    targets = get_make_targets()
    ver = version()
    commit = git_info()
    source_epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if source_epoch:
        today = datetime.datetime.fromtimestamp(
            int(source_epoch), datetime.timezone.utc
        ).date().isoformat()
    else:
        today = datetime.date.today().isoformat()

    story = []
    # cover
    story += [Spacer(1, 52 * mm), P("OVERZEALOUS", "title"), Spacer(1, 6),
              P("Complete server and administration manual", "subtitle"), Spacer(1, 14),
              P("Version %s &nbsp;·&nbsp; source commit %s" % (escape(ver), escape(commit)), "center"),
              P("Generated %s from the repository by tools/make_manual.py" % today, "center"),
              Spacer(1, 30 * mm),
              P("An experimental Enemy Territory mod for ET: Legacy, derived from No Quarter, with selected "
                "Jaymod- and Oz-inspired administration. Not an official No Quarter, Jaymod, Oz or ET: Legacy "
                "release. Read the legal and provenance sections before deploying or distributing.", "center"),
              Spacer(1, 18 * mm),
              table([["Contents at a glance", ""],
                     ["Part I", "Operator guide: install, fresh server, admins, operation, troubleshooting"],
                     ["Part II", "Project documentation: INSTALL, security and player database"],
                     ["Part III", "Reference from source: %d shrubbot commands, %d admin flags, %d votes, "
                      "%d bit-flag cvars, %d server cvars, %d client cvars, %d weapons, %d Lua functions"
                      % (len(shrub), len(flags), len(votes),
                         len(flag_reference.SERVER) + len(flag_reference.CLIENT), len(gcv), len(ccv), len(weapons),
                         sum(len(g[1]) for g in lua_groups))],
                     ["Appendix A", "Supporting material: README, inventory, bug sweep, provenance, LEGAL, UI cvars, build"], ["Appendix B", "What's new: change log, release history, contributors"]], [24, 76])]
    story.append(NextPageTemplate("body"))
    story.append(PageBreak())
    toc = TableOfContents()
    toc.levelStyles = [S["toc0"], S["toc1"], S["toc2"]]
    toc.dotsMinLevel = 1
    story += [P("<b>Contents</b>", "h1"), toc]

    # Part I
    story += part("Part I — Operator guide",
                  "Practical setup and operation for server owners. Written for this release; it summarises "
                  "the detailed documents in Part II and points to the reference tables in Part III.")
    story += md_to_flow(read("docs/manual/operator-guide.md"), base_level=1)

    # Part II
    story += part("Part II — Project documentation",
                  "The repository documents, reproduced in full. Markdown files are typeset; plain-text "
                  "files are shown verbatim.")
    story += text_doc("INSTALL.txt", "INSTALL.txt — installation on all platforms")
    for rel, title in [("docs/security-identity.md", "Admin credentials, device identity and detection"),
                       ("docs/player-database.md", "Unified player/admin database")]:
        if (ROOT / rel).exists():
            story.append(PageBreak())
            story += md_to_flow(read(rel), base_level=1, title=title, skip_first_h1=True)

    # Part III
    story += part("Part III — Reference",
                  "Everything in this part is extracted from the source code when the manual is built "
                  "(src/game, src/cgame, pak/weapons and the Makefile).")
    story.append(H("Server and client at a glance", 1))
    story.append(P("Part III is ordered from server to client. Everything the server decides lives in the "
                   "server sections; everything a player sets lives in the client sections at the end. "
                   "The bit-field settings section comes before the cvar tables and covers both server and "
                   "client bit fields, so check it when a value is unclear."))
    story.append(table([["Where", "What it covers", "Who sets it", "Where to read it"],
                        ["Server", "Admin commands and flags, server console, votes, weapons, Lua, bit-flag and server cvars",
                         "Server owner, in server.cfg or via RCON", "Sections up to and including Server cvars"],
                        ["Client", "Player commands, client (cgame) commands and cvars, UI cvars",
                         "Each player, in their own config or menus", "Sections from Player (client) commands to the end of Client cvars"],
                        ["Build", "Make targets, module file names", "Developers and packagers", "Appendix A: Build targets"]],
                       [12, 42, 24, 22], mono_cols=(0,)))

    # Admin commands
    story.append(H("Shrubbot admin commands", 1))
    story.append(P("Type commands in chat with a <b>!</b> prefix (for example <font name='DVM'>!kick 3 spam</font>), "
                   "or silently in the console as <font name='DVM'>/!command</font> with flag 3. A level can use a "
                   "command when the command's flag character is in the level's flag string; <b>*</b> grants all "
                   "flags. <b>Tyranny</b> commands also need <font name='DVM'>g_tyranny 1</font>; <b>cheat</b> "
                   "commands need cheats enabled. Commands marked <b>console</b> must be run from the trusted "
                   "server console. Arguments in [square brackets] are required, (round brackets) optional. "
                   "%d entries." % len(shrub)))
    rows = [["Command", "Flag", "Type", "Usage", "Description"]]
    for c in shrub:
        kind = {"SCMDF_TYRANNY": "tyranny", "SCMDF_CHEAT": "cheat", "0": ""}.get(c["kind"], c["kind"])
        if c["help"].lower().startswith("console-only"):
            kind = (kind + " console").strip()
        syn = SYNTAX_FIX.get(c["name"], c["syntax"])
        rows.append(["!" + c["name"], c["flag"], kind, syn, c["help"]])
    story.append(table(rows, [13, 6, 9, 25, 47], mono_cols=(0, 1, 3)))

    story.append(H("Commands by flag", 2))
    byflag = {}
    for c in shrub:
        byflag.setdefault(c["flag"], []).append(c["name"])
    rows = [["Flag", "Commands"]]
    for f in sorted(byflag, key=lambda x: (not x.isalpha(), x.lower(), x)):
        rows.append([f, ", ".join("!" + n for n in sorted(set(byflag[f])))])
    story.append(table(rows, [6, 94], mono_cols=(0,)))

    # Flags
    story.append(H("Admin level flags", 1))
    story.append(P("Special flags change how an admin is treated rather than unlocking one command. The "
                   "fine-grained flags (introduced by Overzealous) are <b>deny-only</b>: present = denied, absent = "
                   "no restriction; the server console is always allowed."))
    rows = [["Flag", "Meaning"]]
    for ch in "1234567890!@?":
        rows.append([ch, FLAG_TEXT[ch]])
    story.append(table(rows, [6, 94], mono_cols=(0,)))
    story.append(Spacer(1, 6))
    rows = [["Flag", "Define", "Meaning"]]
    for ch, name, com in flags:
        if name.startswith("SBF_CAN_"):
            rows.append([ch, name, FLAG_TEXT.get(ch, com)])
    story.append(table(rows, [6, 26, 68], mono_cols=(0, 1)))

    # Database / security console commands
    story.append(H("Server console commands", 1))
    story.append(P("Run in the server console or via RCON. Overzealous adds the security and database commands "
                   "below; the full list of console commands recognised by the game module follows."))
    sec_rows = [["Command", "Purpose"],
                ["oz_security", "Show credential-store status and the 32-hex server scope."],
                ["oz_enroll <GUID>", "Create a login key in the player database for a verified admin, plus a copy file named for their PC (prints the path, never the key)."],
                ["oz_exportkey <GUID>", "Write another copy of a stored login key (never overwrites an existing file)."],
                ["oz_revoke <GUID>", "Revoke an admin credential."],
                ["dbstatus", "Database path, schema version and record counts."],
                ["dbinit", "Initialise an empty database with default levels (when auto-init is off)."],
                ["dbimport", "One-time import of the g_shrubbot file into an empty database."],
                ["dbbackup", "Write a consistent backup of players.sqlite3."],
                ["dbreports", "Read the newest 20 player reports stored in the database."],
                ["dbload / dbsave", "Reload from / flush to the database."],
                ["levadd / levedit / levdelete", "Add, edit or delete admin levels (console only)."],
                ["useredit / userdelete", "Edit a profile's level, note or flags; delete an offline profile."],
                ["ban / unban", "Temporary ban with reason; remove a ban by number."]]
    story.append(table(sec_rows, [30, 70], mono_cols=(0,)))
    story.append(H("All game-module console commands", 2))
    story.append(P(", ".join("<font name='DVM'>%s</font>" % escape(n) for n in svcmds)))

    # Votes
    story.append(H("Votes (/callvote)", 1))
    story.append(P("Each vote is enabled by the matching <font name='DVM'>vote_allow_&lt;name&gt;</font> cvar. "
                   "<font name='DVM'>vote_limit</font> and <font name='DVM'>vote_percent</font> apply to all votes. "
                   "Referees can call disabled votes."))
    rows = [["Vote", "Arguments", "Description"]] + [[n, a, d] for n, a, d in votes]
    story.append(table(rows, [22, 18, 60], mono_cols=(0, 1)))

    # Weapons
    story.append(H("Weapons", 1))
    n_inv = min(len(wp), 64)
    story.append(P("%d weapon definition files in <font name='DVM'>pak/weapons</font> (values from the "
                   "<i>both</i> block: damage per hit and base spread). The WP_* enum has %d IDs: ET: Legacy "
                   "networks exactly 64 inventory weapons (IDs 0-63, MAX_WEAPONS 64), and IDs 64-%d are "
                   "entity-only (thrown or placed objects that never sit in an inventory: the M97 merged into "
                   "the shotgun, the smoke trail, the map mortar, and the Bouncing Betty, poison-gas landmine and "
                   "molotov types)." % (len(weapons), len(wp), len(wp) - 1)))
    story.append(table([["File", "Name", "Stats name", "Damage", "Spread", "Traits"]] + weapons,
                       [22, 20, 20, 9, 9, 20], mono_cols=(0,)))
    story.append(H("Weapon enum (WP_*)", 2))
    story.append(P("<b>Inventory (networked):</b> " + ", ".join(
        "%d&nbsp;<font name='DVM'>%s</font>" % (i, w) for i, w in enumerate(wp[:n_inv]))))
    if len(wp) > n_inv:
        story.append(P("<b>Entity-only:</b> " + ", ".join(
            "%d&nbsp;<font name='DVM'>%s</font>" % (i + n_inv, w) for i, w in enumerate(wp[n_inv:]))))

    # Per-weapon on/off switches (g_weaponsOff / g_weaponsOff2)
    story.append(H("Switching weapons on and off", 2))
    story.append(P("Every weapon from ET, No Quarter and Jaymod has its own bit in "
                   "<font name='DVM'>g_weaponsOff</font> (guns, default 0) or "
                   "<font name='DVM'>g_weaponsOff2</font> (grenades, explosives, tools and moves, default "
                   "4096 = molotov off). Add the values of the weapons to switch off and set the total; it takes "
                   "effect immediately. A switched-off weapon is greyed out in the limbo menu, is not given at "
                   "spawn, by <font name='DVM'>/give</font>, war modes or level-ups, cannot be picked up, and is "
                   "taken from anyone holding it. If every primary of a class is off, the class spawns with the "
                   "next allowed class weapon, or only its pistol. Scoped, deployed, silenced and detonator modes "
                   "follow the base weapon, as the ID column shows."))
    rows = [["Value", "Switch", "Weapon IDs it covers"]]
    for cvar in ("g_weaponsOff", "g_weaponsOff2"):
        rows.append(["", "-- %s --" % cvar, ""])
        for name, cv, v, ids in switches:
            if cv == cvar:
                rows.append([str(v), name, ", ".join(ids) if ids else "(knife alt-fire throw; not a weapon ID)"])
    story.append(table(rows, [13, 30, 57], mono_cols=(0, 1, 2)))
    story.append(Spacer(1, 6))
    story.append(table([["Example", "Effect"],
                        ["set g_weaponsOff 98304", "No Panzerfaust (32768) and no Bazooka (65536)."],
                        ["set g_weaponsOff 29360128", "No covert ops rifles: scoped Garand (4194304) + "
                         "scoped K43 (8388608) + FG42 (16777216)."],
                        ["set g_weaponsOff2 0", "Everything on, including the molotov."],
                        ["set g_weaponsOff2 4099", "Molotov off (default 4096) plus no frag grenades of either "
                         "team (1 + 2)."],
                        ["set g_weaponsOff2 2", "Molotov on; Allied frag grenades off, so Allied grenade slots "
                         "throw only molotovs."],
                        ["set g_weaponsOff2 4192", "Molotov off plus Bouncing Betty (64) and poison-gas (128) "
                         "landmines off: engineers keep standard mines only."]], [32, 68], mono_cols=(0,)))
    story.append(Spacer(1, 6))
    story.append(P("<b>Molotov.</b> The engine has no free inventory slot, so the molotov is a type of the frag "
                   "grenade slot and uses the same ammo. With molotovs on, alt-fire while holding grenades, or "
                   "<font name='DVM'>/nadetype frag|molotov</font> (no argument toggles), switches the type. "
                   "If the team's frag grenade is off but molotovs are on, the slot throws only molotovs. A "
                   "landed molotov burns for 8 seconds, doing fire damage around it every half second; "
                   "clients draw flames, a burn sound and an orange light."))
    story.append(P("<b>Landmine types.</b> Alt-fire with landmines, or "
                   "<font name='DVM'>/minetype standard|betty|gas</font>, picks the type of the next mine. "
                   "Switched-off types are skipped; engineers lose the landmine slot only when all three types "
                   "(32, 64 and 128) are off. <b>Careful:</b> switching off pliers (4194304), dynamite (16) or "
                   "the revive syringe (65536) can make objectives or revives impossible."))
    story.append(H("Experimental adrenaline bits", 2))
    story.append(table([["Setting", "Effect"],
                        ["g_medics + 8192", "Enable WP_ADRENALINE_SHARE (shared syringe, slot 63). Needs g_adrenaline 256."],
                        ["g_medics + 16384", "Enable /adrenother for level-4 medics holding the syringe."],
                        ["g_medics + 32768", "Medics never have adrenaline (overrides g_adrenaline 256); also disables the shared syringe and blocks injecting medics."],
                        ["g_medics 8257", "Default 65 plus the shared syringe."],
                        ["g_medics 24641", "Default 65 plus both features."]], [25, 75], mono_cols=(0,)))

    # Lua
    story.append(H("Lua scripting API", 1))
    story.append(P("Load scripts with <font name='DVM'>lua_modules \"a.lua b.lua\"</font>; restrict them with "
                   "<font name='DVM'>lua_allowedModules</font> (SHA-1 signatures). Functions live in the "
                   "<font name='DVM'>et</font> table (for example <font name='DVM'>et.G_Print()</font>). "
                   "<font name='DVM'>lua_status</font> lists loaded scripts. Lua hooks never see /ozauth or "
                   "/ozfingerprint proof traffic."))
    rows = [["Group", "Functions"]] + [[g, ", ".join(fns)] for g, fns in lua_groups]
    story.append(table(rows, [22, 78], mono_cols=(1,)))
    story.append(H("Callbacks", 2))
    story.append(P("Define any of these global functions in a script: " +
                   ", ".join("<font name='DVM'>%s</font>" % c for c in lua_cb) + "."))

    # Bit-flag settings (same data as docs/server-flags.md)
    flag_server, flag_client = flag_reference.all_tables()
    story.append(H("Bit-flag settings", 1))
    story.append(P("These cvars are bit fields: add the numbers of the options you want and set the total, for "
                   "example <font name='DVM'>set g_medics 32833</font> (default 65 + 32768, no adrenaline for "
                   "medics) or <font name='DVM'>set g_slashKill 256</font> (no /kill during combat). Values are read "
                   "from the source headers when the manual is built; the same tables are in "
                   "<font name='DVM'>docs/server-flags.md</font>. %d server and %d client bit-field cvars."
                   % (len(flag_server), len(flag_client))))
    story.append(table([["Want", "Setting"],
                        ["Medics have no adrenaline", "add **32768** to g_medics (default 65 → 32833)"],
                        ["Nobody can /kill during combat", "add **256** to g_slashKill; length with "
                         "g_slashKillCombatTime (seconds, default 5)"],
                        ["Old NQ rule: no /kill 3 s after being hit", "add 64 to g_slashKill"]], [40, 60]))
    for heading, tables in (("Server", flag_server), ("Client (player)", flag_client)):
        for cvar, default, scope, summary, rows in tables:
            story.append(H("%s — %s" % (escape(cvar), heading.lower()), 2))
            story.append(P(inline("%s Default **%s**; %s." % (summary, default, scope))))
            story.append(table([["Value", "Name", "Effect"]] + [[str(v), n, m] for v, n, m in rows],
                               [9, 33, 58], mono_cols=(0, 1)))
    story.append(H("Related numeric settings", 2))
    story.append(table([["Cvar", "Default", "Meaning"]] + [list(r) for r in flag_reference.OTHER],
                       [24, 14, 62], mono_cols=(0,)))

    # Cvars
    story.append(H("Server cvars", 1))
    story.append(P("All %d cvars registered by the game module, grouped by topic, with their defaults and flags "
                   "from <font name='DVM'>gameCvarTable</font>. Descriptions are given where the meaning is "
                   "clear; NQ bit-field cvars combine values by adding them." % len(gcv)))
    for g, items in group_cvars(gcv).items():
        if not items:
            continue
        story.append(H(escape(g), 2))
        rows = [["Cvar", "Default", "Flags", "Description"]]
        for cv in sorted(items, key=lambda x: x["name"].lower()):
            desc = CVAR_DESC.get(cv["name"], "")
            rows.append([cv["name"], cv["default"], cv["flags"], desc])
        story.append(table(rows, [24, 16, 15, 45], mono_cols=(0, 1)))

    # Client commands
    story.append(H("Player (client) commands", 1))
    story.append(P("Typed in the client console with a leading slash. Overzealous adds "
                   "<font name='DVM'>/ozauth &lt;scope&gt;</font> (admin login), "
                   "<font name='DVM'>/ozfingerprint &lt;scope&gt;|off</font> (optional consent-based device hash), "
                   "<font name='DVM'>/adrenother</font>, <font name='DVM'>/knives</font>, "
                   "<font name='DVM'>/minetype [standard|betty|gas]</font> (landmine type; alt-fire with landmines also cycles it), "
                   "<font name='DVM'>/nadetype [frag|molotov]</font> (grenade type when molotovs are on; alt-fire with grenades also switches it), "
                   "<font name='DVM'>/warnings</font> and <font name='DVM'>!report</font>."))
    story.append(H("Game commands handled by the server", 2))
    story.append(P(", ".join("<font name='DVM'>/%s</font>" % escape(n) for n in ccmds)))
    story.append(H("OSP-style commands (/commands)", 2))
    story.append(table([["Command", "Description"]] + [[n, d] for n, d in osp], [20, 80], mono_cols=(0,)))
    story.append(H("Client-side (cgame) console commands", 2))
    story.append(P(", ".join("<font name='DVM'>%s</font>" % escape(n) for n in cgcmds)))

    story.append(H("Client cvars (cgame)", 1))
    story.append(P("All %d cvars registered by the client module (players set these in their own "
                   "config), with the defaults and flags from <font name='DVM'>cvarTable</font>."
                   % len(ccv)))
    rows = [["Cvar", "Default", "Flags", "Description"]]
    for cv in sorted(ccv, key=lambda x: x["name"].lower()):
        desc = CVAR_DESC.get(cv["name"], "")
        rows.append([cv["name"], cv["default"], cv["flags"], desc])
    story.append(table(rows, [26, 15, 14, 45], mono_cols=(0, 1)))

    # Appendix A: supporting material (not needed for running a server)
    story += part("Appendix A — Supporting material",
                  "The full README, project records, legal and provenance files, the user-interface cvars and the build reference. "
                  "Kept at the back so the operator and server reference stay short.")
    story += md_to_flow(read("README.md"), base_level=1, title="README — overview, build and features",
                        skip_first_h1=True)
    story.append(PageBreak())
    for rel, title in [("docs/import-inventory.md", "Cross-mod import inventory"),
                       ("docs/bug-sweep-2026-11-28.md", "Bug sweep 2026-11-28"),
                       ("PROVENANCE.md", "Provenance and credits"),
                       ("pak/MEDIA-PROVENANCE.md", "Media provenance")]:
        if (ROOT / rel).exists():
            story.append(PageBreak())
            story += md_to_flow(read(rel), base_level=1, title=title, skip_first_h1=True)
    story.append(PageBreak())
    story += text_doc("LEGAL", "LEGAL — legal and packaging review")
    # UI cvars were previously missing from the manual entirely.
    uicv = get_cvars("src/ui/ui_main.c", "cvarTable[] =")
    story.append(H("UI cvars (ui_)", 1))
    story.append(P("All %d cvars registered by the UI module; these back the in-game menus "
                   "and are saved with the player's config." % len(uicv)))
    rows = [["Cvar", "Default", "Flags", "Description"]]
    for cv in sorted(uicv, key=lambda x: x["name"].lower()):
        desc = CVAR_DESC.get(cv["name"], "")
        rows.append([cv["name"], cv["default"], cv["flags"], desc])
    story.append(table(rows, [26, 15, 14, 45], mono_cols=(0, 1)))

    # Build
    story.append(H("Build targets", 1))
    story.append(P("Build on Linux with GNU make; cross-compilation uses zig (bootstrapped into .cache). "
                   "Options: <font name='DVM'>PLATFORM=linux|windows|macos</font>, "
                   "<font name='DVM'>ARCH=x86_64|i386|arm64|universal</font>, "
                   "<font name='DVM'>WITH_OMNIBOT=1</font>. Tests: <font name='DVM'>make test</font> and "
                   "<font name='DVM'>python3 -m unittest discover -s tests</font>."))
    story.append(table([["Target", "Description"]] + [[t, d] for t, d in targets], [18, 82], mono_cols=(0,)))
    story.append(H("Module files", 2))
    story.append(table([["Platform", "Server", "Client / UI"],
                        ["Linux 32-bit", "qagame.mp.i386.so", "cgame.mp.i386.so, ui.mp.i386.so"],
                        ["Linux 64-bit", "qagame.mp.x86_64.so", "cgame.mp.x86_64.so, ui.mp.x86_64.so"],
                        ["Windows 32-bit", "qagame_mp_x86.dll", "cgame_mp_x86.dll, ui_mp_x86.dll"],
                        ["Windows 64-bit", "qagame_mp_x64.dll", "cgame_mp_x64.dll, ui_mp_x64.dll"],
                        ["macOS (universal)", "qagame_mac", "cgame_mac, ui_mac"]], [22, 30, 48], mono_cols=(1, 2)))

    # Appendix B: what's new
    story += part("Appendix B — What's new",
                  "The change log for this release first, then the archive of releases before 0.11. "
                  "Contributors come last.")
    story += text_doc("CHANGES", "Change log (CHANGES)")
    story.append(PageBreak())
    story += md_to_flow(read("docs/manual/release-history.md"), base_level=1, title="Release history (before 0.11)")
    if (ROOT / "CONTRIB").exists():
        story.append(PageBreak())
        story += text_doc("CONTRIB", "Contributors (CONTRIB)")

    doc = ManualDoc(str(out), title="Overzealous manual", author="Overzealous project",
                    subject="Server and administration manual, version %s" % ver)
    doc.multiBuild(story)
    return out


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "Overzealous-Manual.pdf"
    build(out)
    print("wrote", out)
