# Admin credentials, optional device identity, and observe-only detection

Added 2026-11-28. Experimental: tested with native fake-engine harnesses and
cross-compilation, **not a security audit or a live multiplayer certification**.

| Section | Covers |
| --- | --- |
| [At a glance](#at-a-glance) | the short answer for each owner type |
| [What this protects](#what-this-protects) | the threat model and the three `g_requireAdminAuth` modes |
| [Provision an admin with a login key](#provision-an-admin-with-a-login-key-mode-2) | the key ceremony, mode 2 only |
| [Optional device correlation](#optional-device-correlation--explicit-consent-every-mapconnection) | MAC hashing, with consent |
| [Hack-detection baseline](#hack-detection-baseline-observe-only-command-timing) | the observe-only timing detector |
| [Validation](#validation) | what was actually tested |
| [Unified player store](#unified-player-store) | where credentials live |

## At a glance

* **Most owners need nothing more than the default mode.** Set `g_ownerGUID`,
  then give admins a level with `ozgrant <level> <name>` from the server console.
  No key, and nothing for the player to type.
* **A public server with real admins should use mode 2** (`g_requireAdminAuth 2`).
  It needs a private login key per admin, proved with `/ozauth`. The steps are in
  [Provision an admin with a login key](#provision-an-admin-with-a-login-key-mode-2).
* **Never treat a name, GUID, MAC address or other hardware ID as proof of identity.**
  Modified clients can copy all of them.
* **MAC fingerprints and the observe-only timing detector are evidence, not
  verdicts.** Neither bans anyone automatically.

## What this protects

A name, ET GUID, MAC address, disk serial, or client-reported hardware ID is
**not proof of identity**. Modified clients can copy them.

There are three modes, and they are not equally strong:

| `g_requireAdminAuth` | What an admin needs | Strength |
| --- | --- | --- |
| `0` | Nothing. Legacy GUID-only. | Anyone can claim a GUID. Emergency migration only. |
| `1` (default) | A grant in the database, made by the owner in the console (`ozgrant` or `useredit`). No key, no `/ozauth`. | Stops the accidental and the lazy. Anyone who **learns** a granted GUID can claim it. |
| `2` | Possession of a random, privately provisioned 256-bit credential, proved with HMAC-SHA-256 via `/ozauth`. | A copied GUID is not enough. This is the mode for a public server with real admins. |

The default is deliberately the middle one. A server owner who runs one
`ozgrant` line and never thinks about keys again is the normal case, and a
scheme that demands a key ceremony before the first ban gets configured wrongly
or not at all. Mode 2 is opt-in for owners who need the stronger guarantee; the
provisioning procedure below is that mode.

Whatever the mode, the player database must be usable: a broken store refuses
every admin rather than silently promoting people.

**What the credential check protects:**

* shrubbot authorisation, its effective-level API and actor hierarchy;
* per-record permission checks and admin displays;
* custom console-command execution.

**Points to note:**

* Anonymous players keep the public permissions of level zero.
  **Do not give privileged flags or console-command templates to level zero.**
* The custom-template path also requires authentication. That includes an
  explicitly configured level-zero template.
* A player without authentication does not inherit a copied GUID's higher-level
  hierarchy protection.

**What it does not replace:**

* engine RCON authentication, referee passwords, trusted server Lua;
* localhost or listen-server authority;
* ban GUIDs, and XP or profile identity.

These are separate trust mechanisms. Keep RCON and referee secrets strong, and
audit server configuration and Lua scripts.

`g_requireAdminAuth 0` restores legacy, GUID-only authorisation. Use it only as an
emergency migration option from the owner console. It is not a secure mode.

## Provision an admin with a login key (mode 2)

Required only when `g_requireAdminAuth 2`. On the default mode 1, `ozgrant` in
the server console is the whole procedure and none of this applies.

1. Back up the deployment. Install matching new **qagame and cgame** modules.
   Start the server, and use its trusted console: `oz_security`. Record the
   displayed 32-hex server scope and communicate it privately to the admin.
2. Independently verify the person's identity and their actual 32-hex ET GUID.
   Do not enroll someone just because they connected with an admin's GUID/name.
   Assign shrubbot level/flags using the existing owner-console workflow.
3. In the trusted server console, run `oz_enroll <GUID>`.
   It creates a new random 32-byte key **in the player database** and writes
   one copy for the admin, already named `admin-<server-scope>-<GUID>.key`,
   into the mod folder. It prints the **path, never the key**. Existing
   credentials are never overwritten (`oz_exportkey <GUID>` writes another
   copy of a stored key). Enrollment itself grants no shrubbot level or flags.
4. Transfer that copy privately, then delete it from the server.
   * The server never reads the copy. Startup reminds you while copies remain.
   * Transfer it outside ET, for example by authenticated SSH/SCP or a trusted
     encrypted file transfer, to the verified admin.
   * Never put the key in a PK3, Git, chat, demo, report, web download mirror,
     userinfo or a cvar.
   * Never paste its bytes into a console command.
5. On the admin's computer, put the transferred file in the game's `ozmod`
   folder (below), keeping its exact lowercase filename
   `admin-<server-scope>-<GUID>.key`, mode 600. Keep the binary bytes unchanged.
6. After connecting, the admin types **`/ozauth <verified-server-scope>`** in
   their local client console. Reauthenticate after reconnects, map changes,
   or client restarts. Successful proof restores only the level/flags already
   assigned to that GUID; it cannot create admin privileges.

`/ozauth` without arguments displays usage and asks the server to display its
scope. That scope is **discovery, not independently verified server identity**.
A request made within five seconds of a previous request can be rate-limited;
wait five seconds before retrying. Keys are never generated automatically on
clients during admin login.

### Private storage and multiple server instances

On the server, the scope key and every admin login key are rows in the player
database `players.sqlite3` (see [player-database.md](player-database.md)),
together with everything else about each player; with `g_playerDB 0` (legacy
mode) they are separate `.key` files. The database, the key copies made for
admins, and the client key files all live **directly in the mod's root folder**:
the folder the game module was loaded from. On the server that is `ozmod/`
next to `qagame`; on a player's PC it is the `ozmod` folder ET: Legacy unpacks
the mod into: `~/.etlegacy/ozmod/` (Linux), `Documents\ETLegacy\ozmod\`
(Windows), `~/Library/Application Support/etlegacy/ozmod/` (macOS). They are
read with native OS calls only, never through the engine's file system, and
ET: Legacy only offers referenced `.pk3` files for download.

* Linux/macOS: keys must be regular, singly linked, process-user-owned,
  exactly 32-byte files with no group/other permissions (mode `0600`).
  Symlinked and invalid files are rejected, not repaired or overwritten. The
  mod folder must be owned by the process user and must not be writable by
  everyone; group-writable is accepted because every file is still checked.
  A world-writable mod folder owned by the process user (common after
  `chmod -R 777`) is fixed automatically: only the "everyone may write" bit
  is removed (777 becomes 775), the log says so, and nothing else changes.
  Folders with the sticky bit are accepted as they are.
* Windows: restrict the folder's inherited NTFS ACL to the player's/service
  account and trusted system administrators. This implementation rejects
  reparse-point key files, but does **not** audit Windows ACLs. Windows system
  RNG and adapter APIs are loaded from the system directory.
* A web server that mirrors `ozmod/` for fast downloads must run as another
  user (so mode-600 files are unreadable to it) or exclude `*.key` and
  `*.sqlite3*`.
* Builds before 2026-12-06 used `$HOME/.overzealous-private[-PROFILE]/`
  (Windows `%LOCALAPPDATA%\Overzealous-private[-PROFILE]\`). The first time a
  new build needs a key, our files there (`*.key`, `*.sqlite3*`) are moved into
  the mod folder; existing files in the mod folder are never overwritten and
  the old folder is removed once empty. The server log (or client console)
  reports what moved.
* Optional process environment `OZ_SECURITY_PROFILE=<name>` (1–64 lowercase
  letters, digits or hyphens) prefixes the file names with `<name>.`. Only
  needed when several server instances share one mod folder; otherwise they
  share the scope/credential store.

Server keys: the stored server scope key determines the persistent public
scope, and each enrolled GUID has one shared credential, all inside the
database. Older builds' `server-scope.key` and `admin-<GUID>.key` are moved
into the database on first start (unchanged scope; a conflicting file is left
alone and reported). **Database backups therefore contain every key**; keep
them as private as the keys themselves. Restoring a database from another
server or deleting it changes the scope and requires new client
filenames/consent and coordination. `oz_revoke <GUID>` deletes the key from
the database (and the copy in the mod folder, if still there); deleting an
offline profile with `!userdelete` deletes its key too. Do not change profiles while running.
Do not weaken filesystem permissions to make an error disappear.

If storage is refused, the server log names the path and the exact reason, for
example:

```
PlayerDB: operation failed (mod folder /home/gsm/serverfiles/ozmod is owned by uid 0 but the server runs as uid 1000 (chown it)); ...
```

Other reasons include an invalid `OZ_SECURITY_PROFILE`, a symlinked or
loosely permitted key, a key of the wrong size (keys are 32 raw bytes, not hex),
or extra hard links. 32-bit Linux modules use 64-bit `stat`/`open`, so they
also work on filesystems with 64-bit inode numbers (XFS, btrfs, large ext4).
Builds before 2026-12-04 refused there with `EOVERFLOW`, whatever the
permissions.

### Revocation and recovery

`oz_revoke <GUID>` deletes that server credential and clears online sessions
that authenticated as it. Authorization also re-reads the credential and
compares its digest, so missing/replaced/unreadable keys fail closed. Re-enroll
and privately transfer a new file to rotate a compromised key. A lost key
cannot be recovered from a fingerprint; ask the owner to revoke/re-enroll.
Missing secure randomness or a usable server scope/key never falls back to
`rand()`, GUIDs, or hardware identifiers. Ordinary play is not denied.

### Protocol and limits

* 256-bit OS-generated, single-use nonce; maximum lifetime 30 seconds; one
  pending challenge per connection. Five-second request cooldown.
* HMAC binds the protocol version, persistent server scope, GUID, and nonce.
  Successful proofs are connection-local, cleared on connect/disconnect/map
  initialization, and are not transferable to another slot. Wrong well-formed
  proofs consume their challenge; expired/previous challenges cannot log in.
* Neither raw keys nor proof arguments enter this mod's Lua client-command
  hooks or shrubbot command logs. Enrollment/status/revoke commands are handled
  before Lua console hooks. Trusted engine/plugins can still observe traffic.
* This is **not TLS, mutual server authentication, or channel binding**. It
  resists passive proof capture/replay and GUID-only impersonation, but does
  not stop active real-time relay/MITM, a stolen key, a compromised OS/server,
  or a malicious native client module. Verify both the actual server address
  and scope out of band, connect only to trusted servers, and use a protected
  network/VPN where active interception is a concern. Do not reuse credentials
  across independently operated servers. Native downloaded mods execute with
  the game user's OS permissions; no mod can hide keys from another malicious
  native module running as that same user. Cryptographic code needs independent
  review before relying on it for a high-stakes deployment.

## Optional device correlation — explicit consent every map/connection

Ordinary players need not run anything. **No automatic MAC/hardware read**
occurs at connection, startup, userinfo updates, or unsolicited challenges.
No disk serial, BIOS, machine-id, or registry hardware probe was added. Legacy
`HW_BAN` collection is not enabled by this feature.

Type `/ozfingerprint` to read the notice and discover the server scope. Only
**`/ozfingerprint <verified-server-scope>`** explicitly consents to a one-time
network-interface MAC read, transmitting a scoped keyed hash, and the server
logging that hash and, when enabled, retaining it in the private player database. A matching challenge must arrive within 30 seconds. The
local consent is single-use and is cleared on map/client shutdown/reinit.
Demo playback cannot trigger either authentication or hardware collection.

Linux/macOS use native interface enumeration; Windows uses adapter addresses.
Among non-loopback unicast six-byte addresses, the lexicographically smallest
nonzero address is selected. A random **per-scope** local secret is stored as
`device-<scope>.key`. The fingerprint is an HMAC-SHA-256 of a versioned domain,
the scope and that address. Only the 64-hex result is sent, never the raw MAC.
The secret makes a known server scope plus a small MAC search space insufficient
to reconstruct the MAC from the transmitted value.

* The server holds the current value only for this connection/map and logs at
  most the first accepted value per connection. `oz_security` shows its status
  to the trusted server console. There is no persistent hardware-ban database,
  external telemetry endpoint, automatic account merge, or enforcement hook.
* `/ozfingerprint off` clears the server's current connection value and cancels
  pending local consent; **it cannot erase already written server logs**.
* Declining, using an old client, or a device/storage/API failure allows play.
  Admin credentials do not require a fingerprint.
* MAC randomization, adapters, virtual machines, private-key deletion/loss and
  hardware changes can change the result. Clients can forge any submitted
  fingerprint. It is correlation evidence, **never proof of a unique person,
  never authentication, and never an automatic ban criterion**.
* Different correctly isolated server scopes produce different fingerprints.
  A malicious server can lie about its scope; the scope label is not a global
  anti-tracking guarantee. Do not consent on untrusted servers.

Publish a privacy notice and retention policy before enabling public use.
Fingerprints remain potentially identifying data. Restrict access to server
logs/backups and configure rotation/deletion yourself; this mod does not
purge old log files or backups. Tell players how to request log deletion.

## Hack-detection baseline: observe-only command timing

`g_ozObserve 1` (default) examines raw arriving usercmds before the gameplay
clock clamps/antiwarp queue. Set it to `0` to disable observations. It records:

1. Repeated large clock offsets (over two seconds future or ten seconds past)
   or regressions greater than 500 ms: at least eight in a ten-second window.
2. Command-clock progression more than one-third faster than elapsed server
   time plus a two-second burst allowance, over a window of at least ten seconds.

At least 16 distinct-time samples are needed. Exact duplicate commands are
ignored. Bots, local clients, spectators, limbo, disconnected clients,
intermission and the first five seconds of a map are excluded. Counters are
bounded; eight evidence summaries are retained per client slot/map. At most
one alert per 30 seconds per slot is written to `OZObserve` in the game log and
notified to authenticated admins with positive effective level and the `i`
permission. `oz_security` shows retained evidence; flags `1`/`2` correspond to
the two signals above. Slot reuse and map initialization clear this history.

**No automatic kick, ban, damage change, or privilege change** is performed by
the detector. Timing anomalies can be caused by legitimate network conditions,
clock corrections, pauses, engine variants, lag compensation and loading.
Validate thresholds with real gameplay, latency and demo evidence before
interpreting a notification. A report says "review only", not "cheater".

This baseline does **not** reliably identify aimbots, wallhacks, ESP, modified
renderers, macros, injected processes or every speedhack. It is not a kernel
scanner or commercial anti-cheat replacement. Modified clients can omit
fingerprints and can keep their command clocks within normal limits.

## Validation

`make test` includes SHA-256 boundary/million-byte vectors against Python
hashlib, HMAC reference comparisons, fingerprint scope/key separation, private
key-store failure/exclusivity/path checks, a hardware-counting client consent
harness, and native qagame fake-engine checks for spoofed GUID denial,
cross-slot rejection, proof replay/expiry/single-use, revocation, independent
fingerprints, normal command timing and observe-only anomaly evidence.

Historical validation of the security implementation (before the later
all-module PK3 repack; packaging test counts and archive inventories have since
expanded):

* Eight Linux x86-64 Lua/Omni-Bot/AUTO_GUID configurations: **248 passed,
  8 expected skips** across 256 test executions. Default: 31 passed, 1 skip.
* Client consent/protocol and crypto harness also passed ASan + UBSan.
* All three modules cross-built for Linux i386/x86-64, Windows x86/x64 and
  macOS universal x86-64/arm64. ELF/PE architectures and entrypoint exports,
  and Mach-O universal slices/alignment/entrypoint strings were checked.
* Rebuilt the default Lua=1/Bot=1/UID=0 Linux server tar and universal client
  PK3. Verified 1,290 assets, ten packaged client modules, ZIP CRCs, the exact
  three-file server archive and SHA-256 sums. No credential files are packaged.
* Native Linux x86-64 cgame now needs **GLIBC 2.33** (qagame 2.34); i386 qagame
  needs GLIBC 2.16, cgame 2.7, UI 2.3. Cross-build success is not native runtime
  validation.

Historical pre-all-module artifact SHA-256 (not the current download; use the
`SHA256SUMS` supplied with each newly generated archive):

```text
56e7b52678689036ba4e191199e8b71cfb8953e65dcc26a94006ae60c9d3c044  overzealous-server-linux.tar.gz
e3b83581dd641b13a2a269dc4068df7b1589e920b5e2ae7dc2d47f909665856b  overzealous-all.pk3
```

A full live server/client session, independent security review, and native
Windows/macOS runtime/privacy testing are still required before production.

## Unified player store

See [player-database.md](player-database.md). The enabled SQLite store keeps
roles/sanctions and claimed player profiles together; private login/device
keys remain separate files. A DB row never authenticates a player. Optional
consented fingerprint hashes and bounded review-only observation events may
be persisted; no raw MAC or authentication proof is copied. Fingerprint-off
also clears the live profile field when storage is healthy, not old logs or
backups. Database faults lock client admin trust and new connections rather
than silently falling back to legacy permissions.
