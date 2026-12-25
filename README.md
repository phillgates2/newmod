# Overzealous 0.11

Overzealous is an **experimental, incomplete** Enemy Territory mod derived from
No Quarter. It incorporates selected Jaymod- and Oz-inspired administrative
commands, not a complete merge of the three mods. The source builds native
Linux (`x86_64` and `i386`), Windows (`x64` and `x86`), and macOS (`universal`
`x86_64` + `arm64`) game, cgame and UI modules for ET: Legacy deployments;
it is **not yet a complete, production-verified release**.

No Quarter's source, the No Quarter Mod Team and its contributors are the
foundation of this work. Jaymod's Bud Byrd and Mike Miscevic, the Oz/ETPub
contributors, id Software, the Lua team and the Omni-Bot contributors are
also credited in [PROVENANCE.md](PROVENANCE.md). See [CHANGES](CHANGES) for
dated changes and [LEGAL](LEGAL) before any deployment or distribution.
Overzealous is not an official No Quarter, Jaymod, Oz or ET: Legacy release.

## Contents

| Part | Covers |
| --- | --- |
| [What this is, and what it is not](#what-this-is-and-what-it-is-not) | Scope, what is implemented, what is not |
| [Part 1 — Build and test](#part-1--build-and-test) | Toolchain, `make` targets, cross-platform builds |
| [Part 2 — Install and deploy](#part-2--install-and-deploy) | PK3 and tarball install, prerequisites, bundles |
| [Part 3 — What the mod adds](#part-3--what-the-mod-adds) | Gameplay, admin, identity, commands |
| [Part 4 — Reference](#part-4--reference) | Manual, tests, release checklist |

## What this is, and what it is not

* The No Quarter game/client/UI code is the base. A selection of commands
  listed below is adapted to its existing state and permission system.
* An **experimental**, Jaymod-inspired shared-adrenaline tool and an
  Oz-inspired `/adrenother` command are available as opt-in NQ adaptations;
  neither is upstream-equivalent. Jaymod/Oz weapon inventories,
  prediction/protocols, databases and feature sets beyond the NQ base set
  have **not** been merged.
* **All NQ weapons are implemented**: 55 `.weap` definition files cover
  every weapon in the `WP_*` enum — pistols, SMGs, rifles, rifles with
  grenade launchers, the Panzerfaust, flamethrower, mortar, MG42, knife,
  dynamite, satchel, landmine, syringe, binoculars, medkit, ammo pack,
  and more. Their first-person and 3rd-person models (`.md3`/`.mdc`),
  skins, weapon configs, sound effects, and weapon icons have been
  imported from the WET-NoQuarter source into `pak/` and calibrated to
  match the `.weap` file references. The engineer laser tripmine,
  poison-gas grenade, adrenaline-share syringe, and the Bouncing Betty and
  poison-gas landmine types are Jaymod-sourced additions. ET:Legacy
  networks exactly 64 weapon slots, so the M97 is merged into the shotgun,
  the molotov is a type of the frag-grenade slot (off by default), and the
  map mortar is an entity-only ID; see
  [pak/MEDIA-PROVENANCE.md](pak/MEDIA-PROVENANCE.md) for asset provenance.
* `!spree` and `!tspree` use NQ's current streaks; `!spreerecord` is only a
  map-local NQ-derived high watermark, not Oz's persistent map and overall
  records. `!status -all` points to console `dbstatus` for unified SQLite counts. See the
  [cross-mod inventory](docs/import-inventory.md) for missing names and its
  limitations; even a matching name is not proof of behavioral parity.
* **Unified SQLite player/admin storage** now replaces live shrubbot-file
  authority by default, with explicit legacy import, persistent profiles/XP,
  levels, sanctions, custom commands, bounded history and Jaymod-style user/level
  management. **The first start fills the store automatically**: it imports an
  existing `shrubbot.cfg`, or else creates Player/Owner levels with no admins
  (`g_playerDBAutoInit 0` restores the manual `dbimport`/`dbinit` step).
  On a fresh server, `g_ownerGUID` makes that GUID the Owner and creates its
  login key; see INSTALL.txt "FRESH SERVER". See
  [database setup and commands](docs/player-database.md). This
  is not Jaymod database-format/ACL compatibility.
* Synthetic ET: Legacy 2.86.2 dedicated-server fixtures have exercised map
  restart and selected bot-protocol/client-command paths using placeholder
  assets. They are not real Omni-Bot or real network clients. Client startup,
  downloads, game assets, sound delivery, multi-client gameplay, demos and
  production reliability remain unverified.
* Required Enemy Territory and compatible mod media are **not included**.
  The upstream NQ media notice prohibits use of files within NQ pk3s without
  consent. Obtain necessary permissions and licenses before packaging any
  media; a successful compile is not permission to ship it.
* Selected native ABI values, layouts and calls are tested on Linux x86-64;
  that is not a complete ABI or security audit. Do not use this development
  build on an Internet-facing production server without further review.

## Part 1 — Build and test

See the [2026-11-28 bug-sweep and repack report](docs/bug-sweep-2026-11-28.md)
for that pass's fixes, build/test results, artifact verification, runtime
requirements and deployment instructions. Automated tests are not a substitute
for live startup and multiplayer validation.

All modules compile as **C++** (g++, `-std=gnu++11`): every `.c` source is
compiled with `$(CXX) $(CXXFLAGS)` and linked with `$(CXX)`. The codebase
uses `-fpermissive` to absorb implicit enum/pointer conversions inherited
from the original C; no sources are compiled as C.

On Linux x86-64, install a C/C++ compiler, GNU Make and Python 3; then:

```sh
make -j8                       # default: Lua and Omni-Bot adapters included
make -j8 test                  # fake-engine regression harnesses
make -j8 test-matrix WITH_AUTO_GUID=0  # Lua/Omni-Bot on and off
make -j8 test-matrix WITH_AUTO_GUID=1  # repeat with experimental key fallback
make -j8 all WITH_AUTO_GUID=0          # restore default outputs
```

The outputs for a default Linux x86-64 build are
`build/overzealous/qagame.mp.x86_64.so`, `build/overzealous/cgame.mp.x86_64.so`,
and `build/overzealous/ui.mp.x86_64.so`. `build/` is generated and ignored.
`make clean` removes it.

### Architecture and platform coverage

ET: Legacy resolves native module filenames by platform and CPU architecture
(`Sys_GetDLLName`):

* Linux 64-bit (`PLATFORM=linux ARCH=x86_64`): `<mod>.mp.x86_64.so`
* Linux 32-bit (`PLATFORM=linux ARCH=i386`): `<mod>.mp.i386.so`
* Windows 64-bit (`PLATFORM=windows ARCH=x86_64`): `<mod>_mp_x64.dll`
* Windows 32-bit (`PLATFORM=windows ARCH=i386`): `<mod>_mp_x86.dll`
* macOS Universal (`PLATFORM=macos ARCH=universal`, combining `x86_64` + `arm64`
  Apple Silicon slices): `<mod>_mac`

On Linux x86-64, cross-targets (`linux-i386`, `windows-x86_64`, `windows-i386`,
`macos-x86_64`, `macos-arm64`, `macos-universal`) compile via `zig c++` (auto-bootstrapped
into `.cache/zig-pip/` if `zig` is not already on `PATH`). Linux cross-builds
target `glibc 2.17` with static C++ runtime linkage so `qagame.mp.i386.so` runs
on 32-bit `etlded` hosts without requiring `libstdc++6:i386`.

```sh
make -j8 PLATFORM=linux ARCH=i386        # 32-bit Linux server/client (.mp.i386.so)
make -j8 PLATFORM=windows ARCH=x86_64    # 64-bit Windows (_mp_x64.dll)
make -j8 PLATFORM=windows ARCH=i386      # 32-bit Windows (_mp_x86.dll)
make -j8 PLATFORM=macos ARCH=universal   # Universal macOS x86_64+arm64 (_mac)
make -j8 pk3-all                         # All 15 modules + docs in PK3; loose servers too
make -j8 server-dist                     # build/overzealous-server-linux.tar.gz
```

`make pk3-all` builds all five deployment targets and packs **all 15 native
modules** (`qagame*`, `cgame*`, and `ui*`) for Linux x86_64/i386, Windows
x64/x86, and universal macOS into `build/overzealous-all.pk3`. The PK3 also
contains `pak/` assets, `README.md`, [INSTALL.txt](INSTALL.txt), security setup,
license/provenance notices, and a `SHA256SUMS` manifest. The three macOS modules
each contain Intel and Apple Silicon slices; temporary object files and
redundant thin builds are not release modules. `make pk3` includes the current
target's three modules and the same documentation/checksum manifest.

Server binaries inside the PK3 are distribution copies: **extract the matching
`qagame*` beside the PK3 before starting a server**. The build also stages all
five loose server modules in `build/overzealous/`. `make server-dist` bundles
`overzealous-all.pk3`, `qagame.mp.i386.so`, and `qagame.mp.x86_64.so` into
`build/overzealous-server-linux.tar.gz`.

`WITH_LUA=0` and `WITH_OMNIBOT=0` disable the respective adapter, e.g.
`make -j8 test WITH_LUA=0 WITH_OMNIBOT=0`. All `WITH_*` values must be
exactly `0` or `1`.
Omni-Bot support is an interface only; the separate bot library is not
included. **Only load trusted Lua scripts**: Lua has filesystem and engine
access and is not sandboxed. The Lua API has received targeted fixes, not a
complete security audit. Lua module allowlist hashes now cover all file bytes;
previously configured hashes for binary chunks containing NUL bytes may need
updating. SHA-1 allowlisting is not a substitute for trusted code.

The inherited NQ-key XP fallback can be compiled and tested separately:

```sh
make -j8 test WITH_AUTO_GUID=1  # experimental; off by default
make -j8 all WITH_AUTO_GUID=0   # restore the default output set
```

Use matching game and cgame builds if experimenting with this fallback. It
uses a weak, client-supplied, spoofable key, **not authentication**; do not
use it to grant privileges or treat it as proof of player identity. If its key
file cannot be opened for writing, no shared fallback key is sent. The engine
API does not report short writes to this client code. The unrelated upstream
`SYSTEM_CHECK` option is not enabled or supported by this Makefile.

Build options have separate object directories, but each `make all` copies the
chosen set into `build/overzealous/`; do not run different build variants in
parallel against that shared output directory.

To reproduce the optional server smoke tests, supply an ET: Legacy 2.86.2
Linux x86-64 dedicated-server executable and build the default Lua/Omni-Bot
module:

```sh
python3 tests/etlegacy_smoke.py /path/to/etlded.x86_64
python3 tests/etlegacy_smoke.py /path/to/etlded.x86_64 --timed
python3 tests/etlegacy_bot_smoke.py /path/to/etlded.x86_64
```

The scripts create and remove temporary fixtures with synthetic stand-ins and
bind a local UDP port. The first checks game/Lua startup, console commands,
gravity restoration and restart; `--timed` exercises the 30-second scheduler.
The second compiles a small **synthetic bot-protocol fixture**, not Omni-Bot,
and exercises server-side bot lifecycle, client-chat dispatch, spawn, mute,
custom-command reload, warnings and restart. No real clients join either
test. Their empty map and placeholder assets are **not playable** or release
media. Use `--show-log` to inspect output and `--port` to select a port.

### One bundle for every OS

Run `make -j8 all-dist` to compile all supported platforms and create
`build/overzealous-all-os.zip`. It contains `ozmod/overzealous-all.pk3` with
all 15 compiled server/client/UI modules and embedded documentation/checksums,
plus five loose server modules (Linux 32/64-bit, Windows 32/64-bit, and
universal macOS Intel/Apple Silicon), installation instructions,
security setup, license/provenance notices, and per-file SHA-256 checksums.
Engine executables and complete game/map media are not included. Read
`INSTALL.txt` before deployment; on a fresh server set `g_ownerGUID` and the
owner is granted automatically on first start.

## Part 2 — Install and deploy

For dedicated-server deployment (including LinuxGSM `etserver`, which runs the
32-bit `linux-i386` `etlded` binary by default, as well as 64-bit `etlded`),
note two ET / ET: Legacy engine rules:

1. **Dedicated servers never automatically extract `qagame` from `.pk3`
   archives.** Although the PK3 now includes every server module, `etlded`
   loads `qagame` directly from the mod directory on disk (`<fs_homepath>/<fs_game>/`
   or `<fs_basepath>/<fs_game>/`). Placing only `.pk3` files in the mod folder
   causes `Sys_LoadDll(.../qagame.mp.i386.so)... failed: cannot open shared object file`.
2. **Architecture must match the `etlded` binary.** A 32-bit `linux-i386`
   dedicated server requires `qagame.mp.i386.so`; a 64-bit `linux-x86_64`
   dedicated server requires `qagame.mp.x86_64.so`. Shipping both loose `.so`
   files alongside `overzealous-all.pk3` allows either server binary to load the
   mod, while clients on Linux (32/64-bit), Windows (32/64-bit), and macOS
   (Intel/Apple Silicon) extract their matching `cgame`/`ui` modules from
   `overzealous-all.pk3`.

### From the PK3

Copy `overzealous-all.pk3` into your `ozmod` directory. With the server stopped,
extract **only the matching server module** from the archive into that same
directory. For example, from inside `ozmod` on a Linux 32-bit server:

```sh
unzip -o overzealous-all.pk3 qagame.mp.i386.so
# Use qagame.mp.x86_64.so for a 64-bit Linux engine instead.
```

Windows server engines use `qagame_mp_x86.dll` or `qagame_mp_x64.dll`; macOS
uses `qagame_mac`. A ZIP utility can open `.pk3` files directly. Remote clients
normally do not need to extract server modules. Follow [INSTALL.txt](INSTALL.txt)
for the full platform table, checksum verification and required admin setup.
All 15 modules are also inside the PK3 when using the deployment bundles; the
bundles simply save server operators this manual extraction step.

### From the Linux server tarball

Example deployment into a mod folder (such as `overzealous` or `ozmod`;
`etmain` is rejected):

```sh
tar -xzf build/overzealous-server-linux.tar.gz -C /path/to/server/ozmod/
# Ensures ozmod/ contains:
#   overzealous-all.pk3
#   qagame.mp.i386.so
#   qagame.mp.x86_64.so
```

The game advertises `gamename=overzealous`, `mod_version=0.11` and
`GAME_VERSION` `Overzealous 0.11`; an NQ, Jaymod or Oz client is not a
matching Overzealous client. Respect the original engine/version checks and the license
conditions in `LEGAL`; do not bypass them to make incompatible clients load.

Do not distribute NQ pk3 contents or other assets without the necessary
consent. The upstream package checks still issue NQ media warnings; they are
not proof that all required or authorized assets are installed. Verify the
server logs, because an engine process can exit successfully after an error.

## Part 3 — What the mod adds

### Teammate adrenaline (experimental)

Both features are disabled by the inherited `g_medics` default of `65`. Bits
are combined with the server's existing settings; these numbers intentionally
**do not** match Jaymod/Oz because their bits conflict with NQ settings.

* `g_medics` bit `8192` enables `WP_ADRENALINE_SHARE` (Overzealous ID 63). An
  active level-4 medic also needs NQ's `g_adrenaline` medic bit `256`, the
  self-adrenaline weapon, and war mode off. The tool is an alternate to
  self-adrenaline and shares its needle pool and NQ charge timing. It applies
  NQ adrenaline to an eligible living teammate in syringe range; a miss or
  rejected target refunds a needle consumed by movement. Matching Overzealous
  game/cgame builds are required, including when this feature is disabled:
  movement fire-event tagging also affects ordinary weapons. Bot behavior,
  packet-loss corrections, effects and real-client gameplay are unverified.
* `g_medics` bit `16384` enables `/adrenother`: a level-4 medic holding the
  revival syringe can apply NQ adrenaline to an eligible teammate, consuming
  syringe ammo and a full medic charge (subject to NQ insanity settings).
  This is a stricter adaptation, not Oz's full implementation.
* For example, preserving the default `65`, `g_medics 8257` enables only the
  shared tool; `g_medics 24641` enables both. Set `g_adrenaline 256` to enable
  NQ medic adrenaline for the shared tool, combining any other desired bits.
  These examples are for controlled experiments, not deployment guidance.
* `/knives` reports the caller's current NQ team-specific throwing-knife clip;
  it is unavailable while spectating, following or in limbo. It is not Oz's
  full throwing-knife implementation.

### Medic adrenaline and /kill rules

* `g_medics` bit `32768` (`MEDIC_NOADRENALINE`) removes adrenaline from medics
  even when `g_adrenaline` has the medic bit `256`: no needle at spawn or at
  First Aid level 4, no `/buy adrenaline`, no adrenaline pickups, and the
  shared syringe and `/adrenother` cannot inject a medic. Because the shared
  syringe uses the medic's own needles, it is disabled too. Other classes keep
  whatever `g_adrenaline` gives them. Example: `set g_medics 32833` (default
  65 + 32768).
* `g_slashKill` bit `256` (`SLASHKILL_NOCOMBAT`) stops everyone, including
  admins and bots, from using `/kill` during combat: for
  `g_slashKillCombatTime` seconds (default 5, range 1-300) after damaging an
  enemy player or being damaged by one. Every weapon counts because the check
  sits in the game's damage code, so this includes grenades, dynamite,
  landmines, **trip mines**, artillery, mortar, fire and poison. When a trip
  mine hurts an enemy, both the mine's owner and the victim count as in combat.
  Teammate, self and world damage do not count. The older bit `64` only
  blocks `/kill` for 3 seconds after *taking* damage.

### Engineer tripmines and landmine types

* Engineers carry a **laser tripmine** while `g_tripmines` is above 0
  (default `2` = mines each engineer may have placed at once; `0` turns
  tripmines off). Aim at a nearby wall or floor and fire to stick it there.
  After 4 seconds it arms and projects a laser up to 400 units straight out
  from the surface. **Everyone sees the laser** (spectators too): red for Axis
  mines, blue for Allied mines. An enemy who breaks the beam sets it off
  (300 damage, 300 radius). The owner and teammates can walk through it.
* Placing a tripmine uses engineer charge like a landmine. Enemy engineers
  defuse it with pliers (4 Explosives XP); the owner can pick it back up.
  Tripmines disappear when their owner leaves or changes team.
* Tripmine damage is combat for `g_slashKill 256`: the owner and the victim
  both count as in combat. It follows the landmine friendly-fire and
  complaint settings.
* **Landmine types:** with landmines selected, alt-fire (`+attack2`) cycles
  Standard -> Bouncing Betty -> Poison gas. `/minetype standard|betty|gas`
  picks one directly. The selected type is what the next landmine you plant
  becomes. Bouncing Betty and poison-gas mines use their own skins; poison-gas
  clouds are green.
* **Underwater landmines:** `g_weapons` bit 64 (`WPF_UNDERWATER_LANDMINES`,
  off by default) lets engineers arm and defuse landmines of every type that
  have sunk to the floor under water. The mine must rest on solid world
  ground; a mine still sinking cannot be armed. `surfaceparm landmine` is not
  needed there, and pliers work under water for landmines only (bit 4 still
  controls everything else).
* The mod uses ET:Legacy's 64-weapon limit again. The M97 is merged into the
  shotgun (it was the same gun).

### Switching weapons on and off

Two bit-field cvars switch every weapon from ET, No Quarter and Jaymod on or
off. A set bit takes that weapon out of the game: it is greyed out in the
limbo menu, never given at spawn or by `/give`, can't be picked up, and is
taken away from anyone holding it when the cvar changes mid-game.

* `g_weaponsOff` (default `0`): guns, one bit each: knives, pistols,
  akimbos, SMGs, StG44, BAR, Venom, MG42, Browning, Panzerfaust, Bazooka,
  flamethrower, both mortars, engineer and covert rifles, FG42, shotgun
  (= Jaymod M97) and Johnson. Scoped, deployed and silenced modes follow
  their base weapon.
* `g_weaponsOff2` (default `4096`): grenades, rifle grenades, dynamite, the
  three landmine types, satchel, tripmine, smoke and poison-gas grenades,
  **molotov**, airstrike, artillery, binoculars, all syringes, health and
  ammo packs, pliers, the kick and throwing knives.
* **Molotov** (Jaymod) is off by default (that is the 4096). Set
  `g_weaponsOff2 0` to turn it on: then alt-fire with grenades selected (or
  `/nadetype frag|molotov`) switches the grenade slot between frag and
  molotov. Both use the grenade ammo. The molotov burns for 8 seconds.
* Example: `set g_weaponsOff 98304` switches off the Panzerfaust (32768)
  and Bazooka (65536). If every primary weapon of a class is off, that class
  spawns with its pistol.

All values are in [docs/server-flags.md](docs/server-flags.md).

[docs/server-flags.md](docs/server-flags.md) lists every bit-flag setting
(g_medics, g_adrenaline, g_slashKill, g_friendlyFire, g_weapons, jp_insanity,
nq_War and the rest, plus the client ones) with all values. It is generated
from the headers by `python3 tools/flag_reference.py`.

[docs/cvars.md](docs/cvars.md) is the complete cvar index: all 663 cvars the
game, client and UI modules register, each with its default value, its
`CVAR_*` engine flags (archive, latch, serverinfo, read-only and so on) and a
one-line meaning. It is generated from the module cvar tables by
`python3 tools/cvar_reference.py`, so the defaults and flags cannot drift
from the code; add a meaning in `tools/manual_cvars.py` if one is missing
(the test suite fails if any cvar lacks one).

[docs/server-cvars.md](docs/server-cvars.md) is an ETPub-style reference that
lists only the server cvars, each with its type, a short description and its
default, in the format of the
[ETPub server documentation](https://etpub.org/docs_server_0.9.1.html#cvars).
It is generated by `python3 tools/server_cvars_doc.py`.

### Jaymod-style movement and death

Two gameplay pieces ported from Jaymod 2.2.0:

* **Double jump** ships enabled as `g_doubleJump 2` (Jaymod style): the
  second jump must come within a short window (850 ms) after your last
  jump and works on the way up or down, but never at arbitrary points
  mid-flight, so it cannot break long falls. `1` keeps the NQ
  double-tap style and `0` disables it; `g_doubleJumpHeight` scales the
  boost (default `1.4`, as in Jaymod).
* **Throwing knives** (already present, now checked against Jaymod):
  hold alt-fire to charge and release to throw; the knife inherits your
  movement momentum and respawns after Jaymod's 30-second recovery
  window.

### Goomba (landing on players)

Jumping on another player's head damages them, following ETPub's
documented behaviour (Jaymod carries the same `G_FallDamage` code).
Both cvars default to `0`, so goomba is off until a server opts in.

**`g_goomba` [integer]**

If set to a positive integer, players can damage each other by landing on
each other. The integer is a multiplier for how much damage the player
who was landed on receives; the falling player's own impact is reduced
to 20% of the damage they would have taken. Hopping up and down on
someone does small damage (5 × the multiplier).

Falling damage is one of 500, 50, 25, 15 or 10 depending on the length
of the fall, so with `g_goomba 5`, landing on a player from a fall that
would have damaged you 10 HP inflicts 50 HP on them and only 2 HP on
you. Set `g_goomba` to `0` to disable goomba. Default `0`.

**`g_goombaFlags` [integer]**

Bit flags controlling how `g_goomba` is handled (add the numbers):

| Flag | Effect |
| --- | --- |
| 1 | No goomba damage to teammates. |
| 2 | Short falls (hopping) do no damage. |
| 4 | Short falls (hopping) do no damage to teammates (not needed with 1 or 2). |
| 8 | The falling player receives no damage (otherwise 20% of the fall damage). |
| 16 | Insta-gib: real falls always do 500 HP; hops keep their small damage. |
| 32 | Falling corpses cause no damage. |

`g_goombaFlags 31` makes goomba work like ShrubET. Default `0`. See the
[bit-flag reference](docs/server-flags.md) for the generated table.

### Identity, admin authentication and detection

`g_requireAdminAuth` selects how an admin proves who they are, and the
default (`1`) is the low-friction one:

| Value | An admin needs | Trade |
| --- | --- | --- |
| `0` | nothing; legacy GUID-only | spoofable by design, migration only |
| `1` (default) | an `ozgrant` in the owner's console | no keys or typing; a **learned** GUID can be claimed |
| `2` | a privately provisioned key, proved with `/ozauth` | a copied GUID is not enough |

Mode 1 exists so that a server owner can grant the first admin with one console
line instead of a key ceremony. Mode 2 is the opt-in choice for a public server
with real admins; it needs the enrollment procedure in
[the identity document](docs/security-identity.md), which also has the privacy
notice and threat model. A covered GUID in mode 1 is trusted from its next
connect, so grant before an admin needs the flag rather than after.

* **One player database.** Everything the server keeps about a player is in
  `ozmod/players.sqlite3` (mode 600, read with native OS calls only, never
  offered for download): profile, aliases, XP, admin level, bans, mutes,
  history, notes, fingerprint consent, player reports, and the admin login
  keys, plus the server scope key. Old `server-scope.key`/`admin-<GUID>.key`
  files (also from `~/.overzealous-private`) and legacy XP save files are
  moved in automatically on first start. Only the copy of a login key an
  admin takes to their PC is ever written as a file.
* Owner console: `ozgrant <level> <name>`, `oz_security`, `oz_enroll <GUID>`,
  `oz_exportkey <GUID>`, `oz_revoke <GUID>`, `dbreports`.
* Client: nothing on the default mode. In mode 2, `/ozauth
  <verified-server-scope>` after the key is provisioned.
* Optional: `/ozfingerprint <verified-server-scope>` explicitly consents to
  reading a network MAC and sending/logging **only a server-scoped keyed hash**.
  No automatic collection; declining does not prevent play. `/ozfingerprint off`
  clears connection state, not already written server logs.
* `g_ozObserve 1` enables bounded, server-side command-clock anomaly evidence
  and authenticated-admin alerts. **Observe-only: no heuristic kicks/bans.**

MACs/fingerprints are spoofable correlation, **not authentication**. The new
challenge/response resists GUID-only impersonation and passive proof replay,
not active relay/MITM or key theft. This is not complete aimbot/wallhack
detection or a production-audited security product.

### The admin system

The shrubbot admin system has been extended with **fine-grained permission
flags** so individual privileges can be granted or denied independently of
the existing level hierarchy. Seven new `SBF_CAN_*` flags control whether
an admin of a given level may:

| Flag | Grants |
| --- | --- |
| `SBF_CAN_KICK` | Kick players |
| `SBF_CAN_MUTE` | Mute players |
| `SBF_CAN_WARN` | Issue warnings |
| `SBF_CAN_UNBAN` | Remove bans |
| `SBF_CAN_VIEW_USERINFO` | View detailed userinfo (GUID/IP) |
| `SBF_CAN_SETLEVEL` | Change player levels |
| `SBF_CAN_PUTTEAM` | Move players between teams |

The permission check is **deny-only**: a flag that is absent from an
admin's config does not restrict them (the default is allow). A flag
that is present denies the action. The server console is always permitted
regardless of flags. Existing `SBF_*` flags (`SBF_IMMUNITY`, `SBF_NOVOTE`,
etc.) are unchanged.

Two new console commands manage the engine IP-ban list:

* `/ban <name|client#> [reason]` — temporarily ban a player via
  `Svcmd_Ban_f`, creating a shrubbot temp-ban record with a reason.
* `/unban <ban#>` — remove a ban by its shrubbot ban number via
  `Svcmd_Unban_f`, expiring it immediately and writing the config.

`G_nm_firegod` accepts an optional duration argument:
`!firegod [slot-or-name] [duration|noclip]`. A positive integer in the
third argument sets a duration in seconds (clamped to 3600) for flaming
god mode; `noclip` (or no third argument) retains the legacy toggle.

### Bot callvotes

Two bot-related commands are available in the normal `!vote` list when
Omni-Bot support is compiled in (`WITH_OMNIBOT=1`):

| Command | Behavior |
| --- | --- |
| `!vote bots <on\|off>` | Toggles `omnibot_vote`; turning bots off clears the max-bot target and removes connected bots without unloading Omni-Bot. |
| `!vote difficulty <-1 or 0-100>` | Sets `g_botDifficulty` (default 50); `-1` randomizes difficulty per bot. |

Both are gated by permission cvars: `vote_allow_bots` and
`vote_allow_difficulty` (both default to `1`). Referees can always
use these commands regardless of the cvar. The bots vote controls presence,
not library loading: `omnibot_enable` is separate, and voting bots on does not
load the library or request a bot count.

The tyranny admin commands require `g_tyranny 1` and a `B` flag. `!botson`
takes no arguments, enables bot presence and loads Omni-Bot if needed.
`!botsoff` also takes no arguments; it disables presence and removes connected
bots without unloading the library. `!botsmaxbots <0-64>` sets the maximum target;
`!botsminbots <-1 or 0-64>` sets the minimum target (`-1` disables it); and
`!botsdifficulty <-1 or 0-100>` sets `g_botDifficulty` (`-1` randomizes
difficulty per bot). Max/min targets are saved in
`omnibot_maxbots` and `omnibot_minbots`. If bots are off or the library is not
loaded, the target is saved and applied when `!botson` enables/loads Omni-Bot.
`!botsoff` resets both targets, turns `omnibot_vote` off and removes connected
bots without unloading the library. Bot difficulty applies to
`client->sess.skill[SK_*]` levels used by the Omni-Bot interface.

### Selected commands

These use the existing NQ shrubbot dispatcher, level hierarchy and flags.
`g_shrubbot` defaults to `shrubbot.cfg` and must not be empty; a missing file
loads NQ's limited default levels. Configure the appropriate flags in the
shrubbot configuration. Destructive commands marked **tyranny** also require
`g_tyranny`; immutable and higher-level targets are protected in the new
mass actions. Permissions are case-sensitive.

| Command | Flag | Behavior |
| --- | --- | --- |
| `!putteam`, `!lol` | `p`, `x` | Aliases for NQ `!put` and `!nade`; `!lol` requires tyranny. |
| `!giba` | `Q` | Gib eligible players; tyranny. |
| `!flinga`, `!throwa`, `!launcha` | `L` | Mass NQ fling/throw/launch; tyranny. |
| `!panzerwar`, `!sniperwar`, `!riflewar` `[on\|off]` | `q` | Query or toggle the corresponding NQ `nq_War` bits. |
| `!spec <slot-or-name>` | `Q` | Follow an eligible player, subject to spectator locks. |
| `!crazygravity [on\|off]` | `q` | Warn after 25 seconds, choose gravity 0–1199 after 30, and restore the prior cvar string on off or shutdown. A new map can subsequently set its own gravity. |
| `!season <christmas\|easter\|halloween\|newyear\|off>` | `q` | Set a seasonal mode (also `season` or `!season` in the server console). Christmas: 35% higher jumps and cushioned landings; Easter: 20% faster movement and 30% higher jumps; Halloween: 35% lighter gravity and ghost landings; New Year: 25% more ammo per pickup and 25% harder hits. `off` restores normal gameplay and player/weapon/item appearances. Seasonal appearances also cover health and ammo packs (Easter decorates the pack family with eggs), stacked supply-cabinet boxes, landmine marker flags, the helmet pickup and the HUD helmet icon. Halloween gives every class its own face mask (skull, ghost, pumpkin, clown) and renders covert ops as a phantom of glowing eyes and pants; Christmas replaces helmets with a santa hat; Easter adds tall bunny ears above the helmet on players and on the HUD portrait. The HUD face portrait follows every season at a glance: seasonal face and helmet skins, the santa hat at Christmas, the bunny ears at Easter and the Halloween phantom look. |
| `!shake [slot-or-name] [seconds]` | `A` | Targeted camera shake, 1–60 seconds; tyranny. |
| `!spawn [slot-or-name\|all\|-1]` | `%` | Immediately reinforce eligible active-team players **already in limbo**; no argument means all. Tyranny. Not Oz's direct respawn. |
| `!splat <slot-or-name>`, `!splata` | `g`, `Q` | Apply splat damage to eligible player(s); tyranny. Splat bypasses spawn invulnerability, not god mode or noclip. |
| `!smite [slot-or-name]` | `U` | Apply NQ fire to eligible players; tyranny. |
| `!firegod [slot-or-name] [duration\|noclip]` | `e` | Toggle flaming god mode for a player: a new fire grants invulnerability for the burn duration, a repeat toggles it back to mortal damage. The optional third argument sets a duration in seconds (clamped to 3600) or `noclip` for the legacy toggle; tyranny. Adapted from Oz; NQ applies burn damage from its short timer, so it is not Oz's separate timer model. |
| `!news [map]` | `W` | Play an existing `sound/vo/<map>/news_<map>.wav`, with a 10-second cooldown and resource checks. |
| `!about`, `!status [-all]`, `!lsplayers`, `!spree`, `!tspree [count]` | `h`, `i`, `i`, `h`, `h` | Display selected mod, player, resource or current-streak information. |
| `!spreerecord` | `E` | NQ-derived map-local high watermark recorded on enemy kills during play; resets on map init. Warmup streaks may contribute to an NQ streak carried into play. |
| `!stats`, `!ftime` | `t`, `C` | NQ MP40/Thompson accuracy and server-local time. |
| `!chicken`, `!crybaby` | `W` | Play a specified Jaymod sound if separately installed and available; these assets are not bundled. |
| `!banlist`, `!baninfo`, `!levlist`, `!levinfo` | `B`, `B`, `s`, `s` | Display NQ ban/level records; `!baninfo` reveals GUID/IP only with the separate `f` flag. |
| `!userinfo`, `!userlist`, `!page`, `!seen` | `e`, `s`, `h`, `i` | SQLite-backed player/admin views when `g_playerDB=1`; `!page` remains the report pager. Legacy limited views when disabled. |
| `!warn <slot-or-name> <reason>`, `!dewarn <slot-or-name> [number]` | `R` | Warn, list, or remove reasons from a bounded, connection-local UI cache; warnings also enter private DB history when enabled. `/warnings` shows only the caller's cache. |
| `!report <slot-or-name> <reason>` | `h` | Write a report and notify eligible admins; see privacy notes below. |

`!spawn` uses NQ's reinforcement path, checks hierarchy and immutable targets,
works in warmup/countdown/waiting and ordinary play, and refuses paused or
unpausing matches, intermission, restart/transition states and playing LMS
rounds. It deliberately bypasses the reinforcement wave and `respawnTime`
waits, including the usual 800 ms death-animation delay; use it only when that
interruption is acceptable. The phase and timing checks have synthetic tests,
not real multiplayer or objective/map-script validation.

Warning history stores at most eight sanitized, 159-byte reasons per client.
Additional warnings are delivered but not saved. The cache resets on connect,
disconnect and map initialization; it has no Oz persistence, decay or
automatic punishment. **Warning text is not private:** `!warn` typed in
ordinary chat is normally broadcast, and `g_logAdmin` may retain command
arguments independently of the cache. Lua hooks, engine logs, demos, and other
plugins may also record them; restrict access and retention. The module's
admin-log formatting removes control characters to keep one line per entry,
but does not redact warning text or protect other logs.

`!userlist` filters only by `-name` and `-level`; `!seen` covers visible NQ
admin records and up to 128 recent disconnects on this map, not every player.
It holds a GUID, sanitized name and disconnect time in memory until eviction
or map reset. GUIDs are spoofable lookup keys, not authentication. `!page`
rebuilds a live report and rechecks permissions, retaining a normalized name
filter in memory until replaced, disconnect or map init. Treat these filters
and NQ records as potentially identifying information.

`!report` can also be sent directly as a client console command. For names
containing spaces, use a slot number. It accepts at most three reports per map
connection. With `g_playerDB 1` (default) reports are stored in the player
database (read them with `dbreports` in the server console); with
`g_playerDB 0` they go to `g_ReportFile` (default `reports.log`). Set
`g_ReportFile` to an empty string to disable reports.
`g_viewreport_level` defaults to `5`: connected admins must have a positive
level and meet the threshold to receive a notification. Reports contain
names, GUIDs and reasons; restrict access to and retention of that data.

**Privacy limitation:** Overzealous intercepts report commands before its own chat,
admin log and Lua client-command hook. ET: Legacy can log or record the raw
client command in engine debug logs or server-side demos *before* the game
module receives it, and other plugins or proxies may also retain it. This is
not end-to-end private messaging; protect those logs and recordings as well.

### Shrubbot configuration compatibility

Treat the shrubbot file as **privileged server configuration**. Custom
`[command]` templates execute through the server console; their configured
commands do not undergo nested users' permission checks. Only trusted
operators should be able to edit the file or trigger a reload.

The loader stages a new snapshot and keeps the previous in-memory levels,
admins, bans, mutes and commands if reading or parsing fails. A missing file
on a fresh install loads NQ's limited defaults; an invalid file with no prior
snapshot does not. The file limit is 32 MiB, fields must fit their target
buffers, integers must be valid 32-bit values and a command's `levels` list
may contain at most 32 nonnegative numbers. Unknown fields/sections,
unterminated quotes or block comments, oversized tokens and embedded NULs are
rejected rather than partially loaded. Ignored `nq_noq` sections do not
modify the preceding record. A zero-filled short read is detected, but the
engine read API does not report an actual byte count, so not every read
failure can be detected. Review old configs and back them up before migration.

The inherited writer is still **not an atomic, checked disk transaction**:
I/O failures or interruption can damage the on-disk file. Back it up. To
prevent values becoming config syntax, written names and other data fields
are quoted; control bytes and backslashes become spaces and double quotes
become apostrophes. Trusted `exec` templates preserve paired quotes, but the
writer refuses to open the file if a template has unbalanced quotes, control
bytes or a trailing backslash; watch the server console for that error.

Custom `[1]`–`[9]` arguments and enabled `g_shortcuts` substitutions are
bounded and checked before being appended to a trusted template. Unsafe
separators, quotes, controls, backslashes, comment boundaries, malformed or
overlong UTF-8, unquoted substituted spaces and oversized expansions are
rejected. Configured semicolon-separated commands are still allowed; these
checks do not make an untrusted template safe. ET: Legacy may sanitize a
client's semicolons before this module sees the command. `COM_ParseExt` also
now treats high bytes as token bytes, discards oversized tokens and rejects
unterminated quoted strings/comments in all three modules. This changes
compatibility beyond shrubbot and has not been validated against every asset.

NQ mute records are restored by nonempty GUID rather than historical display
name, including after a rename. A successful reload clears an absent/expired
purely shrub-owned mute; other or combined mute sources are retained
conservatively because NQ has only one timer. GUIDs remain spoofable lookup
keys, not authentication, and these inherited mute records are separate from
the connection-local warning cache described above.

NQ XP save remains disabled by default (`g_XPSave 0`). For experiments with
it, configure an existing writable `g_XPSaveDirectory`; normal saves reject
unsafe GUID filename components. A server using the optional NQ-key fallback
also needs the corresponding directory with the `_nq` suffix. Back up XP
files before testing or migrating; the inherited binary save format is
platform-dependent. With `g_playerDB 1`, saved XP lives in the player database
and existing XP files in `g_XPSaveDirectory` are imported once at startup.

### The generated settings guide

A fresh server writes `overzealous-server.cfg` into the mod folder the first
time it starts, and never touches it again. The top of the file explains the
settings a new owner is most likely to change; below that it lists every other
server cvar with its compiled-in default, each commented out, so nothing
changes until you uncomment a line.

That list is generated, not hand-written. `src/game/g_defaults_cfg.h` is built
from `gameCvarTable[]` in `src/game/g_main.c` by
`python3 tools/gen_defaults_cfg.py` (`--check` verifies it is current), and a
test fails if the two drift apart.

Every registered cvar is listed, in sections that say what can actually be set:

| Section | Form | Meaning |
| --- | --- | --- |
| settings | `//set name value` | writable, default shown |
| read-only | `// name` | the module owns it; a `set` has no effect |
| transient | `// name` | dropped at the next map change |
| identity/text | `// name` | MOTD and hostname: set them in the startup config |
| engine | `// name` | read before the module loads, or written by it |
| match state | `// name` | written by the server while it runs |

Entries that only display a name carry no value, so they cannot be mistaken for
something to paste. `server_motd0` sits in the identity section: its default is
`^dNo Quarter`, and `^d` is read as a colour escape, so the text would be drawn
in an unexpected colour.

## Part 4 — Reference

### The manual (PDF)

[docs/Overzealous-Manual.pdf](docs/Overzealous-Manual.pdf) collects everything
in one document: an operator guide (docs/manual/operator-guide.md), this README,
INSTALL.txt, the docs/ files, legal/provenance notes, the change log, and
reference tables generated from the source (every shrubbot command and flag,
every bit-flag setting, vote, client/console command, Lua function, weapon and cvar). Rebuild it after
changes with `python3 tools/make_manual.py` (needs `pip install reportlab`); the
layout and colour scheme are defined there, so the styling survives a rebuild.

### Test and release checklist

The suite exercises selected syscall marshalling and layouts, 64-player team
packet limits, parser boundaries in all three modules, full-capacity shrubbot
lists and reload failures, custom templates, mute restoration, reports,
command permissions, warning lifecycle, gravity, death-handler paths, UI
bounds, Lua, XP paths and optional key packets. It also exercises shared
adrenaline and weapon prediction/event paths with fake engine callbacks, the
actual `!firegod` toggle (including the duration argument) and the actual
ban-creation handlers (duration saturation, GUID length, IPv4 validation,
temporary-ban duration and host/bot/hierarchy rejection). The populated
warning/seen map-init test deliberately interrupts the initializer after its
entry resets; it is not a completed map load. The optional engine fixtures
complete a restart using unplayable stand-ins and synthetic bots, and
exercise actual mute/unmute records across a reload. The build matrix runs
all four Lua/Omni-Bot combinations. These are **not** end-to-end
multiplayer tests.

To regenerate [the inventory](docs/import-inventory.md), acquire clean Git
checkouts at the revisions in [PROVENANCE.md](PROVENANCE.md) as
`.arena/upstreams/noquarter`, `.arena/upstreams/etoz` and
`.arena/upstreams/jaymod`, then run `python3 tools/import_inventory.py`.
The scanner verifies the checked-out revisions and reports name/ID differences
only; conditional or dynamically registered surfaces may be missed.

Before a release: finish remaining feature work, review inherited
code and Lua for security, validate real compatible assets and actual clients,
run gameplay/download/demo tests, resolve all licensing and provenance issues,
retain required notices, make source available and notify the relevant
licensors as required. See [LEGAL](LEGAL) and [PROVENANCE.md](PROVENANCE.md).
