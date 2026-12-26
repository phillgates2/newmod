# Overzealous 0.11

Overzealous is an **experimental, incomplete** Enemy Territory mod derived from
No Quarter. It takes selected commands from Jaymod and Oz, but it is not a
full merge of the three mods.

It builds game, cgame and UI modules for ET: Legacy on:

* Linux (`x86_64` and `i386`)
* Windows (`x64` and `x86`)
* macOS (universal: `x86_64` and `arm64`)

It is **not yet a complete, production-verified release**.

## Quick links

| If you want to... | Read |
| --- | --- |
| Install it on a server | [INSTALL.txt](INSTALL.txt) |
| See what changed, by date | [CHANGES](CHANGES) |
| Set up the player database and admins | [database setup and commands](docs/player-database.md) |
| Set up admin login and identity | [identity and security](docs/security-identity.md) |
| Look up a cvar | [docs/cvars.md](docs/cvars.md) (all cvars) or [docs/server-cvars.md](docs/server-cvars.md) (server only) |
| Look up a bit-flag setting | [docs/server-flags.md](docs/server-flags.md) |
| Read the full manual | [docs/Overzealous-Manual.pdf](docs/Overzealous-Manual.pdf) |
| Check licences and credits | [LEGAL](LEGAL) and [PROVENANCE.md](PROVENANCE.md) |

Before any deployment or distribution, read [LEGAL](LEGAL).

## Contents

