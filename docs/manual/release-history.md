# Release history

This is the archive of changes before 0.12. The current release is in the
operator guide under "What's new in 0.12"; the dated list of every change is
in [CHANGES](../../CHANGES).

## What's new in 0.11

The HUD face portrait now follows every season (santa hat, bunny ears,
Halloween phantom face and seasonal helmet skins), and the four seasonal
gameplay twists are much wilder: Christmas gives 35% higher jumps with
cushioned landings, Easter 20% faster movement with 30% higher jumps,
Halloween 65% gravity with ghost landings, and New Year showers
pickups with 25% extra ammunition while every hit lands 25% harder.

Double jump ships enabled in Jaymod style (`g_doubleJump 2`: the second
jump must come within 850 ms of the first), goomba follows ETPub's
documented behaviour with `g_goomba` and `g_goombaFlags` defaulting to
off, and the throwing knives were verified against Jaymod 2.2.0. The
game/client handshake now reports `Overzealous 0.11` and `mod_version`
reports `0.11`; update client and server modules together.

## What's new in 0.10

Season changes now refresh players immediately: editing `g_nmSeason` updates
connected players' predicted movement state, while the serverinfo configstring
continues to drive client appearance changes. A real season transition sends
living Axis and Allies players through the normal death-and-respawn flow once,
even when `/kill` is locked; spectators and players already in limbo are left
alone.

Admin invisibility now persists across end-of-frame and spawn-state conversions,
and Omni-Bot sensing ignores flagged hidden players. The game/client handshake
reports `Overzealous 0.10` and `mod_version` reports `0.10`; update client and
server modules together.

## What's new in 0.9

This release adds charged throwing knives: hold attack2 to charge, then release
to throw. Charge uses ten 100 ms speed bands; water reduces launch speed at
levels 1 and 2, and a fully submerged throw is cancelled. Impact damage scales
with impact speed and is capped. Thrown knives use NewMod's item path and can
be recovered during the recovery window.

Bouncing Betty uses 275 splash damage and a
275-unit radius. Poison-gas mines now have a 450-unit pulse radius and a
900-unit expanding cloud; thrown poison gas is unchanged. The exit credits
retain required source acknowledgements and close with a visitor thank-you and
the Overzealous Gamers Discord invite.

Seasonal modes are available through the shrubbot `q` flag:
`!season christmas|easter|halloween|newyear|off`. The same `season <mode>` or
`!season <mode>` command is available from the server console. Christmas gives
35% higher jumps with cushioned landings, Easter 20% faster movement and 30%
higher jumps, Halloween 35% lighter gravity with ghost landings, and New Year
25% more ammunition from pickups with 25% harder hits. Each mode also supplies Allied
and Axis player/corpse skins, class-specific HUD heads, and helmets with
Easter bunny ears and New Year sparklers. Halloween adds class-specific face masks;
officer-cap variants, Thompson, MP40 and ammo-pack appearances are seasonal too.
`off` immediately restores normal gameplay and appearances.

Seasonal media now extends to the whole supply picture: health packs, ammo
packs and their stacked box variants, supply-cabinet boxes and landmine marker
flags match the active mode — Easter decorates the pack family with painted
eggs — and the ground helmet pickup item and HUD helmet icon follow the season
as well. `off` restores every one of these appearances along with the player,
weapon and item skins.

Halloween deepens the costume: each class wears its own face mask (soldier
skull, medic ghost, engineer pumpkin, field ops clown), and Halloween covert
ops render as a phantom — only their glowing eyes and the seasonal pants are
visible, with the uniform crushed to black and every wearable accessory
dropped. Christmas swaps helmets for a santa hat everywhere they appear, on
players and on the ground pickup, and the HUD helmet icon draws the same hat.
`tools/generate_seasonal_assets.py` authors the masks, the phantom cloth and
the hat mesh (413 generated files in total), with `tests/test_seasonal_modes.py`
covering the wiring.

`GAME_VERSION` and `mod_version` now advertise `Overzealous 0.9` and `0.9`.
Update client and server modules together because their game-version handshake
must match.

