# Unified player and admin database

Overzealous / Arena.ai, 2026-11-28. Experimental native-server feature.

This is a **new SQLite system with Jaymod-inspired command families**, not
Jaymod 2.2.0's database format, ACL vocabulary, or complete feature set. The
bundled `jaymod-2.2.0/` contains media/client files and an empty `.dat`, not
server/database source. Command behavior was consulted in the acknowledged
Jaymod source; implementation here uses NQ gameplay and permissions.

| Section | Covers |
| --- | --- |
| [At a glance](#at-a-glance) | the short answer for owners |
| [Enable and initialize](#enable-and-initialize-server-owner) | the `g_playerDB` switch and first boot |
| [One database for everything](#one-database-for-everything-about-a-player) | what a player row holds |
| [Private location and backups](#private-location-and-backups) | where the file lives, how to back it up |
| [Command structure](#command-structure) | the console and chat command families |
| [Stored information, limits and privacy](#stored-information-limits-and-privacy) | retention, bounds and what is not kept |

## At a glance

* **On by default** (`g_playerDB 1`). One private file, `players.sqlite3`, in the
  mod folder holds all player data, admin levels, bans, mutes, XP and reports.
* **The first start fills it for you.** It imports an existing `shrubbot.cfg`,
  or else creates the Player and Owner levels with no admins.
* **Set `g_ownerGUID`** on a fresh server to make your GUID the Owner.
* **Backups contain every admin login key.** Protect them like the live file.
* **If the store is broken, new connections are refused** and client admin
  trust is turned off. The mod never falls back to the old files silently.

## Enable and initialize (server owner)

`g_playerDB` defaults to **1**, latched; restart the game/server after changing
it. An uninitialized, incompatible, inaccessible or failed enabled database
**rejects new player connections and disables client admin trust**. There is
never a fallback to the legacy files.

**First start (automatic, `g_playerDBAutoInit 1`, the default).** The server
creates its scope key and `players.sqlite3` in the mod folder, then fills the new
store once:

* If a non-empty `g_shrubbot` file (default `shrubbot.cfg`) exists, it is
  imported exactly like `dbimport`. If the import fails (a parse error, an
  invalid record, or `nq_noq 1`), the store **stays uninitialized** and new
  players are refused, so admins and bans are never dropped silently. The log
  says why. Fix the file and restart, or move it aside and restart to start
  fresh.
* Otherwise it is initialized like `dbinit`: level 0 `Player`, level 5
  `Owner`, no admins.

**Owner on a fresh server.** Put `set g_ownerGUID "<32-hex ET GUID>"` in the
startup config (it must be set before the map loads). While nobody holds the
top level, startup assigns that GUID the top level (`Owner` after `dbinit`),
saves it, and creates its login key in the database if none exists, plus a
copy `admin-<scope>-<GUID>.key` in the mod folder for the owner to take to
their PC (the path is printed; delete the copy from the server afterwards). It never demotes anyone, never adds a
second owner, and never replaces a key. Afterwards the setting is harmless
and can stay. Without it, a store with no admins logs a reminder.

An initialized store is never touched again by startup. Set
`g_playerDBAutoInit 0` to require the manual steps below instead. You still
create admins yourself (see the `dbinit` notes below and
[security-identity.md](security-identity.md)).

**Manual initialization.** From the trusted server console, before opening
the server:

```
set g_playerDB 1
set g_requireAdminAuth 1
set g_shrubbot "shrubbot.cfg"
set nq_noq 0
dbstatus
dbimport
```

* **Existing server:** back up the original shrubbot file first. `dbimport`
  explicitly parses its levels, admins, bans, mutes and custom commands into
  a single transaction. It refuses an already initialized store and requires
  `nq_noq=0` so sections are not silently omitted. Duplicate/invalid GUIDs,
  missing referenced levels and records beyond NQ's limits are rejected.
  GUIDs are normalized to lowercase 32-hex strings. Fix rejected legacy
  records deliberately; do not silently throw them away.
* **New server:** use `dbinit` instead. It creates level 0 (`Player`, `iahC`)
  and level 5 (`Owner`, `*`), with **no admins**. After a player connects,
  console `setlevel <slot> 5` assigns the role. Enroll that GUID with the
  existing console-only `oz_enroll <GUID>`, securely provision the private
  client key, and authenticate with `/ozauth <verified-scope>` as described
  in [security-identity.md](security-identity.md). A level is not a login.

The original shrubbot file is left untouched. Once initialized, it is **not
live authority**: `readconfig`/`dbload` read SQLite, and existing shrubbot
writes (including `setlevel`, bans, mutes and custom-command edits) commit to
SQLite. `nq_noq` flat-file read/write suppression does not disable SQLite
persistence. Custom command definitions are imported, but cannot override
reserved database management commands. Use `!help` for the shared registry.

`g_playerDB 0` is an explicit, restart-required compatibility mode using the
old files. It is **not** an export or synchronization operation: the old file
will be stale. Do not switch modes on a live server expecting equivalent
permissions. There are never two automatic authorities.

## One database for everything about a player

Since 2026-12-06 (schema version 3) the database is the only place the server
keeps player data. For each player, keyed by GUID, it holds the profile,
aliases, play counters, saved XP, admin level and flags, bans and mutes,
history, the operator note, the fingerprint-consent hash, **reports made by
and against them**, and **their admin login key**. It also holds the
**server scope key**. Deleting an offline profile (`!userdelete`) deletes its
login key with it.

| Table | Contents |
| --- | --- |
| `players`, `aliases`, `saved_xp`, `admins`, `sanctions`, `events` | Profiles, names, XP, levels, bans/mutes, history. |
| `credentials` | One 32-byte admin login key per GUID (deleted with the profile). |
| `reports` | `!report` reports: time, reporter, target, reason (newest 10,000). |
| `server` | The server scope key and one-time import markers. |
| `levels`, `commands`, `meta` | Level definitions, custom commands, initialization state. |

On the first start of this build the database **absorbs the old files**:

* `server-scope.key` and every `admin-<GUID>.key` in the mod folder (and in
  the old `~/.overzealous-private` folder) are stored in the database and,
  after the commit, deleted. A file whose key differs from one already stored
  is left in place and reported; the stored key always wins. The scope stays
  the same, so admins' existing client keys keep working.
* Legacy NQ XP save files (`g_XPSaveDirectory/<guid>.xp`) are imported once.
  XP already in the database wins; the files are left as a backup.
* New reports go to the database instead of `reports.log`. An existing
  `reports.log` is not imported (it has no reliable structure); keep or
  delete it yourself.

Version 1 and 2 stores are backed up before the migration. Secure deletion is
on, so deleted keys and reports are overwritten inside the file.

**What stays a file.** The admin's own copy of their login key must be on
their PC to log in, so `oz_enroll`, `oz_exportkey` and the owner bootstrap
write a copy named `admin-<scope>-<GUID>.key` (mode 600, never overwritten)
into the mod folder. The server never reads it; move it to the admin's PC
privately and delete it from the server. Startup reminds you while copies
remain. Client key files on players' own PCs are, of course, not in the
server database. NQ configs, map-vote history and the admin log are server
settings and logs, not player records, and stay files.

With `g_playerDB 0` (legacy mode) none of this applies: keys stay as
`server-scope.key` and `admin-<GUID>.key`, reports go to `g_ReportFile`.

## Private location and backups

The database is `players.sqlite3` directly in the mod's root folder (the
folder `qagame` is loaded from, e.g. `ozmod/`). It is opened with native OS
calls, never `trap_FS`, and is never in a PK3 or offered for download
(ET: Legacy only serves referenced `.pk3` files):

* Unix: file mode 0600, owned by the server user, a single link and not a
  symlink. The mod folder must be owned by the server user and must not be
  writable by everyone (group-writable is fine). If it is (for example after
  `chmod -R 777`), the server removes only that bit itself (777 becomes 775)
  and logs it; a folder owned by another user is still refused.
* Windows: reparse points/hardlinks are rejected. The operator must restrict
  account and folder ACLs, as for the key store.
* Builds before 2026-12-06 used `$HOME/.overzealous-private[-PROFILE]/`
  (Windows `%LOCALAPPDATA%\Overzealous-private[-PROFILE]\`). On first start
  the files there are moved into the mod folder automatically; nothing in the
  mod folder is overwritten, and the log reports what moved.
* `dbbackup` copies are `players-backup-<random>.sqlite3` in the same folder.

If several server processes share one mod folder, give each its own optional
`OZ_SECURITY_PROFILE=<name>` process environment variable: its files are then
`<name>.players.sqlite3` and so on. Do not share a live store between game
processes: compatibility views are process-local caches.
SQLite is statically bundled, so no SQLite server or runtime package is needed.

Trusted-console-only maintenance (no `!` prefix, no arguments):

| Command | Effect |
| --- | --- |
| `dbstatus` | Print private path, initialization/health/version, record counts. |
| `dbinit` / `dbimport` | One-time initialization, as above. |
| `dbsave` | Commit all live admin/level/sanction/custom-command views. Normal edits save automatically. |
| `dbload` | Validate and atomically reload authoritative views; recover after a storage fault. Reconcile connected shrub-owned mutes. |
| `dbbackup` | Consistent SQLite online backup to a unique private `players-backup-<random>.sqlite3`; never overwrite an older backup. |
| `dbreports` | Show the newest 20 stored player reports (reporter, target, GUIDs, reason). |

Schema versions are tracked with `PRAGMA user_version`. Version 1 holds
profiles/admin data; the transactional 1→2 migration adds structured saved XP
and legacy sanction hashes; 2→3 adds the `credentials`, `reports` and
`server` tables. Version-1 and version-2 stores receive a private
pre-migration backup. Unknown future versions are refused, not downgraded.
Migrations themselves never read old files. Only the first-start
initialization above reads the legacy shrubbot file, and only into an empty
store; key files and legacy XP files are absorbed as described above.

**Restore:** stop the server; preserve the current database and any journal
sidecars as a set for investigation; copy a verified backup to `players.sqlite3`
in the same private profile, with the required ownership/permissions; restart
and check `dbstatus`. Do not replace a live file or edit SQLite behind running
server views. Backups contain personal data and must be protected and rotated
by the operator. **The database and every backup now contain the admin login
keys and the server scope key**: anyone who reads one can log in as any admin.
Protect backups exactly like the live file (mode 600, private storage,
encrypted off-site copies) and destroy old ones deliberately.

## Command structure

These commands use the same `!command` chat/console dispatcher, `!help`,
existing NQ flag semantics, authenticated admin checks and hierarchy. In the
trusted console, omit `!`. This is deliberately not Jaymod ACL compatibility.

A target is an unambiguous **connected slot/name fragment**, an exact 32-hex
GUID, or **`#record-id`** from `!userlist`. Offline profiles require the latter
two forms. Record IDs remain stable and are not reused after deletion; gaps
are normal. Names with spaces can be matched by an unambiguous fragment.

| Command | Authorization / behavior |
| --- | --- |
| `!userlist [page]` | Authenticated admin, `s`; 12 scanned records/page, including non-admin and offline profiles. Hidden/higher admins omitted; pages can be sparse. |
| `!userlist -name <substring>` | First bounded matching page, case-insensitive literal substring. |
| `!seen <substring>` | Authenticated admin with `i`; same protected persisted-profile search; last seen is Unix time. |
| `!userinfo <target>` | `e` plus fine-grained `$` (view-user-info); private detail, aliases and latest observed XP; GUID/IP/fingerprint require the additional `f` flag. Hidden/higher targets omitted. |
| `!userhistory <target>` | Same as userinfo; last 12 retained profile events. Client output masks actor GUIDs. |
| `!useredit <target> -level <number>` | `s`, fine-grained `&` (setlevel), strict lower target/new level for clients; defined levels only. Existing per-user flags retained. |
| `!useredit <target> -note <text...>` | Same target protection; one note up to 255 bytes. |
| `!useredit <target> -flags <NQ-flags>` | Trusted console only; existing admin record required. `-` leaves no explicit grants. |
| `!userdelete <target>` | Same client protection; offline sessions only. Delete profile, aliases, XP, role and **login key**; **not bans/mutes, reports or audit history**. |
| `!levlist` / `!levinfo <number>` | Authenticated admin with `s`; omit higher levels from client output. |
| `levadd <number> <single-word-name> <NQ-flags>` | Trusted console only, bounded by existing NQ limits. |
| `levedit <number> -name <single-word-name>` | Trusted console only. |
| `levedit <number> -flags <NQ-flags>` | Trusted console only. |
| `levdelete <number>` | Trusted console only; refuse level 0, assigned levels and custom-command references. |

Existing `!setlevel`, `!ban`, `!unban`, `!mute`, `!unmute`, ban views,
custom commands and gameplay commands retain their NQ syntax/semantics.
Level-definition and arbitrary per-user flag edits are console-only to avoid
privilege escalation through wildcard flags. Loading external data and backups
is never a client permission. RCON/Lua/referee remain separate trust boundaries.

## Stored information, limits and privacy

* Claimed GUID, stable record ID, latest sanitized name, first/last seen,
  connection/**map-session** visits, eight recent aliases, current role and
  per-user flags, one operator note. Imported-only role profiles have zero
  seen timestamps until actually observed in game.
* Observed play milliseconds, kills, deaths and damage-given deltas; latest
  per-skill XP snapshot. Checkpoints every 30 game seconds and disconnect/
  shutdown. A team switch does not create another visit; a map restart does.
  Counter resets never subtract lifetime values. Counters between a reset
  and checkpoint may be missed; pauses/spectating count as connected time.
  These are diagnostic lifetime observations, not certified match statistics.
* Structured saved XP when existing `g_XPSave` settings enable it. XP load
  still uses NQ's expiry, gametype and decay rules. SQLite mode never writes
  old XP files or falls back to them; existing files in `g_XPSaveDirectory`
  are imported once at startup (stored XP wins, files are kept). `/resetxp`
  save-reset paths use the unified store; observed snapshots are independent.
* Persisted NQ levels, admins, bans, mutes, custom-command definitions,
  including original reasons, expiry encoding, banners and sanctioned IPs.
* Bounded private history (latest 10,000 events globally): connection sessions,
  warning reasons, credential result (never proof), consent changes, bounded
  observe-only anomaly summaries and admin action names. Some inherited admin
  actions have generic rather than target-specific history; the existing
  admin log is still available. `/warnings` and `!dewarn` remain connection-local;
  clearing that UI is not erasure of the audit trail. History only says that a
  report was stored, never its reason.
* Player reports (newest 10,000): time, reporter and target name/GUID,
  reason. Only the trusted console reads them (`dbreports`); in-game
  notification to admins at `g_viewreport_level` is unchanged.
* Admin login keys (32 random bytes per enrolled GUID) and the server scope
  key. They are never shown, logged or sent to clients; `oz_exportkey` only
  writes a copy file in the mod folder.
* `g_playerDBStoreIP` defaults **0**. Enabling it stores the latest connecting
  address at checkpoints; disabling clears that field at the next checkpoint.
  Explicit ban records necessarily retain their sanctioned address separately.
* Only an explicit `/ozfingerprint <verified-scope>` request stores the
  server-scoped consented hash. No raw MACs/hardware IDs, passwords, private
  keys, challenge nonces or HMAC replies are stored. `/ozfingerprint off`
  clears the current profile hash too, when storage is available; old server
  logs/backups are not erased. Hash presence is **not** current-session consent
  and never authorizes or punishes. Rotating the scope key requires clearing
  old stored hashes deliberately. Only valid 32-hex GUID profiles are tracked;
  unidentified players are not collapsed into a shared `unknown` record.

No telemetry/upload, no automatic anti-cheat punishment and no hardware
attestation are added. GUIDs, aliases, IPs and fingerprints are spoofable or
shared: a stored profile is **not proof of identity**. Only cryptographic admin
login authenticates a credential. Grant access to personal data sparingly.
There is no automatic age-based purge of profiles or backups; configure an
operator retention policy. Deleting a profile deletes its login key but does
not clear sanctions, reports or historical logs; `!setlevel 0` alone does not
revoke a key (use `oz_revoke`).

SQLite commits use full synchronous, rollback-journal transactions and a short
busy timeout on the main game thread. Large imports/backups/view reloads can
stall a frame; run maintenance before admitting players. The existing bounded
NQ views remain: 32 levels, 32,768 admins, 1,024 bans, 1,024 mutes and 64 custom
commands. Player profiles are disk-bounded, not limited to the admin array.
A failed admin-view save rolls back SQLite and restores the previous views,
then locks access until `dbload`; already delivered live effects (a kick,
warning or gameplay action) cannot be rolled back. Watch console/storage
health. This is tested in native fake-engine harnesses, not production-certified
or a complete Jaymod migration tool.
