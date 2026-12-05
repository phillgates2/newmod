# Operator guide

This part tells a server owner how to install, run and manage Overzealous. The
rest of the manual has the full reference. The repository's README, INSTALL.txt
and docs/ files are reproduced in Part II, and Part III lists every command,
vote, cvar, weapon and Lua function, extracted from the source code.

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
  plus Jaymod-sourced additions: the engineer laser tripmine, the covert ops
  poison-gas grenade, the adrenaline-share syringe, and Bouncing Betty and
  poison-gas landmine types (alt-fire with landmines or `/minetype`), which
  `g_weapons` bit 64 lets engineers arm on the ground under water. The M97
  is merged into the shotgun; the molotov is a mode of the grenade slot (off
  by default); the map mortar is an entity-only ID. Every weapon can be
  switched off with `g_weaponsOff`/`g_weaponsOff2`.
* **Admin system**: the shrubbot command set (101 commands, listed in Part
  III), level/flag permissions, seven fine-grained deny flags, and Jaymod-style
  user and level management.
* **Player database**: profiles, levels, admins, bans, mutes, custom commands,
  persistent XP and bounded history, kept in a private SQLite file outside the
  game folder.
* **Security**: owners provision admins with private 256-bit keys. A copied
  ET GUID alone does not unlock admin rights (`g_requireAdminAuth 1`).
* **Detection**: an observe-only command-clock anomaly detector
  (`g_ozObserve`). It alerts authenticated admins and never kicks or bans on
  its own.
* **Experimental medic tools**: the shared adrenaline syringe and `/adrenother`
  (`g_medics` bits 8192 and 16384). Bit 32768 removes adrenaline from medics.
* **No /kill during combat**: `g_slashKill` bit 256, for everyone, including
  trip mine and other explosive damage.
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
| `~/.overzealous-private/` | Private folder. Mode 700, owned by the server user. |
| `~/.overzealous-private/server-scope.key` | Server scope, used in admin login names. |
| `~/.overzealous-private/players.sqlite3` | Player/admin database (level 0 Player, level 5 Owner). |
| `~/.overzealous-private/admin-<GUID>.key` | Your owner login key, from `g_ownerGUID`. |
| `ozmod/nq_weapons.cfg` | Weapon-limit template. No limits are set. |
| `ozmod/overzealous-server.cfg` | Settings guide. It is not executed automatically. |
| `ozmod/default_pub.cfg` | Empty template run by the `pub` vote. |
| `ozmod/default_comp.cfg` | Empty template run by the `comp` vote. |
| `ozmod/mapvoteinfo.txt` | Map-vote history (`g_gametype 6`). |

