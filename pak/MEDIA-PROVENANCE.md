# Weapon media provenance

This directory (`pak/`) contains game media imported from WET-NoQuarter,
Jaymod, and a permission-confirmed subset of Silent Mod tripmine assets.
NewMod imports the full No Quarter weapon set — 57 `.weap` definition files
plus corresponding model, sound, and icon assets — alongside Jaymod-sourced
M97, molotov, adrenaline-share, and landmine/poison-gas media. See the sections
below for exact source pins, imports, and per-asset provenance.

## WET-NoQuarter (base weapon set)

Source: <https://github.com/core-c/WET-NoQuarter>, revision
`a56829de1368e8da1bdf93acdeae43bddeed790e`, `trunk/assets/`.

| Media | NQ source path | Imported to |
| --- | --- | --- |
| Weapon definitions (`.weap`) | `trunk/assets/weapons/*.weap` (51 files) | `pak/weapons/` |
| First-person weapon models (`.md3`, `.mdc`, `.skin`, `.cfg`) | `trunk/assets/models/weapons2/*` | `pak/models/weapons2/` |
| Multiplayer/weapon-item models | `trunk/assets/models/multiplayer/*` | `pak/models/multiplayer/` |
| Ammo/projectile models | `trunk/assets/models/ammo/*` | `pak/models/ammo/` |
| Weapon sounds (`.wav`) | `trunk/assets/sound/weapons/*` | `pak/sound/weapons/` |
| Misc sounds (`bag_toss`, etc.) | `trunk/assets/sound/misc/*` | `pak/sound/misc/` |
| Weapon icons (`.tga`) | `trunk/assets/icons/iconw_*` | `pak/icons/` |

The 51 `.weap` files cover every weapon referenced in `bg_weapons.c`'s
`BG_RegisterWeaponFromWeaponFile` switch: MP34, StG44, adrenaline, akimbo
variants, ammo pack, mortar variants, BAR, bazooka, binoculars, Browning,
colt, dynamite, FG42, flamethrower, foot, GPG40, grenade, Johnson, K43,
Kar98, knife, knife_kabar, landmine, luger, M1 Garand variants, M7,
medpack, MG42, mortar, MP40, Panzerfaust, pineapple, pliers, poison,
satchel variants, shotgun, silenced variants, smoke grenade, smoke marker,
Sten, syringe, Thompson, and venom.

`smoketrail.weap` (the artillery white-phosphorus smoke trail, `WP_SMOKETRAIL`)
is not in the NQ source repository; it is provided by the compiled
base-game pk3 and resolved by the engine at runtime.

## Jaymod (extended weapons)

Source: <https://github.com/budjb/jaymod>, revision
`bbe44e0cca806d6b51260d48d4c11eab2b85bfe9`.

| Media | Jaymod path | Imported to |
| --- | --- | --- |
| M97 shotgun models (`v_m97*.md3`, `m97_3rd.md3`, `m97_pickup.md3`, skins, TGAs, `weapon.cfg`) | `pak/models/weapons2/m97/` | same |
| Shotgun shell model | `pak/models/weapons2/shells/shotgun.md3` | same |
| Landmine bouncing-betty models (skins, markers, icon) | `pak/models/multiplayer/landmine_bbetty/` | same |
| Landmine poison-gas models (skins, markers, icon) | `pak/models/multiplayer/landmine_pgas/` | same |
| Poison-gas cannister models (skins, icon) | `pak/models/multiplayer/poison_gas/` | same |
| Poison fluid shader | `pak/models/multiplayer/poison/fluid.tga` | same |
| M97 weapon sounds | `pak/sound/weapons/m97/` | same |
| Poison-gas cough sound | `pak/sound/poison_gas/cough.wav` | same |
| Weapon definitions (`.weap`) | `pak/weapons/{m97,landmine_bbetty,landmine_pgas,poison_gas}.weap` | same |
| Molotov fire grenade models (`molotov.md3`, `v_molotov.md3`, `weapon.cfg`, `icon.tga`, `fluid.tga`, `smine.tga`, `molotov.tga`) | `pak/models/multiplayer/molotov/` | same |
| Molotov weapon sounds (`bonk.wav`, `scream01-05.wav`) | `pak/sound/weapons/molotov/` | same |
| Molotov `.weap` definition | `pak/weapons/molotov.weap` | same |
| Adrenaline-share syringe shader (`fluid.tga`) | `pak/models/multiplayer/adrenaline_share/` | same |
| Adrenaline-share `.weap` definition | `pak/weapons/adrenaline_share.weap` | same |

