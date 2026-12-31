# Operator guide

This part tells a server owner how to install, run and manage Overzealous. The
rest of the manual has the full reference. The repository's README, INSTALL.txt
and docs/ files are reproduced in Part II, and Part III lists every command,
vote, cvar, weapon and Lua function, extracted from the source code.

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

Earlier releases are listed in [release-history.md](release-history.md). The dated
list of every change is in [CHANGES](../../CHANGES).

## 1. What Overzealous is

Overzealous is an **experimental** Enemy Territory mod for ET: Legacy servers.
Its base is No Quarter (NQ). It adds selected Jaymod- and Oz-inspired admin
commands, a unified SQLite player/admin database, credential-based admin login,
an optional consent-based device fingerprint, and an observe-only timing
detector. It is not a complete merge of No Quarter, Jaymod and Oz, and it is not
an official release of any of them.

Main features:

* **No Quarter gameplay**: classes, skills and XP, the NQ weapon set, and NQ's
  game types, including map voting (`g_gametype 6`).
* **Weapons**: the NQ weapon set in ET:Legacy's 64 networked weapon slots,
  plus Jaymod-sourced additions: the covert ops
  poison-gas grenade, the adrenaline-share syringe, and Bouncing Betty and
  poison-gas landmine types (alt-fire with landmines or `/minetype`), which
  `g_weapons` bit 64 lets engineers arm on the ground under water. The M97
  is merged into the shotgun; the molotov is a mode of the grenade slot (off
  by default); the map mortar is an entity-only ID. Every weapon can be
  switched off with `g_weaponsOff`/`g_weaponsOff2`.
* **Admin system**: the shrubbot command set (104 commands, listed in Part
  III), level/flag permissions, seven fine-grained deny flags, and Jaymod-style
  user and level management.
* **Player database**: profiles, levels, admins, bans, mutes, custom commands,
  persistent XP and bounded history, kept in a private (mode 600) SQLite file
  in the mod folder, never in a PK3 or a download.
* **Security**: the owner grants admin with one console command
  (`ozgrant <level> <name>`); the player needs no key and types nothing. The
  optional strict mode (`g_requireAdminAuth 2`) goes back to private 256-bit
  login keys for owners who need a secret that a copied GUID cannot forge.
* **Detection**: an observe-only command-clock anomaly detector
  (`g_ozObserve`). It alerts authenticated admins and never kicks or bans on
  its own.
* **Experimental medic tools**: the shared adrenaline syringe and `/adrenother`
  (`g_medics` bits 8192 and 16384). Bit 32768 removes adrenaline from medics.
* **No /kill during combat**: `g_slashKill` bit 256, for everyone, including
  landmine and other explosive damage.
* **Bots**: Omni-Bot support with `bots` and `difficulty` votes, when built
  with `WITH_OMNIBOT=1`.
* **Lua**: the ET/NQ Lua API (`lua_modules`). Part III lists its functions and
  callbacks.
* **Platforms**: Linux i386/x86_64, Windows x86/x64 and universal macOS
  modules, all shipped in one PK3. Only the Linux builds have been run;
  Windows and macOS are cross-compiled but untested.

## 2. Quick start: a fresh server

You need an ET: Legacy dedicated server with the retail `etmain` data. Most
LinuxGSM installs use the 32-bit engine, so they load `qagame.mp.i386.so`.

1. Stop the server.
2. Make a mod folder called `ozmod` next to `etmain`, and extract
   `overzealous-server-linux.tar.gz` into it. You should end up with
   `ozmod/overzealous-all.pk3`, `ozmod/qagame.mp.i386.so` and
   `ozmod/qagame.mp.x86_64.so`.
3. Add these lines to the config your server starts with:

```
set fs_game ozmod
set g_ownerGUID "<your 32-hex ET GUID>"
```

   To find your GUID, type `cl_guid` in your game console. `fs_game` can also go
   on the command line as `+set fs_game ozmod`.
4. Start the server and read the log. On first start it creates:

| Path | Purpose |
| --- | --- |
| `ozmod/players.sqlite3` | The one player database: every player's profile, XP, level, bans, mutes, history and reports, all admin login keys and the server scope key. Starts with level 0 Player, level 5 Owner and your owner login key. Mode 600. |
| `ozmod/admin-<scope>-<GUID>.key` | A copy of your login key to take to your PC. The server never reads it. Mode 600. |
| `ozmod/oz_weapons.cfg` | Weapon-limit template. No limits are set. |
| `ozmod/overzealous-server.cfg` | Settings guide: the important settings explained, then every server cvar the module registers, all commented out. Writable ones show their default; read-only and internal ones are listed by name only. Not executed automatically. |
| `ozmod/default_pub.cfg` | Empty template run by the `pub` vote. |
| `ozmod/default_comp.cfg` | Empty template run by the `comp` vote. |
| `ozmod/mapvoteinfo.txt` | Map-vote history (`g_gametype 6`). |

