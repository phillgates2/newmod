#!/usr/bin/env python3
"""Build a checked client PK3 without shared staging or clobbering a good one.

Usage: package_pk3.py OUTPUT ASSET_DIR CLIENT_MODULE [CLIENT_MODULE ...]
Server qagame modules must remain loose and are deliberately forbidden here.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile


def package(output, assets, modules):
    output, assets = Path(output), Path(assets)
    modules = [Path(module) for module in modules]
    if not assets.is_dir():
        raise ValueError(f"asset directory not found: {assets}")
    if not modules or any(not module.is_file() for module in modules):
        raise ValueError("all client modules must exist before packaging")
    names = [module.name for module in modules]
    if len(set(names)) != len(names) or any(name.startswith("qagame") for name in names):
        raise ValueError("duplicate client module name or server qagame in PK3")
    files = sorted(path for path in assets.rglob("*")
                   if path.is_file() and not any(part.startswith(".") for part in path.relative_to(assets).parts))
    asset_names = {path.relative_to(assets).as_posix() for path in files}
    if asset_names.intersection(names):
        raise ValueError("asset directory shadows a built client module")
    output.parent.mkdir(parents=True, exist_ok=True)
    # A unique staging directory also makes concurrent single/all-target packs
    # independent. Only a complete, CRC-checked archive replaces the old output.
    with tempfile.TemporaryDirectory(prefix="pk3-", dir=output.parent) as directory:
        stage = Path(directory)
        archive = stage / "archive.pk3"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            for path in files:
                z.write(path, path.relative_to(assets).as_posix())
            for module in modules:
                copied = stage / module.name
                shutil.copy2(module, copied)
                if module.suffix == ".so" and shutil.which("strip"):
                    subprocess.run(["strip", "--strip-debug", str(copied)], check=True)
                z.write(copied, copied.name)
        with zipfile.ZipFile(archive) as z:
            if z.testzip() is not None or set(z.namelist()) != asset_names.union(names):
                raise ValueError("PK3 integrity/inventory check failed")
        os.replace(archive, output)
    print(f"Created {output} ({output.stat().st_size:,} bytes; {len(files)} assets, {len(modules)} client modules)")


def main():
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    package(sys.argv[1], sys.argv[2], sys.argv[3:])


if __name__ == "__main__":
    main()
