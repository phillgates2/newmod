# Bundled SQLite

Unmodified SQLite **3.53.4** amalgamation (`sqlite3.c`, `sqlite3.h`), public-domain
upstream code; see the copyright disclaimer/blessing embedded in each file.
SQLite is a trademark of Hipp, Wyrick & Company, Inc.; no endorsement implied.

Retrieved 2026-11-28 from the GitHub mirror:
https://github.com/domoticz/sqlite-amalgamation/tree/1361760df32a4be2cd54e75e242901576e13b321/source

Mirror commit describes import from:
`https://sqlite.org/2026/sqlite-amalgamation-3530400.zip`
The official archive was not independently downloaded in this environment.
The GitHub blob IDs were verified on retrieval. Embedded SQLite source ID:
see `SQLITE_SOURCE_ID` in `sqlite3.h`.

SHA-256 of the unmodified vendored files:

```
b1dd5d74ec7f29055a6684fa06fb3c2f6821c87dd38f9a458dfd2e8a1db28189  sqlite3.c
919e7f2e8ed1d8f56ac17b412b8971c76aa5d1a879752cc6058f75e7d5910e1d  sqlite3.h
```

Built as **C** and statically linked into qagame only. Compile options in the
Makefile disable extension loading, shared cache, double-quoted string
literals, mmap and SQLite allocator-status bookkeeping. `SQLITE_THREADSAFE=0`
is appropriate only for the current single game-thread access; do not call
this connection from workers or share it across processes. Full synchronous
rollback journaling remains enabled. Schema statements are fixed; player text
is passed as bound parameters, never executable SQL.
