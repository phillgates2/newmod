"""Atomic PK3 packaging regressions, Overzealous, 2026-11-28."""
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

    def test_inventory_and_replacement(self):
        packer.package(self.output, self.assets, self.modules)
        with zipfile.ZipFile(self.output) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(set(z.namelist()), {"test.cfg", *(p.name for p in self.modules)})
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),
                         ["cgame_mp_x64.dll", "output.pk3", "pak", "ui_mp_x64.dll"])

    def test_missing_duplicate_server_and_shadowed_modules_preserve_output(self):
        server = self.root / "qagame_mp_x64.dll"
        server.write_bytes(b"server")
        for modules in ([self.root / "missing.dll"], [self.modules[0]] * 2, [server]):
            with self.subTest(modules=modules), self.assertRaises(ValueError):
                packer.package(self.output, self.assets, modules)
            self.assertEqual(self.output.read_bytes(), b"previous good archive")
        (self.assets / self.modules[0].name).write_bytes(b"stale module")
        with self.assertRaises(ValueError):
            packer.package(self.output, self.assets, self.modules)
        self.assertEqual(self.output.read_bytes(), b"previous good archive")

    def test_write_failure_preserves_existing_archive_and_cleans_stage(self):
        with patch.object(packer.zipfile.ZipFile, "write", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                packer.package(self.output, self.assets, self.modules)
        self.assertEqual(self.output.read_bytes(), b"previous good archive")
        self.assertFalse(list(self.root.glob("pk3-*")))