## Silent Mod tripmine integration

Source: <https://github.com/phillgates2/newmod/tree/4a89d1b7488679b08ccdf7fa815874c613151ea8/silent/>.

| Silent source path | Imported to |
| --- | --- |
| `models/multiplayer/tripmine/tripmine.md3` | `pak/models/multiplayer/tripmine/tripmine.md3` |
| `models/multiplayer/tripmine/v_tripmine.md3` | `pak/models/multiplayer/tripmine/v_tripmine.md3` |
| `models/weapons2/tripmine/etpub_tripmine.jpg` | `pak/models/weapons2/tripmine/etpub_tripmine.jpg` |
| `icons/iconw_tripmine_1_select.tga` | `pak/icons/iconw_tripmine_1_select.tga` |
| `sound/weapons/tripmine/tripmine_set.wav` | `pak/sound/weapons/tripmine/tripmine_set.wav` |

Both MD3 v15 models' surfaces reference the imported `etpub_tripmine.jpg`;
the first-person model also uses the base-game
`models/weapons2/arms/arm_axis.jpg`. The `.weap` definition now uses the
tripmine model for both teams and uses the source's selected icon and set
sound. It retains NewMod's existing base-game landmine animation config and
hand model. The Silent model credit is preserved in
`pak/ui/credits_no_quarter.menu`.

The project maintainer confirmed permission to use the model, skin, icon, and
sound for this NewMod integration on 2026-12-11. The pinned source itself
contains no per-asset license or permission document; no broader license
terms are asserted here. The source's credits menu attributes the tripmine
model to “Velocity from ETPub forums.” Retain that credit in derived packages.

The source's `redtmine` and `blutmine` shaders depend on
`gfx/misc/railcorethin_mono.tga`, which is absent from the inspected Silent
`gfx` tree. NewMod keeps its original `newmod/tripmineLaser` shader, which
uses the engine's built-in `$whiteimage` and takes team color from the beam
entity. The source's `PyroSmokeTrail` setting is not used for NewMod's
stationary mine. The tripmine gameplay, placement, arming, and trigger logic
remain the existing NewMod implementation.

## Inherited NQ models from base-game pk3

Many `.weap` files reference models that are inherited from the No Quarter
base game (not in the NQ source repository). These are provided by the
compiled base-game pk3 files and are **not** shipped in this source tree.
The engine resolves them at runtime from the base-game pk3. Key examples:

- `models/multiplayer/landmine/*` (base landmine geometry, `weapon.cfg`)
- `models/multiplayer/smokebomb/*` (smoke-bomb geometry used by poison gas and smoke grenade)
- `models/weapons2/mp40/v_mp40_flash.mdc` (muzzle flash, shared across weapons)
- `models/multiplayer/mine_marker/*.md3` (mine markers)
- `models/multiplayer/panzerfaust/*` (Panzerfaust 3rd-person model)
- `models/multiplayer/dynamite/*` (dynamite 3rd-person model)
- `models/multiplayer/satchel/light*` (satchel detonator lights)
- Sounds for weapons whose source-repo directories are absent (colt, luger,
  mp40, sten, thompson, fg42, k43, garand, mg42, rocket, grenade, dynamite)

The 26 weapon-selected icons (`_1_select` variants) not present in the NQ
source icons directory are likewise provided by the base-game pk3.

