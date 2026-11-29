"""Atomic all-module PK3 packaging regressions, Overzealous, 2026-11-28."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("package_pk3", ROOT / "tools/package_pk3.py")
packer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packer)


class PackagingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.assets = self.root / "pak"
        self.assets.mkdir()
        (self.assets / "test.cfg").write_text("test")
        (self.assets / ".private").write_text("not for distribution")
        self.modules = [self.root / name for name in ("cgame_mp_x64.dll", "ui_mp_x64.dll")]
        for module in self.modules:
            module.write_bytes(b"module fixture")
        self.output = self.root / "output.pk3"
        self.output.write_bytes(b"previous good archive")

    def assert_manifest(self, z):
        lines = z.read("SHA256SUMS").decode().splitlines()
        self.assertEqual(len(lines), len(z.namelist()) - 1)
        self.assertEqual({line.split("  ", 1)[1] for line in lines}, set(z.namelist()) - {"SHA256SUMS"})
        for line in lines:
            digest, name = line.split("  ", 1)
            self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(), digest)

    def test_inventory_and_replacement(self):
        packer.package(self.output, self.assets, self.modules)
        with zipfile.ZipFile(self.output) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(set(z.namelist()), {"test.cfg", "SHA256SUMS", *(p.name for p in self.modules)})
            self.assert_manifest(z)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),
                         ["cgame_mp_x64.dll", "output.pk3", "pak", "ui_mp_x64.dll"])

    def test_all_fifteen_modules_and_tracked_documents_are_included(self):
        names = [f"{mod}.mp.{arch}.so" for arch in ("i386", "x86_64") for mod in ("qagame", "cgame", "ui")]
        names += [f"{mod}_mp_{arch}.dll" for arch in ("x86", "x64") for mod in ("qagame", "cgame", "ui")]
        names += [f"{mod}_mac" for mod in ("qagame", "cgame", "ui")]
        modules = [self.root / name for name in names]
        for module in modules:
            module.write_bytes(b"module fixture: " + module.name.encode())
        # Fixture .so files are not ELF binaries. Native ELF stripping is
        # covered by the actual release build/inventory verification.
        with patch.object(packer.shutil, "which", return_value=None):
            packer.package(self.output, self.assets, modules, ROOT)
        with zipfile.ZipFile(self.output) as z:
            self.assertEqual(set(z.namelist()), {"test.cfg", "SHA256SUMS", *names, *packer.DOCUMENTS})
            for module in modules:
                self.assertEqual(z.read(module.name), module.read_bytes())
            for name in packer.DOCUMENTS:
                self.assertEqual(z.read(name), (ROOT / name).read_bytes())
            self.assert_manifest(z)

    def test_inherited_asset_case_aliases_are_preserved(self):
        (self.assets / "model.MD3").write_bytes(b"legacy uppercase path")
        (self.assets / "model.md3").write_bytes(b"legacy lowercase path")
        packer.package(self.output, self.assets, self.modules)
        with zipfile.ZipFile(self.output) as z:
            self.assertEqual(z.read("model.MD3"), b"legacy uppercase path")
            self.assertEqual(z.read("model.md3"), b"legacy lowercase path")
            self.assert_manifest(z)

    def test_server_elf_is_not_stripped(self):
        server = self.root / "qagame.mp.x86_64.so"
        server.write_bytes(b"server fixture")
        with patch.object(packer.subprocess, "run") as strip:
            packer.package(self.output, self.assets, [server])
            strip.assert_not_called()
        with zipfile.ZipFile(self.output) as z:
            self.assertEqual(z.read(server.name), server.read_bytes())
            self.assert_manifest(z)

    def test_missing_duplicate_and_shadowed_modules_preserve_output(self):
        for modules in ([self.root / "missing.dll"], [self.modules[0]] * 2):
            with self.subTest(modules=modules), self.assertRaises(ValueError):
                packer.package(self.output, self.assets, modules)
            self.assertEqual(self.output.read_bytes(), b"previous good archive")
        (self.assets / self.modules[0].name.upper()).write_bytes(b"stale module")
        with self.assertRaises(ValueError):
            packer.package(self.output, self.assets, self.modules)
        self.assertEqual(self.output.read_bytes(), b"previous good archive")

    def test_missing_or_shadowed_documents_preserve_output(self):
        with self.assertRaises(ValueError):
            packer.package(self.output, self.assets, self.modules, self.root / "missing-documents")
        (self.assets / "install.TXT").write_text("stale instructions")
        with self.assertRaises(ValueError):
            packer.package(self.output, self.assets, self.modules, ROOT)
        self.assertEqual(self.output.read_bytes(), b"previous good archive")

    def test_credentials_and_reserved_manifest_are_rejected(self):
        for name in ("private.KEY", "players.sqlite3", "players.sqlite3-journal", "players.sqlite3-wal", "SHA256SUMS"):
            with self.subTest(name=name):
                path = self.assets / name
                path.write_text("not for packaging")
                with self.assertRaises(ValueError):
                    packer.package(self.output, self.assets, self.modules)
                path.unlink()
        key = self.root / "private.key"
        key.write_bytes(b"secret")
        with self.assertRaises(ValueError):
            packer.package(self.output, self.assets, [key])
        self.assertEqual(self.output.read_bytes(), b"previous good archive")

    def test_write_failure_preserves_existing_archive_and_cleans_stage(self):
        with patch.object(packer.zipfile.ZipFile, "write", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                packer.package(self.output, self.assets, self.modules)
        self.assertEqual(self.output.read_bytes(), b"previous good archive")
        self.assertFalse(list(self.root.glob("pk3-*")))
