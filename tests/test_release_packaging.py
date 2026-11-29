"""All-OS deployment bundle inventory, checksums and atomic replacement."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("package_release", ROOT / "tools/package_release.py")
packer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packer)


class ReleasePackagingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.staged = self.root / "staged"
        self.staged.mkdir()
        self.output = self.root / "release.zip"
        self.output.write_bytes(b"previous release")
        for name in packer.SERVERS:
            (self.staged / name).write_bytes(name.encode())
        (self.staged / "private.key").write_bytes(b"never distribute")
        self.pk3 = self.staged / "overzealous-all.pk3"
        with zipfile.ZipFile(self.pk3, "w") as z:
            z.writestr("asset.cfg", b"fixture")

    def test_exact_inventory_checksums_and_no_private_keys(self):
        packer.package(self.output, self.staged, ROOT)
        with zipfile.ZipFile(self.output) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(z.read("INSTALL.txt"), (ROOT / "INSTALL.txt").read_bytes())
            self.assertEqual(z.read("README.md"), (ROOT / "README.md").read_bytes())
            self.assertEqual(set(z.namelist()), {
                "INSTALL.txt", "SHA256SUMS", *packer.DOCUMENTS,
                "ozmod/overzealous-all.pk3", *(f"ozmod/{n}" for n in packer.SERVERS),
            })
            for line in z.read("SHA256SUMS").decode().splitlines():
                digest, name = line.split("  ", 1)
                self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(), digest)
            self.assertFalse(any(n.endswith(".key") for n in z.namelist()))
            self.assertTrue(all((i.external_attr >> 16) & 0o777 == 0o644 for i in z.infolist()))
        self.assertFalse(list(self.root.glob("release-*")))

    def test_missing_input_and_nested_credential_preserve_previous_release(self):
        missing = self.staged / packer.SERVERS[0]
        original = missing.read_bytes()
        missing.unlink()
        with self.assertRaises(ValueError):
            packer.package(self.output, self.staged, ROOT)
        missing.write_bytes(original)
        with zipfile.ZipFile(self.pk3, "a") as z:
            z.writestr("private.KEY", b"secret")
        with self.assertRaises(ValueError):
            packer.package(self.output, self.staged, ROOT)
        self.assertEqual(self.output.read_bytes(), b"previous release")

    def test_nested_player_database_is_rejected(self):
        for name in ("players.sqlite3", "nested/players.sqlite3-journal", "players.sqlite3-wal"):
            with self.subTest(name=name):
                with zipfile.ZipFile(self.pk3, "w") as z:
                    z.writestr(name, b"private player information")
                with self.assertRaises(ValueError):
                    packer.package(self.output, self.staged, ROOT)
                self.assertEqual(self.output.read_bytes(), b"previous release")

    def test_write_failure_preserves_previous_release_and_cleans_stage(self):
        with patch.object(packer.zipfile.ZipFile, "writestr", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                packer.package(self.output, self.staged, ROOT)
        self.assertEqual(self.output.read_bytes(), b"previous release")
        self.assertFalse(list(self.root.glob("release-*")))