Everything stays in the mod folder: the database is written next to `qagame`,
and LinuxGSM's `+set fs_homepath` makes the engine write configs and logs
there too. The log line `OZ security: login keys, the server scope and all
player data are in the player database ...` shows the file. If the engine's
`fs_homepath` points elsewhere, the log says so and how to fix it.

5. You are the Owner already: `g_ownerGUID` assigned level 5 on first start.
   Nothing to copy, nothing to type. Join the server and `!admintest` should
   show level 5 (Owner).

6. To make anyone else an admin, with them connected, run this in the
   **server** console:

   ```
   ozgrant 3 SomePlayerName
   ```

   The level is the number from `levlist` (5 is Owner, 3 is a normal admin
   level). That player is trusted from their next connect and never needs a
   key or a `/ozauth` command.

   **What this protects against, and what it does not.**

   * The grant is tied to the ET GUID the player connected with. ET GUIDs are
     self-declared by the game client.
   * Anyone who learns a granted GUID and puts it in their own config is
     treated as that admin.
   * This is a deliberate trade for simplicity.
   * If you need a secret that a copied GUID cannot forge, set
     `g_requireAdminAuth 2` and use login keys (`oz_enroll`, `/ozauth`). The key
     flow is unchanged and is described under *Strict mode* below.

None of these files is ever overwritten. `g_ownerGUID` only acts while no
player holds the top level. It never demotes anyone, never adds a second
owner and never replaces an existing key. Every action is written to the log.

### Client side: what each player does

The server sends the mod to players, so no one installs it by hand. This needs
`sv_pure 1` and downloads allowed on the server (the 2026-12-05 row of the
table in section 3 explains why). After that, a player's only steps depend on their admin level.

* **Everyone:** connect. The client downloads `overzealous-all.pk3` when the
  server offers it.
* **Find your GUID:** type `cl_guid` in the game console. You need it for an
  admin grant or a login key.
* **Strict mode only:** put your login key file, `admin-<scope>-<GUID>.key`,
  unrenamed, in your game's `ozmod` folder. Type `/ozauth <scope>` each time
  you connect. Section 4 covers how the key is made. The client moves an old
  key from `~/.overzealous-private` itself, as the 2026-12-06 row in section 3
  describes.
* **Default mode:** nothing else. Once an admin has granted your level, you are
  trusted from your next connect.

## 3. Upgrading an existing server

Follow these steps for any upgrade:

1. Stop the server. Back up `ozmod/` (it holds the keys and the database) and
   your configs.
2. Replace `overzealous-all.pk3`, and replace the qagame file that matches the
   engine's architecture. The server does not load qagame from inside the PK3.
3. Start the server and check the log for these lines:
   * `OZ security:` (credential store)
   * `PlayerDB:` (database)
   * `Overzealous:` (first-start files)
4. If you still have a `shrubbot.cfg` and the database is empty, the first
   start imports it automatically. Back up the file first. `nq_noq` must be 0.

Some builds changed files or numbers you must act on. Read the table for the
builds you are moving across. Dates are build dates.

| Build date | What changed | What you do |
| --- | --- | --- |
| 2026-12-07 | All player data is in one database. On the first start, `server-scope.key` and every `admin-<GUID>.key` move into `players.sqlite3` and the files are deleted. A file whose key differs from the stored one is left and reported. Legacy XP save files are imported once. New `!report` reports go into the database (`dbreports`) instead of `reports.log`. | Nothing, usually. The scope does not change, so admin keys keep working. Old databases are backed up before the upgrade. |
| 2026-12-06 | The keys and the database stay in `ozmod/`. On the first start, `server-scope.key`, `players.sqlite3` and the `admin-*.key` files move out of the old `~/.overzealous-private` folder into `ozmod/`. The old folder is deleted when empty. Nothing in `ozmod/` is overwritten; the log lists what moved and what was left. | Players move their own `admin-<scope>-<GUID>.key` from `~/.overzealous-private` (Windows: `%LOCALAPPDATA%\Overzealous-private`) into their game's `ozmod` folder. The new client moves it itself the first time they type `/ozauth`. |
| 2026-12-05 | The weapon numbering changes. Server and clients must use the same PK3. | Keep `sv_pure 1` and allow downloads, so players get the new `overzealous-all.pk3` automatically. Delete older Overzealous PK3s from the server. Saved `oz_weapons.cfg` limits are by name and keep working. |