## Overzealous Gamers menu art

The menu background, wordmark and UI chrome are original to this project and
are not imported from No Quarter or Jaymod.

| Media | Source | Notes |
| --- | --- | --- |
| `ui/assets/overzealous_bg.tga` | `tools/ui_assets/overzealous_bg.png` | Key art, cropped above and below the wordmark so the menu can draw its own |
| `ui/assets/overzealous_title.tga` | same | "OVERZEALOUS / GAMERS" lockup, keyed to transparency |
| `ui/assets/overzealous_logo.tga` | same | Small wordmark for the credits bar |
| `ui/assets/menu_backdrop.tga`, `oz_bar.tga`, `oz_gradient.tga` | generated | Green-to-yellow palette used by the menus |

All six are generated by `tools/ui_assets/build_assets.py` from the single
master PNG, so the palette cannot drift between screens. Rebuild with:

```
PYTHONPATH=.cache/py python3 tools/ui_assets/build_assets.py
```

The master image carries third-party game logos (ET: Legacy, Minecraft,
OpenRA, Terraria, World of Tanks) and a Discord invite. Those are identifying
marks of their respective owners and are used here at the community's request;
they are not covered by this project's license. Replace the master and re-run
the generator if the branding has to be removed for redistribution.

The inherited `ui/assets/logo_nq.tga` and `sunset.tga` are still shipped
because base-game menus loaded from the retail pk3 reference them; nothing in
this mod's own menus uses them any more.

`ui/assets/logo_ss.tga`, the ShitStorm wordmark, was removed in 0.7.4. Nothing
shipped referenced it: the last users were two items in `credits_quit.menu`,
which are gone, and the `logo_ss_dark` shader, which is also gone. It was the
last piece of that brand in the mod.

### NewMod-original debrief hit-region art

`gfx/misc/hitregions.tga` and the head/arms/body/legs masks are original
NewMod artwork generated from geometric primitives by
`tools/ui_assets/build_hitregions.py`. They replace inherited runtime
references to No Quarter textures without copying or redistributing those
upstream media files. Rebuild or verify them with:

```
PYTHONPATH=.cache/py python3 tools/ui_assets/build_hitregions.py
PYTHONPATH=.cache/py python3 tools/ui_assets/build_hitregions.py --check
```

### Menus supplied by the media pk3

`ui/menus.txt` loads 65 menus but this repository ships 28 of them; the rest
come from the retail pk3 at runtime. Auditing both upstream sets at the
revisions recorded in `PROVENANCE.md` (No Quarter 0.71 and ET: Legacy 2.86.2)
found:

* 11 are No Quarter menus, all free of No Quarter branding;
* 31 are ET: Legacy menus, which never carried it;
* 2 (`playonline_disablepb`, `playonline_enablepb`) are in neither, and are
  supplied by the media pk3 alone.

So the fallback menus do not need rebranding - they are not branded. The one
exception was `wm_ftquickmessageAlt.menu`, whose fireteam quick-message header
read "NO QUARTER"; it is now shipped with the Overzealous header and can be
regenerated with `tools/rebrand_inherited_menu.py`.

The No Quarter option sub-pages (`options_nq_controls`, `..._display`,
`..._sound`, `..._tweak`, `..._hud`) are branded upstream but unreachable:
`options_oz` folds all six onto one page. They are not shipped.

`hostgame_noquarter.menu` was listed in `menus.txt` but exists in no No
Quarter or ET: Legacy release, so the engine failed to load it on every start.
The entry has been removed.

## License

WET-NoQuarter is derived from id Software's Enemy Territory under the
original id Software terms. Jaymod attributes its source and media to Bud
Byrd and Mike Miscevic and states the Apache License, Version 2.0 plus the
original id Software terms. The full Jaymod license text is retained at
`licenses/Jaymod-LICENSE.txt`.