5. Copy `admin-<GUID>.key` to your PC privately, using SFTP or SCP. Rename it
   to `admin-<scope>-<GUID>.key`; the server log prints the exact name. Put it
   in your client's private folder:
   * Linux/macOS: `~/.overzealous-private/`
   * Windows: `%LOCALAPPDATA%\Overzealous-private\`
6. Join the server and type `/ozauth <scope>`. Then `!admintest` should show
   level 5 (Owner).

None of these files is ever overwritten. `g_ownerGUID` only acts while no
player holds the top level. It never demotes anyone, never adds a second
owner and never replaces an existing key. Every action is written to the log.

## 3. Upgrading an existing server

1. Stop the server. Back up `ozmod/`, your configs and the private folder.
2. Replace `overzealous-all.pk3`, and replace the qagame file that matches the
   engine's architecture. The server does not load qagame from inside the PK3.
3. Start the server and check the log for these lines:
   * `OZ security:` (credential store)
   * `PlayerDB:` (database)
   * `Overzealous:` (first-start files)
4. If you still have a `shrubbot.cfg` and the database is empty, the first
   start imports it automatically. Back up the file first. `nq_noq` must be 0.

## 4. Managing admins

Levels and flags live in the database. The shrubbot level/flag model is
unchanged: each level has a flag string, and each command needs one flag
character (listed in Part III).

| Task | How |
| --- | --- |
| Show the server scope | Console: `oz_security` |
| Create a login key for a GUID | Console: `oz_enroll <GUID>` |
| Revoke a login key | Console: `oz_revoke <GUID>` |
| Give a player a level | `!setlevel <name or slot> <level>`, or console `useredit <target> -level <n>` |
| List levels / show one level | `!levlist`, `!levinfo <level>` |
| Add, edit or delete a level | Console only: `levadd`, `levedit`, `levdelete` |
| Look up profiles | `!userlist`, `!seen <name>`, `!userinfo <target>`, `!userhistory <target>` |
| Database status and backup | Console: `dbstatus`, `dbbackup` |

Steps to add a new admin:

1. Confirm who the person is and what their real GUID is.
2. Give the GUID a level with `!setlevel` or `useredit`.
3. Run `oz_enroll <GUID>` in the server console.
4. Send them the key file privately, together with the scope.
5. They rename the key to `admin-<scope>-<GUID>.key` and type `/ozauth <scope>`
   each time they connect.

Admins who have not logged in this way keep only level-0 rights.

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

* **Map voting.** `g_gametype 6` keeps history in `mapvoteinfo.txt`.
  `g_maxMapsVotedFor`, `g_minMapAge` and `g_excludedMaps` control the ballot.
* **Votes.** Every vote has a `vote_allow_<name>` cvar (Part III).
  `vote_limit` and `vote_percent` set the per-player limit and the pass
  percentage.
* **Pub and comp settings.** The `pub` and `comp` votes run `default_pub.cfg`
  and `default_comp.cfg`. Put the settings you want in these files.
* **Weapon limits.** Edit `nq_weapons.cfg`. The template comments explain the
  syntax.
* **Bots.** Set `omnibot_enable 1` and `omnibot_path`, then use the `bots` and
  `difficulty` votes or `g_botDifficulty`. You need the separate Omni-Bot
  library.
* **Tyranny commands** (gib, slap, fling and others) also need `g_tyranny 1`.
  Cheat commands also need cheats enabled. Immutable (`!`) and higher-level
  players cannot be targeted.
* **Reports.** Players can use `!report <player> <reason>`. Reports go to
  `g_ReportFile`. Levels at or above `g_viewreport_level` can read them.
* **Country flags.** GeoIP.dat is not shipped, so keep `g_countryflags 0`
  unless you supply the file yourself.
* **Bit-flag settings.** Many cvars are bit fields: add the numbers of the
  options you want. Part III, *Bit-flag settings*, lists every one with all
  its values (also in `docs/server-flags.md`). Two common ones:
  * `set g_medics 32833`: the default 65 plus 32768, so medics have no
    adrenaline.
  * `set g_slashKill 256`: nobody can `/kill` for `g_slashKillCombatTime`
    seconds (default 5) after dealing or taking enemy damage. This includes
    trip mines, landmines and other explosives.
* **Laser tripmines.** `set g_tripmines 2` (the default) lets each engineer
  have two tripmines placed at once; `0` removes the tripmine from the
  engineer's kit. The laser is visible to everyone and only enemies set it
  off. Players switch landmine type (standard, Bouncing Betty, poison gas)
  with alt-fire while holding landmines, or with `/minetype`.
* **Switching weapons off.** `g_weaponsOff` (guns) and `g_weaponsOff2`
  (grenades, explosives, tools) have one bit per weapon, covering every ET,
  No Quarter and Jaymod weapon. Add the numbers of the weapons you want gone,
  e.g. `set g_weaponsOff 98304` for no Panzerfaust and no Bazooka. It works
  live. The Jaymod molotov is off by default (`g_weaponsOff2 4096`); set
  `g_weaponsOff2 0` to give every grenade slot a molotov mode (alt-fire or
  `/nadetype`). Switching off pliers, dynamite or the revive syringe can make
  objectives or revives impossible.

## 6. Running several servers on one machine

Each server instance needs its own private store. Use a different OS user for
each, or set the environment variable `OZ_SECURITY_PROFILE=<name>` before
starting each instance. The private folder then becomes
`~/.overzealous-private-<name>/`. Two instances that share a folder also share
one database and one scope.

## 7. Troubleshooting

| Symptom in the log | Cause and fix |
| --- | --- |
| `...has mode 777; it must be 700` (or 755) | Run `chmod 700 ~/.overzealous-private`. Do not loosen permissions. |
| `...is owned by uid 0 but the server runs as uid 1000` | The folder was created as root. Run `chown -R <server user> ~/.overzealous-private`. |
| `EOVERFLOW` / `Value too large` on 32-bit Linux | Builds before 2026-12-04 had this bug. Upgrade the qagame module. |
| Crash at map load mentioning `anim_mt_revive` | The NQ animation tokens were missing in builds before 2026-12-04. Upgrade. |
| `PlayerDB: ... uninitialized`, players refused | The automatic import failed. Fix `shrubbot.cfg`, or set `g_playerDBAutoInit 0` and run `dbinit`, then restart. |
| Admin has no rights after joining | They have not run `/ozauth <scope>`, or the key file name is wrong. Check `oz_security`. |
| `/ozauth` is rate-limited | Wait 5 seconds and try again. |
| The server does not load the mod | The qagame file is missing next to the PK3, or it is for the wrong architecture (i386 or x86_64). |
| Old behaviour after an upgrade | An older Overzealous PK3 is still in the search path. Remove it. |

## 8. Backups and privacy

* Back up the whole private folder: the scope, the database and the keys.
  `dbbackup` writes a consistent database copy.
* Never put `.key` files in `ozmod`, a PK3, Git, chat or a download folder.
* IP storage is off by default (`g_playerDBStoreIP 0`).
* The device fingerprint is collected only after the player opts in with
  `/ozfingerprint <scope>`, and then only a server-scoped keyed hash is
  logged. `/ozfingerprint off` withdraws it.

## 9. Limitations

* This is a development build. Live multiplayer testing, testing on real
  clients and Omni-Bot, and an independent security review are still
  outstanding.
* Windows and macOS modules are cross-compiled and have not been run.
* MAC addresses and fingerprints can be spoofed. The challenge-response login
  is not TLS and does not protect against an active relay or a stolen key.
* Retail ET media and third-party media are not included. See LEGAL and
  PROVENANCE before distributing anything.
