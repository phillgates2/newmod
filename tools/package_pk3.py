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
    "README.md", "INSTALL.txt", "LEGAL", "PROVENANCE.md", "CHANGES", "docs/security-identity.md", "docs/player-database.md", "docs/cvars.md", "docs/server-flags.md", "docs/server-cvars.md", "src/sqlite/README.md",
    "licenses/Apache-2.0.txt", "licenses/Jaymod-LICENSE.txt",
    "licenses/ETPub-id-ET-SDK-License.rtf", "licenses/Lua-5.1.txt",
    "licenses/NoQuarter-LICENSE.txt", "licenses/NoQuarter-media-readme.txt",
    "licenses/SHA1-Paul-E-Jones.txt", "licenses/id-ET-SDK-License.rtf",
)


IMAGE_SUFFIXES = {".tga", ".jpg", ".jpeg", ".png", ".pcx"}

# TGA header is 18 bytes; nothing smaller can be a real texture.
_TGA_HEADER = 18
_JPG_SOI = b"\xff\xd8\xff"
_PNG_SIG = b"\x89PNG\r\n\x1a\n"


def _image_problem(path):
    """Return a short reason string if the image is unusable, else None."""
    try:
        size = path.stat().st_size
        head = path.open("rb").read(8)
    except OSError as error:
        return str(error)
    if size == 0:
        return "empty"
    suffix = path.suffix.lower()
    if suffix == ".tga" and size < _TGA_HEADER:
        return f"truncated ({size} bytes)"
    if suffix in (".jpg", ".jpeg") and not head.startswith(_JPG_SOI):
        return "not a JPEG"
    if suffix == ".png" and not head.startswith(_PNG_SIG):
        return "not a PNG"
    return None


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

    # NewMod, Arena.ai, 2026-12-12 (see CHANGES): refuse to package an empty or
    # truncated image. A zero-byte .tga in this PK3 is worse than a missing one:
    # the mod loads before the retail paks, so the empty file shadows the real
    # texture in pak0.pk3, the loader logs "header too short" and the model falls
    # back to the default shader. johnson.tga shipped at 0 bytes that way for
    # several releases, and mp34.tga overwrote a texture the retail game does
    # have. Catching it here stops that from recurring.
    broken = [name for name, path in sources[:asset_count]
              if path.suffix.lower() in IMAGE_SUFFIXES and _image_problem(path)]
    if broken:
        detail = ", ".join(f"{name} ({_image_problem(assets / name)})" for name in broken[:8])
        raise ValueError(f"empty or unreadable image assets: {detail}")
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