Players need no separate upgrade. Their copy of the new PK3 and any key move
are covered in *Client side: what each player does* (section 2).

New cvars keep the old game unless you set them:

* `g_weaponsOff 0`
* `g_weaponsOff2 4096` (only the molotov is off)

Add them to your server config to make the choice explicit.

## 4. Managing admins

Levels and flags live in the database. The shrubbot level/flag model is
unchanged: each level has a flag string, and each command needs one flag
character (listed in Part III).

| Task | How |
| --- | --- |
| Show the server scope | Console: `oz_security` |
| Create a login key for a GUID | Console: `oz_enroll <GUID>` (stored in the database; writes a copy for the admin) |
| Write another copy of a stored key | Console: `oz_exportkey <GUID>` |
| Revoke a login key | Console: `oz_revoke <GUID>` |
| Read player reports | Console: `dbreports` |
| Give a player a level | Console: `ozgrant <level> <name or slot>` (no key needed), or `!setlevel <name> <level>` from an admin |
| List levels / show one level | `!levlist`, `!levinfo <level>` |
| Add, edit or delete a level | Console only: `levadd`, `levedit`, `levdelete` |
| Look up profiles | `!userlist`, `!seen <name>`, `!userinfo <target>`, `!userhistory <target>` |
| Check a suspect for evading a ban | Console: `ozban <name\|slot#\|GUID>` (see *Stopping ban evasion*) |
| Database status and backup | Console: `dbstatus`, `dbbackup` |

Steps to add a new admin (default mode):

1. Have them connect to the server once.
2. In the **server** console: `ozgrant 3 TheirName`.
3. Done. They are trusted from their next connect; no key, no `/ozauth`.

`ozgrant` is console-only on purpose: a player must not be able to promote
themselves or anyone else through chat.

### Strict mode

The default trusts whichever ET GUID holds a granted level. ET GUIDs are
self-declared by the client, so this is only as secret as the GUID is. Set

```
set g_requireAdminAuth 2
```

to require a private login key instead. Then the flow is:

1. Confirm who the person is and what their real GUID is.
2. Give the GUID a level with `!setlevel` or `useredit`.
3. Run `oz_enroll <GUID>` in the server console.
4. Send them the copy `ozmod/admin-<scope>-<GUID>.key` privately, together
   with the scope, then delete the copy from the server.
5. They put it, unrenamed, in their game's `ozmod` folder (see *Client side*
   in section 2) and type
   `/ozauth <scope>` each time they connect.

In strict mode an admin who has not proved a key keeps only level-0 rights.
Do not set `g_requireAdminAuth 0`: it trusts every player's claimed GUID
without even checking that a grant exists.

**Fine-grained deny flags.** If one of these characters is in a level's flag
string, that level is denied the action. Leaving the character out does not
restrict anything.