The imported `.md3` geometry, `.mdc`, `.skin`, `.tga`, `.jpg`, `.wav`, and
`.weap` files include NQ- and Jaymod-origin media, plus the Silent tripmine
assets documented above. The Silent tripmine use is covered by the project
maintainer's permission confirmation recorded above; this is not a statement
that all media in this package is cleared or that the wider license review is
complete. See `PROVENANCE.md` and `LEGAL`. NQ base models that some `.weap`
files reference remain subject to the NQ media notice at
`licenses/NoQuarter-media-readme.txt`.

## Wiring

- **Base NQ weapons** (weapon IDs 1–63): registered via
  `BG_RegisterWeaponFromWeaponFile` in `bg_weapons.c`, which maps each
  `WP_*` enum value to its `.weap` filename. All 55 `.weap` files in
  `pak/weapons/` correspond to entries in this switch.
- **`WP_M97`** (weapon ID 64): 11-pellet shotgun, fired via `Weapon_M97`
  with `EV_M97` client event for pellet-spread tracers.
- **`WP_POISON_GAS`** (weapon ID 17 since 2026-12-05; was 65): thrown grenade that spawns a
  poison-gas cloud via `G_PoisonGasExplode`, applying periodic
  `MOD_POISON_GAS` radius damage every 1500ms.
- **`WP_LANDMINE_BBETTY`** (weapon ID 66): landmine variant that leaps
  into the air before exploding via `G_BouncingBettyTrip`.
- **`WP_LANDMINE_PGAS`** (weapon ID 67): landmine variant that spawns a
  poison-gas cloud via `G_PoisonGasTrip` when triggered.
- **`WP_MOLOTOV`** (weapon ID 68): thrown fire grenade that lands and
  burns for 8 seconds, applying periodic `MOD_MOLOTOV` radius fire damage
  every 500ms via `G_MolotovExplode`. Models, sounds, and `.weap`
  definition imported from Jaymod; explosion handler ported to a
  C-compatible implementation following the poison-gas timeline pattern.
  Since 2026-12-06 it is a type of the frag-grenade slot (entity-only ID,
  no inventory bit), enabled by clearing g_weaponsOff2 4096; the burning
  fire is drawn with flamethrower flame chunks (`CG_RenderMolotovFire`).
- **`WP_ADRENALINE_SHARE`** (weapon ID 63): uses the Jaymod
  `adrenaline_share.weap` definition, reusing the syringe first-person
  model and adding the adrenaline-share shader fluid.
- **`WP_TRIPMINE`** (weapon ID 16 since 2026-12-05; was 69): engineer laser
  tripmine. Stuck to a wall or floor, arms after 4000ms, then projects a
  team-coloured laser (up to 400 units) that enemies set off. The NewMod
  `pak/weapons/tripmine.weap` binds the permission-confirmed Silent MD3
  models, texture, selected icon, and set sound documented above. The beam
  shader `pak/scripts/newmod_tripmine.shader` (`newmod/tripmineLaser`) remains
  original NewMod work using the engine's built-in `$whiteimage`. Gameplay
  remains the NewMod implementation, originally rewritten from half-ported
  Jaymod code.
- **`WP_LANDMINE_BBETTY` / `WP_LANDMINE_PGAS`** (entity IDs 66/67 since
  2026-12-05): no longer inventory weapons; they are landmine *types*
  (alt-fire or `/minetype`) and only appear as the `s.weapon` of a placed mine.
- **`WP_M97`** (entity ID 64 since 2026-12-05): parked; the M97 is the same
  Winchester Model 1897 as `WP_SHOTGUN`, which remains the playable shotgun.
- **`WP_MAPMORTAR`** (weapon ID 70): map-entity artillery mortar shell,
  fired by map triggers (not player inventory). Reuses grenade models
  (`grenade.md3`, `v_grenade.md3`) and the `mortarf1.wav` sound — no
  separate `.weap` file (code-only weapon, ported from Jaymod
  `g_missile.cpp`).