## What's new in 0.7.14

Bot presence now follows Oz/ETOz's `omnibot_vote` policy, independently of
`omnibot_enable` (which controls whether the Omni-Bot library is loaded).
`!vote bots <on|off>` changes that policy. Turning bots off clears
`omnibot_maxbots` and `omnibot_minbots`, tells a loaded library to stop
fielding bots, and disconnects connected bots through the normal
client-disconnect path; it does not unload the library. `vote_allow_bots`
still controls whether players may call the vote. The difficulty vote uses
`!vote difficulty <-1 or 0-100>`; `-1` randomizes difficulty per bot, and
`vote_allow_difficulty` controls player callvotes.

The tyranny commands `!botson` and `!botsoff` use the same policy and take no
arguments. `!botson` turns policy on and enables/loads the library if needed;
`!botsoff` clears both bot targets, turns policy off, and removes connected
bots without unloading the library. A `bots on` vote only enables presence; it
does not load the library or request a count.

Admins with `g_tyranny 1` and a `B` flag can set the targets separately:
`!botsmaxbots <0-64>` sets the maximum, `!botsminbots <-1 or 0-64>` sets the
minimum (`-1` disables it), and `!botsdifficulty <-1 or 0-100>` sets
`g_botDifficulty` (`-1` randomizes difficulty per bot). The max/min targets
are remembered in `omnibot_maxbots` and `omnibot_minbots`. If bots are off or
the library is not loaded, a target is stored and applied when `!botson`
enables/loads Omni-Bot. These admin controls
do not change the `omnibot_vote` policy used by `!vote bots`.

Oz/ETOz has no standalone `!botsoff`; its `G_Bots_v` and `DoGBotMinPlayers`
behavior were adapted to NewMod's existing command and client lifecycle. The
version string is `Overzealous 0.7.14`; update client and server modules
together because their game-version handshake must match.

## What's new in 0.7.13

The player debriefing now includes original artwork for the overall hit-region
silhouette and separate head, arms, body and legs overlays. The five 64-by-64
textures are generated by `tools/ui_assets/build_hitregions.py` and included in
the pak. The map-vote list's custom labels and levelshot now follow the panel's
widescreen offset.

Bot-only fireteam cleanup now sends leave events only for actual members,
stops at the empty-slot terminator, clears the full membership list and guards
the callback against invalid client indices. Builds without Omni-Bot give a
clear response to `!botson` and `!botsoff`. Three Axis backpack meshes were
also repaired, with regression coverage for triangle indices.

`GAME_VERSION` and `mod_version` are now `Overzealous 0.7.13`; update clients
and server together because the game-version handshake must match.

## What's new in 0.7.12

The 0.7.11 backpack skins were in the pak, but five of their generated
`<mesh>_<skin>.skin` paths were longer than ET's `MAX_QPATH` limit of 64 bytes
including the terminating NUL. The cgame built the filename in a 64-byte
buffer, silently truncated it, and the renderer could not find the file. That
is why the console still warned about missing skins and showed the
placeholder.

`CG_RegisterAcc` now checks the full path length before building it. If the
suffixed filename fits, it keeps using it; otherwise it registers the shorter
mesh-local `<mesh>.skin`. This covers the Allied engineer, fieldops and soldier,
and Axis engineer and fieldops backpacks. The regression test now verifies the
runtime filename limit as well as every surface mapping and texture file.

Version string is `Overzealous 0.7.12`; no gameplay change.

## What's new in 0.7.11

The backpack fix from 0.7.8 did not work. It was reported as "backpacks and
belts still broken", and that was correct.

**What went wrong.** 0.7.8 assumed a backpack has one texture. Each backpack
mesh actually has three to five surfaces, each with its own texture reference.
0.7.8 fixed the first surface of three Axis packs and left the rest untouched.
The other seven packs (every Allied backpack, plus the Axis soldier and covert
ops) pointed at art that exists nowhere, upstream included. So of ten packs it
was three packs, partly.

