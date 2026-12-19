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

from PIL import Image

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


def _tga_pixels(path):
    """Decode a 24/32-bit uncompressed TGA to (width, height, rows-of-RGB).

    The suite has no third-party dependencies - Pillow lives in .cache/py for
    the asset generator only - so the few tests that look at actual pixels read
    the file themselves. Only the two formats build_assets.py writes (type 2,
    24 or 32 bit, bottom-up) are handled, and anything else raises rather than
    silently returning the wrong picture.
    """
    data = path.read_bytes()
    id_len, cmap_type, img_type = data[0], data[1], data[2]
    w = data[12] | (data[13] << 8)
    h = data[14] | (data[15] << 8)
    depth = data[16]
    desc = data[17]
    if cmap_type != 0 or img_type != 2 or depth not in (24, 32):
        raise AssertionError("%s: unsupported TGA (type %d, %d bit)"
                             % (path.name, img_type, depth))
    if desc & 0x20:
        raise AssertionError("%s: unexpected top-down TGA" % path.name)

    bpp = depth // 8
    start = 18 + id_len
    rows = []
    for y in range(h):
        off = start + y * w * bpp
        line = data[off:off + w * bpp]
        rows.append([(line[i + 2], line[i + 1], line[i])          # BGR -> RGB
                     for i in range(0, len(line), bpp)])
    rows.reverse()                                                # bottom-up
    return w, h, rows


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
        """The wordmark appears exactly once, and only where the art draws it.

        The master background already carries the OVERZEALOUS GAMERS lockup.
        Two earlier bugs put more copies on screen: main.menu drew its own, and
        background_1 drew a keyed-out copy over the art's. At 4:3 the keyed copy
        landed on the art's lettering at a different size, which is what the
        "OV ERZEALOUS" smear in the 2026-12-12 screenshot was.
        """
        main = read(UI / "main.menu")
        self.assertNotIn("ui/assets/logo_nq", main)
        self.assertNotIn("ui/assets/et_logo_huge", main)
        self.assertNotIn("ui/assets/overzealous_title", main,
                         "main.menu draws a second wordmark over the background")

        bg = read(UI / "global.menu")
        self.assertNotIn("ui/assets/overzealous_title", bg,
                         "the background draws a keyed wordmark on top of the "
                         "art's own lockup; the master already has one")

    def test_background_covers_the_whole_menu(self):
        """The background rect must fill the menu, not a band of it.

        The old composite kept a slice of game panels, deleted the middle and
        repeated the bottom strip, which is where the flat green slab in the
        2026-12-12 screenshot came from. The art is now fitted whole.
        """
        text = read(UI / "global.menu")
        block = text[text.index('"overzealous_bg"'):]
        block = block[:block.index("}")]
        self.assertIn("0 0 640 480", block,
                      "the background must fill the 640x480 menu")

    def test_background_texture_keeps_the_master_aspect(self):
        """The menu background must BE the designer's art, not a rebuilt one.

        The texture is no longer forced to 4:3. It used to be, either by
        cropping the sides (which cuts the World of Tanks logo in half) or by
        extending the master's edge rows (which invents picture that was never
        drawn). On a 16:9 window the engine then squashed even that into three
        quarters of the width. The texture now keeps 3:2 and
        UI_DrawOverzealousBackground fits it to the real screen.
        """
        tex_w, tex_h = _tga_size(UI / "assets" / "overzealous_bg.tga")
        self.assertAlmostEqual(tex_w / tex_h, 3 / 2, delta=0.02,
                               msg="menu background %dx%d is not the 3:2 master"
                                   % (tex_w, tex_h))

    def test_background_is_shaded_at_draw_time_not_baked_in(self):
        """The button column is shaded, and the shading follows the buttons.

        It used to be painted into the texture at a fixed fraction of its
        width. That only works while the texture is always placed the same
        way, which stopped being true when the art started being fitted to the
        player's screen: a shade baked at 28% of the art covered the left half
        of the lockup on a wide screen. So the texture must now be the art and
        nothing else, and the shading has to be drawn from the button column's
        own coordinates.
        """
        # The shipped texture must be a plain resize of the master: compare
        # several columns, which a baked gradient would throw off.
        src = Image.open(ROOT / "tools" / "ui_assets" / "overzealous_bg.png").convert("RGB")
        tex = Image.open(UI / "assets" / "overzealous_bg.tga").convert("RGB")

        def col_lum(im, fx):
            small = im.resize((100, 50))
            px = small.load()
            c = min(99, int(100 * fx))
            return sum(0.299 * px[c, y][0] + 0.587 * px[c, y][1] +
                       0.114 * px[c, y][2] for y in range(50)) / 50

        for fx in (0.02, 0.10, 0.30, 0.62, 0.90):
            self.assertAlmostEqual(
                col_lum(tex, fx), col_lum(src, fx), delta=4,
                msg="overzealous_bg.tga differs from the master at x=%.2f: "
                    "the shade is baked in again" % fx)

        # and the UI must draw the shade instead, from the button column's
        # position in the same 640x480 space main.menu uses
        code = read(ROOT / "src" / "ui" / "ui_main.c")
        self.assertIn("UI_DrawOverzealousBackground", code)
        self.assertIn("OVERZEALOUS_SCRIM_TO", code)
        self.assertIn("overzealousBgScrim", code)

    def test_background_is_not_drawn_twice(self):
        """The one background item must not also ask Window_Paint to draw it.

        Item_Paint calls Window_Paint before it dispatches to the owner draw.
        Window_Paint draws the item's own `background` shader whenever the
        style is anything but EMPTY. With the item styled SHADER *and* owning
        a background *and* being an owner draw, the art was painted twice: once
        by the owner draw across the whole screen, and once by Window_Paint
        into the item's rect. The second copy was the strip that showed along
        the right edge of the menu. This test pins the fix.
        """
        text = read(UI / "global.menu")

        # Isolate the one item that owns UI_OVERZEALOUS_BG.
        start = text.index('ownerdraw\tUI_OVERZEALOUS_BG')
        block_start = text.rindex("itemDef {", 0, start)
        block_end = text.index("}", start)
        block = text[block_start:block_end]

        self.assertIn("WINDOW_STYLE_EMPTY", block,
                      "the background item must use WINDOW_STYLE_EMPTY, or "
                      "Window_Paint draws the art a second time")
        self.assertNotIn("WINDOW_STYLE_SHADER", block,
                         "WINDOW_STYLE_SHADER makes Window_Paint draw the "
                         "item's background before the owner draw runs")

    def test_background_stretches_to_the_whole_screen(self):
        """The art fills the display at any resolution.

        UI_AdjustFrom640 multiplies by xscale * (4/3)/aspect on a non-4:3
        screen and by yscale vertically, so a draw of 640x480 covers only
        three quarters of a 16:9 window. The draw has to ask for
        vidWidth/dev_w by vidHeight/dev_h for the result to reach the edges.
        Checking the arithmetic here is cheap; getting it wrong ships a menu
        with a dead band down the side.
        """
        RATIO43 = 4.0 / 3.0
        for w, h in [(640, 480), (1024, 768), (1280, 720), (1280, 800),
                     (1600, 900), (1920, 1080), (1917, 1078),
                     (2560, 1080), (2560, 1440), (3440, 1440)]:
            xscale = w / 640.0
            yscale = h / 480.0
            aspect = w / h
            xcorr = 1.0 if aspect == RATIO43 else RATIO43 / aspect
            dev_w = xscale * xcorr
            dev_h = yscale

            # This is what UI_DrawOverzealousBackground asks for...
            ask_w = w / dev_w
            ask_h = h / dev_h
            # ...and this is what UI_AdjustFrom640 turns it into.
            self.assertAlmostEqual(ask_w * dev_w, w, places=3,
                                   msg="background does not reach the right "
                                       "edge at %dx%d" % (w, h))
            self.assertAlmostEqual(ask_h * dev_h, h, places=3,
                                   msg="background does not reach the bottom "
                                       "edge at %dx%d" % (w, h))

        code = read(ROOT / "src" / "ui" / "ui_main.c")
        self.assertIn("uiInfo.uiDC.glconfig.vidWidth  / dev_w", code)
        self.assertIn("uiInfo.uiDC.glconfig.vidHeight / dev_h", code)

    def test_background_scrim_stays_in_button_space(self):
        """The shade is placed in 640x480 space, like the buttons themselves.

        Deriving it in device pixels instead makes it drift away from the
        column the moment the window is resized, which is the bug that made it
        look misplaced on the reporter's screen.
        """
        code = read(ROOT / "src" / "ui" / "ui_main.c")
        start = code.index("UI_DrawOverzealousBackground")
        body = code[start:code.index("UI_DrawMissionBriefingMap", start)]
        self.assertIn("OVERZEALOUS_SCRIM_TO, 480.0f", body)
        self.assertNotIn("sx0", body,
                         "scrim was recomputed in device pixels; it should be "
                         "expressed in the same 640x480 space as the buttons")

    def test_bot_commands_exist_and_are_admin_only(self):
        """The five bot controls use the existing tyranny/B-flag permission."""
        code = read(ROOT / "src" / "game" / "g_shrubbot.c")

        for name in ("botson", "botsoff", "botsmaxbots", "botsminbots", "botsdifficulty"):
            entry = re.search(
                r'\{"%s",\s*G_shrubbot_%s,\s*\'(\w)\',\s*(SCMDF_TYRANNY|0),\s*"([^"]+)"\s*,\s*"([^"]*)"'
                % (name, name), code)
            self.assertIsNotNone(entry, "!%s is not in the command table" % name)
            self.assertEqual(entry.group(2), "SCMDF_TYRANNY",
                             "!%s must be admin-only" % name)
            self.assertTrue(entry.group(3).strip(),
                            "!%s has no help text, so !help cannot list it" % name)
            if name in ("botson", "botsoff"):
                self.assertEqual(entry.group(4), "",
                                 "!%s must not advertise a value argument" % name)
            else:
                self.assertTrue(entry.group(4),
                                "!%s must show its setting argument" % name)
            if name == "botsdifficulty":
                self.assertIn("randomizes per bot", entry.group(3))

        on_start = code.index("qboolean G_shrubbot_botson(")
        off_start = code.index("qboolean G_shrubbot_botsoff(", on_start)
        max_start = code.index("qboolean G_shrubbot_botsmaxbots(", off_start)
        min_start = code.index("qboolean G_shrubbot_botsminbots(", max_start)
        difficulty_start = code.index("qboolean G_shrubbot_botsdifficulty(", min_start)
        on = code[on_start:off_start]
        off = code[off_start:max_start]
        self.assertIn("Q_SayArgc() != 1 + skiparg", on)
        self.assertIn("Q_SayArgc() != 1 + skiparg", off)
        self.assertIn("G_OmniBot_SetVoteEnabled(qtrue)", on)
        self.assertIn("G_OmniBot_SetVoteEnabled(qfalse)", off)
        self.assertIn('trap_Cvar_Set("omnibot_enable"', on,
                      "botson must enable/load the library")
        self.assertIn("NM_ApplyBotTargets()", on)
        self.assertNotIn('trap_Cvar_Set("omnibot_enable"', off,
                         "botsoff must not disable the library")
        self.assertIn('"bot load\\n"', code)
        self.assertNotIn('"bot unload\\n"', code,
                         "botsoff must leave the library loaded")

        helper = code[code.index("void G_OmniBot_SetVoteEnabled("):on_start]
        self.assertIn('trap_Cvar_Set("omnibot_vote"', helper)
        self.assertIn("trap_Cvar_Update(&g_OmniBotVote)", helper)
        self.assertIn('NM_SetBotTargetCvar("omnibot_maxbots"', helper)
        self.assertIn('NM_SetBotTargetCvar("omnibot_minbots"', helper)
        self.assertIn('"bot minbots -1\\n"', helper)
        self.assertIn("trap_DropClient", helper,
                      "turning bots off must disconnect live bot clients")

        controls = code[max_start:difficulty_start]
        self.assertIn('"bot maxbots %d\\n"', controls)
        self.assertIn('"bot minbots %d\\n"', controls)
        self.assertIn('NM_SetBotTargetCvar("omnibot_maxbots"', controls)
        self.assertIn('NM_SetBotTargetCvar("omnibot_minbots"', controls)
        self.assertIn('"!botsmaxbots <0-64>"', controls)
        self.assertIn('"!botsminbots <-1 or 0-64>"', controls)
        difficulty = code[difficulty_start:code.index("#else", difficulty_start)]
        self.assertIn('"g_botDifficulty"', difficulty)
        self.assertIn("NM_ParseBotAdminValue", difficulty)
        self.assertIn('!botsdifficulty <-1 or 0-100>', difficulty)
        self.assertIn("difficulty == -1", difficulty)
        self.assertIn("random per bot", difficulty)
        self.assertIn("strtol(arg, &end, 10)", code)

    def test_difficulty_vote_accepts_random_per_bot(self):
        vote = read(ROOT / "src" / "game" / "g_vote.c")
        start = vote.rindex("int G_Difficulty_v(")
        body = vote[start:vote.index("\n}", start)]
        self.assertIn('" <-1 or 0-100>', vote)
        self.assertIn("!vote difficulty <-1 or 0-100>", body)
        self.assertIn("iNewVal < -1", body)
        self.assertIn('G_voteSetValue("Bot Difficulty", "g_botDifficulty")', body)

    def test_bot_admin_commands_are_declared(self):
        header = read(ROOT / "src" / "game" / "g_shrubbot.h")
        for name in ("botson", "botsoff", "botsmaxbots", "botsminbots", "botsdifficulty"):
            self.assertIn("G_shrubbot_%s" % name, header)

    def test_bot_target_settings_are_registered(self):
        main = read(ROOT / "src" / "game" / "g_main.c")
        self.assertIn('"omnibot_maxbots"', main)
        self.assertIn('"omnibot_minbots"', main)
        minbots = main[main.index('"omnibot_minbots"'):main.index('"omnibot_minbots"') + 100]
        self.assertIn('"-1"', minbots)
        self.assertIn("CVAR_ARCHIVE", minbots)

    def test_bots_vote_uses_oz_presence_policy(self):
        """Oz's bots vote toggles omnibot_vote, not the library-load cvar."""
        vote = read(ROOT / "src" / "game" / "g_vote.c")
        start = vote.rindex("int G_Bots_v(")
        body = vote[start:vote.index("\n}", start)]
        self.assertIn("g_OmniBotVote.integer", body)
        self.assertIn("vote_allow_bots.integer", body)
        self.assertIn("G_OmniBot_SetVoteEnabled(enabled)", body)
        self.assertNotIn('"omnibot_enable"', body)

        main = read(ROOT / "src" / "game" / "g_main.c")
        self.assertIn('&g_OmniBotVote', main)
        self.assertIn('"omnibot_vote"', main)
        self.assertIn('"1"', main[main.index('&g_OmniBotVote'):main.index('&g_OmniBotPlaying')])

    def test_no_shitstorm_branding_in_shipped_menus(self):
        """The inherited ShitStorm brand must not appear anywhere a player sees.

        It survived several rebrand passes because most of it was the
        wordmark texture rather than text: two logo_ss items in the exit
        screen, a shader for a dark variant, a thank-you line inside a
        commented-out block, and a live footer pointing at shitstorm.org.
        Text greps that only look for "ShitStorm" miss "Shit Storm", so both
        spellings are checked, along with the asset and the domain.
        """
        offenders = []
        for path in list((ROOT / "pak" / "ui").glob("*.menu")) + \
                    list((ROOT / "etmain" / "ui").glob("*.h")) + \
                    [ROOT / "src" / "cgame" / "cg_event.c"]:
            text = read(path).lower()
            for needle in ("shitstorm", "shit storm", "shitstorm.org"):
                if needle in text:
                    offenders.append(f"{path.name}: {needle}")
        self.assertEqual(offenders, [], "ShitStorm branding is back: %s" % offenders)

        self.assertFalse((ROOT / "pak" / "ui" / "assets" / "logo_ss.tga").exists(),
                         "the ShitStorm wordmark texture is shipping again")

        # The kill-streak ladder announced the clan name at 9 and 10 kills.
        spree = read(ROOT / "src" / "cgame" / "cg_event.c")
        self.assertNotIn("Shitstorm", spree)

    def test_crosshairs_only_register_shipped_assets(self):
        """Registering crosshair j..p costs 14 warnings a map and can't be used.

        NUM_CROSSHAIRS is 16 because the menu offers 16 slots, but retail ET
        ships a..i. The registration loop ran to NUM_CROSSHAIRS, so every map
        load logged "shader not found" for seven crosshairs and their alt
        variants that no build has ever contained.
        """
        for rel in ("src/cgame/cg_main.c", "src/ui/ui_main.c"):
            code = read(ROOT / rel)
            self.assertIn("SHIPPED_CROSSHAIRS", code,
                          "%s still registers every NUM_CROSSHAIRS slot" % rel)

        for rel in ("src/cgame/cg_local.h", "src/ui/ui_shared.h"):
            header = read(ROOT / rel)
            m = re.search(r"#define\s+SHIPPED_CROSSHAIRS\s+(\d+)", header)
            self.assertIsNotNone(m, "%s has no SHIPPED_CROSSHAIRS" % rel)
            self.assertEqual(int(m.group(1)), 9, "a..i is nine crosshairs")

    def test_weapon_defs_use_lf_line_endings(self):
        """A CRLF .weap breaks the parser with "unknown token".

        m97.weap was the only one of sixty files with Windows line endings,
        and the loader reported `unknown token scaleFirstPerson` for it: the
        carriage return rides along on the token. The weapon then fails to
        load and its models render with default shaders.
        """
        bad = []
        for path in sorted((ROOT / "pak" / "weapons").glob("*.weap")):
            if b"\r\n" in path.read_bytes():
                bad.append(path.name)
        self.assertEqual(bad, [], "CRLF in .weap files breaks the parser: %s" % bad)

    def test_poison_gas_uses_green_smoke_grenade_cloud(self):
        effects = read(ROOT / "src" / "cgame" / "cg_effects.c")
        start = effects.index("qboolean CG_SpawnSmokeSprite(")
        spawn = effects[start:effects.index("\n}\n", start)]
        self.assertIn("cent->currentState.weapon == WP_POISON_GAS", spawn)
        self.assertIn("smokesprite->colour[0] = .12f;", spawn)
        self.assertIn("smokesprite->colour[1] = .42f;", spawn)
        self.assertIn("smokesprite->colour[2] = .08f;", spawn)
        self.assertIn("smokesprite->colour[0] = .35f;", spawn)  # regular smoke stays gray

        # Both weapons use the same expanding smoke sprites; only gas is tinted.
        missile_renderer = read(ROOT / "src" / "cgame" / "cg_ents.c")
        self.assertIn("s1->weapon == WP_SMOKE_BOMB || s1->weapon == WP_POISON_GAS", missile_renderer)
        self.assertIn("CG_RenderSmokeGrenadeSmoke( cent, weapon );", missile_renderer)

        # Match the smoke grenade's ordinary canister trail while in flight.
        poison_weapon = read(ROOT / "pak" / "weapons" / "poison_gas.weap")
        smoke_weapon = read(ROOT / "pak" / "weapons" / "smokegrenade.weap")
        self.assertRegex(poison_weapon, r'missileTrailFunc\s+"GrenadeTrail"')
        self.assertRegex(smoke_weapon, r'missileTrailFunc\s+"GrenadeTrail"')
        weapon_loader = read(ROOT / "src" / "game" / "bg_weapons.c")
        self.assertRegex(weapon_loader, r'case\s+WP_POISON_GAS:\s*filename = "poison_gas\.weap";')
        self.assertIn("weapon->missileTrailFunc( cent, weapon );", missile_renderer)

    def test_betty_damage_and_poison_gas_mine_field_are_configured(self):
        def stats(weapon_file):
            content = read(ROOT / "pak" / "weapons" / weapon_file)
            both = re.search(r"\bboth\s*\{([^{}]*)\}", content, re.S)
            self.assertIsNotNone(both, "%s must define shared weapon stats" % weapon_file)
            values = {}
            for key in ("damage", "splashdamage", "splashdamage_radius"):
                match = re.search(r"^\s*%s\s+(\d+)\s*$" % key, both.group(1), re.M)
                if match:
                    values[key] = int(match.group(1))
            return values

        standard = stats("landmine.weap")
        betty = stats("landmine_bbetty.weap")
        self.assertEqual(standard["damage"], 275)
        self.assertEqual(standard["splashdamage"], 275)
        self.assertEqual(standard["splashdamage_radius"], 275)
        self.assertEqual(betty["damage"], standard["damage"])
        self.assertEqual(betty["splashdamage"], standard["splashdamage"])
        self.assertEqual(betty["splashdamage_radius"], standard["splashdamage_radius"])

        game_weapon = read(ROOT / "src" / "game" / "g_weapon.c")
        gas_mine_start = game_weapon.index("void G_PoisonGasTrip")
        gas_mine_end = game_weapon.index("gentity_t *LaunchItem", gas_mine_start)
        gas_mine = game_weapon[gas_mine_start:gas_mine_end]
        self.assertIn("#define POISON_GAS_MINE_DAMAGE_RADIUS 450", game_weapon)
        self.assertIn("#define POISON_GAS_MINE_CLOUD_SIZE 900", game_weapon)
        self.assertIn("landmine->poisonGasRadius     = POISON_GAS_MINE_DAMAGE_RADIUS;", gas_mine)
        self.assertIn("landmine->poisonGasWeaponType = WP_LANDMINE_PGAS;", gas_mine)

        grenade_start = game_weapon.index("gentity_t *weapon_grenadelauncher_fire")
        grenade_start = game_weapon.index(
            "m = fire_grenade (ent, tosspos, forward, grenType);", grenade_start
        )
        poison_case = game_weapon.index("case WP_POISON_GAS:", grenade_start)
        molotov_case = game_weapon.index("case WP_MOLOTOV:", poison_case)
        self.assertIn("m->poisonGasDamage = 30;", game_weapon[poison_case:molotov_case])
        self.assertIn("m->poisonGasRadius = 300;", game_weapon[poison_case:molotov_case])

        gas_explode_start = game_weapon.index("void G_PoisonGasExplode")
        gas_explode_end = game_weapon.index("void G_MolotovExplode", gas_explode_start)
        gas_explode = game_weapon[gas_explode_start:gas_explode_end]
        self.assertIn("ent->poisonGasWeaponType == WP_LANDMINE_PGAS", gas_explode)
        self.assertIn("cloudSize = POISON_GAS_MINE_CLOUD_SIZE;", gas_explode)

    def test_betty_and_poison_mines_apply_their_skin_to_deployed_models(self):
        shader = read(ROOT / "pak" / "scripts" / "jaymod.shader")
        marker_models = (ROOT / "pak" / "models" / "multiplayer" /
                         "mine_marker" / "allied_marker.md3",
                         ROOT / "pak" / "models" / "multiplayer" /
                         "mine_marker" / "axis_marker.md3")
        for model_path in marker_models:
            data = model_path.read_bytes()
            self.assertEqual(data[:4], b"IDP3", "invalid marker model: %s" % model_path)
            surface_count = int.from_bytes(data[84:88], "little")
            surface_offset = int.from_bytes(data[100:104], "little")
            surface_names = []
            for _ in range(surface_count):
                self.assertGreaterEqual(len(data), surface_offset + 108)
                surface_names.append(
                    data[surface_offset + 4:surface_offset + 68]
                    .split(bytes([0]), 1)[0].decode("ascii")
                )
                surface_size = int.from_bytes(data[surface_offset + 104:surface_offset + 108], "little")
                self.assertGreaterEqual(surface_size, 108)
                surface_offset += surface_size
            self.assertIn("Plane01", surface_names, "marker skin must target the flag surface")

        missile_renderer = read(ROOT / "src" / "cgame" / "cg_ents.c")
        self.assertIn("ent.customSkin = weapon->missileAlliedSkin", missile_renderer)
        self.assertIn("ent.customSkin = weapon->missileAxisSkin", missile_renderer)
        self.assertIn("ent->hModel = cent->currentState.otherEntityNum2 ? weapon->modModels[1] : weapon->modModels[0];",
                      missile_renderer)
        weapon_loader = read(ROOT / "src" / "game" / "bg_weapons.c")
        self.assertRegex(weapon_loader, r'case\s+WP_LANDMINE_BBETTY:\s*filename = "landmine_bbetty\.weap";')
        self.assertRegex(weapon_loader, r'case\s+WP_LANDMINE_PGAS:\s*filename = "landmine_pgas\.weap";')

        for variant in ("bbetty", "pgas"):
            with self.subTest(variant=variant):
                weapon = read(ROOT / "pak" / "weapons" / ("landmine_%s.weap" % variant))
                self.assertIn("missileAlliedSkin", weapon)
                self.assertIn("models/multiplayer/landmine_%s/marker_allies.skin" % variant, weapon)
                self.assertIn("missileAxisSkin", weapon)
                self.assertIn("models/multiplayer/landmine_%s/marker_axis.skin" % variant, weapon)
                for side in ("allies", "axis"):
                    skin_path = (ROOT / "pak" / "models" / "multiplayer" /
                                 ("landmine_%s" % variant) / ("marker_%s.skin" % side))
                    self.assertTrue(skin_path.is_file(), "missing mine marker skin: %s" % skin_path)
                    skin = read(skin_path)
                    self.assertIn('mine, "models/multiplayer/landmine_%s/landmine"' % variant,
                                  skin)
                    self.assertIn('Plane01, "models/multiplayer/landmine_%s/marker_%s"' %
                                  (variant, side), skin)
                self.assertIn("models/multiplayer/landmine_%s/landmine\n{" % variant, shader)

    def test_no_empty_or_truncated_images_are_shipped(self):
        """An empty texture in our PK3 is worse than a missing one.

        The mod loads before the retail paks, so a zero-byte file shadows the
        real texture in pak0.pk3. The loader logs "header too short", the model
        falls back to the default shader, and the asset looks broken even on a
        correct installation. johnson.tga shipped at 0 bytes that way, and
        mp34.tga overrode a texture the retail game supplies.

        The packager now refuses to build with one, so the runtime symptom is
        the packaging test and not a wall of warnings.
        """
        exts = {".tga", ".jpg", ".jpeg", ".png", ".pcx"}
        bad = []
        for path in (ROOT / "pak").rglob("*"):
            if not path.is_file() or path.suffix.lower() not in exts:
                continue
            size = path.stat().st_size
            rel = path.relative_to(ROOT / "pak").as_posix()
            if size == 0:
                bad.append(f"{rel} (empty)")
            elif path.suffix.lower() == ".tga" and size < 18:
                bad.append(f"{rel} ({size} bytes, shorter than a TGA header)")
        self.assertEqual(bad, [], "empty/truncated images would shadow retail "
                                  "textures: %s" % bad)

    def test_packager_rejects_broken_images(self):
        """The packaging step must fail, not warn, on an unusable image."""
        tool = read(ROOT / "tools" / "package_pk3.py")
        self.assertIn("_image_problem", tool)
        self.assertIn("empty or unreadable image assets", tool)
        self.assertIn("IMAGE_SUFFIXES", tool)

    def test_textures_we_override_exist_in_retail_or_are_ours(self):
        """Files we ship over retail names must actually be usable.

        mp34.tga is a retail texture that our PK3 was overriding with an empty
        file. Either ship the real thing, as we now do, or ship nothing and let
        the retail pak provide it. Never a stub.
        """
        mp34 = ROOT / "pak" / "models" / "weapons2" / "mp34" / "mp34.tga"
        if mp34.exists():
            self.assertGreater(mp34.stat().st_size, 1024,
                               "mp34.tga overrides a retail texture; a stub "
                               "here blanks it out")
            self.assertEqual(mp34.read_bytes()[2], 2,
                             "mp34.tga is not an uncompressed TGA")

        # johnson.tga exists only in the retail game, so we must not ship one.
        johnson = ROOT / "pak" / "models" / "weapons2" / "johnson" / "johnson.tga"
        self.assertFalse(johnson.exists(),
                         "shipping johnson.tga shadows the retail texture with "
                         "whatever we put here")

    def test_player_skins_resolve_to_files_we_ship(self):
        """A .skin entry naming a texture that does not exist is invisible.

        The engine does not warn usefully: the surface renders with whatever
        fallback shader is current, so a body comes out black-and-orange while
        the helmet beside it looks fine. That is what happened here. Our skins
        had drifted from the textures we ship:

            skin said                                  texture we ship
            models/players/hud/axis_09                 models/players/hud/axis_soldier2.tga
            .../axis/cvops/b_cvops.jpg                 .../axis/cvops/body_cvops.jpg
            .../axis/glove.jpg                         .../axis/body01.jpg
            .../axis/legs.jpg                          .../axis/legs01.tga

        Ten head/teeth/eye skins and twenty-two body skins were affected. This
        test requires every reference to resolve to an exact file we ship, a
        shader we define, or a name on the known retail list below. Retail
        fallback across image extensions is deliberately not credited: the
        names are written exactly so a missing file is caught here.
        """
        import re
        pak = ROOT / "pak"

        shaders = set()
        for shader in pak.rglob("*.shader"):
            text = re.sub(r"//[^\n]*", "", shader.read_text(errors="replace"))
            for match in re.finditer(r"^\s*([^\s{][^\s{]*)\s*$", text, re.M):
                shaders.add(match.group(1).lower())

        # Named identically by No Quarter's own skins, which fail to resolve
        # them too. Only the retail paks provide these. INSTALL.txt says so.
        retail = {
            "gfx/misc/head_open",
            "models/players/hud/adrenEye", "models/players/hud/adrenFace",
            "models/players/hud/eye01", "models/players/hud/eye03",
            "models/players/hud/teeth01",
            "models/players/temperate/allied/cvops/body.tga",
            "models/players/temperate/allied/engineer/body.tga",
            "models/players/temperate/allied/fieldops/body.tga",
            "models/players/temperate/allied/medic/body.tga",
            "models/players/temperate/allied/soldier/body.tga",
            "models/players/temperate/allied/inside",
            "models/players/temperate/allied/leg01.tga",
            "models/players/temperate/axis/inside",
            "models/players/temperate/axis/legs01.tga",
            "models/players/temperate/common/rank_cap.md3",
            "models/players/temperate/common/rank_helmet.md3",
        }

        unresolved = {}
        for skin in (pak / "models" / "players").rglob("*.skin"):
            for line in skin.read_text(errors="replace").splitlines():
                line = line.strip()
                if not line or line.startswith("//"):
                    continue
                match = re.match(r'^[^,]+,\s*"([^"]+)"', line)
                if not match:
                    continue
                target = match.group(1)
                if target.lower() in shaders or target in retail:
                    continue
                if (pak / target).exists():
                    continue
                unresolved.setdefault(target, set()).add(skin.name)

        detail = "; ".join("%s (%s)" % (t, ", ".join(sorted(v)))
                           for t, v in sorted(unresolved.items()))
        self.assertEqual(unresolved, {},
                         "skin entries naming textures we neither ship nor "
                         "receive from the retail paks: " + detail)

    def test_no_orphan_background_textures(self):
        """Nothing ships a texture no menu loads.

        overzealous_bg_wide was generated for a widescreen menu path that was
        never wired up; every menu here is authored in 640x480 and scaled by
        the engine, so the variant was dead weight in the PK3.
        """
        self.assertFalse((UI / "assets" / "overzealous_bg_wide.tga").exists(),
                         "overzealous_bg_wide is back but no menu references it")

    def test_background_draws_the_new_art(self):
        text = read(UI / "global.menu")
        self.assertIn('"ui/assets/overzealous_bg"', text)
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

    def test_community_tester_section_is_gone_from_both_credits_screens(self):
        """The community/tester sections were removed on request (0.7.9).

        Both menus used to carry a tester list: the exit screen had a heading
        over twenty-eight names under "Thanks to the Overzealous community",
        and the main credits screen had a section headed "^2OVERZEALOUS
        COMMUNITY - TESTING AND SUPPORT" with the same names in a four-column
        grid. Both were deleted rather than hidden, so this checks the names
        are actually absent and not merely made invisible.

        The upstream attribution that shares those screens is a licence
        condition and is deliberately NOT covered here; it has its own tests
        above and must keep passing.
        """
        gone_names = ("Baron Von Grinch", "Kurai*Samurai", "WhoopsAzz",
                      "GilrodTheSlayer", "Doug The Unforgiven")

        for screen in ("credits_quit.menu", "credits_no_quarter.menu"):
            source = read(UI / screen)
            for name in gone_names:
                self.assertNotIn(name, source,
                                 "%r is still listed in %s" % (name, screen))
            self.assertNotIn("OVERZEALOUS COMMUNITY", source,
                             "the community section heading is back in %s" % screen)

    def test_community_removal_kept_the_required_attribution(self):
        """Cutting the community sections must not take the credits with them.

        Muskoka and ETPub are how this mod may use that plugin and that source
        base, and the No Quarter team predates the project, so all three have
        to survive the edit. This is the guard that stops a future "tidy the
        credits" change from cutting a licence obligation by accident.
        """
        for screen in ("credits_quit.menu", "credits_no_quarter.menu"):
            source = read(UI / screen)
            for required in ("Muskoka", "ETPub"):
                self.assertIn(required, source,
                              "%r attribution was dropped from %s"
                              % (required, screen))

    def test_exit_credits_keep_required_sources_and_close_with_discord(self):
        """Keep required source acknowledgements, then end with the invite."""
        text = read(UI / "credits_quit.menu")
        required = (
            "No Quarter team - inherited source base",
            "Mxyzptlk",
            "Muskoka",
            "ETPub / ET: Legacy - source base",
        )
        thanks = "Thanks for visiting ^2Overzealous Gamers^7!"
        invitation = "Feel free to jump into our Discord:"
        link = "^3discord.gg/frHrYS38u5^7"

        for line in required + (thanks, invitation, link):
            self.assertIn(line, text)
        self.assertLess(text.index(thanks), text.index(invitation))
        self.assertLess(text.index(invitation), text.index(link))
        for optional in ("S.S.jetPilot", "S.S.Meyerinchains", "Special Thanks To:",
                         "Our playtesters", "SplashDamage"):
            self.assertNotIn(optional, text)
        self.assertNotIn("Visit www.overzealousgamers.com for more info", text)
        self.assertIn('background\t"ui/assets/oz_bar"', text)

    def test_drop_messages_read_as_sentences(self):
        """Every trap_DropClient reason must be something a player can read.

        The second argument to trap_DropClient is shown to the dropped player
        in the disconnect box. It had drifted into log lines ("disconnected
        duplicate guid for client 7"), fragments ("player kicked") and one
        empty string, which produced a blank box. This scans the source so a
        future call cannot quietly reintroduce any of those.
        """
        import re
        game = ROOT / "src" / "game"
        problems = []
        # literals that must never be the visible reason again
        banned = [
            "disconnected duplicate guid for client %i",
            "Bad userinfo.",
            "player kicked",
            "bots switched off",
            "Dropped due to inactivity",
        ]
        for path in sorted(game.glob("*.c")) + sorted(game.glob("*.cpp")):
            if path.name == "g_syscalls.c":
                continue
            text = read(path)
            for needle in banned:
                if 'trap_DropClient' in text and needle in text:
                    # only a problem if it is still a drop reason argument
                    if re.search(r'trap_DropClient\([^;]{0,200}' + re.escape(needle), text, re.S):
                        problems.append("%s: %r" % (path.name, needle))
            # an empty reason, or a bare newline, is never a message
            for m in re.finditer(r'trap_DropClient\s*\(([^;]{0,400}?)\)\s*;', text, re.S):
                body = " ".join(m.group(1).split())
                if re.search(r',\s*""\s*,', body):
                    problems.append("%s: empty drop reason" % path.name)
                if re.search(r'\\n"\s*,\s*[0-9]', body):
                    problems.append("%s: drop reason ends in a newline" % path.name)
        self.assertFalse(problems, "unreadable disconnect messages: %s" % problems)

    def test_credits_credit_the_overzealous_contributors(self):
        """This build's own people are named, on both credits screens.

        Overmars, Trigger Happy and BlackRacoon contributed to this mod, so
        crediting only the inherited No Quarter team would attribute the
        current work to the wrong project.
        """
        for name in ("Overmars", "Trigger Happy", "BlackRacoon"):
            for screen in ("credits_no_quarter.menu", "credits_additional.menu"):
                text = read(UI / screen)
                self.assertIn(name, text, "%s is missing from %s" % (name, screen))

    def test_credits_keep_the_upstream_team(self):
        """Attribution is a licence condition: the upstream names stay."""
        text = read(UI / "credits_no_quarter.menu")
        for name in ("Meyerinchains", "Jaqubo", "Jay", "ETPub"):
            self.assertIn(name, text, "upstream credit %r was dropped" % name)

    def test_credits_logo_is_centred_and_undeformed(self):
        """The wordmark on the credits pages must be centred at its own aspect.

        It used to be placed with a hand-tuned x offset left over from a logo
        bar that no longer exists, which pushed it past the right margin, and
        the shadow copy was a different width (216 vs 246) so the two never
        lined up. Both are checked here.
        """
        import re

        tex_w, tex_h = _tga_size(UI / "assets" / "overzealous_logo.tga")

        for screen in ("credits_no_quarter.menu", "credits_quit.menu"):
            text = read(UI / screen)
            # every rect that draws the logo
            for m in re.finditer(r'background\s+"ui/assets/overzealous_logo"', text):
                head = text[:m.start()]
                rect = re.findall(r"rect\s+(.+?)\s*\n", head)[-1]
                parts = rect.split()
                self.assertEqual(len(parts), 4, "%s: odd rect %r" % (screen, rect))
                x, _y, w, h = parts

                # width and height are literal numbers: they must match the art
                self.assertEqual(int(w), 246, "%s draws the logo %s wide" % (screen, w))
                self.assertEqual(int(h), 27, "%s draws the logo %s tall" % (screen, h))
                self.assertAlmostEqual(int(w) / int(h), tex_w / tex_h, delta=0.05,
                                       msg="%s: logo %sx%s vs texture %dx%d"
                                           % (screen, w, h, tex_w, tex_h))

                # x is an expression; evaluate it the way the compiler would
                expr = x.replace("$evalfloat(", "(")
                expr = re.sub(r"\bWINDOW_WIDTH\b", "608", expr)
                val = eval(expr, {"__builtins__": {}}, {})
                self.assertAlmostEqual(val + 246 / 2, 608 / 2, delta=2,
                                       msg="%s: logo not centred (x=%s)" % (screen, expr))

    def test_credits_columns_stay_inside_the_window(self):
        """Nothing may be laid out past the right edge or under the buttons.

        The old tester grid gave every label half the window width and then
        nudged it sideways, so the fourth column ran past the margin. Rects are
        evaluated here the way the menu compiler would.
        """
        import re

        W, H = 608, 448
        text = read(UI / "credits_no_quarter.menu")
        defines = dict(re.findall(r"^#define\s+(\w+)\s+(.+)$", text, re.M))

        def ev(expr):
            expr = expr.strip()
            for _ in range(8):        # resolve nested defines
                for k, v in defines.items():
                    expr = re.sub(r"\b%s\b" % k, "(%s)" % v, expr)
            expr = expr.replace("$evalfloat(", "(")
            return eval(expr, {"__builtins__": {}}, {})

        offenders = []
        # Macro-wrapped labels: LABELWHITE( x, y, w, h, ...)
        for m in re.finditer(r"LABELWHITE\(\s*([^,]+),\s*([^,]+),\s*([^,]+),\s*([^,]+),", text):
            if "LABELWHITE( LABELWHITE" in text[m.start():m.start() + 40]:
                continue                     # the macro definition itself
            x, y, w, h = (ev(g) for g in m.groups())
            if x + w > W + 0.5 or y + h > H - 24:
                offenders.append("label at %s,%s size %sx%s" % (x, y, w, h))

        # Plain itemDefs: rect x y w h
        for m in re.finditer(r"rect\s+((?:\$evalfloat\([^)]*\)|[\w.\-+*/() ]+?))\s+"
                             r"((?:\$evalfloat\([^)]*\)|[\w.\-+*/() ]+?))\s+"
                             r"(\d+)\s+(\d+)\s*\n", text):
            x, y, w, h = m.groups()
            try:
                fx, fy = ev(x), ev(y)
            except Exception:
                continue
            if fx + int(w) > W + 0.5 or fy + int(h) > H + 0.5:
                offenders.append("item at %s,%s size %sx%s" % (fx, fy, w, h))

        self.assertFalse(offenders, "laid out outside the window: %s" % offenders)

    def test_credits_macros_do_not_nest_evalfloat(self):
        """$evalfloat($evalfloat(x)) is a compile error; catch it before a build.

        The layout constants are plain arithmetic for this reason, and the
        labels wrap them exactly once.

        Checking for the literal "$evalfloat($evalfloat" is not enough, and
        that gap shipped a broken build: credits_no_quarter.menu called
        LABELWHITE( 0, $evalfloat(HDR_Y+16), ... ) 46 times. That text contains
        no nesting - the macro's own $evalfloat(LABELWHITE_Y) wraps it, and only
        then does it become $evalfloat($evalfloat(...)). The engine rejected it
        with "couldn't parse menu item keyword rect", the menu never loaded, so
        CREDITS and EXIT GAME both opened nothing at all. Any macro argument is
        wrapped before use, so it must never arrive pre-wrapped.
        """
        macros = read(UI / "menumacros.h")
        # which macros wrap their arguments in $evalfloat themselves?
        wrapping = set()
        for name, _args, body in re.findall(
                r"^#define\s+(\w+)\(([^)]*)\)\s*(.*?)(?=^#define|\Z)",
                macros, re.M | re.S):
            if "$evalfloat" in body:
                wrapping.add(name)
        self.assertIn("LABELWHITE", wrapping, "LABELWHITE no longer wraps its arguments")

        for menu in sorted(UI.glob("*.menu")):
            # Comments describe the hazard and name the pattern; only real
            # directives matter here.
            code = "\n".join(line.split("//")[0] for line in read(menu).splitlines())
            self.assertNotIn("$evalfloat($evalfloat", code, menu.name)
            # a define must not carry its own $evalfloat, or every use nests
            for name, value in re.findall(r"^#define\s+(\w+)\s+(.+)$", code, re.M):
                self.assertNotIn("$evalfloat", value,
                                 "%s: #define %s already wraps $evalfloat" % (menu.name, name))
            # and no call may hand a wrapping macro an argument already wrapped
            for macro in wrapping:
                for call in re.findall(r"\b%s\s*\(([^()]*(?:\([^()]*\)[^()]*)*)\)" % macro,
                                       code):
                    for arg in call.split(","):
                        self.assertNotIn(
                            "$evalfloat", arg,
                            "%s: %s(...) is given $evalfloat(%s); the macro wraps it "
                            "already, so this nests and the menu will not parse"
                            % (menu.name, macro, arg.strip()))

    def test_menus_define_every_constant_they_use(self):
        """A menu that uses a name it never defines does not parse at all.

        credits_quit.menu drew its logo strip with $evalfloat(LOGOBAR_WIDTH)
        but the #define was dropped when the logo block was rewritten. The
        engine's answer was "couldn't parse menu item keyword rect" twice, the
        menu refused to load, and both CREDITS and EXIT GAME opened nothing -
        with no build error, because .menu files are not compiled here.
        """
        # constants the shared headers provide
        provided = set()
        for header in (UI / "menudef.h", UI / "menumacros.h"):
            provided |= set(re.findall(r"^[ \t]*#define\s+(\w+)",
                                       read(header), re.M))

        for menu in sorted(UI.glob("*.menu")):
            code = "\n".join(line.split("//")[0] for line in read(menu).splitlines())
            defined = set(re.findall(r"^[ \t]*#define\s+(\w+)", code, re.M))
            included = set(re.findall(r'#include\s+"ui/([\w.]+)"', code))
            avail = provided if included else set()
            for name in set(re.findall(r"\$evalfloat\s*\(\s*([A-Za-z_]\w*)", code)):
                self.assertTrue(
                    name in defined or name in avail,
                    "%s uses $evalfloat(%s) but never defines it - the menu "
                    "will not parse" % (menu.name, name))

            # Named layout constants are worth naming: a menu that references
            # a WINDOW_*/CREDITS_*/LOGO* style macro must define it, even
            # though such a name would also parse as a bare identifier.
            for name in set(re.findall(r"\b((?:[A-Z][A-Z0-9_]*_)?"
                                      r"(?:WIDTH|HEIGHT|_Y|_Z|PAD|_L|_R|_W))\b", code)):
                self.assertTrue(
                    name in defined or name in avail,
                    "%s references the layout constant %s but never defines it "
                    "- the menu will not parse" % (menu.name, name))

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

    def test_hitregion_textures_match_the_original_generator(self):
        """The debrief sprites and per-region masks must stay in sync.

        The old inherited paths were not in the NewMod pak, so ET rendered its
        orange-edged missing-image box. These textures are generated locally
        from original vector primitives, not copied from No Quarter media.
        """
        import os
        import subprocess
        import sys

        generator = ROOT / "tools" / "ui_assets" / "build_hitregions.py"
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT / ".cache" / "py")
        result = subprocess.run([sys.executable, str(generator), "--check"],
                                capture_output=True, text=True, env=env)
        self.assertEqual(result.returncode, 0,
                         "hit-region art is stale: " + result.stdout + result.stderr)

        assets = ROOT / "pak" / "gfx" / "misc"
        names = ("hitregions.tga", "hitregion_head.tga", "hitregion_arms.tga",
                 "hitregion_body.tga", "hitregion_legs.tga")
        source = read(ROOT / "src" / "cgame" / "cg_debriefing.c")
        for name in names:
            path = assets / name
            self.assertTrue(path.is_file(), "missing %s" % path)
            self.assertIn('"gfx/misc/%s"' % name, source)
            image = Image.open(path).convert("RGBA")
            self.assertEqual(image.size, (64, 64), name)
            alpha = image.getchannel("A")
            self.assertEqual(alpha.getextrema()[0], 0, name)
            self.assertGreater(alpha.getextrema()[1], 0, name)

        base = Image.open(assets / "hitregions.tga").convert("RGBA").getchannel("A")
        for name in names[1:]:
            mask = Image.open(assets / name).convert("RGBA").getchannel("A")
            self.assertTrue(all(m <= b for m, b in zip(mask.tobytes(), base.tobytes())), name)

    def test_ui_textures_match_the_generator(self):
        """The checked-in textures must be what build_assets.py produces.

        Without this the generator and the shipped art drift apart silently:
        editing the compositor leaves the old TGA in the PK3, and the only
        symptom is a menu that still looks wrong.
        """
        import subprocess
        import sys as _sys

        gen = ROOT / "tools" / "ui_assets" / "build_assets.py"
        env = dict(__import__("os").environ)
        env["PYTHONPATH"] = str(ROOT / ".cache" / "py")
        result = subprocess.run([_sys.executable, str(gen), "--check"],
                                capture_output=True, text=True, env=env)
        self.assertEqual(result.returncode, 0,
                         "ui assets do not match the generator: "
                         + result.stdout + result.stderr)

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
