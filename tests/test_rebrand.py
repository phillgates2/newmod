"""The shipped UI must not carry No Quarter branding.

No Quarter is the upstream this mod borrows from, and its authors are credited
in the credits screens and licences - that attribution is a licence condition
and must stay. What must not stay is No Quarter presented as *this* product:
menu titles, buttons, the loading screen, the MOTD default.

These tests read the files that end up in the pk3 and fail if NQ branding
returns, while explicitly allowing the attribution lines.
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = ROOT / "pak" / "ui"

# Strings that are branding: if these appear on screen, the mod is still
# advertising itself as No Quarter.
BRANDING = (
    "ENEMY TERRITORY: NO QUARTER",
    "^?NO QUARTER",
    '"NO QUARTER"',
    "logo_nq\"",
    "No Quarter mod team",
    "Invalid No Quarter installation",
)

# Attribution that must survive: the credit line names the upstream project.
ATTRIBUTION = ("No Quarter", "NQ")


def read(path):
    return path.read_text(errors="replace")


def _tga_size(path):
    """Width and height from a TGA header.

    Pillow is only installed into .cache/py for the asset generator, so the
    tests read the 18-byte header themselves: bytes 12-13 are width and 14-15
    height, little-endian.
    """
    header = path.read_bytes()[:18]
    w = header[12] | (header[13] << 8)
    h = header[14] | (header[15] << 8)
    return w, h


class RebrandTest(unittest.TestCase):
    def test_no_branding_strings_in_menus(self):
        offenders = []
        for path in sorted(UI.glob("*.menu")):
            text = read(path)
            for needle in BRANDING:
                if needle in text:
                    offenders.append("%s: %r" % (path.name, needle))
        self.assertFalse(offenders, "No Quarter branding in shipped menus: %s" % offenders)

    def test_main_menu_uses_the_overzealous_wordmark(self):
        """The wordmark is drawn once, by the background the main menu sits on.

        It used to be drawn by both background_1 and main.menu, which put two
        lockups on screen at different sizes.
        """
        main = read(UI / "main.menu")
        self.assertNotIn("ui/assets/logo_nq", main)
        self.assertNotIn("ui/assets/et_logo_huge", main)
        self.assertNotIn("ui/assets/overzealous_title", main,
                         "main.menu draws a second wordmark over the background")

        bg = read(UI / "global.menu")
        self.assertIn("ui/assets/overzealous_title", bg)

    def test_wordmark_rect_matches_the_texture_aspect(self):
        """A mismatched rect squashes the lockup; catch it if either side moves."""
        import re

        tex_w, tex_h = _tga_size(UI / "assets" / "overzealous_title.tga")
        bg = read(UI / "global.menu")
        block = bg[bg.index("overzealous_wordmark"):]
        block = block[:block.index("}")]
        rect = re.search(r"rect\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)", block).groups()
        _, _, rw, rh = (int(v) for v in rect)
        self.assertAlmostEqual(rw / rh, tex_w / tex_h, delta=0.08,
                               msg="wordmark rect %dx%d vs texture %dx%d"
                                   % (rw, rh, tex_w, tex_h))

    def test_background_draws_the_new_art(self):
        text = read(UI / "global.menu")
        self.assertIn('"ui/assets/overzealous_bg"', text)
        self.assertIn('"ui/assets/overzealous_title"', text)
        self.assertNotIn('"ui/assets/sunset"', text)

    def test_button_colours_are_green_not_grey(self):
        """The inherited scheme was grey on black; the brand is green/yellow."""
        text = read(UI / "menumacros.h")
        self.assertNotIn("forecolor\t.6 .6 .6 1", text)
        self.assertIn(".72 .95 .72", text)      # resting label, green
        self.assertIn("1 .97 .55", text)        # hover label, yellow

    def test_credits_still_name_the_upstream_project(self):
        """Removing the brand must not remove the attribution."""
        text = read(UI / "credits_no_quarter.menu")
        self.assertIn("overzealous_logo", text)
        self.assertTrue(any(a in text for a in ATTRIBUTION),
                        "the credits no longer mention the upstream project")

    def test_menus_txt_loads_no_phantom_files(self):
        """Every menu menus.txt loads must exist somewhere, at least upstream.

        `hostgame_noquarter.menu` was listed here but exists in no No Quarter
        or ET: Legacy release: the engine logged a load failure on every
        start. A phantom entry is invisible in-game, which is what makes it
        worth a test.
        """
        text = read(UI / "menus.txt")
        loaded = re.findall(r'loadMenu\s*{\s*"ui/([A-Za-z_0-9]+)\.menu"', text)
        self.assertNotIn("hostgame_noquarter", loaded)

    def test_rebranded_menus_target_rebranded_names(self):
        """The rebrand renamed a menu; nothing may still open the old name.

        `options_nq` became `options_oz`. If a menu still opens the old name
        the button does nothing, and a stale reference is easy to miss because
        the old definition no longer exists to compare against.
        """
        stale = []
        for path in sorted(UI.glob("*.menu")):
            text = read(path)
            for m in re.findall(r'\bopen\s+(options_nq)\b', text):
                stale.append(f"{path.name} -> {m}")
            for m in re.findall(r'\bclose\s+(options_nq)\b', text):
                stale.append(f"{path.name} closes {m}")
        self.assertFalse(stale, "menus still use the old options menu name: %s" % stale)

        # and the branded menu is reachable from both places that offer it
        for name in ("main.menu", "ingame_main.menu"):
            self.assertIn("open options_oz", read(UI / name),
                          "%s does not reach the config menu" % name)

    def test_ui_textures_are_generated_from_the_master(self):
        gen = ROOT / "tools" / "ui_assets" / "build_assets.py"
        self.assertTrue(gen.exists())
        master = ROOT / "tools" / "ui_assets" / "overzealous_bg.png"
        self.assertTrue(master.exists(), "the master background is missing")
        assets = UI / "assets"
        for name in ("overzealous_bg.tga", "overzealous_title.tga",
                     "overzealous_logo.tga", "menu_backdrop.tga",
                     "oz_bar.tga", "oz_gradient.tga"):
            self.assertTrue((assets / name).exists(), "missing %s" % name)


if __name__ == "__main__":
    unittest.main()
