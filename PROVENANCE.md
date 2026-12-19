# Provenance and acknowledgements

NewMod is derived directly from No Quarter source by the No Quarter Mod Team
and contributors; it is a distinct, experimental derivative, not their
product or an official endorsement. The source history and author comments
in inherited files are retained. NewMod changes in this workspace are by Arena.ai Agent Mode and are
individually dated in [CHANGES](CHANGES).

## Inspected source baselines

| Project | Source/revision | Use in this repository |
| --- | --- | --- |
| WET-NoQuarter | <https://github.com/core-c/WET-NoQuarter>, `a56829de1368e8da1bdf93acdeae43bddeed790e`, `trunk/` | Main source base for `src/game`, `src/cgame`, `src/ui`, `src/sha-1`, `Omnibot/` and `etmain/ui/`. Some files are modified; `CHANGES` identifies them. No NQ media pk3 is included. |
| Jaymod | <https://github.com/budjb/jaymod>, `bbe44e0cca806d6b51260d48d4c11eab2b85bfe9` | Source consulted for command behavior and throwing knives. The charge bands/water factors in `src/game/bg_knife.h` are adapted from `src/bgame/bg_pmove.cpp`; launch origin/velocity in `src/game/g_weapon.c` from `src/game/g_weapon.cpp`; and impact-speed damage scaling in `src/game/g_items.c` from `src/game/g_missile.cpp`. These are adapted to NewMod's existing Pmove/event and `ET_ITEM`/activate-pickup paths; Jaymod's separate missile/recovery implementation and animation tables are not ported. A subset of Jaymod's `src/lua/` supplies the bundled Lua 5.1.4 interpreter. Jaymod attributes its source to Bud Byrd and Mike Miscevic and states Apache 2.0 plus original id terms; the exact license texts are retained. Compatibility with NewMod's other terms remains under review in `LEGAL`. This is not the Jaymod database or a full Jaymod port. |
| Silent Mod tripmine media | <https://github.com/phillgates2/newmod/tree/4a89d1b7488679b08ccdf7fa815874c613151ea8/silent/> | Tripmine MD3 models, their skin, selected icon, and set sound imported into `pak/` under project-maintainer permission confirmation (2026-12-11). Silent credits the tripmine model to Velocity from the ETPub forums; see `pak/MEDIA-PROVENANCE.md` and the in-game credits. No gameplay code or Silent beam shader was imported. |
| Oz / ETOz | <https://github.com/phillgates2/etoz>, `4975d1eda78a8933745d5876c2d96084f0f6a6ff`, `trunk/` | Source consulted for selected command behavior, including `G_Bots_v` and `DoGBotMinPlayers` for the 0.7.14 bot-presence policy. The NewMod adaptation uses `omnibot_vote` and its existing shrubbot/client lifecycle; ETOz has no standalone `!botsoff` handler. Its ratings, statistics and persistent spree systems are not imported. Its inspected SDK license text is retained. |
| ET: Legacy | <https://github.com/etlegacy/etlegacy>, v2.86.2 `fdb40f8706b4e5081bf721cdc5726b2791a6e1f9`; `etlegacy-libs` submodule `ebd7680c7f5c6675fdc3f4f61fa0911e7b6d2b44` | Separate engine checkout used to inspect the native ABI and build a dedicated-server smoke test. Neither that engine source nor its binaries are bundled here. Selected ABI values/layouts are captured in `tests/etl_abi_layout.c`. |

The NQ upstream credits its team, Omni-Bot developers and other contributors
in `licenses/NoQuarter-media-readme.txt`. The inherited Lua interface
`src/game/g_lua.c` itself credits ETPub, especially quad and pheno, and IRATA.
The inherited shrubbot source credits Tony J. White. Preserve the many other
notices and names in the original source headers.

`src/lua/` is Lua 5.1.4 from the Jaymod snapshot, with the Lua.org/PUC-Rio
permission notice in `licenses/Lua-5.1.txt` and `src/lua/lua.h`. The inherited
SHA-1 implementation credits Paul E. Jones, with its notice at
`src/sha-1/license.txt` and `licenses/SHA1-Paul-E-Jones.txt`.

The optional NQ-key code uses a seeded implementation of the MD5
message-digest algorithm, derived from the RSA Data Security, Inc. MD5 Message
Digest Algorithm; the implementation at `src/cgame/md5.c` credits Colin Plumb
and its header retains the RSA notice. MD5 and the inherited random key
construction are not suitable for authentication.

## Legal status

The exact retained license/notice files are catalogued in [LEGAL](LEGAL). The
NQ source license and the terms for Jaymod, the id SDK, the Lua runtime,
Omni-Bot and separate assets must be reviewed together. We have **not**
concluded that all redistribution conditions are satisfied, obtained consent
for NQ pk3 media, notified the NQ licensor or published a guaranteed source
download. Permission for the specific Silent tripmine assets listed above is
separately confirmed by the project maintainer; that does not clear other
third-party media. No endorsement or ownership transfer is implied.

## Unified database (2026-11-28)

`src/game/g_playerdb.c` is new Overzealous/Arena.ai integration, not copied
Jaymod database implementation. Jaymod's `cmd/DbLoad.cpp`, `LevAdd.cpp`, and
`UserEdit.cpp` at the pinned source above were consulted for command families.
Its complete ACL grammar, formats, map/censor DBs and greeting settings are
not ported. Bundled jaymod-2.2.0 media/client files supply no server DB source;
the bundled .dat file is empty.

SQLite 3.53.4 is vendored unmodified from a pinned GitHub mirror as public-domain
upstream code; provenance, hashes and compilation details are in
[src/sqlite/README.md](src/sqlite/README.md). Native binaries now statically
include SQLite. No SQLite runtime database, private keys or journals belong
in distribution artifacts.