**How it is fixed now.** Each backpack ships a companion
`<mesh>_<skin>.skin` file next to the mesh. That is the mechanism the loader
already looks for; when present, the engine takes every surface's texture from
it, so the names inside the mesh no longer matter. All ten packs now point at
the Axis field-pack texture the mod already had. No retail artwork is
redistributed: these are plain text files naming a file we already shipped.

**Why it took two tries.** The guard test only failed on a completely empty
texture name, and explicitly allowed a name pointing at art we do not ship on
the assumption retail provided it. Retail does not provide the Allied backpack
textures, which is precisely how seven broken packs passed the test. The test
is replaced: it reads each mesh's real surface list, requires the companion
skin to cover every surface, and requires every texture the skin names to be a
file in the pak. Deleting the skins makes it fail.

The loader also now warns in the console when an accessory has neither a
companion skin nor a shippable texture, rather than silently drawing the
yellow-and-black placeholder.

## Belts are a separate problem, and are not fixed

`cg_character.c` declares three belt attachment points and `cg_players.c`
knows which bone to hang each one from, but **the art does not exist**. There
is no belt mesh, no belt texture, and no skin file references a belt, so
nothing is ever attached. The only file with "belt" in its name is
`models/ammo/ammoBelt.md3`, an ammo-box pickup that is not wearable.

Wiring the belt points up without art would just put the placeholder on
players again, which is the bug being fixed. If the belt art turns up, drop the
mesh in and add an `md3_belt` line to a body skin; the code side is already
there.

Version string is `Overzealous 0.7.11`; no gameplay change.

## What's new in 0.7.10

The messages players see when the server drops them were rewritten.

That text is the second argument to `trap_DropClient` and it is what appears
in the disconnect box on the client. It had drifted: some messages were log
lines, some were two-word fragments, and one was empty.

The concrete fixes:

- a rejected localhost/hacked-IP connect dropped the player with an **empty
  string**, so they got a blank box. It now says the server does not accept
  clients from its own address;
- the duplicate-GUID drop said `disconnected duplicate guid for client 7`,
  including the victim's own slot number. It now says their player key
  connected again from another session;
- `kick` said `player kicked` whether the kick was timed or permanent. A timed
  kick now says it expires on its own, so the player knows they can rejoin;
- `Bad userinfo.` appeared on seven paths. It now explains that the client
  sent information the server could not accept, and to reconnect with stock
  settings;
- four security drops ended in a stray newline, and the team-damage kick said
  `Kicked for 0 seconds` when no temp ban was set;
- votes, complaints and shrubbot kicks and bans now say who acted and whether
  the punishment expires.

**Server owners:** nothing to change. The detailed cause of every drop is
still written to the server log exactly as before, so `g_logOptions`-driven
troubleshooting is unaffected. Only the text shown to the player changed.

Version string is `Overzealous 0.7.10`; no gameplay change.

## What's new in 0.7.9

The community tester lists are gone from both credits screens.

The exit screen was mostly a tester list: a thank-you line over twenty-eight
names in a centred grid. The credits screen, reached from the main menu, had a
green section heading over the same names in a four-column grid. Both headings
and every name are removed.

They are removed, not hidden. Making the labels invisible would have left the
text in the menu file and in the PK3, where anyone can read it, so the names
are deleted from the data.

Removing the grid left the exit screen with a large empty band, since the grid
was most of its body. Special Thanks was pulled up on both screens to close
the gap, and nothing moved below y=420, so the buttons are clear.

**What was kept, on purpose.** The credits also carry the No Quarter team,
`Mr Mxyzptlk` for the Muskoka MD3 plugin, and ETPub/ET: Legacy as the source
this mod is built on. Those are licence obligations rather than decoration, so
they stay, and two tests now guard them: one fails if a tester name or the
community heading comes back, the other fails if a future edit takes Muskoka
or ETPub out along with the community text.

