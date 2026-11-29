#!/usr/bin/env python3
"""Create one checked all-OS deployment ZIP from the pk3-all staging directory.

Usage: package_release.py OUTPUT STAGED_MOD_DIR REPOSITORY_ROOT
Explicit inventory only: never glob a working mod directory into a release.
"""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import zipfile

SERVERS = ("qagame.mp.i386.so", "qagame.mp.x86_64.so",
           "qagame_mp_x86.dll", "qagame_mp_x64.dll", "qagame_mac")
DOCUMENTS = (
    "README.md", "LEGAL", "PROVENANCE.md", "CHANGES", "docs/security-identity.md",
    "licenses/Apache-2.0.txt", "licenses/Jaymod-LICENSE.txt",
    "licenses/ETPub-id-ET-SDK-License.rtf", "licenses/Lua-5.1.txt",
    "licenses/NoQuarter-LICENSE.txt", "licenses/NoQuarter-media-readme.txt",
    "licenses/SHA1-Paul-E-Jones.txt", "licenses/id-ET-SDK-License.rtf",
)
INSTALL = """OVERZEALOUS — ALL-OS DEPLOYMENT BUNDLE

Platforms: Linux x86/x86-64, Windows x86/x64, macOS Intel/Apple Silicon.
macOS server and client modules are universal x86-64 + arm64 binaries.

1. Stop the game/server and back up its mod directory and configuration.
2. Copy the ozmod directory into the game's home/base directory. Use +set
   fs_game ozmod when launching a compatible ET: Legacy engine. Never install
   this as etmain. Remove older Overzealous PK3s to avoid loading stale code.
3. Keep the matching qagame server binary LOOSE alongside overzealous-all.pk3.
   Servers cannot load qagame from a PK3. Unneeded other-OS qagame files can be
   omitted. Clients use their matching cgame/ui from the shared PK3.
4. Obtain separately licensed required ET/map/media files and install/configure
   a compatible engine. Engine executables and complete game media are NOT
   included. See README.md and LEGAL before distributing or deploying.
5. IMPORTANT: g_requireAdminAuth defaults to 1. Provision existing admins using
   docs/security-identity.md BEFORE relying on in-game admin access. Never put
   credential .key files in this mod folder, ZIP, PK3, Git or game downloads.
   Hardware fingerprinting is optional and requires explicit player consent.
6. Verify the files against SHA256SUMS (paths are relative to this ZIP root).

Experimental build, not production-certified. Timing detection is observe-only;
no heuristic kicks/bans. Windows/macOS were cross-compiled, not runtime-tested.
Read docs/security-identity.md for privacy, setup and security limitations.
"""


def package(output, staged, repository):
    output, staged, repository = Path(output), Path(staged), Path(repository)
    files = {f"ozmod/{name}": staged / name for name in ("overzealous-all.pk3", *SERVERS)}
    files.update({name: repository / name for name in DOCUMENTS})
    for name, path in files.items():
        if not path.is_file():
            raise ValueError(f"missing release input: {path}")
    with zipfile.ZipFile(staged / "overzealous-all.pk3") as pk3:
        if pk3.testzip() is not None:
            raise ValueError("invalid client PK3 CRC")
        if any(name.lower().endswith(".key") for name in pk3.namelist()):
            raise ValueError("credential file in client PK3")
    content = {name: path.read_bytes() for name, path in files.items()}
    content["INSTALL.txt"] = INSTALL.encode()
    content["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(content.items())
    ).encode()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="release-", dir=output.parent) as tmp:
        archive = Path(tmp) / "release.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in sorted(content.items()):
                info = zipfile.ZipInfo(name)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, data)
        with zipfile.ZipFile(archive) as z:
            if z.testzip() is not None or set(z.namelist()) != set(content):
                raise ValueError("release integrity/inventory check failed")
            for name, data in content.items():
                if z.read(name) != data:
                    raise ValueError(f"release content mismatch: {name}")
        os.replace(archive, output)
    print(f"Created {output} ({output.stat().st_size:,} bytes; all five server targets + universal client PK3)")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    package(*sys.argv[1:])