1. [Credits](#credits)
2. [Scope: what this is and is not](#scope-what-this-is-and-is-not)
3. [Build and test](#build-and-test)
4. [Install and deploy](#install-and-deploy)
5. [Gameplay features](#gameplay-features)
6. [Admin, identity and security](#admin-identity-and-security)
7. [Commands](#commands)
8. [Settings and reference documents](#settings-and-reference-documents)
9. [Manual and tests](#manual-and-tests)

## Credits

No Quarter's source, the No Quarter Mod Team and its contributors are the
foundation of this work. Also credited in [PROVENANCE.md](PROVENANCE.md):

* Jaymod: Bud Byrd and Mike Miscevic
* The Oz and ETPub contributors
* id Software
* The Lua team
* The Omni-Bot contributors

Overzealous is not an official No Quarter, Jaymod, Oz or ET: Legacy release.

## Scope: what this is and is not

### Implemented

* **The No Quarter base.** The game, client and UI code come from No Quarter.
  The commands below are adapted to its existing state and permission system.
* **Opt-in Jaymod and Oz adaptations.** A Jaymod-inspired shared-adrenaline
  tool and an Oz-inspired `/adrenother` command. Neither matches upstream.
* **All NQ weapons.** 55 `.weap` definition files cover every weapon in the
  `WP_*` enum: pistols, SMGs, rifles, rifle grenades, Panzerfaust, flamethrower,
  mortar, MG42, knife, dynamite, satchel, landmine, syringe, binoculars,
  medkit, ammo pack and more. Models, skins, sounds and icons were imported
  from the WET-NoQuarter source into `pak/` and calibrated to the `.weap` files.
* **Jaymod additions.** The poison-gas grenade, the adrenaline-share syringe,
  and the Bouncing Betty and poison-gas landmine types.
* **Unified SQLite player and admin storage.** It replaces live shrubbot-file
  authority by default. See [database setup and commands](docs/player-database.md).

### Not implemented

* Jaymod and Oz weapon inventories, prediction, protocols, databases and
  feature sets beyond the NQ base set. This is not Jaymod database-format or
  ACL compatibility.
* Oz's persistent map and overall spree records. `!spreerecord` is only a
  map-local NQ high watermark.

### Platform limits

ET: Legacy networks exactly 64 weapon slots. To fit, the mod:

* merges the M97 into the shotgun (they were the same gun);
* makes the molotov a type of the frag-grenade slot (off by default);
* makes the map mortar an entity-only ID.

See [pak/MEDIA-PROVENANCE.md](pak/MEDIA-PROVENANCE.md) for asset provenance.

### Test coverage limits

* Synthetic ET: Legacy 2.86.2 dedicated-server fixtures have tested map
  restart and some bot-protocol and client-command paths. They use placeholder
  assets. They are **not** real Omni-Bot or real network clients.
* Not yet verified: client start-up, downloads, game assets, sound delivery,
  multi-client gameplay, demos and production reliability.
* Native ABI values and layouts are tested on Linux x86-64. That is not a
  complete ABI or security audit.

### Required media is not included

Enemy Territory and compatible mod media are **not** in this repository. The
No Quarter media notice prohibits use of files in NQ pk3s without consent.
Get the required permissions and licences before packaging any media. A
successful compile is not permission to ship it.

Do not run this development build on an Internet-facing production server
without further review.

## Build and test

The bug-sweep report at [docs/bug-sweep-2026-11-28.md](docs/bug-sweep-2026-11-28.md)
lists that pass's fixes, build and test results, artifact checks, runtime
requirements and deployment steps. Automated tests do not replace live start-up
and multiplayer validation.

All modules compile as **C++** (`g++`, `-std=gnu++11`). Every `.c` source is built
with `$(CXX) $(CXXFLAGS)` and linked with `$(CXX)`. The code uses `-fpermissive`
to absorb implicit enum and pointer conversions inherited from C.

### Requirements

On Linux x86-64, install a C/C++ compiler, GNU Make and Python 3.

### Common commands

```sh
make -j8                               # default: Lua and Omni-Bot adapters included
make -j8 test                          # fake-engine regression harnesses
make -j8 test-matrix WITH_AUTO_GUID=0  # Lua/Omni-Bot on and off
make -j8 test-matrix WITH_AUTO_GUID=1  # repeat with experimental key fallback
make -j8 all WITH_AUTO_GUID=0          # restore default outputs
```

A default Linux x86-64 build produces:

* `build/overzealous/qagame.mp.x86_64.so`
* `build/overzealous/cgame.mp.x86_64.so`
* `build/overzealous/ui.mp.x86_64.so`

`build/` is generated and git-ignored. `make clean` removes it.

### Optional adapters

* `WITH_LUA=0` and `WITH_OMNIBOT=0` disable each adapter, for example
  `make -j8 test WITH_LUA=0 WITH_OMNIBOT=0`. Each `WITH_*` value must be
  exactly `0` or `1`.
* Omni-Bot support is an interface only. The bot library is not included.
* **Lua is not sandboxed.** Load only trusted scripts. The Lua API has had
  targeted fixes, not a full security audit. Lua allowlist hashes now cover
  every byte of a file. Hashes configured before this change for binary chunks
  that contain NUL bytes may need updating. SHA-1 allowlisting does not replace
  trusted code.

### The experimental key fallback

The inherited NQ-key XP fallback can be built and tested separately:

```sh
make -j8 test WITH_AUTO_GUID=1  # experimental; off by default
make -j8 all WITH_AUTO_GUID=0   # restore the default output set
```

* It uses a weak, client-supplied, spoofable key. **It is not authentication.**
  Do not use it to grant privileges or as proof of identity.
* Use matching game and cgame builds when you test it.
* If the key file cannot be opened for writing, no shared fallback key is sent.
  The engine API does not report short writes to this client code.
* The upstream `SYSTEM_CHECK` option is not enabled or supported by this Makefile.

### Build variants share one output folder

Build variants have separate object directories. Each `make all` copies the
chosen set into `build/overzealous/`, so do not run different variants in
parallel.

### Optional server smoke tests

To run the server smoke tests, supply an ET: Legacy 2.86.2 Linux x86-64
dedicated-server executable and build the default Lua/Omni-Bot module:

```sh
python3 tests/etlegacy_smoke.py /path/to/etlded.x86_64
python3 tests/etlegacy_smoke.py /path/to/etlded.x86_64 --timed
python3 tests/etlegacy_bot_smoke.py /path/to/etlded.x86_64
```

* The first script checks game and Lua start-up, console commands, gravity
  restore and restart. `--timed` also runs the 30-second scheduler.
* The second script compiles a small **synthetic bot-protocol fixture** (not
  Omni-Bot). It exercises bot lifecycle, chat dispatch, spawn, mute, custom
  command reload, warnings and restart.
* Both scripts create and remove temporary fixtures, bind a local UDP port, and
  use placeholder maps and assets. **Nothing they run is playable.** No real
  clients join.
* Add `--show-log` to see output and `--port` to pick a port.

## Install and deploy

Installation has more detail in [INSTALL.txt](INSTALL.txt). Read it before you
deploy. On a fresh server, set `g_ownerGUID` and the owner is granted
automatically on first start.

Engine executables and complete game and map media are **not** included.

### Two engine rules to know first

1. **Dedicated servers never extract `qagame` from a `.pk3` automatically.**
   `etlded` loads `qagame` from the mod folder on disk (`<fs_homepath>/<fs_game>/`
   or `<fs_basepath>/<fs_game>/`). A mod folder that holds only `.pk3` files
   fails with `Sys_LoadDll(.../qagame.mp.i386.so)... failed: cannot open shared object file`.
2. **The architecture must match `etlded`.**
   * A 32-bit `linux-i386` server needs `qagame.mp.i386.so`.
   * A 64-bit `linux-x86_64` server needs `qagame.mp.x86_64.so`.

   Ship both `.so` files next to `overzealous-all.pk3`. Clients on every
   platform take their `cgame` and `ui` modules from the PK3.

For LinuxGSM `etserver`, which runs the 32-bit `linux-i386` `etlded` binary by
default, use the i386 module. 64-bit `etlded` uses the x86_64 one.

### From the PK3

1. Copy `overzealous-all.pk3` into your `ozmod` folder.
2. With the server stopped, extract **only the matching server module** into
   the same folder. For a 32-bit Linux server:

   ```sh
   unzip -o overzealous-all.pk3 qagame.mp.i386.so
   # Use qagame.mp.x86_64.so for a 64-bit Linux engine instead.
   ```

Other server modules: `qagame_mp_x86.dll` or `qagame_mp_x64.dll` on Windows,
and `qagame_mac` on macOS. A ZIP tool can open `.pk3` files directly.

Remote clients do not need to extract server modules. The deployment bundles
already contain all 15 modules, so they skip this step.

### From the Linux server tarball

```sh
tar -xzf build/overzealous-server-linux.tar.gz -C /path/to/server/ozmod/
# ozmod/ should now contain:
#   overzealous-all.pk3
#   qagame.mp.i386.so
#   qagame.mp.x86_64.so
```

Use a mod folder such as `overzealous` or `ozmod`. `etmain` is rejected.

### Compatibility and legal notes

* The server advertises `gamename=overzealous`, `mod_version=0.11` and
  `GAME_VERSION` `Overzealous 0.11`.
* An NQ, Jaymod or Oz client does not match an Overzealous server.
* Respect the engine and version checks, and the licence conditions in
  [LEGAL](LEGAL). Do not bypass them to load incompatible clients.
* Do not distribute NQ pk3 contents or other assets without consent.
* The upstream package checks still show NQ media warnings. They do not prove
  that all required assets are installed.
* Read the server log. An engine process can exit successfully after an error.

## Gameplay features

### Teammate adrenaline (experimental)

Both features are off under the inherited `g_medics` default of `65`. Bits
are added to your existing `g_medics` value.

These bit numbers **do not** match Jaymod or Oz, because their bits conflict
with NQ settings.

| `g_medics` bit | Value | Effect |
| --- | ---: | --- |
| shared adrenaline tool | `8192` | Enables `WP_ADRENALINE_SHARE` (Overzealous ID 62). |
| `/adrenother` | `16384` | Lets a level-4 medic with the revival syringe give NQ adrenaline to a teammate. |

**Shared adrenaline tool**

* A level-4 medic also needs NQ's `g_adrenaline` medic bit `256`, the
  self-adrenaline weapon, and war mode off.
* It shares the self-adrenaline needle pool and NQ charge timing.
* It gives adrenaline to an eligible living teammate in syringe range.
* A miss, or a rejected target, refunds the needle that movement used.
* **Matching Overzealous game and cgame builds are required, even when the
  feature is disabled.** Movement fire-event tagging also affects ordinary
  weapons.
* Bot behaviour, packet-loss correction, effects and real-client gameplay are
  not verified.

**`/adrenother`**

* It uses the medic's syringe ammo and a full medic charge (subject to NQ
  insanity settings).
* It is a stricter adaptation, not Oz's full implementation.

**Examples** (for controlled tests, not deployment advice):

* `g_medics 8257` enables only the shared tool (`65` + `8192`).
* `g_medics 24641` enables both.
* Set `g_adrenaline 256` to turn on NQ medic adrenaline for the shared tool.

**Throwing knives:** `/knives` shows your current NQ team throwing-knife clip.
It does not work while spectating, following or in limbo. It is not Oz's full
throwing-knife system.

### Medic adrenaline and `/kill`

**No adrenaline for medics** (`g_medics` bit `32768`, `MEDIC_NOADRENALINE`):

* Removes adrenaline from medics even when `g_adrenaline` has the medic bit `256`.
* Medics get no needle at spawn or at First Aid level 4.
* `/buy adrenaline` and adrenaline pickups do nothing for medics.
* The shared syringe and `/adrenother` cannot inject a medic.
* Other classes keep what `g_adrenaline` gives them.
* Example: `set g_medics 32833` (default `65` + `32768`).

**Block `/kill` during combat** (`g_slashKill` bit `256`, `SLASHKILL_NOCOMBAT`):

* Stops everyone, including admins and bots, from using `/kill` for
  `g_slashKillCombatTime` seconds (default 5, range 1 to 300) after they damage
  an enemy player or are damaged by one.
* Every weapon counts, because the check sits in the damage code. This includes
  grenades, dynamite, landmines, artillery, mortar, fire and poison.
* Teammate, self and world damage do not count.
* The older bit `64` blocks `/kill` for 3 seconds after **taking** damage.

### Engineer landmines

* **Types.** With landmines selected, alt-fire (`+attack2`) cycles through
  Standard, Bouncing Betty and Poison gas. `/minetype standard|betty|gas` picks
  one directly. The next mine you plant uses the selected type. Bouncing Betty
  and poison-gas mines have their own skins. Poison-gas clouds are green.
* **Underwater.** `g_weapons` bit `64` (`WPF_UNDERWATER_LANDMINES`, off by
  default) lets engineers arm and defuse every mine type that has sunk to the
  floor under water.
  * The mine must rest on solid world ground. A mine still sinking cannot be armed.
  * `surfaceparm landmine` is not needed there.
  * Pliers work under water for landmines only. Bit `4` still controls
    everything else.

### Switching weapons off

Two bit-field cvars switch weapons from ET, No Quarter and Jaymod on or off.
A set bit removes the weapon from play:

* it is greyed out in the limbo menu;
* it is never given at spawn or by `/give`;
* it cannot be picked up;
* anyone holding it loses it when the cvar changes mid-game.

**`g_weaponsOff`** (default `0`) covers guns, one bit each: knives, pistols,
akimbos, SMGs, StG44, BAR, Venom, MG42, Browning, Panzerfaust, Bazooka,
flamethrower, both mortars, engineer and covert rifles, FG42, shotgun
(= Jaymod M97) and Johnson. Scoped, deployed and silenced modes follow their
base weapon.

**`g_weaponsOff2`** (default `4096`) covers grenades, rifle grenades, dynamite,
the three landmine types, satchel, smoke and poison-gas grenades, **molotov**,
airstrike, artillery, binoculars, all syringes, health and ammo packs, pliers,
the kick and throwing knives.

* **Molotov** (Jaymod) is off by default, which is the `4096`. Set
  `g_weaponsOff2 0` to turn it on. Then alt-fire with grenades selected (or
  `/nadetype frag|molotov`) switches the grenade slot between frag and molotov.
  Both use grenade ammo. The molotov burns for 8 seconds.
* **Example:** `set g_weaponsOff 98304` switches off the Panzerfaust (32768) and
  Bazooka (65536). If every primary weapon of a class is off, that class spawns
  with its pistol.

All values are listed in [docs/server-flags.md](docs/server-flags.md).

### Movement and death (from Jaymod 2.2.0)

* **Double jump** is enabled by default as `g_doubleJump 2` (Jaymod style). The
  second jump must come within 850 ms of your last jump. It works going up or
  down, but never at arbitrary points mid-flight, so long falls stay intact.
  * `1` keeps the NQ double-tap style.
  * `0` turns it off.
  * `g_doubleJumpHeight` scales the boost (default `1.4`, as in Jaymod).
* **Throwing knives** (already present, now checked against Jaymod). Hold
  alt-fire to charge, release to throw. The knife keeps your movement momentum
  and comes back after Jaymod's 30-second recovery window.

### Goomba (landing on players)

Jumping on another player's head damages them. This follows ETPub's documented
behaviour; Jaymod has the same `G_FallDamage` code. Both cvars default to `0`,
so goomba is off until a server turns it on.

**`g_goomba`** is a damage multiplier. Set it to a positive integer to allow
players to damage each other by landing on one another.

* The multiplier applies to the damage the landed-on player takes.
* The falling player's own impact is reduced to 20% of the damage they would
  have taken.
* Hopping on someone does small damage (5 × the multiplier).
* Fall damage is 500, 50, 25, 15 or 10 HP, depending on the fall's length.
* **Example:** with `g_goomba 5`, a landing from a fall that would have hurt you
  10 HP does 50 HP to them and 2 HP to you.
* `0` disables it. Default `0`.

**`g_goombaFlags`** adds these bits together:

| Bit | Effect |
| ---: | --- |
| 1 | No goomba damage to teammates. |
| 2 | Short falls (hops) do no damage. |
| 4 | Short falls do no damage to teammates. Not needed with 1 or 2. |
| 8 | The falling player takes no damage (otherwise 20% of the fall damage). |
| 16 | Insta-gib: real falls always do 500 HP. Hops keep their small damage. |
| 32 | Falling corpses cause no damage. |

`g_goombaFlags 31` makes goomba work like ShrubET. Default `0`. The
[bit-flag reference](docs/server-flags.md) has the full table.

### Seasonal modes

`!season <christmas|easter|halloween|newyear|off>` sets a seasonal mode. Admins
need the `q` flag. The same command works in the server console.

| Season | Gameplay effect |
| --- | --- |
| Christmas | 35% higher jumps and cushioned landings. |
| Easter | 20% faster movement and 30% higher jumps. |
| Halloween | 35% lighter gravity and ghost landings. |
| New Year | 25% more ammo per pickup and 25% harder hits. |

`off` restores normal gameplay and the normal player, weapon and item looks.

Seasonal looks cover:

* health and ammo packs (Easter decorates the pack family with eggs);
* stacked supply-cabinet boxes;
* landmine marker flags;
* the helmet pickup and the HUD helmet icon;
* the HUD face portrait, including the seasonal face and helmet skins.

Each class has its own motif on its helmet in every season. The motif is
drawn on the helmet and on the hat accessory (`tools/generate_seasonal_assets.py`):

| Class | Christmas | Easter | Halloween | New Year |
| --- | --- | --- | --- | --- |
| Soldier | tree | egg | pumpkin | firework |
| Medic | wreath | chick | ghost | balloon |
| Engineer | snowflake | bunny | bat | party hat |
| Field ops | gift | flower | skull | champagne |
| Covert ops | bell | carrot | spider | clock |

Other season-specific looks:

* **Halloween:** each class gets its own face mask (skull, ghost, pumpkin or
  clown). Covert ops appear as a phantom with glowing eyes and pants.
* **Christmas:** the hat is a santa hat, on every class's helmet.
* **Easter:** tall bunny ears sit above the helmet, on players and on the HUD
  portrait.

## Admin, identity and security

### Choosing an admin login mode

`g_requireAdminAuth` sets how an admin proves who they are. The default is the
low-friction mode, `1`.

| Value | An admin needs | Trade-off |
| --- | --- | --- |
| `0` | Nothing. Legacy GUID-only. | Spoofable by design. Use only to migrate. |
| `1` (default) | An `ozgrant` from the owner's console. | No keys or typing. But a **learned** GUID can be claimed. |
| `2` | A privately provisioned key, proved with `/ozauth`. | A copied GUID is not enough. |

* Mode `1` lets a server owner grant the first admin with one console line,
  instead of a key ceremony.
* Mode `2` is the opt-in choice for a public server with real admins. It needs
  the enrolment steps in [the identity document](docs/security-identity.md),
  which also covers the privacy notice and threat model.
* In mode `1`, a covered GUID is trusted from its next connect. **Grant admin
  before someone needs the flag, not after.**

### The player database

Everything the server stores about a player lives in `ozmod/players.sqlite3`.
The file is mode `600`, is read only with native OS calls, and is never offered
for download. It holds:

* profile, aliases, XP, admin level;
* bans, mutes, history, notes;
* fingerprint consent and player reports;
* admin login keys and the server scope key.

Old `server-scope.key` and `admin-<GUID>.key` files (including those in
`~/.overzealous-private`) and legacy XP save files move in automatically on the
first start. Only the copy of a login key that an admin takes to their PC is
ever written as a file.

**The first start fills the store automatically.** It imports an existing
`shrubbot.cfg`, or else creates Player and Owner levels with no admins.
`g_playerDBAutoInit 0` restores the manual `dbimport` and `dbinit` steps.

On a fresh server, `g_ownerGUID` makes that GUID the Owner and creates its login
key. See the "FRESH SERVER" section of [INSTALL.txt](INSTALL.txt) and
[database setup and commands](docs/player-database.md).

### Owner console commands

`ozgrant <level> <name>`, `oz_security`, `oz_enroll <GUID>`,
`oz_exportkey <GUID>`, `oz_revoke <GUID>`, `dbreports`.

### Client commands for login and fingerprints

* **Default mode:** nothing to do.
* **Mode 2:** run `/ozauth <verified-server-scope>` once the key is provisioned.
* **Optional fingerprint:** `/ozfingerprint <verified-server-scope>` explicitly
  agrees to read a network MAC and send or log **only a server-scoped keyed
  hash**. Nothing is collected automatically. Declining does not stop play.
  `/ozfingerprint off` clears the connection state, but not server logs already
  written.

### Anomaly observation

`g_ozObserve 1` turns on bounded, server-side command-clock anomaly evidence and
alerts to authenticated admins. **It is observe-only: it never kicks or bans on
a heuristic.**

### Limits of identity and detection

* MACs and fingerprints are spoofable correlation data. **They are not
  authentication.**
* The challenge and response resists GUID-only impersonation and replay of
  passive proofs. It does **not** resist an active relay or man-in-the-middle
  attack, or theft of a key.
* This is not complete aimbot or wallhack detection, and it is not a
  production-audited security product.

### Admin permission flags

Shrubbot admins have fine-grained permission flags. Seven `SBF_CAN_*` flags
control whether an admin of a given level may:

| Flag | Allows |
| --- | --- |
| `SBF_CAN_KICK` | Kick players |
| `SBF_CAN_MUTE` | Mute players |
| `SBF_CAN_WARN` | Issue warnings |
| `SBF_CAN_UNBAN` | Remove bans |
| `SBF_CAN_VIEW_USERINFO` | View detailed userinfo (GUID and IP) |
| `SBF_CAN_SETLEVEL` | Change player levels |
| `SBF_CAN_PUTTEAM` | Move players between teams |

* The check is **deny-only**. A flag missing from an admin's config does not
  restrict them. A flag that is present denies the action.
* The server console is always allowed, whatever the flags.
* The existing `SBF_*` flags (`SBF_IMMUNITY`, `SBF_NOVOTE` and so on) are unchanged.

### Ban commands

* `/ban <name|client#> [reason]` temporarily bans a player through `Svcmd_Ban_f`.
  It creates a shrubbot temp-ban record with a reason.
* `/unban <ban#>` removes a ban by its shrubbot ban number through
  `Svcmd_Unban_f`. It expires the ban at once and writes the config.

### Shrubbot file: privileged configuration

Treat the shrubbot file as **privileged server configuration**.

* Custom `[command]` templates run through the server console. Their commands
  do not get nested users' permission checks.
* Only trusted operators should be able to edit the file or trigger a reload.

**Loading.** The loader stages a new snapshot. If reading or parsing fails, it
keeps the previous levels, admins, bans, mutes and commands.

* A missing file on a fresh install loads NQ's limited defaults.
* An invalid file with no earlier snapshot loads nothing.
* The file limit is 32 MiB. Fields must fit their buffers. Integers must be
  valid 32-bit values. A command's `levels` list may hold at most 32
  non-negative numbers.
* Unknown fields or sections, unterminated quotes or block comments, oversized
  tokens and embedded NUL bytes are rejected. Nothing is partly loaded.
* Ignored `nq_noq` sections do not change the record before them.
* A zero-filled short read is detected. The engine read API does not report the
  byte count, so not every read failure can be found.
* Back up old configs before a migration.

**Writing.** The inherited writer is **not an atomic, checked disk transaction**.
An I/O failure or interruption can damage the file, so keep a backup.

* Written names and other data fields are quoted.
* Control bytes and backslashes become spaces. Double quotes become apostrophes.
* Trusted `exec` templates keep paired quotes. The writer refuses to open the
  file if a template has unbalanced quotes, control bytes or a trailing
  backslash. Watch the server console for that error.

**Arguments.** Custom `[1]` to `[9]` arguments and enabled `g_shortcuts`
substitutions are bounded and checked before they are added to a trusted
template. These are rejected: unsafe separators, quotes, control characters,
backslashes, comment boundaries, malformed or overlong UTF-8, unquoted
substituted spaces and oversized expansions.

* Semicolon-separated commands in a template are still allowed.
* These checks do not make an untrusted template safe.
* ET: Legacy may strip a client's semicolons before this module sees the command.
* `COM_ParseExt` now treats high bytes as token bytes. It drops oversized tokens
  and rejects unterminated quoted strings and comments, in all three modules.
  This changes behaviour beyond shrubbot, and it has not been checked against
  every asset.

**Mutes.** NQ mute records are restored by non-empty GUID, not by the old display
name, even after a rename. A successful reload clears an expired mute that only
shrubbot owns. Other mutes, or mutes from several sources, are kept, because NQ
has one timer only. GUIDs are spoofable lookup keys, not authentication.

**XP saves.** NQ XP save is off by default (`g_XPSave 0`). To test it, set an
existing writable `g_XPSaveDirectory`. Normal saves reject unsafe GUID file names.
A server that uses the optional NQ-key fallback also needs the matching directory
with the `_nq` suffix. Back up XP files before a test or migration. The inherited
binary format depends on the platform.

With `g_playerDB 1`, XP lives in the player database. Existing XP files in
`g_XPSaveDirectory` are imported once at start-up.

## Commands

These use the existing NQ shrubbot dispatcher, level hierarchy and flags.

* `g_shrubbot` defaults to `shrubbot.cfg` and must not be empty. A missing file
  loads NQ's limited default levels.
* Commands marked **tyranny** also need `g_tyranny`.
* Immutable and higher-level targets are protected in mass actions.
* Permission flags are case-sensitive.

### Teams, votes and bots

| Command | Flag | What it does |
| --- | --- | --- |
| `!vote bots <on\|off>` | vote | Toggles `omnibot_vote`. Turning bots off clears the max-bot target and removes connected bots, without unloading Omni-Bot. Needs `vote_allow_bots` (default `1`). Referees can always use it. |
| `!vote difficulty <-1 or 0-100>` | vote | Sets `g_botDifficulty` (default `50`). `-1` randomises difficulty per bot. Needs `vote_allow_difficulty` (default `1`). |

These votes need Omni-Bot compiled in (`WITH_OMNIBOT=1`). The bots vote controls
bot presence, not library loading. `omnibot_enable` is separate.

**Tyranny bot commands** need `g_tyranny 1` and the `B` flag.

| Command | What it does |
| --- | --- |
| `!botson` | Enables bot presence and loads Omni-Bot if needed. No arguments. |
| `!botsoff` | Disables presence, removes connected bots and resets both targets. Keeps the library loaded. Turns `omnibot_vote` off. No arguments. |
| `!botsmaxbots <0-64>` | Sets the maximum target (`omnibot_maxbots`). |
| `!botsminbots <-1 or 0-64>` | Sets the minimum target (`omnibot_minbots`). `-1` disables it. |
| `!botsdifficulty <-1 or 0-100>` | Sets `g_botDifficulty`. `-1` randomises per bot. |

If bots are off or the library is not loaded, the targets are saved. They apply
when `!botson` enables Omni-Bot. Bot difficulty sets the
`client->sess.skill[SK_*]` levels that the Omni-Bot interface uses.

### Selected shrubbot commands

Flags are shown as the shrubbot letter. Entries marked **tyranny** also need
`g_tyranny`.

| Command | Flag | What it does |
| --- | --- | --- |
| `!putteam`, `!lol` | `p`, `x` | Aliases for NQ `!put` and `!nade`. `!lol` needs tyranny. |
| `!giba` | `Q` | Gibs eligible players. Tyranny. |
| `!flinga`, `!throwa`, `!launcha` | `L` | Mass fling, throw or launch. Tyranny. |
| `!panzerwar`, `!sniperwar`, `!riflewar` `[on\|off]` | `q` | Shows or toggles the matching `nq_War` bits. |
| `!spec <slot-or-name>` | `Q` | Follows an eligible player, subject to spectator locks. |
| `!crazygravity [on\|off]` | `q` | Warns after 25 seconds, then sets gravity (0 to 1199) after 30. Restores the old value when turned off or on shutdown. A new map can set its own gravity. |
| `!season <christmas\|easter\|halloween\|newyear\|off>` | `q` | Sets a seasonal mode. See [Seasonal modes](#seasonal-modes). |
| `!shake [slot-or-name] [seconds]` | `A` | Shakes a player's camera for 1 to 60 seconds. Tyranny. |
| `!spawn [slot-or-name\|all\|-1]` | `%` | Reinforces eligible players **already in limbo**. No argument means everyone. Tyranny. Not Oz's direct respawn. |
| `!splat <slot-or-name>`, `!splata` | `g`, `Q` | Applies splat damage to eligible players. Tyranny. Splat bypasses spawn invulnerability, but not god mode or noclip. |
| `!smite [slot-or-name]` | `U` | Applies NQ fire to eligible players. Tyranny. |
| `!firegod [slot-or-name] [duration\|noclip]` | `e` | Toggles flaming god mode. A new fire grants invulnerability for the burn. A repeat toggles back to mortal damage. The third argument sets a duration in seconds (clamped to 3600), or `noclip` for the old toggle. Tyranny. Adapted from Oz, but NQ's short burn timer is used, not Oz's timer. |
| `!news [map]` | `W` | Plays `sound/vo/<map>/news_<map>.wav` if it exists. 10-second cooldown and resource checks. |
| `!about`, `!status [-all]`, `!lsplayers`, `!spree`, `!tspree [count]` | `h`, `i`, `i`, `h`, `h` | Show mod, player, resource or current-streak information. |
| `!spreerecord` | `E` | NQ map-local high watermark, recorded on enemy kills. Resets on map init. Warmup streaks can carry into play. |
| `!stats`, `!ftime` | `t`, `C` | NQ MP40 and Thompson accuracy, and server-local time. |
| `!chicken`, `!crybaby` | `W` | Play a Jaymod sound, if it is installed separately. The sounds are not bundled. |
| `!banlist`, `!baninfo`, `!levlist`, `!levinfo` | `B`, `B`, `s`, `s` | Show NQ ban and level records. `!baninfo` shows GUID and IP only with the separate `f` flag. |
| `!userinfo`, `!userlist`, `!page`, `!seen` | `e`, `s`, `h`, `i` | Player and admin views from the SQLite database when `g_playerDB=1`. `!page` is still the report pager. With the database off, the views are limited. |
| `!warn <slot-or-name> <reason>`, `!dewarn <slot-or-name> [number]` | `R` | Warn, list or remove reasons, using a bounded cache for this connection. Warnings also go into the database history when it is on. `/warnings` shows only your own cache. |
| `!report <slot-or-name> <reason>` | `h` | Writes a report and notifies eligible admins. See [privacy notes](#privacy-notes). |

**`!spawn` details.** It uses NQ's reinforcement path. It checks hierarchy and
immutable targets. It works during warmup, countdown, waiting and normal play.
It refuses paused or unpausing matches, intermission, restart or transition
states, and playing LMS rounds. It skips the reinforcement wave and the
`respawnTime` wait, including the usual 800 ms death animation, so use it only
when that interruption is acceptable. The timing checks come from synthetic
tests, not from real multiplayer or map-script validation.

**`!firegod` details.** Clamped to 3600 seconds. The `noclip` argument restores
the legacy toggle.

### Warnings and reports

**Warnings**

* History keeps at most eight sanitised reasons per client, 159 bytes each.
  Extra warnings are delivered but not saved.
* The cache resets on connect, disconnect and map init. It has no Oz persistence,
  decay or automatic punishment.
* **Warning text is not private.** `!warn` in normal chat is usually broadcast.
  `g_logAdmin` may keep command arguments, whatever the cache holds. Lua hooks,
  engine logs, demos and other plugins may record them too. Limit access and
  retention.
* The admin log removes control characters so each entry is one line. It does
  not redact warning text or protect other logs.

**Lists and filters**

* `!userlist` filters only by `-name` and `-level`.
* `!seen` covers visible NQ admin records and up to 128 recent disconnects on
  this map. It is not every player. It keeps a GUID, sanitised name and
  disconnect time in memory until eviction or map reset.
* `!page` rebuilds a live report and checks permissions again. It keeps a
  normalised name filter in memory until it is replaced, the player disconnects
  or the map initialises.
* GUIDs are spoofable lookup keys, not authentication.
* Treat these filters and NQ records as personal information.

**Reports**

* `!report` can also be typed as a client console command. For names with
  spaces, use the slot number.
* Each map connection can send three reports at most.
* With `g_playerDB 1` (the default), reports go into the database. Read them with
  `dbreports` in the server console.
* With `g_playerDB 0`, they go to `g_ReportFile` (default `reports.log`).
* Set `g_ReportFile` to an empty string to turn reports off.
* `g_viewreport_level` defaults to `5`. Connected admins need a positive level
  that meets the threshold to be notified.
* Reports contain names, GUIDs and reasons. Limit access and retention.

### Privacy notes

Overzealous intercepts report commands before its own chat, admin log and Lua
client-command hook. ET: Legacy can still write the raw client command to engine
debug logs or server-side demos **before** the game module sees it. Other plugins
or proxies may keep it too. This is not end-to-end private messaging. Protect
those logs and recordings as well.

### Cross-mod names

* `!spree` and `!tspree` use NQ's current streaks.
* `!status -all` points to the console `dbstatus` command for combined SQLite counts.
* The [cross-mod inventory](docs/import-inventory.md) lists missing names and
  their limits. Even a matching name does not prove the behaviour matches.

## Settings and reference documents

### The generated settings file

The first time a fresh server starts, it writes `overzealous-server.cfg` into
the mod folder. It never changes that file again.

* The top of the file explains the settings a new owner is most likely to change.
* Below that, every other server cvar is listed with its compiled-in default.
  Each line is commented out, so nothing changes until you uncomment it.

The list is generated, not written by hand:

* `src/game/g_defaults_cfg.h` is built from `gameCvarTable[]` in
  `src/game/g_main.c` by `python3 tools/gen_defaults_cfg.py`.
* `--check` verifies that it is current.
* A test fails if the two drift apart.

Every registered cvar appears in one of these sections:

| Section | Form | Meaning |
| --- | --- | --- |
| settings | `//set name value` | Writable. The default is shown. |
| read-only | `// name` | The module owns it. A `set` does nothing. |
| transient | `// name` | Dropped at the next map change. |
| identity and text | `// name` | MOTD and hostname. Set them in the start-up config. |
| engine | `// name` | Read before the module loads, or written by it. |
| match state | `// name` | Written by the server while it runs. |

Entries that only show a name have no value, so they cannot be pasted by
mistake. `server_motd0` is in the identity section. Its default is `^dNo Quarter`.
`^d` is read as a colour code, so the text would appear in an unexpected colour.

### Reference documents

| Document | What it covers | Generated by |
| --- | --- | --- |
| [docs/server-flags.md](docs/server-flags.md) | Every bit-flag setting (`g_medics`, `g_adrenaline`, `g_slashKill`, `g_friendlyFire`, `g_weapons`, `jp_insanity`, `nq_War` and the rest), with values, plus the client ones. | `python3 tools/flag_reference.py` |
| [docs/cvars.md](docs/cvars.md) | The complete cvar index for the game, client and UI modules. Each entry has a default, `CVAR_*` flags (archive, latch, serverinfo, read-only and so on) and a one-line meaning. | `python3 tools/cvar_reference.py` |
| [docs/server-cvars.md](docs/server-cvars.md) | Server cvars only, in the [ETPub documentation](https://etpub.org/docs_server_0.9.1.html#cvars) style: type, description and default. | `python3 tools/server_cvars_doc.py` |

Every generated file is built from the source headers and cvar tables, so the
defaults and flags cannot drift from the code. If a cvar has no meaning yet, add
one to `tools/manual_cvars.py`. The test suite fails when one is missing.

## Manual and tests

### The PDF manual

[docs/Overzealous-Manual.pdf](docs/Overzealous-Manual.pdf) combines everything in
one document:

* the operator guide ([docs/manual/operator-guide.md](docs/manual/operator-guide.md));
* this README and [INSTALL.txt](INSTALL.txt);
* the `docs/` files, legal and provenance notes, and the change log;
* reference tables generated from the source: every shrubbot command and flag,
  every bit-flag setting, vote, client and console command, Lua function,
  weapon and cvar.

Rebuild it with `python3 tools/make_manual.py`. It needs `pip install reportlab`.
The layout and colours are defined in that script, so they stay the same
between rebuilds.

### What the tests cover

The suite checks:

* selected syscall marshalling and layouts;
* 64-player team packet limits;
* parser boundaries in all three modules;
* full shrubbot lists and reload failures;
* custom templates, mute restoration, reports and command permissions;
* the warning lifecycle, gravity and death handlers;
* UI bounds, Lua, XP paths and optional key packets;
* shared adrenaline and weapon prediction and event paths, with fake engine callbacks;
* the actual `!firegod` toggle, including the duration argument;
* the actual ban-creation handlers (duration limits, GUID length, IPv4 checks,
  temp-ban duration and host, bot and hierarchy rejections).

Two engine fixtures run a restart with unplayable stand-ins and synthetic bots.
They also check mute and unmute records across a reload. The build matrix covers
all four Lua and Omni-Bot combinations.

**These are not end-to-end multiplayer tests.** The warning and seen-list map-init
test stops the initialiser on purpose after its entry resets. It is not a full
map load.

### Regenerating the import inventory

To rebuild [the inventory](docs/import-inventory.md):

1. Clone the upstream revisions listed in [PROVENANCE.md](PROVENANCE.md) into
   `.arena/upstreams/noquarter`, `.arena/upstreams/etoz` and
   `.arena/upstreams/jaymod`.
2. Run `python3 tools/import_inventory.py`.

The scanner checks the revisions and reports name and ID differences only. It
can miss conditional or dynamically registered surfaces.

### Before a release

* Finish the remaining feature work.
* Review inherited code and Lua for security.
* Validate real compatible assets and real clients.
* Run gameplay, download and demo tests.
* Settle every licensing and provenance issue.
* Keep the required notices, make the source available, and notify the
  relevant licensors as required.

See [LEGAL](LEGAL) and [PROVENANCE.md](PROVENANCE.md).
