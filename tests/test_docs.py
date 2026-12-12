"""Documentation structure guards.

The docs are read by humans and typeset into the PDF manual, so most problems
are invisible to the compiler and to the runtime tests: a broken in-page link
just does nothing when clicked, a stale "what's new" quietly lies, and a
documented default that disagrees with the code sends an owner down the wrong
path. These checks cover that class of defect.
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS = [ROOT / "README.md"] + sorted((ROOT / "docs").glob("**/*.md"))


def prose(md):
    """The markdown with fenced code blocks removed.

    A shell comment inside a code block starts with '#', which looks exactly
    like an h1 to a line-based regex. Heading checks have to ignore fences or
    they flag every command example in the README.
    """
    out, fenced = [], False
    for line in md.splitlines():
        if line.strip().startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            out.append(line)
    return "\n".join(out)


def anchor(heading):
    """GitHub's heading-to-anchor rule, for the subset these docs use."""
    text = heading.strip().lower()
    text = re.sub(r"[^\w\s-]", "", text)
    return text.replace(" ", "-")


class DocStructureTest(unittest.TestCase):
    def test_in_page_links_resolve(self):
        """Every [text](#anchor) must point at a heading in the same file."""
        broken = []
        for path in DOCS:
            md = prose(path.read_text(encoding="utf-8", errors="replace"))
            heads = {anchor(h) for h in re.findall(r"^#{1,6}\s+(.+)$", md, re.M)}
            heads |= set(re.findall(r'<a name="([^"]+)"', md))
            for text, target in re.findall(r"\[([^\]]+)\]\(#([^)]+)\)", md):
                if target not in heads:
                    broken.append("%s: [%s](#%s)"
                                  % (path.relative_to(ROOT), text, target))
        self.assertFalse(broken, "broken in-page links:\n  " + "\n  ".join(broken))

    def test_relative_links_resolve(self):
        """Every link to a file in the repository must exist."""
        missing = []
        for path in DOCS:
            md = path.read_text(encoding="utf-8", errors="replace")
            for target in re.findall(r"\[[^\]]+\]\(([^)#:]+)(?:#[^)]*)?\)", md):
                if target.startswith(("http://", "https://", "mailto:")):
                    continue
                resolved = (path.parent / target).resolve()
                if not resolved.exists():
                    missing.append("%s -> %s"
                                   % (path.relative_to(ROOT), target))
        self.assertFalse(missing, "links to missing files:\n  " + "\n  ".join(missing))

    def test_documents_have_a_title_and_single_h1(self):
        """A second h1 splits the document in the PDF and reads as a new part."""
        for path in DOCS:
            md = prose(path.read_text(encoding="utf-8", errors="replace"))
            h1 = re.findall(r"^#\s+(.+)$", md, re.M)
            self.assertTrue(h1, "%s has no title" % path.relative_to(ROOT))
            self.assertEqual(len(h1), 1,
                             "%s has %d top-level headings: %s"
                             % (path.relative_to(ROOT), len(h1), h1))

    def test_operator_guide_has_no_stale_release_references(self):
        """'What's new' must describe this build, not an old one.

        It previously opened with "Changes since the last released build
        (PR #14 and PR #15)" long after both had shipped, which tells an
        operator nothing about the version in front of them.
        """
        text = (ROOT / "docs" / "manual" / "operator-guide.md").read_text()
        self.assertNotRegex(text, r"PR #\d+", "operator guide names a pull request")
        self.assertNotIn("last released build", text)

    def test_documented_admin_default_matches_the_code(self):
        """The docs must agree with the registered default.

        security-identity.md described mode 1 as requiring a key. It does not:
        g_requireAdminAuth defaults to 1, which trusts an ozgranted GUID with
        no key at all. An owner reading the old text would either do a key
        ceremony they did not need or think they were protected when they were
        not.
        """
        source = (ROOT / "src" / "game" / "g_main.c").read_text()
        m = re.search(r'"g_requireAdminAuth"\s*,\s*"(\d+)"', source)
        self.assertIsNotNone(m, "g_requireAdminAuth default not found in g_main.c")
        default = m.group(1)

        for name in ("docs/security-identity.md", "README.md"):
            text = (ROOT / name).read_text()
            self.assertIn("g_requireAdminAuth", text, name)
            self.assertIn("`%s` (default)" % default, text,
                          "%s does not mark %s as the default"
                          % (name, default))

    def test_no_placeholder_markers(self):
        """TODO/FIXME/XXX in shipped docs are unfinished work, not content."""
        offenders = []
        for path in DOCS:
            for n, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
                if re.search(r"\b(TODO|FIXME|XXX)\b", line):
                    offenders.append("%s:%d" % (path.relative_to(ROOT), n))
        self.assertFalse(offenders, "placeholder markers: " + ", ".join(offenders))


if __name__ == "__main__":
    unittest.main()