The two thankyou lines under Special Thanks ("Our playtesters and the ...
community ...", "The SplashDamage community ...") were left in place, because
they are paragraphs rather than the tester list.

`GAME_VERSION` moves to `Overzealous 0.7.9`; update clients and server
together. Gameplay is unchanged.

## What's new in 0.7.8

0.7.8 adds `!invis`, and finishes off the placeholder-texture problem in the
player accessories.

### !invis

```
!invis <player>            hide a player from everyone else
!invis <player> off        show them again
!invis                     list who is currently hidden
```

A server cannot stop a client drawing another player, so this does not try. It
stops sending that player as a player entity: their entity type becomes
`ET_INVISIBLE`, the same type a spectator's body uses, which the game already
skips. There is no new rendering path and nothing to draw, so there is no
shadow, no muzzle flash and no visible body to aim at.

The flag lives on the server, so a player cannot clear it from their own
config, and it is re-applied every frame so a respawn cannot quietly undo it.
Leaving the server clears it.

**An invisible player is invisible to everyone, including their own team and
including a spectator following them in first person.** That is deliberate.
Leaving them as a normal entity and only skipping the draw would leave a
shadow, a muzzle flash, and a body that can still be shot — someone who looks
absent but is not.

**This is hiding, not protection.** An invisible player is still in the world,
so bullets and grenades still reach them. If you want someone out of the fight
entirely, `!spec` or `!putteam` is the right tool.

Spectators are refused (there is nothing to hide), a junior admin cannot hide
an admin of equal or higher level, and every change is logged.

### The last placeholder backpacks

The three Axis backpacks — engineer, fieldops and medic — were drawing the
engine's yellow-and-black placeholder. The cause was inside the meshes: each
one shipped with an **empty shader name**. `CG_RegisterAcc` looks for a skin
file named `<model>_<skin>.skin`, that file did not exist for these three, and
the fallback was the name stored in the mesh, which was blank.

Each mesh now names the Axis field-pack texture that the soldier and
covert-ops backpacks already used, which is the same pack those classes carry.
No new artwork was added and no retail file is redistributed; it is a few bytes
of name in an existing mesh.

A new test walks every accessory mesh the game can attach and fails if any of
them has an empty shader name, so the same mistake cannot return quietly.

`GAME_VERSION` moves to `Overzealous 0.7.8`; update clients and server
together. Gameplay is unchanged.

## What's new in 0.7.7

0.7.7 adds `!pcon`, an admin command that reads or changes one setting on a
player's own client. It is the answer to the question every server admin has
been asked mid-round: *"my sound is gone, can you fix it?"*

### What it does

```
!pcon <player> <cvar> <value>     set one setting
!pcon get <player> <cvar>         read one, changing nothing
!pcon list                        what may be touched, with its range
```

Example: `!pcon bob s_volume 0.6`. The admin is told the value the client
actually ended up with, because the client reports back after changing it.

### Why it asks the client instead of just doing it

A server cannot write to another machine's console, and ET: Legacy has no
server command that would let it try. So the server sends the client's cgame a
request, the cgame performs it, and the cgame answers with what it read
afterwards. The admin sees the player's real value, not a message saying the
change was sent.

### What it will not do, and why that matters

The tempting version of this command is "run this console line on that
player". That is remote code execution pointed at every player on the server:
whoever controls the server could rebind a player's keys, `exec` a config, or
`disconnect` them. This one does not work that way. Only cvars can be written,
and only these:

| Group | Settings |
| --- | --- |
| Audio | `s_volume`, `s_musicvolume` |
| Crosshair | `cg_drawcrosshair`, `cg_crosshairSize`, `cg_crosshairAlpha`, `cg_crosshairHealth`, `cg_crosshairPulse` |
| HUD | `cg_drawgun`, `cg_drawFPS`, `cg_lagometer`, `cg_drawClock`, `cg_drawIcons`, `cg_viewsize`, `cg_thirdperson` |
| Behaviour | `cg_autoReload`, `cg_autoSwitch`, `cg_teamChatsOnly` |
| Vision | `cg_fov`, `con_color` |

Everything else is refused, including binds, `exec`, `connect`, `disconnect`,
mouse sensitivity and axes, video mode, packet rate, `cl_guid`, name, team and
password. Values are type and range checked, and may not carry quotes,
backslashes or command separators.

The client checks the same list itself against its own copy, and refuses to act
on anything outside it. That is the part that matters for players: a server,
including a hostile one, cannot use this to do more than write those settings.

### Guard rails

An admin cannot change settings for an admin of equal or higher level.
Requests are limited to one every two seconds per player, replies are paired to
their request and expire after ten seconds, a pending request is discarded when
a player disconnects, and every change is written to the admin log with the
admin's name and the player's.

`!pcon` is on `!help` page 1, and `!help pcon` prints its usage.

`GAME_VERSION` moves to `Overzealous 0.7.7`; update clients and server
together. Gameplay is unchanged.

## What's new in 0.7.6

0.7.6 fixes player bodies that rendered black with an orange border. The
helmet on the same soldier was correct, which was the clue: the problem was
not a missing texture, it was a skin naming one that does not exist.

### Skin files name textures, and ours named the wrong ones

A `.skin` file maps a model's surfaces to images by name. If the name does not
resolve, the surface is not left blank — it renders with whatever shader is
current, so the mesh appears as hard black and orange. That is exactly what a
dead skin reference looks like, and it is why the result is so recognisable.

Thirty-two of our skin files had been rewritten to shorter names that exist
nowhere:

| Skin said | Texture we actually ship |
| --- | --- |
| `models/players/hud/axis_09` | `models/players/hud/axis_soldier2.tga` |
| `models/players/temperate/axis/cvops/b_cvops.jpg` | `models/players/temperate/axis/cvops/body_cvops.tga` |
| `models/players/temperate/axis/glove.jpg` | `models/players/temperate/axis/body01.tga` |
| `models/players/temperate/axis/legs.jpg` | `models/players/temperate/axis/legs01.tga` |

Ten head/teeth/eye skins were affected and twenty-two body skins across both
teams and every class. The textures themselves were always present and are
unchanged; only the names pointing at them were wrong. All thirty-two are
restored from the No Quarter 1.0.2 media tree this repository carries.

A second batch of fifty-two references named `.tga` where the file we ship is
`.jpg`, or gave no extension at all. The engine falls back across extensions,
so not all of these were visibly broken, but they are now written exactly. The
result is that every skin reference resolves to a specific file that is in the
PK3.

Nine idle `helmet_*.skin` files that nothing loads today had the same fault and
were corrected too, so they cannot fail if anything ever does load them.

### A test so it cannot come back

Every skin reference is now resolved the way the engine resolves it: as a
shader name first, then as an exact path, then with each supported image
extension. A reference that resolves to none of those fails the build unless
it is on the known retail list below.

### What is genuinely retail now

The remaining unresolved skin references are the same ones No Quarter's own
skins use and cannot resolve either: `eye01`, `eye03`, `teeth01`, the
`bare_legs` atlases, the `acc/backpack.md3` meshes and the rank badges
`rank_cap.md3` / `rank_helmet.md3`. They ship in the retail paks. If you see
those after installing 0.7.6, the retail data is missing from `etmain`, not
broken here.

`GAME_VERSION` moves to `Overzealous 0.7.6`; update clients and server
together. Gameplay is unchanged.

## What's new in 0.7.5

0.7.5 fixes the run of `LoadTGA: header too short` and `shader not found`
errors that appeared on every map load. They had a single cause: two textures
in the mod's PK3 were zero bytes.

### Why an empty file is worse than a missing one

The mod's PK3 is searched before the retail `pak0.pk3`. That is how a mod
overrides a stock texture, and it is also what made this bug so loud. An empty
`johnson.tga` did not simply fail and fall through to the retail copy. It won
the lookup, could not be read, and the model was left with no texture at all.
Deleting a file is therefore always better than shipping a placeholder.

### The two files

`models/weapons2/johnson/johnson.tga` was committed empty and had never existed
in any other state. It covered four of the Johnson LMG's five surfaces —
`lauf`, `kimme_korn`, `holz` and `metall` — each of which maps across nearly
the whole atlas, so no single replacement image could have served them. The
file is deleted and the retail texture now loads normally.

`models/weapons2/mp34/mp34.tga` was empty as well. It is a real texture that
ships with Enemy Territory, and a usable copy was already in this repository in
the No Quarter media tree, so it is restored from there unchanged (1,048,620
bytes, 512×512 RGBA). The MP34 draws its proper texture again.

### The packager now refuses to build

`tools/package_pk3.py` checks every image it is about to pack and stops with
the offending path if one is empty, truncated or not actually an image. A
future empty file fails the build on the machine that makes the release rather
than producing a wave of warnings on every player's console.

### What is still reported, and why

Some `shader not found` lines remain for first-person hands, arms and player
skins: `models/weapons2/arms/arm_allied.tga`, `arm_axis.tga`,
`models/weapons2/mp40/hand16.tga` and the `models/players/*` skin set. These are
retail Enemy Territory assets. They are not in this repository, they are not in
its history, and they are not in No Quarter; they arrive with the retail
`pak0.pk3` and cannot be recreated or substituted. If those lines still appear
after installing 0.7.5, the retail paks are missing from `etmain` or are not
being mounted; INSTALL.txt covers the exclusion. This entry exists so nobody
goes looking for a bug that is not there.

`GAME_VERSION` moves to `Overzealous 0.7.5`, so as with every version bump the
clients and the server have to be updated together. Gameplay is unchanged from
0.7.4; this release is a content and build fix only.

## What's new in 0.7.4

0.7.4 removes the last of the inherited ShitStorm branding from the exit and
credits screens, and fixes a weapon that would not load.

### The exit screen

The exit screen carried two copies of the ShitStorm wordmark (a white one and a
black drop shadow), a footer advertising shitstorm.org, and a thank-you line
naming the clan. All four are gone. The same brand also appeared in a
commented-out block that had not parsed for years, in the credits screen's
testers heading, and in the kill-streak announcements at nine and ten kills;
those are gone too. The `logo_ss` texture and its shader are deleted, so the
PK3 no longer contains the wordmark at all.

The people are still credited. The thank-you lines now name the Overzealous
community rather than the old clan, because they did the testing and dropping
the credit would be wrong.

### m97 shotgun failed to load

`pak/weapons/m97.weap` was the only one of sixty weapon files with Windows
line endings. The weapon parser reported `unknown token scaleFirstPerson` and
skipped the file, so the m97 had no weapon definition and its models fell back
to default shaders. Converted to the same Unix line endings as every other
`.weap`, and a test now fails if any of them gains a CRLF.

### Fewer log warnings

The crosshair loops in both the client and the UI module asked for sixteen
crosshairs, but only `a` to `i` have ever shipped. The other seven, and their
alternate variants, logged "shader not found" on every map load. The loops now
stop at the nine that exist.

### About the other missing models and shaders

The rest of the missing-shader warnings are retail ET media: player skins and
hand models under `models/players/` and `models/weapons2/arms/`, which a full
ET installation supplies from its own pak files. They are not part of this mod
and are not included, by design — see INSTALL.txt. If you are seeing them, the
installation is missing or not mounting a retail `.pk3`, not this mod.

## Earlier bot-count interface

An earlier 0.7.3 build put an optional count on `!botson`. That syntax was
replaced by the separate `!botsmaxbots` and `!botsminbots` settings described
at the start of this guide; `!botson` and `!botsoff` now take no arguments.

Bot counts are carried out by the bot library, not by the game. Adding a bot
means `ClientConnect` and then `ClientBegin`, and only the engine can call
`ClientBegin`; a bot connected from the game module would never leave the
connecting state. NewMod therefore passes target counts to Omni-Bot, which
creates and completes its own clients. Bots may arrive over the next few
seconds rather than instantly.

## What 0.7.2 changed

0.7.2 makes the main menu artwork fill the whole screen and adds `!botson` and
`!botsoff`.

### The menu background

The key art was being drawn twice. The item that carries it was both an owner
draw and a normally-styled shader item with a `background`, and the engine
paints a shader item's background before it hands over to the owner draw. So
the art went down once at the right size and then again at a slight offset,
which is the strip that showed along the right-hand edge of the menu.

The item no longer asks the engine to paint its background, and the one
remaining draw now stretches to the full width and height of the screen at
whatever resolution the player runs, rather than being fitted to 3:2 with green
bars each side. The art therefore distorts on a screen that is not 3:2; that is
the trade for having the menu cover the display, and it was asked for.

### Bot commands

All five bot admin commands are tyranny commands, so they need `g_tyranny 1`
and a `B` flag. The original 0.7.2 implementation unloaded Omni-Bot on
`!botsoff`; 0.7.14 replaced that behavior with the `omnibot_vote` presence
policy described at the top of this guide.

* `!botson` takes no argument, sets `omnibot_vote 1` and `omnibot_enable 1`,
  and asks the library to load if needed.
* `!botsoff` takes no argument, sets `omnibot_vote 0`, clears
  `omnibot_maxbots` and `omnibot_minbots`, tells a loaded library to stop
  fielding bots, and drops connected bots. It leaves `omnibot_enable`
  unchanged and does not unload the library.
* `!botsmaxbots <0-64>` and `!botsminbots <-1 or 0-64>` set the saved target
  counts; `-1` disables the minimum. Targets set while bots are off or the
  library is not loaded are applied when `!botson` enables/loads Omni-Bot.
* `!botsdifficulty <-1 or 0-100>` changes `g_botDifficulty`; `-1` randomizes
  difficulty per bot. The setting is also used by the player vote.

`omnibot_enable` is read when the game module starts; `!botson` also drives the
library's `bot load` command so enabling it takes effect during the current
map. The game module cannot create clients itself: a bot must pass
`ClientConnect` and then `ClientBegin`, and only the engine can call
`ClientBegin`. NewMod therefore passes count targets through the supported
Omni-Bot commands instead of attempting to spawn clients directly.

### What 0.7 changed

0.7 fixes `!help`, adds control over the end-of-map awards, and repairs two
menu bugs that stopped players seeing the credits and the artwork.

### Credits

The CREDITS screen and EXIT GAME both opened nothing at all. Two independent
faults, both silent:

* `credits_quit.menu` drew its logo strip with `$evalfloat(LOGOBAR_WIDTH)` but
  the `#define` for it had gone missing. The engine answered "couldn't parse
  menu item keyword rect", refused the whole file, and the quit screen had no
  menu to show.
* `credits_no_quarter.menu` - the screen the CREDITS button opens - passed
  `$evalfloat(...)` into 46 `LABELWHITE` calls, whose macro wraps its
  arguments in `$evalfloat` itself. Every one of those became
  `$evalfloat($evalfloat(...))`, which the menu compiler rejects. Same result:
  "can't evaluate evalfloat", file refused, button dead.

Neither showed up as a build error, because `.menu` files are read at run time.
Both now have a test that reads the menus the way the engine does.

### The menu background

The key art is 3:2. The menu is drawn in a fixed 4:3 space, and the engine
scales that space to the screen and then applies a widescreen correction, so
on a 16:9 monitor the picture was stretched into the left three quarters with
an empty grey band down the right side.

It is now an owner draw: the UI code measures the actual screen, fits the
picture to it at its own aspect, and centres it. Nothing is stretched and
nothing is cropped, on any screen from 4:3 to ultrawide. Whatever space the
picture cannot fill is painted in the mod's own dark green, so it reads as a
frame rather than as letterboxing.

The shading behind the menu buttons used to be baked into the texture. It
could not stay there once the art started moving to suit the screen: a shade
baked at 28% of the art's width covered half the wordmark on a wide monitor.
It is drawn from the button column's own coordinates now, so it stays under
the buttons at any resolution.

### `!help` and the end-of-map awards

`!help` used to assemble every command an admin could use into a single
message. A full admin can use 77 of them, which overran the engine's
1022-byte limit for server commands, so instead of a command list the player
was shown `trap_SendServerCommand( 0, ... ) length exceeds 1022.` It is now
five short pages: a contents page, then administration, punishments and
gadgets, information, and voting/teams. `!help` alone opens the contents,
`!help 2` or `!help admin` jumps to a page, and `!help next` / `!help prev`
step through. Each admin's position is remembered separately. The largest
page is 536 bytes, so the limit is out of reach.

`g_endAwards` is a new bit field choosing which of the 26 end-of-map awards
are handed out. It defaults to all of them, so an unmodified server is
unchanged; see *Everyday operation* for how to drop the stunt awards.

`GAME_VERSION` moved to `Overzealous 0.7.4`. Because the mod's name is part of
the client/server handshake, a 0.7.4 client and a 0.7 server will not talk to
each other, and the same goes for 0.6: everyone has to update together. The reason for taking
that cost is that the two builds now differ in what an admin can do and in
what a player sees, and telling them apart is worth more than avoiding one
round of downloads.

Gameplay is unchanged from 0.6.

## What's new in 0.6

0.6 fixes what the client reports about itself. The loading screen used to
print the No Quarter compatibility version (`1.3.0b`) as the mod's own, so it
advertised a release that never existed. It now shows the version of the
server being joined, falling back to this build's version when a server does
not publish one. The same string is used by `nqadmin mod_version` and by the
loading screen, so the two cannot drift apart again.

Gameplay is unchanged from 0.5.

## What's new in 0.5

0.5 is a presentation release: the menu, credits screens and background art
were rebuilt. Gameplay is unchanged from 0.4. Defaults leave an existing game
the same.

| Change | What you see |
| --- | --- |
| Main menu rebuilt | The background art is now the whole picture the designer drew, at 4:3 with nothing cropped. It used to be a collage that deleted the middle and repeated the bottom strip, which is why the lower half of the screen was a flat green slab. |
| One wordmark | The art carries the lockup, so the menu no longer keys a second copy over it at a different size. That double-draw was the smeared "OV ERZEALOUS" text. |
| No black panel | The 640x480 window panel that painted 80% black over the screen is gone. The navigation column gets its contrast from a gradient baked into the background, so the art stays visible behind the buttons. |
| Credits rebuilt | One grid: names right-align to a column, roles left-align from another, so the blocks and the tester list share the same edges. The closing logo is centred at its own aspect instead of a hand-tuned offset. |
| New credits | Overmars, Trigger Happy and BlackRacoon are listed as contributors. Upstream No Quarter credits are unchanged. |

Since 0.4 the ban-evasion tooling also landed, described under *Stopping ban
evasion*: `!ban` records the target's address, so a new GUID from the same
address is already refused, and the console-only `ozban` correlates a live
connection with existing sanctions without banning anyone.

### Earlier feature releases

The following arrived before 0.5 and are still described throughout this
guide.

| Feature | How to use it | Default |
| --- | --- | --- |
| Medics without adrenaline | Add `32768` to `g_medics` (`set g_medics 32833`). | off |
| No `/kill` during combat | Add `256` to `g_slashKill`; length `g_slashKillCombatTime` seconds. Landmines and other explosives count as combat. | off, 5 s |
| Landmine types (Jaymod) | Alt-fire with landmines, or `/minetype standard\|betty\|gas`: standard, Bouncing Betty, poison gas. | standard |
| Covert ops poison-gas grenade (Jaymod) | Given to covert ops in its own slot. | on |
| Underwater landmines | Add `64` to `g_weapons`: mines resting on the floor under water can be armed and defused. | off |
| Per-weapon switches | `g_weaponsOff` (27 guns) and `g_weaponsOff2` (25 grenades, explosives, tools and moves): one bit per ET, NQ and Jaymod weapon. Works live. | all on |
| Molotov (Jaymod) | Remove `4096` from `g_weaponsOff2` (e.g. `set g_weaponsOff2 0`). Alt-fire with grenades or `/nadetype frag\|molotov` switches the grenade type. | off |
| 64-weapon network limit | ET: Legacy networks 64 weapons; the M97 is merged into the shotgun. Clients **must** have the new PK3 (see section 3). | - |
| Bot fix | Omni-bots no longer hang choosing a primary weapon when all of theirs are switched off. | - |
