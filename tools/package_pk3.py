#!/usr/bin/env python3
"""Build a checked PK3 containing assets, selected native modules and documents.

Usage: package_pk3.py [--documents REPOSITORY_ROOT] OUTPUT ASSET_DIR MODULE [...]
Server modules may be included for distribution, but must be extracted to the
mod directory before a dedicated/listen server can load them.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

DOCUMENTS = (
    "README.md", "INSTALL.txt", "LEGAL", "PROVENANCE.md", "CHANGES", "docs/security-identity.md", "docs/player-database.md", "docs/cvars.md", "docs/server-flags.md", "src/sqlite/README.md",
    "licenses/Apache-2.0.txt", "licenses/Jaymod-LICENSE.txt",
    "licenses/ETPub-id-ET-SDK-License.rtf", "licenses/Lua-5.1.txt",
    "licenses/NoQuarter-LICENSE.txt", "licenses/NoQuarter-media-readme.txt",
    "licenses/SHA1-Paul-E-Jones.txt", "licenses/id-ET-SDK-License.rtf",
)


def package(output, assets, modules, repository=None):
    output, assets = Path(output), Path(assets)
    modules = [Path(module) for module in modules]
    if not assets.is_dir():
        raise ValueError(f"asset directory not found: {assets}")
    if not modules or any(not module.is_file() for module in modules):
        raise ValueError("all native modules must exist before packaging")
    sources = [(path.relative_to(assets).as_posix(), path)
               for path in sorted(assets.rglob("*"))
               if path.is_file() and not any(part.startswith(".") for part in path.relative_to(assets).parts)]
    asset_count = len(sources)
    if repository is not None:
        repository = Path(repository)
        sources += [(name, repository / name) for name in DOCUMENTS]
    names = [name for name, _ in sources] + [module.name for module in modules] + ["SHA256SUMS"]
    # Protect new distribution entries on case-insensitive filesystems, but
    # retain inherited asset case aliases used by existing media paths.
    distribution = ([name for name, _ in sources[asset_count:]] +
                    [module.name for module in modules] + ["SHA256SUMS"])
    reserved = {name.casefold() for name in distribution}
    if (len(set(names)) != len(names) or len(reserved) != len(distribution) or
            any(name.casefold() in reserved for name, _ in sources[:asset_count])):
        raise ValueError("duplicate or shadowed archive entry")
    if any(name.lower().endswith(".key") or ".sqlite3" in name.lower() for name in names):
        raise ValueError("credential files must not be packaged")
    if any(not path.is_file() for _, path in sources):
        raise ValueError("all release documents must exist before packaging")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pk3-", dir=output.parent) as directory:
        stage = Path(directory)
        archive = stage / "archive.pk3"
        sums = {}
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            def add(name, path):
                z.write(path, name)
                sums[name] = hashlib.sha256(path.read_bytes()).hexdigest()
            for name, path in sources:
                add(name, path)
            for module in modules:
                copied = stage / module.name
                shutil.copy2(module, copied)
                # Keep qagame byte-identical to the loose server binaries in
                # deployment bundles. Strip only client ELF debug information.
                if module.suffix == ".so" and not module.name.startswith("qagame") and shutil.which("strip"):
                    subprocess.run(["strip", "--strip-debug", str(copied)], check=True)
                add(copied.name, copied)
            manifest = "".join(f"{digest}  {name}\n" for name, digest in sorted(sums.items()))
            z.writestr("SHA256SUMS", manifest)
        with zipfile.ZipFile(archive) as z:
            if z.testzip() is not None or set(z.namelist()) != set(names):
                raise ValueError("PK3 integrity/inventory check failed")
            for name, digest in sums.items():
                if hashlib.sha256(z.read(name)).hexdigest() != digest:
                    raise ValueError(f"PK3 checksum mismatch: {name}")
        os.replace(archive, output)
    print(f"Created {output} ({output.stat().st_size:,} bytes; {asset_count} assets, {len(modules)} native modules)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--documents", type=Path, help="repository containing release documentation")
    parser.add_argument("output")
    parser.add_argument("assets")
    parser.add_argument("modules", nargs="+")
    args = parser.parse_args()
    package(args.output, args.assets, args.modules, args.documents)


if __name__ == "__main__":
    main()
