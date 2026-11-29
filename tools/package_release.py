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
    "README.md", "INSTALL.txt", "LEGAL", "PROVENANCE.md", "CHANGES", "docs/security-identity.md", "docs/player-database.md", "src/sqlite/README.md",
    "licenses/Apache-2.0.txt", "licenses/Jaymod-LICENSE.txt",
    "licenses/ETPub-id-ET-SDK-License.rtf", "licenses/Lua-5.1.txt",
    "licenses/NoQuarter-LICENSE.txt", "licenses/NoQuarter-media-readme.txt",
    "licenses/SHA1-Paul-E-Jones.txt", "licenses/id-ET-SDK-License.rtf",
)

def package(output, staged, repository):
    output, staged, repository = Path(output), Path(staged), Path(repository)
    files = {f"ozmod/{name}": staged / name for name in ("overzealous-all.pk3", *SERVERS)}
    files.update({name: repository / name for name in DOCUMENTS})
    for name, path in files.items():
        if not path.is_file():
            raise ValueError(f"missing release input: {path}")
    with zipfile.ZipFile(staged / "overzealous-all.pk3") as pk3:
        if pk3.testzip() is not None:
            raise ValueError("invalid PK3 CRC")
        if any(name.lower().endswith(".key") or ".sqlite3" in name.lower() for name in pk3.namelist()):
            raise ValueError("credential file in PK3")
    content = {name: path.read_bytes() for name, path in files.items()}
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
    print(f"Created {output} ({output.stat().st_size:,} bytes; all five server targets + all-module PK3)")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    package(*sys.argv[1:])