| Flag | Denies |
| --- | --- |
| \| | kick |
| } | mute |
| ~ | warn |
| { | unban |
| $ | viewing userinfo (GUID and IP) |
| & | setlevel |
| ^ | putting players on a team |

## 5. Everyday operation

### Maps and map voting

* **Map voting.** `g_gametype 6` follows the Jaymod 3.x ballot and keeps the
  history in `mapvoteinfo.txt`.
* **Excluded maps.** `g_excludedMaps` (a `:bsp:` list) removes maps from the pool.
* **Map choice.** `g_maxMapsVotedFor` controls how many maps are offered.
  * `0` offers every non-excluded map, the one just played included. It makes
    `g_minMapAge` irrelevant.
  * Any other value offers that many maps, and hides maps played in the last
    `g_minMapAge` maps.
* **`g_mapVoteFlags`** defaults to `20`. Its bits:

  | Bit | Effect |
  | ---: | --- |
  | 1 | Breaks ties towards the map played least recently. |
  | 2 | Waits for READY humans. READY counts humans, spectators included, and ignores bots. |
  | 4 | Allows ranked multi-votes (the client numbers each pick 3, 2, 1). |
  | 8 | Keeps the file order instead of shuffling. |
  | 16 | Starts a map vote when `nextmap` fires. |

* With no votes, the intermission runs `vstr nextmap`.

### Votes, settings and templates

* **Votes.** Every vote has a `vote_allow_<name>` cvar (Part III).
  `vote_limit` sets the per-player limit. `vote_percent` sets the pass percentage.
* **Pub and comp.** The `pub` and `comp` votes run `default_pub.cfg` and
  `default_comp.cfg`. Put the settings you want in these files.
* **Weapon limits.** Edit `oz_weapons.cfg`. The template comments explain the syntax.
* **Country flags.** GeoIP.dat is not shipped. Keep `g_countryflags 0` unless
  you supply the file yourself.

### Bots

* Set `omnibot_enable 1` and `omnibot_path` for the separate Omni-Bot library.
* The `bots` vote changes `omnibot_vote`, the bot-presence policy.
  `vote_allow_bots` decides whether players can call it.
* Voting bots on does not load the library or set a target count.
* Admins use these commands. All five require `g_tyranny 1` and a `B` flag.

  | Command | What it does |
  | --- | --- |
  | `!botson` | Turns bot presence on (no arguments). |
  | `!botsoff` | Turns bot presence off, clears both targets and removes bots. The library stays loaded (no arguments). |
  | `!botsmaxbots <0-64>` | Sets the maximum bot target. |
  | `!botsminbots <-1 or 0-64>` | Sets the minimum target. `-1` disables it. |
  | `!botsdifficulty <-1 or 0-100>` | Sets skill. `-1` randomises it per bot. |

### Admin actions and reports

* **Tyranny commands** (gib, slap, fling and others) need `g_tyranny 1`.
* **Cheat commands** also need cheats enabled.
* Immutable (`!`) players and higher-level players cannot be targeted.
* **Reports.** Players use `!report <player> <reason>`.
  * Reports are stored in the player database. Read them with `dbreports` in
    the server console.
  * Admins at or above `g_viewreport_level` are notified in game.
  * With `g_playerDB 0`, reports go to `g_ReportFile`. Setting
    `g_ReportFile ""` turns reports off.

### Finding and tuning settings

* **Finding a cvar.** Part III lists every cvar that the game, client and UI
  modules register. Each has its default, its engine flags (`archive`,
  `latch`, `serverinfo`, `read-only` and so on) and a one-line meaning. The same
  list is in `docs/cvars.md`.
  * `latch`: a change takes effect only after the next map.
  * `read-only`: the engine refuses `/set`. Only the code changes the value.
* **Bit-flag settings.** Many cvars are bit fields. Add the numbers of the
  options you want. Part III, *Bit-flag settings*, lists every one with its
  values. The same list is in `docs/server-flags.md`. Two common examples:
  * `set g_medics 32833`: the default 65 plus 32768, so medics have no adrenaline.
  * `set g_slashKill 256`: nobody can `/kill` for `g_slashKillCombatTime`
    seconds (default 5) after dealing or taking enemy damage. This includes
    landmines and other explosives.
* **Landmine types.** Players switch landmine type (standard, Bouncing Betty or
  poison gas) with alt-fire while holding landmines, or with `/minetype`. Betty
  and poison-gas mines have their own skins. Poison-gas clouds are green.

### End-of-map awards

`g_endAwards` is another bit field, one bit per award. The default `67108863`
keeps all 26 awards, so an unmodified server behaves as before. Run
`nqadmin g_endAwards` to list them. *Bit-flag settings* has the numbers.

The usual reason to change it is the five stunt awards. They only ever go to
the worst performer: Panzernoob, Darwin, Isaac Newton, No Friends and Artillery
Spammer. Together they add up to 32505856. So `set g_endAwards 34603007` keeps
everything else and stops rewarding the worst players.

Award positions are fixed. A switched-off award shows as nobody, not as a
missing line, so the other awards keep their names.

### Help and weapons

* **`!help`** shows a contents page, not the whole command list at once. The
  old single message was long enough that the engine rejected it.
  * `!help <page>` or `!help <topic>` jumps to a page. The topics are `admin`, `fun`, `info` and `votes`.
  * `!help next` and `!help prev` step through the pages.
  * `!help <command>` still prints one command's syntax and required flag.
* **Switching weapons off.** `g_weaponsOff` covers guns. `g_weaponsOff2` covers
  grenades, explosives and tools. Each has one bit per weapon, covering every
  ET, No Quarter and Jaymod weapon. Add the numbers of the weapons you want gone.
  * Example: `set g_weaponsOff 98304` removes the Panzerfaust and the Bazooka.
  * The change works live.
  * The Jaymod molotov is off by default (`g_weaponsOff2 4096`). Set
    `g_weaponsOff2 0` to give every grenade slot a molotov mode. Alt-fire, or
    `/nadetype`, then switches it.
  * Switching off pliers, dynamite or the revive syringe can make objectives or
    revives impossible.

## 6. Running several servers on one machine

Give each server instance its own mod folder (its own LinuxGSM instance
directory); then each has its own keys and database automatically. If several
instances really share one `ozmod` folder, set the environment variable
`OZ_SECURITY_PROFILE=<name>` before starting each one: its files are then
named `<name>.players.sqlite3` and so on. Instances
that share files also share one database and one scope.

## 7. Troubleshooting

| Symptom in the log | Cause and fix |
| --- | --- |
| `the mod folder ... was writable by everyone (mode 777); removed that permission (now 775)` | Information only: the server fixed the folder itself (builds from 2026-12-08). Older builds refused to start the database instead; run `chmod o-w ozmod` for them. |
| `mod folder ... must not be writable by everyone, and removing that failed` | The automatic fix failed (for example a read-only file system). Run `chmod o-w ozmod` yourself. |
| `...is owned by uid 0 but the server runs as uid 1000` | The folder or file was created as root. Run `chown -R <server user> ozmod`. |
| `... has mode 644; it must be 600` | A key or the database was copied with loose permissions. Run `chmod 600 ozmod/*.key ozmod/*.sqlite3`. |
| `... left in ~/.overzealous-private because the mod folder already has a file with that name` | Both folders had the file. Keep the right one in `ozmod/`, then delete the old folder. |
| `the engine writes this mod's config ... files to ...` | `fs_homepath` is not the server folder. Add `+set fs_homepath <server folder>` to the start parameters (LinuxGSM does this by default). |
| `EOVERFLOW` / `Value too large` on 32-bit Linux | Builds before 2026-12-04 had this bug. Upgrade the qagame module. |
| Crash at map load mentioning `anim_mt_revive` | The NQ animation tokens were missing in builds before 2026-12-04. Upgrade. |
| `PlayerDB: ... uninitialized`, players refused | The automatic import failed. Fix `shrubbot.cfg`, or set `g_playerDBAutoInit 0` and run `dbinit`, then restart. |
| Admin has no rights after joining | Default mode: they have no level yet — run `ozgrant <level> <name>` in the console. Strict mode: they have not run `/ozauth <scope>`, or the key file name is wrong. Check `oz_security`. |
| `PlayerDB: admin-<GUID>.key was left in the mod folder: the database already holds a different ...` | Two different keys for one admin. The database key is used. Delete the file, or `oz_revoke` and re-enroll if the file is the right one. |
| `admin key copies still in ...` | Copies made for admins are still on the server. Delete them once each admin has theirs. |
| `/ozauth` is rate-limited | Wait 5 seconds and try again. |
| The server does not load the mod | The qagame file is missing next to the PK3, or it is for the wrong architecture (i386 or x86_64). |
| Old behaviour after an upgrade | An older Overzealous PK3 is still in the search path. Remove it. |
| Players see wrong weapon models or icons, or predict wrongly (client steps are in section 2) | The client still has an Overzealous PK3 from before 2026-12-05. Make sure downloads are on and the old PK3 is gone from the server. |
| A class spawns with only a pistol | All its primary weapons are switched off in `g_weaponsOff`. Clear the bits for at least one of them. |
| "... is switched off" when choosing a weapon | That weapon's bit is set in `g_weaponsOff`/`g_weaponsOff2` (Part III, *Switching weapons on and off*). |
| Grenades come out as molotovs | The player picked molotov (alt-fire with grenades or `/nadetype frag`), or the team's frag grenade is switched off while molotovs are on. |
| Engineers can't build, repair or defuse | `g_weaponsOff2` contains 4194304 (pliers). |

## 8. Backups and privacy

* Back up `ozmod/players.sqlite3` (or use `dbbackup` for a consistent copy):
  it holds all player data **and every admin login key and the scope**.
  Anyone with a copy can log in as any admin, so keep backups as private as
  the live file.
* Keys and the database are mode 600 and owned by the server user. ET: Legacy
  only offers `.pk3` files for download, so players cannot fetch them. If a
  web server mirrors `ozmod/` for fast downloads (`sv_wwwBaseURL`), run it as
  a different user (it then cannot read mode-600 files) or exclude `*.key` and
  `*.sqlite3*`. Never put `.key` files in a PK3, Git or chat.

### What is recorded about a player

Every player is recorded in the database, not just those who opt in. The
`events` table keeps a bounded history and the `addresses`/`macs` tables keep
identity history:

| Data | Where | Default |
| --- | --- | --- |
| ET GUID, name and every name they used | `players`, `aliases` | always |
| First/last seen, visits, play time, kills, deaths, damage | `players` | always |
| **Every IP address**, with first/last seen and a count | `addresses` | on (`g_playerDBStoreIP 1`) |
| **A device hash per machine**, with first/last seen and a count | `macs` | on (`g_ozDeviceRecord 1`) |
| A GUID seen before its handshake completed | `idle_ips` | on |

The device hash is an HMAC of the first non-loopback network adapter's MAC
address, keyed with a per-server secret and scoped to this server. Two
consequences you should know before enabling it (it is on by default):

* It is **not the raw MAC**. The same player on the same machine produces a
  different hash on a different server, so it cannot be used to follow
  someone around the internet. Two of your own servers will not match either.
* It identifies a **machine**, not a person. A laptop that docks to Ethernet
  looks like a second device, and MAC randomisation on Wi-Fi defeats it
  entirely. Treat it as a hint for spotting ban evasion, never as proof.

Turn the address history off with `set g_playerDBStoreIP 0` and the device
hash off with `set g_ozDeviceRecord 0`; both take effect on the next restart
because the columns are latched at startup. `/ozfingerprint off` still clears
an existing hash for that player.

If your players are in a jurisdiction with data-protection rules, you are the
controller of this data: it is personal data, it stays in a mode-600 file on
your server, and it is never uploaded anywhere by the mod.

### Stopping ban evasion

The short version: **the address is handled for free, the machine is evidence
only, and neither is proof.** Evasion defence is a spectrum, and it is worth
knowing exactly where this build sits on it.

**What already works.** `!ban <name>` records the player's IP in the ban. If
they come back on a new GUID from the same address, `ban_check` refuses them
because the address matches. That happens with no extra configuration and no
new command. So a lazy evader who just changes their GUID is already stopped.

**The gap.** Changing address is easy: a phone hotspot, a VPN, or a new
DHCP lease defeats an IP ban. After that nothing in an address-based ban
applies. This is what the device hash is for.

**How to use it.** With the suspect online, run this in the **server** console:

```
ozban SomePlayerName
```

It prints the sanctions that share this connection's address or machine, and
it bans nobody. You get something like:

```
PlayerDB: ban evidence. This is information, not a verdict; the console decides.
PlayerDB:   this GUID 3434... (Player0), first seen ..., last seen ...
PlayerDB:   machine 0123456789ab... belongs to both this GUID and
            Player0 (1212...), who is banned
PlayerDB: to ban anyway: `ban <name>`; to also ban this address: `banip <ip> ...`
```

Then you decide. Two choices matter:

* **Same address, different name.** Very often a sibling, a housemate, or a
  shared connection. Look at whether the play patterns match before banning:
  `!userhistory` shows both.
* **Same machine hash.** Stronger, because it is per-adapter and scoped to
  your server. But MAC randomisation on Wi-Fi, a reinstall, or a new NIC all
  produce a new hash, and a shared PC produces one hash for two people.

**Why this is a report instead of an automatic ban.** A household PC that two
players share would otherwise get both of them banned the moment one cheats.
Blind, automatic hardware bans are how servers lose innocent players. The
information is there, correlated and ready; the judgement stays with you.

**If you want it automatic anyway**, the pieces are there to build on: the
`ban_evidence` table holds a snapshot of the banned GUID, the address and up
to eight machine hashes taken at the moment of the ban, and the `macs` table
holds the live history. A future cvar could refuse a connect whose hash is in
`ban_evidence`; it is not in this build on purpose.

`ozban` is console-only. It reads the database and writes nothing.

## 9. Limitations

* This is a development build. Live multiplayer testing, testing on real
  clients and Omni-Bot, and an independent security review are still
  outstanding.
* Windows and macOS modules are cross-compiled and have not been run.
* Landmine types, underwater landmines, the weapon switches and
  the molotov (including its fire effect) pass the automated tests but have
  not yet been played on a live server.
* MAC addresses and fingerprints can be spoofed. The challenge-response login
  is not TLS and does not protect against an active relay or a stolen key.
* Retail ET media and third-party media are not included. See LEGAL and
  PROVENANCE before distributing anything.
